import { useEffect, useRef } from "react";
import type { DimensionInfo, Filters, Meta, View } from "../api";
import { NO_FILTERS } from "../api";

interface Props {
  meta: Meta; view: View; filters: Filters;
  onView: (change: Partial<View>) => void; onFilters: (filters: Filters) => void;
}

export function FilterBar({ meta, view, filters, onView, onFilters }: Props) {
  const metric = meta.metricas.find((m) => m.nombre === view.metric);
  const min = meta.desde?.slice(0, 10), max = meta.hasta?.slice(0, 10);
  const active = Boolean(filters.start || filters.end || Object.values(filters.dims).some((v) => v.length));

  return (
    <section className="filters" aria-label="Filtros">
      <label>Métrica
        <select value={view.metric} onChange={(e) => onView({ metric: e.target.value, agg: null })}>
          {meta.metricas.map((m) => <option key={m.nombre} value={m.nombre}>{m.etiqueta}</option>)}
        </select>
      </label>
      {metric?.tipo === "column" && (
        <label>Cálculo
          <select value={view.agg ?? metric.calculo} onChange={(e) => onView({ agg: e.target.value })}>
            {Object.entries(meta.calculos).filter(([k]) => k !== "sum" || metric.permite_suma).map(([k, label]) => <option key={k} value={k}>{label}</option>)}
          </select>
        </label>
      )}
      {min && max && (
        <>
          <label>Desde
            <input type="date" min={min} max={filters.end ?? max} value={filters.start ?? min}
              onChange={(e) => onFilters({ ...filters, start: e.target.value || null })} />
          </label>
          <label>Hasta
            <input type="date" min={filters.start ?? min} max={max} value={filters.end ?? max}
              onChange={(e) => onFilters({ ...filters, end: e.target.value || null })} />
          </label>
        </>
      )}
      {meta.dimensiones.filter((d) => d.valores.length > 1).slice(0, 4).map((d) => (
        <MultiSelect key={d.nombre} dimension={d} selected={filters.dims[d.nombre] ?? []}
          onChange={(values) => onFilters({ ...filters, dims: { ...filters.dims, [d.nombre]: values } })} />
      ))}
      {active && <button className="link" onClick={() => onFilters(NO_FILTERS)}>Quitar filtros</button>}
    </section>
  );
}

function MultiSelect({ dimension, selected, onChange }: {
  dimension: DimensionInfo; selected: string[]; onChange: (values: string[]) => void;
}) {
  const element = useRef<HTMLDetailsElement>(null);
  useEffect(() => {
    const close = (event: Event) => {
      const outside = event instanceof KeyboardEvent ? event.key === "Escape"
        : !element.current?.contains(event.target as Node);
      if (outside && element.current) element.current.open = false;
    };
    document.addEventListener("pointerdown", close);
    document.addEventListener("keydown", close);
    return () => {
      document.removeEventListener("pointerdown", close);
      document.removeEventListener("keydown", close);
    };
  }, []);
  const toggle = (value: string) =>
    onChange(selected.includes(value) ? selected.filter((v) => v !== value) : [...selected, value]);

  return (
    <div className="field">{dimension.etiqueta}
      <details ref={element} className="multi">
        <summary>{selected.length === 0 ? "Todas" : selected.length === 1 ? selected[0] : `${selected.length} elegidas`}</summary>
        <div className="options">
          {dimension.valores.map((value) => (
            <label key={value}>
              <input type="checkbox" checked={selected.includes(value)} onChange={() => toggle(value)} />{value}
            </label>
          ))}
        </div>
      </details>
    </div>
  );
}
