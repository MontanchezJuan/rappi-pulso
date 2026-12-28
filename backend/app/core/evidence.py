"""Cálculos que sustentan una investigación. Igual que analytics.py: solo Python produce cifras."""

import numpy as np
import pandas as pd

from .analytics import Analyzer, _number, _stamp

DAY = pd.Timedelta("1D")


def in_window(a: Analyzer, start, end) -> pd.DataFrame:
    times = a.data.frame[a.schema.time]
    return a.data.frame[(times >= start) & (times < end)]


def same_window(a: Analyzer, start, end) -> list[pd.DataFrame]:
    """El mismo tramo horario en los demás días, sin los que tienen lecturas incompletas."""
    times = a.data.frame[a.schema.time]
    step = max(1, int(np.ceil((end - start) / DAY)))
    first = -int((start - times.min()) / DAY) - 1
    last = int((times.max() - end) / DAY) + 1
    parts = []
    for k in range(first, last + 1):
        if k == 0 or k % step:
            continue
        part = in_window(a, start + k * DAY, end + k * DAY)
        if len(part):
            parts.append(part)
    if a.cadence(a.data.frame) is None or not parts:
        return parts
    usual = np.median([len(p) for p in parts])
    return [p for p in parts if len(p) >= 0.8 * usual]


def against_history(a: Analyzer, metric: str, start, end, dim: tuple[str, str] | None = None) -> dict | None:
    """Valor del tramo frente al mismo tramo de otros días. None si no hay al menos 4 días."""
    spec = a.metric(metric)

    def value(part: pd.DataFrame) -> float:
        if dim:
            part = part[part[dim[0]].astype("string") == dim[1]]
        return float(a.aggregate(part, spec, spec.agg)) if len(part) else np.nan

    observed = value(in_window(a, start, end))
    others = pd.Series([value(p) for p in same_window(a, start, end)], dtype=float).dropna()
    if np.isnan(observed) or len(others) < 4:
        return None
    usual = float(others.median())
    change = 100 * (observed - usual) / abs(usual) if usual else None
    return {
        "metrica": metric, "etiqueta": a.describe(spec, spec.agg)["etiqueta"], "unidad": spec.unit,
        "observado": _number(observed), "habitual": _number(usual), "diferencia": _number(observed - usual),
        "cambio_pct": _number(change, 1), "dias_comparados": len(others),
        "minimo_otros": _number(others.min()), "maximo_otros": _number(others.max()),
        "fuera_de_rango": bool(observed < others.min() or observed > others.max()),
        "relevante": bool(change is not None and abs(change) >= 100 * a.profile.anomaly_min_change
                          and (observed < others.min() or observed > others.max())),
    }


def completeness(a: Analyzer, start, end) -> dict | None:
    """Lecturas recibidas en el tramo frente a las habituales en ese horario."""
    if a.cadence(a.data.frame) is None:
        return None
    others = same_window(a, start, end)
    if not others:
        return None
    usual = float(np.median([len(p) for p in others]))
    received = len(in_window(a, start, end))
    return {"recibidas": received, "habituales": _number(usual),
            "completitud_pct": _number(100 * received / usual, 1)}


def by_group(a: Analyzer, metric: str, start, end, dimension: str) -> list[dict]:
    frame = a.data.frame
    groups = sorted(frame[dimension].dropna().astype(str).unique())
    rows = []
    for group in groups:
        row = against_history(a, metric, start, end, (dimension, group))
        if row:
            rows.append({"grupo": group} | {k: row[k] for k in (
                "observado", "habitual", "diferencia", "cambio_pct", "relevante")})
    return sorted(rows, key=lambda r: -abs(r["cambio_pct"] or 0))


def _usual_curve(a: Analyzer, metric: str, freq: pd.Timedelta, start, end) -> tuple[pd.Series, pd.Series]:
    """Serie observada y mediana por instante del día, sin usar los días del propio evento."""
    spec, time = a.metric(metric), a.schema.time
    frame = a.data.frame
    values = a.aggregate(frame, spec, spec.agg, frame[time].dt.floor(freq)).astype(float)
    days = values.index.normalize()
    reference = values[(days < start.normalize()) | (days > (end - freq).normalize())]
    slots = reference.groupby(reference.index - reference.index.normalize())
    return values, slots.median()[slots.count() >= 4]


