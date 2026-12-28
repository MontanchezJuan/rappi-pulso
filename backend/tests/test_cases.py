import json
import re

import pytest
from conftest import FakeGemini, build, make_settings
from fastapi.testclient import TestClient
from google.genai import errors
from test_analytics import hourly

from app.cases import actions
from app.cases.agent import claims_cause, investigate
from app.cases.detect import find_cases
from app.main import create_app

KEY = make_settings(gemini_api_key="clave-de-prueba")


def drop_case():
    """Ocho días con ventas de 100 + hora + ruido conocido y una caída a 5 el día 4 a las 15:00."""
    a = build(hourly(drop=(4, 15)))
    return a, next(c for c in find_cases(a) if c.kind == "evento")


def run(a, case, fake=None, use_gemini=False):
    extra = {"client_factory": fake} if fake else {}
    events = list(investigate(a, case, KEY, use_gemini, **extra))
    return {e["prueba"]["nombre"]: e["prueba"] for e in events[:-1]}, events[-1]


def pick(name, reason="Conviene saberlo ahora"):
    return "ejecutar_prueba", {"prueba": name, "motivo": reason}


def test_caso_con_cifras_verificables_a_mano():
    a, case = drop_case()
    assert (case.direction, str(case.start)) == ("caída", "2026-01-04 15:00:00")
    steps, end = run(a, case)
    assert steps["datos_completos"]["respuesta"] == "No faltan datos"
    # A las 15:00 los demás días valen 100 + 15 + (día % 3): entre 115 y 117.
    assert steps["rareza"]["veredicto"] == "si"
    assert "entre 115 y 117" in steps["rareza"]["hallazgo"]
    assert steps["recuperacion"]["datos"]["horas"] == 0
    assert steps["repeticion"]["veredicto"] == "no"
    # Otros siete días: 116, 117, 115, 117, 115, 116, 117. Mediana 116; diferencia 116 - 5 = 111.
    assert end["propuesta"]["impacto"].startswith("111 ventas por debajo")


def test_la_causa_siempre_queda_abierta():
    steps, end = run(*drop_case())
    assert list(steps)[-1] == "causa" and steps["causa"]["veredicto"] == "incierto"
    assert end["autor"] == "reglas"


def test_la_hora_puede_esconder_una_caida_mas_profunda():
    rows = ["fecha,zona,ventas"]
    for day in range(1, 9):
        for minute in range(0, 1440, 10):
            low = day == 4 and minute in (900, 910, 920)  # 15:00, 15:10 y 15:20
            rows.append(f"2026-01-{day:02d} {minute // 60:02d}:{minute % 60:02d},Norte,{0 if low else 100}")
    a = build("\n".join(rows))
    case = find_cases(a)[0]
    steps, end = run(a, case)
    # Tres de seis lecturas en cero: -50 % en la hora, pero -100 % en el peor momento.
    assert "50 %" in case.title and steps["profundidad"]["datos"]["cambio_pct"] == -100
    assert steps["profundidad"]["veredicto"] == "si"
    assert end["propuesta"]["impacto"].startswith("300 ventas")


def test_hueco_aislado_y_pausa_nocturna():
    a = build(hourly(skip={(3, h) for h in range(5, 10)}))
    case = next(c for c in find_cases(a) if c.kind == "hueco")
    steps, end = run(a, case)
    assert steps["hueco_repetido"]["veredicto"] == "no"
    assert steps["dia_afectado"]["datos"]["completitud_pct"] == 79.2  # 19 de 24 horas
    assert end["propuesta"]["impacto"] is None
    nightly = build(hourly(skip={(d, h) for d in range(1, 9) for h in range(0, 5)}))
    assert [c for c in find_cases(nightly) if c.kind == "hueco"] == []


def test_grupo_atipico_sin_fechas():
    rows = "".join(f"r{g}{i},Aliado {g},{2 if g == 4 else 4 + i % 2 / 10}\n"
                   for g in range(6) for i in range(40))
    a = build("resena_id,aliado,calificacion\n" + rows)
    cases = find_cases(a)
    assert [(c.kind, c.group) for c in cases] == [("grupo", "Aliado 4")]
    steps, _ = run(a, cases[0])
    assert steps["tamano_muestra"]["datos"]["registros"] == 40
    assert steps["valores_extremos"]["veredicto"] == "no"


