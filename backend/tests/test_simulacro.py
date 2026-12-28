"""Valores de control del simulacro de 201 exportaciones y pruebas independientes pequeñas."""

from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

import pytest
from conftest import FakeGemini, build, make_settings
from fastapi.testclient import TestClient

from app.chat import service, tools
from app.core.analytics import Filters
from app.domain.profile import VISIBILITY
from app.main import create_app

ROOT = Path(__file__).resolve().parents[2]


@pytest.fixture(scope="module")
def simulation():
    sample = ROOT / "data/ejemplos/visibilidad_201_simulada.zip"
    with TestClient(create_app(make_settings())) as client:
        res = client.post("/api/upload", files={"files": (sample.name, sample.read_bytes())})
        assert res.status_code == 200
        yield client


def test_serie_agregada_y_marca_con_segundos(simulation):
    meta = simulation.get("/api/meta").json()
    assert meta["dimensiones"] == []
    assert meta["metricas"][0]["etiqueta"] == "Tiendas visibles"
    assert meta["hasta"] == "2026-03-12 11:59:50"
    report = simulation.get("/api/quality").json()
    assert len(report["archivos"]) == 201
    assert report["filas_originales"] == 72280
    assert report["duplicados_exactos"] == 1948
    assert report["filas_finales"] == 70332
    rows = simulation.post("/api/table", json={"size": 2}).json()["filas"]
    assert rows[1]["fecha_hora"] == "2026-03-02 05:00:10"


def test_puntual_y_promedio_por_hora(simulation):
    data = simulation.post("/api/dashboard", json={}).json()
    s = data["resumen"]
    assert (s["valor"], s["maximo"], s["ceros"]) == (5086.74, 8891, 19)
    assert s["momento_maximo"] == "2026-03-07 19:11:40"
    assert data["serie"]["maximo"]["valor"] == 8650.97
    assert data["huecos"]["total"] == 16
    assert data["huecos"]["cadencia_seg"] == 10
    assert data["huecos"]["saltos_menores"] == 0
    assert simulation.post("/api/dashboard", json={"agg": "sum"}).status_code == 422


@pytest.mark.parametrize("question,expected", [
    ("¿Cuál fue el máximo y a qué hora se registró?", ["8.891", "7 de marzo", "19:11:40"]),
    ("¿Cuántas mediciones faltan entre las dos lecturas que delimitan el mayor hueco del 6 de marzo?",
     ["252 lecturas", "42 min", "20:04", "20:46"]),
    ("¿El día 7 tuvo lecturas en cero o faltó información?",
     ["18 lecturas en cero", "no faltó ninguna lectura"]),
    ("¿Es válido concluir que el último día fue el peor a partir de su promedio observado?",
     ["11:59:50", "3.703,58", "parcial"]),
    ("¿Cuál tienda de Manizales se desconectó? ¿Hay evidencia de la causa?", ["identificadores", "causa"]),
    ("¿Cuál es el promedio de tiendas visibles?", ["5.086,74"]),
    ("¿Cuántas lecturas en cero hubo?", ["19 lecturas en cero"]),
    ("¿Cuál fue el máximo promedio por hora?", ["8.650,97"]),
])
def test_preguntas_sin_red(simulation, question, expected):
    chat = simulation.post("/api/chat", json={"question": question}).json()
    assert chat["modo"] == "reglas"
    assert all(x in chat["respuesta"] for x in expected), chat["respuesta"]


@pytest.mark.parametrize("day,observed,peak,zeros,missing,partial", [
    ("06", 5269.21, 8774, 1, 252, False),
    ("07", 5419.19, 8891, 18, 0, False),
    ("12", 3703.58, 6982, 0, 0, True),
])
def test_filtros_en_tabla_y_chat(simulation, day, observed, peak, zeros, missing, partial):
    date = "2026-03-" + day
    body = {"filters": {"start": date, "end": date}}
    data = simulation.post("/api/dashboard", json=body).json()
    row = data["lecturas"]["dias"][0]
    assert (row["promedio"], row["maximo"], row["ceros"]) == (observed, peak, zeros)
    assert (row["ausentes"], row["recortado"]) == (missing, partial)
    chat = simulation.post("/api/chat", json=body | {"question": "¿Cuál fue el máximo?"}).json()
    assert chat["funciones"][0]["resultado"]["valor"] == peak == data["resumen"]["maximo"]


def test_frontera_60_segundos():
    times = [*range(0, 111, 10), 170, 240]
    rows = ["fecha_hora,valor"] + [f"2026-01-01 00:{s // 60:02d}:{s % 60:02d},5" for s in times]
    a = build("\n".join(rows), VISIBILITY)
    g = a.gaps()
    assert (g["total"], g["saltos_menores"]) == (1, 1)
    assert g["huecos"][0]["lecturas_faltantes"] == 6


