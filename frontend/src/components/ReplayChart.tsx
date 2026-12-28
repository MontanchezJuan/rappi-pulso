import { useEffect, useMemo, useState } from "react";
import type { Replay } from "../api";
import { formatMoment, formatNumber } from "../format";
import { Chart } from "./Chart";
import { replayOption } from "./chartOptions";

const DURATION_MS = 9000;

export function ReplayChart({ replay, gap }: { replay: Replay; gap: boolean }) {
  const total = replay.puntos.length;
  const [shown, setShown] = useState(total); // se abre completo: la animación es opcional
  const [playing, setPlaying] = useState(false);

  useEffect(() => {
    if (!playing) return;
    const step = Math.max(1, Math.round(total / (DURATION_MS / 60)));
    const timer = setInterval(() => setShown((n) => Math.min(total, n + step)),
      Math.max(60, DURATION_MS * step / total));
    return () => clearInterval(timer);
  }, [playing, total]);
  useEffect(() => { if (shown >= total) setPlaying(false); }, [shown, total]);

  const option = useMemo(() => replayOption(replay, shown), [replay, shown]);
  const now = replay.puntos[Math.max(0, shown - 1)];
  const toggle = () => {
    if (!playing && shown >= total) setShown(1);
    setPlaying(!playing);
  };

  return (
    <figure className="replay">
      <div className="replay-reading">
        <p><span>{formatMoment(now[0])}</span>
          <strong>{now[1] === null ? "Sin datos" : formatNumber(now[1], replay.unidad)}</strong>
          <span>{replay.etiqueta} cada {formatNumber(replay.minutos)} min. Habitual: {formatNumber(now[2], replay.unidad)}</span></p>
        {!gap && now[3] !== null && <p className="total"><span>Diferencia acumulada en el evento</span>
          <strong className={now[3] === 0 ? "" : "flag"}>{now[3] > 0 ? "+" : ""}{formatNumber(now[3])}</strong></p>}
      </div>
      <Chart option={option} height={260} label={`${replay.etiqueta} observado y habitual alrededor del evento`} />
      <div className="replay-controls">
        <button onClick={toggle}>{playing ? "Pausar" : "Reproducir"}</button>
        <input type="range" min={1} max={total} value={shown} aria-label="Momento de la repetición"
          aria-valuetext={formatMoment(now[0])}
          onChange={(e) => { setPlaying(false); setShown(Number(e.target.value)); }} />
      </div>
    </figure>
  );
}
