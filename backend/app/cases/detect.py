"""Encuentra señales que merecen una investigación. No concluye nada todavía."""

from dataclasses import dataclass, field

import pandas as pd

from ..chat.wording import date, number
from ..core import evidence
from ..core.analytics import Analyzer

MAX_CASES = 5


@dataclass
class Case:
    id: str
    kind: str  # evento | hueco | grupo
    title: str
    signal: str
    metric: str
    strength: float
    start: pd.Timestamp | None = None
    end: pd.Timestamp | None = None
    direction: str = ""  # caída | pico
    dimension: str = ""
    group: str = ""
    extra: dict = field(default_factory=dict)


def _events(a: Analyzer) -> list[Case]:
    names = [n for n, m in a.schema.metrics.items()
             if m.kind != "count" or a.cadence(a.data.frame) is None]
    clusters: list[list[tuple[int, str, dict]]] = []
    for order, name in enumerate(names):
        result = a.anomalies(name)
        for event in result.get("eventos", []):
            item = (order, name, event)
            # Señales de distintas métricas que coinciden en el tiempo son un solo caso.
            for cluster in clusters:
                if any(event["desde"] < e["hasta"] and e["desde"] < event["hasta"] for _, _, e in cluster):
                    cluster.append(item)
                    break
            else:
                clusters.append([item])
    cases = []
    for cluster in clusters:
        _, name, event = min(cluster, key=lambda x: (x[0], -x[2]["fuerza"]))
        spec = a.metric(name)
        label = a.describe(spec, spec.agg)["etiqueta"]
        hourly = event["desde"][11:] != "00:00" or event["hasta"][11:] != "00:00"
        cases.append(Case(
            id=f"evento-{name}-{event['desde'].replace(' ', 'T').replace(':', '')}", kind="evento",
            title=f"{event['tipo'].capitalize()} de {number(abs(event['cambio_pct']), '%')} en "
                  f"{spec.label.lower()}",
            signal=f"{label}: {number(event['valor'], spec.unit)} el "
                   f"{date(event['momento_mas_fuerte'], hourly)}, frente a "
                   f"{number(event['esperado'], spec.unit)} habituales.",
            metric=name, strength=max(e["fuerza"] for _, _, e in cluster) + 3 * (len(cluster) - 1),
            start=pd.Timestamp(event["desde"]), end=pd.Timestamp(event["hasta"]),
            direction=event["tipo"], extra={"evento": event}))
    return cases


def _gaps(a: Analyzer) -> list[Case]:
    result = a.gaps()
    if not result["suficiente"]:
        return []
    metric = next(iter(a.schema.metrics))
    cases = []
    for gap in result["huecos"]:
        same_hour = sum(abs(_minute(g["desde"]) - _minute(gap["desde"])) <= 60 for g in result["huecos"])
        if same_hour >= 3:
            continue  # una pausa que se repite a la misma hora no es un incidente aislado
        cases.append(Case(
            id=f"hueco-{gap['desde'].replace(' ', 'T').replace(':', '')}", kind="hueco",
            title=f"{_length(gap['minutos'])} sin datos",
            signal=f"No llegaron lecturas desde el {date(gap['desde'])} hasta el {date(gap['hasta'])}.",
            metric=metric, strength=min(gap["minutos"] / 60, 6),
            start=pd.Timestamp(gap["desde"]), end=pd.Timestamp(gap["hasta"]), extra={"hueco": gap}))
    return cases[:2]


def _minute(stamp: str) -> int:
    return int(stamp[11:13]) * 60 + int(stamp[14:16])


def _length(minutes: float) -> str:
    return number(round(minutes / 60, 1), "horas") if minutes >= 120 else number(minutes, "minutos")


def _groups(a: Analyzer) -> list[Case]:
    """Grupos muy distintos a los demás. Es la señal disponible cuando no hay fechas."""
    cases = []
    for dimension, label in a.schema.dimensions.items():
        for name, spec in a.schema.metrics.items():
            if spec.kind == "count" or spec.agg not in {"mean", "median", "ratio"}:
                continue  # comparar totales solo mostraría qué grupo es más grande
            table = evidence.group_profile(a, name, dimension)
            if len(table) < 5:
                continue
            usual = table["valor"].median()
            deviation = table["valor"] - usual
            scale = max(1.4826 * deviation.abs().median(), 0.05 * abs(usual))
            if not scale or not usual:
                continue
            score = (deviation / scale).abs()
            group = score.idxmax()
            change = 100 * deviation[group] / abs(usual)
            if score[group] < a.profile.anomaly_z or abs(change) < 100 * a.profile.anomaly_min_change:
                continue
            value = round(float(table.loc[group, "valor"]), 2)
            side = "por encima" if change > 0 else "por debajo"
            cases.append(Case(
                id=f"grupo-{dimension}-{name}", kind="grupo",
                title=f"{group}: {spec.label.lower()} {side} del resto",
                signal=f"{a.describe(spec, spec.agg)['etiqueta']} de {group}: {number(value, spec.unit)}, "
                       f"frente a {number(round(float(usual), 2), spec.unit)} "
                       f"en el grupo típico de {label.lower()}.",
                metric=name, strength=float(score[group]), direction="pico" if change > 0 else "caída",
                dimension=dimension, group=str(group),
                extra={"valor": value, "tipico": round(float(usual), 2), "cambio_pct": round(change, 1)}))
    # Un mismo grupo puede destacar en varias métricas: queda la más fuerte y una prueba revisa las demás.
    best: dict[tuple[str, str], Case] = {}
    for case in sorted(cases, key=lambda c: -c.strength):
        best.setdefault((case.dimension, case.group), case)
    return list(best.values())[:2]


def find_cases(a: Analyzer) -> list[Case]:
    cases = [*_events(a), *_gaps(a), *_groups(a)]
    return sorted(cases, key=lambda c: -c.strength)[:MAX_CASES]
