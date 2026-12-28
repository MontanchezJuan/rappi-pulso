"""Única fuente de cifras. El dashboard y el chat llaman exactamente a estos métodos.

Cada método devuelve un diccionario listo para JSON. Si no hay datos suficientes
devuelve {"suficiente": False, "motivo": "..."} en vez de inventar un número.
"""

from dataclasses import dataclass, field, replace

import numpy as np
import pandas as pd

from ..domain.profile import Metric
from .quality import Dataset

AGG_LABELS = {"sum": "Total", "mean": "Promedio", "median": "Mediana", "min": "Mínimo",
              "max": "Máximo", "count": "Conteo", "ratio": "Razón"}
FREQUENCIES = {"5min": "5 minutos", "15min": "15 minutos", "1h": "hora", "1D": "día", "7D": "semana"}
WEEKDAYS = ["lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo"]


class QueryError(ValueError):
    """Parámetro inválido; el mensaje se puede mostrar."""


@dataclass(frozen=True)
class Filters:
    start: str | None = None  # AAAA-MM-DD, incluido
    end: str | None = None  # AAAA-MM-DD, incluido
    dims: dict[str, list[str]] = field(default_factory=dict)

    def narrow(self, other: "Filters") -> "Filters":
        """Combina dos filtros: el resultado nunca es más amplio que el filtro activo."""
        dims = {k: list(v) for k, v in self.dims.items() if v}
        for column, values in other.dims.items():
            if values:
                dims[column] = ([v for v in values if v in dims[column]] or ["\0ninguno"]
                                if column in dims else list(values))
        return Filters(max(filter(None, (self.start, other.start)), default=None),
                       min(filter(None, (self.end, other.end)), default=None), dims)


def _number(value, digits: int = 2):
    if value is None or pd.isna(value):
        return None
    value = round(float(value), digits)
    return int(value) if value.is_integer() else value


def _stamp(value) -> str:
    stamp = pd.Timestamp(value)
    return stamp.strftime("%Y-%m-%d %H:%M:%S" if stamp.second else "%Y-%m-%d %H:%M")


def insufficient(reason: str) -> dict:
    return {"suficiente": False, "motivo": reason}


