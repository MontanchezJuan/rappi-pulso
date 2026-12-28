"""API y frontend compilado en un solo servicio."""

import time
from collections import defaultdict, deque
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from . import chat, metrics
from .config import Settings
from .metrics import QueryError, Window
from .series import load

DAY = r"^\d{4}-\d{2}-\d{2}$"
HOUR = r"^\d{2}:\d{2}$"


class WindowBody(BaseModel):
    dia: str | None = Field(None, pattern=DAY)
    desde: str = Field("00:00", pattern=HOUR)
    hasta: str = Field("24:00", pattern=HOUR)

    def build(self) -> Window:
        return Window(self.dia, self.desde, self.hasta)


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    text: str = Field(max_length=2000)


class ChatBody(BaseModel):
    pregunta: str = Field(min_length=1, max_length=500)
    ventana: WindowBody = WindowBody()
    historial: list[Turn] = Field([], max_length=6)
    solo_local: bool = False


def create_app(settings: Settings | None = None, client_factory=chat.make_client) -> FastAPI:
    settings = settings or Settings()
    series = load(settings.data_file)  # una sola vez, al arrancar
    hourly = metrics.hours(series)
    recent: dict[str, deque] = defaultdict(deque)
    app = FastAPI(title="Pulso")
    app.add_middleware(GZipMiddleware, minimum_size=1000)

    @app.exception_handler(QueryError)
    async def bad_query(_: Request, error: QueryError):
        return JSONResponse({"detail": str(error)}, 422)

    def limit(request: Request) -> None:
        """Protege el cupo gratuito de Gemini en una URL pública."""
        # Railway agrega la IP del visitante al final de X-Forwarded-For.
        forwarded = request.headers.get("x-forwarded-for", "").split(",")[-1].strip()
        calls = recent[forwarded or (request.client.host if request.client else "?")]
        now = time.monotonic()
        while calls and now - calls[0] > 60:
            calls.popleft()
        if len(calls) >= settings.chat_per_minute:
            raise HTTPException(429, "Demasiadas preguntas seguidas. Espera un minuto.")
        calls.append(now)

    @app.get("/health")
    def health():
        return {"status": "ok", "lecturas": series.stats["unicas"]}

    @app.get("/api/meta")
    def meta():
        return {"dias": [str(d) for d in series.days], "datos": series.stats, "horas": hourly,
                "gemini": bool(settings.gemini_api_key)}  # solo si hay clave, nunca la clave

    @app.get("/api/ventana")
    def window(q: Annotated[WindowBody, Query()]):
        w = q.build()
        full = (w.day, w.start, w.end) == (None, "00:00", "24:00")
        return {"resumen": metrics.summary(series, w), "serie": metrics.curve(series, w),
                "horas": hourly if full else metrics.hours(series, w)}

    @app.get("/api/alerta")
    def alert(q: Annotated[WindowBody, Query()], umbral: float = 20, duracion_s: int = 60):
        return metrics.simulate(series, q.build(), umbral, duracion_s)

    @app.get("/api/umbrales")
    def thresholds(q: Annotated[WindowBody, Query()], duracion_s: int = 60):
        return metrics.sensitivity(series, q.build(), duracion_s)

    @app.post("/api/chat")
    def ask(body: ChatBody, request: Request):
        limit(request)
        if body.solo_local:
            return chat.local(body.pregunta, series, body.ventana.build())
        return chat.answer(body.pregunta, [t.model_dump() for t in body.historial], series,
                           body.ventana.build(), settings, client_factory)

    @app.api_route("/api/{path:path}", methods=["GET", "POST"], include_in_schema=False)
    def unknown(path: str):
        raise HTTPException(404, "Esta ruta de la API no existe.")

    if (settings.frontend_dir / "index.html").exists():
        app.frontend("/", directory=settings.frontend_dir, fallback="index.html")
    return app


app = create_app()