def test_gemini_elige_el_orden_y_cierra_antes():
    a, case = drop_case()
    fake = FakeGemini(pick("repeticion"), pick("rareza"),
                      ("cerrar_caso", {"conclusion": "Las ventas cayeron 95,7 % y fue un hecho aislado."}))
    steps, end = run(a, case, fake, use_gemini=True)
    assert list(steps) == ["datos_completos", "repeticion", "rareza", "causa"]
    assert [s["elegida_por"] for s in steps.values()] == ["regla", "gemini", "gemini", "regla"]
    assert end["autor"] == "gemini" and end["omitidas"]
    result = fake.requests[1]["contents"][-1].parts[0].function_response.response
    assert result["veredicto"] == steps["repeticion"]["veredicto"]


@pytest.mark.parametrize("conclusion,reason", [
    ("Las ventas cayeron porque falló el sistema.", "causa"),
    ("Se perdieron 98.765 ventas.", "cifra")])
def test_conclusion_no_sustentada_se_reemplaza(conclusion, reason):
    a, case = drop_case()
    fake = FakeGemini(pick("rareza"), pick("repeticion"), ("cerrar_caso", {"conclusion": conclusion}))
    _, end = run(a, case, fake, use_gemini=True)
    assert end["autor"] == "reglas" and reason in end["aviso"]
    assert conclusion not in end["propuesta"]["mensaje"]


@pytest.mark.parametrize("text,expected", [
    ("Cayó debido a una falla.", True), ("Queda en duda qué lo originó.", False),
    ("Los datos no permiten saber qué lo provocó.", False), 
    ("La lluvia provocó la caída; falta confirmarlo.", True),
    ("Cayó en las 4 ciudades y ya se normalizó.", False)])
def test_distingue_afirmar_una_causa_de_dudar(text, expected):
    assert claims_cause(text) is expected


def test_si_gemini_falla_a_mitad_las_reglas_terminan():
    a, case = drop_case()
    overload = errors.ServerError(503, {"error": {"message": "x"}})
    steps, end = run(a, case, FakeGemini(pick("repeticion"), overload, overload), use_gemini=True)
    assert steps["repeticion"]["elegida_por"] == "gemini" and steps["rareza"]["elegida_por"] == "regla"
    assert "no respondió" in end["aviso"] and end["propuesta"]["mensaje"]


def test_prueba_inexistente_no_se_ejecuta():
    a, case = drop_case()
    steps, _ = run(a, case, FakeGemini(pick("borrar_datos"), pick("borrar_datos")), use_gemini=True)
    assert "borrar_datos" not in steps and "rareza" in steps


def read(response) -> list[dict]:
    return [json.loads(line[6:]) for line in response.text.splitlines() if line.startswith("data: ")]


def test_api_investiga_aprueba_y_no_envia_sin_webhook(client):
    data = client.get("/api/cases").json()
    case = data["casos"][0]
    assert not data["envio_configurado"] and "69,1 %" in case["titulo"]
    # La repetición termina exactamente con el mismo impacto que la propuesta.
    last = case["repeticion"]["puntos"][-1][3]
    events = read(client.post(f"/api/cases/{case['id']}/investigate", json={}))
    impact = events[-1]["propuesta"]["impacto"]
    assert abs(last) == pytest.approx(int(re.sub(r"\D", "", impact)))
    url = f"/api/cases/{case['id']}/decision"
    assert client.post(url, json={"decision": "aprobada", "message": " "}).status_code == 422
    result = client.post(url, json={"decision": "aprobada", "message": "Revisar"}).json()
    assert result["envio"] == "ninguno"
    assert client.get("/api/cases").json()["casos"][0]["decision"]["mensaje"] == "Revisar"
    client.post("/api/reset")
    assert client.get("/api/cases").json()["casos"][0]["decision"] is None
    assert client.post("/api/cases/nada/investigate", json={}).status_code == 404


def test_aprobar_envia_una_sola_vez_y_descartar_nunca(monkeypatch):
    sent = []
    monkeypatch.setattr(actions, "send", lambda url, message: sent.append((url, message)) or True)
    settings = make_settings(alert_webhook_url="https://ejemplo.test/secreto")
    with TestClient(create_app(settings)) as c:
        response = c.get("/api/cases")
        assert "secreto" not in response.text
        first, second = (f"/api/cases/{x['id']}/decision" for x in response.json()["casos"][:2])
        c.post(second, json={"decision": "descartada", "message": "x"})
        assert sent == []
        assert c.post(first, json={"decision": "aprobada", "message": "Hola"}).json()["envio"] == "enviado"
        assert c.post(first, json={"decision": "aprobada", "message": "Hola"}).status_code == 409
    assert sent == [("https://ejemplo.test/secreto", "Hola")]


def test_webhook_exige_https():
    assert actions.send("http://ejemplo.test/x", "hola") is False
