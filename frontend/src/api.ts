/** Tipos y llamadas a la API. El frontend no calcula cifras: solo las muestra. */

export interface Insufficient { suficiente: false; motivo: string }
export type Result<T> = (T & { suficiente: true }) | Insufficient;

export interface Filters { start: string | null; end: string | null; dims: Record<string, string[]> }
export const NO_FILTERS: Filters = { start: null, end: null, dims: {} };

export interface MetricInfo { nombre: string; etiqueta: string; unidad: string; calculo: string; tipo: string; permite_suma: boolean }
export interface DimensionInfo { nombre: string; etiqueta: string; valores: string[] }
export interface Meta {
  titulo: string; descripcion: string; fuente: string; preguntas: string[]; registros: number;
  cargas_habilitadas: boolean; gemini_configurado: boolean; demo_inicial: boolean; desde: string | null; hasta: string | null;
  metricas: MetricInfo[]; dimensiones: DimensionInfo[]; columna_tiempo: string | null;
  calculos: Record<string, string>; frecuencias: Record<string, string>;
}

interface Described { metrica: string; calculo: string; etiqueta: string; unidad: string }
export type Point = [string, number | null];
export interface Summary extends Described {
  valor: number; registros: number; faltantes?: number; desde?: string; hasta?: string;
  maximo?: number; momento_maximo?: string; ceros?: number;
}
interface Extreme { momento: string; valor: number; incompleto: boolean }
export interface Series extends Described {
  frecuencia: string; frecuencia_etiqueta: string; maximo: Extreme; minimo: Extreme;
  incompletos: string[]; intervalos_sin_datos: number; puntos: Point[];
}
export interface Ranking extends Described {
  dimension: string; dimension_etiqueta: string; grupos_totales: number;
  filas: { grupo: string; valor: number; participacion: number | null }[];
}
export interface AnomalyEvent {
  desde: string; hasta: string; tipo: string; momento_mas_fuerte: string;
  valor: number; esperado: number; cambio_pct: number;
}
export interface Anomalies extends Described {
  frecuencia: string; total: number; criterio: string; eventos: AnomalyEvent[]; esperado: Point[];
}
export interface Gap { desde: string; hasta: string; minutos: number; lecturas_faltantes: number }
export interface Gaps {
  cadencia_min: number; cadencia_seg: number; umbral_seg: number; saltos_menores: number;
  cobertura_pct: number; total: number; minutos_totales: number; huecos: Gap[];
}
export interface Heatmap extends Described { dias: string[]; celdas: [number, number, number][] }
export interface DailyReadings {
  ceros: number; ventana_habitual: string;
  comparacion: Result<{por_dia: number; dias: number; inicio: string; fin: string;
    mayor: {fecha: string; valor: number}; menor: {fecha: string; valor: number} }>;
  dias: { desde: string; hasta: string; recortado: boolean; registros: number;
    ceros: number; ausentes: number | null; promedio: number | null; promedio_comun: number | null; sin_valor: number }[];
}
export interface Dashboard {
  lecturas: Result<DailyReadings>;
  resumen: Result<Summary>; serie: Result<Series>; ranking: Result<Ranking>;
  anomalias: Result<Anomalies>; huecos: Result<Gaps>; mapa: Result<Heatmap>;
}
export interface View { metric: string; agg: string | null; freq: string | null; by: string | null }

export interface Quality {
  filas_originales: number; filas_finales: number; filas_vacias: number; filas_sin_fecha: number;
  duplicados_exactos: number; claves_en_conflicto: number; criterio_conflictos: string; clave: string[];
  ejemplos_conflicto: Record<string, string | null>[]; avisos: string[];
  archivos: { nombre: string; filas: number; estado: string }[];
  columnas: {
    columna: string; rol: string; faltantes: number; faltantes_pct: number; no_interpretables: number;
    fuera_de_rango: number; ceros: number | null; distintos: number;
  }[];
}
export interface TablePage {
  total: number; pagina: number; tamano: number; columnas: string[];
  filas: Record<string, string | number | null>[];
}
export interface ChatCall {
  funcion: string; etiqueta: string; argumentos: Record<string, unknown>;
  resultado: { suficiente: boolean; motivo?: string; filtros_aplicados?: Record<string, unknown> };
}
export interface ChatAnswer {
  respuesta: string; modo: "gemini" | "reglas"; modelo: string | null; aviso: string | null;
  suficiente: boolean; funciones: ChatCall[];
}

