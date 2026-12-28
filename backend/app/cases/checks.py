"""Pruebas que puede ejecutar el Investigador.

Cada prueba responde una pregunta con cifras de Python y un veredicto: «si», «no» o «incierto».
El agente elige el orden; no puede cambiar el resultado de ninguna.
"""

from collections.abc import Callable
from dataclasses import dataclass

import pandas as pd

from ..chat.wording import date, number
from ..core import evidence
from ..core.analytics import Analyzer
from .detect import Case


@dataclass(frozen=True)
class Check:
    name: str
    question: str
    why: str  # motivo por defecto, si no lo explica el agente
    run: Callable[[Analyzer, Case], dict]


def _result(verdict: str, answer: str, finding: str, rows: list[dict] | None = None, **data) -> dict:
    return {"veredicto": verdict, "respuesta": answer, "hallazgo": finding,
            "tabla": rows or [], "datos": data}


def _change(value) -> str:
    return "sin referencia" if value is None else f"{'+' if value > 0 else ''}{number(value, '%')}"


# ---------- eventos ----------

def _complete(a: Analyzer, c: Case) -> dict:
    data = evidence.completeness(a, c.start, c.end)
    if data is None:
        return _result("incierto", "No se puede comprobar",
                       "Los registros no llegan a un ritmo regular, así que no se sabe cuántos faltan.")
    text = (f"Llegaron {number(data['recibidas'])} lecturas; lo habitual en ese horario son "
            f"{number(data['habituales'])}.")
    if data["completitud_pct"] >= 95:
        return _result("si", "No faltan datos",
                       text + " El cambio no se explica por lecturas ausentes.", **data)
    if data["completitud_pct"] < 80:
        return _result("no", "Faltan datos", text + " El cambio puede deberse a esa ausencia.", **data)
    return _result("incierto", "Datos casi completos", text + " Conviene interpretarlo con cautela.", **data)


def _rarity(a: Analyzer, c: Case) -> dict:
    data = evidence.against_history(a, c.metric, c.start, c.end)
    if data is None:
        return _result("incierto", "Falta historia", "Hay menos de 4 días comparables en ese horario.")
    unit = data["unidad"]
    text = (f"En todo el tramo fue {number(data['observado'], unit)}. En los otros {data['dias_comparados']} "
            f"días estuvo entre {number(data['minimo_otros'], unit)} y {number(data['maximo_otros'], unit)}.")
    if data["fuera_de_rango"]:
        return _result("si", "Nunca visto en estos datos", text, **data)
    return _result("no", "Dentro de lo ya visto", text + " Puede ser variación normal.", **data)


def _depth(a: Analyzer, c: Case) -> dict:
    data = evidence.worst_point(a, c.metric, c.start, c.end, c.direction)
    if data is None:
        return _result("incierto", "No hay más detalle", "Los datos no permiten mirar dentro de la hora.")
    hourly = c.extra["evento"]["cambio_pct"]
    text = (f"En intervalos de {number(data['minutos'], 'min')}, el punto más extremo fue "
            f"{number(data['observado'], data['unidad'])} el {date(data['momento'])}: "
            f"{_change(data['cambio_pct'])} frente a lo habitual, "
            f"contra {_change(hourly)} en el dato por hora.")
    if abs(data["cambio_pct"]) >= abs(hourly) + 15:
        return _result("si", "El promedio escondía algo peor", text, **data)
    return _result("no", "La hora lo resume bien", text, **data)


def _spread(dimension: str) -> Callable[[Analyzer, Case], dict]:
    def run(a: Analyzer, c: Case) -> dict:
        label = a.schema.dimensions[dimension].lower()
        rows = evidence.by_group(a, c.metric, c.start, c.end, dimension)
        if len(rows) < 2:
            return _result("incierto", "Falta historia",
                           f"No hay suficientes grupos de {label} comparables.")
        sign = -1 if c.direction == "caída" else 1
        moved = [r for r in rows if r["relevante"] and (r["diferencia"] or 0) * sign > 0]
        table = [{"grupo": r["grupo"], "observado": r["observado"], "habitual": r["habitual"],
                  "cambio": _change(r["cambio_pct"])} for r in rows[:8]]
        text = f"Cambiaron en el mismo sentido {len(moved)} de {len(rows)} grupos de {label}."
        data = {"grupos_afectados": len(moved), "grupos": len(rows)}
        if len(moved) == len(rows):
            return _result("no", "Fue general", text, table, **data)
        if len(moved) == 1:
            return _result("si", f"Se concentra en {moved[0]['grupo']}", text, table, **data)
        if not moved:
            return _result("incierto", "Ningún grupo destaca",
                           text + " El cambio solo se nota al sumar.", table, **data)
        names = ", ".join(r["grupo"] for r in moved[:4])
        return _result("incierto", "Afectó a varios", f"{text} Los más afectados: {names}.", table, **data)
    return run