class Analyzer:
    def __init__(self, dataset: Dataset):
        self.data = dataset
        self.schema = dataset.schema
        self.profile = dataset.profile

    # ---------- piezas comunes ----------

    def metric(self, name: str | None) -> Metric:
        if name is None:
            return next(iter(self.schema.metrics.values()))
        if name not in self.schema.metrics:
            raise QueryError(f"No existe la métrica «{name}». Disponibles: "
                             + ", ".join(self.schema.metrics))
        return self.schema.metrics[name]

    def dimension(self, name: str) -> str:
        if name not in self.schema.dimensions:
            available = ", ".join(self.schema.dimensions) or "ninguna"
            raise QueryError(f"No se puede agrupar por «{name}». Disponibles: {available}.")
        return name

    def resolve_agg(self, metric: Metric, agg: str | None) -> str:
        if metric.kind != "column" or not agg:
            return metric.agg
        if agg == "sum" and not metric.allow_sum:
            raise QueryError("Esta métrica es una lectura instantánea. Usa promedio, mediana o extremos.")
        if agg not in {"sum", "mean", "median", "min", "max"}:
            raise QueryError(f"Cálculo no permitido: {agg}.")
        return agg

    def with_calculation(self, name: str | None, agg: str | None) -> "Analyzer":
        """Cambia el cálculo predeterminado solo para esta consulta, sin mutar los datos compartidos."""
        if not agg:
            return self
        metric = self.metric(name)
        view = replace(metric, agg=self.resolve_agg(metric, agg))
        schema = replace(self.schema, metrics=self.schema.metrics | {view.name: view})
        return Analyzer(replace(self.data, schema=schema))

    def select(self, filters: Filters) -> pd.DataFrame:
        frame, time = self.data.frame, self.schema.time
        mask = pd.Series(True, index=frame.index)
        try:
            if filters.start and time:
                mask &= frame[time] >= pd.Timestamp(filters.start)
            if filters.end and time:
                mask &= frame[time] < pd.Timestamp(filters.end) + pd.Timedelta(days=1)
        except ValueError as error:
            raise QueryError("Las fechas deben tener el formato AAAA-MM-DD.") from error
        for column, values in filters.dims.items():
            if values:
                mask &= frame[self.dimension(column)].astype("string").isin(values).fillna(False)
        return frame[mask.astype(bool)]

    def aggregate(self, frame: pd.DataFrame, metric: Metric, agg: str, by=None):
        """Agrega una métrica, total o por grupo. Es el único lugar donde se suma o promedia."""
        source = frame if by is None else frame.groupby(by, observed=True)
        if metric.kind == "count":
            return len(frame) if by is None else source.size()
        if metric.kind == "ratio":
            # Razón de sumas: promediar porcentajes de cada fila daría un resultado sesgado.
            top = source[metric.numerator].sum(min_count=1)
            bottom = source[metric.denominator].sum(min_count=1)
            if by is None:
                return np.nan if not bottom or pd.isna(bottom) else 100 * top / bottom
            return 100 * top / bottom.where(bottom != 0)
        column = source[metric.name]
        return column.sum(min_count=1) if agg == "sum" else getattr(column, agg)()

    def describe(self, metric: Metric, agg: str) -> dict:
        prefix = "" if metric.kind != "column" else AGG_LABELS[agg] + " de "
        label = metric.label if not prefix else prefix + metric.label.lower()
        return {"metrica": metric.name, "calculo": agg, "etiqueta": label, "unidad": metric.unit}

    def _empty(self) -> dict:
        return insufficient("No hay registros con los filtros y fechas indicados.")

    def cadence(self, frame: pd.DataFrame) -> pd.Timedelta | None:
        """Intervalo habitual entre lecturas; None si las filas no llegan a ritmo regular."""
        if not self.schema.time:
            return None
        diffs = pd.Series(frame[self.schema.time].unique()).sort_values().diff().dropna()
        if len(diffs) < 10:
            return None
        usual = diffs.mode().iloc[0]
        return usual if (diffs == usual).mean() >= 0.5 else None

    def auto_frequency(self, frame: pd.DataFrame) -> str:
        times = frame[self.schema.time]
        hours = (times.max() - times.min()).total_seconds() / 3600
        cadence = self.cadence(frame)
        step = cadence.total_seconds() / 3600 if cadence is not None else 0
        for freq, size in (("5min", 1 / 12), ("15min", 0.25), ("1h", 1), ("1D", 24)):
            if hours / size <= 400 and step <= size:
                return freq
        return "7D"

    def _buckets(self, frame, metric, agg, freq) -> pd.Series:
        """Serie completa: los intervalos sin registros quedan en NaN, nunca en cero."""
        time = self.schema.time
        values = self.aggregate(frame, metric, agg, frame[time].dt.floor(freq))
        index = pd.date_range(frame[time].min().floor(freq), frame[time].max().floor(freq), freq=freq)
        return values.reindex(index).astype(float)

    def _incomplete(self, frame, freq, index) -> pd.Series:
        """Intervalos con menos del 80 % de las lecturas habituales: su total no es comparable."""
        if self.cadence(frame) is None:
            return pd.Series(False, index=index)
        rows = frame.groupby(frame[self.schema.time].dt.floor(freq)).size().reindex(index)
        return rows < 0.8 * rows.median()

    def _sampling_noise(self, frame, metric, agg, freq, expected) -> pd.Series:
        """Azar esperable con cantidades pequeñas: pasar de 3 a 5 casos no es un incidente."""
        if agg in {"sum", "count"}:
            return np.sqrt(expected.abs())  # aproximación de Poisson
        if metric.kind == "ratio":
            base = frame[metric.denominator].groupby(
                frame[self.schema.time].dt.floor(freq)).sum().reindex(expected.index)
            share = (expected / 100).clip(0, 1)
            return 100 * np.sqrt(share * (1 - share) / base.where(base > 0))
        return pd.Series(0.0, index=expected.index)

    # ---------- análisis ----------

    def summary(self, metric: str | None = None, agg: str | None = None,
                filters: Filters = Filters()) -> dict:
        spec = self.metric(metric)
        agg = self.resolve_agg(spec, agg)
        frame = self.select(filters)
        if frame.empty:
            return self._empty()
        value = self.aggregate(frame, spec, agg)
        if pd.isna(value):
            return insufficient(f"No hay valores válidos de {spec.label.lower()} en esa selección.")
        result = {"suficiente": True, **self.describe(spec, agg), "valor": _number(value),
                  "registros": len(frame)}
        if spec.kind == "column":
            column = frame[spec.name]
            result |= {"validos": int(column.notna().sum()), "faltantes": int(column.isna().sum()),
                       "minimo": _number(column.min()), "maximo": _number(column.max()),
                       "mediana": _number(column.median()), "ceros": int(column.eq(0).sum())}
            if self.schema.time:
                # La tabla viene ordenada. En caso de empate mostramos la primera aparición.
                times = frame[self.schema.time]
                result |= {"momento_maximo": _stamp(times.loc[column.idxmax()]),
                           "momento_minimo": _stamp(times.loc[column.idxmin()])}
        if self.schema.time:
            times = frame[self.schema.time]
            result |= {"desde": _stamp(times.min()), "hasta": _stamp(times.max())}
        return result

    def timeseries(self, metric: str | None = None, agg: str | None = None,
                   freq: str | None = None, filters: Filters = Filters()) -> dict:
        if not self.schema.time:
            return insufficient("Los datos no tienen una columna de fecha.")
        spec = self.metric(metric)
        agg = self.resolve_agg(spec, agg)
        frame = self.select(filters)
        if frame.empty:
            return self._empty()
        freq = freq or self.auto_frequency(frame)
        if freq not in FREQUENCIES:
            raise QueryError(f"Frecuencia no permitida: {freq}.")
        span = frame[self.schema.time].max() - frame[self.schema.time].min()
        if span / pd.Timedelta(freq) > 5000:
            raise QueryError("El intervalo es demasiado fino para ese periodo.")
        values = self._buckets(frame, spec, agg, freq)
        if values.notna().sum() == 0:
            return insufficient(f"No hay valores válidos de {spec.label.lower()}.")
        partial = self._incomplete(frame, freq, values.index)

        def extreme(moment) -> dict:
            return {"momento": _stamp(moment), "valor": _number(values[moment]),
                    "incompleto": bool(partial[moment])}

        return {
            "suficiente": True, **self.describe(spec, agg),
            "frecuencia": freq, "frecuencia_etiqueta": FREQUENCIES[freq],
            "maximo": extreme(values.idxmax()), "minimo": extreme(values.idxmin()),
            "incompletos": [_stamp(t) for t in values.index[partial]][:50],
            "intervalos_sin_datos": int(values.isna().sum()),
            "puntos": [[_stamp(t), _number(v)] for t, v in values.items()],
        }

    def ranking(self, by: str, metric: str | None = None, agg: str | None = None,
                filters: Filters = Filters(), top: int = 12, ascending: bool = False) -> dict:
        by = self.dimension(by)
        spec = self.metric(metric)
        agg = self.resolve_agg(spec, agg)
        frame = self.select(filters)
        if frame.empty:
            return self._empty()
        values = self.aggregate(frame, spec, agg, by).dropna().sort_values(ascending=ascending)
        if values.empty:
            return insufficient("No hay valores válidos para comparar.")
        # La participación solo tiene sentido con cantidades que se suman.
        total = values.sum() if agg in {"sum", "count"} and values.min() >= 0 else 0
        rows = [{"grupo": str(k), "valor": _number(v),
                 "participacion": _number(100 * v / total, 1) if total else None}
                for k, v in values.head(max(1, min(top, 50))).items()]
        return {"suficiente": True, **self.describe(spec, agg), "dimension": by,
                "dimension_etiqueta": self.schema.dimensions[by],
                "orden": "menor a mayor" if ascending else "mayor a menor",
                "grupos_totales": len(values), "filas": rows}

    def compare(self, start_a: str, end_a: str, start_b: str, end_b: str,
                metric: str | None = None, agg: str | None = None,
                filters: Filters = Filters()) -> dict:
        if not self.schema.time:
            return insufficient("Los datos no tienen una columna de fecha.")
        a = self.summary(metric, agg, filters.narrow(Filters(start_a, end_a)))
        b = self.summary(metric, agg, filters.narrow(Filters(start_b, end_b)))
        for period, part in ((f"{start_a} a {end_a}", a), (f"{start_b} a {end_b}", b)):
            if not part["suficiente"]:
                return insufficient(f"Periodo {period}: {part['motivo']}")
        change = b["valor"] - a["valor"]
        return {
            "suficiente": True, **{k: a[k] for k in ("metrica", "calculo", "etiqueta", "unidad")},
            "periodo_a": {"desde": start_a, "hasta": end_a, "valor": a["valor"],
                          "registros": a["registros"]},
            "periodo_b": {"desde": start_b, "hasta": end_b, "valor": b["valor"],
                          "registros": b["registros"]},
            "diferencia": _number(change),
            "cambio_pct": _number(100 * change / abs(a["valor"]), 1) if a["valor"] else None,
        }

    def gaps(self, filters: Filters = Filters()) -> dict:
        """Periodos sin lecturas. Un cero registrado NO es un hueco."""
        if not self.schema.time:
            return insufficient("Los datos no tienen una columna de fecha.")
        frame = self.select(filters)
        if frame.empty:
            return self._empty()
        cadence = self.cadence(frame)
        if cadence is None:
            return insufficient("Las lecturas no llegan a un ritmo regular, así que no se puede "
                                "distinguir un hueco de una pausa normal.")
        times = pd.Series(frame[self.schema.time].unique()).sort_values().reset_index(drop=True)
        diffs = times.diff()
        rows = []
        threshold = (pd.Timedelta(seconds=self.profile.gap_seconds)
                     if self.profile.gap_seconds is not None else cadence * self.profile.gap_factor)
        for i in diffs[(diffs > threshold) & (diffs > cadence)].index:
            missing = diffs[i] - cadence
            rows.append({"desde": _stamp(times[i - 1] + cadence), "hasta": _stamp(times[i]),
                         "minutos": _number(missing.total_seconds() / 60),
                         "lecturas_faltantes": int(round(missing / cadence))})
        expected = int(round((times.iloc[-1] - times.iloc[0]) / cadence)) + 1
        return {"suficiente": True, "cadencia_min": _number(cadence.total_seconds() / 60, 3),
                "cadencia_seg": _number(cadence.total_seconds(), 3),
                "umbral_seg": _number(threshold.total_seconds(), 3),
                "saltos_menores": int(((diffs > cadence) & (diffs <= threshold)).sum()),
                "lecturas_esperadas": expected, "lecturas_recibidas": len(times),
                "cobertura_pct": _number(min(100, 100 * len(times) / expected)),
                "total": len(rows), "minutos_totales": _number(sum(r["minutos"] for r in rows)),
                "huecos": sorted(rows, key=lambda r: -r["minutos"])[:50]}

    def daily_readings(self, metric: str | None = None, filters: Filters = Filters()) -> dict:
        """Cobertura intradía de una serie única, limitada al tramo efectivamente observado."""
        spec, time = self.metric(metric), self.schema.time
        if not self.profile.single_series or not time or spec.kind != "column":
            return insufficient("El detalle requiere una sola serie temporal numérica.")
        frame = self.select(filters)
        if frame.empty:
            return self._empty()
        # Las horas modales sirven de referencia para detectar ventanas recortadas al filtrar.
        # No equivalen a un horario de operación confirmado.
        all_times = self.data.frame[time]
        bounds = all_times.groupby(all_times.dt.normalize()).agg(["min", "max"])
        start = bounds["min"].dt.time.mode().iloc[0]
        end = bounds["max"].dt.time.mode().iloc[0]
        cadence = self.cadence(self.data.frame)
        dates = frame[time].dt.normalize()
        # Una única lectura por instante. Solo se comparan las horas, minutos y segundos
        # que tienen valor en cada fecha observada, sin completar artificialmente los huecos.
        offsets = frame[time] - dates
        repetitions = offsets[frame[spec.name].notna()].value_counts()
        shared = repetitions[repetitions == dates.nunique()].index
        comparable = len(shared) > 0 and dates.nunique() >= 2
        common_means = {}
        if comparable:
            subset = frame[offsets.isin(shared)]
            common_means = self.aggregate(subset, spec, "mean", subset[time].dt.normalize())
        rows = []
        for day, part in frame.groupby(dates):
            times = part[time]
            first, last = times.iloc[0], times.iloc[-1]
            expected = int(round((last - first) / cadence)) + 1 if cadence is not None else None
            values = part[spec.name]
            rows.append({
                "desde": _stamp(first), "hasta": _stamp(last),
                "recortado": first.time() > start or last.time() < end,
                "registros": len(part), "ceros": int(values.eq(0).sum()),
                "sin_valor": int(values.isna().sum()),
                "ausentes": max(0, expected - len(part)) if expected is not None else None,
                "promedio": _number(self.aggregate(part, spec, "mean")),
                "promedio_comun": _number(common_means.get(day)),
                "maximo": _number(values.max()),
            })
        comparison = insufficient("Selecciona al menos dos fechas con mediciones a las mismas horas.")
        if comparable:
            comparison = {
                "suficiente": True, "por_dia": len(shared), "dias": len(rows),
                "inicio": str(shared.min()).split()[-1], "fin": str(shared.max()).split()[-1],
                "mayor": {"fecha": _stamp(common_means.idxmax())[:10],
                          "valor": _number(common_means.max())},
                "menor": {"fecha": _stamp(common_means.idxmin())[:10],
                          "valor": _number(common_means.min())},
            }
        return {"suficiente": True, "metrica": spec.name, "unidad": spec.unit, "dias": rows,
                "comparacion": comparison,
                "ceros": int(frame[spec.name].eq(0).sum()),
                "ventana_habitual": f"{start} a {end}"}

    def anomalies(self, metric: str | None = None, agg: str | None = None,
                  filters: Filters = Filters()) -> dict:
        """Calcula mediana y MAD por hora en el periodo, incluida la observación evaluada.

        Se excluyen los intervalos identificados como incompletos.
        """
        if not self.schema.time:
            return insufficient("Los datos no tienen una columna de fecha.")
        spec = self.metric(metric)
        agg = self.resolve_agg(spec, agg)
        frame = self.select(filters)
        if frame.empty:
            return self._empty()
        cadence = self.cadence(frame)
        hourly = (cadence <= pd.Timedelta("1h") if cadence is not None
                  else frame[self.schema.time].dt.hour.nunique() > 1)
        freq = "1h" if hourly else "1D"
        values = self._buckets(frame, spec, agg, freq)
        partial = self._incomplete(frame, freq, values.index)
        valid = values.where(~partial)
        slot = values.index.hour if hourly else np.zeros(len(values), dtype=int)
        groups = valid.groupby(slot)
        if groups.count().max() < 5:
            return insufficient("Se necesitan al menos 5 días de datos para saber qué es normal.")
        expected = groups.transform("median")
        deviation = valid - expected
        mad = 1.4826 * deviation.abs().groupby(slot).transform("median")
        noise = self._sampling_noise(frame, spec, agg, freq, expected)
        scale = np.maximum(np.maximum(mad, 0.05 * expected.abs()), noise).replace(0, np.nan)
        score = deviation / scale
        change = deviation / expected.abs().replace(0, np.nan)
        enough = groups.transform("count") >= 5
        flagged = ((score.abs() >= self.profile.anomaly_z) & enough
                   & (change.abs() >= self.profile.anomaly_min_change))

        events, step = [], pd.Timedelta(freq)
        for moment in values.index[flagged]:
            kind = "caída" if deviation[moment] < 0 else "pico"
            row = {"desde": moment, "hasta": moment + step, "tipo": kind, "peor": moment}
            last = events[-1] if events else None
            if last and last["hasta"] == moment and last["tipo"] == kind:
                last["hasta"] = moment + step  # horas seguidas forman un solo evento
                if abs(score[moment]) > abs(score[last["peor"]]):
                    last["peor"] = moment
            else:
                events.append(row)
        events.sort(key=lambda e: -abs(score[e["peor"]]))
        return {
            "suficiente": True, **self.describe(spec, agg), "frecuencia": freq,
            "total": len(events), "intervalos_incompletos_excluidos": int(partial.sum()),
            "criterio": (f"Desvío de al menos {100 * self.profile.anomaly_min_change:g} % y "
                         f"{self.profile.anomaly_z:g} desviaciones robustas frente a "
                         + ("la mediana de esa hora en el periodo" if hourly
                            else "la mediana diaria del periodo")),
            "eventos": [{
                "desde": _stamp(e["desde"]), "hasta": _stamp(e["hasta"]), "tipo": e["tipo"],
                "momento_mas_fuerte": _stamp(e["peor"]), "valor": _number(values[e["peor"]]),
                "esperado": _number(expected[e["peor"]]),
                "cambio_pct": _number(100 * change[e["peor"]], 1),
                "fuerza": _number(abs(score[e["peor"]]), 1),
            } for e in events[:20]],
            "esperado": [[_stamp(t), _number(v)] for t, v in expected.items()],
        }

    def heatmap(self, metric: str | None = None, agg: str | None = None,
                filters: Filters = Filters()) -> dict:
        """Valor típico por día de la semana y hora (promedio de los días observados)."""
        if not self.schema.time:
            return insufficient("Los datos no tienen una columna de fecha.")
        spec = self.metric(metric)
        agg = self.resolve_agg(spec, agg)
        frame = self.select(filters)
        if frame.empty:
            return self._empty()
        if frame[self.schema.time].dt.hour.nunique() < 2:
            return insufficient("Los datos no tienen detalle por hora.")
        hourly = self._buckets(frame, spec, agg, "1h").dropna()
        table = hourly.groupby([hourly.index.day_of_week, hourly.index.hour]).mean()
        return {"suficiente": True, **self.describe(spec, agg), "dias": WEEKDAYS,
                "celdas": [[int(h), int(d), _number(v)] for (d, h), v in table.items()]}

    def table(self, filters: Filters = Filters(), page: int = 1, size: int = 25) -> dict:
        frame = self.select(filters).drop(columns="_archivo")
        size, page = max(1, min(size, 200)), max(1, page)
        part = frame.iloc[(page - 1) * size: page * size]
        rows = [{k: None if pd.isna(v) else _stamp(v) if isinstance(v, pd.Timestamp)
                 else v.item() if hasattr(v, "item") else v for k, v in row.items()}
                for row in part.to_dict("records")]
        return {"total": len(frame), "pagina": page, "tamano": size,
                "columnas": list(frame.columns), "filas": rows}

    def overview(self) -> dict:
        """Qué contienen los datos: base de los filtros y del contexto del chat."""
        frame, schema = self.data.frame, self.schema
        result = {
            "suficiente": True, "registros": len(frame),
            "metricas": [{"nombre": m.name, "etiqueta": m.label, "unidad": m.unit,
                          "calculo": m.agg, "tipo": m.kind, "permite_suma": m.allow_sum}
                         for m in schema.metrics.values()],
            "dimensiones": [{"nombre": d, "etiqueta": label,
                             "valores": sorted(frame[d].dropna().astype(str).unique().tolist())}
                            for d, label in schema.dimensions.items()],
            "columna_tiempo": schema.time, "desde": None, "hasta": None,
        }
        if schema.time and len(frame):
            result |= {"desde": _stamp(frame[schema.time].min()),
                       "hasta": _stamp(frame[schema.time].max())}
        return result

    def quality(self) -> dict:
        return {"suficiente": True, **self.data.quality}
