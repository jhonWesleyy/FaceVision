import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import {
  API_KEY_HEADER,
  ApiRequestError,
  api,
  clearApiKey,
  getApiKey,
  hasApiKey,
  isAuthError,
  isBusyError,
  setApiKey,
  STATUS_NOT_SENT,
  uiErrorMessage,
} from "@/services/api";

type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue };

/** Chave fictícia: nunca usar uma chave real nos testes. */
const CHAVE_TESTE = "chave-de-teste";

function mockFetch(data: JsonValue, status = 200): ReturnType<typeof vi.fn> {
  const fn = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: (): Promise<JsonValue> => Promise.resolve(data),
  });
  globalThis.fetch = fn;
  return fn;
}

function mockFetchError(detail: string | null, status: number): ReturnType<typeof vi.fn> {
  return mockFetch(detail === null ? {} : { detail }, status);
}

/** Retorna [url, init] da n-ésima chamada ao fetch. */
function fetchCall(n = 0): [string, RequestInit] {
  const fn = globalThis.fetch as ReturnType<typeof vi.fn>;
  return fn.mock.calls[n] as [string, RequestInit];
}

function headersOf(init: RequestInit): Headers {
  return new Headers(init.headers);
}

beforeEach(() => {
  sessionStorage.clear();
  localStorage.clear();
});

afterEach(() => {
  sessionStorage.clear();
});

// ── Armazenamento da chave ──────────────────────────────────────────────────

describe("chave de API", () => {
  it("começa sem chave", () => {
    expect(getApiKey()).toBeNull();
    expect(hasApiKey()).toBe(false);
  });

  it("guarda apenas em sessionStorage, nunca em localStorage", () => {
    setApiKey(CHAVE_TESTE);
    expect(getApiKey()).toBe(CHAVE_TESTE);
    expect(hasApiKey()).toBe(true);
    expect(Object.values(sessionStorage)).toContain(CHAVE_TESTE);
    expect(Object.values(localStorage)).not.toContain(CHAVE_TESTE);
  });

  it("ignora espaços nas pontas e trata vazio como ausência", () => {
    setApiKey(`  ${CHAVE_TESTE}  `);
    expect(getApiKey()).toBe(CHAVE_TESTE);
    setApiKey("   ");
    expect(hasApiKey()).toBe(false);
  });

  it("clearApiKey remove a chave", () => {
    setApiKey(CHAVE_TESTE);
    clearApiKey();
    expect(hasApiKey()).toBe(false);
  });
});

// ── Rotas abertas: sem header ───────────────────────────────────────────────

describe("rotas sem autenticação", () => {
  beforeEach(() => {
    setApiKey(CHAVE_TESTE);
  });

  const casos: [string, () => Promise<unknown>, JsonValue][] = [
    ["health", () => api.health(), { status: "ok", version: "1.0.0" }],
    [
      "detectFaces",
      () => api.detectFaces("img"),
      { faces: [], face_count: 0, processing_time_ms: 1, annotated_image: "" },
    ],
    [
      "getLandmarks",
      () => api.getLandmarks("img"),
      { landmarks_available: false, landmarks_status: null, faces: [], annotated_image: "" },
    ],
    [
      "analyzeExpressions",
      () => api.analyzeExpressions("img"),
      { faces: [], annotated_image: "", method_used: "heuristic" },
    ],
  ];

  it.each(casos)("%s não envia X-API-Key mesmo com chave configurada", async (_n, call, data) => {
    mockFetch(data);
    await call();
    const [url, init] = fetchCall();
    expect(headersOf(init).has(API_KEY_HEADER)).toBe(false);
    expect(url).not.toContain(CHAVE_TESTE);
  });

  it.each(casos)("%s usa URL relativa por padrão", async (_n, call, data) => {
    mockFetch(data);
    await call();
    expect(fetchCall()[0]).toMatch(/^\/(api|health)/);
  });
});

