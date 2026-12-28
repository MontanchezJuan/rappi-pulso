"""Todos los cálculos. El dashboard, el chat y el simulador llaman a estas mismas funciones."""

from dataclasses import dataclass
from datetime import date

import numpy as np

from .series import MIN_HISTORY, SLOTS, STEP, Series

MIN_COVERAGE = 90.0  # decisión de diseño: con menos lecturas no se diagnostica toda la franja
DAY_START = "06:30"  # el monitor arranca hacia las 06:11 todos los días; antes no hay lecturas
WEEKDAYS = ("lunes", "martes", "miércoles", "jueves", "viernes", "sábado", "domingo")


class QueryError(ValueError):
    """Parámetros que no se pueden calcular. El mensaje se muestra al usuario."""


def clock(slot: int) -> str:
    second = int(slot) * STEP
    return f"{second // 3600:02d}:{second // 60 % 60:02d}:{second % 60:02d}"


def to_slot(text: str) -> int:
    try:
        hour, minute = (int(x) for x in text.split(":")[:2])
    except ValueError as error:
        raise QueryError(f"Hora no válida: {text}") from error
    if not (0 <= hour <= 24 and 0 <= minute < 60) or hour * 60 + minute > 1440:
        raise QueryError(f"Hora no válida: {text}")
    return (hour * 3600 + minute * 60) // STEP


def rounded(value: float, digits: int = 2) -> float | None:
    return None if np.isnan(value) else round(float(value), digits)


def change(value: float, reference: float) -> float | None:
    return rounded(100 * (value / reference - 1))


@dataclass(frozen=True)
class Window:
    """Un día (o todos) y una franja horaria. Incluye el inicio y excluye el final."""

    day: str | None = None
    start: str = "00:00"
    end: str = "24:00"

    def resolve(self, s: Series) -> tuple[slice, slice]:
        a, b = to_slot(self.start), to_slot(self.end)
        if a >= b:
            raise QueryError("La hora final debe ser posterior a la inicial.")
        return self.rows(s), slice(a, b)

    def rows(self, s: Series) -> slice:
        if self.day is None:
            return slice(0, len(s.days))
        try:
            index = s.days.index(date.fromisoformat(self.day))
        except ValueError as error:
            raise QueryError(f"La muestra va del {s.days[0]} al {s.days[-1]}.") from error
        return slice(index, index + 1)

    def public(self) -> dict:
        return {"dia": self.day, "desde": self.start, "hasta": self.end}


def _inside_sample(s: Series, rows: slice, cols: slice) -> np.ndarray:
    """Qué instantes de la ventana caen entre la primera y la última lectura del archivo."""
    seen = np.flatnonzero(~np.isnan(s.observed).ravel())
    index = np.arange(s.observed.size).reshape(s.observed.shape)[rows, cols]
    return (index >= seen[0]) & (index <= seen[-1])


def coverage(s: Series, w: Window) -> dict:
    rows, cols = w.resolve(s)
    present = ~np.isnan(s.observed[rows, cols])
    inside = _inside_sample(s, rows, cols)
    # Al mirar todo el período no se exigen lecturas de antes ni después del archivo.
    expected = int(inside.sum()) if w.day is None else present.size
    count = int(present.sum())
    gaps = []
    for r, line in enumerate(present):
        for a, b in _runs(~line & inside[r]):
            gaps.append({"dia": str(s.days[rows.start + r]), "desde": clock(cols.start + a),
                         "hasta": clock(cols.start + b), "faltan": int(b - a),
                         "minutos": round((b - a) * STEP / 60, 1)})
    percent = round(100 * count / expected, 2) if expected else 0.0
    return {"lecturas": count, "esperadas": expected, "cobertura_pct": percent,
            "suficiente": percent >= MIN_COVERAGE, "minimo_exigido_pct": MIN_COVERAGE,
            "fuera_de_muestra": int((~inside).sum()) if w.day else 0,
            "huecos_total": len(gaps),
            "huecos": sorted(gaps, key=lambda g: -g["faltan"])[:12]}


def _runs(mask: np.ndarray) -> list[tuple[int, int]]:
    """Tramos continuos en True, como pares [inicio, fin)."""
    edges = np.flatnonzero(np.diff(np.concatenate(([0], mask.astype(int), [0]))))
    return list(zip(edges[::2].tolist(), edges[1::2].tolist(), strict=True))


def _point(s: Series, row: int, slot: int) -> dict:
    value, reference = s.observed[row, slot], s.reference[row, slot]
    return {"dia": str(s.days[row]), "hora": clock(slot), "valor": rounded(value),
            "referencia": rounded(reference, 1), "variacion_pct": change(value, reference),
            "dias_previos": int(s.history[row, slot])}


