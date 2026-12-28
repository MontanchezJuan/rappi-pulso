"""Genera datos SINTÉTICOS con problemas conocidos. No contiene datos de ninguna empresa.

Uso: python scripts/generar_datos.py
"""

import zipfile
from pathlib import Path

import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
CITIES = {"Bogotá": 1.0, "Medellín": 0.7, "Cali": 0.5, "Manizales": 0.2}
CATEGORIES = {"Restaurantes": 1.0, "Mercado": 0.55, "Farmacia": 0.25}


def demand(hour: np.ndarray) -> np.ndarray:
    lunch = np.exp(-((hour - 12.5) ** 2) / 5)
    dinner = 1.3 * np.exp(-((hour - 19.5) ** 2) / 6)
    return 0.08 + lunch + dinner


def orders() -> pd.DataFrame:
    rng = np.random.default_rng(7)
    times = pd.date_range("2026-02-01", "2026-02-14 23:30", freq="30min")
    parts = []
    for city, city_weight in CITIES.items():
        for category, category_weight in CATEGORIES.items():
            hour = times.hour + times.minute / 60
            level = 90 * city_weight * category_weight * demand(hour.to_numpy())
            level = level * np.where(times.day_of_week >= 5, 1.12, 1.0)
            incident = (times >= "2026-02-10 18:00") & (times < "2026-02-10 20:00")
            level = np.where(incident, level * 0.3, level)
            count = rng.poisson(level)
            rate = np.where(incident, 0.28, 0.05)
            parts.append(pd.DataFrame({
                "Fecha hora": times, "Ciudad": city, "Categoría": category, "Pedidos": count,
                "Cancelados": rng.binomial(count, rate),
                "Tiempo entrega min": np.round(
                    rng.normal(31, 3, len(times)) + 5 * demand(hour.to_numpy())
                    + np.where(incident, 18, 0), 1),
            }))
    frame = pd.concat(parts).sort_values(["Fecha hora", "Ciudad"]).reset_index(drop=True)
    return frame[~frame["Fecha hora"].between("2026-02-06 09:00", "2026-02-06 11:30")]


def write_orders() -> None:
    rng = np.random.default_rng(11)
    folder = ROOT / "data" / "sample"
    folder.mkdir(parents=True, exist_ok=True)
    for old in folder.glob("*.csv"):
        old.unlink()
    frame = orders().astype({"Pedidos": object, "Tiempo entrega min": object})
    index = frame.index.to_numpy()
    frame.loc[rng.choice(index, 40, replace=False), "Tiempo entrega min"] = ""
    frame.loc[rng.choice(index, 12, replace=False), "Tiempo entrega min"] = "error"
    frame.loc[rng.choice(index, 5, replace=False), "Tiempo entrega min"] = 999
    for day, part in frame.groupby(frame["Fecha hora"].dt.date):
        part.to_csv(folder / f"operacion_{day}.csv", index=False)
    # Reenvío parcial del 3 de febrero: 60 filas repetidas, 8 de ellas con otro valor.
    resend = frame[frame["Fecha hora"].dt.date.astype(str) == "2026-02-03"].head(60).copy()
    resend.iloc[:8, resend.columns.get_loc("Pedidos")] += 3
    resend.to_csv(folder / "operacion_2026-02-03_reenvio.csv", index=False)


def write_wide() -> None:
    """Una sola serie agregada, en formato ancho y repartida en varios CSV."""
    rng = np.random.default_rng(21)
    path = ROOT / "data" / "ejemplos" / "serie_ancha_sintetica.zip"
    path.parent.mkdir(parents=True, exist_ok=True)
    times = pd.date_range("2026-03-02", "2026-03-08 23:59", freq="1min")
    hour = (times.hour + times.minute / 60).to_numpy()
    values = 4000 * (0.2 + np.clip(np.sin((hour - 5) / 19 * np.pi), 0, None))
    values = np.round(values + rng.normal(0, 40, len(times)))
    series = pd.Series(values, index=times)
    series["2026-03-05 14:00":"2026-03-05 14:59"] *= 0.35
    series = series.drop(series["2026-03-04 02:00":"2026-03-04 04:59"].index).round()
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as archive:
        for block, part in series.groupby(series.index.floor("6h")):
            header = [t.strftime("%a %b %d %Y %H:%M:%S GMT-0500 (hora estándar de Colombia)")
                      for t in part.index]
            wide = pd.DataFrame([["servicios_activos", *part.astype(int)]],
                                columns=["Serie", *header])
            archive.writestr(f"serie_{block:%Y-%m-%d_%H}.csv", wide.to_csv(index=False))


if __name__ == "__main__":
    write_orders()
    write_wide()
    print("Datos sintéticos generados en data/sample y data/ejemplos")
