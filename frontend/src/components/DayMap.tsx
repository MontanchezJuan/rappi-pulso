import type { Hour, Meta, Win } from "../api";
import { percent, shortDay } from "../format";

/** Coral = por debajo de lo habitual; azul = por encima. Se satura en ±40 %. */
function color(h: Hour): string | undefined {
  if (h.variacion_pct === null) return undefined;
  const strength = Math.min(Math.abs(h.variacion_pct) / 40, 1);
  return h.variacion_pct < 0 ? `rgba(232,57,26,${0.06 + 0.94 * strength})` : `rgba(38,99,190,${0.06 + 0.94 * strength})`;
}

export function DayMap({ meta, view, onPick }: { meta: Meta; view: Win; onPick: (w: Win) => void }) {
  const from = Number(view.desde.slice(0, 2)), to = Number(view.hasta.slice(0, 2)) + (view.hasta.endsWith("00") ? 0 : 1);
  return (
    <section className="block">
      <div className="block-head">
        <h2>Once días, hora por hora</h2>
        <p className="key"><i style={{ background: "#e8391a" }} />Bajo lo habitual <i style={{ background: "#2663be" }} />Sobre lo habitual
          <i className="plain" />Sin comparación <i className="empty" />Faltan datos</p>
      </div>
      <div className="map-scroll">
        <div className="map">
          <span />
          {Array.from({ length: 24 }, (_, h) => <span key={h} className="tick">{h % 3 === 0 ? h : ""}</span>)}
          {meta.dias.map((d) => (
            <div key={d} className="map-row">
              <button className="map-day" aria-pressed={view.dia === d} onClick={() => onPick({ dia: d, desde: "06:30", hasta: "24:00" })}>{shortDay(d)}</button>
              {meta.horas.filter((h) => h.dia === d).map((h) => {
                const active = view.dia === d && h.hora >= from && h.hora < to;
                const state = !h.en_muestra ? "outside" : h.cobertura_pct < 90 ? "empty" : h.variacion_pct === null ? "plain" : "";
                const next = String(h.hora + 1).padStart(2, "0"), start = String(h.hora).padStart(2, "0");
                const text = `${shortDay(d)}, ${start}:00 a ${next}:00. ${state === "outside" ? "Fuera de la muestra"
                  : state === "empty" ? `${h.lecturas} de ${h.esperadas} lecturas` : h.variacion_pct === null ? "Sin días previos suficientes" : percent(h.variacion_pct)}`;
                return <button key={h.hora} className={`cell ${state} ${active ? "active" : ""}`} style={state ? undefined : { background: color(h) }}
                  title={text} aria-label={text} disabled={state === "outside"} onClick={() => onPick({ dia: d, desde: `${start}:00`, hasta: `${next}:00` })} />;
              })}
            </div>
          ))}
        </div>
      </div>
    </section>
  );
}
