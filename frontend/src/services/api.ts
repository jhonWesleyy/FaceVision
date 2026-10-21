/**
 * Cliente HTTP tipado para a API do FaceVision.
 * Todos os métodos retornam Promises com os tipos corretos do backend.
 */

import type {
  DeleteResult,
  DetectionResult,
  ExpressionsResponse,
  HealthResponse,
  RecognizeResult,
  RegisteredList,
  RegisterResult,
  TrackingResult,
} from "@/types/api";

const BASE_URL = import.meta.env["VITE_API_URL"] ?? "http://localhost:8000";

// ── Helpers internos ──────────────────────────────────────────────────────────

interface ApiError {
  detail: string;
}

async function post<T>(path: string, body: unknown): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(body),
  });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Erro desconhecido" })) as ApiError;
    throw new Error(err.detail ?? `HTTP ${res.status}`);
  }

  return res.json() as Promise<T>;
}

async function get<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`);

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Erro desconhecido" })) as ApiError;
    throw new Error(err.detail ?? `HTTP ${res.status}`);
  }

  return res.json() as Promise<T>;
}

async function del<T>(path: string): Promise<T> {
  const res = await fetch(`${BASE_URL}${path}`, { method: "DELETE" });

  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Erro desconhecido" })) as ApiError;
    throw new Error(err.detail ?? `HTTP ${res.status}`);
  }

  return res.json() as Promise<T>;
}

// ── API pública ───────────────────────────────────────────────────────────────

export const api = {
  /** Verifica se o servidor está ativo. */
  health: (): Promise<HealthResponse> => get<HealthResponse>("/health"),

  // Detection
  /** Detecta rostos na imagem e retorna bounding boxes anotados. */
  detectFaces: (image: string): Promise<DetectionResult> =>
    post<DetectionResult>("/api/detection/detect", { image }),

  // Recognition
  /** Registra um novo rosto associado a um nome. */
  registerFace: (image: string, name: string): Promise<RegisterResult> =>
    post<RegisterResult>("/api/recognition/register", { image, name }),

  /** Reconhece rostos na imagem comparando com o banco. */
  recognizeFaces: (image: string, tolerance = 0.6): Promise<RecognizeResult> =>
    post<RecognizeResult>("/api/recognition/recognize", { image, tolerance }),

  /** Lista todos os rostos registrados. */
  listRegistered: (): Promise<RegisteredList> =>
    get<RegisteredList>("/api/recognition/registered"),

  /** Remove um rosto registrado pelo nome. */
  deleteRegistered: (name: string): Promise<DeleteResult> =>
    del<DeleteResult>(`/api/recognition/registered/${encodeURIComponent(name)}`),

  // Tracking
  /** Detecta 68 landmarks faciais e estima pose da cabeça. */
  getLandmarks: (image: string): Promise<TrackingResult> =>
    post<TrackingResult>("/api/tracking/landmarks", { image }),

  // Expressions
  /** Analisa expressões faciais e classifica em 7 categorias. */
  analyzeExpressions: (image: string): Promise<ExpressionsResponse> =>
    post<ExpressionsResponse>("/api/expressions/analyze", { image }),
} as const;
