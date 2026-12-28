import { useMemo, useState } from "react";
import type { Hour, Win } from "../api";
import { number, percent, shortDay } from "../format";

type Key = "cuando" | "media" | "minimo" | "variacion_pct" | "cobertura_pct";
const COLUMNS: [Key, string][] = [["cuando", "Hora"], ["variacion_pct", "Frente a lo habitual"], ["media", "Promedio"], ["minimo", "Mínimo"], ["cobertura_pct", "Cobertura"]];

export function HourTable({ hours, view, onPick }: { hours: Hour[]; view: Win; onPick: (w: Win) => void }) {
  const [sort, setSort] = useState<{ key: Key; up: boolean }>({ key: "variacion_pct", up: true });
  const [all, setAll] = useState(false);
  const rows = useMemo(() => {
    const value = (h: Hour) => (sort.key === "cuando" ? Number(h.dia.slice(8)) * 24 + h.hora : h[sort.key]);
    const from = Number(view.desde.slice(0, 2)), to = view.hasta;
    return hours
      .filter((h) => h.en_muestra && (!view.dia || h.dia === view.dia) && h.hora >= from && `${String(h.hora).padStart(2, "0")}:00` < to)
      .sort((a, b) => {
        const x = value(a), y = value(b);
        if (x === null || y === null) return (x === null ? 1 : 0) - (y === null ? 1 : 0); // sin dato, al final
        return sort.up ? x - y : y - x;
      });
  }, [hours, view, sort]);
  const shown = all ? rows : rows.slice(0, 8);

  return (
    <section className="block">
      <div className="block-head"><h2>Detalle por hora</h2><p className="muted">{rows.length} {rows.length === 1 ? "hora" : "horas"} en la vista actual</p></div>
      <div className="table-scroll">
        <table>
          <thead><tr>{COLUMNS.map(([key, label]) => (
            <th key={key} aria-sort={sort.key === key ? (sort.up ? "ascending" : "descending") : undefined}>
              <button onClick={() => setSort({ key, up: sort.key === key ? !sort.up : true })}>{label}{sort.key === key && (sort.up ? " ↑" : " ↓")}</button>
            </th>))}<th><span className="sr">Acción</span></th></tr></thead>
          <tbody>{shown.map((h) => {
            const start = `${String(h.hora).padStart(2, "0")}:00`, end = `${String(h.hora + 1).padStart(2, "0")}:00`;
            return (
              <tr key={`${h.dia}-${h.hora}`}>
                <td>{shortDay(h.dia)}, {start}</td>
                <td className={h.variacion_pct !== null && h.variacion_pct <= -20 ? "low" : ""}>
                  {h.variacion_pct === null ? <span className="muted">{h.motivo === "cobertura parcial" ? "Cobertura parcial" : "Sin referencia"}</span> : percent(h.variacion_pct)}</td>
                <td>{number(h.media)}</td><td>{number(h.minimo)}</td><td>{h.lecturas} de {h.esperadas}</td>
                <td><button className="link" onClick={() => onPick({ dia: h.dia, desde: start, hasta: end })}>Ver<span className="sr"> {shortDay(h.dia)} {start}</span></button></td>
              </tr>);
          })}</tbody>
        </table>
      </div>
      {rows.length > 8 && <button className="link more" onClick={() => setAll(!all)}>{all ? "Mostrar menos" : `Mostrar las ${rows.length} horas`}</button>}
    </section>
  );
}
