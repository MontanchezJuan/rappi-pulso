import type { ReactNode } from "react";
import type { Curve, Summary } from "../api";
import { clock, limit, longDay, number, percent, shortDay } from "../format";
import { timesOf } from "./SignalChart";

/** Lo primero que se lee: caída, dentro del límite o faltan datos. Durante la reproducción sigue a la lectura actual. */
export function Status({ s, curve, cursor, threshold }: { s: Summary; curve: Curve; cursor: number | null; threshold: number }) {
  const { ventana: v, cobertura: c, comparacion, peor, minimo, maximo } = s;
  const day = v.dia ? longDay(v.dia).replace(/^./, (x) => x.toUpperCase()) : "Del 1 al 11 de febrero";
  let title = v.desde === "00:00" && v.hasta === "24:00" ? day : `${day}, de ${v.desde} a ${v.hasta}`;
  let state = "plain", big = "", note = "", pill = "", text: ReactNode = null;
  const judge = (change: number) => {
    state = change <= -threshold ? "drop" : "ok";
    pill = change <= -threshold ? `Supera tu límite de ${limit(threshold)}` : `No llega a tu límite de ${limit(threshold)}`;
  };

  if (cursor !== null) {
    const seen = curve.observado[cursor], usual = curve.referencia[cursor], time = clock(timesOf(curve)[cursor]);
    const change = seen !== null && usual ? 100 * (seen / usual - 1) : null;
    title = `${day}, ${time}`;
    note = "frente a lo habitual, en este momento";
    text = <>La señal está en <b>{number(seen)}</b>. Lo habitual en este segundo es <b>{number(usual)}</b>.</>;
    if (change === null) { state = "empty"; big = "Sin dato"; pill = "Falta esta lectura"; }
    else { judge(change); big = `${Math.round(change) < 0 ? "−" : "+"}${Math.abs(Math.round(change))} %`; }
  } else if (!v.dia) {
    big = number(maximo?.valor);
    note = maximo ? `máximo, ${shortDay(maximo.dia)} a las ${maximo.hora}` : "";
    pill = `${c.huecos_total} huecos en la captura`;
    text = "Elige un día para compararlo con lo habitual y probar una alerta.";
  } else if (!c.suficiente) {
    state = "empty"; pill = "Faltan datos";
    big = `${number(c.lecturas)} de ${number(c.esperadas)}`;
    note = "lecturas recibidas";
    text = c.fuera_de_muestra ? "Parte de esta franja queda fuera del archivo, que termina el 11 de febrero a las 15:00."
      : "No se puede decir qué pasó. Un hueco no es una caída: lo primero es revisar la captura de datos.";
  } else if (!peor || peor.variacion_pct === null) {
    big = number(minimo?.valor); note = minimo ? `mínimo, a las ${minimo.hora}` : ""; pill = "Sin comparación";
    text = "Aún no hay tres días previos para saber qué es lo habitual.";
  } else {
    judge(peor.variacion_pct);
    big = percent(peor.variacion_pct);
    note = `en su peor segundo, ${peor.hora}`;
    const mean = comparacion.variacion_pct;
    text = <>La señal llegó a <b>{number(peor.valor)}</b>; lo habitual en ese segundo era <b>{number(peor.referencia)}</b>.
      {mean !== null && ` En promedio, la franja estuvo ${percent(Math.abs(mean)).replace("+", "")} ${mean < 0 ? "por debajo" : "por encima"}.`}</>;
  }
  return (
    <div className={`status ${state}`}>
      <div><p className={`big ${big.length > 8 ? "long" : ""}`}>{big}</p><p className="note">{note}</p></div>
      <div className="facts">
        <p className="tags"><span className="pill">{pill}</span>
          {v.dia && c.suficiente && <span>{number(c.lecturas)} de {number(c.esperadas)} lecturas</span>}</p>
        <h2>{title}</h2><p>{text}</p></div>
    </div>
  );
}
