import { act, renderHook } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { useCamera } from "@/hooks/useCamera";

describe("useCamera", () => {
  beforeEach(() => {
    Object.defineProperty(globalThis.navigator, "mediaDevices", {
      writable: true,
      value: {
        getUserMedia: vi.fn().mockResolvedValue({
          getTracks: (): { stop: () => void }[] => [{ stop: vi.fn() }],
        }),
      },
    });
  });

  it("inicia inativo e sem erro", () => {
    const { result } = renderHook(() => useCamera());
    expect(result.current.active).toBe(false);
    expect(result.current.error).toBeNull();
  });

  it("expõe videoRef, canvasRef e funções necessárias", () => {
    const { result } = renderHook(() => useCamera());
    expect(result.current.videoRef).toBeDefined();
    expect(result.current.canvasRef).toBeDefined();
    expect(typeof result.current.start).toBe("function");
    expect(typeof result.current.stop).toBe("function");
    expect(typeof result.current.capture).toBe("function");
  });

  it("capture retorna null quando câmera está inativa", () => {
    const { result } = renderHook(() => useCamera());
    expect(result.current.capture()).toBeNull();
  });

  it("registra erro quando getUserMedia falha", async () => {
    Object.defineProperty(globalThis.navigator, "mediaDevices", {
      writable: true,
      value: {
        getUserMedia: vi.fn().mockRejectedValue(new Error("Permissão negada")),
      },
    });

    const { result } = renderHook(() => useCamera());

    await act(async () => {
      await result.current.start();
    });

    expect(result.current.error).toBe("Permissão negada");
    expect(result.current.active).toBe(false);
  });

  it("stop não lança erro quando câmera está inativa", () => {
    const { result } = renderHook(() => useCamera());
    expect(() => {
      result.current.stop();
    }).not.toThrow();
  });
});