describe("api.health", () => {
  it("chama GET /health", async () => {
    mockFetch({ status: "ok", version: "1.0.0" });
    const result = await api.health();
    expect(result.status).toBe("ok");
    expect(fetchCall()[0]).toBe("/health");
    expect(fetchCall()[1].method).toBe("GET");
  });
});

describe("api.detectFaces", () => {
  it("chama POST /api/detection/detect", async () => {
    mockFetch({ faces: [], face_count: 0, processing_time_ms: 12, annotated_image: "abc" });
    const result = await api.detectFaces("base64img");
    expect(result.face_count).toBe(0);
    expect(fetchCall()[0]).toBe("/api/detection/detect");
    expect(fetchCall()[1].method).toBe("POST");
  });

  it("lança erro com o detail do backend quando resposta não é ok", async () => {
    mockFetchError("Imagem inválida", 400);
    await expect(api.detectFaces("invalido")).rejects.toThrow("Imagem inválida");
  });

  it("usa HTTP <status> quando não há detail", async () => {
    mockFetchError(null, 500);
    await expect(api.detectFaces("x")).rejects.toThrow("HTTP 500");
  });

  it("usa HTTP <status> quando o corpo não é JSON", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 502,
      json: (): Promise<never> => Promise.reject(new SyntaxError("não é JSON")),
    });
    await expect(api.detectFaces("x")).rejects.toThrow("HTTP 502");
  });
});

// ── Leitura biométrica protegida ────────────────────────────────────────────

describe("leitura biométrica exige chave", () => {
  const casos: [string, () => Promise<unknown>, JsonValue][] = [
    ["listRegistered", () => api.listRegistered(), { names: [], total: 0 }],
    [
      "recognizeFaces",
      () => api.recognizeFaces("img"),
      { recognized: [], unknown_count: 0, annotated_image: "" },
    ],
  ];

  it.each(casos)("%s envia X-API-Key só no header", async (_n, call, data) => {
    setApiKey(CHAVE_TESTE);
    mockFetch(data);
    await call();
    const [url, init] = fetchCall();
    expect(headersOf(init).get(API_KEY_HEADER)).toBe(CHAVE_TESTE);
    expect(url).not.toContain(CHAVE_TESTE);
  });

  it.each(casos)("%s sem chave: recusa sem chamar o backend", async (_n, call) => {
    const fn = vi.fn();
    globalThis.fetch = fn;
    const promise = call();
    await expect(promise).rejects.toMatchObject({ status: STATUS_NOT_SENT });
    await expect(promise).rejects.toThrow(/Configure a chave de API/);
    expect(fn).not.toHaveBeenCalled();
  });

  it.each(casos)("%s com 401: apaga a chave salva", async (_n, call) => {
    setApiKey(CHAVE_TESTE);
    mockFetchError("Chave de API ausente ou inválida.", 401);
    await expect(call()).rejects.toMatchObject({ status: 401 });
    expect(hasApiKey()).toBe(false);
  });
});

// ── 413: corpo grande demais ────────────────────────────────────────────────

describe("imagem grande demais (413)", () => {
  it("mensagem clara mesmo quando o proxy devolve o 413 sem corpo", async () => {
    mockFetchError(null, 413);
    const err: unknown = await api.detectFaces("img").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiRequestError);
    expect((err as ApiRequestError).status).toBe(413);
    expect((err as Error).message).toMatch(/Imagem grande demais/);
    expect(uiErrorMessage(err, true)).toMatch(/Imagem grande demais/);
  });
});

// ── 429 e classificação de erros ────────────────────────────────────────────

