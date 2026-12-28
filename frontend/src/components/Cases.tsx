import { useCallback, useEffect, useRef, useState } from "react";
import type { CaseInfo, CaseList, CheckStep, Closing, Decision } from "../api";
import { api } from "../api";
import { formatNumber } from "../format";
import { ReplayChart } from "./ReplayChart";
import { Empty, Failure, Loading } from "./States";

export function Cases({ useGemini }: { useGemini: boolean }) {
  const [list, setList] = useState<CaseList | null>(null);
  const [selected, setSelected] = useState("");
  const [error, setError] = useState("");

  const load = useCallback(() => {
    setError("");
    api.cases().then((data) => { setList(data); setSelected(data.casos[0]?.id ?? ""); })
      .catch((e: Error) => setError(e.message));
  }, []);
  useEffect(load, [load]);

  if (error) return <Failure message={error} onRetry={load} />;
  if (!list) return <Loading text="Buscando hallazgos en los datos" />;
  const current = list.casos.find((c) => c.id === selected);
  if (!current) {
    return <Empty reason="No se encontraron eventos, huecos ni grupos que se salgan de lo habitual.">
      <p className="muted">Se necesitan al menos 5 días de datos o 5 grupos para comparar.</p></Empty>;
  }
  const onDecision = (decision: Decision) => setList({
    ...list, casos: list.casos.map((c) => (c.id === current.id ? { ...c, decision } : c)) });

  return (
    <>
      {list.casos.length > 1 && (
        <div className="case-list" role="group" aria-label="Casos encontrados">
          {list.casos.map((c) => (
            <button key={c.id} aria-pressed={c.id === current.id} onClick={() => setSelected(c.id)}>
              <strong>{c.titulo}</strong>
              <span>{c.decision ? (c.decision.decision === "aprobada" ? "Propuesta aprobada" : "Descartado") : "Por decidir"}</span>
            </button>
          ))}
        </div>
      )}
      <CaseFile key={current.id} info={current} useGemini={useGemini} sends={list.envio_configurado} onDecision={onDecision} />
    </>
  );
}

function CaseFile({ info, useGemini, sends, onDecision }: {
  info: CaseInfo; useGemini: boolean; sends: boolean; onDecision: (d: Decision) => void;
}) {
  const [steps, setSteps] = useState<CheckStep[]>([]);
  const [closing, setClosing] = useState<Closing | null>(null);
  const [error, setError] = useState("");
  const [attempt, setAttempt] = useState(0);

  useEffect(() => {
    const control = new AbortController();
    setSteps([]);
    setClosing(null);
    setError("");
    (async () => {
      try {
        for await (const event of api.investigate(info.id, useGemini, control.signal)) {
          if (event.tipo === "cierre") setClosing(event);
          else setSteps((all) => [...all, event.prueba]);
        }
      } catch (e) {
        if (!control.signal.aborted) setError((e as Error).message);
      }
    })();
    return () => control.abort();
  }, [info.id, useGemini, attempt]);

  return (
    <article className="case">
      <h2 className="headline">{info.titulo.replace(" %", "\u00a0%")}</h2>
      <p className="signal">{info.senal}</p>
      {info.repeticion && <ReplayChart replay={info.repeticion} gap={info.tipo === "hueco"} />}

      <section className="panel">
        <header><h2>Investigación</h2>
          <span className="muted small-text">{useGemini ? "Gemini elige las pruebas y Python las calcula"
            : "Pruebas en orden fijo, calculadas en Python"}</span></header>
        <ol className="checks" aria-live="polite">{steps.map((s) => <Step key={s.nombre} step={s} />)}</ol>
        {!closing && !error && <p className="working"><span className="pulse" aria-hidden />
          {useGemini ? "Eligiendo la siguiente prueba" : "Comprobando"}</p>}
        {error && <Failure message={error} onRetry={() => setAttempt(attempt + 1)} />}
        {closing && closing.omitidas.length > 0 &&
          <p className="note">Gemini cerró el caso sin hacer estas pruebas: {closing.omitidas.join(" ")}</p>}
      </section>

      {closing && <Proposal closing={closing} info={info} sends={sends} onDecision={onDecision}
        onRetry={useGemini && closing.autor === "reglas" ? () => setAttempt(attempt + 1) : undefined} />}
    </article>
  );
}

