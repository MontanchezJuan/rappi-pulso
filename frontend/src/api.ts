export interface Win { dia: string | null; desde: string; hasta: string }
export interface Point { dia: string; hora: string; valor: number; referencia: number | null; variacion_pct: number | null; dias_previos: number }
export interface Hour {
  dia: string; hora: number; desde: string; hasta: string; lecturas: number; esperadas: number; cobertura_pct: number; en_muestra: boolean;
  media: number | null; minimo: number | null; variacion_pct: number | null; motivo: string | null;
}
export interface Meta {
  dias: string[]; horas: Hour[]; gemini: boolean;
  datos: { archivos: number; lecturas: number; repetidas: number; unicas: number; saltos: number; inicio: string; fin: string };
}
export interface Curve {
  ventana: Win; dias: string[]; paso_s: number; desde_s: number; por_dia: number;
  observado: (number | null)[]; referencia: (number | null)[];
}
export interface Summary {
  ventana: Win; media: number | null; minimo: Point | null; maximo: Point | null; peor: Point | null; ceros: number;
  cobertura: { lecturas: number; esperadas: number; cobertura_pct: number; suficiente: boolean; huecos_total: number; fuera_de_muestra: number;
    huecos: { dia: string; desde: string; hasta: string; faltan: number; minutos: number }[] };
  comparacion: { pares: number; media_observada: number | null; media_referencia: number | null; variacion_pct: number | null; motivo: string | null };
}
export interface WindowData { resumen: Summary; serie: Curve; horas: Hour[] }
export interface Alert {
  suficiente: boolean; motivo?: string; umbral_pct: number; duracion_s: number;
  avisos: { cruce: string; aviso: string }[]; cruce: string | null; aviso: string | null; avisos_previos: number;
  peor: Point | null; antes_del_peor_s: number | null; total_avisos: number; dias_comparables: number;
  por_dia: { dia: string; avisos: number; avisos_semana_anterior: number | null }[];
}
export interface Threshold { umbral: number; avisos: number; primer_aviso: string | null }
export interface Action extends Win { tipo: "enfocar"; momento: { dia: string; hora: string } | null; umbral?: number; duracion_s?: number }
/** Lo que cada consulta usó para responder. Cada una trae solo algunos campos. */
export interface Evidence {
  ventana?: Win; cobertura?: { lecturas: number; esperadas: number }; lecturas?: number; pares?: number; esperadas?: number;
  lectura?: Point | null; peor?: Point | null; minimo?: Point | null; por_dia?: Alert["por_dia"];
}
export interface Answer {
  respuesta: string; modo: "gemini" | "local"; modelo: string | null; aviso: string | null; accion: Action | null;
  consultas: { funcion: string; argumentos: Record<string, unknown>; datos: Evidence }[];
}
export interface Turn { role: "user" | "assistant"; text: string }

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch (e) {
    if ((e as Error).name === "AbortError") throw e;
    throw new Error("No hay conexión con el servidor.");
  }
  const body = await response.json().catch(() => null);
  if (!response.ok) throw new Error(typeof body?.detail === "string" ? body.detail : "El servidor no pudo responder.");
  return body as T;
}

const query = (w: Win, extra: Record<string, number> = {}) => {
  const params = new URLSearchParams({ desde: w.desde, hasta: w.hasta });
  if (w.dia) params.set("dia", w.dia);
  for (const [k, v] of Object.entries(extra)) params.set(k, String(v));
  return params;
};

export const api = {
  meta: () => request<Meta>("/api/meta"),
  window: (w: Win, signal: AbortSignal) => request<WindowData>(`/api/ventana?${query(w)}`, { signal }),
  alert: (w: Win, umbral: number, duracion_s: number, signal: AbortSignal) =>
    request<Alert>(`/api/alerta?${query(w, { umbral, duracion_s })}`, { signal }),
  thresholds: (w: Win, duracion_s: number, signal: AbortSignal) =>
    request<Threshold[]>(`/api/umbrales?${query(w, { duracion_s })}`, { signal }),
  chat: (pregunta: string, ventana: Win, historial: Turn[], solo_local: boolean) =>
    request<Answer>("/api/chat", {
      method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pregunta, ventana, historial, solo_local }),
    }),
};
