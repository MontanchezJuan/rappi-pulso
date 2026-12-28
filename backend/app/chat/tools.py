"""Herramientas autorizadas del chat.

Gemini solo puede pedir una función de este registro. No ejecuta código ni SQL.
Los argumentos se validan aquí y los filtros activos se aplican siempre.
"""

from collections.abc import Callable
from dataclasses import dataclass

from ..core.analytics import FREQUENCIES, Analyzer, Filters, QueryError, insufficient

DATE = {"type": "string", "description": "Fecha AAAA-MM-DD"}


@dataclass(frozen=True)
class Tool:
    name: str
    label: str
    description: str
    params: tuple[str, ...]
    required: tuple[str, ...]
    run: Callable[[Analyzer, Filters, dict], dict]


def _without(result: dict, *keys: str) -> dict:
    return {k: v for k, v in result.items() if k not in keys}


def _series(a: Analyzer, f: Filters, args: dict) -> dict:
    result = a.timeseries(args.get("metrica"), args.get("calculo"), args.get("frecuencia"), f)
    # El modelo recibe pocos puntos: los extremos ya vienen calculados.
    if len(result.get("puntos", [])) > 60:
        result = _without(result, "puntos") | {"nota": "Serie larga: se resumen los extremos."}
    return result


def _shared_times(a: Analyzer, filters: Filters, metric: str) -> dict:
    data = a.daily_readings(metric, filters)
    return data.get("comparacion", data)


TOOLS = {tool.name: tool for tool in (
    Tool("describir_datos", "Descripción de los datos",
         "Qué métricas, dimensiones, valores y fechas contienen los datos.", (), (),
         lambda a, f, x: a.overview()),
    Tool("resumen_metrica", "Resumen de métrica",
         "Total, promedio, mediana o extremo de lecturas individuales. Usa max o min para el "
         "instante exacto de un extremo, antes de agrupar.",
         ("metrica", "calculo"), ("metrica",),
         lambda a, f, x: a.summary(x.get("metrica"), x.get("calculo"), f)),
    Tool("serie_temporal", "Serie en el tiempo",
         "Evolución por intervalo, con el momento del máximo y del mínimo. "
         "Sirve para '¿qué día u hora tuvo más o menos...?'.",
         ("metrica", "calculo", "frecuencia"), ("metrica",), _series),
    Tool("ranking_por_dimension", "Comparación por grupo",
         "Ordena los grupos de una dimensión según una métrica.",
         ("dimension", "metrica", "calculo", "ascendente"), ("dimension", "metrica"),
         lambda a, f, x: a.ranking(x["dimension"], x.get("metrica"), x.get("calculo"), f,
                                   ascending=x.get("ascendente", False))),
    Tool("comparar_periodos", "Comparación de periodos",
         "Compara una métrica entre el periodo A y el periodo B (cambio de A hacia B).",
         ("metrica", "calculo", "inicio_a", "fin_a", "inicio_b", "fin_b"),
         ("metrica", "inicio_a", "fin_a", "inicio_b", "fin_b"),
         lambda a, f, x: a.compare(x["inicio_a"], x["fin_a"], x["inicio_b"], x["fin_b"],
                                   x.get("metrica"), x.get("calculo"), f)),
    Tool("detectar_anomalias", "Detección de anomalías",
         "Caídas y picos inusuales de una métrica frente a la mediana de esa hora.",
         ("metrica", "calculo"), ("metrica",),
         lambda a, f, x: _without(a.anomalies(x.get("metrica"), x.get("calculo"), f), "esperado")),
    Tool("comparar_horarios", "Comparación en horarios comunes",
         "Compara días con los mismos instantes válidos. Calcula el mayor y menor promedio comparable.",
         ("metrica",), ("metrica",),
         lambda a, f, x: _shared_times(a, f, x["metrica"])),
    Tool("lecturas_por_dia", "Lecturas por día",
         "Ceros medidos, ausencias entre primera y última lectura y días recortados. "
         "Permite distinguir ceros de huecos y explicar la comparabilidad del último día.",
         ("metrica",), ("metrica",), lambda a, f, x: a.daily_readings(x["metrica"], f)),
    Tool("detectar_huecos", "Detección de huecos",
         "Periodos en los que no llegó ninguna lectura (distinto de lecturas en cero).", (), (),
         lambda a, f, x: a.gaps(f)),
    Tool("calidad_datos", "Calidad de los datos",
         "Duplicados, conflictos, faltantes y valores inválidos de toda la carga.", (), (),
         lambda a, f, x: _without(a.quality(), "archivos", "ejemplos_conflicto", "avisos")),
)}
# Estas dos describen la carga completa, así que no dependen de los filtros.
UNFILTERED = {"describir_datos", "calidad_datos"}