describe("servidor ocupado (429)", () => {
  it("mensagem clara e isBusyError", async () => {
    mockFetchError("Servidor ocupado processando outras imagens.", 429);
    const err: unknown = await api.detectFaces("img").catch((e: unknown) => e);
    expect(err).toBeInstanceOf(ApiRequestError);
    expect((err as Error).message).toMatch(/Servidor ocupado/);
    expect(isBusyError(err)).toBe(true);
    expect(isAuthError(err)).toBe(false);
  });

  it("uiErrorMessage descarta o 429 só no modo contínuo", () => {
    const busy = new ApiRequestError(429, "Servidor ocupado.");
    expect(uiErrorMessage(busy, true)).toBeNull();
    expect(uiErrorMessage(busy, false)).toBe("Servidor ocupado.");
    expect(uiErrorMessage(new ApiRequestError(500, "falhou"), true)).toBe("falhou");
    expect(uiErrorMessage("x", false)).toBe("Erro desconhecido");
  });

  it("isAuthError cobre 401 e chave não enviada", () => {
    expect(isAuthError(new ApiRequestError(401, "x"))).toBe(true);
    expect(isAuthError(new ApiRequestError(STATUS_NOT_SENT, "x"))).toBe(true);
    expect(isAuthError(new ApiRequestError(503, "x"))).toBe(false);
    expect(isAuthError(new Error("x"))).toBe(false);
  });
});

describe("api.recognizeFaces", () => {
  beforeEach(() => {
    setApiKey(CHAVE_TESTE);
  });

  it("envia tolerância padrão 0.6", async () => {
    mockFetch({ recognized: [], unknown_count: 0, annotated_image: "" });
    await api.recognizeFaces("img");
    const body = JSON.parse(fetchCall()[1].body as string) as { tolerance: number };
    expect(body.tolerance).toBe(0.6);
  });

  it("aceita tolerância customizada", async () => {
    mockFetch({ recognized: [], unknown_count: 0, annotated_image: "" });
    await api.recognizeFaces("img", 0.4);
    const body = JSON.parse(fetchCall()[1].body as string) as { tolerance: number };
    expect(body.tolerance).toBe(0.4);
  });
});

describe("api.listRegistered", () => {
  beforeEach(() => {
    setApiKey(CHAVE_TESTE);
  });

  it("chama GET /api/recognition/registered", async () => {
    mockFetch({ names: ["João", "Maria"], total: 2 });
    const result = await api.listRegistered();
    expect(result.names).toHaveLength(2);
    expect(fetchCall()[0]).toBe("/api/recognition/registered");
  });
});

describe("api.getLandmarks", () => {
  it("chama POST /api/tracking/landmarks", async () => {
    mockFetch({
      landmarks_available: false,
      landmarks_status: null,
      faces: [],
      annotated_image: "",
    });
    const result = await api.getLandmarks("img");
    expect(result.faces).toEqual([]);
  });
});

describe("api.analyzeExpressions", () => {
  it("chama POST /api/expressions/analyze", async () => {
    mockFetch({ faces: [], annotated_image: "", method_used: "heuristic" });
    const result = await api.analyzeExpressions("img");
    expect(result.method_used).toBe("heuristic");
  });
});

// ── Escrita protegida ───────────────────────────────────────────────────────

