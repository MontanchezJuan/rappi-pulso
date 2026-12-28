import type { ChangeEvent } from "react";
import { useCallback, useEffect, useState } from "react";
import type { Dashboard, Filters, Meta, Quality, View } from "./api";
import { api, NO_FILTERS } from "./api";
import { Analysis } from "./components/Analysis";
import { Cases } from "./components/Cases";
import { Chat } from "./components/Chat";
import { DataView } from "./components/DataView";
import { FilterBar } from "./components/FilterBar";
import { QualityView } from "./components/QualityView";
import { Failure, Loading } from "./components/States";
import { formatMoment, formatNumber } from "./format";

const TABS = { casos: "Casos", analisis: "Análisis", calidad: "Calidad de los datos", datos: "Registros" };
type Tab = keyof typeof TABS;

export function App() {
  const [meta, setMeta] = useState<Meta | null>(null);
  const [quality, setQuality] = useState<Quality | null>(null);
  const [data, setData] = useState<Dashboard | null>(null);
  const [view, setView] = useState<View | null>(null);
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [tab, setTab] = useState<Tab>("casos");
  const [error, setError] = useState("");
  const [uploadError, setUploadError] = useState("");
  const [loading, setLoading] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [chatOpen, setChatOpen] = useState(false);
  const [useGemini, setUseGemini] = useState(false);
  const [version, setVersion] = useState(0); // cambia con cada carga de datos

  const loadAll = useCallback(async () => {
    setError("");
    try {
      const [m, q] = await Promise.all([api.meta(), api.quality()]);
      setData(null);
      setMeta(m);
      setQuality(q);
      // Con datos propios se empieza en modo local: enviar a Google es una decisión explícita.
      setUseGemini(m.gemini_configurado && m.demo_inicial);
      setFilters(NO_FILTERS);
      setView({ metric: m.metricas[0].nombre, agg: null, freq: null, by: m.dimensiones[0]?.nombre ?? null });
      setVersion((v) => v + 1);
      document.title = m.titulo;
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => { loadAll(); }, [loadAll]);

  useEffect(() => {
    if (!view) return;
    const control = new AbortController();
    setLoading(true);
    api.dashboard(view, filters, control.signal)
      .then((d) => { setData(d); setError(""); setLoading(false); })
      .catch((e: Error) => { if (e.name !== "AbortError") { setError(e.message); setLoading(false); } });
    return () => control.abort();
  }, [view, filters, version]);

  const changeData = async (action: () => Promise<unknown>) => {
    setUploading(true);
    setUploadError("");
    try {
      await action();
      await loadAll();
    } catch (e) {
      setUploadError((e as Error).message);
    } finally {
      setUploading(false);
    }
  };
  const onFiles = (event: ChangeEvent<HTMLInputElement>) => {
    const { files } = event.target;
    if (files?.length) changeData(() => api.upload(files)).finally(() => { event.target.value = ""; });
  };

  if (!meta || !view) return error ? <Failure message={error} onRetry={loadAll} /> : <Loading />;
  const updateView = (change: Partial<View>) => setView({ ...view, ...change });
  const updateFilters = (next: Filters) => {
    // Otro rango de fechas puede necesitar otra agrupación: se vuelve a elegir sola.
    if (next.start !== filters.start || next.end !== filters.end) updateView({ freq: null });
    setFilters(next);
  };

  return (
    <div className="layout">
      <main>
        <header className="top">
          <div>
            <h1>{meta.titulo}</h1>
            <p className="muted">{meta.descripcion}{" "}
              {meta.desde && `Del ${formatMoment(meta.desde, false)} al ${formatMoment(meta.hasta!, false)} de ${meta.hasta!.slice(0, 4)}. `}
              {formatNumber(meta.registros)} registros.</p>
          </div>
          {meta.cargas_habilitadas && (
            <div className="actions">
              {meta.fuente !== "Datos incluidos" &&
                <button className="link" disabled={uploading} onClick={() => changeData(api.reset)}>Volver a los datos incluidos</button>}
              <label className="button" aria-disabled={uploading}>
                {uploading ? "Procesando archivos" : "Cargar CSV o ZIP"}
                <input type="file" accept=".csv,.zip" multiple disabled={uploading} onChange={onFiles} />
              </label>
            </div>
          )}
        </header>
        {uploadError && <p className="banner error" role="alert">{uploadError} Se conservan los datos anteriores.</p>}

        <nav aria-label="Secciones">
          {(Object.keys(TABS) as Tab[]).map((key) => (
            <button key={key} aria-current={tab === key ? "page" : undefined} onClick={() => setTab(key)}>{TABS[key]}</button>
          ))}
        </nav>

        {(tab === "analisis" || tab === "datos") && <FilterBar meta={meta} view={view} filters={filters} onView={updateView} onFilters={updateFilters} />}
        <div className={loading && tab === "analisis" ? "content busy" : "content"} aria-busy={loading}>
          {tab === "casos" && <Cases key={`${version}-${useGemini}`} useGemini={useGemini} />}
          {tab === "analisis" && (error ? <Failure message={error} onRetry={() => setVersion(version + 1)} />
            : data ? <Analysis key={version} data={data} meta={meta} view={view} onView={updateView}
                onDay={(day) => { updateFilters({ ...filters, start: day, end: day }); window.scrollTo(0, 0); }} /> : <Loading />)}
          {tab === "calidad" && quality && <QualityView quality={quality} />}
          {tab === "datos" && <DataView filters={filters} version={version} />}
        </div>
      </main>
      <div className={chatOpen ? "chat-slot open" : "chat-slot"}>
        <Chat key={version} meta={meta} metric={view.metric} agg={view.agg} filters={filters}
          useGemini={useGemini} onGemini={setUseGemini} onClose={() => setChatOpen(false)} />
      </div>
      <button className="primary chat-open" onClick={() => setChatOpen(true)}>Preguntar a los datos</button>
    </div>
  );
}
