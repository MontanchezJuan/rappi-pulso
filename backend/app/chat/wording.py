"""Redacción determinista de resultados y verificación de cifras escritas por el modelo."""

import re

from ..core.ingest import plain

MONTHS = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto",
          "septiembre", "octubre", "noviembre", "diciembre"]


def number(value, unit: str = "") -> str:
    if value is None:
        return "sin dato"
    text = f"{value:,.2f}".rstrip("0").rstrip(".") if isinstance(value, float) else f"{value:,}"
    text = text.replace(",", "·").replace(".", ",").replace("·", ".")
    return f"{text} {unit}".strip()


def date(value: str, with_time: bool = True) -> str:
    day, _, time = value.partition(" ")
    _, month, d = day.split("-")
    text = f"{int(d)} de {MONTHS[int(month) - 1]}"
    return f"{text} a las {time}" if time and with_time else text


def _scope(result: dict) -> str:
    filters = result.get("filtros_aplicados", {})
    parts = [", ".join(v) for k, v in filters.items() if isinstance(v, list) and v]
    start, end = filters.get("desde"), filters.get("hasta")
    if start and end:
        parts.append(f"el {date(start)}" if start == end else f"del {date(start)} al {date(end)}")
    elif start or end:
        parts.append(f"desde el {date(start)}" if start else f"hasta el {date(end)}")
    return f" ({'; '.join(parts)})" if parts else ""


def describe(tool: str, r: dict) -> str:
    """Una respuesta correcta aunque no haya modelo: solo usa valores ya calculados."""
    if not r["suficiente"]:
        return f"No hay datos suficientes para responder. {r['motivo']}"
    unit = r.get("unidad", "")
    if tool == "resumen_metrica":
        text = f"{r['etiqueta']}{_scope(r)}: {number(r['valor'], unit)}."
        moment = {"max": "momento_maximo", "min": "momento_minimo"}.get(r["calculo"])
        if moment and r.get(moment):
            text += f" La primera lectura con ese valor fue el {date(r[moment])}."
        if r.get("faltantes"):
            text += f" Se excluyeron {number(r['faltantes'])} registros sin valor válido."
        return text
    if tool == "serie_temporal":
        with_time = r["frecuencia"] not in {"1D", "7D"}
        top, low = r["maximo"], r["minimo"]
        warning = " Ojo: {} tiene lecturas incompletas, así que no es del todo comparable."
        partial = [name for name, x in (("ese máximo", top), ("ese mínimo", low)) if x["incompleto"]]
        return (f"{r['etiqueta']} por {r['frecuencia_etiqueta']}{_scope(r)}: el máximo fue "
                f"{number(top['valor'], unit)} el {date(top['momento'], with_time)} y el mínimo "
                f"{number(low['valor'], unit)} el {date(low['momento'], with_time)}."
                + (warning.format(" y ".join(partial)) if partial else ""))
    if tool == "ranking_por_dimension":
        rows = "; ".join(f"{x['grupo']}: {number(x['valor'], unit)}" for x in r["filas"][:5])
        return f"{r['etiqueta']} por {r['dimension_etiqueta'].lower()}, de {r['orden']}{_scope(r)}. {rows}."
    if tool == "comparar_periodos":
        a, b = r["periodo_a"], r["periodo_b"]
        text = (f"{r['etiqueta']}: {number(a['valor'], unit)} ({date(a['desde'])} a "
                f"{date(a['hasta'])}) frente a {number(b['valor'], unit)} ({date(b['desde'])} a "
                f"{date(b['hasta'])}).")
        return text + (f" Cambio: {number(r['cambio_pct'], '%')}."
                       if r["cambio_pct"] is not None else "")
    if tool == "detectar_anomalias":
        if not r["total"]:
            return f"No se detectaron anomalías en {r['etiqueta'].lower()}{_scope(r)}."
        e = r["eventos"][0]
        count = "1 evento inusual" if r["total"] == 1 else f"{r['total']} eventos inusuales"
        kind = "un pico" if e["tipo"] == "pico" else "una caída"
        return (f"{r['etiqueta']}{_scope(r)}: {count}. El más fuerte fue {kind} "
                f"el {date(e['momento_mas_fuerte'])}: {number(e['valor'], unit)} frente a "
                f"{number(e['esperado'], unit)} esperados ({number(e['cambio_pct'], '%')}).")
    if tool == "comparar_horarios":
        high, low = r["mayor"], r["menor"]
        return (f"Con {number(r['por_dia'])} horarios coincidentes en cada uno de los {r['dias']} días, "
                f"el promedio más alto fue {number(high['valor'])} el {date(high['fecha'])} y "
                f"el más bajo fue {number(low['valor'])} el {date(low['fecha'])}.")
    if tool == "lecturas_por_dia":
        days = r["dias"]
        if len(days) > 1:
            return (f"Hubo {number(r['ceros'])} lecturas en cero{_scope(r)}. "
                    "Puedes indicar un día para revisar su cobertura.")
        item = days[0]
        zeros = item["ceros"]
        zero_label = "1 lectura en cero" if zeros == 1 else f"{number(zeros)} lecturas en cero"
        missing = item["ausentes"]
        message = ("no se pudo estimar el número de ausencias" if missing is None
                   else "no faltó ninguna lectura" if missing == 0
                   else "faltó 1 lectura" if missing == 1 else f"faltaron {number(missing)} lecturas")
        text = (f"El {date(item['desde'], False)} hubo {zero_label}. "
                f"Entre las {item['desde'].split()[1]} y las {item['hasta'].split()[1]} {message}.")
        if item["sin_valor"]:
            text += f" Mediciones sin valor válido: {number(item['sin_valor'])}."
        if item["recortado"]:
            text += (f" El promedio observado fue {number(item['promedio'], r['unidad'])}. "
                     "La ventana es parcial y conviene comparar solo el mismo horario en cada día.")
        return text
    if tool == "detectar_huecos":
        if not r["total"]:
            return f"No hay huecos{_scope(r)}: la cobertura es de {number(r['cobertura_pct'], '%')}."
        g = r["huecos"][0]
        count = "1 hueco" if r["total"] == 1 else f"{r['total']} huecos"
        return (f"Hay {count}{_scope(r)}, con "
                f"{number(r['minutos_totales'], 'min')} sin lecturas. El mayor va del "
                f"{date(g['desde'])} al {date(g['hasta'])}. En ese intervalo faltan "
                f"{number(g['lecturas_faltantes'])} lecturas. "
                f"Cobertura entre la primera y la última lectura: {number(r['cobertura_pct'], '%')}.")
    if tool == "calidad_datos":
        missing = sum(c["faltantes"] for c in r["columnas"])
        invalid = sum(c["no_interpretables"] + c["fuera_de_rango"] for c in r["columnas"])
        return (f"De {number(r['filas_originales'])} filas quedaron {number(r['filas_finales'])}. "
                f"Duplicados exactos: {number(r['duplicados_exactos'])}. Claves en conflicto: "
                f"{number(r['claves_en_conflicto'])} ({r['criterio_conflictos']}). Celdas vacías: "
                f"{number(missing)}. Valores inválidos: {number(invalid)}.")
    metrics = ", ".join(m["etiqueta"].lower() for m in r["metricas"])
    dims = ", ".join(f"{d['etiqueta'].lower()} ({len(d['valores'])})" for d in r["dimensiones"])
    text = f"Hay {number(r['registros'])} registros. Métricas: {metrics}."
    text += f" Se puede agrupar por: {dims}." if dims else ""
    return text + (f" Van del {date(r['desde'])} al {date(r['hasta'])}." if r["desde"] else "")