describe("api.registerFace", () => {
  it("envia image e name no body e X-API-Key no header", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetch({ success: true, message: "ok", name: "João" });
    await api.registerFace("base64img", "João");
    const [url, init] = fetchCall();
    expect(url).toBe("/api/recognition/register");
    expect(init.method).toBe("POST");
    expect(headersOf(init).get(API_KEY_HEADER)).toBe(CHAVE_TESTE);
    expect(url).not.toContain(CHAVE_TESTE);
    const body = JSON.parse(init.body as string) as { image: string; name: string };
    expect(body).toEqual({ image: "base64img", name: "João" });
  });

  it("sem chave configurada, rejeita sem chamar o fetch", async () => {
    const fn = mockFetch({});
    const promise = api.registerFace("img", "X");
    await expect(promise).rejects.toBeInstanceOf(ApiRequestError);
    await expect(promise).rejects.toThrow(/Configure a chave de API/);
    expect(fn).not.toHaveBeenCalled();
  });

  it("401: mensagem clara e apaga a chave salva", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError("Chave de API ausente ou inválida.", 401);
    const promise = api.registerFace("img", "X");
    await expect(promise).rejects.toThrow(/Chave de API ausente ou inválida/);
    await expect(promise).rejects.toMatchObject({ status: 401 });
    expect(hasApiKey()).toBe(false);
  });

  it("409: mostra o detail do backend sobre nome duplicado", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError("'João' já está cadastrado.", 409);
    await expect(api.registerFace("img", "João")).rejects.toThrow("'João' já está cadastrado.");
    expect(hasApiKey()).toBe(true);
  });

  it("409 sem detail: usa mensagem padrão", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError(null, 409);
    await expect(api.registerFace("img", "João")).rejects.toThrow(/já cadastrado/);
  });

  it("503: explica que a escrita está desativada no servidor", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError(
      "Rotas protegidas desativadas: FACEVISION_API_KEY não configurada no servidor.",
      503,
    );
    const promise = api.registerFace("img", "X");
    await expect(promise).rejects.toThrow(/Rotas protegidas desativadas no servidor/);
    await expect(promise).rejects.toMatchObject({ status: 503 });
    expect(hasApiKey()).toBe(true);
  });

  it("422: repassa o detail (ex.: sem rosto)", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError("Nenhum rosto detectado na imagem.", 422);
    await expect(api.registerFace("semrosto", "X")).rejects.toThrow("Nenhum rosto detectado");
  });

  it("422 de validação (detail em lista): mostra as mensagens do backend", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetch(
      {
        detail: [
          { type: "nome_barra", loc: ["body", "name"], msg: "O nome não pode conter '/'." },
          { loc: ["body"], semMsg: true },
        ],
      },
      422,
    );
    const promise = api.registerFace("img", "a/b");
    await expect(promise).rejects.toThrow("O nome não pode conter '/'.");
    await expect(promise).rejects.toMatchObject({ status: 422 });
  });

  it("422 com lista sem msg: cai no status", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetch({ detail: [{ loc: ["body"] }] }, 422);
    await expect(api.registerFace("img", "X")).rejects.toThrow("HTTP 422");
  });
});

describe("api.deleteRegistered", () => {
  it("chama DELETE com nome URL-encoded e X-API-Key", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetch({ success: true, message: "removido" });
    await api.deleteRegistered("João");
    const [url, init] = fetchCall();
    expect(url).toBe("/api/recognition/registered/Jo%C3%A3o");
    expect(init.method).toBe("DELETE");
    expect(headersOf(init).get(API_KEY_HEADER)).toBe(CHAVE_TESTE);
  });

  it("sem chave configurada, rejeita sem chamar o fetch", async () => {
    const fn = mockFetch({});
    await expect(api.deleteRegistered("X")).rejects.toThrow(/Configure a chave de API/);
    expect(fn).not.toHaveBeenCalled();
  });

  it("lança erro para 404", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError("'Ninguem' não encontrado.", 404);
    await expect(api.deleteRegistered("Ninguem")).rejects.toThrow("não encontrado");
  });

  it("401 apaga a chave salva", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError("Chave de API ausente ou inválida.", 401);
    await expect(api.deleteRegistered("X")).rejects.toMatchObject({ status: 401 });
    expect(hasApiKey()).toBe(false);
  });
});

describe("rótulos para a imagem espelhada", () => {
  beforeEach(() => {
    setApiKey(CHAVE_TESTE);
  });

  // A interface exibe a imagem anotada com scaleX(-1): o backend precisa inverter os rótulos.
  const casos: [string, () => Promise<unknown>][] = [
    ["detectFaces", () => api.detectFaces("img")],
    ["recognizeFaces", () => api.recognizeFaces("img")],
    ["getLandmarks", () => api.getLandmarks("img")],
    ["analyzeExpressions", () => api.analyzeExpressions("img")],
  ];

  it.each(casos)("%s envia mirrored: true junto com a imagem", async (_n, call) => {
    mockFetch({});
    await call();
    const body = JSON.parse(fetchCall()[1].body as string) as { image: string; mirrored: boolean };
    expect(body.image).toBe("img");
    expect(body.mirrored).toBe(true);
  });
});
