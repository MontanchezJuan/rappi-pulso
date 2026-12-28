import type { FormEvent } from "react";
import { useEffect, useRef, useState } from "react";
import type { Action, Answer, Meta, Turn, Win } from "../api";
import { api } from "../api";
import { describe, number, shortDay } from "../format";

interface Exchange { id: number; question: string; answer?: Answer; error?: string }

/** Las sugerencias cambian con lo que se está viendo. */
function ideas(view: Win, enough: boolean): string[] {
  if (!view.dia) return ["¿Cuál fue el máximo de todo el período?", "¿Cuáles fueron las peores horas?", "¿Cómo se calcula lo habitual?"];
  if (!enough) return ["¿Cuántas lecturas faltan?", "¿Qué pasó el 8 de febrero entre las 18:00 y las 19:00?", "¿Cuántas tiendas cerraron y por qué?"];
  return ["¿Cuál fue la peor caída de esta franja?", "¿Cuándo sonaría una alerta del 25 % durante 30 segundos?", "¿Cuántas tiendas cerraron y por qué?"];
}

function evidence({ funcion, argumentos, datos: d }: Answer["consultas"][number]): [string, string][] {
  const rows: [string, string][] = [["Consulta", `${funcion}(${Object.entries(argumentos).map(([k, v]) => `${k}: ${v}`).join(", ")})`]];
  const cover = d.cobertura ?? d, count = cover.lecturas ?? d.pares, point = d.lectura ?? d.peor ?? d.minimo;
  if (d.ventana) rows.push(["Franja", describe(d.ventana)]);
  if (cover.esperadas && count !== undefined) rows.push(["Lecturas", `${number(count)} de ${number(cover.esperadas)}`]);
  if (point?.referencia) rows.push(["Lo habitual", `${number(point.referencia)}, mediana de ${point.dias_previos} días previos`]);
  if (d.por_dia?.length) rows.push(["Avisos", d.por_dia.map((x) => `${shortDay(x.dia)}: ${x.avisos}`).join(", ")]);
  return rows;
}

export function Chat({ meta, view, enough, onAction }: { meta: Meta; view: Win; enough: boolean; onAction: (a: Action) => void }) {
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
        {items.length === 0 && <div className="intro"><p>Pregunta con tus palabras. Así se responde:</p>
          <ol><li>{localOnly ? "El modo local reconoce la pregunta." : "Gemini entiende qué quieres saber."}</li><li>Python consulta los datos y escribe la respuesta.</li><li>La gráfica va al momento exacto.</li></ol></div>}
        {items.map((i) => (
          <div key={i.id} className="exchange">
            <p className="question">{i.question}</p>
            {i.answer ? <div className="answer">
              <p>{i.answer.respuesta}</p>
              {i.answer.accion && <button className="link" onClick={() => onAction(i.answer!.accion!)}>Ver en gráfica</button>}
              <details><summary>Ver evidencia. {i.answer.modo === "gemini" ? "Interpretó Gemini, respondió Python" : "Respondió el modo local"}</summary>
                {i.answer.consultas.map((c, k) => <dl key={k} className="evidence">{evidence(c).map(([name, value]) => <div key={name}><dt>{name}</dt><dd>{value}</dd></div>)}</dl>)}
                {i.answer.consultas.length === 0 && <p>No consultó los datos.</p>}
                {i.answer.modelo && <p>Modelo: {i.answer.modelo}</p>}</details>
              {i.answer.aviso && <p className="notice">{i.answer.aviso}</p>}
            </div> : i.error ? <p className="answer notice" role="alert">{i.error}</p> : <p className="answer muted thinking">Consultando los datos</p>}
          </div>))}
      </div>
      <form onSubmit={(e: FormEvent) => { e.preventDefault(); send(text); }}>
        <div className="ideas">{ideas(view, enough).filter((q) => q !== items.at(-1)?.question).map((q) => <button type="button" key={q} disabled={busy} onClick={() => send(q)}>{q}</button>)}</div>
        <p className="muted small">Pregunta sobre {describe(view)}, u otro momento.</p>
        <div className="ask"><input ref={field} value={text} maxLength={500} onChange={(e) => setText(e.target.value)} aria-label="Tu pregunta" placeholder="Escribe tu pregunta" />
          <button className="primary" disabled={busy || !text.trim()}>Enviar</button></div>
      </form>
    </aside>
  );
}
