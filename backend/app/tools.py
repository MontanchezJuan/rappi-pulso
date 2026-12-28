"""Lista cerrada de consultas. Gemini elige una y sus parámetros; Python valida y calcula.

Cada consulta devuelve: texto (redacción segura), datos (evidencia) y accion (qué mostrar en la gráfica).
"""

from collections.abc import Callable
from datetime import date

from . import metrics as m
from .metrics import QueryError, Window
from .series import Series

MONTHS = "enero febrero marzo abril mayo junio julio agosto septiembre octubre noviembre diciembre".split()
ALL_DAYS = "todos"


def num(value: float | None, digits: int = 0) -> str:
    if value is None:
        return "sin dato"
    text = f"{abs(value):,.{digits}f}".replace(",", "_").replace(".", ",").replace("_", ".")
    return ("−" if value < 0 else "") + text


def limit(value: float) -> str:
    return f"{num(value, 0 if float(value).is_integer() else 1)} %"


def pct(value: float | None) -> str:
    return "sin dato" if value is None else f"{num(value, 2)} %"


def day_name(day: str) -> str:
    d = date.fromisoformat(day)
    return f"{m.WEEKDAYS[d.weekday()]} {d.day} de {MONTHS[d.month - 1]}"


def where(w: Window) -> str:
    day = f"el {day_name(w.day)}" if w.day else "en todo el período"
    return day if (w.start, w.end) == ("00:00", "24:00") else f"{day}, de {w.start} a {w.end}"


def when(w: Window, point: dict) -> str:
    """No repite el día si la ventana ya lo dice."""
    return f"a las {point['hora']}" if w.day else f"el {day_name(point['dia'])} a las {point['hora']}"


def span(seconds: int) -> str:
    minutes, rest = divmod(abs(seconds), 60)
    return " ".join(x for x in (f"{minutes} min" if minutes else "", f"{rest} s" if rest else "") if x) or "0 s"


def focus(w: Window, moment: dict | None = None, **extra) -> dict:
    return {"tipo": "enfocar", **w.public(),
            "momento": {"dia": moment["dia"], "hora": moment["hora"]} if moment else None, **extra}


def _reply(text: str, data: dict, action: dict | None) -> dict:
    return {"texto": text, "datos": data, "accion": action}


def _partial(cover: dict) -> str:
    return (f"Cobertura parcial: hay {num(cover['lecturas'])} de {num(cover['esperadas'])} lecturas "
            f"({pct(cover['cobertura_pct'])}).")


def resumen(s: Series, w: Window) -> dict:
    data = m.summary(s, w)
    cover, comparison = data["cobertura"], data["comparacion"]
    if not cover["lecturas"]:
        return _reply(f"No hay lecturas {where(w)}. Eso no significa que las tiendas estuvieran cerradas.",
                      data, focus(w))
    low = data["minimo"]
    if not cover["suficiente"]:
        return _reply(f"{where(w).capitalize()} solo hay {num(cover['lecturas'])} de {num(cover['esperadas'])} lecturas "
                      f"({pct(cover['cobertura_pct'])}). Faltan datos para decir qué pasó, y un hueco no significa que "
                      f"las tiendas cerraran. Las lecturas que sí llegaron promedian {num(data['media'])}.",
                      data, focus(w))
    text = f"{where(w).capitalize()}: la señal promedió {num(data['media'])}"
    if comparison["variacion_pct"] is not None:
        side = "por debajo" if comparison["variacion_pct"] < 0 else "por encima"
        text += (f", {pct(abs(comparison['variacion_pct']))} {side} de su referencia "
                 f"({num(comparison['media_referencia'])}).")
    else:
        text += f". No hay referencia: {comparison['motivo']}."
    text += f" El mínimo fue {num(low['valor'])}, {when(w, low)}."
    return _reply(text, data, focus(w, low))


def extremo(s: Series, w: Window, tipo: str = "minimo", medida: str = "valor") -> dict:
    if tipo not in ("minimo", "maximo") or medida not in ("valor", "variacion"):
        raise QueryError("Tipo o medida no válidos.")
    point, cover = m.extreme(s, w, tipo, medida), m.coverage(s, w)
    data = {"ventana": w.public(), "tipo": tipo, "medida": medida, "lectura": point, "cobertura": cover}
    if point is None:
        reason = "lecturas" if not cover["lecturas"] else "días previos suficientes para comparar"
        return _reply(f"No hay {reason} {where(w)}.", data, focus(w))
    name = {"minimo": "La lectura más baja", "maximo": "La lectura más alta"}[tipo]
    if medida == "variacion":
        name = {"minimo": "La mayor caída frente a la referencia",
                "maximo": "La mayor subida frente a la referencia"}[tipo]
    text = f"{name} {where(w)} fue {num(point['valor'])}, {when(w, point)}."
    if point["referencia"] is not None:
        text += (f" La mediana de {point['dias_previos']} días previos en ese mismo segundo es "
                 f"{num(point['referencia'])}: una variación de {pct(point['variacion_pct'])}.")
    else:
        text += " No hay suficientes días previos para compararla."
    if not cover["suficiente"] and w.day:
        text += f" {_partial(cover)}"
    return _reply(text, data, focus(w, point))


