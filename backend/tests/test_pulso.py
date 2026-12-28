"""Cifras calculadas aparte (ChatGPT y a mano) y casos límite. Aquí se comparan; la app nunca las usa."""

import time
from datetime import datetime, timedelta
from types import SimpleNamespace

import numpy as np
import pytest
from fastapi.testclient import TestClient
from google.genai import errors

from app import chat, metrics, rules, tools
from app.config import Settings
from app.main import create_app
from app.metrics import Window
from app.series import build, load, parse_stamp

CASE = Window("2026-02-10", "15:00", "17:00")
GAP = Window("2026-02-08", "19:00", "20:00")


@pytest.fixture(scope="session")
def s():
    return load(Settings().data_file)


@pytest.fixture(scope="session")
def client():
    return TestClient(create_app(Settings(gemini_api_key="")))


def test_stamp_ignores_system_language():
    stamp = "Wed Feb 11 2026 13:59:40 GMT-0500 (hora est\ufffdndar de Colombia)"
    assert parse_stamp(stamp) == datetime(2026, 2, 11, 13, 59, 40)


def test_dataset(s):
    assert s.stats == {"archivos": 201, "lecturas": 69128, "repetidas": 1987, "conflictos": 0, "unicas": 67141,
                       "saltos": 17, "inicio": "2026-02-01 06:11:20", "fin": "2026-02-11 15:00:00"}


def test_extremes(s):
    top = metrics.extreme(s, Window(), "maximo")
    assert (top["valor"], top["dia"], top["hora"]) == (6198472, "2026-02-06", "16:01:10")
    low = metrics.extreme(s, CASE)
    assert (low["valor"], low["hora"], low["referencia"]) == (1600223, "16:17:50", 5609881)
    assert (low["variacion_pct"], low["dias_previos"]) == (-71.47, 9)


def test_coverage_and_hour(s):
    assert metrics.coverage(s, CASE)["lecturas"] == 720
    assert metrics.compare_to_reference(s, Window("2026-02-10", "16:00", "17:00"))["variacion_pct"] == -40.3
    gap = metrics.summary(s, GAP)
    assert (gap["cobertura"]["lecturas"], gap["cobertura"]["esperadas"]) == (3, 360)
    assert gap["comparacion"]["variacion_pct"] is None


@pytest.mark.parametrize("threshold,cross,fire,total", [
    (20, "15:25:50", "15:26:50", 4), (25, "15:26:30", "15:27:30", 1),
    (50, "15:29:10", "15:30:10", 1), (75, None, None, 0)])
def test_alerts(s, threshold, cross, fire, total):
    r = metrics.simulate(s, CASE, threshold, 60)
    assert (r["primer_cruce"], r["primer_aviso"], r["total_avisos"]) == (cross, fire, total)


def synthetic(last_day):
    """Tres días planos en 100 y un cuarto día con los valores dados (None = sin lectura)."""
    start, values = datetime(2026, 1, 1, 10), {}
    for d in range(3):
        for i in range(len(last_day)):
            values[start + timedelta(days=d, seconds=10 * i)] = 100
    for i, v in enumerate(last_day):
        if v is not None:
            values[start + timedelta(days=3, seconds=10 * i)] = v
    return build(values, {})


@pytest.mark.parametrize("last_day,expected", [
    ([80] * 7, 1),  # umbral inclusivo: siete lecturas abarcan 60 s
    ([80] * 6 + [100], 0),
    ([80] * 6 + [None] + [80] * 6, 0),  # un hueco reinicia el conteo
    ([80] * 7 + [100] + [80] * 7, 2)])
def test_alert_persistence(last_day, expected):
    s = synthetic(last_day)
    cols = slice(3600, 3600 + len(last_day))
    assert len(metrics.alerts(s, 3, cols, 20, 60)) == expected


def test_reference_never_uses_the_future(s):
    """Borrar todo lo posterior no puede cambiar la referencia de un día."""
    values = {datetime.combine(s.days[r], datetime.min.time()) + timedelta(seconds=10 * int(c)): int(s.observed[r, c])
              for r, c in zip(*np.nonzero(~np.isnan(s.observed)), strict=True) if r <= 5}
    np.testing.assert_array_equal(build(values, {}).reference[5], s.reference[5])


