import { LineChart, ScatterChart } from "echarts/charts";
import { DataZoomComponent, GridComponent, MarkAreaComponent, MarkLineComponent, MarkPointComponent, TooltipComponent } from "echarts/components";
import * as echarts from "echarts/core";
import { AxisBreak } from "echarts/features";
import { CanvasRenderer } from "echarts/renderers";
import { useEffect, useRef } from "react";
import type { Action, Alert, Curve } from "../api";
import { clock, dayOf, instant, millions, number, percent, seconds, shortDay } from "../format";

echarts.use([LineChart, ScatterChart, DataZoomComponent, GridComponent, MarkAreaComponent, MarkLineComponent,
  MarkPointComponent, TooltipComponent, AxisBreak, CanvasRenderer]);

const CORAL = "#e8391a", INK = "#1d2433", GREY = "#8a93a3";
type Moment = Action["momento"];

/** cursor: cuántas lecturas se ven durante la reproducción; null muestra todo. zoom: acercarse al momento que dio el chat. */
export function SignalChart({ curve, alert, threshold, moment, zoom, cursor }: {
  curve: Curve; alert: Alert | null; threshold: number | null; moment: Moment; zoom: boolean; cursor: number | null;
}) {
  const box = useRef<HTMLDivElement>(null);
  const chart = useRef<echarts.ECharts | null>(null);

  useEffect(() => {
    const c = echarts.init(box.current!);
    chart.current = c;
    const observer = new ResizeObserver(() => c.resize());
    observer.observe(box.current!);
    return () => { observer.disconnect(); c.dispose(); chart.current = null; };
  }, []);

  // Datos y ejes: solo cambian con la ventana.
  useEffect(() => {
    const times = timesOf(curve);
    const long = curve.dias.length > 1, cut = sliced(curve);
    const wide = times.length > 1500;  // en franjas cortas el control de zoom solo quita espacio
    const low = zoom && moment ? instant(moment.dia, seconds(moment.hora)) : null;
    // Si la ventana es larga, se acerca al momento de la respuesta sin cambiar el filtro.
    const near = low !== null && times.length > 2200 ? { startValue: low - 3600e3, endValue: low + 3600e3 } : { start: 0, end: 100 };
    chart.current!.setOption({
      animation: false, useUTC: true, textStyle: { fontFamily: "Archivo Variable, sans-serif" },
      grid: { left: 52, right: 18, top: 30, bottom: wide ? 70 : 26 },
      xAxis: { type: "time", min: times[0], max: times.at(-1), splitLine: { show: false },
        // Varios días en la misma franja: se ponen lado a lado, sin las horas que no se están mirando.
        breaks: cut ? curve.dias.slice(1).map((_, k) => ({ start: times[(k + 1) * curve.por_dia - 1], end: times[(k + 1) * curve.por_dia], gap: "1.2%" })) : [],
        breakArea: { show: cut, expandOnClick: false, zigzagAmplitude: 0, itemStyle: { color: "#f4f5f8", borderColor: "#dfe3ea", borderType: "solid", opacity: 1 } },
        axisLine: { lineStyle: { color: "#c9ced8" } },
        axisLabel: { color: "#5b6475", hideOverlap: true, show: !cut, formatter: (v: number) => long && clock(v) === "00:00:00" ? shortDay(dayOf(v)) : clock(v).slice(0, clock(v).endsWith(":00") ? 5 : 8) } },
      yAxis: { type: "value", min: 0, splitLine: { lineStyle: { color: "#eceef2" } },
        axisLabel: { color: "#5b6475", formatter: (v: number) => (v ? millions(v) : "0") } },
      dataZoom: [{ type: "inside", ...near, minValueSpan: 120e3 }, ...(!wide ? [] : [
        { type: "slider", showDataShadow: false, ...near, height: 24, bottom: 12, minValueSpan: 120e3, borderColor: "#dfe3ea", fillerColor: "rgba(29,36,51,.07)",
          labelFormatter: (v: number) => clock(v), textStyle: { color: "#5b6475" } }])],
      tooltip: { trigger: "axis", borderColor: "#dfe3ea", textStyle: { color: INK }, axisPointer: { lineStyle: { color: GREY } },
        formatter: (items: { dataIndex: number; seriesId: string; value: [number, number | null] }[]) => {
          if (!items.length) return "";
          const at = items[0].value[0], i = times.indexOf(at);
          if (i < 0) return "";  // horas excluidas por el filtro
          const seen = curve.observado[i], ref = curve.referencia[i];
          const change = seen !== null && ref ? 100 * (seen / ref - 1) : null;
          return `<b>${shortDay(dayOf(at))}, ${clock(at)}</b><br>Señal: <b>${number(seen)}</b><br>Lo habitual: ${ref ? number(ref) : "sin referencia"}<br>Variación: <b>${percent(change)}</b>`;
        } },
    }, true);
  }, [curve, moment, zoom]);

  // Trazos y marcas: cambian con la regla, la respuesta del chat y la reproducción.
  useEffect(() => {
    const times = timesOf(curve), last = cursor ?? times.length - 1, now = times[last];
    const line = (id: string, values: (number | null)[], style: object, extra: object = {}) => ({
      id, type: "line", showSymbol: false, connectNulls: false, sampling: "minmax", silent: true,
      data: points(curve, times, values), lineStyle: style, ...extra });
    const seen = curve.observado.map((v, i) => (i <= last ? v : null));
    const limit = threshold === null ? [] : curve.referencia.map((r) => (r === null ? null : r * (1 - threshold / 100)));
    // Coral solo donde la señal está bajo el límite (o bajo la referencia si no hay regla).
    const bound = threshold === null ? null : limit;
    const deficit = seen.map((v, i) => (bound && v !== null && bound[i] !== null && v <= bound[i]! ? v : null));
    const at = cursor !== null ? now : moment ? instant(moment.dia, seconds(moment.hora)) : null;
    const few = curve.observado.filter((v) => v !== null).length < 60;
    const place = at === null ? 0.5 : (at - times[0]) / (times.at(-1)! - times[0]);
    const gaps = cursor === null ? holes(curve, times) : [];
    const fired = (alert?.avisos ?? []).map((a) => instant(curve.dias[0], seconds(a.aviso))).filter((t) => t <= now);
    // Solo lleva nombre el aviso de la caída más fuerte o, mientras se reproduce, el último que sonó.
    const main = alert?.aviso ? instant(curve.dias[0], seconds(alert.aviso)) : NaN;
    const named = fired.includes(main) ? main : fired.at(-1);
    const value = at === null ? null : curve.observado[times.indexOf(at)] ?? null;
    chart.current!.setOption({ series: [
      line("referencia", curve.referencia, { color: GREY, width: 1.6, type: [6, 5] }, {
        markArea: { silent: true, itemStyle: { color: "rgba(138,147,163,.13)" },
          label: { color: "#5b6475", fontSize: 11, position: "insideTop" },
          data: gaps.map(([a, b]) => [{ xAxis: a, name: (b - a) / (times.at(-1)! - times[0]) > 0.07 ? "Sin datos" : "" }, { xAxis: b }]) } }),
      line("limite", limit, { color: CORAL, width: 1, type: [2, 4] }),
      // Con muy pocas lecturas no hay línea que trazar: se marcan los puntos.
      line("observado", seen, { color: INK, width: 2 }, { showSymbol: few, symbol: "circle", symbolSize: 8, itemStyle: { color: INK } }),
      line("deficit", deficit, { color: CORAL, width: 3 }, {
        markLine: { silent: true, symbol: "none", lineStyle: { color: CORAL, type: "solid", width: 1.5 },
          label: { position: "end", color: CORAL, fontWeight: 700, formatter: (p: { value: number }) => `Aviso ${clock(p.value)}` },
          data: fired.map((t) => ({ xAxis: t, label: { show: t === named }, lineStyle: { opacity: t === named ? 1 : 0.4 } })) } }),
      // Con días lado a lado, el nombre de cada día va centrado bajo su tramo.
      { id: "dias", type: "scatter", silent: true, clip: false, symbolSize: 0.1, label: { show: true, position: "bottom", distance: 6, color: "#5b6475", formatter: (p: { value: number[] }) => shortDay(dayOf(p.value[0])) },
        data: sliced(curve) ? curve.dias.map((_, k) => [times[Math.floor((k + 0.5) * curve.por_dia)], 0]) : [] },
      { id: "momento", type: "scatter", silent: true, symbolSize: 13, z: 10, data: at !== null && value !== null ? [[at, value]] : [],
        itemStyle: { color: INK, borderColor: "#fff", borderWidth: 3, shadowBlur: 6, shadowColor: "rgba(29,36,51,.35)" },
        label: { show: true, position: place < 0.1 ? "right" : place > 0.9 ? "left" : "bottom", distance: 8, color: INK, fontWeight: 700, backgroundColor: "rgba(255,255,255,.88)", padding: [3, 5],
          formatter: () => `${clock(at!)} · ${number(value)}` } },
    ] });
  }, [curve, alert, threshold, moment, zoom, cursor]);

  return <div ref={box} className="signal" role="img"
    aria-label="Señal de visibilidad de tiendas en el tiempo, comparada con la mediana de los días anteriores" />;
}

