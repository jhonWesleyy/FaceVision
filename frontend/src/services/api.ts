/**
 * Cliente HTTP tipado para a API do FaceVision.
 * Todos os métodos retornam Promises com os tipos corretos do backend.
 *
 * Por padrão as chamadas são relativas (`/api/...`, `/health`) e passam pelo proxy do Vite,
 * o que permite usar um único túnel Ngrok. `VITE_API_URL` só é necessário quando o backend
 * está em outro host.
 *
 * A chave de API (`FACEVISION_API_KEY` do backend) é digitada pela pessoa na interface e
 * guardada apenas em `sessionStorage`. Ela nunca vem de `VITE_*` (ficaria pública no bundle)
 * e só é enviada, no header `X-API-Key`, nas rotas protegidas: cadastro, remoção e as que
 * leem dados biométricos (listar nomes e reconhecer).
 */

import type {
  DeleteResult,
  DetectionResult,
  ExpressionsResponse,
  HealthResponse,
  ImagePayload,
  RecognizePayload,
  RecognizeResult,
  RegisteredList,
  RegisterResult,
  TrackingResult,
} from "@/types/api";

const BASE_URL = import.meta.env.VITE_API_URL ?? "";

/**
 * A interface mostra a imagem anotada espelhada (`scaleX(-1)` em `.annotated-overlay`),
 * então pede ao backend os rótulos invertidos para que fiquem legíveis.
 */
function imageBody(image: string): ImagePayload {
  return { image, mirrored: true };
}

/** Nome do header de autenticação esperado pelo backend. */
export const API_KEY_HEADER = "X-API-Key";

const STORAGE_KEY = "facevision.apiKey";

// ── Chave de API (sessionStorage) ─────────────────────────────────────────────

/** Lê a chave salva na sessão, ou `null` se não houver (ou se o storage estiver bloqueado). */
export function getApiKey(): string | null {
  try {
    const value = sessionStorage.getItem(STORAGE_KEY);
    return value === null || value === "" ? null : value;
  } catch {
    return null;
  }
}

/** Salva a chave na sessão. Valor vazio (após `trim`) remove a chave. */
export function setApiKey(key: string): void {
  const value = key.trim();
  if (value === "") {
    clearApiKey();
    return;
  }
  try {
    sessionStorage.setItem(STORAGE_KEY, value);
  } catch {
    // Storage indisponível (ex.: modo privado restrito): a chave simplesmente não persiste.
  }
}

/** Remove a chave da sessão. */
export function clearApiKey(): void {
  try {
    sessionStorage.removeItem(STORAGE_KEY);
  } catch {
    // Nada a remover se o storage estiver indisponível.
  }
}

/** Indica se há uma chave configurada nesta sessão. */
export function hasApiKey(): boolean {
  return getApiKey() !== null;
}

// ── Erros ─────────────────────────────────────────────────────────────────────

/** Status usado quando a requisição nem chega a ser enviada (ex.: chave ausente). */
export const STATUS_NOT_SENT = 0;

/** Erro de uma chamada à API, com o status HTTP e uma mensagem pronta para a interface. */
export class ApiRequestError extends Error {
  readonly status: number;

  constructor(status: number, message: string) {
    super(message);
    this.name = "ApiRequestError";
    this.status = status;
  }
}

const MISSING_KEY_MESSAGE =
  "Configure a chave de API para listar, reconhecer, cadastrar ou remover rostos.";

/** Servidor no limite de imagens simultâneas (429): o quadro pode ser descartado. */
export function isBusyError(err: unknown): boolean {
  return err instanceof ApiRequestError && err.status === 429;
}

/** Falta de chave: recusada pelo servidor (401) ou nem enviada por não estar configurada. */
export function isAuthError(err: unknown): boolean {
  return err instanceof ApiRequestError && (err.status === 401 || err.status === STATUS_NOT_SENT);
}

/**
 * Mensagem a exibir para um erro, ou `null` quando ele deve ser ignorado: no modo contínuo
 * um 429 só descarta o quadro, sem piscar erro na tela.
 */
export function uiErrorMessage(err: unknown, fromInterval: boolean): string | null {
  if (fromInterval && isBusyError(err)) return null;
  return err instanceof Error ? err.message : "Erro desconhecido";
}

/** Monta a mensagem exibida para cada status relevante. */
function messageFor(status: number, detail: string | null): string {
  switch (status) {
    case 401:
      return "Chave de API ausente ou inválida. Configure a chave correta e tente novamente.";
    case 409:
      return (
        detail ?? "Nome já cadastrado. Remova o registro existente antes de cadastrar de novo."
      );
    case 413:
      // Mensagem fixa: atrás de um proxy o 413 pode chegar sem corpo.
      return "Imagem grande demais para enviar ao servidor. Tente com uma imagem menor.";
    case 429:
      return "Servidor ocupado processando outras imagens. Tente de novo em instantes.";
    case 503:
      return "Rotas protegidas desativadas no servidor: FACEVISION_API_KEY não está configurada no backend.";
    default:
      return detail ?? `HTTP ${String(status)}`;
  }
}

