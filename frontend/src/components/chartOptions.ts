/** Configuración visual de las gráficas. Recibe datos ya calculados por Python. */
import type { EChartsCoreOption } from "echarts/core";
import type { Anomalies, Gaps, Heatmap, Ranking, Replay, Result, Series } from "../api";
import { formatMoment, formatNumber } from "../format";

const INK = "#102a33", MUTED = "#5a6f78", GRID = "#e3eaed", MAIN = "#0083a3", ALERT = "#d9480f";
const FONT = "'Archivo Variable', system-ui, sans-serif";
const base = {
  textStyle: { fontFamily: FONT, color: MUTED },
  animationDuration: matchMedia("(prefers-reduced-motion: reduce)").matches ? 0 : 350,
};
const tooltip = {
  backgroundColor: "#fff", borderColor: "#c9d5da", padding: [8, 12],
  textStyle: { color: INK, fontFamily: FONT, fontSize: 13 }, confine: true,
};
const compact = (value: number) =>
  new Intl.NumberFormat("es-CO", { notation: "compact", maximumFractionDigits: 1 }).format(value);
/** Los nombres vienen de los archivos: se escapan antes de ir al HTML del tooltip. */
const escape = (text: string) =>
  text.replace(/[&<>"']/g, (c) => `&#${c.charCodeAt(0)};`);

export function seriesOption(
  series: Series, anomalies: Result<Anomalies>, gaps: Result<Gaps>, focus: [string, string] | null,
): EChartsCoreOption {
  const expected = anomalies.suficiente && anomalies.frecuencia === series.frecuencia ? anomalies : null;
  const withTime = !["1D", "7D"].includes(series.frecuencia);
  const few = series.puntos.length <= 40;
  const holes = gaps.suficiente ? gaps.huecos : [];
  return {
    ...base,
    grid: { left: 8, right: 16, top: 40, bottom: 58, containLabel: true },
    legend: { top: 0, left: 0, itemWidth: 18, textStyle: { color: MUTED, fontSize: 13 }, selectedMode: false },
    tooltip: {
      ...tooltip, trigger: "axis", axisPointer: { lineStyle: { color: "#9fb1b8" } },
      formatter: (items: { seriesName: string; value: [string, number | null] }[]) => {
        const rows = items.filter((i) => i.seriesName !== "Inusual")
          .map((i) => `${i.seriesName}: <b>${formatNumber(i.value[1], series.unidad)}</b>`);
        return [formatMoment(items[0].value[0], withTime), ...rows].join("<br>");
      },
    },
    xAxis: {
      type: "time", axisLine: { lineStyle: { color: "#b9c7cd" } }, axisTick: { show: false },
      axisLabel: {
        color: MUTED, hideOverlap: true,
        formatter: (value: number) => {
          const d = new Date(value), pad = (n: number) => String(n).padStart(2, "0");
          const midnight = d.getHours() === 0 && d.getMinutes() === 0;
          return midnight ? formatMoment(`${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())}`)
            : `${pad(d.getHours())}:${pad(d.getMinutes())}`;
        },
      },
    },
    yAxis: {
      type: "value", splitNumber: 4, axisLabel: { color: MUTED, formatter: compact },
      splitLine: { lineStyle: { color: GRID } },
    },
    dataZoom: [
      { type: "inside", zoomOnMouseWheel: "ctrl", ...(focus && { startValue: focus[0], endValue: focus[1] }) },
      {
        type: "slider", height: 22, bottom: 8, borderColor: "transparent", backgroundColor: "#f1f5f6",
        fillerColor: "rgba(0,131,163,.14)", showDetail: false, brushSelect: false,
        ...(focus && { startValue: focus[0], endValue: focus[1] }),
      },
    ],
    series: [
      ...(expected ? [{
        name: "Habitual a esa hora", type: "line", data: expected.esperado, showSymbol: false, silent: true,
        lineStyle: { color: "#93a5ac", width: 1.5, type: [4, 4] }, itemStyle: { color: "#93a5ac" },
      }] : []),
      {
        name: series.etiqueta, type: "line", data: series.puntos, showSymbol: few, symbolSize: 8,
        connectNulls: false, lineStyle: { color: MAIN, width: 2 }, itemStyle: { color: MAIN },
        markArea: {
          silent: true, itemStyle: { color: "rgba(90,111,120,.16)" },
          label: { color: MUTED, fontSize: 12, position: "insideTop" },
          data: holes.slice(0, 20).map((g, i) => [
            { name: i === 0 && holes.length < 4 ? "Sin datos" : "", xAxis: g.desde }, { xAxis: g.hasta }]),
        },
      },
      ...(expected && expected.eventos.length ? [{
        name: "Inusual", type: "scatter", symbolSize: 11, z: 5,
        data: expected.eventos.map((e) => [e.momento_mas_fuerte, e.valor]),
        itemStyle: { color: ALERT, borderColor: "#fff", borderWidth: 2 },
      }] : []),
    ],
  };
}

export function rankingOption(ranking: Ranking): EChartsCoreOption {
  const rows = [...ranking.filas].reverse();
  return {
    ...base,
    grid: { left: 0, right: 96, top: 4, bottom: 4, containLabel: true },
    tooltip: {
      ...tooltip, trigger: "item",
      formatter: ({ dataIndex }: { dataIndex: number }) => {
        const row = rows[dataIndex];
        const share = row.participacion === null ? "" : `<br>${formatNumber(row.participacion, "%")} del total`;
        return `${escape(row.grupo)}: <b>${formatNumber(row.valor, ranking.unidad)}</b>${share}`;
      },
    },
    xAxis: { type: "value", show: false, min: (r: { min: number }) => Math.min(0, r.min) },
    yAxis: {
      type: "category", data: rows.map((r) => r.grupo), axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: INK, fontSize: 13, width: 120, overflow: "truncate" },
    },
    series: [{
      type: "bar", data: rows.map((r) => r.valor), barMaxWidth: 20,
      itemStyle: { color: MAIN, borderRadius: [0, 4, 4, 0] },
      label: {
        show: true, position: "right", color: INK, fontSize: 13,
        formatter: ({ value }: { value: number }) => formatNumber(value, ranking.unidad),
      },
    }],
  };
}

export function heatmapOption(map: Heatmap): EChartsCoreOption {
  const values = map.celdas.map((c) => c[2]);
  return {
    ...base,
    grid: { left: 0, right: 4, top: 4, bottom: 48, containLabel: true },
    tooltip: {
      ...tooltip,
      formatter: ({ value: [hour, day, value] }: { value: [number, number, number] }) =>
        `${map.dias[day]}, ${hour}:00<br><b>${formatNumber(value, map.unidad)}</b> en promedio`,
    },
    xAxis: {
      type: "category", data: [...Array(24).keys()], axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: MUTED, interval: 2 },
    },
    yAxis: {
      type: "category", data: map.dias, inverse: true, axisLine: { show: false }, axisTick: { show: false },
      axisLabel: { color: INK, fontSize: 13 },
    },
    visualMap: {
      min: Math.min(...values), max: Math.max(...values), orient: "horizontal", left: 0, bottom: 0,
      itemHeight: 130, itemWidth: 10, calculable: false, formatter: compact, text: ["Más", "Menos"],
      textStyle: { color: MUTED }, inRange: { color: ["#e4f2f6", "#8ccadb", "#2b9ab6", "#00627a", "#063b4a"] },
    },
    series: [{ type: "heatmap", data: map.celdas, itemStyle: { borderColor: "#fff", borderWidth: 2, borderRadius: 3 } }],
  };
}

