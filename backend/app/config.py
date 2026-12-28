"""Configuración por variables de entorno. Ninguna clave se escribe en el código."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


def _bool(name: str, default: bool) -> bool:
    return os.getenv(name, str(default)).strip().lower() in {"1", "true", "yes", "si", "sí"}


def _path(name: str, default: str) -> Path:
    path = Path(os.getenv(name, default))
    return path if path.is_absolute() else ROOT / path


@dataclass(frozen=True)
class Settings:
    # repr=False evita que la clave aparezca si alguien imprime la configuración.
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip(),
                                repr=False)
    gemini_models: tuple[str, ...] = field(default_factory=lambda: tuple(
        m.strip() for m in os.getenv(
            "GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.8-flash").split(",") if m.strip()))
    gemini_timeout_s: float = field(
        default_factory=lambda: float(os.getenv("GEMINI_TIMEOUT_S", "10")))
    data_dir: Path = field(default_factory=lambda: _path("DATA_DIR", "data/sample"))
    frontend_dir: Path = field(default_factory=lambda: _path("FRONTEND_DIR", "frontend/dist"))
    allow_uploads: bool = field(default_factory=lambda: _bool("ALLOW_UPLOADS", True))
    max_upload_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UPLOAD_MB", "50")))
    max_unzipped_mb: int = field(default_factory=lambda: int(os.getenv("MAX_UNZIPPED_MB", "200")))
    chat_per_minute: int = field(default_factory=lambda: int(os.getenv("CHAT_PER_MINUTE", "20")))
    # Opcional: al aprobar una propuesta se envía a este webhook (Slack, Discord u otro).
    alert_webhook_url: str = field(
        default_factory=lambda: os.getenv("ALERT_WEBHOOK_URL", "").strip(), repr=False)
