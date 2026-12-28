"""Modo local: interpreta preguntas frecuentes sin IA. Si no entiende, lo dice."""

import re
import unicodedata

WORDS = {w: i + 1 for i, w in enumerate(
    "una dos tres cuatro cinco seis siete ocho nueve diez once doce".split())}
HOUR = r"(\d{1,2})(?::(\d{2}))?\s*(?:h\b|horas)?\s*(am|pm|de la manana|de la tarde|de la noche)?"


def plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn").replace("a. m.", "am").replace("p. m.", "pm")


def find_days(text: str) -> list[str]:
    found = re.findall(r"\b(\d{1,2})\s*(?:de\s+)?feb(?:rero)?\b|\b(\d{1,2})/0?2\b|\b(?:el|dia)\s+(\d{1,2})\b(?!:)", text)
    days = [int(next(x for x in groups if x)) for groups in found]
    return list(dict.fromkeys(f"2026-02-{d:02d}" for d in days if 1 <= d <= 28))


def find_hours(text: str) -> tuple[str, str] | None:
    text = re.sub(r"\blas? (" + "|".join(WORDS) + r")\b", lambda x: f"las {WORDS[x[1]]}", text)
    match = re.search(rf"(?:entre|de|desde)\s+(?:las?\s+)?{HOUR}\s*(?:y|a|hasta)\s+(?:las?\s+)?{HOUR}(?!\d)", text)
    if not match or (match[2] is None and match[5] is None and "las " not in match[0]
                     and not (match[3] or match[6])):
        return None
    last = match[6]
    first = match[3] or last

    def to_24(hour: str, part: str | None) -> int:
        value = int(hour)
        return value + 12 if part in ("pm", "de la tarde", "de la noche") and value < 12 else value

    a, b = to_24(match[1], first), to_24(match[4], last)
    if a > 24 or b > 24 or a > b:
        return None
    return f"{a:02d}:{match[2] or '00'}", f"{b:02d}:{match[5] or '00'}"


def interpret(question: str) -> tuple[str, dict] | None:
    text = plain(question)
    args: dict = {}
    days, hours = find_days(text), find_hours(text)
    if days:
        args["dia"] = days[0]
    elif re.search(r"todo el periodo|toda la (muestra|historia)|todos los dias|en total", text):
        args["dia"] = "todos"
    if hours:
        args["desde"], args["hasta"] = hours

    def has(pattern: str) -> bool:
        return re.search(pattern, text) is not None

    if has(r"por ?que|causa|motivo|culpa|razon"):
        return "fuera_de_alcance", {"tema": "causa"}
    if has(r"cuantas tiendas|que tiendas?|cuales tiendas|cual tienda|tiendas (unicas|cerraron|se)"):
        return "fuera_de_alcance", {"tema": "tiendas"}
    if has(r"dinero|venta|pedido|ciudad|bogota|medellin|cliente|perdi(o|da|eron)|factur"):
        return "fuera_de_alcance", {"tema": "negocio"}
    if has(r"(porcentaje|proporcion) de (tiendas|disponib)|\bsla\b"):
        return "fuera_de_alcance", {"tema": "porcentaje"}
    if has(r"manana (va|sera)|pronostic|predic|futuro|proxim"):
        return "fuera_de_alcance", {"tema": "futuro"}
    if has(r"como (se )?calcul|referencia se|metodo|que es la referencia"):
        return "explicar_metodo", {}
    if has(r"alert|alarm|avis|umbral|sonad|me entero"):
        if has(r"a la mitad|la mitad"):
            args["umbral"] = 50
        if match := re.search(r"(\d{2})\s*(?:%|por ciento)", text):
            args["umbral"] = int(match[1])
        if match := re.search(r"(\d+)\s*(min|seg)", text):
            args["duracion_s"] = int(match[1]) * (60 if match[2] == "min" else 1)
        return "simular_alerta", args
    if has(r"hueco|falta|cobertura|lecturas|sin datos|evidencia"):
        return "cobertura", args
    if has(r"peor(es)? hora|horas mas"):
        return "peores_horas", args
    if len(days) == 2 and has(r"compar|frente|versus|\bvs\b|contra|diferencia"):
        return "comparar_dias", args | {"otro_dia": days[1]}
    if has(r"peor|mayor caida|caida mas"):
        return "extremo", args | {"tipo": "minimo", "medida": "variacion"}
    if has(r"minim|mas baj|menor"):
        return "extremo", args | {"tipo": "minimo"}
    if has(r"maxim|mas alt|mayor|pico"):
        return "extremo", args | {"tipo": "maximo"}
    if has(r"que paso|resum|promedi|media|caida|como (estuvo|fue|le fue)|normal"):
        return "resumen", args
    return None


HELP = ("En modo local entiendo preguntas sobre mínimos, máximos, promedios, comparaciones entre dos días, huecos "
        "y alertas. Por ejemplo: «¿Cuál fue el mínimo del 10 de febrero entre las 15:00 y las 17:00?»")
