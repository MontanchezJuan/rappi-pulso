import type { Alert, Threshold, Win } from "../api";
import { shortDay, span } from "../format";

const DURATIONS = [[30, "30 s"], [60, "1 min"], [120, "2 min"], [300, "5 min"]] as const;

export function AlertLab({ alert, thresholds, threshold, duration, view, onThreshold, onDuration, onDay }: {
  alert: Alert | null; thresholds: Threshold[]; threshold: number; duration: number; view: Win;
  onThreshold: (v: number) => void; onDuration: (v: number) => void; onDay: (day: string) => void;
}) {
  const gap = alert?.antes_del_minimo_s ?? null;
  const weekly = (alert?.por_dia ?? []).filter((d) => d.avisos > 0 && d.avisos_semana_anterior !== null);
  return (
    <section className="block lab">
      <div className="block-head"><h2>¿Cuándo habría avisado?</h2>
        <p className="muted">Mueve la regla y mira qué habría pasado con estos datos.</p></div>
      <div className="lab-grid">
        <div className="rule">
          <label htmlFor="threshold">Avisar si la señal cae al menos <b>{threshold} %</b></label>
          <Sensitivity data={thresholds} value={threshold} />
          <input id="threshold" type="range" min={10} max={80} value={threshold} onChange={(e) => onThreshold(Number(e.target.value))} />
          <div className="scale"><span>10 %: más sensible</span><span>80 %: más tolerante</span></div>
          <fieldset><legend>durante</legend>{DURATIONS.map(([value, label]) => (
            <button key={value} aria-pressed={duration === value} onClick={() => onDuration(value)}>{label}</button>))}</fieldset>
        </div>
        <div className="verdict" aria-live="polite">
          {!alert ? <p className="muted">Calculando…</p> : !alert.suficiente ? <p>{alert.motivo}</p> : alert.primer_aviso ? <>
            <p className="when">{alert.primer_aviso}</p>
            <p>La señal cruzó el límite a las {alert.primer_cruce}.{" "}
              {gap !== null && gap > 0 && <>El mínimo llegó <b>{span(gap)} después</b> del aviso, a las {alert.minimo!.hora}.</>}
              {gap !== null && gap < 0 && <>El mínimo ya había pasado, a las {alert.minimo!.hora}.</>}
              {gap === 0 && <>El aviso coincide con el mínimo.</>}</p>
            <p className="muted small">Es una mirada al pasado: al sonar el aviso nadie conocía el mínimo.</p>
          </> : <><p className="when none">Sin aviso</p><p>Con esta regla, {view.dia && shortDay(view.dia)} habría pasado sin alerta en esta franja.</p></>}
        </div>
        {alert && alert.por_dia.length > 0 && <div className="cost">
          <p>En la misma franja de {alert.dias_comparables} días habría sonado <b>{alert.total_avisos} {alert.total_avisos === 1 ? "vez" : "veces"}</b></p>
          <div className="days">{alert.por_dia.map((d) => (
            <button key={d.dia} className={d.avisos ? "rang" : ""} aria-pressed={view.dia === d.dia} onClick={() => onDay(d.dia)}>
              <span>{shortDay(d.dia)}</span><b>{d.avisos}</b></button>))}</div>
          {weekly.length > 0 && <p>Contra el mismo día de la semana anterior: {weekly.map((d, i) => (
            <span key={d.dia}>{i > 0 && ", "}{shortDay(d.dia)}, <b>{d.avisos_semana_anterior} {d.avisos_semana_anterior === 1 ? "aviso" : "avisos"}</b></span>))}.</p>}
          <p className="muted small">Un aviso no es un incidente confirmado: el archivo no trae esa etiqueta.</p>
        </div>}
      </div>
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
