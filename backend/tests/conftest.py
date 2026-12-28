from pathlib import Path
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient
from google.genai import types

from app.config import Settings
from app.core.analytics import Analyzer
from app.core.ingest import load_files
from app.core.quality import clean
from app.domain.profile import DomainProfile, Metric
from app.main import create_app

PROFILE = DomainProfile("Prueba", "", metrics=(
    Metric("ventas", "Ventas", agg="sum", valid_min=0),
    Metric("fallas", "Fallas", agg="sum"),
    Metric("tasa", "Tasa de fallas", unit="%", agg="ratio", kind="ratio",
           numerator="fallas", denominator="ventas"),
))


def build(csv: str, profile: DomainProfile = PROFILE) -> Analyzer:
    return Analyzer(clean(load_files([("datos.csv", csv.encode())]), profile))


@pytest.fixture
def small() -> Analyzer:
    """Datos mínimos con resultados que se pueden verificar a mano."""
    return build(
        "fecha,zona,ventas,fallas\n"
        "2026-01-01 08:00,Norte,10,1\n"
        "2026-01-01 08:00,Sur,30,3\n"
        "2026-01-01 09:00,Norte,20,2\n"
        "2026-01-01 09:00,Sur,,0\n"
        "2026-01-02 08:00,Norte,40,20\n"
        "2026-01-02 08:00,Sur,0,0\n")


def make_settings(**changes) -> Settings:
    values = {"gemini_api_key": "", "gemini_models": ("modelo-a", "modelo-b"),
              "data_dir": Path(__file__).resolve().parents[2] / "data" / "sample",
              "allow_uploads": True, "chat_per_minute": 1000}
    return Settings(**(values | changes))


class FakeGemini:
    """Sustituye a Gemini: entrega respuestas preparadas y guarda lo que recibió."""

    def __init__(self, *steps):
        self.steps, self.requests = list(steps), []
        self.models = SimpleNamespace(generate_content=self._generate)

    def __call__(self, _settings):
        return self

    def _generate(self, model, contents, config):
        self.requests.append({"model": model, "contents": list(contents), "config": config})
        step = self.steps.pop(0)
        if isinstance(step, Exception):
            raise step
        part = (types.Part.from_text(text=step) if isinstance(step, str) else
                types.Part(function_call=types.FunctionCall(id="1", name=step[0], args=step[1])))
        return types.GenerateContentResponse(candidates=[
            types.Candidate(content=types.Content(role="model", parts=[part]))])


@pytest.fixture
def client():
    with TestClient(create_app(make_settings())) as test_client:
        yield test_client