def replay(a: Analyzer, metric: str, start, end, margin_hours: int = 10) -> dict | None:
    """Datos para repetir el incidente en pantalla, con el acumulado ya calculado."""
    cadence = a.cadence(a.data.frame)
    freq = max(cadence, pd.Timedelta("5min")) if cadence is not None else pd.Timedelta("1h")
    if freq > pd.Timedelta("1h"):
        return None
    margin = pd.Timedelta(hours=margin_hours)
    values, curve = _usual_curve(a, metric, freq, start, end)
    index = pd.date_range((start - margin).floor(freq), (end + margin).floor(freq), freq=freq)
    index = index[(index >= values.index.min()) & (index <= values.index.max())]
    if len(index) < 6 or len(index) > 1500:
        return None
    observed = values.reindex(index)
    expected = pd.Series(curve.reindex(index - index.normalize()).to_numpy(), index=index)
    spec = a.metric(metric)
    accumulated = None
    if spec.agg in {"sum", "count"}:
        inside = (index >= start) & (index < end)
        accumulated = (observed - expected).where(inside, 0).fillna(0).cumsum()
    return {
        "etiqueta": a.describe(spec, spec.agg)["etiqueta"], "unidad": spec.unit,
        "minutos": _number(freq.total_seconds() / 60), "inicio": _stamp(start), "fin": _stamp(end),
        "puntos": [[_stamp(t), _number(observed[t]), _number(expected[t]),
                    _number(accumulated[t], 0) if accumulated is not None else None] for t in index],
    }


def worst_point(a: Analyzer, metric: str, start, end, kind: str) -> dict | None:
    """Peor intervalo dentro del evento, con el mismo detalle que muestra la repetición."""
    data = replay(a, metric, start, end)
    if not data or data["minutos"] >= 60:
        return None
    rows = [(100 * (seen - usual) / abs(usual), moment, seen, usual)
            for moment, seen, usual, _ in data["puntos"]
            if data["inicio"] <= moment < data["fin"] and seen is not None and usual]
    if not rows:
        return None
    change, moment, seen, usual = (min if kind == "caída" else max)(rows)
    return {"momento": moment, "observado": seen, "habitual": usual, "cambio_pct": _number(change, 1),
            "minutos": data["minutos"], "unidad": data["unidad"]}


def impact(a: Analyzer, metric: str, start, end) -> float | None:
    """Diferencia total del evento. Es el mismo acumulado que se ve en la repetición."""
    data = replay(a, metric, start, end)
    if data:
        return data["puntos"][-1][3]
    row = against_history(a, metric, start, end)  # datos diarios: no hay repetición
    return row["diferencia"] if row else None


def recovery(a: Analyzer, metric: str, end, kind: str) -> dict | None:
    """Primera hora posterior en la que la métrica vuelve a estar a menos del 10 % de lo habitual."""
    freq = pd.Timedelta("1h")
    values, curve = _usual_curve(a, metric, freq, end, end + freq)
    later = values[values.index >= end].head(48)
    if later.empty:
        return None
    for moment, value in later.items():
        usual = curve.get(moment - moment.normalize())
        if usual is None or pd.isna(value) or not usual:
            continue
        if (value >= 0.9 * usual) if kind == "caída" else (value <= 1.1 * usual):
            return {"recuperado": True, "momento": _stamp(moment),
                    "horas": _number((moment - end).total_seconds() / 3600)}
    return {"recuperado": False, "horas_observadas": len(later)}


def group_profile(a: Analyzer, metric: str, dimension: str) -> pd.DataFrame:
    """Valor, mediana y tamaño de cada grupo. Base para detectar grupos atípicos."""
    spec, frame = a.metric(metric), a.data.frame
    grouped = frame.groupby(dimension, observed=True)
    table = pd.DataFrame({"valor": a.aggregate(frame, spec, spec.agg, dimension), "n": grouped.size()})
    if spec.kind == "column":
        table["mediana"] = grouped[spec.name].median()
    return table.dropna(subset=["valor"])