@pytest.mark.parametrize("question,name,args", [
    ("¿Cuál fue el mínimo del 10 de febrero entre las tres y las cinco de la tarde?", "extremo",
     {"dia": "2026-02-10", "desde": "15:00", "hasta": "17:00", "tipo": "minimo"}),
    ("¿Qué pasó el 8 de febrero entre las 19:00 y las 20:00?", "resumen",
     {"dia": "2026-02-08", "desde": "19:00", "hasta": "20:00"}),
    ("¿Cuándo habría avisado una alerta del 25 %?", "simular_alerta", {"umbral": 25}),
    ("Si pongo una alarma cuando baje a la mitad, ¿a qué hora me entero?", "simular_alerta", {"umbral": 50}),
    ("Compara el 10 y el 9 de febrero de 3 a 5 pm", "comparar_dias",
     {"dia": "2026-02-10", "otro_dia": "2026-02-09", "desde": "15:00", "hasta": "17:00"}),
    # Errores que encontró una revisión con ChatGPT: perdía el día y leía el 20 % como fecha.
    ("¿Cuál fue el mínimo el domingo 8 entre las 18:00 y las 19:00?", "extremo",
     {"dia": "2026-02-08", "desde": "18:00", "hasta": "19:00", "tipo": "minimo"}),
    ("¿Cuándo habría sonado una alerta si la caída superaba el 20 % durante un minuto?", "simular_alerta",
     {"umbral": 20, "duracion_s": 60}),
    ("¿Cuándo avisa si cae el 10 por ciento por dos minutos?", "simular_alerta", {"umbral": 10, "duracion_s": 120}),
    ("¿Qué pasó el domingo 8?", "resumen", {"dia": "2026-02-08"}),
    ("¿Cuál fue el máximo del 6?", "extremo", {"dia": "2026-02-06", "tipo": "maximo"}),
    ("Alerta del 20 % el martes 10", "simular_alerta", {"dia": "2026-02-10", "umbral": 20}),
    ("¿Qué pasó el 10 de marzo?", "resumen", {"dia": "2026-03-10"}),  # fuera de la muestra, no el 10 de febrero
    ("¿Cuántas tiendas cerraron?", "fuera_de_alcance", {"tema": "tiendas"}),
    ("¿Por qué cayó?", "fuera_de_alcance", {"tema": "causa"})])
def test_rules(question, name, args):
    found, params = rules.interpret(question)
    assert found == name
    assert params == args


def test_unknown_question_is_not_guessed():
    assert rules.interpret("Cuéntame un chiste") is None
    assert rules.interpret("¿Qué pasó el domingo?") is None  # hay dos domingos: mejor preguntar


@pytest.mark.parametrize("pasted", ["abc", " abc\n", '"abc"', "'abc'", "GEMINI_API_KEY=abc", 'GEMINI_API_KEY="abc"'])
def test_key_survives_a_careless_paste(monkeypatch, pasted):
    monkeypatch.setenv("GEMINI_API_KEY", pasted)
    assert Settings().gemini_api_key == "abc"


def test_question_overrides_filter(s):
    r = tools.execute("extremo", {"tipo": "minimo", "dia": "2026-02-09"}, s, CASE)
    assert (r["accion"]["dia"], r["accion"]["desde"], r["accion"]["hasta"]) == ("2026-02-09", "06:30", "24:00")
    same = tools.execute("extremo", {"tipo": "minimo"}, s, CASE)
    assert same["accion"]["momento"]["hora"] == "16:17:50"


def test_dashboard_and_chat_agree(client):
    window = {"dia": "2026-02-10", "desde": "15:00", "hasta": "17:00"}
    low = client.get("/api/ventana", params=window).json()["resumen"]["minimo"]
    body = client.post("/api/chat", json={"pregunta": "¿Cuál fue el mínimo?", "ventana": window}).json()
    assert body["modo"] == "local"
    assert body["accion"]["momento"]["hora"] == low["hora"]
    assert tools.num(low["valor"]) in body["respuesta"]


def test_bad_window(client):
    assert client.get("/api/ventana", params={"dia": "2026-03-01"}).status_code == 422
    assert client.get("/api/ventana", params={"desde": "17:00", "hasta": "15:00"}).status_code == 422
    assert client.get("/api/alerta", params={"dia": "2026-02-10", "umbral": 5}).status_code == 422


def fake_gemini(*calls):
    """Un Gemini que devuelve estas llamadas, o que falla si no recibe ninguna."""
    def generate(**_):
        if not calls:
            raise TimeoutError
        return SimpleNamespace(function_calls=[SimpleNamespace(name=n, args=a) for n, a in calls])
    return lambda _: SimpleNamespace(models=SimpleNamespace(generate_content=generate))


