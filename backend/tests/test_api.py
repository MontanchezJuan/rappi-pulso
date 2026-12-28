import pytest
from conftest import FakeGemini, make_settings
from fastapi.testclient import TestClient

from app.main import create_app

FILTERS = [
    {}, {"start": "2026-02-05", "end": "2026-02-07"}, {"dims": {"ciudad": ["Cali"]}},
    {"start": "2026-02-10", "end": "2026-02-10", "dims": {"ciudad": ["Bogotá"], "categoria": ["Mercado"]}}]


def test_health_y_meta_no_exponen_la_clave():
    with TestClient(create_app(make_settings(gemini_api_key="SECRETA-123"))) as c:
        assert c.get("/health").json() == {"status": "ok", "datos_cargados": True}
        response = c.get("/api/meta")
        assert response.json()["gemini_configurado"] is True
        assert "SECRETA" not in response.text
    assert "SECRETA" not in repr(make_settings(gemini_api_key="SECRETA-123"))


@pytest.mark.parametrize("filters", FILTERS)
@pytest.mark.parametrize("metric,words", [
    ("pedidos", "total de pedidos"), ("tasa_cancelacion", "tasa de cancelación"),
    ("tiempo_entrega_min", "promedio de tiempo de entrega")])
def test_dashboard_y_chat_dan_la_misma_cifra(filters, metric, words):
    fake = FakeGemini(("resumen_metrica", {"metrica": metric}), "Listo.")
    with TestClient(create_app(make_settings(gemini_api_key="x"), fake)) as c:
        body = {"metric": metric, "filters": filters}
        panel = c.post("/api/dashboard", json=body).json()["resumen"]
        ai = c.post("/api/chat", json=body | {"question": words}).json()
    with TestClient(create_app(make_settings())) as c:
        rules = c.post("/api/chat", json=body | {"question": words}).json()
    assert (ai["modo"], rules["modo"]) == ("gemini", "reglas")
    for answer in (ai, rules):
        assert answer["funciones"][0]["resultado"]["valor"] == panel["valor"]


def test_serie_ranking_y_resumen_son_coherentes(client):
    d = client.post("/api/dashboard", json={"metric": "pedidos", "by": "ciudad"}).json()
    total = d["resumen"]["valor"]
    assert sum(v or 0 for _, v in d["serie"]["puntos"]) == total
    assert sum(r["valor"] for r in d["ranking"]["filas"]) == total


def test_detecta_los_problemas_sembrados_en_los_datos_sinteticos(client):
    q = client.get("/api/quality").json()
    assert (q["duplicados_exactos"], q["claves_en_conflicto"]) == (52, 8)
    d = client.post("/api/dashboard", json={"metric": "pedidos"}).json()
    assert d["huecos"]["huecos"][0]["desde"] == "2026-02-06 09:00"
    assert d["anomalias"]["eventos"][0]["desde"] == "2026-02-10 18:00"


def test_seleccion_vacia_no_rompe_el_dashboard(client):
    r = client.post("/api/dashboard", json={"filters": {"start": "2030-01-01"}})
    assert r.status_code == 200 and r.json()["resumen"]["suficiente"] is False


def test_errores_de_parametros(client):
    assert client.post("/api/dashboard", json={"metric": "nada"}).status_code == 422
    assert client.post("/api/chat", json={"question": ""}).status_code == 422
    assert client.get("/api/no-existe").status_code == 404


def test_tabla_paginada_y_filtrada(client):
    r = client.post("/api/table", json={"size": 5, "page": 2, "filters": {"dims": {"ciudad": ["Cali"]}}})
    assert len(r.json()["filas"]) == 5 and {f["ciudad"] for f in r.json()["filas"]} == {"Cali"}


def test_carga_reemplaza_y_reset_restaura(client):
    csv = b"fecha,canal,monto\n" + b"".join(b"2026-03-%02d,web,%d\n" % (d, d) for d in range(1, 11))
    assert client.post("/api/upload", files=[("files", ("nuevo.csv", csv))]).status_code == 200
    meta = client.get("/api/meta").json()
    assert meta["titulo"] == "Análisis de datos" and meta["registros"] == 10
    bad = client.post("/api/upload", files=[("files", ("x.pdf", b"x"))])
    assert bad.status_code == 422 and client.get("/api/meta").json()["registros"] == 10
    client.post("/api/reset")
    assert client.get("/api/meta").json()["registros"] == 7992


def test_cargas_desactivadas_y_limite_de_preguntas():
    with TestClient(create_app(make_settings(allow_uploads=False, chat_per_minute=1))) as c:
        assert c.post("/api/upload", files=[("files", ("a.csv", b"a"))]).status_code == 403
        assert c.post("/api/chat", json={"question": "total de pedidos"}).status_code == 200
        assert c.post("/api/chat", json={"question": "total de pedidos"}).status_code == 429


def test_arranca_aunque_falten_los_datos(tmp_path):
    with TestClient(create_app(make_settings(data_dir=tmp_path))) as c:
        assert c.get("/health").json()["datos_cargados"] is False
        assert c.get("/api/meta").status_code == 503
