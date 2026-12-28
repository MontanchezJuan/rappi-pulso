import pytest
from conftest import FakeGemini, make_settings
from google.genai import errors

from app.chat import service, tools
from app.chat.wording import unverified_numbers
from app.core.analytics import Filters

KEY = make_settings(gemini_api_key="clave-de-prueba")
RULES = make_settings()


def ask(question, analyzer, fake=None, active=Filters(), settings=KEY):
    extra = {"client_factory": fake} if fake else {}
    return service.answer(question, analyzer, active, "ventas", settings, **extra)


def test_gemini_elige_funcion_y_python_calcula(small):
    fake = FakeGemini(("resumen_metrica", {"metrica": "ventas"}), "Las ventas sumaron 100.")
    r = ask("¿Cuánto se vendió?", small, fake)
    assert (r["modo"], r["modelo"], r["respuesta"]) == ("gemini", "modelo-a", "Las ventas sumaron 100.")
    assert r["funciones"][0]["funcion"] == "resumen_metrica"
    assert r["funciones"][0]["resultado"]["valor"] == 100
    reply = fake.requests[1]["contents"][-1].parts[0].function_response
    assert reply.id == "1" and reply.response["valor"] == 100


def test_filtros_activos_se_imponen_aunque_el_modelo_pida_otra_cosa(small):
    fake = FakeGemini(("resumen_metrica", {"metrica": "ventas", "fecha_inicio": "2020-01-01"}), "Son 40.")
    r = ask("ventas", small, fake, Filters("2026-01-02", "2026-01-02"))
    assert r["funciones"][0]["resultado"]["valor"] == 40
    assert r["funciones"][0]["resultado"]["filtros_aplicados"]["desde"] == "2026-01-02"


def test_cifra_inventada_se_reemplaza(small):
    fake = FakeGemini(("resumen_metrica", {"metrica": "ventas"}), "Las ventas fueron 12.345.")
    r = ask("ventas", small, fake)
    assert "12.345" not in r["respuesta"] and "100" in r["respuesta"] and r["aviso"]


def test_cifra_sin_consultar_datos_se_descarta(small):
    r = ask("total de ventas", small, FakeGemini("Fueron 987."))
    assert r["modo"] == "reglas" and "100" in r["respuesta"]


@pytest.mark.parametrize("name,args", [
    ("borrar_todo", {}), ("resumen_metrica", {"metrica": "ganancias"}),
    ("resumen_metrica", {"metrica": "ventas", "sql": "DROP TABLE x"}),
    ("ranking_por_dimension", {"metrica": "ventas"}),
    ("resumen_metrica", {"metrica": "ventas", "filtros": [{"columna": "zona", "valores": ["Oeste"]}]}),
    ("resumen_metrica", {"metrica": "ventas", "filtros": ["zona"]}),
    ("resumen_metrica", {"metrica": "ventas", "fecha_inicio": "ayer"})])
def test_solo_funciones_y_parametros_autorizados(small, name, args):
    assert tools.execute(name, args, small, Filters())["suficiente"] is False


@pytest.mark.parametrize("failure,text", [
    (errors.ClientError(429, {"error": {"message": "x"}}), "cupo"),
    (errors.ServerError(503, {"error": {"message": "x"}}), "no respondió"),
    (TimeoutError(), "conexión")])
def test_si_gemini_falla_usa_reglas_y_lo_avisa(small, failure, text):
    fake = FakeGemini(failure, failure)
    r = ask("total de ventas", small, fake)
    assert [x["model"] for x in fake.requests] == ["modelo-a", "modelo-b"]
    assert r["modo"] == "reglas" and text in r["aviso"] and "100" in r["respuesta"]


def test_segundo_modelo_responde_si_falla_el_primero(small):
    fake = FakeGemini(errors.ClientError(429, {}), ("resumen_metrica", {"metrica": "ventas"}), "Son 100.")
    assert ask("ventas", small, fake)["modelo"] == "modelo-b"


@pytest.mark.parametrize("question,tool,expected", [
    ("¿Cuántas ventas hubo?", "resumen_metrica", "100"),
    ("¿Cuál fue el promedio de ventas?", "resumen_metrica", "20"),
    ("ventas en Sur el 1 de enero", "resumen_metrica", "30"),
    ("¿Qué zona tuvo más ventas?", "ranking_por_dimension", "Norte: 70"),
    ("compara las ventas del 1 y el 2 de enero", "comparar_periodos", "-33,3 %"),
    ("ventas entre el 1 y el 2 de enero", "resumen_metrica", "100"),
    ("ventas del 1 al 2 de enero", "resumen_metrica", "100"),
    ("¿Qué día tuvo más ventas?", "serie_temporal", "60 el 1 de enero"),
    ("¿Hay duplicados?", "calidad_datos", "Duplicados exactos: 0")])
def test_reglas(small, question, tool, expected):
    r = ask(question, small, settings=RULES)
    assert r["funciones"][0]["funcion"] == tool and expected in r["respuesta"]


@pytest.mark.parametrize("question", [
    "¿Cuál fue la ganancia total?", "ventas en Cartagena", "¿Qué repartidor vendió más?",
    "ventas de ayer", "hola"])
def test_reglas_no_inventan_cuando_no_entienden(small, question):
    r = ask(question, small, settings=RULES)
    assert r["funciones"] == [] and r["suficiente"] is False


def test_verificador_acepta_redondeos_y_formatos():
    results = [{"valor": 1234567.89, "tasa": 26.04, "momento": "2026-01-05 08:00", "filas": [1, 2, 3]}]
    good = "Fueron 1.234.567,89 (1,2 millones), 26 %, el 5 de enero a las 08:00 en 3 grupos."
    assert unverified_numbers(good, results) == []
    assert unverified_numbers("Creció 47 %", results) == ["47"]
