import { act, renderHook } from "@testing-library/react";
import { describe, expect, it, vi } from "vitest";
import { useAnalysis } from "@/hooks/useAnalysis";
import { ApiRequestError } from "@/services/api";

/** Promessa controlada pelo teste. */
function deferred<T>(): {
  promise: Promise<T>;
  resolve: (value: T) => void;
  reject: (err: unknown) => void;
} {
  let resolve!: (value: T) => void;
  let reject!: (err: unknown) => void;
  const promise = new Promise<T>((res, rej) => {
    resolve = res;
    reject = rej;
  });
  return { promise, resolve, reject };
}

describe("useAnalysis", () => {
  it("um quadro por vez: não dispara outra requisição com a anterior pendente", async () => {
    const { result } = renderHook(() => useAnalysis<string>());
    const first = deferred<string>();
    const second = vi.fn(() => Promise.resolve("segunda"));

    let firstRun: Promise<void> = Promise.resolve();
    act(() => {
      firstRun = result.current.run(() => first.promise);
    });
    await act(async () => {
      await result.current.run(second);
    });

    expect(second).not.toHaveBeenCalled();
    expect(result.current.loading).toBe(true);

    await act(async () => {
      first.resolve("primeira");
      await firstRun;
    });
    expect(result.current.result).toBe("primeira");
    expect(result.current.loading).toBe(false);

    // Liberada a vaga, a próxima requisição roda.
    await act(async () => {
      await result.current.run(second);
    });
    expect(second).toHaveBeenCalledTimes(1);
    expect(result.current.result).toBe("segunda");
  });

  it("resposta obsoleta não sobrescreve a mais nova", async () => {
    const { result } = renderHook(() => useAnalysis<string>());
    const old = deferred<string>();

    let oldRun: Promise<void> = Promise.resolve();
    act(() => {
      oldRun = result.current.run(() => old.promise);
    });
    act(() => {
      result.current.cancel();
    });
    await act(async () => {
      await result.current.run(() => Promise.resolve("nova"));
    });
    expect(result.current.result).toBe("nova");

    await act(async () => {
      old.resolve("velha");
      await oldRun;
    });
    expect(result.current.result).toBe("nova");
    expect(result.current.loading).toBe(false);
  });

  it("cancel libera o loading e o erro de uma resposta cancelada é ignorado", async () => {
    const { result } = renderHook(() => useAnalysis<string>());
    const pending = deferred<string>();
    const onError = vi.fn();

    let run: Promise<void> = Promise.resolve();
    act(() => {
      run = result.current.run(() => pending.promise, { onError });
    });
    expect(result.current.loading).toBe(true);

    act(() => {
      result.current.cancel();
    });
    expect(result.current.loading).toBe(false);

    await act(async () => {
      pending.reject(new ApiRequestError(500, "falhou"));
      await run;
    });
    expect(result.current.error).toBeNull();
    expect(onError).not.toHaveBeenCalled();
  });

  it("reset descarta a pendente e limpa o resultado", async () => {
    const { result } = renderHook(() => useAnalysis<string>());
    await act(async () => {
      await result.current.run(() => Promise.resolve("antiga"));
    });
    const pending = deferred<string>();
    let run: Promise<void> = Promise.resolve();
    act(() => {
      run = result.current.run(() => pending.promise);
    });
    act(() => {
      result.current.reset();
    });
    await act(async () => {
      pending.resolve("tardia");
      await run;
    });
    expect(result.current.result).toBeNull();
    expect(result.current.loading).toBe(false);
  });

  it("desmonte: resposta que chega depois é ignorada", async () => {
    const { result, unmount } = renderHook(() => useAnalysis<string>());
    const pending = deferred<string>();
    const onError = vi.fn();

    let run: Promise<void> = Promise.resolve();
    act(() => {
      run = result.current.run(() => pending.promise, { onError });
    });
    unmount();

    pending.reject(new ApiRequestError(500, "falhou"));
    await run;
    expect(onError).not.toHaveBeenCalled();
  });

  it("429 do intervalo é silencioso; no clique manual mostra a mensagem", async () => {
    const { result } = renderHook(() => useAnalysis<string>());
    const busy = (): Promise<string> =>
      Promise.reject(new ApiRequestError(429, "Servidor ocupado."));

    await act(async () => {
      await result.current.run(busy, { fromInterval: true });
    });
    expect(result.current.error).toBeNull();

    await act(async () => {
      await result.current.run(busy);
    });
    expect(result.current.error).toBe("Servidor ocupado.");
  });

  it("sem quadro (request devolve null) nada muda e não ocupa a vaga", async () => {
    const { result } = renderHook(() => useAnalysis<string>());
    await act(async () => {
      await result.current.run(() => null);
    });
    expect(result.current.loading).toBe(false);

    await act(async () => {
      await result.current.run(() => Promise.resolve("ok"));
    });
    expect(result.current.result).toBe("ok");
  });
});