const cache = new WeakMap<Curve, number[]>();
export function timesOf(curve: Curve): number[] {
  let times = cache.get(curve);
  if (!times) {
    times = curve.dias.flatMap((d) => Array.from({ length: curve.por_dia }, (_, i) => instant(d, curve.desde_s + i * curve.paso_s)));
    cache.set(curve, times);
  }
  return times;
}

/** Varios días, pero no completos. */
const sliced = (curve: Curve) => curve.dias.length > 1 && curve.por_dia * curve.paso_s < 86400;

/** Con varios días y una franja, corta la línea entre un día y el siguiente: esas horas no se están mirando.
 *  Son muchos puntos vacíos, y no uno, para que el muestreo de la gráfica no se salte el corte. */
function points(curve: Curve, times: number[], values: (number | null)[]): [number, number | null][] {
  const size = curve.por_dia;
  if (!sliced(curve)) return values.map((v, i) => [times[i], v]);
  return values.flatMap((v, i): [number, number | null][] => {
    if (!i || i % size) return [[times[i], v]];
    const from = times[i - 1], step = (times[i] - from) / 121;
    return [...Array.from({ length: 120 }, (_, k): [number, null] => [from + (k + 1) * step, null]), [times[i], v]];
  });
}

/** Tramos de más de un minuto sin lecturas, dentro de lo que se muestra. */
function holes(curve: Curve, times: number[]): [number, number][] {
  const result: [number, number][] = [];
  let start: number | null = null;
  curve.observado.forEach((v, i) => {
    if (v === null && start === null) start = i;
    if (start !== null && (v !== null || i === times.length - 1)) {
      if (i - start > 6) result.push([times[start], times[i]]);
      start = null;
    }
  });
  return result;
}