def extreme(s: Series, w: Window, kind: str = "minimo", by: str = "valor") -> dict | None:
    """Lectura más alta o más baja, por valor o por distancia a su referencia."""
    rows, cols = w.resolve(s)
    data = s.observed[rows, cols]
    if by == "variacion":
        data = data / s.reference[rows, cols] - 1
    if np.isnan(data).all():
        return None
    position = np.nanargmin(data) if kind == "minimo" else np.nanargmax(data)
    r, c = np.unravel_index(position, data.shape)
    return _point(s, rows.start + int(r), cols.start + int(c))


def compare_to_reference(s: Series, w: Window) -> dict:
    """Media observada contra media de referencias, solo donde existen ambas."""
    rows, cols = w.resolve(s)
    observed, reference = s.observed[rows, cols], s.reference[rows, cols]
    pairs = ~np.isnan(observed) & ~np.isnan(reference)
    count = int(pairs.sum())
    cover = coverage(s, w)
    result = {"pares": count, "media_observada": None, "media_referencia": None,
              "variacion_pct": None, "motivo": None}
    if not cover["suficiente"]:
        return result | {"motivo": "cobertura parcial"}
    if count < cover["esperadas"] * MIN_COVERAGE / 100:
        return result | {"motivo": f"menos de {MIN_HISTORY} días previos para comparar"}
    mean, base = observed[pairs].mean(), reference[pairs].mean()
    return result | {"media_observada": rounded(mean), "media_referencia": rounded(base),
                     "variacion_pct": change(mean, base)}


def summary(s: Series, w: Window) -> dict:
    rows, cols = w.resolve(s)
    data = s.observed[rows, cols]
    empty = np.isnan(data).all()
    return {"ventana": w.public(), "cobertura": coverage(s, w),
            "media": None if empty else rounded(np.nanmean(data)),
            "minimo": extreme(s, w), "maximo": extreme(s, w, "maximo"),
            "peor": extreme(s, w, "minimo", "variacion"),
            "ceros": int((data == 0).sum()), "comparacion": compare_to_reference(s, w)}


