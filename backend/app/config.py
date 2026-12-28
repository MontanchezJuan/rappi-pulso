"""Configuración por variables de entorno. Ninguna clave se escribe en el código."""

import os
from dataclasses import dataclass, field
from pathlib import Path

from dotenv import load_dotenv

ROOT = Path(__file__).resolve().parents[2]
load_dotenv(ROOT / ".env")


@dataclass(frozen=True)
class Settings:
    # repr=False evita que la clave aparezca si alguien imprime la configuración.
    gemini_api_key: str = field(default_factory=lambda: os.getenv("GEMINI_API_KEY", "").strip(), repr=False)
    gemini_models: tuple[str, ...] = field(default_factory=lambda: tuple(
        x.strip() for x in os.getenv("GEMINI_MODELS", "gemini-3.5-flash-lite,gemini-3.8-flash").split(",")
        if x.strip()))
    gemini_timeout_s: float = field(default_factory=lambda: float(os.getenv("GEMINI_TIMEOUT_S", "7")))
    chat_per_minute: int = field(default_factory=lambda: int(os.getenv("CHAT_PER_MINUTE", "20")))
    data_file: Path = ROOT / "data/serie.csv.gz"
    frontend_dir: Path = ROOT / "frontend/dist"
