"""Lectura de CSV y ZIP. Todo se lee como texto; los tipos se deciden en schema.py."""

import csv
import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path, PurePosixPath

import pandas as pd

SOURCE = "_archivo"
MISSING = {"", "na", "n/a", "nan", "null", "none", "n/d", "nd", "-", "s/d", "sin dato"}
MAX_FILES = 2000


class IngestError(ValueError):
    """Error que se puede mostrar tal cual a la persona usuaria."""


@dataclass
class RawData:
    frame: pd.DataFrame
    files: list[dict] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


def plain(text: str) -> str:
    """Minúsculas y sin tildes, para comparar textos."""
    text = unicodedata.normalize("NFKD", str(text))
    return "".join(c for c in text if not unicodedata.combining(c)).lower().strip()


def normalize_name(name: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", plain(name)).strip("_") or "columna"


def _decode(content: bytes) -> str:
    for encoding in ("utf-8-sig", "cp1252"):
        try:
            return content.decode(encoding)
        except UnicodeDecodeError:
            continue
    return content.decode("latin-1")


def _separator(text: str) -> str:
    try:
        return csv.Sniffer().sniff(text[:20_000], delimiters=",;\t|").delimiter
    except csv.Error:
        header = text.split("\n", 1)[0]
        return max(",;\t|", key=header.count)


def parse_header_dates(columns) -> pd.Series:
    """Interpreta encabezados como fechas, incluido el formato de JavaScript
    'Sun Feb 01 2026 06:00:00 GMT-0500 (hora estándar de Colombia)'."""
    text = pd.Series([str(c) for c in columns], dtype="object")
    text = text.str.replace(r"\s*\(.*\)$", "", regex=True).str.replace("GMT", "", regex=False)
    # Un número suelto ("2024") no se considera fecha.
    text = text.where(text.str.contains(r"\d{1,4}[-/ ]\w{1,3}[-/ ]|\w{3} \d{1,2} \d{4}", regex=True))
    return pd.to_datetime(text, errors="coerce", format="mixed", utc=True)


def _to_long(frame: pd.DataFrame, warnings: list[str], name: str) -> pd.DataFrame:
    """Formato ancho (una columna por instante) => formato largo (una fila por instante)."""
    if len(frame.columns) < 6:
        return frame
    is_date = parse_header_dates(frame.columns).notna().to_numpy()
    if is_date.mean() < 0.7:
        return frame
    ids = [c for c, d in zip(frame.columns, is_date, strict=True) if not d]
    times = [c for c, d in zip(frame.columns, is_date, strict=True) if d]
    warnings.append(f"{name}: estaba en formato ancho y se convirtió a una fila por instante.")
    long = frame.melt(id_vars=ids, value_vars=times, var_name="fecha_hora", value_name="valor")
    long["fecha_hora"] = long["fecha_hora"].str.replace(r"\s*\(.*\)$", "", regex=True)
    return long


_JS_DATE = re.compile(
    r"[A-Za-z]{3} (\w{3}) (\d{1,2}) (\d{4}) (\d{2}:\d{2}:\d{2}) GMT([+-]\d{4})(?: \(.*\))?"
)
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


def _js_wide(text: str, sep: str) -> pd.DataFrame | None:
    """Convierte directamente las exportaciones JS anchas sin crear miles de columnas.

    Se conserva el desplazamiento UTC. Los meses en inglés se leen igual en Windows en español.
    Si el formato es distinto, se usa la ruta general de pandas.
    """
    reader = csv.reader(io.StringIO(text), delimiter=sep, skipinitialspace=True)
    header = next(reader, [])
    if len(header) < 6 or "GMT" not in header[-1]:
        return None
    stamps, ids = [], []
    for i, label in enumerate(header):
        match = _JS_DATE.fullmatch(label.strip())
        if not match:
            ids.append(i)
            continue
        month, day, year, hour, offset = match.groups()
        try:
            iso = f"{year}-{_MONTHS.index(month) + 1:02d}-{int(day):02d}T{hour}{offset}"
            datetime.fromisoformat(iso)
        except ValueError as error:
            raise IngestError("Hay una fecha inválida en los encabezados del CSV.") from error
        stamps.append((i, iso))
    if len(stamps) < len(header) * 0.7:
        return None
    rows = []
    for row in reader:
        if not row:
            continue
        if len(row) != len(header):
            raise IngestError("La cantidad de celdas difiere de la cabecera del CSV ancho.")
        fields = [row[i] for i in ids]
        rows.extend([*fields, stamp, row[i]] for i, stamp in stamps)
    return pd.DataFrame(rows, columns=[header[i] for i in ids] + ["fecha_hora", "valor"])


def read_csv(name: str, content: bytes, warnings: list[str]) -> pd.DataFrame:
    text = _decode(content)
    if not text.strip():
        raise IngestError(f"{name} está vacío.")
    try:
        sep = _separator(text)
        frame = _js_wide(text, sep)
        if frame is None:
            frame = pd.read_csv(io.StringIO(text), sep=sep, dtype=str,
                                keep_default_na=False, skipinitialspace=True)
            frame = _to_long(frame, warnings, name)
        else:
            warnings.append(f"{name}: estaba en formato ancho y se convirtió a una fila por instante.")
    except (csv.Error, pd.errors.ParserError, pd.errors.EmptyDataError) as error:
        raise IngestError(f"{name} no se pudo leer como CSV: {error}") from error

    names: list[str] = []
    for column in frame.columns:
        base = candidate = normalize_name(column)
        n = 2
        while candidate in names:
            candidate, n = f"{base}_{n}", n + 1
        names.append(candidate)
    frame.columns = names
    frame = frame.apply(lambda s: s.astype("object").str.strip())
    frame = frame.mask(frame.apply(lambda s: s.str.lower().isin(MISSING)))
    frame[SOURCE] = name
    return frame


def expand(files: list[tuple[str, bytes]], max_unzipped: int) -> list[tuple[str, bytes]]:
    """Abre los ZIP en memoria (nunca escribe en disco) y devuelve solo los CSV."""
    result, total = [], 0
    for name, content in files:
        if name.lower().endswith(".csv"):
            result.append((name, content))
        elif name.lower().endswith(".zip"):
            try:
                archive = zipfile.ZipFile(io.BytesIO(content))
            except zipfile.BadZipFile as error:
                raise IngestError(f"{name} no es un ZIP válido.") from error
            for info in archive.infolist():
                path = PurePosixPath(info.filename)
                if (info.is_dir() or path.suffix.lower() != ".csv"
                        or "__MACOSX" in path.parts or path.name.startswith(".")):
                    continue
                total += info.file_size
                if total > max_unzipped:
                    raise IngestError("El contenido del ZIP supera el tamaño permitido.")
                try:
                    result.append((info.filename, archive.read(info)))
                except (RuntimeError, zipfile.BadZipFile, NotImplementedError) as error:
                    raise IngestError(
                        f"{name}: no se pudo leer {path.name} (¿tiene contraseña?).") from error
        else:
            raise IngestError(f"{name}: solo se aceptan archivos CSV o ZIP.")
    if not result:
        raise IngestError("No se encontró ningún CSV.")
    if len(result) > MAX_FILES:
        raise IngestError(f"Hay más de {MAX_FILES} archivos.")
    return sorted(result, key=lambda item: item[0])


def load_files(files: list[tuple[str, bytes]], max_unzipped: int = 200 * 1024**2) -> RawData:
    frames, report, warnings = [], [], []
    for name, content in expand(files, max_unzipped):
        try:
            frame = read_csv(name, content, warnings)
        except IngestError as error:  # un archivo malo no debe tumbar la carga completa
            warnings.append(str(error))
            report.append({"nombre": name, "filas": 0, "estado": "omitido"})
            continue
        frames.append(frame)
        report.append({"nombre": name, "filas": len(frame), "estado": "leído"})
    if not any(len(f) for f in frames):
        raise IngestError("Ningún archivo contiene filas utilizables. " + " ".join(warnings[:3]))

    all_columns = set().union(*(f.columns for f in frames))
    different = [f[SOURCE].iloc[0] for f in frames if len(f) and set(f.columns) != all_columns]
    if different:
        warnings.append(f"{len(different)} archivo(s) no tienen todas las columnas, "
                        f"por ejemplo {different[0]}. Lo que falta queda vacío.")
    return RawData(pd.concat(frames, ignore_index=True), report, warnings)


def load_directory(path: Path, max_unzipped: int = 200 * 1024**2) -> RawData:
    files = [(p.name, p.read_bytes()) for p in sorted(path.glob("*"))
             if p.suffix.lower() in {".csv", ".zip"}]
    if not files:
        raise IngestError(f"No hay archivos CSV o ZIP en {path.name}.")
    return load_files(files, max_unzipped)
