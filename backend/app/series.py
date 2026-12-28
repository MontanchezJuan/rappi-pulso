"""Lee los CSV del reto y deja una matriz: una fila por día y una columna por cada 10 segundos.

Uso (una sola vez):  python -m app.series ../data/raw/Archivo.zip ../data/serie.csv.gz
"""

import csv
import gzip
import io
import json
import re
import sys
import zipfile
from dataclasses import dataclass
from datetime import date, datetime, timedelta
from pathlib import Path

import numpy as np

STEP = 10  # segundos entre lecturas
SLOTS = 86400 // STEP  # 8.640 lecturas posibles por día
METRIC = "synthetic_monitoring_visible_stores"
MONTHS = {m: i + 1 for i, m in enumerate("Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split())}
STAMP = re.compile(r"\w{3} (\w{3}) (\d{2}) (\d{4}) (\d{2}):(\d{2}):(\d{2}) GMT-0500")


def parse_stamp(text: str) -> datetime:
    """'Wed Feb 11 2026 13:59:40 GMT-0500 (...)' sin depender del idioma del sistema."""
    match = STAMP.match(text)
    if not match:
        raise ValueError(f"Fecha no reconocida: {text[:60]}")
    month, *rest = match.groups()
    day, year, hour, minute, second = map(int, rest)
    return datetime(year, MONTHS[month], day, hour, minute, second)


def read_zip(path: Path) -> tuple[dict[datetime, int], dict]:
    values: dict[datetime, int] = {}
    files = readings = repeated = conflicts = 0
    with zipfile.ZipFile(path) as archive:
        for name in sorted(archive.namelist()):
            base = name.rsplit("/", 1)[-1]
            if not base.endswith(".csv") or base.startswith("._") or "__MACOSX" in name:
                continue
            # latin-1 basta: la única tilde está en «estándar», que no se usa.
            header, row = csv.reader(io.StringIO(archive.read(name).decode("latin-1")))
            if row[1] != METRIC or len(header) != len(row):
                raise ValueError(f"Formato inesperado en {base}")
            files += 1
            for stamp, value in zip(header[4:], row[4:], strict=True):
                if not value.strip():
                    continue  # ausente no es cero
                moment, number = parse_stamp(stamp), int(float(value))
                readings += 1
                if moment not in values:
                    values[moment] = number
                elif values[moment] == number:
                    repeated += 1
                else:
                    conflicts += 1
    return values, {"archivos": files, "lecturas": readings, "repetidas": repeated,
                    "conflictos": conflicts}


def save(values: dict[datetime, int], stats: dict, target: Path) -> None:
    with gzip.open(target, "wt", encoding="utf-8", newline="") as file:
        file.write("# " + json.dumps(stats) + "\n")
        for moment in sorted(values):
            file.write(f"{moment.isoformat(sep=' ')},{values[moment]}\n")


@dataclass(frozen=True)
class Series:
    days: tuple[date, ...]
    observed: np.ndarray  # días × 8.640; NaN significa que no hubo lectura
    reference: np.ndarray  # mediana de los días anteriores en el mismo segundo
    history: np.ndarray  # cuántos días anteriores tenían esa lectura
    stats: dict


MIN_HISTORY = 3


def build(values: dict[datetime, int], stats: dict) -> Series:
    moments = sorted(values)
    first, last = moments[0], moments[-1]
    days = tuple(first.date() + timedelta(i) for i in range((last.date() - first.date()).days + 1))
    observed = np.full((len(days), SLOTS), np.nan)
    for moment in moments:
        second = moment.hour * 3600 + moment.minute * 60 + moment.second
        if second % STEP:
            raise ValueError(f"Lectura fuera de la malla de {STEP} s: {moment}")
        observed[(moment.date() - days[0]).days, second // STEP] = values[moment]

    reference = np.full_like(observed, np.nan)
    history = np.zeros(observed.shape, dtype=int)
    for i in range(1, len(days)):
        previous = observed[:i]  # solo días anteriores: nunca usa el futuro
        history[i] = (~np.isnan(previous)).sum(axis=0)
        enough = history[i] >= MIN_HISTORY
        reference[i, enough] = np.nanmedian(previous[:, enough], axis=0)
    reference[reference <= 0] = np.nan

    jumps = sum((b - a).total_seconds() > STEP for a, b in zip(moments, moments[1:], strict=False))
    return Series(days, observed, reference, history, stats | {
        "unicas": len(values), "saltos": jumps, "inicio": str(first), "fin": str(last)})


def load(path: Path) -> Series:
    with gzip.open(path, "rt", encoding="utf-8") as file:
        stats = json.loads(file.readline()[2:])
        rows = (line.rstrip().split(",") for line in file)
        values = {datetime.fromisoformat(moment): int(value) for moment, value in rows}
    return build(values, stats)


if __name__ == "__main__":
    parsed, info = read_zip(Path(sys.argv[1]))
    save(parsed, info, Path(sys.argv[2]))
    print(build(parsed, info).stats)