const VERDICT = { si: ["✓", "Sí"], no: ["✕", "No"], incierto: ["?", "Sin certeza"] } as const;

function Step({ step }: { step: CheckStep }) {
  const [icon, label] = VERDICT[step.veredicto];
  const columns = step.tabla.length ? Object.keys(step.tabla[0]) : [];
  return (
    <li>
      <span className={`verdict ${step.veredicto}`} role="img" aria-label={label}>{icon}</span>
      <div>
        <p className="check-line"><span>{step.pregunta}</span> <strong>{step.respuesta}</strong></p>
        <p>{step.hallazgo}</p>
        <p className="muted small-text">{step.elegida_por === "gemini" ? "Gemini la eligió: " : ""}{step.motivo}</p>
        {step.tabla.length > 0 && (
          <details><summary>Ver evidencia</summary>
            <div className="scroll"><table>
              <thead><tr>{columns.map((c) => <th key={c}>{c[0].toUpperCase() + c.slice(1)}</th>)}</tr></thead>
              <tbody>{step.tabla.map((row, i) => (
                <tr key={i}>{columns.map((c) => <td key={c}>{typeof row[c] === "number" ? formatNumber(row[c]) : row[c]}</td>)}</tr>
              ))}</tbody>
            </table></div>
          </details>
        )}
      </div>
    </li>
  );
}

function Proposal({ closing, info, sends, onDecision, onRetry }: {
  closing: Closing; info: CaseInfo; sends: boolean; onDecision: (d: Decision) => void; onRetry?: () => void;
}) {
  const { propuesta: proposal } = closing;
  const [message, setMessage] = useState(info.decision?.mensaje || proposal.mensaje);
  const [error, setError] = useState("");
  const [busy, setBusy] = useState(false);
  const box = useRef<HTMLTextAreaElement>(null);
  const done = info.decision;

  const decide = async (decision: "aprobada" | "descartada") => {
    setBusy(true);
    setError("");
    try { onDecision(await api.decide(info.id, decision, message)); }
    catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  };

  return (
    <section className="proposal">
      <div>
        <h2>Conclusión</h2>
        <p className="conclusion">{closing.conclusion}</p>
        <p className="muted small-text">{closing.autor === "gemini" ? `Redactó ${closing.modelo}. Cifras verificadas en Python.` : "Redactada con reglas."}
          {closing.aviso && ` ${closing.aviso}`} {onRetry && <button className="link" onClick={onRetry}>Volver a intentar con Gemini</button>}</p>
      </div>
      <div>
        <h2>Propuesta para {proposal.para.toLowerCase()}</h2>
        <p>Prioridad <strong>{proposal.prioridad.toLowerCase()}</strong>: {proposal.motivo_prioridad}.</p>
        <textarea ref={box} value={message} rows={10} maxLength={3000} readOnly={Boolean(done)} aria-label="Mensaje propuesto"
          onChange={(e) => setMessage(e.target.value)} />
        {done ? <Outcome decision={done} /> : (
          <div className="decision">
            <button className="primary" disabled={busy || !message.trim()} onClick={() => decide("aprobada")}>{sends ? "Aprobar y enviar" : "Aprobar"}</button>
            <button disabled={busy} onClick={() => box.current?.focus()}>Editar</button>
            <button disabled={busy} onClick={() => decide("descartada")}>Descartar</button>
          </div>
        )}
        {error && <p className="banner error" role="alert">{error}</p>}
        {!done && <p className="note">{sends ? "Al aprobar, el mensaje se envía al canal configurado."
          : "No hay un canal configurado: aprobar solo deja el registro y no envía nada."}</p>}
      </div>
    </section>
  );
}

function Outcome({ decision }: { decision: Decision }) {
  const time = decision.momento.split(" ")[1];
  const text = decision.decision === "descartada" ? `Descartada a las ${time}.`
    : decision.envio === "enviado" ? `Aprobada y enviada a las ${time}.`
      : decision.envio === "fallido" ? `Aprobada a las ${time}, pero el envío falló. Copia el mensaje y envíalo tú.`
        : `Aprobada a las ${time}. Quedó registrada; no se envió a ningún canal.`;
  return <p className="outcome" role="status">{text}</p>;
}