/** Repetición del incidente: muestra los puntos hasta `shown` y deja fijo lo habitual. */
export function replayOption(replay: Replay, shown: number): EChartsCoreOption {
  const seen = replay.puntos.slice(0, shown);
  const last = seen.findLast((p) => p[1] !== null);
  const top = Math.max(...replay.puntos.flatMap((p) => [p[1] ?? 0, p[2] ?? 0]));
  const bottom = Math.min(0, ...replay.puntos.map((p) => p[1] ?? 0));
  const inside = seen.length > 0 && seen.at(-1)![0] >= replay.inicio;
  return {
    ...base, animation: false,
    grid: { left: 4, right: 14, top: 14, bottom: 4, containLabel: true },
    tooltip: {
      ...tooltip, trigger: "axis",
      formatter: (items: { seriesName: string; value: [string, number | null] }[]) =>
        [formatMoment(items[0].value[0]), ...items.filter((i) => i.seriesName !== "Ahora")
          .map((i) => `${i.seriesName}: <b>${formatNumber(i.value[1], replay.unidad)}</b>`)].join("<br>"),
    },
    xAxis: {
      type: "time", min: replay.puntos[0][0], max: replay.puntos.at(-1)![0], axisTick: { show: false },
      axisLine: { lineStyle: { color: "#b9c7cd" } },
      axisLabel: { color: MUTED, hideOverlap: true, formatter: "{HH}:{mm}" },
    },
    yAxis: {
      type: "value", min: bottom, max: Math.ceil(top * 1.08), splitNumber: 3,
      axisLabel: { color: MUTED, formatter: compact, showMaxLabel: false }, splitLine: { lineStyle: { color: GRID } },
    },
    series: [
      {
        name: "Habitual", type: "line", showSymbol: false, silent: true, data: replay.puntos.map((p) => [p[0], p[2]]),
        lineStyle: { color: "#93a5ac", width: 1.5, type: [4, 4] },
      },
      {
        name: "Observado", type: "line", showSymbol: false, data: seen.map((p) => [p[0], p[1]]),
        lineStyle: { color: MAIN, width: 2.5 },
        markArea: inside ? {
          silent: true, itemStyle: { color: "rgba(217,72,15,.10)" },
          data: [[{ xAxis: replay.inicio }, { xAxis: seen.at(-1)![0] < replay.fin ? seen.at(-1)![0] : replay.fin }]],
        } : undefined,
      },
      ...(last ? [{
        name: "Ahora", type: "scatter", symbolSize: 11, data: [[last[0], last[1]]], z: 5,
        itemStyle: { color: last[0] >= replay.inicio && last[0] < replay.fin ? ALERT : MAIN, borderColor: "#fff", borderWidth: 2 },
      }] : []),
    ],
  };
}
