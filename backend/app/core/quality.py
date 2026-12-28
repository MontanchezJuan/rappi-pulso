"""Limpieza y reporte de calidad. Cada corrección queda contada y explicada."""

from dataclasses import dataclass

import pandas as pd

from ..domain.profile import DomainProfile
from .ingest import SOURCE, RawData
from .schema import Schema, infer


@dataclass
class Dataset:
    frame: pd.DataFrame
    schema: Schema
    quality: dict
    profile: DomainProfile


def find_key(frame: pd.DataFrame, schema: Schema, profile: DomainProfile) -> list[str]:
    """Columnas que identifican una lectura; vacío si los datos son eventos sueltos."""
    if profile.key_columns and set(profile.key_columns) <= set(frame.columns):
        return list(profile.key_columns)
    if schema.id:
        return [schema.id]
    if not schema.time:
        return []
    key = [schema.time, *schema.dimensions]
    # Si muchas filas comparten la clave son eventos distintos, no lecturas en conflicto.
    return key if frame.duplicated(key).mean() < 0.05 else []


def clean(raw: RawData, profile: DomainProfile) -> Dataset:
    frame, schema, invalid = infer(raw.frame, profile)
    data_columns = [c for c in frame.columns if c != SOURCE]
    notes: list[str] = []
    original = len(frame)

    missing = {c: int(raw.frame[c].isna().sum()) for c in data_columns}
    frame = frame.dropna(how="all", subset=data_columns)
    empty_rows = original - len(frame)

    out_of_range: dict[str, int] = {}
    for name, metric in schema.metrics.items():
        if metric.kind != "column":
            continue
        bad = pd.Series(False, index=frame.index)
        if metric.valid_min is not None:
            bad |= frame[name] < metric.valid_min
        if metric.valid_max is not None:
            bad |= frame[name] > metric.valid_max
        out_of_range[name] = int(bad.sum())
        frame[name] = frame[name].mask(bad)

    no_time = 0
    if schema.time:
        no_time = int(frame[schema.time].isna().sum())
        frame = frame[frame[schema.time].notna()]
    else:
        notes.append("No se encontró una columna de fecha: los análisis en el tiempo no aplican.")

    before = len(frame)
    frame = frame.drop_duplicates(subset=data_columns, keep="first")
    duplicates = before - len(frame)

    key = find_key(frame, schema, profile)
    conflict_keys = conflict_rows = 0
    examples: list[dict] = []
    if key:
        repeated = frame[frame.duplicated(key, keep=False)]
        conflict_keys = int(repeated.drop_duplicates(key).shape[0])
        if conflict_keys:
            columns = [m for m, spec in schema.metrics.items() if spec.kind == "column"]
            for _, row in repeated.sort_values(key).head(6)[[*key, *columns, SOURCE]].iterrows():
                examples.append({k: None if pd.isna(v) else str(v) for k, v in row.items()})
            before = len(frame)
            if profile.conflict_policy == "mean":
                rules = {c: ("mean" if c in columns else "last")
                         for c in frame.columns if c not in key}
                frame = frame.groupby(key, as_index=False, dropna=False).agg(rules)
            else:
                frame = frame.drop_duplicates(key, keep=profile.conflict_policy)
            conflict_rows = before - len(frame)
    else:
        notes.append("Las filas parecen eventos independientes: no se buscaron conflictos.")

    if schema.time:
        frame = frame.sort_values(schema.time, kind="stable")
    frame = frame.reset_index(drop=True)

    columns = []
    for column in data_columns:
        role = ("tiempo" if column == schema.time else "métrica" if column in schema.metrics
                else "dimensión" if column in schema.dimensions
                else "identificador" if column == schema.id else "texto")
        values = frame[column]
        columns.append({
            "columna": column, "rol": role, "faltantes": missing[column],
            "faltantes_pct": round(100 * missing[column] / original, 2),
            "no_interpretables": invalid.get(column, 0),
            "fuera_de_rango": out_of_range.get(column, 0),
            "ceros": int((values == 0).sum()) if role == "métrica" else None,
            "distintos": int(values.nunique()),
        })
    policy = {"last": "se conservó la última lectura", "first": "se conservó la primera lectura",
              "mean": "se promediaron las lecturas"}[profile.conflict_policy]
    quality = {
        "filas_originales": original,
        "filas_finales": len(frame),
        "filas_vacias": empty_rows,
        "filas_sin_fecha": no_time,
        "duplicados_exactos": duplicates,
        "claves_en_conflicto": conflict_keys,
        "filas_descartadas_por_conflicto": conflict_rows,
        "criterio_conflictos": policy,
        "clave": key,
        "ejemplos_conflicto": examples,
        "columnas": columns,
        "archivos": raw.files,
        "avisos": [*raw.warnings[:20], *notes],
    }
    return Dataset(frame, schema, quality, profile)
