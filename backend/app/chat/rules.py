"""Modo alternativo: interpreta preguntas frecuentes con reglas, sin modelo.

Principio: si queda una palabra que no entiende, NO responde con una cifra.
Es preferible decir «no reconozco X» que contestar otra pregunta.
"""

import re

from ..core.analytics import Analyzer
from ..core.ingest import plain
from .wording import MONTHS

INTENTS = (  # el orden importa: de lo más específico a lo más general
    ("calidad_datos", r"\b(calidad|duplicad\w*|conflict\w*|faltantes?|nulos?|vacios?|invalid\w*)\b"),
    ("detectar_huecos", r"\b(huecos?|sin (?:datos|lecturas|informacion)|interrupci\w*|cobertura)\b"),
    ("detectar_anomalias", r"\b(anomal\w*|atipic\w*|inusual\w*|incidentes?|caidas?|picos?|cayo|cayeron)\b"),
    ("describir_datos", r"\b(que (?:datos|informacion|columnas|metricas|variables)|columnas|metricas"
                        r"|describe|que puedo preguntar)\b"),
    ("comparar", r"\b(compar\w*|versus|vs|frente|diferencia)\b"),
    ("serie_temporal", r"\b((?:que|cual|cada|por|mejor|peor) (?:dia|hora|semana)|cuando|evoluci\w*|tendencia"
                       r"|a lo largo del tiempo)\b"),
)
AGGS = (("sum", r"\b(total\w*|suma\w*)\b"), ("mean", r"\b(promedi\w*|media)\b"),
        ("median", r"\bmediana\b"), ("max", r"\bmaxim\w*\b"), ("min", r"\bminim\w*\b"))
LOW = r"\b(menos|menor\w*|minim\w*|peor|mas baj\w*)\b"
HIGH = r"\b(mas|mayor\w*|maxim\w*|mejor|top|ranking|mas alt\w*)\b"
STOPWORDS = set("""a al algun alguna algunas algunos ano aqui cada como con cual cuales cuando cuanta
cuantas cuanto cuantos de del dame datos desde dia dias dime donde durante e el ella en entre era es
esa ese eso esta estan estas este esto estos fue fueron ha habia han hasta hay hora horas hubo huvo la
las le les lo los me mes mostrar muestra muestrame mucho muy ningun ninguna no nos o para pero periodo
periodos por porque puedes que quiero registrada registrado registraron se semana ser si sin sobre son
su sus tenemos tiene tienen todo todos toda todas tuvo tuvieron un una unas uno unos valor valores
ver vs y ya ocurrio ocurrieron paso presento presentaron grupo tiempo historico actual resumen
resume resumeme favor gracias hola cifra cifras cantidad numero nivel comportamiento fecha""".split())
WHOLE_WORD = r"(?<![a-z0-9]){}(?![a-z0-9])"


class _Text:
    """Va tachando lo reconocido; lo que sobra es lo que no se entendió."""

    def __init__(self, text: str):
        self.rest = self.full = " " + re.sub(r"[¿?¡!,;:()\"«»]", " ", plain(text)).rstrip(". ") + " "

    def take(self, pattern: str) -> re.Match | None:
        match = re.search(pattern, self.rest)
        if match:
            self.rest = re.sub(pattern, " ", self.rest)
        return match

    def leftovers(self) -> list[str]:
        words = re.findall(r"[a-z0-9_ñ/.-]+", self.rest)
        return [w for w in words if w.strip(".-/") and w.strip(".") not in STOPWORDS]


