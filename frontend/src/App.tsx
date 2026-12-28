import { useCallback, useEffect, useRef, useState } from "react";
import type { Action, Alert, Meta, Threshold, Win, WindowData } from "./api";
import { api } from "./api";
import { AlertLab } from "./components/AlertLab";
import { Chat } from "./components/Chat";
import { DayMap } from "./components/DayMap";
import { HourTable } from "./components/HourTable";
import { SignalChart } from "./components/SignalChart";
import { longDay, number, percent, shortDay } from "./format";

const CASE: Win = { dia: "2026-02-10", desde: "15:00", hasta: "17:00" };
const SUNDAY: Win = { dia: "2026-02-08", desde: "18:00", hasta: "19:00" };
const GAP: Win = { dia: "2026-02-08", desde: "19:00", hasta: "20:00" };
const ALL: Win = { dia: null, desde: "00:00", hasta: "24:00" };
const TIMES = Array.from({ length: 49 }, (_, i) => `${String(Math.floor(i / 2)).padStart(2, "0")}:${i % 2 ? "30" : "00"}`);
const REPLAY_MS = 14000;
const same = (a: Win, b: Win) => a.dia === b.dia && a.desde === b.desde && a.hasta === b.hasta;

export function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [view, setView] = useState<Win>(CASE);
  const [data, setData] = useState<WindowData | null>(null);
  const [alert, setAlert] = useState<Alert | null>(null);
  const [thresholds, setThresholds] = useState<Threshold[]>([]);
  const [threshold, setThreshold] = useState(20);
  const [duration, setDuration] = useState(60);
  const [moment, setMoment] = useState<Action["momento"]>(null);
  const [cursor, setCursor] = useState<number | null>(null);
  const [playing, setPlaying] = useState(false);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);
  const top = useRef<HTMLDivElement>(null);

  useEffect(() => { api.meta().then(setMeta).catch((e: Error) => setError(e.message)); }, [attempt]);

  useEffect(() => {
    const control = new AbortController();
    api.window(view, control.signal).then((d) => { setData(d); setError(""); })
      .catch((e: Error) => { if (e.name !== "AbortError") setError(e.message); });
    return () => control.abort();
  }, [view, attempt]);

  // La regla se calcula en el servidor; la espera corta evita una llamada por cada paso del control.
  useEffect(() => {
    if (!view.dia) { setAlert(null); return; }
    const control = new AbortController();
    const timer = setTimeout(() => api.alert(view, threshold, duration, control.signal).then(setAlert)
      .catch((e: Error) => { if (e.name !== "AbortError") setError(e.message); }), 90);
    return () => { clearTimeout(timer); control.abort(); };
  }, [view, threshold, duration]);
  useEffect(() => {
    if (!view.dia) return;
    const control = new AbortController();
    api.thresholds(view, duration, control.signal).then(setThresholds).catch(() => undefined);
    return () => control.abort();
  }, [view, duration]);

  const go = useCallback((next: Win, at: Action["momento"] = null) => {
    setPlaying(false); setCursor(null); setMoment(at);
    setView((old) => (same(old, next) ? old : { dia: next.dia, desde: next.desde, hasta: next.hasta }));
  }, []);
  const onAction = useCallback((a: Action) => {
    go(a, a.momento);
    if (a.umbral) setThreshold(Math.round(a.umbral));
    if (a.duracion_s) setDuration(a.duracion_s);
    if ((top.current?.getBoundingClientRect().top ?? 0) < 0 || window.innerWidth < 1000) top.current?.scrollIntoView({ behavior: "smooth" });
  }, [go]);

  const current = data && same(data.resumen.ventana, view) ? data : null;
  const total = current?.serie.observado.length ?? 0;
  useEffect(() => {
    if (!playing || !total) return;
    let frame = 0, begin: number | null = null;
    const from = cursor ?? 0;
    const tick = (now: number) => {
      begin ??= now;
      const next = from + Math.floor(((now - begin) / REPLAY_MS) * total);
      if (next >= total - 1) { setPlaying(false); setCursor(null); return; }
      setCursor(next);
      frame = requestAnimationFrame(tick);
    };
    frame = requestAnimationFrame(tick);
    return () => cancelAnimationFrame(frame);
    // El cursor inicial solo importa al dar reproducir.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [playing, total]);

  if (!meta) return <main className="boot">{error ? <><p role="alert">{error}</p><button className="primary" onClick={() => { setError(""); setAttempt(attempt + 1); }}>Reintentar</button></> : <p>Cargando la señal…</p>}</main>;

  const s = data?.resumen;
  const low = s?.minimo ?? null;
  const shownMoment = moment ?? (low && view.dia ? { dia: low.dia, hora: low.hora } : null);
  const set = (change: Partial<Win>) => {
    const next = { ...view, ...change };
    if (next.desde < next.hasta) go(next);
  };

  return (
    <div className="page">
      <header className="bar">
        <h1><img src="/favicon.svg" alt="" width="28" height="28" />Pulso</h1>
        <p>Visibilidad de tiendas, 1 al 11 de febrero de 2026. Hora de Colombia.</p>
        <nav aria-label="Momentos">
          <button aria-pressed={same(view, CASE)} onClick={() => go(CASE)}>La caída del 10</button>
          <button aria-pressed={same(view, SUNDAY)} onClick={() => go(SUNDAY)}>La caída del 8</button>
          <button aria-pressed={same(view, GAP)} onClick={() => go(GAP)}>El hueco del 8</button>
          <button aria-pressed={same(view, ALL)} onClick={() => go(ALL)}>Todo el período</button>
        </nav>
      </header>
      <main>
        <section className="block hero" ref={top}>
          <div className="controls">
            <label>Día<select value={view.dia ?? ""} onChange={(e) => (e.target.value ? set({ dia: e.target.value }) : go(ALL))}>
              <option value="">Todos</option>{meta.dias.map((d) => <option key={d} value={d}>{shortDay(d)} feb</option>)}</select></label>
            <label>Desde<select value={view.desde} onChange={(e) => set({ desde: e.target.value })}>
              {TIMES.slice(0, -1).map((t) => <option key={t} disabled={t >= view.hasta}>{t}</option>)}{!TIMES.includes(view.desde) && <option>{view.desde}</option>}</select></label>
            <label>Hasta<select value={view.hasta} onChange={(e) => set({ hasta: e.target.value })}>
              {TIMES.slice(1).map((t) => <option key={t} disabled={t <= view.desde}>{t}</option>)}{!TIMES.includes(view.hasta) && <option>{view.hasta}</option>}</select></label>
            {view.dia && current && s!.cobertura.suficiente && <div className="play">
              <button className="primary" onClick={() => setPlaying(!playing)}>{playing ? "Pausar" : cursor !== null ? "Continuar" : "Reproducir"}</button>
              {cursor !== null && <button className="link" onClick={() => { setPlaying(false); setCursor(null); }}>Ver completo</button>}</div>}
          </div>
          {error && <p className="notice" role="alert">{error}</p>}
          {s && <div className={`story ${current ? "" : "stale"}`}>
            <h2>{headline(s, view)}</h2>
            <dl>
              <div><dt>Mínimo{low && `, ${view.dia ? "" : `${shortDay(low.dia)}, `}${low.hora}`}</dt><dd>{number(low?.valor)}</dd></div>
              <div><dt>Ese segundo frente a lo habitual</dt><dd className={(low?.variacion_pct ?? 0) <= -20 ? "low" : ""}>{percent(low?.variacion_pct)}</dd></div>
              <div><dt>Máximo{s.maximo && `, ${view.dia ? "" : `${shortDay(s.maximo.dia)}, `}${s.maximo.hora}`}</dt><dd>{number(s.maximo?.valor)}</dd></div>
              <div><dt>Lecturas recibidas</dt><dd className={s.cobertura.suficiente ? "" : "low"}>{number(s.cobertura.lecturas)} de {number(s.cobertura.esperadas)}</dd></div>
            </dl>
          </div>}
          {data ? <SignalChart curve={data.serie} alert={current && alert} threshold={view.dia ? threshold : null} moment={current ? shownMoment : null} cursor={current ? cursor : null} />
            : <div className="signal" />}
          <p className="key"><i className="line" />Señal <i className="line dash" />Lo habitual: mediana de los días anteriores en ese segundo
            {view.dia && <><i className="line hot" />Bajo el límite de la alerta</>}</p>
        </section>
        <Chat meta={meta} view={view} onAction={onAction} />
        {view.dia ? <AlertLab alert={alert} thresholds={thresholds} threshold={threshold} duration={duration} view={view}
          onThreshold={setThreshold} onDuration={setDuration} onDay={(d) => go({ ...view, dia: d })} />
          : <section className="block"><h2>¿Cuándo habría avisado?</h2><p className="muted">Elige un día para probar una regla de alerta.</p></section>}
        <DayMap meta={meta} view={view} onPick={(w) => go(w)} />
        <HourTable hours={meta.horas} view={view} onPick={(w) => { go(w); top.current?.scrollIntoView({ behavior: "smooth" }); }} />
      </main>
      <footer>
        <p>Fuente: {meta.datos.archivos} CSV del reto. {number(meta.datos.lecturas)} lecturas, {number(meta.datos.repetidas)} repetidas, {number(meta.datos.unicas)} instantes únicos.
          Es una señal agregada: no identifica tiendas, ciudades, pedidos ni causas.</p>
      </footer>
    </div>
  );
}

function headline(s: WindowData["resumen"], view: Win): string {
  const c = s.comparacion, when = view.dia ? longDay(view.dia).replace(/^./, (x) => x.toUpperCase()) : "Todo el período";
  if (!view.dia) return `${when}: ${s.cobertura.huecos_total} huecos y un máximo de ${number(s.maximo?.valor)}`;
  if (!s.cobertura.lecturas) return `${when}: no hay lecturas en esta franja`;
  if (!s.cobertura.suficiente) return `${when}: faltan datos para decir qué pasó`;
  if (c.variacion_pct === null) return `${when}: aún no hay días previos para comparar`;
  if (Math.abs(c.variacion_pct) < 5) return `${when}: la señal estuvo cerca de lo habitual`;
  return `${when}: el promedio estuvo ${percent(Math.abs(c.variacion_pct)).replace("+", "")} ${c.variacion_pct < 0 ? "por debajo" : "por encima"} de lo habitual`;
}