KEY = Settings(gemini_api_key="x")


def test_python_writes_the_answer(s):
    r = chat.answer("¿Y el mínimo?", [], s, CASE, KEY, fake_gemini(("extremo", {"tipo": "minimo"})))
    assert r["modo"] == "gemini" and "1.600.223" in r["respuesta"] and "−71,47 %" in r["respuesta"]
    assert r["accion"]["momento"]["hora"] == "16:17:50"


def test_comparison_direction_depends_on_order(s):
    """Caso real: Gemini redactó este sentido al revés."""
    w = Window("2026-02-08", "18:00", "19:00")
    args = {"desde": "18:00", "hasta": "19:00"}
    first = tools.execute("comparar_dias", args | {"dia": "2026-02-08", "otro_dia": "2026-02-01"}, s, w)["texto"]
    other = tools.execute("comparar_dias", args | {"dia": "2026-02-01", "otro_dia": "2026-02-08"}, s, w)["texto"]
    assert "18,74 % por debajo del domingo 1" in first
    assert "23,07 % por encima del domingo 8" in other


def test_two_topics_and_bad_parameters(s):
    r = chat.answer("?", [], s, CASE, KEY, fake_gemini(
        ("fuera_de_alcance", {"tema": "tiendas"}), ("fuera_de_alcance", {"tema": "causa"})))
    assert "no identifica tiendas" in r["respuesta"] and "no por qué" in r["respuesta"]
    r = chat.answer("?", [], s, CASE, KEY, fake_gemini(("resumen", {"dia": "2030-01-01"})))
    assert "La muestra va del" in r["respuesta"]


def test_falls_back_without_gemini(s):
    r = chat.answer("¿Cuál fue el mínimo?", [], s, CASE, KEY, fake_gemini())
    assert r["modo"] == "local" and "16:17:50" in r["respuesta"] and r["aviso"]


@pytest.mark.parametrize("value,expected", [(None, 10), ("7", 10), ("15", 15)])
def test_timeout_respects_the_gemini_minimum(monkeypatch, value, expected):
    """Caso real: con 7 s Gemini rechazaba todas las consultas de la versión publicada."""
    monkeypatch.delenv("GEMINI_TIMEOUT_S", raising=False)
    if value:
        monkeypatch.setenv("GEMINI_TIMEOUT_S", value)
    assert Settings().gemini_timeout_s == expected


def test_notice_names_the_gemini_error_without_details(s):
    def generate(**_):
        raise errors.ClientError(400, {"error": {"code": 400, "status": "INVALID_ARGUMENT", "message": "secreto"}})
    broken = lambda _: SimpleNamespace(models=SimpleNamespace(generate_content=generate))  # noqa: E731
    r = chat.answer("¿Cuál fue el mínimo?", [], s, CASE, KEY, broken)
    assert r["modo"] == "local" and "400 INVALID_ARGUMENT" in r["aviso"] and "secreto" not in r["aviso"]


def test_local_mode_answers_both_topics(s):
    r = chat.local("¿Cuántas tiendas cerraron y por qué?", s, CASE)
    assert "no identifica tiendas" in r["respuesta"] and "no por qué" in r["respuesta"]


def test_sunday_alerts_vanish_against_last_sunday(s):
    days = {d["dia"][-2:]: d for d in metrics.simulate(s, CASE, 20, 60)["por_dia"]}
    assert (days["08"]["avisos"], days["08"]["avisos_semana_anterior"]) == (3, 0)
    assert (days["10"]["avisos"], days["10"]["avisos_semana_anterior"]) == (1, 1)
    assert days["04"]["avisos_semana_anterior"] is None


def test_second_drop_on_sunday(s):
    w = Window("2026-02-08", "18:00", "19:00")
    low = metrics.extreme(s, w)
    assert (low["valor"], low["hora"], low["variacion_pct"]) == (2277694, "18:36:20", -56.31)
    # También resalta frente al domingo anterior, así que no es solo el efecto del día.
    sunday = {d["dia"]: d for d in metrics.simulate(s, w, 20, 60)["por_dia"]}["2026-02-08"]
    assert sunday["avisos_semana_anterior"] >= 1


def test_out_of_range_threshold_is_not_replaced(s):
    """Lo encontró ChatGPT: «una alerta del 5 %» ejecutaba en silencio una del 20 %."""
    r = chat.local("¿Cuándo sonaría una alerta del 5 %?", s, CASE)
    assert "entre 10 % y 80 %" in r["respuesta"] and r["accion"] is None
    assert "entre 10 % y 80 %" in chat.local("Avísame si cae 100 %", s, CASE)["respuesta"]
    r = chat.local("¿Y una alerta del 12,5 %?", s, CASE)
    assert r["accion"]["umbral"] == 12.5 and "12,5 %" in r["respuesta"]