def _dates(text: _Text, a: Analyzer) -> list[tuple[str, str]]:
    """Periodos mencionados, en orden. El año se toma de los datos."""
    overview = a.overview()
    if not overview["desde"]:
        return []
    year = overview["hasta"][:4]
    found: list[tuple[int, str, str]] = []
    months = "|".join(MONTHS)

    def iso(day, month, y=None) -> str:
        return f"{y or year}-{int(month):02d}-{int(day):02d}"

    def scan(pattern, build) -> None:
        for match in re.finditer(pattern, text.rest):
            found.append((match.start(), *build(match)))
        text.rest = re.sub(pattern, lambda m: " " * len(m.group()), text.rest)

    def month(name) -> int:
        return MONTHS.index(name) + 1

    if overview["desde"][:7] == overview["hasta"][:7]:
        prefix = overview["desde"][:7]
        scan(r"\bdia (\d{1,2})\b(?! de |/)", lambda m: (f"{prefix}-{int(m[1]):02d}",) * 2)
    scan(r"\bultimo dia\b", lambda _: (overview["hasta"][:10],) * 2)
    # «el 3 y el 5 de febrero» => «el 3 de febrero y el 5 de febrero»
    text.rest = re.sub(rf"\b(\d{{1,2}}) y (el )?(\d{{1,2}}) de ({months})", r"\1 de \4 y \2\3 de \4",
                       text.rest)
    end = rf"(\d{{1,2}}) de ({months})(?: del? (\d{{4}}))?"
    scan(r"(\d{4}-\d{2}-\d{2}) (?:a|al|hasta) (?:el )?(\d{4}-\d{2}-\d{2})", lambda m: (m[1], m[2]))
    # «entre el 3 y el 5» es un rango; «el 3 y el 5» son dos fechas.
    if "compar" not in text.full:
        scan(rf"(?<=entre )(?:el )?(\d{{1,2}})(?: de ({months}))? y (?:el )?{end}",
             lambda m: (iso(m[1], month(m[2] or m[4]), m[5]), iso(m[3], month(m[4]), m[5])))
    scan(rf"(\d{{1,2}})(?: de ({months}))? (?:al|hasta) (?:el )?{end}",
         lambda m: (iso(m[1], month(m[2] or m[4]), m[5]), iso(m[3], month(m[4]), m[5])))
    scan(end, lambda m: (iso(m[1], month(m[2]), m[3]),) * 2)
    scan(r"(\d{4}-\d{2}-\d{2})", lambda m: (m[1], m[1]))
    scan(r"(\d{1,2})/(\d{1,2})(?:/(\d{4}))?", lambda m: (iso(m[1], m[2], m[3]),) * 2)
    return [(start, stop) for _, start, stop in sorted(found)]


def _dimension_values(text: _Text, a: Analyzer) -> dict[str, list[str]]:
    result: dict[str, list[str]] = {}
    for item in a.overview()["dimensiones"]:
        for value in sorted(item["valores"], key=len, reverse=True):
            if text.take(WHOLE_WORD.format(re.escape(plain(value)))):
                result.setdefault(item["nombre"], []).append(value)
    return result


def _named(text: _Text, options: dict[str, list[str]]) -> str | None:
    """Busca la opción cuyo nombre más largo aparece en el texto."""
    names = sorted(((plain(n), key) for key, ns in options.items() for n in ns if n),
                   key=lambda x: -len(x[0]))
    chosen = None
    for name, key in names:
        if chosen in (None, key) and text.take(WHOLE_WORD.format(re.escape(name))):
            chosen = key
    return chosen


