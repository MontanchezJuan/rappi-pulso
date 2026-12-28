import type { ReactNode } from "react";
import { useEffect, useState } from "react";

export function Loading({ text = "Cargando datos" }: { text?: string }) {
  const [slow, setSlow] = useState(false);
  useEffect(() => {
    const timer = setTimeout(() => setSlow(true), 5000);
    return () => clearTimeout(timer);
  }, []);
  return (
    <div className="state" role="status">
      <div className="pulse" aria-hidden />
      <p>{text}</p>
      {slow && <p className="muted">Si el servidor estaba en pausa, puede tardar cerca de un minuto en despertar.</p>}
    </div>
  );
}

export function Failure({ message, onRetry }: { message: string; onRetry: () => void }) {
  return (
    <div className="state" role="alert">
      <h2>No se pudo completar la consulta</h2>
      <p>{message}</p>
      <button onClick={onRetry}>Reintentar</button>
    </div>
  );
}

export function Empty({ reason, children }: { reason: string; children?: ReactNode }) {
  return <div className="state small"><p>{reason}</p>{children}</div>;
}