def comparar_dias(s: Series, w: Window, otro_dia: str) -> dict:
    if w.day is None:
        raise QueryError("Indica los dos días que quieres comparar.")
    data = m.compare_days(s, w.day, otro_dia, w.start, w.end)
    if not data["suficiente"]:
        return _reply(f"Solo {num(data['pares'])} de {num(data['esperadas'])} lecturas existen en ambos días "
                      f"entre {w.start} y {w.end}. No alcanza para compararlos.", data, focus(w))
    side = "por debajo" if data["variacion_pct"] < 0 else "por encima"
    return _reply(f"Entre {w.start} y {w.end}, el {day_name(w.day)} promedió {num(data['media_a'])}, "
                  f"{pct(abs(data['variacion_pct']))} {side} del {day_name(otro_dia)} "
                  f"({num(data['media_b'])}). Son {num(data['pares'])} lecturas a la misma hora en ambos días.",
                  data, focus(w))


def cobertura(s: Series, w: Window) -> dict:
    data = m.coverage(s, w)
    text = (f"{where(w).capitalize()} hay {num(data['lecturas'])} de {num(data['esperadas'])} lecturas "
            f"esperadas ({pct(data['cobertura_pct'])}).")
    if data["huecos"]:
        gap = data["huecos"][0]
        text += (f" El hueco más largo empieza el {day_name(gap['dia'])} a las {gap['desde']} y dura "
                 f"{num(gap['minutos'], 1)} minutos.")
    if not data["suficiente"]:
        text += (" No hay evidencia suficiente para afirmar que hubo una caída en toda la franja. "
                 "Lo primero sería revisar la captura de datos.")
    return _reply(text, {"ventana": w.public(), **data}, focus(w))


def simular_alerta(s: Series, w: Window, umbral: float = 20, duracion_s: int = 60) -> dict:
    if w.day and (w.start, w.end) == ("00:00", "24:00"):
        w = Window(w.day, m.DAY_START, "24:00")
    data = m.simulate(s, w, float(umbral), int(duracion_s))
    action = focus(w, umbral=float(umbral), duracion_s=int(duracion_s))
    rule = f"Con una caída de al menos {limit(umbral)} durante {span(int(duracion_s))}"
    if not data["suficiente"]:
        return _reply(f"No se puede simular {where(w)}. {data['motivo']}", data, action)
    if not data["primer_aviso"]:
        text = f"{rule}, no habría sonado ningún aviso {where(w)}."
    else:
        gap, before = data["antes_del_peor_s"], data["avisos_previos"]
        text = (f"{rule}, el {'aviso de la peor caída' if before else 'primer aviso'} {where(w)} habría sonado "
                f"a las {data['aviso']}. La señal cruzó el límite a las {data['cruce']}")
        text += (". El peor momento duró muy poco para sonar." if gap is None
                 else f" y el peor momento llegó {span(gap)} después del aviso, a las {data['peor']['hora']}." if gap > 0
                 else " y el peor momento ya había pasado." if gap < 0 else " y el aviso coincide con el peor momento.")
        if before:
            text += (f" Antes ya había sonado {before} {'vez' if before == 1 else 'veces'}, "
                     f"la primera a las {data['primer_aviso']}.")
    text += (f" En {data['dias_comparables']} días comparables, la regla habría sonado "
             f"{data['total_avisos']} {'vez' if data['total_avisos'] == 1 else 'veces'}.")
    return _reply(text, data, action)


def peores_horas(s: Series, w: Window) -> dict:
    a, b = m.to_slot(w.start), m.to_slot(w.end)
    rows = [h for h in m.hours(s, Window(w.day)) if h["variacion_pct"] is not None
            and a <= h["hora"] * 360 and (h["hora"] + 1) * 360 <= b]
    rows = sorted(rows, key=lambda h: h["variacion_pct"])[:3]
    data = {"ventana": w.public(), "horas": rows}
    if not rows:
        return _reply(f"No hay horas con datos suficientes para comparar {where(w)}.", data, focus(w))
    items = [f"{day_name(h['dia'])} de {h['hora']:02d}:00 a {h['hora'] + 1:02d}:00 "
             f"({pct(h['variacion_pct'])})" for h in rows]
    worst = Window(rows[0]["dia"], f"{rows[0]['hora']:02d}:00", f"{rows[0]['hora'] + 1:02d}:00")
    return _reply("Las horas más bajas frente a su referencia: " + "; ".join(items) + ".", data, focus(worst))


