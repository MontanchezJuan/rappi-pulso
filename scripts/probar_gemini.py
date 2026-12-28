"""Verifica la conexión con Gemini y su uso de funciones sobre datos de prueba fijos.

La prueba no abre los CSV del usuario. No imprime claves, mensajes del modelo ni errores de red.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "backend"))

from app.chat import service  # noqa: E402
from app.config import Settings  # noqa: E402
from app.core.analytics import Filters  # noqa: E402
from app.store import Store  # noqa: E402

SAMPLE = (b"fecha_hora,ciudad,pedidos\n"
          b"2026-02-01 08:00,Centro,12\n"
          b"2026-02-01 08:30,Centro,25\n")
QUESTION = ("Usa resumen_metrica para calcular el total de pedidos de todos los registros "
            "con calculo=sum. Responde solo con el numero entero, sin unidades ni palabras.")


def verify(settings, **options) -> bool:
    if not settings.gemini_api_key:
        print("Falta GEMINI_API_KEY. Configurala en .env y ejecuta de nuevo la prueba.")
        return False
    store = Store(settings)
    store.load_upload([("control.csv", SAMPLE)])
    result = service.answer(QUESTION, store.analyzer, Filters(), "pedidos", settings, **options)
    print("Modo:", result["modo"], "| Modelo:", result["modelo"] or "ninguno")
    if result["aviso"]:
        print("Aviso:", result["aviso"])
    for call in result["funciones"]:
        data = call["resultado"]
        if (result["modo"] == "gemini" and call["funcion"] == "resumen_metrica"
                and data["suficiente"] and data.get("metrica") == "pedidos"
                and data.get("calculo") == "sum" and data.get("registros") == 2
                and data.get("valor") == 37 and not result["aviso"]
                and result["respuesta"].strip().rstrip(".") == "37"):
            print("OK | Gemini + resumen_metrica | 12 + 25 = 37 pedidos")
            return True
    print("Prueba sin confirmar. Se esperaba que Gemini consultara el total y respondiera 37.")
    return False


if __name__ == "__main__":
    raise SystemExit(0 if verify(Settings()) else 1)
