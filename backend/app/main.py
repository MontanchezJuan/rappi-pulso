"""API y servidor del frontend compilado: un solo proceso, un solo despliegue."""

import json
import logging
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import Depends, FastAPI, HTTPException, Request, UploadFile
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse, StreamingResponse
from pydantic import BaseModel, Field

from .cases import actions, agent
from .chat import service
from .config import ROOT, Settings
from .core.analytics import AGG_LABELS, FREQUENCIES, Analyzer, Filters, QueryError
from .core.evidence import replay
from .core.ingest import IngestError
from .store import Store

log = logging.getLogger("app")


class FilterBody(BaseModel):
    start: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    end: str | None = Field(None, pattern=r"^\d{4}-\d{2}-\d{2}$")
    dims: dict[str, list[str]] = {}

    def build(self) -> Filters:
        return Filters(self.start, self.end, self.dims)


class DashboardBody(BaseModel):
    metric: str | None = None
    agg: str | None = None
    freq: str | None = None
    by: str | None = None
    filters: FilterBody = FilterBody()


class TableBody(BaseModel):
    filters: FilterBody = FilterBody()
    page: int = Field(1, ge=1)
    size: int = Field(25, ge=1, le=200)


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=2000)


class ChatBody(BaseModel):
    use_gemini: bool = True
    question: str = Field(min_length=1, max_length=500)
    agg: str | None = None
    metric: str | None = None
    filters: FilterBody = FilterBody()
    history: list[Turn] = Field([], max_length=6)


class InvestigateBody(BaseModel):
    use_gemini: bool = False


class DecisionBody(BaseModel):
    decision: Literal["aprobada", "descartada"]
    message: str = Field("", max_length=3000)


