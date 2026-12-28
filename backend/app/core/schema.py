"""Identificación de columnas: tiempo, métricas, dimensiones e identificador."""

import re
from dataclasses import dataclass

import pandas as pd

from ..domain.profile import DomainProfile, Metric
from .ingest import SOURCE, plain

TIME_HINT = re.compile(r"fecha|hora|date|time|timestamp|(^|_)(dia|day|ts)($|_)|created|updated")
ID_HINT = re.compile(r"(^|_)(id|uuid|codigo|code|sku)($|_)")
SUM_HINT = re.compile(r"pedido|orden|order|venta|sale|cantidad|total|monto|ingreso|revenue|count|"
                      r"unidades|cancel|gmv|costo|cost")
COUNT = Metric("registros", "Registros", agg="count", kind="count",
               synonyms=("registro", "filas", "fila", "lecturas", "mediciones"))
MAX_DIMENSION_VALUES = 60


@dataclass
class Schema:
    time: str | None
    metrics: dict[str, Metric]
    dimensions: dict[str, str]  # columna -> etiqueta
    id: str | None
    text: list[str]


def humanize(name: str) -> str:
    return name.replace("_", " ").capitalize()


def parse_numbers(series: pd.Series) -> pd.Series:
    """Convierte texto a número. Acepta $ y %, y '1.234,5' cuando la coma es decimal."""
    direct = pd.to_numeric(series, errors="coerce")
    present = series.notna()
    if not present.any() or direct[present].notna().mean() >= 0.98:
        return direct
    text = series.astype("string").str.replace(r"[\s$%]|COP|USD", "", regex=True)
    decimal_comma = text.str.contains(r",\d{1,2}$|\.\d{3},", regex=True).mean() > 0.05
    if decimal_comma:
        text = text.str.replace(".", "", regex=False).str.replace(",", ".", regex=False)
    else:
        text = text.str.replace(",", "", regex=False)
    cleaned = pd.to_numeric(text, errors="coerce").astype("float64")
    return cleaned if cleaned.notna().sum() > direct.notna().sum() else direct


def parse_times(series: pd.Series, timezone: str) -> pd.Series:
    """Devuelve hora local sin zona. Con zona explícita se convierte; sin ella se asume local."""
    numeric = pd.to_numeric(series, errors="coerce")
    if series.notna().any() and numeric[series.notna()].notna().mean() > 0.9:
        if not numeric.median() > 1e8:
            return pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
        unit = "ms" if numeric.median() > 1e11 else "s"
        parsed = pd.to_datetime(numeric, unit=unit, errors="coerce", utc=True)
        return parsed.dt.tz_convert(timezone).dt.tz_localize(None).astype("datetime64[ns]")

    text = series.astype("string").str.replace("GMT", "", regex=False)
    parts = text.str.extract(r"^(\d{1,2})[/-](\d{1,2})[/-]\d{4}").astype("float")
    # En Colombia 05/02 es 5 de febrero, salvo que el segundo número demuestre lo contrario.
    day_first = bool(parts[1].notna().any() and not (parts[1] > 12).any())
    has_zone = text.str.contains(r"(?:Z|[+-]\d{2}:?\d{2})$", regex=True).fillna(False).astype(bool)
    has_zone &= text.str.contains(":", regex=False).fillna(False).astype(bool)
    result = pd.Series(pd.NaT, index=series.index, dtype="datetime64[ns]")
    if (~has_zone).any():
        local = pd.to_datetime(text[~has_zone].astype("object"), errors="coerce", format="mixed",
                               dayfirst=day_first)
        result[~has_zone] = local.astype("datetime64[ns]")
    if has_zone.any():
        zoned = pd.to_datetime(text[has_zone].astype("object"), errors="coerce", format="mixed",
                               dayfirst=day_first, utc=True)
        result[has_zone] = zoned.dt.tz_convert(timezone).dt.tz_localize(None)
    return result


def _find_time(raw: pd.DataFrame, profile: DomainProfile) -> str | None:
    if profile.time_column in raw.columns:
        return profile.time_column
    columns = [c for c in raw.columns if c != SOURCE]
    for column in sorted(columns, key=lambda c: not TIME_HINT.search(c)):
        sample = raw[column].dropna().head(500)
        if sample.empty:
            continue
        hinted = bool(TIME_HINT.search(column))
        looks_like_date = sample.str.contains(r"\d[-/ ]\w+[-/ ]\d", regex=True).mean() > 0.8
        if not hinted and not looks_like_date:
            continue
        if parse_times(sample, profile.timezone).notna().mean() > 0.8:
            return column
    return None


def infer(raw: pd.DataFrame, profile: DomainProfile) -> tuple[pd.DataFrame, Schema, dict]:
    """Devuelve la tabla con tipos, el esquema y los valores que no se pudieron interpretar."""
    frame = raw.copy()
    invalid: dict[str, int] = {}
    time = _find_time(raw, profile)
    if time:
        frame[time] = parse_times(raw[time], profile.timezone)
        invalid[time] = int((raw[time].notna() & frame[time].isna()).sum())

    known = {m.name: m for m in profile.metrics}
    metrics: dict[str, Metric] = {}
    dimensions: dict[str, str] = {}
    identifier, text = None, []
    for column in raw.columns:
        if column in (SOURCE, time):
            continue
        values = raw[column].dropna()
        unique = values.nunique()
        numbers = parse_numbers(raw[column])
        numeric_share = numbers[raw[column].notna()].notna().mean() if len(values) else 0
        is_dimension = (column in profile.dimension_columns if profile.dimension_columns is not None
                        else 0 < unique <= MAX_DIMENSION_VALUES and unique <= max(len(values) / 2, 1))
        if ID_HINT.search(column) and column not in known:
            # Un id repetido (tienda_id) sirve para agrupar; uno casi único identifica la fila.
            if identifier is None and unique > 0.9 * len(raw):
                identifier = column
            elif is_dimension:
                dimensions[column] = profile.dimension_labels.get(column, humanize(column))
            else:
                text.append(column)
        elif column in known or numeric_share >= 0.8:
            frame[column] = numbers
            invalid[column] = int((raw[column].notna() & numbers.isna()).sum())
            metrics[column] = known.get(column) or Metric(
                column, humanize(column), agg="sum" if SUM_HINT.search(plain(column)) else "mean")
        elif is_dimension:
            dimensions[column] = profile.dimension_labels.get(column, humanize(column))
        else:
            text.append(column)

    for metric in profile.metrics:
        if metric.kind == "ratio" and {metric.numerator, metric.denominator} <= metrics.keys():
            metrics[metric.name] = metric
    metrics = {**{m: metrics[m] for m in known if m in metrics}, **metrics, COUNT.name: COUNT}
    return frame, Schema(time, metrics, dimensions, identifier, text), invalid
