/**
 * Estado de uma análise de imagem (clique manual ou modo contínuo) com proteção contra
 * chamadas acumuladas e respostas obsoletas.
 *
 * - Um quadro por vez: enquanto uma requisição está pendente, `run` não dispara outra (o
 *   tick do intervalo é simplesmente pulado, sem capturar o quadro).
 * - Geração: `cancel()` (parar a câmera, desligar o modo contínuo) e o desmonte avançam a
 *   geração. Uma resposta de geração anterior é descartada: não sobrescreve o resultado,
 *   não mexe em `loading` nem em `error`.
 * - Erros passam por `uiErrorMessage`: no modo contínuo o 429 descarta o quadro em
 *   silêncio (comportamento da Sessão 2B).
 */

import { useCallback, useEffect, useRef, useState } from "react";
import { uiErrorMessage } from "@/services/api";

export interface RunOptions {
  /** Chamada feita pelo intervalo do modo contínuo (429 fica silencioso). */
  fromInterval?: boolean;
  /** Chamado com o erro de uma resposta ainda válida (ex.: reagir a 401). */
  onError?: (err: unknown) => void;
}

export interface UseAnalysisReturn<T> {
  result: T | null;
  loading: boolean;
  error: string | null;
  /**
   * Executa `request` se não houver outra pendente. `request` devolve `null` quando não há o
   * que enviar (ex.: câmera sem quadro); nesse caso nada muda.
   */
  run: (request: () => Promise<T> | null, options?: RunOptions) => Promise<void>;
  /** Descarta a requisição pendente (se houver) e libera o `loading`. */
  cancel: () => void;
  /** `cancel()` e limpa resultado e erro (ex.: ao parar a câmera). */
  reset: () => void;
}

export function useAnalysis<T>(): UseAnalysisReturn<T> {
  const [result, setResult] = useState<T | null>(null);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const generation = useRef(0);
  const pending = useRef(false);

  const run = useCallback(
    async (request: () => Promise<T> | null, options: RunOptions = {}): Promise<void> => {
      if (pending.current) return;

      const promise = request();
      if (promise === null) return;

      const gen = generation.current;
      pending.current = true;
      setLoading(true);
      setError(null);

      try {
        const data = await promise;
        if (gen === generation.current) setResult(data);
      } catch (err) {
        if (gen === generation.current) {
          const message = uiErrorMessage(err, options.fromInterval ?? false);
          if (message !== null) setError(message);
          options.onError?.(err);
        }
      } finally {
        // Requisição cancelada: o cancel() já liberou a vaga e o loading.
        if (gen === generation.current) {
          pending.current = false;
          setLoading(false);
        }
      }
    },
    [],
  );

  const cancel = useCallback((): void => {
    generation.current += 1;
    pending.current = false;
    setLoading(false);
  }, []);

  const reset = useCallback((): void => {
    cancel();
    setResult(null);
    setError(null);
  }, [cancel]);

  // Desmonte: nenhuma resposta pendente é aplicada depois disso.
  useEffect(() => {
    const gen = generation;
    return () => {
      gen.current += 1;
    };
  }, []);

  return { result, loading, error, run, cancel, reset };
}