LIMITS = {
    "tiendas": "El archivo no identifica tiendas. Trae una sola señal agregada de visibilidad, así que no se "
               "puede decir cuántas ni cuáles cerraron. Harían falta los cambios de estado por tienda.",
    "causa": "Los datos muestran qué pasó y cuándo, pero no por qué. Para buscar la causa harían falta los "
             "registros del monitor, los despliegues y los incidentes de esa franja.",
    "negocio": "El archivo no incluye pedidos, ventas, ciudades ni clientes, así que no se puede calcular "
               "ese impacto.",
    "porcentaje": "No se puede calcular el porcentaje de tiendas disponibles porque falta el total de tiendas "
                  "que debían estar abiertas.",
    "futuro": "Pulso describe lo que ya ocurrió. Con once días de datos no hace pronósticos.",
    "otro": "Eso está fuera de estos datos. Puedo responder sobre la señal de visibilidad entre el 1 y el 11 "
            "de febrero de 2026: extremos, comparaciones, cobertura y alertas.",
}
METHOD = ("La referencia de cada lectura es la mediana de los días anteriores en ese mismo segundo, con al menos "
          "3 días previos. La variación es observado ÷ referencia − 1. Una franja necesita 90 % de las "
          "lecturas para diagnosticarse, y un hueco nunca se rellena.")


def fuera_de_alcance(s: Series, w: Window, tema: str = "otro") -> dict:
    return _reply(LIMITS.get(tema, LIMITS["otro"]), {"tema": tema}, None)


def explicar_metodo(s: Series, w: Window) -> dict:
    return _reply(METHOD, {}, None)


TOOLS: dict[str, tuple[Callable, str, dict, tuple[str, ...]]] = {
    "resumen": (resumen, "Qué pasó en un día o franja: promedio, comparación con lo habitual, mínimo.", {}, ()),
    "extremo": (extremo, "Lectura más alta o más baja, por valor o por variación frente a la referencia.", {
        "tipo": {"type": "string", "enum": ["minimo", "maximo"]},
        "medida": {"type": "string", "enum": ["valor", "variacion"],
                   "description": "valor = nivel de la señal; variacion = distancia a lo habitual"}}, ("tipo",)),
    "comparar_dias": (comparar_dias, "Compara el promedio de dos días en la misma franja.", {
        "otro_dia": {"type": "string", "description": "Segundo día, AAAA-MM-DD"}}, ("dia", "otro_dia")),
    "cobertura": (cobertura, "Cuántas lecturas hay, cuántas faltan y dónde están los huecos.", {}, ()),
    "peores_horas": (peores_horas, "Las tres horas con mayor caída frente a lo habitual.", {}, ()),
    "simular_alerta": (simular_alerta, "Cuándo habría sonado una alerta en un día.", {
        "umbral": {"type": "number", "description": "Caída mínima en %, de 10 a 80. Si no la dicen, omítela."},
        "duracion_s": {"type": "integer", "description": "Solo si la pregunta dice cuánto tiempo: 30, 60, 120 o 300. Si no, omítelo."}}, ()),
    "explicar_metodo": (explicar_metodo, "Cómo se calcula la referencia, la variación o la cobertura.", {}, ()),
    "fuera_de_alcance": (fuera_de_alcance, "Úsala si piden algo que el archivo no contiene.", {
        "tema": {"type": "string", "enum": list(LIMITS)}}, ("tema",)),
}
WINDOW = {
    "dia": {"type": "string", "description": f"AAAA-MM-DD, o «{ALL_DAYS}» para todo el período."},
    "desde": {"type": "string", "description": "Hora inicial HH:MM en formato de 24 horas."},
    "hasta": {"type": "string", "description": "Hora final HH:MM, excluida. 24:00 es el fin del día."},
}


def declarations() -> list[dict]:
    result = []
    for name, (_, description, extra, required) in TOOLS.items():
        window = {} if name in ("explicar_metodo", "fuera_de_alcance") else WINDOW
        result.append({"name": name, "description": description, "parameters_json_schema": {
            "type": "object", "properties": {**window, **extra}, "required": list(required)}})
    return result


def execute(name: str, args: dict, s: Series, active: Window) -> dict:
    """Lo dicho en la pregunta manda sobre el filtro. Otro día sin franja significa todo su horario de monitoreo."""
    if name not in TOOLS:
        raise QueryError("Esa consulta no existe.")
    args = {k: v for k, v in args.items() if v not in (None, "")}
    day = args.pop("dia", active.day)
    day = None if day == ALL_DAYS else day
    changed = day != active.day
    window = Window(day, args.pop("desde", (m.DAY_START if day else "00:00") if changed else active.start),
                    args.pop("hasta", "24:00" if changed else active.end))
    try:
        return TOOLS[name][0](s, window, **args)
    except (TypeError, ValueError) as error:
        raise error if isinstance(error, QueryError) else QueryError("Parámetros no válidos.") from error
