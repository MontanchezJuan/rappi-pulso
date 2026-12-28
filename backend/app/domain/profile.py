"""PERFIL DEL NEGOCIO: el archivo que se adapta a cada caso.

Todo lo específico (nombres, unidades, reglas de validez, textos) vive aquí.
`core/` no sabe de qué trata el negocio. Si una columna mencionada aquí no
existe en los datos cargados, simplemente se ignora y se usa la inferencia.
"""

from dataclasses import dataclass, field, replace

import pandas as pd


@dataclass(frozen=True)
class Metric:
    """Una métrica: columna numérica, conteo de filas o razón entre dos columnas."""

    name: str
    label: str
    unit: str = ""
    agg: str = "mean"  # sum | mean | median | min | max | count | ratio
    kind: str = "column"  # column | count | ratio
    numerator: str = ""  # solo para ratio: suma(numerator) / suma(denominator)
    denominator: str = ""
    valid_min: float | None = None  # fuera de rango => se marca como faltante
    valid_max: float | None = None
    synonyms: tuple[str, ...] = ()
    allow_sum: bool = True


@dataclass(frozen=True)
class DomainProfile:
    title: str
    description: str
    metrics: tuple[Metric, ...] = ()
    dimension_labels: dict[str, str] = field(default_factory=dict)
    dimension_synonyms: dict[str, tuple[str, ...]] = field(default_factory=dict)
    # Forzar roles si la inferencia falla. Usa nombres normalizados (minúsculas_con_guion).
    time_column: str | None = None
    dimension_columns: tuple[str, ...] | None = None
    # Qué identifica una lectura. None => id, o tiempo + dimensiones.
    key_columns: tuple[str, ...] | None = None
    conflict_policy: str = "last"  # last | first | mean
    timezone: str = "America/Bogota"
    gap_factor: float = 3.0  # hueco = más de N veces la cadencia habitual
    gap_seconds: int | None = None  # si se especifica, tiene prioridad sobre gap_factor
    single_series: bool = False
    unavailable: tuple[str, ...] = ()
    anomaly_z: float = 4.0
    anomaly_min_change: float = 0.25  # ignora desvíos menores al 25 %
    chat_context: str = ""
    suggested_questions: tuple[str, ...] = ()
    # Investigador: a quién va la propuesta y con qué fuentes se podría buscar la causa.
    action_owner: str = "Equipo de operaciones"
    cause_sources: tuple[str, ...] = ("cambios en los sistemas", "eventos externos")


PROFILE = DomainProfile(
    title="Operación de domicilios",
    description="Datos sintéticos de una operación ficticia, medidos cada 30 minutos.",
    metrics=(
        Metric("pedidos", "Pedidos", agg="sum", valid_min=0,
               synonyms=("pedido", "ordenes", "orden")),
        Metric("cancelados", "Cancelados", agg="sum", valid_min=0,
               synonyms=("cancelado", "cancelaciones")),
        Metric("tiempo_entrega_min", "Tiempo de entrega", unit="min", agg="mean",
               valid_min=0, valid_max=240,
               synonyms=("tiempo de entrega", "entrega", "demora")),
        Metric("tasa_cancelacion", "Tasa de cancelación", unit="%", agg="ratio", kind="ratio",
               numerator="cancelados", denominator="pedidos",
               synonyms=("tasa de cancelacion", "porcentaje de cancelacion")),
    ),
    dimension_labels={"ciudad": "Ciudad", "categoria": "Categoría"},
    dimension_synonyms={"ciudad": ("ciudades",), "categoria": ("categorias",)},
    chat_context=(
        "Cada fila resume 30 minutos de una ciudad y una categoría. "
        "No hay información de tiendas, repartidores, clientes ni dinero."
    ),
    suggested_questions=(
        "¿Qué ciudad tuvo más pedidos?",
        "¿Hubo caídas o picos inusuales?",
        "¿Cuál fue la tasa de cancelación el 5 de febrero?",
        "¿Hay huecos en los datos?",
    ),
    cause_sources=("registros de la plataforma", "clima", "eventos en la ciudad"),
)


VISIBILITY = DomainProfile(
    title="Visibilidad de tiendas",
    description="Simulacro con una serie agregada de tiendas visibles. Hora de Colombia (UTC−5).",
    metrics=(Metric("valor", "Tiendas visibles", valid_min=0, allow_sum=False,
                    synonyms=("visibilidad", "disponibilidad", "tiendas", "tiendas disponibles")),),
    time_column="fecha_hora", key_columns=("fecha_hora",), dimension_columns=(),
    gap_seconds=60, single_series=True,
    unavailable=("tienda de", "tienda se", "comercio", "desconecto", "ciudad", "manizales",
                 "identificador", "por tienda", "porcentaje de disponibilidad"),
    chat_context=(
        "La serie muestra cuántas tiendas eran visibles en cada instante. "
        "Faltan identificadores por tienda, ciudades, el total de tiendas y eventos de conexión. "
        "Solo se pueden describir las mediciones agregadas. La causa requiere otra fuente."
    ),
    suggested_questions=(
        "¿Cuál fue el máximo y a qué hora se registró?",
        "¿Cuál fue el promedio de tiendas visibles?",
        "¿Cuántas lecturas en cero hubo?",
        "¿Qué día tuvo el mayor promedio en horarios comunes?",
        "¿Hay huecos en los datos?",
    ),
)


def choose_profile(frame: pd.DataFrame) -> DomainProfile:
    """Solo se activa el perfil del ensayo cuando coincide una única serie sintética."""
    required = {"fecha_hora", "valor", "metric_sf_metric"}
    if (required <= set(frame.columns)
            and frame["metric_sf_metric"].fillna("").eq("synthetic_monitoring_visible_stores").all()
            and all(frame[c].nunique(dropna=False) == 1
                    for c in frame if c not in {"fecha_hora", "valor", "_archivo"})):
        return VISIBILITY
    if any(m.name in frame.columns for m in PROFILE.metrics):
        return PROFILE
    return replace(PROFILE, title="Análisis de datos", metrics=(), chat_context="",
                   description="Columnas identificadas automáticamente.",
                   suggested_questions=("¿Qué datos hay?", "¿Hay huecos en los datos?",
                                        "¿Hubo caídas o picos inusuales?"))
