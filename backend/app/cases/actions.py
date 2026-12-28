"""Ejecuta la propuesta aprobada. Sin webhook configurado, solo deja constancia."""

import json
import logging
import urllib.error
import urllib.request
from datetime import datetime
from urllib.parse import urlsplit
from zoneinfo import ZoneInfo

log = logging.getLogger(__name__)


def send(url: str, message: str) -> bool:
    parts = urlsplit(url)
    if parts.scheme != "https":
        log.warning("El webhook debe usar https; no se envió nada.")
        return False
    # Discord espera «content»; Slack y la mayoría esperan «text».
    key = "content" if parts.hostname and parts.hostname.endswith("discord.com") else "text"
    request = urllib.request.Request(url, json.dumps({key: message}).encode(),
                                     {"Content-Type": "application/json", "User-Agent": "el-investigador"})
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            return 200 <= response.status < 300
    except (urllib.error.URLError, OSError) as error:
        log.warning("Fallo el webhook: %s", type(error).__name__)  # la URL es secreta
        return False


def decide(decision: str, message: str, webhook: str, timezone: str) -> dict:
    result = {"decision": decision, "mensaje": message,
              "momento": datetime.now(ZoneInfo(timezone)).strftime("%Y-%m-%d %H:%M"), "envio": "ninguno"}
    if decision == "aprobada" and webhook:
        result["envio"] = "enviado" if send(webhook, message) else "fallido"
    return result