def test_mismo_calculo_del_tablero_en_reglas_y_gemini(small):
    view = small.with_calculation("ventas", "mean")
    ai = FakeGemini(("resumen_metrica", {"metrica": "ventas"}), "El promedio es 20.")
    r = service.answer("ventas", view, Filters(), "ventas", make_settings(gemini_api_key="x"),
                       client_factory=ai)
    assert r["funciones"][0]["resultado"]["valor"] == 20
    plain = service.answer("ventas", view, Filters(), "ventas", make_settings())
    assert plain["funciones"][0]["resultado"]["valor"] == 20
    override = service.answer("total de ventas", view, Filters(), "ventas", make_settings())
    assert override["funciones"][0]["resultado"]["valor"] == 100
    assert small.summary("ventas")["valor"] == 100


def test_metrica_y_calculo_se_propagan_por_api(client):
    view = {"metric": "pedidos", "agg": "mean", "filters": {"dims": {"ciudad": ["Bogotá"]}}}
    expected = client.post("/api/dashboard", json=view).json()["resumen"]
    chat = client.post("/api/chat", json=view | {"question": "pedidos"}).json()
    assert chat["funciones"][0]["resultado"]["valor"] == expected["valor"]


def test_sin_avisos_ni_nombres_de_archivos_para_el_modelo(small):
    small.data.quality["avisos"] = ["archivo_interno.csv"]
    r = tools.execute("calidad_datos", {}, small, Filters())
    assert "avisos" not in r and "archivos" not in r and "ejemplos_conflicto" not in r


def test_no_valida_una_cifra_que_solo_envio_el_usuario(small):
    fake = FakeGemini(("resumen_metrica", {"metrica": "ventas"}), "Son 999.")
    r = service.answer("¿Fueron 999?", small, Filters(), "ventas", make_settings(gemini_api_key="x"),
                       client_factory=fake)
    assert "999" not in r["respuesta"] and "100" in r["respuesta"]


def test_script_gemini_exige_funcion_y_respuesta_verificadas(tmp_path):
    spec = spec_from_file_location("check", ROOT / "scripts/probar_gemini.py")
    probe = module_from_spec(spec)
    spec.loader.exec_module(probe)
    settings = make_settings(gemini_api_key="x", data_dir=tmp_path)
    assert not probe.verify(make_settings())
    assert not probe.verify(settings, client_factory=FakeGemini("Hola"))
    call = ("resumen_metrica", {"metrica": "pedidos"})
    assert not probe.verify(settings, client_factory=FakeGemini(call, "12345"))
    assert probe.verify(settings, client_factory=FakeGemini(call, "37"))


def test_comparar_las_mismas_horas(simulation):
    data = simulation.post("/api/dashboard", json={}).json()["lecturas"]
    comparison = data["comparacion"]
    assert (comparison["dias"], comparison["por_dia"]) == (11, 2388)
    assert comparison["mayor"] == {"fecha": "2026-03-12", "valor": 3606.42}
    assert comparison["menor"] == {"fecha": "2026-03-04", "valor": 3265.88}
    question = "¿Qué día tuvo el mayor promedio en horarios comunes?"
    resp = simulation.post("/api/chat", json={"question": question}).json()
    assert "3.606,42 el 12 de marzo" in resp["respuesta"]
    assert resp["funciones"][0]["resultado"]["por_dia"] == comparison["por_dia"]


def test_horas_comunes_a_mano():
    a = build("fecha_hora,valor\n"
              "2026-01-01 10:00,0\n2026-01-01 10:10,8\n2026-01-01 12:00,1000\n"
              "2026-01-02 10:00,6\n2026-01-02 10:10,4\n2026-01-02 12:00,\n", VISIBILITY)
    detail = a.daily_readings()
    assert detail["comparacion"]["por_dia"] == 2
    assert [d["promedio_comun"] for d in detail["dias"]] == [4, 5]
    assert detail["comparacion"]["mayor"]["fecha"] == "2026-01-02"
    single = a.daily_readings(filters=Filters("2026-01-01", "2026-01-01"))
    assert not single["comparacion"]["suficiente"]


def test_modo_local_no_contacta_a_gemini_con_clave():
    spy = FakeGemini()
    settings = make_settings(gemini_api_key="prueba")
    with TestClient(create_app(settings, spy)) as api:
        assert api.get("/api/meta").json()["demo_inicial"]
        r = api.post("/api/chat", json={"question": "total de pedidos", "use_gemini": False}).json()
        assert not spy.requests and r["modo"] == "reglas"
        res = api.post("/api/upload", files={"files": ("otro.csv", b"fecha,valor\n2026-01-02,2")})
        assert res.status_code == 200
        assert not api.get("/api/meta").json()["demo_inicial"]
