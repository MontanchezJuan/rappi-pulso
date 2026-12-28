import type { Alert, Threshold, Win } from "../api";
import { limit, seconds, shortDay, span } from "../format";

const DURATIONS = [[30, "30 s"], [60, "1 min"], [120, "2 min"], [300, "5 min"]] as const;

/** now: segundo del día en la reproducción; null cuando se ve todo. */
export function AlertLab({ alert, thresholds, threshold, duration, view, now, onThreshold, onDuration, onDay }: {
  alert: Alert | null; thresholds: Threshold[]; threshold: number; duration: number; view: Win; now: number | null;
  onThreshold: (v: number) => void; onDuration: (v: number) => void; onDay: (day: string) => void;
}) {
  const gap = alert?.antes_del_peor_s ?? null;
  const weekly = (alert?.por_dia ?? []).filter((d) => d.avisos > 0 && d.avisos_semana_anterior !== null);
  // Durante la reproducción solo se muestra lo que se sabría en ese momento.
  const rung = (alert?.avisos ?? []).filter((a) => now !== null && seconds(a.aviso) <= now).at(-1);
  const early = now !== null && [alert?.peor?.hora, alert?.aviso].some((h) => h && seconds(h) > now);
  return (
    <section className="lab" aria-label="Simulador de alertas">
      <div className="rule">
        <label htmlFor="threshold">Avisar si la señal cae al menos <b>{limit(threshold)}</b></label>
        <Sensitivity data={thresholds} value={Math.round(threshold)} />
        <input id="threshold" type="range" min={10} max={80} value={threshold} onChange={(e) => onThreshold(Number(e.target.value))} />
        <div className="scale"><span>10 %: más sensible</span><span>80 %: más tolerante</span></div>
        <fieldset><legend>durante</legend>{DURATIONS.map(([value, label]) => (
          <button key={value} aria-pressed={duration === value} onClick={() => onDuration(value)}>{label}</button>))}</fieldset>
      </div>
      <div className="verdict" aria-live="polite">
        <h2>¿Cuándo habría avisado?</h2>
        {!alert ? <p className="muted">Calculando…</p> : !alert.suficiente ? <><p className="when none">Sin evidencia</p><p>{alert.motivo}</p></>
          : !alert.aviso ? <><p className="when none">Sin aviso</p><p>Con esta regla, {view.dia && shortDay(view.dia)} habría pasado sin alerta en esta franja.</p></>
          : early && !rung ? <><p className="when none">Aún no</p><p>Necesita {span(duration)} seguidos bajo el límite.</p></>
          : <><p className="when">{early ? rung!.aviso : alert.aviso}</p>
            {early ? <p>Ya sonó. En este punto nadie sabe qué tan bajo llegará.</p> : <p>
              {gap !== null && gap > 0 && <><b>{span(gap)} antes</b> del peor momento.</>}
              {gap !== null && gap < 0 && <>El peor momento ya había pasado, a las {alert.peor!.hora}.</>}
              {gap === 0 && <>Justo en el peor momento.</>} Cruzó el límite a las {alert.cruce}.
              {alert.avisos_previos > 0 && <> Antes ya había sonado {alert.avisos_previos} {alert.avisos_previos === 1 ? "vez" : "veces"}.</>}</p>}
          </>}
      </div>
      {alert && alert.por_dia.length > 0 && <div className="cost">
        <p>La misma franja en {alert.dias_comparables} días: <b>{alert.total_avisos} {alert.total_avisos === 1 ? "aviso" : "avisos"}</b></p>
        <div className="days">{alert.por_dia.map((d) => (
          <button key={d.dia} className={d.avisos ? "rang" : ""} aria-pressed={view.dia === d.dia} onClick={() => onDay(d.dia)}>
            <span>{shortDay(d.dia)}</span><b>{d.avisos}</b></button>))}</div>
        {weekly.length > 0 && <p className="small">Contra el mismo día de la semana anterior: {weekly.map((d, i) => (
          <span key={d.dia}>{i > 0 && " y "}<b>{d.avisos_semana_anterior}</b> el {shortDay(d.dia)}</span>))}.</p>}
        <p className="muted small">Un aviso no es un incidente confirmado.</p>
      </div>}
    </section>
  );
}

/** Avisos totales para cada umbral, alineado con el control que está debajo. */
function Sensitivity({ data, value }: { data: Threshold[]; value: number }) {
  const top = Math.max(1, ...data.map((d) => d.avisos));
  return (
    <svg className="sensitivity" viewBox="0 0 71 24" preserveAspectRatio="none" role="img" aria-label="Avisos totales según el umbral">
      {data.map((d, i) => d.avisos > 0 && <rect key={d.umbral} x={i + 0.1} width={0.8} y={24 - (22 * d.avisos) / top} height={(22 * d.avisos) / top}
        fill={d.umbral === value ? "#e8391a" : "#cbd0da"} />)}
    </svg>
  );
}
