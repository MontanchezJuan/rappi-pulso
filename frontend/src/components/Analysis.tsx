import { useMemo, useState } from "react";
import type { DailyReadings, Dashboard, Meta, Result, View } from "../api";
import { formatMinutes, formatMoment, formatNumber } from "../format";
import { Chart } from "./Chart";
import { heatmapOption, rankingOption, seriesOption } from "./chartOptions";
import { Empty } from "./States";

export function Analysis({ data, meta, view, onView, onDay }: {
  data: Dashboard; meta: Meta; view: View; onView: (change: Partial<View>) => void; onDay: (day: string) => void;
}) {
  const [focus, setFocus] = useState<[string, string] | null>(null);
  const { resumen, serie, ranking, anomalias, huecos, mapa, lecturas } = data;
  const [allGaps, setAllGaps] = useState(false);
  const common = lecturas.suficiente && lecturas.comparacion.suficiente ? lecturas.comparacion : null;
  const last = lecturas.suficiente ? lecturas.dias.at(-1) : undefined;
  const lineOption = useMemo(
    () => (serie.suficiente ? seriesOption(serie, anomalias, huecos, focus) : null), [serie, anomalias, huecos, focus]);
  const barOption = useMemo(() => (ranking.suficiente ? rankingOption(ranking) : null), [ranking]);
  const mapOption = useMemo(() => (mapa.suficiente ? heatmapOption(mapa) : null), [mapa]);

  if (!resumen.suficiente) {
    return <Empty reason={resumen.motivo}><p className="muted">Amplía las fechas o quita algún filtro.</p></Empty>;
  }

  const zoom = (from: string, to: string) => {
    const shift = (value: string, hours: number) => {
      const d = new Date(new Date(value.replace(" ", "T")).getTime() + hours * 3_600_000);
      const pad = (n: number) => String(n).padStart(2, "0");
      return `${d.getFullYear()}-${pad(d.getMonth() + 1)}-${pad(d.getDate())} ${pad(d.getHours())}:00`;
    };
    setFocus([shift(from, -18), shift(to, 18)]);
    document.getElementById("serie")?.scrollIntoView({ block: "nearest" });
  };

  return (
    <>
      {last?.recortado
        ? <p className="headline">El {formatMoment(last.desde, false)} solo hay datos de {last.desde.split(" ")[1]} a {last.hasta.split(" ")[1]}.{" "}
            {common && common.mayor.fecha === last.desde.slice(0, 10)
              ? "Al comparar los mismos horarios, ese día tiene el mayor promedio."
              : "Compara ese mismo horario en los demás días."}</p>
        : <Headline data={data} />}
      <dl className="kpis">
        <Kpi label={resumen.etiqueta} value={formatNumber(resumen.valor, resumen.unidad)}
          note={resumen.faltantes ? `${formatNumber(resumen.faltantes)} registros sin valor` : `${formatNumber(resumen.registros)} registros`} />
        {lecturas.suficiente && resumen.momento_maximo
          ? <Kpi label="Máximo puntual" value={formatNumber(resumen.maximo, resumen.unidad)}
              note={formatMoment(resumen.momento_maximo)} />
          : serie.suficiente && <Kpi label={`Máximo por ${serie.frecuencia_etiqueta}`}
              value={formatNumber(serie.maximo.valor, serie.unidad)} note={formatMoment(serie.maximo.momento)} />}
        {lecturas.suficiente
          ? <Kpi label="Lecturas en cero" value={formatNumber(lecturas.ceros)} note="Incluidas en el cálculo" />
          : <ResultKpi label="Eventos inusuales" result={anomalias} value={(r) => formatNumber(r.total)}
              note={(r) => (r.total ? `El mayor, el ${formatMoment(r.eventos[0].momento_mas_fuerte)}` : "Dentro de lo habitual")} />}
        <ResultKpi label="Cobertura de lecturas" result={huecos} value={(r) => formatNumber(r.cobertura_pct, "%")}
          note={(r) => (r.total ? `${r.total === 1 ? "1 hueco" : `${r.total} huecos`}, ${formatMinutes(r.minutos_totales)}` : "Sin huecos")} />
      </dl>

      {lecturas.suficiente && <p className="note scope">
        La cobertura se mide entre la primera y la última lectura e incluye las pausas nocturnas.
        La serie es agregada y carece de identificadores individuales.
      </p>}
      <section className="panel" id="serie">
        <header>
          <h2>{resumen.etiqueta} en el tiempo</h2>
          <div className="tools">
            {focus && <button className="link" onClick={() => setFocus(null)}>Ver todo el periodo</button>}
            {serie.suficiente && (
              <label>Agrupar por
                <select value={serie.frecuencia} onChange={(e) => { setFocus(null); onView({ freq: e.target.value }); }}>
                  {Object.entries(meta.frecuencias).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
                </select>
              </label>
            )}
          </div>
        </header>
        {lineOption && serie.suficiente ? (
          <>
            {lecturas.suficiente && <p className="series-caption">
              Mayor valor del gráfico por {serie.frecuencia_etiqueta} · <strong>{formatNumber(serie.maximo.valor, serie.unidad)}</strong>
              {" "}el {formatMoment(serie.maximo.momento)}. Las franjas grises indican huecos.
            </p>}
            <Chart option={lineOption} height={340}
              label={`${serie.etiqueta}: máximo ${formatNumber(serie.maximo.valor)} el ${formatMoment(serie.maximo.momento)}`} />
            {serie.incompletos.length > 0 && (
              <p className="note">Con lecturas incompletas, no comparables con el resto: {serie.incompletos.slice(0, 4)
                .map((m) => formatMoment(m, !["1D", "7D"].includes(serie.frecuencia))).join("; ")}
                {serie.incompletos.length > 4 && ` y ${serie.incompletos.length - 4} más`}.</p>
            )}
          </>
        ) : <Empty reason={(serie as { motivo: string }).motivo} />}
      </section>

      {lecturas.suficiente && <DailyTable readings={lecturas} onDay={(day) => { setFocus(null); onDay(day); }} />}
      <div className="split">
        {!lecturas.suficiente && <section className="panel">
          <header>
            <h2>Comparación por grupo</h2>
            {meta.dimensiones.length > 1 && (
              <div className="tools"><label>Ver por
                <select value={ranking.suficiente ? ranking.dimension : view.by ?? ""} onChange={(e) => onView({ by: e.target.value })}>
                  {meta.dimensiones.map((d) => <option key={d.nombre} value={d.nombre}>{d.etiqueta}</option>)}
                </select>
              </label></div>
            )}
          </header>
          {barOption && ranking.suficiente ? (
            <>
              <Chart option={barOption} height={Math.max(120, ranking.filas.length * 38)}
                label={ranking.filas.map((r) => `${r.grupo}: ${formatNumber(r.valor)}`).join("; ")} />
              {ranking.grupos_totales > ranking.filas.length &&
                <p className="note">Se muestran {ranking.filas.length} de {ranking.grupos_totales} grupos.</p>}
            </>
          ) : <Empty reason={(ranking as { motivo: string }).motivo} />}
        </section>}
        <section className="panel">
          <header><h2>Semana típica por hora</h2></header>
          {mapOption ? <Chart option={mapOption} height={250} label="Promedio por día de la semana y hora" />
            : <Empty reason={(mapa as { motivo: string }).motivo} />}
        </section>
        <section className="panel">
          <header><h2>Eventos inusuales</h2></header>
          {!anomalias.suficiente ? <Empty reason={anomalias.motivo} />
            : anomalias.total === 0 ? <Empty reason="Todo está dentro de lo habitual en esta selección." /> : (
              <div className="scroll"><table>
                <thead><tr><th>Cuándo</th><th className="num">Observado</th><th className="num">Habitual</th><th className="num">Cambio</th><th /></tr></thead>
                <tbody>{anomalias.eventos.slice(0, 6).map((e) => (
                  <tr key={e.desde}>
                    <td><span className="flag">{e.tipo === "pico" ? "Pico" : "Caída"}</span> {formatMoment(e.momento_mas_fuerte, anomalias.frecuencia === "1h")}</td>
                    <td className="num">{formatNumber(e.valor, anomalias.unidad)}</td>
                    <td className="num">{formatNumber(e.esperado, anomalias.unidad)}</td>
                    <td className="num">{e.cambio_pct > 0 ? "+" : ""}{formatNumber(e.cambio_pct, "%")}</td>
                    <td><button className="link" onClick={() => zoom(e.desde, e.hasta)}>Ver</button></td>
                  </tr>))}
                </tbody>
              </table></div>)}
          {anomalias.suficiente && <p className="note">{anomalias.criterio}.</p>}
        </section>
        <section className={lecturas.suficiente ? "panel wide" : "panel"}>
          <header><h2>Huecos en los datos</h2>
            {huecos.suficiente && huecos.huecos.length > 6 &&
              <button className="link" onClick={() => setAllGaps(!allGaps)}>
                {allGaps ? "Mostrar menos" : `Ver ${huecos.huecos.length} huecos`}
              </button>}
          </header>
          {!huecos.suficiente ? <Empty reason={huecos.motivo} />
            : huecos.total === 0 ? <Empty reason="No se detectaron huecos por encima del umbral." /> : (
              <div className="scroll"><table>
                <thead><tr><th>Desde</th><th>Hasta</th><th className="num">Duración</th><th className="num">Ausentes</th><th /></tr></thead>
                <tbody>{huecos.huecos.slice(0, allGaps ? undefined : 6).map((g) => (
                  <tr key={g.desde}>
                    <td>{formatMoment(g.desde)}</td><td>{formatMoment(g.hasta)}</td>
                    <td className="num">{formatMinutes(g.minutos)}</td>
                    <td className="num">{formatNumber(g.lecturas_faltantes)}</td>
                    <td><button className="link" onClick={() => zoom(g.desde, g.hasta)}>Ver</button></td>
                  </tr>))}
                </tbody>
              </table></div>)}
          {huecos.suficiente && <p className="note">
            Se espera una lectura cada {huecos.cadencia_seg < 60 ? formatNumber(huecos.cadencia_seg, "s") : formatMinutes(huecos.cadencia_min)}.
            {lecturas.suficiente && ` Se cuenta un hueco si la separación supera ${formatNumber(huecos.umbral_seg, "s")}. Saltos menores o iguales al umbral: ${huecos.saltos_menores}.`}
            {" "}El inicio corresponde a la primera lectura esperada que falta.
          </p>}
        </section>
      </div>
    </>
  );
}

/** Lectura principal: una frase armada con cifras que vienen de Python. */
function Headline({ data: { resumen, anomalias } }: { data: Dashboard }) {
  if (!resumen.suficiente) return null;
  const event = anomalias.suficiente ? anomalias.eventos[0] : undefined;
  return (
    <p className="headline">
      {event
        ? `${resumen.etiqueta}: ${event.tipo} del ${formatNumber(Math.abs(event.cambio_pct), "%")} el ${formatMoment(event.momento_mas_fuerte)}: ${formatNumber(event.valor, resumen.unidad)} frente a ${formatNumber(event.esperado, resumen.unidad)} habituales${anomalias.suficiente && anomalias.frecuencia === "1h" ? " a esa hora" : ""}.`
        : `${resumen.etiqueta}: ${formatNumber(resumen.valor, resumen.unidad)}${anomalias.suficiente ? ", sin eventos inusuales" : ""}.`}
    </p>
  );
}

function Kpi({ label, value, note }: { label: string; value: string; note: string }) {
  return <div><dt>{label}</dt><dd className="value">{value}</dd><dd className="muted">{note}</dd></div>;
}

function ResultKpi<T>({ label, result, value, note }: {
  label: string; result: Result<T>; value: (r: T) => string; note: (r: T) => string;
}) {
  return result.suficiente ? <Kpi label={label} value={value(result)} note={note(result)} />
    : <Kpi label={label} value="No aplica" note="Faltan datos para calcularlo" />;
}


function DailyTable({ readings, onDay }: { readings: DailyReadings; onDay: (day: string) => void }) {
  return (
    <section className="panel">
      <header><h2>Lecturas por día</h2><span className="muted small-text">Selecciona una fecha para filtrarla</span></header>
      {readings.comparacion.suficiente && (
        <div className="comparison">
          <p><strong>Comparación en horarios comunes</strong></p>
          <p>El mayor promedio fue de <strong>{formatNumber(readings.comparacion.mayor.valor)}</strong> el {formatMoment(readings.comparacion.mayor.fecha, false)}.
            {" "}El menor fue de <strong>{formatNumber(readings.comparacion.menor.valor)}</strong> el {formatMoment(readings.comparacion.menor.fecha, false)}.</p>
          <p className="small-text">Se comparan {formatNumber(readings.comparacion.por_dia)} marcas de tiempo por día, entre las {readings.comparacion.inicio} y las {readings.comparacion.fin}.
            {" "}Cada hora, minuto y segundo debe tener un valor válido en las {readings.comparacion.dias} fechas.</p>
        </div>)}
      <div className="scroll">
        <table>
          <thead><tr><th>Fecha</th><th>Tramo observado</th><th className="num">Lecturas</th>
            <th className="num">Promedio</th>{readings.comparacion.suficiente && <th className="num">En horas comunes</th>}
            <th className="num">Ceros</th><th className="num">Ausentes</th><th>Ventana</th>
          </tr></thead>
          <tbody>{readings.dias.map((day) => (
            <tr key={day.desde}>
              <td><button className="link" onClick={() => onDay(day.desde.slice(0, 10))}>{formatMoment(day.desde, false)}</button></td>
              <td>{day.desde.split(" ")[1]} a {day.hasta.split(" ")[1]}</td>
              <td className="num">{formatNumber(day.registros)}</td>
              <td className="num">{formatNumber(day.promedio)}</td>
              {readings.comparacion.suficiente && <td className="num">{formatNumber(day.promedio_comun)}</td>}
              <td className={day.ceros ? "num flag" : "num"}>{formatNumber(day.ceros)}</td>
              <td className={day.ausentes ? "num flag" : "num"}>{formatNumber(day.ausentes)}</td>
              <td className={day.recortado ? "flag" : "muted"}>{day.recortado ? "Parcial" : "Habitual"}</td>
            </tr>
          ))}</tbody>
        </table>
      </div>
      <p className="note scope">El tramo habitual va de {readings.ventana_habitual} según la hora inicial y final más frecuente.
        Los ausentes se cuentan dentro de cada tramo observado. Los promedios incluyen ceros y omiten valores inválidos.</p>
    </section>
  );
}