def parameters(tool: Tool, a: Analyzer) -> dict:
    """Esquema JSON con las métricas y dimensiones reales, para que el modelo no invente nombres."""
    options = {
        "metrica": {"type": "string", "enum": list(a.schema.metrics)},
        "calculo": {"type": "string", "enum": ["sum", "mean", "median", "min", "max"],
                    "description": "Omitir para usar el cálculo habitual de la métrica."},
        "frecuencia": {"type": "string", "enum": list(FREQUENCIES)},
        "ascendente": {"type": "boolean", "description": "true para ver primero los menores"},
        "inicio_a": DATE, "fin_a": DATE, "inicio_b": DATE, "fin_b": DATE,
    }
    if a.schema.dimensions:
        options["dimension"] = {"type": "string", "enum": list(a.schema.dimensions)}
    properties = {p: options[p] for p in tool.params if p in options}
    if tool.name not in UNFILTERED:
        if a.schema.time:
            properties |= {"fecha_inicio": DATE, "fecha_fin": DATE}
        if a.schema.dimensions:
            properties["filtros"] = {
                "type": "array", "description": "Limita a valores concretos de una dimensión.",
                "items": {"type": "object", "required": ["columna", "valores"], "properties": {
                    "columna": {"type": "string", "enum": list(a.schema.dimensions)},
                    "valores": {"type": "array", "items": {"type": "string"}}}}}
    return {"type": "object", "properties": properties, "required": list(tool.required)}


def available(a: Analyzer) -> list[Tool]:
    return [t for t in TOOLS.values()
            if ("dimension" not in t.required or a.schema.dimensions)
            and (t.name not in {"lecturas_por_dia", "comparar_horarios"} or a.profile.single_series)]


def _validate(tool: Tool, a: Analyzer, args: dict) -> None:
    schema = parameters(tool, a)
    kinds = {"string": str, "boolean": bool, "array": list}
    for name in schema["required"]:
        if args.get(name) in (None, ""):
            raise QueryError(f"Falta el parámetro «{name}».")
    for name, value in args.items():
        rule = schema["properties"].get(name)
        if rule is None:
            raise QueryError(f"Parámetro no permitido: «{name}».")
        if not isinstance(value, kinds[rule["type"]]):
            raise QueryError(f"El parámetro «{name}» tiene un tipo inválido.")
        if "enum" in rule and value not in rule["enum"]:
            raise QueryError(f"«{value}» no existe en los datos. "
                             f"Opciones: {', '.join(rule['enum'])}.")


def execute(name: str, args: dict, a: Analyzer, active: Filters) -> dict:
    """Valida, aplica los filtros activos y ejecuta. Nunca lanza errores hacia el modelo."""
    tool = TOOLS.get(name)
    if tool is None:
        return insufficient(f"La función «{name}» no está autorizada.")
    args = {k: v for k, v in args.items() if v is not None}
    try:
        _validate(tool, a, args)
        dims: dict[str, list[str]] = {}
        for item in args.get("filtros", []):
            if not isinstance(item, dict) or not isinstance(item.get("valores"), list):
                raise QueryError("El filtro debe indicar columna y valores.")
            column = a.dimension(str(item.get("columna")))
            known = set(a.data.frame[column].dropna().astype(str))
            values = [str(v) for v in item["valores"]]
            if unknown := [v for v in values if v not in known]:
                raise QueryError(f"No hay datos de {', '.join(unknown)} en "
                                 f"{a.schema.dimensions[column].lower()}.")
            dims[column] = values
        extra = Filters(args.get("fecha_inicio"), args.get("fecha_fin"), dims)
        filters = active if tool.name in UNFILTERED else active.narrow(extra)
        result = tool.run(a, filters, args)
    except QueryError as error:
        return insufficient(str(error))
    if tool.name not in UNFILTERED:
        result = result | {"filtros_aplicados": {
            "desde": filters.start, "hasta": filters.end,
            **{k: [v for v in vs if v != "\0ninguno"] for k, vs in filters.dims.items()}}}
        if not result["suficiente"] and active != Filters() and extra != Filters():
            result["motivo"] += " Revisa los filtros activos: la respuesta siempre los respeta."
    return result