# ---------- verificación ----------

NUMBER = re.compile(r"\d+(?:[.,]\d+)*")


def _readings(token: str) -> list[tuple[float, int]]:
    """Lecturas posibles de un número escrito: '1.234' puede ser 1234 o 1,234."""
    readings = []
    for thousands, decimal in ((".", ","), (",", ".")):
        text = token.replace(thousands, "")
        if text.count(decimal) <= 1:
            text = text.replace(decimal, ".")
            readings.append((float(text), len(text.partition(".")[2])))
    return readings


def written_numbers(text: str) -> list[float]:
    """Cifras de un texto que redactó Python, para poder compararlas con las del modelo."""
    return [value for token in NUMBER.findall(text) for value, _ in _readings(token)]


def _collect(value, found: set[float]) -> None:
    if isinstance(value, dict):
        for item in value.values():
            _collect(item, found)
    elif isinstance(value, list):
        for item in value:
            _collect(item, found)
    elif isinstance(value, str):
        found.update(float(n) for n in re.findall(r"\d+", value))
    elif isinstance(value, (int, float)) and not isinstance(value, bool):
        found.add(abs(float(value)))


def unverified_numbers(text: str, results: list[dict]) -> list[str]:
    """Cifras del texto que no aparecen (ni redondeadas) en los resultados de Python."""
    known: set[float] = set()
    _collect(results, known)
    # Posición en una lista ("1. Bogotá") no es una cifra.
    text = re.sub(r"(?m)^\s*\d+[.)]\s", " ", text)
    bad = []
    for match in NUMBER.finditer(text):
        after = plain(text[match.end():match.end() + 12])
        factor = 1e6 if after.startswith("millon") else 1e3 if after.startswith("mil") else 1
        ok = any(abs(value * factor - k) <= 0.5 * factor * 10**-digits + 1e-9
                 for value, digits in _readings(match.group()) for k in known)
        if not ok:
            bad.append(match.group())
    return bad