def _others(a: Analyzer, c: Case) -> dict:
    rows = [r for name, m in a.schema.metrics.items() if name != c.metric and m.kind != "count"
            if (r := evidence.against_history(a, name, c.start, c.end))]
    if not rows:
        return _result("incierto", "No hay otra métrica", "Los datos no traen otra métrica comparable.")
    moved = [r for r in rows if r["relevante"]]
    table = [{"metrica": r["etiqueta"], "observado": number(r["observado"], r["unidad"]),
              "habitual": number(r["habitual"], r["unidad"]), "cambio": _change(r["cambio_pct"])}
             for r in rows]
    if not moved:
        return _result("no", "Solo cambió esta métrica", "Las demás se mantuvieron en su rango.", table)
    text = "; ".join(f"{r['etiqueta']} {_change(r['cambio_pct'])}" for r in moved)
    return _result("si", "Hubo otros cambios", f"En el mismo tramo: {text}. Coincidir no prueba causa.",
                   table, metricas_afectadas=len(moved))


def _recovered(a: Analyzer, c: Case) -> dict:
    data = evidence.recovery(a, c.metric, c.end, c.direction)
    if data is None:
        return _result("incierto", "Los datos terminan ahí", "No hay lecturas posteriores al evento.")
    if data["recuperado"]:
        delay = data["horas"]
        text = f"La métrica volvió a su nivel habitual el {date(data['momento'])}"
        text += (f", {number(delay)} h después del evento." if delay
                 else ", en la hora siguiente al evento.")
        return _result("si", "Volvió a su nivel", text, **data)
    return _result("no", "Sigue fuera de lo habitual",
                   f"No volvió a su nivel en las {data['horas_observadas']} horas siguientes.", **data)


def _repeated(a: Analyzer, c: Case) -> dict:
    events = [e for e in a.anomalies(c.metric).get("eventos", [])
              if e["tipo"] == c.direction and pd.Timestamp(e["desde"]) != c.start]
    if not events:
        return _result("no", "Es la única vez",
                       f"No hay otro evento del mismo tipo ({c.direction}) en el periodo.")
    table = [{"momento": date(e["momento_mas_fuerte"]), "cambio": _change(e["cambio_pct"])}
             for e in events[:5]]
    count = "otro evento" if len(events) == 1 else f"otros {len(events)} eventos"
    return _result("si", "Ha pasado más veces", f"Hay {count} del mismo tipo en el periodo.", table,
                   repeticiones=len(events))


# ---------- huecos ----------

def _recurrent_gap(a: Analyzer, c: Case) -> dict:
    hour = c.start.hour * 60 + c.start.minute
    same = [g for g in a.gaps()["huecos"]
            if abs(int(g["desde"][11:13]) * 60 + int(g["desde"][14:16]) - hour) <= 60]
    if len(same) > 1:
        return _result("incierto", "Hay otro parecido", f"Hay {len(same)} huecos cerca de esa hora.",
                       [{"desde": g["desde"], "minutos": g["minutos"]} for g in same[:5]])
    return _result("no", "No parece programado", "Ningún otro día se interrumpió cerca de esa hora.")


def _around_gap(a: Analyzer, c: Case) -> dict:
    hour = pd.Timedelta("1h")
    rows = []
    spans = (("Hora anterior", c.start - hour, c.start), ("Hora posterior", c.end, c.end + hour))
    for label, start, end in spans:
        row = evidence.against_history(a, c.metric, start, end)
        if row:
            rows.append((label, row))
    if len(rows) < 2:
        return _result("incierto", "Falta historia", "No hay suficientes días para comparar esas horas.")
    table = [{"momento": label, "observado": number(r["observado"], r["unidad"]),
              "habitual": number(r["habitual"], r["unidad"]), "cambio": _change(r["cambio_pct"])}
             for label, r in rows]
    unusual = [label.lower() for label, r in rows if r["relevante"]]
    if unusual:
        return _result("si", "Hubo valores inusuales", f"Fuera de lo habitual: {' y '.join(unusual)}.", table)
    return _result("no", "Todo normal alrededor",
                   "Antes y después los valores eran habituales. Apunta a la medición más que "
                   "a la operación, pero no lo demuestra.", table)


def _affected_day(a: Analyzer, c: Case) -> dict:
    frame, time = a.data.frame, a.schema.time
    counts = frame.groupby(frame[time].dt.normalize()).size()
    day = c.start.normalize()
    usual, received = float(counts.median()), int(counts.get(day, 0))
    share = round(100 * received / usual, 1)
    text = (f"Ese día llegaron {number(received)} lecturas de {number(int(usual))} habituales "
            f"({number(share, '%')}).")
    if share < 95:
        return _result("si", "El total de ese día no es comparable", text, completitud_pct=share)
    return _result("no", "El efecto es pequeño", text, completitud_pct=share)


# ---------- grupos ----------

def _sample(a: Analyzer, c: Case) -> dict:
    size = int((a.data.frame[c.dimension].astype("string") == c.group).sum())
    text = f"{c.group} tiene {number(size)} registros."
    return (_result("si", "Hay datos suficientes", text, registros=size) if size >= 30
            else _result("no", "Son pocos datos", text + " Con menos de 30 el valor puede ser azar.",
                         registros=size))


