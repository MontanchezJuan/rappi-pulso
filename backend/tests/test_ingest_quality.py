import io
import zipfile

import pandas as pd
import pytest
from conftest import PROFILE, build

from app.core.ingest import IngestError, load_files
from app.core.quality import clean
from app.core.schema import parse_numbers, parse_times


def make_zip(**files) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        for name, content in files.items():
            archive.writestr(name, content)
    return buffer.getvalue()


def test_lee_varios_csv_y_zip_con_distinto_separador_y_codificacion():
    archive = make_zip(**{"dentro.csv": "Fecha;Región;Ventas\n2026-01-02;Nariño;5\n",
                          "__MACOSX/x.csv": "basura", "leeme.txt": "no"})
    raw = load_files([("a.csv", "Fecha,Región,Ventas\n2026-01-01,Bogotá,3\n".encode("cp1252")),
                      ("b.zip", archive)])
    assert list(raw.frame["region"]) == ["Bogotá", "Nariño"]
    assert len(raw.files) == 2


@pytest.mark.parametrize("name,content", [
    ("datos.xlsx", b"x"), ("roto.zip", b"no es zip"), ("vacio.csv", b"")])
def test_rechaza_archivos_invalidos(name, content):
    with pytest.raises(IngestError):
        load_files([(name, content)])


def test_zip_no_puede_superar_el_limite_descomprimido():
    with pytest.raises(IngestError, match="tamaño"):
        load_files([("a.zip", make_zip(**{"a.csv": "a,b\n" + "1,2\n" * 1000}))], max_unzipped=100)


def test_un_archivo_vacio_no_tumba_la_carga():
    raw = load_files([("a.csv", b"fecha,ventas\n2026-01-01,3\n"), ("b.csv", b"")])
    assert len(raw.frame) == 1 and "vacío" in raw.warnings[0]


def test_formato_ancho_se_convierte_a_largo_en_hora_local():
    hours = [f"Sun Feb 01 2026 0{h}:00:00 GMT-0500 (hora estándar de Colombia)" for h in range(1, 8)]
    data = clean(load_files([("w.csv", ("Serie," + ",".join(hours) + "\nx,1,2,3,4,5,6,7\n").encode())]),
                 PROFILE)
    assert len(data.frame) == 7
    assert data.frame[data.schema.time].iloc[0] == pd.Timestamp("2026-02-01 01:00")
    assert data.frame["valor"].sum() == 28


def test_duplicados_exactos_y_conflictos_se_cuentan_por_separado():
    a = build("fecha,zona,ventas,fallas\n"
              "2026-01-01 08:00,Norte,10,1\n2026-01-01 08:00,Norte,10,1\n"
              + "".join(f"2026-01-02 {h:02d}:00,Norte,{h},0\n" for h in range(24))
              + "2026-01-02 05:00,Norte,99,0\n")
    q = a.quality()
    assert (q["duplicados_exactos"], q["claves_en_conflicto"]) == (1, 1)
    assert q["filas_finales"] == 25
    assert 99 in a.data.frame["ventas"].tolist() and 5 not in a.data.frame["ventas"].tolist()


def test_eventos_con_la_misma_hora_no_son_conflictos():
    a = build("fecha,zona,ventas\n" + "".join(f"2026-01-0{d},Norte,{i}\n"
                                              for d in range(1, 4) for i in range(10)))
    assert a.quality()["claves_en_conflicto"] == 0 and len(a.data.frame) == 30


def test_nulos_invalidos_y_fuera_de_rango():
    rows = "".join(f"2026-01-01 {h:02d}:00,Norte,{h}\n" for h in range(10, 24))
    a = build("fecha,zona,ventas\n2026-01-01 01:00,Norte,N/A\n2026-01-01 02:00,Norte,abc\n"
              "2026-01-01 03:00,Norte,-5\n2026-01-01 04:00,Norte,0\n" + rows)
    column = next(c for c in a.quality()["columnas"] if c["columna"] == "ventas")
    assert (column["faltantes"], column["no_interpretables"], column["fuera_de_rango"]) == (1, 1, 1)
    assert column["ceros"] == 1  # un cero es un dato, no un faltante
    assert a.summary("ventas")["validos"] == 15


def test_numeros_y_fechas_en_formato_colombiano():
    assert parse_numbers(pd.Series(["$ 1.234,50", "2.000,00"])).tolist() == [1234.5, 2000]
    assert parse_numbers(pd.Series(["$1,234.50", "$2,000"])).tolist() == [1234.5, 2000]
    zone = "America/Bogota"
    assert parse_times(pd.Series(["05/02/2026"]), zone)[0] == pd.Timestamp("2026-02-05")
    assert parse_times(pd.Series(["02/25/2026"]), zone)[0] == pd.Timestamp("2026-02-25")
    assert parse_times(pd.Series(["2026-02-05T03:00:00Z"]), zone)[0] == pd.Timestamp("2026-02-04 22:00")