/**
 * Junta os `msg` da lista que o FastAPI devolve em erros de validação (422 do
 * Pydantic, ex.: nome inválido no cadastro). Itens fora do formato são ignorados.
 */
function validationMessages(detail: unknown[]): string | null {
  const msgs = detail.flatMap((item) =>
    typeof item === "object" && item !== null && "msg" in item && typeof item.msg === "string"
      ? [item.msg]
      : [],
  );
  return msgs.length > 0 ? msgs.join(" ") : null;
}

/** Extrai `detail` (string ou lista de validação) do corpo de erro, sem confiar no formato. */
async function readDetail(res: Response): Promise<string | null> {
  try {
    const body: unknown = await res.json();
    if (typeof body === "object" && body !== null && "detail" in body) {
      const { detail } = body;
      if (Array.isArray(detail)) return validationMessages(detail);
      return typeof detail === "string" && detail !== "" ? detail : null;
    }
  } catch {
    // Corpo vazio ou não-JSON: fica só o status.
  }
  return null;
}

// ── Requisição ────────────────────────────────────────────────────────────────

type Method = "GET" | "POST" | "DELETE";

interface RequestOptions {
  body?: unknown;
  /** Rota protegida: exige chave e envia `X-API-Key`. */
  auth?: boolean;
}

async function request<T>(method: Method, path: string, options: RequestOptions = {}): Promise<T> {
  const headers = new Headers();

  if (options.auth === true) {
    const key = getApiKey();
    if (key === null) {
      throw new ApiRequestError(STATUS_NOT_SENT, MISSING_KEY_MESSAGE);
    }
    headers.set(API_KEY_HEADER, key);
  }

  const init: RequestInit = { method, headers };
  if (options.body !== undefined) {
    headers.set("Content-Type", "application/json");
    init.body = JSON.stringify(options.body);
  }

  const res = await fetch(`${BASE_URL}${path}`, init);

  if (!res.ok) {
    if (options.auth === true && res.status === 401) {
      // Chave recusada pelo servidor: descarta para a pessoa informar outra.
      clearApiKey();
    }
    throw new ApiRequestError(res.status, messageFor(res.status, await readDetail(res)));
  }

  return res.json() as Promise<T>;
}

// ── API pública ───────────────────────────────────────────────────────────────

export const api = {
  /** Verifica se o servidor está ativo. */
  health: (): Promise<HealthResponse> => request<HealthResponse>("GET", "/health"),

  // Detection
  /** Detecta rostos na imagem e retorna bounding boxes anotados. */
  detectFaces: (image: string): Promise<DetectionResult> =>
    request<DetectionResult>("POST", "/api/detection/detect", { body: imageBody(image) }),

  // Recognition
  /** Registra um novo rosto associado a um nome (exige chave de API). */
  registerFace: (image: string, name: string): Promise<RegisterResult> =>
    request<RegisterResult>("POST", "/api/recognition/register", {
      body: { image, name },
      auth: true,
    }),

  /** Reconhece rostos na imagem comparando com o banco (exige chave de API). */
  recognizeFaces: (image: string, tolerance = 0.6): Promise<RecognizeResult> =>
    request<RecognizeResult>("POST", "/api/recognition/recognize", {
      body: { ...imageBody(image), tolerance } satisfies RecognizePayload,
      auth: true,
    }),

  /** Lista todos os rostos registrados (exige chave de API). */
  listRegistered: (): Promise<RegisteredList> =>
    request<RegisteredList>("GET", "/api/recognition/registered", { auth: true }),

  /** Remove um rosto registrado pelo nome (exige chave de API). */
  deleteRegistered: (name: string): Promise<DeleteResult> =>
    request<DeleteResult>("DELETE", `/api/recognition/registered/${encodeURIComponent(name)}`, {
      auth: true,
    }),

  // Tracking
  /** Detecta 68 landmarks faciais e estima pose da cabeça. */
  getLandmarks: (image: string): Promise<TrackingResult> =>
    request<TrackingResult>("POST", "/api/tracking/landmarks", { body: imageBody(image) }),

  // Expressions
  /** Analisa expressões faciais e classifica em 7 categorias. */
  analyzeExpressions: (image: string): Promise<ExpressionsResponse> =>
    request<ExpressionsResponse>("POST", "/api/expressions/analyze", {
      body: imageBody(image),
    }),
} as const;