export interface Replay {
  etiqueta: string; unidad: string; minutos: number; inicio: string; fin: string;
  /** [momento, observado, habitual, diferencia acumulada] */
  puntos: [string, number | null, number | null, number | null][];
}
export interface Decision {
  decision: "aprobada" | "descartada"; mensaje: string; momento: string; envio: "ninguno" | "enviado" | "fallido";
}
export interface CaseInfo {
  id: string; tipo: "evento" | "hueco" | "grupo"; titulo: string; senal: string; sentido: string;
  decision: Decision | null; repeticion: Replay | null;
}
export interface CaseList { envio_configurado: boolean; casos: CaseInfo[] }
export interface CheckStep {
  nombre: string; pregunta: string; motivo: string; elegida_por: "gemini" | "regla";
  veredicto: "si" | "no" | "incierto"; respuesta: string; hallazgo: string;
  tabla: Record<string, string | number>[];
}
export interface Closing {
  conclusion: string; autor: "gemini" | "reglas"; aviso: string | null; modelo: string | null; omitidas: string[];
  propuesta: { para: string; prioridad: string; motivo_prioridad: string; accion: string; impacto: string | null; mensaje: string };
}
export type CaseEvent = { tipo: "prueba"; prueba: CheckStep } | ({ tipo: "cierre" } & Closing);

/** Lee la investigación a medida que el servidor termina cada prueba. */
async function* investigate(id: string, useGemini: boolean, signal: AbortSignal): AsyncGenerator<CaseEvent> {
  const response = await fetch(`/api/cases/${encodeURIComponent(id)}/investigate`, {
    method: "POST", headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ use_gemini: useGemini }), signal,
  });
  if (!response.ok || !response.body) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `El servidor respondió ${response.status}.`);
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = "";
  while (true) {
    const { done, value } = await reader.read();
    if (done) return;
    const parts = (buffer + value).split("\n\n");
    buffer = parts.pop()!;
    for (const part of parts) yield JSON.parse(part.slice(6)) as CaseEvent;
  }
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  let response: Response;
  try {
    response = await fetch(path, init);
  } catch (error) {
    if (error instanceof DOMException && error.name === "AbortError") throw error;
    throw new Error("No hay conexión con el servidor. Revisa que esté encendido y reintenta.");
  }
  if (!response.ok) {
    const body = await response.json().catch(() => null);
    throw new Error(typeof body?.detail === "string" ? body.detail : `El servidor respondió ${response.status}.`);
  }
  return response.json();
}

const post = <T,>(path: string, body: unknown, signal?: AbortSignal) =>
  request<T>(path, {
    method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body), signal,
  });

export const api = {
  meta: () => request<Meta>("/api/meta"),
  quality: () => request<Quality>("/api/quality"),
  dashboard: (view: View, filters: Filters, signal: AbortSignal) =>
    post<Dashboard>("/api/dashboard", { ...view, filters }, signal),
  table: (filters: Filters, page: number, signal: AbortSignal) =>
    post<TablePage>("/api/table", { filters, page, size: 25 }, signal),
  chat: (question: string, metric: string, agg: string | null, filters: Filters,
    history: { role: string; text: string }[], useGemini: boolean) =>
    post<ChatAnswer>("/api/chat", { question, metric, agg, filters, history, use_gemini: useGemini }),
  upload: (files: FileList) => {
    const form = new FormData();
    for (const file of files) form.append("files", file);
    return request<{ fuente: string }>("/api/upload", { method: "POST", body: form });
  },
  cases: () => request<CaseList>("/api/cases"),
  investigate,
  decide: (id: string, decision: string, message: string) =>
    post<Decision>(`/api/cases/${encodeURIComponent(id)}/decision`, { decision, message }),
  reset: () => request<{ fuente: string }>("/api/reset", { method: "POST" }),
};