def _median_holds(a: Analyzer, c: Case) -> dict:
    table = evidence.group_profile(a, c.metric, c.dimension)
    if "mediana" not in table:
        return _result("incierto", "No aplica", "Esta métrica es una razón y no tiene mediana por registro.")
    value, usual = float(table.loc[c.group, "mediana"]), float(table["mediana"].median())
    change = round(100 * (value - usual) / abs(usual), 1) if usual else None
    text = (f"Con la mediana, {c.group} tiene {number(round(value, 2))} "
            f"y el grupo típico {number(round(usual, 2))}.")
    holds = change is not None and abs(change) >= 100 * a.profile.anomaly_min_change / 2 \
        and (change > 0) == (c.direction == "pico")
    if holds:
        return _result("no", "No son casos aislados", text + " La diferencia se mantiene.", cambio_pct=change)
    return _result("si", "Pocos valores extremos pesan mucho", text + " La diferencia casi desaparece.",
                   cambio_pct=change)


def _group_others(a: Analyzer, c: Case) -> dict:
    rows, moved = [], []
    for name, spec in a.schema.metrics.items():
        if name == c.metric or spec.kind == "count" or spec.agg == "sum":
            continue
        table = evidence.group_profile(a, name, c.dimension)
        if c.group not in table.index or not table["valor"].median():
            continue
        value, usual = float(table.loc[c.group, "valor"]), float(table["valor"].median())
        change = round(100 * (value - usual) / abs(usual), 1)
        rows.append({"metrica": spec.label, "observado": number(round(value, 2), spec.unit),
                     "habitual": number(round(usual, 2), spec.unit), "cambio": _change(change)})
        if abs(change) >= 100 * a.profile.anomaly_min_change:
            moved.append(f"{spec.label.lower()} ({_change(change)})")
    if not rows:
        return _result("incierto", "No hay otra métrica", "Los datos no traen otra métrica comparable.")
    if moved:
        return _result("si", "También difiere en otras", f"{c.group} se aparta en {', '.join(moved)}.", rows)
    return _result("no", "Solo difiere en esta", "En las demás métricas se parece al resto.", rows)


FIRST = Check("datos_completos", "¿Es real o faltan datos?",
              "Antes de explicar un cambio hay que descartar un problema de medición.", _complete)


def available(a: Analyzer, c: Case) -> list[Check]:
    """Pruebas aplicables al caso. La primera es obligatoria y no la elige el agente."""
    if c.kind == "hueco":
        return [
            Check("hueco_repetido", "¿Es una pausa programada?",
                  "Si ocurre siempre a la misma hora no es un incidente.", _recurrent_gap),
            Check("alrededor_del_hueco", "¿La operación venía rara?",
                  "Ayuda a separar una falla de medición de una falla de operación.", _around_gap),
            Check("dia_afectado", "¿Qué conclusiones quedan en duda?",
                  "Un día incompleto no se puede comparar con los demás.", _affected_day)]
    if c.kind == "grupo":
        return [
            Check("tamano_muestra", "¿Hay datos suficientes?",
                  "Con pocos registros, un grupo puede parecer distinto por azar.", _sample),
            Check("valores_extremos", "¿Lo causan unos pocos valores?",
                  "Un promedio se mueve con pocos casos extremos.", _median_holds),
            Check("otras_metricas", "¿Difiere en algo más?",
                  "Más diferencias ayudan a orientar la revisión.", _group_others)]
    spread = [Check(f"concentracion_{d}", f"¿Se concentra por {label.lower()}?",
                    "Saber si es local o general cambia a quién hay que avisar.", _spread(d))
              for d, label in list(a.schema.dimensions.items())[:3]]
    return [
        FIRST,
        Check("rareza", "¿De verdad es inusual?",
              "Se comprueba con otro método: el rango de los demás días.", _rarity),
        Check("profundidad", "¿La hora esconde algo peor?",
              "Agrupar por hora puede suavizar un incidente corto.", _depth),
        *spread,
        Check("otras_metricas", "¿Cambió algo más?",
              "Otras señales al mismo tiempo ayudan a orientar la revisión.", _others),
        Check("recuperacion", "¿Ya se normalizó?", "Define la urgencia de la respuesta.", _recovered),
        Check("repeticion", "¿Ha pasado antes?",
              "Un evento repetido pide una solución de fondo.", _repeated)]


def cause(a: Analyzer) -> dict:
    """Siempre cierra el caso: una correlación en estos datos no demuestra una causa."""
    sources = ", ".join(a.profile.cause_sources)
    return {"nombre": "causa", "pregunta": "¿Cuál fue la causa?",
            "motivo": "Hay que decir hasta dónde se llega.", "elegida_por": "regla",
            **_result("incierto", "Los datos no lo dicen", f"Para saberlo habría que cruzar con: {sources}.")}
