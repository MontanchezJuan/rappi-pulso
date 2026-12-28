"""Modo local: interpreta preguntas frecuentes sin IA. Si no entiende, lo dice."""

import re
import unicodedata

WORDS = {w: i + 1 for i, w in enumerate(
    "una dos tres cuatro cinco seis siete ocho nueve diez once doce".split())}
HOUR = r"(\d{1,2})(?::(\d{2}))?\s*(?:h\b|horas)?\s*(am|pm|de la manana|de la tarde|de la noche)?"


WEEK = "lunes|martes|miercoles|jueves|viernes|sabado|domingo"
MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
# Un día necesita una señal delante («el», «domingo») o un mes detrás. «El 20 %» o «el 1 min» no son fechas.
DAY = re.compile(rf"(?:\b(el|del|dia|{WEEK})\s+)?\b(\d{{1,2}})(?:/0?(\d{{1,2}})|\s*(?:de\s+)?(feb|{'|'.join(MONTHS)}))?\b"
                 r"(?![:.,]\d)(?!\s*(?:%|por ciento|min|seg|hora))")
# Lo que el archivo no contiene. Una pregunta puede tocar varios temas.
TOPICS = {
    "tiendas": r"cuantas tiendas|que tiendas?|cuales tiendas|cual tienda|tiendas (unicas|cerraron|se)",
    "causa": r"por ?que|causa|motivo|culpa|razon",
    "negocio": r"dinero|venta|pedido|ciudad|bogota|medellin|cliente|perdi(o|da|eron)|factur",
    "porcentaje": r"(porcentaje|proporcion) de (tiendas|disponib)|\bsla\b",
    "futuro": r"manana (va|sera)|pronostic|predic|futuro|proxim",
}


def plain(text: str) -> str:
    text = unicodedata.normalize("NFD", text.lower())
    return "".join(c for c in text if unicodedata.category(c) != "Mn").replace("a. m.", "am").replace("p. m.", "pm")


def find_days(text: str) -> list[str]:
    days = []
    for before, day, number, name in DAY.findall(text):
        month = int(number) if number else MONTHS.index(name) + 1 if name in MONTHS else 2
        if (before or number or name) and 1 <= int(day) <= 31 and 1 <= month <= 12:
            days.append(f"2026-{month:02d}-{int(day):02d}")
    return list(dict.fromkeys(days))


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


def topics(question: str) -> list[str]:
    text = plain(question)
    return [name for name, pattern in TOPICS.items() if re.search(pattern, text)]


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

    if limits := topics(question):
        return "fuera_de_alcance", {"tema": limits[0]}
    if has(r"como (se )?calcul|referencia se|metodo|que es la referencia"):
        return "explicar_metodo", {}
    comparing = len(days) == 2 and has(r"compar|frente|versus|\bvs\b|contra|diferencia")
    if (len(days) > 1 and not comparing) or (not days and has(rf"\b({WEEK})\b")):
        return None  # «el domingo» puede ser el 1 o el 8: no se adivina
    if has(r"alert|alarm|avis|umbral|sonad|me entero"):
        if has(r"a la mitad|la mitad"):
            args["umbral"] = 50
        if match := re.search(r"(\d+(?:[.,]\d+)?)\s*(?:%|por ciento)", text):
            args["umbral"] = float(match[1].replace(",", "."))  # fuera de rango, el simulador lo rechaza
        spoken = re.sub(r"\b(un|" + "|".join(WORDS) + r")\s+(?=min|seg)", lambda x: f"{WORDS.get(x[1], 1)} ", text)
        if match := re.search(r"(\d+)\s*(min|seg)", spoken):
            args["duracion_s"] = int(match[1]) * (60 if match[2] == "min" else 1)
        return "simular_alerta", args
    if has(r"hueco|falta|cobertura|lecturas|sin datos|evidencia"):
        return "cobertura", args
    if has(r"peor(es)? hora|horas mas"):
        return "peores_horas", args
    if comparing:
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
