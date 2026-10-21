import { beforeEach, describe, expect, it, vi } from "vitest";
import { api } from "@/services/api";

type JsonValue = string | number | boolean | null | JsonValue[] | { [key: string]: JsonValue };

function mockFetch(data: JsonValue, status = 200): void {
  global.fetch = vi.fn().mockResolvedValue({
    ok: status >= 200 && status < 300,
    status,
    json: async (): Promise<JsonValue> => data,
  });
}

function mockFetchError(detail = "Erro", status = 400): void {
  global.fetch = vi.fn().mockResolvedValue({
    ok: false,
    status,
    json: async (): Promise<{ detail: string }> => ({ detail }),
  });
}

describe("api.health", () => {
  it("chama GET /health", async () => {
    mockFetch({ status: "ok", version: "1.0.0" });
    const result = await api.health();
    expect(result.status).toBe("ok");
    expect(fetch).toHaveBeenCalledWith(expect.stringContaining("/health") as string);
  });
});

describe("api.detectFaces", () => {
  it("chama POST /api/detection/detect", async () => {
    mockFetch({ faces: [], face_count: 0, processing_time_ms: 12, annotated_image: "abc" });
    const result = await api.detectFaces("base64img");
    expect(result.face_count).toBe(0);
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining("/api/detection/detect") as string,
      expect.objectContaining({ method: "POST" }) as object,
    );
  });

  it("lança erro quando resposta não é ok", async () => {
    mockFetchError("Imagem inválida", 400);
    await expect(api.detectFaces("invalido")).rejects.toThrow("Imagem inválida");
  });
});

describe("api.registerFace", () => {
  it("envia image e name no body", async () => {
    mockFetch({ success: true, message: "ok", name: "João" });
    await api.registerFace("base64img", "João");
    const call = (fetch as ReturnType<typeof vi.fn>).mock.calls[0] as [string, RequestInit];
    const body = JSON.parse(call[1].body as string) as { image: string; name: string };
    expect(body.image).toBe("base64img");
    expect(body.name).toBe("João");
  });

  it("lança erro para imagem sem rosto", async () => {
    mockFetchError("Nenhum rosto detectado", 422);
    await expect(api.registerFace("semrosto", "X")).rejects.toThrow();
  });
});

describe("api.recognizeFaces", () => {
  it("envia tolerância padrão 0.6", async () => {
    mockFetch({ recognized: [], unknown_count: 0, annotated_image: "" });
    await api.recognizeFaces("img");
    const call = (fetch as ReturnType<typeof vi.fn>).mock.calls[0] as [string, RequestInit];
    const body = JSON.parse(call[1].body as string) as { tolerance: number };
    expect(body.tolerance).toBe(0.6);
  });

  it("aceita tolerância customizada", async () => {
    mockFetch({ recognized: [], unknown_count: 0, annotated_image: "" });
    await api.recognizeFaces("img", 0.4);
    const call = (fetch as ReturnType<typeof vi.fn>).mock.calls[0] as [string, RequestInit];
    const body = JSON.parse(call[1].body as string) as { tolerance: number };
    expect(body.tolerance).toBe(0.4);
  });
});

describe("api.listRegistered", () => {
  beforeEach(() => {
    mockFetch({ names: ["João", "Maria"], total: 2 });
  });

  it("chama GET /api/recognition/registered", async () => {
    const result = await api.listRegistered();
    expect(result.names).toHaveLength(2);
  });
});

describe("api.deleteRegistered", () => {
  it("chama DELETE com nome URL-encoded", async () => {
    mockFetch({ success: true, message: "removido" });
    await api.deleteRegistered("João");
    expect(fetch).toHaveBeenCalledWith(
      expect.stringContaining("Jo%C3%A3o") as string,
      expect.objectContaining({ method: "DELETE" }) as object,
    );
  });

  it("lança erro para 404", async () => {
    mockFetchError("não encontrado", 404);
    await expect(api.deleteRegistered("Ninguem")).rejects.toThrow();
  });
});

describe("api.getLandmarks", () => {
  it("chama POST /api/tracking/landmarks", async () => {
    mockFetch({ landmarks_available: false, faces: [], annotated_image: "" });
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