@pytest.mark.parametrize("window", [
    {"dia": "2026-02-10", "desde": "15:30", "hasta": "16:00"}, {"dia": "2026-02-10", "desde": "14:30", "hasta": "17:15"},
    {"desde": "15:00", "hasta": "17:00"}, {"dia": "2026-02-08", "desde": "00:00", "hasta": "24:00"}])
def test_table_matches_the_header(client, window):
    """Lo encontró ChatGPT: con media hora elegida, la tabla mostraba la hora completa."""
    body = client.get("/api/ventana", params=window).json()
    cover, rows = body["resumen"]["cobertura"], body["horas"]
    assert sum(r["lecturas"] for r in rows) == cover["lecturas"]
    if len(rows) == 1:
        assert (rows[0]["desde"], rows[0]["hasta"], rows[0]["esperadas"]) == ("15:30", "16:00", 180)
        assert rows[0]["variacion_pct"] == body["resumen"]["comparacion"]["variacion_pct"]


def test_whole_day_starts_with_the_monitor(s):
    """Ningún día tiene lecturas de madrugada: pedir un día completo no debe responder «faltan datos»."""
    for day in range(2, 11):
        r = tools.execute("resumen", {"dia": f"2026-02-{day:02d}"}, s, Window("2026-02-01"))
        assert r["accion"]["desde"] == "06:30" and r["datos"]["cobertura"]["suficiente"], day


def test_gap_answer_leads_with_the_missing_data(s):
    text = tools.execute("resumen", {}, s, GAP)["texto"]
    assert text.index("3 de 360") < text.index("3.809.549") and "no significa" in text


def timed_gemini(*delays):
    """Un Gemini en el que cada modelo tarda lo indicado."""
    def generate(model, **_):
        time.sleep(delays[KEY.gemini_models.index(model)])
        return SimpleNamespace(function_calls=[SimpleNamespace(name="extremo", args={"tipo": "minimo"})])
    return lambda _: SimpleNamespace(models=SimpleNamespace(generate_content=generate))


def test_second_model_covers_a_slow_first(s, monkeypatch):
    monkeypatch.setattr(chat, "HEDGE_S", 0.05)
    r = chat.answer("¿Y el mínimo?", [], s, CASE, KEY, timed_gemini(0.8, 0))
    assert (r["modo"], r["modelo"]) == ("gemini", KEY.gemini_models[1])


def test_gives_up_on_time(s, monkeypatch):
    monkeypatch.setattr(chat, "HEDGE_S", 0.02)
    monkeypatch.setattr(chat, "PATIENCE_S", 0.1)
    start = time.monotonic()
    r = chat.answer("¿Cuál fue el mínimo?", [], s, CASE, KEY, timed_gemini(0.8, 0.8))
    assert r["modo"] == "local" and r["aviso"] and time.monotonic() - start < 0.5


def test_whole_day_rules(s):
    """Con 20 % durante 1 min suena 19 veces en siete días; con 25 % durante 30 s, solo en las dos caídas."""
    day = Window("2026-02-10", "06:30", "24:00")
    loose, strict = metrics.simulate(s, day, 20, 60), metrics.simulate(s, day, 25, 30)
    assert (loose["total_avisos"], strict["total_avisos"]) == (19, 3)
    assert {d["dia"][-2:]: d["avisos"] for d in strict["por_dia"] if d["avisos"]} == {"08": 2, "10": 1}
    assert strict["peor"]["hora"] == "16:17:50" and strict["antes_del_peor_s"] == 50 * 60 + 50
    # El 10 suena dos veces temprano: el aviso que se muestra es el de la caída más fuerte.
    assert (loose["primer_aviso"], loose["aviso"], loose["cruce"]) == ("06:35:40", "15:26:50", "15:25:50")
    assert (loose["avisos_previos"], loose["antes_del_peor_s"]) == (2, 51 * 60)
    sunday = metrics.simulate(s, Window("2026-02-08", "06:30", "24:00"), 25, 30)
    assert [a["aviso"] for a in sunday["avisos"]] == [a["aviso"] for a in metrics.simulate(
        s, Window("2026-02-08", "18:00", "19:00"), 25, 30)["avisos"]]