def hours(s: Series, view: Window | None = None) -> list[dict]:
    """Una fila por hora, recortada a la vista: alimenta el mapa de días y la tabla."""
    view = view or Window()
    _, span = view.resolve(s)
    result = []
    for d in ([view.day] if view.day else [str(x) for x in s.days]):
        for h in range(span.start // 360, -(-span.stop // 360)):
            start, end = max(span.start, h * 360), min(span.stop, (h + 1) * 360)
            w = Window(d, clock(start)[:5], clock(end)[:5])
            rows, cols = w.resolve(s)
            data = s.observed[rows, cols]
            count = int((~np.isnan(data)).sum())
            comparison = compare_to_reference(s, w)
            inside = bool(_inside_sample(s, rows, cols).any())
            result.append({
                "dia": d, "hora": h, "desde": w.start, "hasta": w.end, "lecturas": count, "esperadas": data.size,
                "cobertura_pct": round(100 * count / data.size, 1), "en_muestra": inside,
                "media": rounded(np.nanmean(data), 0) if count else None,
                "minimo": rounded(np.nanmin(data)) if count else None,
                "variacion_pct": comparison["variacion_pct"], "motivo": comparison["motivo"]})
    return result


def compare_days(s: Series, day_a: str, day_b: str, start: str, end: str) -> dict:
    """Dos días en la misma franja, usando solo los segundos presentes en ambos."""
    a, b = Window(day_a, start, end), Window(day_b, start, end)
    (row_a, cols), (row_b, _) = a.resolve(s), b.resolve(s)
    x, y = s.observed[row_a, cols][0], s.observed[row_b, cols][0]
    both = ~np.isnan(x) & ~np.isnan(y)
    enough = 100 * both.sum() / both.size >= MIN_COVERAGE
    return {"dia_a": day_a, "dia_b": day_b, "desde": start, "hasta": end, "pares": int(both.sum()),
            "esperadas": both.size, "suficiente": bool(enough),
            "media_a": rounded(x[both].mean()) if enough else None,
            "media_b": rounded(y[both].mean()) if enough else None,
            "variacion_pct": change(x[both].mean(), y[both].mean()) if enough else None}


# --- ¿Cuándo habría avisado? ---------------------------------------------------------------

def alerts(s: Series, row: int, cols: slice, threshold: float, seconds: int,
           reference: np.ndarray | None = None) -> list[tuple[int, int, int]]:
    """Tramos que suenan: (cruce, aviso, última lectura). Un hueco o una lectura sin referencia corta el tramo."""
    observed = s.observed[row, cols]
    reference = s.reference[row, cols] if reference is None else reference
    # Umbral inclusivo; se multiplica para evitar errores de redondeo al dividir. NaN da False.
    below = 100 * observed <= (100 - threshold) * reference
    steps = seconds // STEP  # 60 s = 6 pasos = 7 lecturas seguidas
    return [(cols.start + a, cols.start + a + steps, cols.start + b - 1) for a, b in _runs(below) if b - a > steps]


def comparable_days(s: Series, cols: slice) -> list[int]:
    """Días con lecturas y referencia suficientes en la franja."""
    both = ~np.isnan(s.observed[:, cols]) & ~np.isnan(s.reference[:, cols])
    return np.flatnonzero(100 * both.mean(axis=1) >= MIN_COVERAGE).tolist()


def alerts_last_week(s: Series, row: int, cols: slice, threshold: float, seconds: int) -> int | None:
    """La misma regla contra el mismo día de la semana anterior. None si no hay con qué comparar."""
    if row < 7:
        return None
    previous = s.observed[row - 7, cols]
    both = ~np.isnan(s.observed[row, cols]) & ~np.isnan(previous)
    if 100 * both.mean() < MIN_COVERAGE:
        return None
    return len(alerts(s, row, cols, threshold, seconds, previous))


def simulate(s: Series, w: Window, threshold: float = 20, seconds: int = 60) -> dict:
    if w.day is None:
        raise QueryError("Elige un día para simular la alerta.")
    if not 10 <= threshold <= 80:
        raise QueryError("La caída mínima debe estar entre 10 % y 80 %.")
    if seconds not in (30, 60, 120, 300):
        raise QueryError("La duración puede ser 30, 60, 120 o 300 segundos.")
    rows, cols = w.resolve(s)
    row = rows.start
    days = comparable_days(s, cols)
    base = {"ventana": w.public(), "umbral_pct": threshold, "duracion_s": seconds,
            "suficiente": row in days, "avisos": [], "primer_cruce": None, "primer_aviso": None,
            "cruce": None, "aviso": None, "avisos_previos": 0,
            "peor": extreme(s, w, "minimo", "variacion"), "antes_del_peor_s": None,
            "por_dia": [{"dia": str(s.days[d]), "avisos": len(alerts(s, d, cols, threshold, seconds)),
                         "avisos_semana_anterior": alerts_last_week(s, d, cols, threshold, seconds)}
                        for d in days]}
    base["total_avisos"] = sum(d["avisos"] for d in base["por_dia"])
    base["dias_comparables"] = len(days)
    if row not in days:
        return base | {"motivo": "En esa franja faltan lecturas o días previos para comparar."}
    found = alerts(s, row, cols, threshold, seconds)
    base["avisos"] = [{"cruce": clock(a), "aviso": clock(b)} for a, b, _ in found]
    if found:
        worst = to_slot(base["peor"]["hora"]) + int(base["peor"]["hora"][6:]) // STEP
        # Se muestra el aviso de la caída más fuerte; antes pudo haber otros sin relación con ella.
        k = next((i for i, (a, _, b) in enumerate(found) if a <= worst <= b), None)
        cross, fire, _ = found[k or 0]
        base |= {"primer_cruce": clock(found[0][0]), "primer_aviso": clock(found[0][1]),
                 "cruce": clock(cross), "aviso": clock(fire), "avisos_previos": k or 0,
                 "antes_del_peor_s": None if k is None else (worst - fire) * STEP}
    return base


def sensitivity(s: Series, w: Window, seconds: int = 60) -> list[dict]:
    """Qué se gana y qué se pierde con cada umbral, de 10 % a 80 %."""
    rows, cols = w.resolve(s)
    days, result = comparable_days(s, cols), []
    for threshold in range(10, 81):
        found = {d: alerts(s, d, cols, threshold, seconds) for d in days}
        today = found.get(rows.start) or []
        result.append({"umbral": threshold, "avisos": sum(map(len, found.values())),
                       "primer_aviso": clock(today[0][1]) if today else None})
    return result


def curve(s: Series, w: Window) -> dict:
    """Serie para la gráfica. Los huecos viajan como null para que la línea se corte."""
    rows, cols = w.resolve(s)

    def plain(block: np.ndarray) -> list:
        return [None if np.isnan(v) else int(round(v)) for v in block.ravel()]

    return {"ventana": w.public(), "dias": [str(d) for d in s.days[rows]], "paso_s": STEP,
            "desde_s": cols.start * STEP, "por_dia": cols.stop - cols.start,
            "observado": plain(s.observed[rows, cols]), "referencia": plain(s.reference[rows, cols])}


__all__ = ["SLOTS", "Window", "QueryError"]
