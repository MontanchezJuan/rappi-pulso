import pytest
from conftest import build

from app.core.analytics import Filters, QueryError


def test_calculos_verificables_a_mano(small):
    assert small.summary("ventas")["valor"] == 100
    assert small.summary("ventas", "mean")["valor"] == 20  # el nulo no cuenta como cero
    assert small.summary("ventas")["faltantes"] == 1
    assert small.summary("registros")["valor"] == 6


def test_razon_es_suma_sobre_suma_y_no_promedio_de_porcentajes(small):
    assert small.summary("tasa")["valor"] == 26  # 26 fallas / 100 ventas


def test_ranking_y_participacion(small):
    rows = small.ranking("zona", "ventas")["filas"]
    assert [(r["grupo"], r["valor"], r["participacion"]) for r in rows] == [
        ("Norte", 70, 70), ("Sur", 30, 30)]


def test_filtros_de_fecha_incluyen_el_dia_final_y_se_combinan(small):
    f = Filters("2026-01-01", "2026-01-01")
    assert small.summary("ventas", filters=f)["valor"] == 60
    assert small.summary("ventas", filters=f.narrow(Filters(dims={"zona": ["Sur"]})))["valor"] == 30


def test_narrow_nunca_amplia_el_filtro_activo(small):
    active = Filters("2026-01-01", "2026-01-01", {"zona": ["Norte"]})
    wider = active.narrow(Filters("2025-01-01", "2027-01-01", {"zona": ["Norte", "Sur"]}))
    assert wider == active
    assert not small.summary("ventas", filters=active.narrow(
        Filters(dims={"zona": ["Sur"]})))["suficiente"]


def test_sin_datos_se_declara_insuficiente(small):
    result = small.summary("ventas", filters=Filters("2030-01-01"))
    assert result["suficiente"] is False and "valor" not in result


def test_parametros_desconocidos(small):
    with pytest.raises(QueryError):
        small.summary("ganancias")
    with pytest.raises(QueryError):
        small.ranking("tienda", "ventas")
    with pytest.raises(QueryError):
        small.summary("ventas", filters=Filters("2026-02-31"))


def hourly(skip=(), drop=None, days=8) -> str:
    rows = ["fecha,zona,ventas"]
    for day in range(1, days + 1):
        for hour in range(24):
            if (day, hour) not in skip:
                value = 5 if (day, hour) == drop else 100 + hour + day % 3
                rows.append(f"2026-01-{day:02d} {hour:02d}:00,Norte,{value}")
    return "\n".join(rows)


def test_huecos_no_se_confunden_con_ceros():
    a = build(hourly(skip={(3, h) for h in range(5, 10)}).replace("2026-01-02 04:00,Norte,106",
                                                                  "2026-01-02 04:00,Norte,0"))
    gaps = a.gaps()
    assert gaps["total"] == 1
    assert gaps["huecos"][0] == {"desde": "2026-01-03 05:00", "hasta": "2026-01-03 10:00",
                                 "minutos": 300, "lecturas_faltantes": 5}
    series = dict(a.timeseries("ventas", freq="1h")["puntos"])
    assert series["2026-01-03 06:00"] is None and series["2026-01-02 04:00"] == 0


def test_dia_incompleto_queda_marcado():
    a = build(hourly(skip={(3, h) for h in range(5, 15)}))
    low = a.timeseries("ventas", freq="1D")["minimo"]
    assert low["momento"].startswith("2026-01-03") and low["incompleto"]


def test_huecos_sin_ritmo_regular_es_insuficiente():
    a = build("fecha,zona,ventas\n" + "\n".join(
        f"2026-01-{d:02d} {(d * d) % 24:02d}:{(d ** 3) % 60:02d},Norte,{d}" for d in range(1, 28)))
    assert a.gaps()["suficiente"] is False


def test_anomalia_conocida_y_minimo_de_dias():
    found = build(hourly(drop=(4, 15))).anomalies("ventas")
    assert found["total"] == 1
    assert found["eventos"][0]["desde"] == "2026-01-04 15:00"
    assert found["eventos"][0]["tipo"] == "caída"
    assert build(hourly(drop=(2, 15), days=3)).anomalies("ventas")["suficiente"] is False


def test_comparar_periodos(small):
    r = small.compare("2026-01-01", "2026-01-01", "2026-01-02", "2026-01-02", "ventas")
    assert (r["diferencia"], r["cambio_pct"]) == (-20, -33.3)