def interpret(question: str, a: Analyzer, default_metric: str) -> tuple[str, dict] | str:
    """Devuelve (función, argumentos), o un texto que explica qué no se entendió."""
    text = _Text(question)
    if any(re.search(WHOLE_WORD.format(re.escape(term)), text.full) for term in a.profile.unavailable):
        return a.profile.chat_context
    # En «se registró» el verbo no representa la métrica de conteo «registro».
    text.take(r"\bse registro\b")
    periods = _dates(text, a)
    values = _dimension_values(text, a)
    metric = _named(text, {m.name: [m.label, m.name.replace("_", " "), *m.synonyms]
                           for m in a.schema.metrics.values()})
    synonyms = a.profile.dimension_synonyms
    dimension = _named(text, {d: [label, d.replace("_", " "), *synonyms.get(d, ())]
                              for d, label in a.schema.dimensions.items()})
    intent = next((name for name, pattern in INTENTS if re.search(pattern, text.full)), None)
    for _, pattern in INTENTS:
        text.take(pattern)
    if re.search(r"\bhuecos?\b", text.full):
        intent = "detectar_huecos"
        text.take(r"\b(faltan|faltaron|dos lecturas|dos|delimitan|duracion|dura|duro)\b")
    if a.profile.single_series and re.search(r"\b(ceros?|0|ultimo dia)\b", text.full):
        intent = "lecturas_por_dia"
        text.take(r"\b(ceros?|0|falto|informacion|lecturas?|mediciones|veces|valido|concluir|partir|"
                  r"su|observado|incompleto|comparables?|esos|realmente)\b")
    if a.profile.single_series and text.take(r"\b(horarios? comunes?|mism[ao]s? (?:horas?|horarios?))\b"):
        intent = "comparar_horarios"
        text.take(r"\b(comunes|observados?|diarios?|solo|en los|usando)\b")
    calculations = [name for name, pattern in AGGS if text.take(pattern)]
    agg = calculations[0] if calculations else None
    if (intent == "serie_temporal" and agg in {"max", "min"}
            and not re.search(r"\b(?:por|cada) (?:dia|hora|semana)\b", text.full)):
        intent = "resumen_metrica"
    low, high = bool(text.take(LOW)), bool(text.take(HIGH))

    if unknown := text.leftovers():
        return (f"No reconozco «{' '.join(unknown[:4])}» en los datos disponibles, así que prefiero "
                "no dar una cifra que podría ser incorrecta.")
    if intent in {"calidad_datos", "describir_datos"}:
        return intent, {}

    args: dict = {}
    if values:
        args["filtros"] = [{"columna": c, "valores": v} for c, v in values.items()]
    if periods and not (intent == "comparar" and len(periods) == 2):
        if len(periods) > 1:
            return "Encontré varias fechas. Para compararlas escribe, por ejemplo: «compara el 2 y el 9…»."
        args |= {"fecha_inicio": periods[0][0], "fecha_fin": periods[0][1]}
    if intent == "detectar_huecos":
        return intent, args

    if intent in {"lecturas_por_dia", "comparar_horarios"}:
        metric = metric if metric and a.metric(metric).kind == "column" else a.metric(None).name
        return intent, args | {"metrica": metric}

    args["metrica"] = metric or default_metric
    spec = a.schema.metrics[args["metrica"]]
    several = next((c for c, v in values.items() if len(v) > 1), None)
    ranked = low or high
    if agg and spec.kind == "column" and (agg not in {"max", "min"} or not (dimension or several)):
        args["calculo"] = agg
    if intent == "comparar" and len(periods) == 2:
        (args["inicio_a"], args["fin_a"]), (args["inicio_b"], args["fin_b"]) = periods
        return "comparar_periodos", args
    if intent == "detectar_anomalias":
        return intent, args
    if intent == "serie_temporal":
        by_hour = re.search(r"\bhora\b|\bcuando\b", text.full)
        args["frecuencia"] = "1h" if by_hour else "7D" if "semana" in text.full else "1D"
        return intent, args
    if dimension or several:
        return "ranking_por_dimension", args | {"dimension": dimension or several,
                                               "ascendente": low or agg == "min"}
    if ranked and agg not in {"max", "min"}:
        options = ", ".join(a.schema.dimensions.values()).lower() or "ningún grupo"
        return f"¿Más o menos según qué? Puedo comparar por: {options}, día u hora."
    if intent == "comparar":
        return "Para comparar necesito dos fechas o dos grupos."
    if not (metric or agg or values or periods):
        return "No identifiqué qué quieres consultar."
    return "resumen_metrica", args