def create_app(settings: Settings | None = None, client_factory=None) -> FastAPI:
    settings = settings or Settings()
    store = Store(settings)
    recent: dict[str, deque] = defaultdict(deque)

    @asynccontextmanager
    async def lifespan(_: FastAPI):
        try:
            store.load_default()
        except (IngestError, OSError) as error:
            store.error = str(error)  # la app arranca igual y explica qué pasó
            log.error("No se cargaron los datos iniciales: %s", error)
        yield

    app = FastAPI(title="El Investigador", lifespan=lifespan)
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.exception_handler(QueryError)
    async def bad_query(_: Request, error: QueryError):
        return JSONResponse({"detail": str(error)}, 422)

    def analyzer() -> Analyzer:
        if store.analyzer is None:
            raise HTTPException(503, store.error or "Todavía no hay datos cargados.")
        return store.analyzer

    Data = Annotated[Analyzer, Depends(analyzer)]

    def limit(request: Request) -> None:
        """Límite simple por visitante: protege el cupo gratuito si la URL es pública."""
        calls, now = recent[request.client.host if request.client else "?"], time.monotonic()
        while calls and now - calls[0] > 60:
            calls.popleft()
        if len(calls) >= settings.chat_per_minute:
            raise HTTPException(429, "Demasiadas consultas seguidas. Espera un minuto.")
        calls.append(now)

    @app.get("/health")
    def health():
        """Siempre 200 si el proceso vive: un CSV malo no debe reiniciar el servicio."""
        return {"status": "ok", "datos_cargados": store.analyzer is not None}

    @app.get("/api/meta")
    def meta(a: Data):
        return {
            "titulo": a.profile.title, "descripcion": a.profile.description,
            "fuente": store.source, "preguntas": a.profile.suggested_questions,
            "cargas_habilitadas": settings.allow_uploads,
            "demo_inicial": (store.source == "Datos incluidos"
                             and settings.data_dir.resolve() == ROOT / "data/sample"),
            "gemini_configurado": bool(settings.gemini_api_key),  # nunca se envía la clave
            "calculos": {k: v for k, v in AGG_LABELS.items() if k not in {"count", "ratio"}},
            "frecuencias": FREQUENCIES, **a.overview(),
        }

    @app.post("/api/dashboard")
    def dashboard(body: DashboardBody, a: Data):
        filters = body.filters.build()
        by = body.by or next(iter(a.schema.dimensions), None)
        view = (body.metric, body.agg)
        return {
            "resumen": a.summary(*view, filters),
            "serie": a.timeseries(*view, body.freq, filters),
            "ranking": a.ranking(by, *view, filters) if by else
            {"suficiente": False, "motivo": "Los datos no tienen grupos para comparar."},
            "anomalias": a.anomalies(*view, filters),
            "huecos": a.gaps(filters),
            "lecturas": a.daily_readings(body.metric, filters),
            "mapa": a.heatmap(*view, filters),
        }

    @app.post("/api/table")
    def table(body: TableBody, a: Data):
        return a.table(body.filters.build(), body.page, body.size)

    @app.get("/api/quality")
    def quality(a: Data):
        return a.quality()

    @app.post("/api/chat")
    def chat(body: ChatBody, request: Request, a: Data):
        limit(request)
        extra = {"client_factory": client_factory} if client_factory else {}
        current = a.with_calculation(body.metric, body.agg)
        if not body.use_gemini:
            return service.answer_with_rules(body.question, current, body.filters.build(),
                                             current.metric(body.metric).name)
        return service.answer(body.question, current, body.filters.build(), body.metric, settings,
                              [t.model_dump() for t in body.history], **extra)

    def find(case_id: str):
        case = next((c for c in store.cases() if c.id == case_id), None)
        if case is None:
            raise HTTPException(404, "Ese caso no existe en los datos cargados.")
        return case

    @app.get("/api/cases")
    def cases(a: Data):
        return {"envio_configurado": bool(settings.alert_webhook_url), "casos": [{
            "id": c.id, "tipo": c.kind, "titulo": c.title, "senal": c.signal,
            "sentido": c.direction, "decision": store.decisions.get(c.id),
            "repeticion": replay(a, c.metric, c.start, c.end) if c.start is not None else None,
        } for c in store.cases()]}

    @app.post("/api/cases/{case_id}/investigate")
    def investigate(case_id: str, body: InvestigateBody, request: Request, a: Data):
        case, reports = find(case_id), store.reports
        use_gemini = body.use_gemini and bool(settings.gemini_api_key)
        key = (case_id, use_gemini)
        if key not in reports and use_gemini:
            limit(request)

        def stream():
            events = reports.get(key)
            if events is None:
                events = []
                extra = {"client_factory": client_factory} if client_factory else {}
                for event in agent.investigate(a, case, settings, use_gemini, **extra):
                    events.append(event)
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"
                # Si Gemini falló no se guarda, para que repetir lo intente de nuevo.
                if not use_gemini or events[-1]["autor"] == "gemini":
                    reports[key] = events
            else:
                for event in events:
                    yield f"data: {json.dumps(event, ensure_ascii=False)}\n\n"

        return StreamingResponse(stream(), media_type="text/event-stream",
                                 headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"})

    @app.post("/api/cases/{case_id}/decision")
    def decide(case_id: str, body: DecisionBody, a: Data):
        case = find(case_id)
        previous = store.decisions.get(case.id)
        if previous and previous["envio"] == "enviado":
            raise HTTPException(409, "Esta propuesta ya se aprobó y se envió.")
        if body.decision == "aprobada" and not body.message.strip():
            raise HTTPException(422, "El mensaje no puede estar vacío.")
        store.decisions[case.id] = actions.decide(body.decision, body.message.strip(),
                                                  settings.alert_webhook_url, a.profile.timezone)
        return store.decisions[case.id]

    @app.post("/api/upload")
    def upload(files: list[UploadFile]):
        if not settings.allow_uploads:
            raise HTTPException(403, "La carga de archivos está desactivada en este entorno.")
        limit, content = settings.max_upload_mb * 1024**2, []
        for file in files:
            data = file.file.read(limit + 1)
            limit -= len(data)
            if limit < 0:
                raise HTTPException(413, f"La carga supera {settings.max_upload_mb} MB.")
            content.append((file.filename or "archivo.csv", data))
        try:
            store.load_upload(content)
        except IngestError as error:
            raise HTTPException(422, str(error)) from error
        return {"fuente": store.source}

    @app.post("/api/reset")
    def reset():
        if not settings.allow_uploads:
            raise HTTPException(403, "La carga de archivos está desactivada en este entorno.")
        try:
            store.load_default()
        except IngestError as error:
            raise HTTPException(422, str(error)) from error
        return {"fuente": store.source}

    @app.api_route("/api/{path:path}", methods=["GET", "POST"], include_in_schema=False)
    def unknown(path: str):
        raise HTTPException(404, "Esta ruta de la API no existe.")

    if (settings.frontend_dir / "index.html").exists():
        app.frontend("/", directory=settings.frontend_dir, fallback="index.html")
    return app


app = create_app()
