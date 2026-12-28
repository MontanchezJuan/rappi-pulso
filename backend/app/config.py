"""Configuración por variables de entorno. Ninguna clave se escribe en el código."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _key() -> str:
    """Los paneles de despliegue guardan las comillas y el nombre si se pega la línea completa del .env."""
    return os.getenv("GEMINI_API_KEY", "").strip().removeprefix("GEMINI_API_KEY=").strip("\"' ")


@dataclass(frozen=True)
class Settings:
    # repr=False evita que la clave aparezca si alguien imprime la configuración.
    gemini_api_key: str = field(default_factory=_key, repr=False)
    gemini_models: tuple[str, ...] = field(default_factory=lambda: tuple(
        x.strip() for x in os.getenv("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.8-flash").split(",")
        if x.strip()))
    # Gemini rechaza con 400 cualquier plazo menor de 10 s.
    gemini_timeout_s: float = field(default_factory=lambda: max(10.0, float(os.getenv("GEMINI_TIMEOUT_S", "10"))))
    chat_per_minute: int = field(default_factory=lambda: int(os.getenv("CHAT_PER_MINUTE", "20")))
    data_file: Path = ROOT / "data/serie.csv.gz"
    frontend_dir: Path = ROOT / "frontend/dist"
