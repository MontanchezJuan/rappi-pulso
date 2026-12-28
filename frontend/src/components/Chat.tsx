import type { FormEvent } from "react";
import { useEffect, useRef, useState } from "react";
import type { ChatAnswer, Filters, Meta } from "../api";
import { api } from "../api";
import { formatMoment } from "../format";

interface Exchange { id: number; question: string; answer?: ChatAnswer; error?: string }

export function Chat({ meta, metric, agg, filters, useGemini, onGemini, onClose }: {
  meta: Meta; metric: string; agg: string | null; filters: Filters;
  useGemini: boolean; onGemini: (value: boolean) => void; onClose: () => void;
}) {
  const [items, setItems] = useState<Exchange[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const log = useRef<HTMLDivElement>(null);
  const mode = items.findLast((i) => i.answer)?.answer?.modo ?? (useGemini ? "pendiente" : "reglas");

  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight }); }, [items]);

  const send = async (question: string) => {
    question = question.trim();
    if (!question || busy) return;
    const id = Date.now();
    const history = items.filter((i) => i.answer).slice(-3).flatMap((i) => [
      { role: "user", text: i.question }, { role: "assistant", text: i.answer!.respuesta.slice(0, 2000) }]);
    setItems((all) => [...all, { id, question }]);
    setText("");
    setBusy(true);
    try {
      const answer = await api.chat(question, metric, agg, filters, history, useGemini);
      setItems((all) => all.map((i) => (i.id === id ? { ...i, answer } : i)));
    } catch (e) {
      setItems((all) => all.map((i) => (i.id === id ? { ...i, error: (e as Error).message } : i)));
    } finally {
      setBusy(false);
    }
  };

  return (
    <aside className="chat" aria-label="Preguntas sobre los datos">
      <header>
        <h2>Pregunta a los datos</h2>
        <span className={`mode ${mode}`}>{mode === "pendiente" ? "Clave sin probar"
          : mode === "gemini" ? "Con Gemini" : "Modo alternativo"}</span>
        <button className="link close" onClick={onClose}>Cerrar</button>
      </header>
      {meta.gemini_configurado && <div className="model-choice">
        <label><input type="checkbox" checked={useGemini} disabled={busy}
          onChange={(event) => { onGemini(event.target.checked); setItems([]); setText(""); }} />
          Usar Gemini para este conjunto</label>
        <p className="small-text muted">Al activarlo, el chat y el Investigador envían preguntas, contexto y resultados a Google. Cambiar de modo limpia el chat.</p>
      </div>}
      {mode === "reglas" && (
        <p className="banner">{useGemini ? "La última consulta se atendió con reglas locales."
          : meta.gemini_configurado ? "Modo local. Las preguntas se procesan en el servidor sin llamar a Google."
          : "Sin clave configurada. Puedes hacer preguntas sencillas con reglas locales."}</p>
      )}
      <div className="log" ref={log} aria-live="polite">
        {items.length === 0 && (
          <div className="suggestions">
            <p className="muted">Prueba con una de estas:</p>
            {meta.preguntas.map((q) => <button key={q} onClick={() => send(q)}>{q}</button>)}
          </div>
        )}
        {items.map((item) => (
          <div key={item.id} className="exchange">
            <p className="question">{item.question}</p>
            {item.answer ? <Answer answer={item.answer} meta={meta} />
              : item.error ? <p className="answer error" role="alert">{item.error}</p>
                : <p className="answer muted">Consultando los datos…</p>}
          </div>
        ))}
      </div>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); send(text); }}>
        <p className="muted">{describeFilters(filters, meta)}</p>
        <div>
          <input value={text} onChange={(e) => setText(e.target.value)} maxLength={500}
            aria-label="Tu pregunta" placeholder="Escribe una pregunta" />
          <button className="primary" disabled={busy || !text.trim()}>Preguntar</button>
        </div>
      </form>
    </aside>
  );
}

function Answer({ answer, meta }: { answer: ChatAnswer; meta: Meta }) {
  const names: Record<string, string> = { desde: "desde", hasta: "hasta" };
  for (const d of meta.dimensiones) names[d.nombre] = d.etiqueta.toLowerCase();
  const show = (values: Record<string, unknown>) => Object.entries(values)
    .filter(([, v]) => v !== null && !(Array.isArray(v) && !v.length))
    .map(([k, v]) => `${names[k] ?? k}: ${Array.isArray(v) || typeof v !== "object"
      ? (Array.isArray(v) && typeof v[0] === "object" ? JSON.stringify(v) : String(v)) : JSON.stringify(v)}`);
  return (
    <div className="answer">
      <p>{answer.respuesta}</p>
      {answer.funciones.map((call, i) => (
        <details key={i}>
          <summary>Función <code>{call.funcion}</code>{!call.resultado.suficiente && " (sin datos suficientes)"}</summary>
          <ul>
            {show(call.argumentos).map((x) => <li key={x}>{x}</li>)}
            <li>Filtros aplicados: {show(call.resultado.filtros_aplicados ?? {}).join("; ") || "ninguno"}</li>
          </ul>
        </details>
      ))}
      {answer.funciones.length === 0 && <p className="muted small-text">No se usó ninguna función.</p>}
      <p className="muted small-text">
        {answer.modo === "gemini" ? `Modelo consultado · ${answer.modelo}` : "Respondió el modo alternativo"}
        {answer.aviso && `. ${answer.aviso}`}
      </p>
    </div>
  );
}

function describeFilters(filters: Filters, meta: Meta): string {
  const parts = Object.values(filters.dims).filter((v) => v.length).map((v) => v.join(", "));
  if (filters.start || filters.end) {
    const from = filters.start ?? meta.desde!, to = filters.end ?? meta.hasta!;
    parts.push(`${formatMoment(from, false)} a ${formatMoment(to, false)}`);
  }
  return parts.length ? `Se aplican tus filtros: ${parts.join("; ")}` : "Consulta todos los datos cargados";
}
