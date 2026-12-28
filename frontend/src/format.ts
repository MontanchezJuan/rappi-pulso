const numbers = new Intl.NumberFormat("es-CO", { maximumFractionDigits: 2 });
const MONTHS = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"];

export function formatNumber(value: number | null | undefined, unit = ""): string {
  if (value === null || value === undefined) return "Sin dato";
  return unit ? `${numbers.format(value)} ${unit}` : numbers.format(value);
}

/** "2026-02-10 19:00" => "10 feb, 19:00" */
export function formatMoment(value: string, withTime = true): string {
  const [day, time] = value.split(" ");
  const [, month, date] = day.split("-");
  const text = `${Number(date)} ${MONTHS[Number(month) - 1]}`;
  return withTime && time ? `${text}, ${time}` : text;
}

export function formatMinutes(minutes: number): string {
  if (minutes < 60) return `${numbers.format(minutes)} min`;
  if (minutes < 2880) return `${numbers.format(Math.round(minutes / 6) / 10)} h`;
  return `${numbers.format(Math.round(minutes / 144) / 10)} días`;
}
