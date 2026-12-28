import type { Win } from "./api";

const integer = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 0 });
const decimal = new Intl.NumberFormat("es-CO", { minimumFractionDigits: 1, maximumFractionDigits: 2 });
const WEEKDAYS = ["dom", "lun", "mar", "mié", "jue", "vie", "sáb"];
const LONG = ["domingo", "lunes", "martes", "miércoles", "jueves", "viernes", "sábado"];

export const number = (v: number | null | undefined) => (v == null ? "Sin dato" : integer.format(v));
export const percent = (v: number | null | undefined) =>
  v == null ? "Sin referencia" : `${v < 0 ? "−" : v > 0 ? "+" : ""}${decimal.format(Math.abs(v))} %`;
export const limit = (v: number) => `${integer.format(v) === String(v) ? v : decimal.format(v)} %`;
export const millions = (v: number) => `${decimal.format(v / 1e6)} M`;

const parts = (day: string) => day.split("-").map(Number) as [number, number, number];
const weekday = (day: string) => { const [y, m, d] = parts(day); return new Date(Date.UTC(y, m - 1, d)).getUTCDay(); };
export const shortDay = (day: string) => `${WEEKDAYS[weekday(day)]} ${parts(day)[2]}`;
export const longDay = (day: string) => `${LONG[weekday(day)]} ${parts(day)[2]} de febrero`;

/** Los instantes se dibujan como si fueran UTC para que el navegador no cambie la hora de Colombia. */
export const instant = (day: string, seconds: number) => { const [y, m, d] = parts(day); return Date.UTC(y, m - 1, d) + seconds * 1000; };
export const seconds = (clock: string) => { const [h, m, s = 0] = clock.split(":").map(Number); return h * 3600 + m * 60 + s; };
export const clock = (ms: number) => new Date(ms).toISOString().slice(11, 19);
export const dayOf = (ms: number) => new Date(ms).toISOString().slice(0, 10);

export const span = (s: number) => {
  const m = Math.floor(Math.abs(s) / 60), rest = Math.abs(s) % 60;
  return [m ? `${m} min` : "", rest ? `${rest} s` : ""].filter(Boolean).join(" ") || "0 s";
};
export const describe = (w: Win) => `${w.dia ? longDay(w.dia) : "todo el período"}, ${w.desde} a ${w.hasta}`;
