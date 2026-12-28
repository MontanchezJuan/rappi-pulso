import type { FormEvent } from "react";
import { useEffect, useRef, useState } from "react";
import type { Action, Answer, Meta, Turn, Win } from "../api";
import { api } from "../api";
import { describe } from "../format";

interface Exchange { id: number; question: string; answer?: Answer; error?: string }
const IDEAS = ["¿Cuál fue la peor caída de esta franja?", "¿Qué pasó el 8 de febrero entre las 19:00 y las 20:00?",
  "¿Cuándo habría sonado una alerta del 50 %?", "¿Cuántas tiendas cerraron y por qué?"];

export function Chat({ meta, view, onAction }: { meta: Meta; view: Win; onAction: (a: Action) => void }) {
  const [items, setItems] = useState<Exchange[]>([]);
  const [text, setText] = useState("");
  const [busy, setBusy] = useState(false);
  const [localOnly, setLocalOnly] = useState(!meta.gemini);
  const log = useRef<HTMLDivElement>(null);
  const field = useRef<HTMLInputElement>(null);
  const [failed, setFailed] = useState(false);  // la última consulta a Gemini terminó en el modo local
  const mode = localOnly ? "local" : failed ? "failed" : "gemini";

  useEffect(() => { log.current?.scrollTo({ top: log.current.scrollHeight, behavior: "smooth" }); }, [items]);

  const send = async (question: string) => {
    question = question.trim();
    if (!question || busy) return;
    const id = Date.now();
    const history: Turn[] = items.filter((i) => i.answer).slice(-3).flatMap((i) => [
      { role: "user", text: i.question }, { role: "assistant", text: i.answer!.respuesta.slice(0, 2000) }]);
    setItems((all) => [...all, { id, question }]);
    setText("");
    setBusy(true);
    try {
      const answer = await api.chat(question, view, history, localOnly);
      setItems((all) => all.map((i) => (i.id === id ? { ...i, answer } : i)));
      if (!localOnly) setFailed(answer.modo === "local");
      if (answer.accion) onAction(answer.accion);
    } catch (e) {
      setItems((all) => all.map((i) => (i.id === id ? { ...i, error: (e as Error).message } : i)));
    } finally {
      setBusy(false);
      field.current?.focus({ preventScroll: true });
    }
  };

  return (
    <aside className="chat" aria-label="Chat sobre los datos">
      <header><h2>Pregúntale a Pulso</h2>
        {meta.gemini ? <button className={`mode ${mode}`} onClick={() => { setLocalOnly(!localOnly); setFailed(false); }} title="Cambiar entre Gemini y el modo local">
          {{ gemini: "Gemini", failed: "Gemini no respondió", local: "Modo local" }[mode]}</button> : <span className="mode local">Modo local</span>}
      </header>
      <div className="log" ref={log} aria-live="polite">
        {items.length === 0 && <p className="muted">Pregunta qué pasó y la gráfica irá al momento exacto.</p>}
        {items.map((i) => (
          <div key={i.id} className="exchange">
            <p className="question">{i.question}</p>
            {i.answer ? <div className="answer">
              <p>{i.answer.respuesta}</p>
              {i.answer.accion && <button className="link" onClick={() => onAction(i.answer!.accion!)}>Ver en gráfica</button>}
              <details><summary>{i.answer.modo === "gemini" ? "Interpretó Gemini, respondió Python" : "Respondió el modo local"}</summary>
                {i.answer.consultas.map((c, k) => <p key={k}><code>{c.funcion}({Object.entries(c.argumentos).map(([a, b]) => `${a}: ${b}`).join(", ")})</code></p>)}
                {i.answer.consultas.length === 0 && <p>No consultó los datos.</p>}
                {i.answer.modelo && <p>Modelo: {i.answer.modelo}</p>}</details>
              {i.answer.aviso && <p className="notice">{i.answer.aviso}</p>}
            </div> : i.error ? <p className="answer notice" role="alert">{i.error}</p> : <p className="answer muted thinking">Consultando los datos</p>}
          </div>))}
        {items.length === 0 && <div className="ideas">{IDEAS.map((q) => <button key={q} onClick={() => send(q)}>{q}</button>)}</div>}
      </div>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); send(text); }}>
        <p className="muted small">Vista: {describe(view)}</p>
        <div><input ref={field} value={text} maxLength={500} onChange={(e) => setText(e.target.value)} aria-label="Tu pregunta" placeholder="Escribe tu pregunta" />
          <button className="primary" disabled={busy || !text.trim()}>Enviar</button></div>
      </form>
    </aside>
  );
}
