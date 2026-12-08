import { act, fireEvent, render, screen } from "@testing-library/react";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";
import { DetectionPage } from "@/pages/DetectionPage";
import { ExpressionsPage } from "@/pages/ExpressionsPage";
import { RecognitionPage } from "@/pages/RecognitionPage";
import { TrackingPage } from "@/pages/TrackingPage";
import { api, setApiKey } from "@/services/api";
import type {
  DetectionResult,
  ExpressionResult,
  ExpressionsResponse,
  RecognizeResult,
  TrackingResult,
} from "@/types/api";

// Câmera simulada: sempre ativa e com um quadro fictício (não é imagem real).
const camera = vi.hoisted(() => ({
  active: true,
  error: null,
  start: vi.fn(() => Promise.resolve()),
  stop: vi.fn(),
  capture: vi.fn(() => "data:image/jpeg;base64,QUFBQQ=="),
}));

vi.mock("@/hooks/useCamera", () => ({
  useCamera: () => ({ ...camera, videoRef: { current: null }, canvasRef: { current: null } }),
}));

/** Chave fictícia: nunca usar uma chave real nos testes. */
const CHAVE_TESTE = "chave-de-teste";

function deferred<T>(): { promise: Promise<T>; resolve: (value: T) => void } {
  let resolve!: (value: T) => void;
  const promise = new Promise<T>((res) => {
    resolve = res;
  });
  return { promise, resolve };
}

const BOX = { top: 10, right: 60, bottom: 60, left: 10 };

const detection = (confidence: number): DetectionResult => ({
  faces: [{ x: 10, y: 10, width: 50, height: 50, confidence }],
  face_count: 1,
  processing_time_ms: 5,
  annotated_image: "",
});

function panelText(): string {
  return document.querySelector(".result-panel")?.textContent ?? "";
}

beforeEach(() => {
  sessionStorage.clear();
  vi.restoreAllMocks();
  // FaceList (página de reconhecimento) lista os nomes ao montar.
  globalThis.fetch = vi.fn().mockResolvedValue({
    ok: true,
    status: 200,
    json: (): Promise<object> => Promise.resolve({ names: [], total: 0 }),
  });
});

afterEach(() => {
  vi.useRealTimers();
});

// ── Modo contínuo (Escopo C) ────────────────────────────────────────────────

describe("modo contínuo", () => {
  it("um quadro por vez: ticks com a requisição pendente não disparam outra", async () => {
    vi.useFakeTimers();
    const first = deferred<DetectionResult>();
    const detect = vi
      .spyOn(api, "detectFaces")
      .mockReturnValueOnce(first.promise)
      .mockResolvedValue(detection(0.7));

    render(<DetectionPage />);
    fireEvent.click(screen.getByRole("button", { name: /Modo Contínuo/ }));

    act(() => {
      vi.advanceTimersByTime(800);
    });
    expect(detect).toHaveBeenCalledTimes(1);

    act(() => {
      vi.advanceTimersByTime(800 * 3);
    });
    expect(detect).toHaveBeenCalledTimes(1);

    await act(async () => {
      first.resolve(detection(0.6));
      await first.promise;
    });
    // Assíncrono: o tick dispara a 2ª detecção, que resolve numa microtask; o `await act`
    // aplica o resultado dentro do act. `waitFor` não serve aqui porque os timers são falsos.
    await act(async () => {
      vi.advanceTimersByTime(800);
      await Promise.resolve();
    });
    expect(detect).toHaveBeenCalledTimes(2);
  });

  it("desligar o contínuo descarta a resposta pendente", async () => {
    vi.useFakeTimers();
    const pending = deferred<DetectionResult>();
    vi.spyOn(api, "detectFaces").mockReturnValueOnce(pending.promise);

    render(<DetectionPage />);
    fireEvent.click(screen.getByRole("button", { name: /Modo Contínuo/ }));
    act(() => {
      vi.advanceTimersByTime(800);
    });
    fireEvent.click(screen.getByRole("button", { name: /Pausar Auto/ }));

    await act(async () => {
      pending.resolve(detection(0.6));
      await pending.promise;
    });
    expect(screen.queryByText(/Rosto #1/)).not.toBeInTheDocument();
  });

  it("parar a câmera descarta a resposta pendente", async () => {
    const pending = deferred<DetectionResult>();
    vi.spyOn(api, "detectFaces").mockReturnValueOnce(pending.promise);

    render(<DetectionPage />);
    fireEvent.click(screen.getByRole("button", { name: /Capturar/ }));
    fireEvent.click(screen.getByRole("button", { name: /Parar/ }));

    await act(async () => {
      pending.resolve(detection(0.6));
      await pending.promise;
    });
    expect(camera.stop).toHaveBeenCalled();
    expect(screen.queryByText(/Rosto #1/)).not.toBeInTheDocument();
  });
});

// ── Rótulos dos indicadores (Escopo A) ──────────────────────────────────────

describe("rótulos dos indicadores", () => {
  it("detecção: 'Tamanho relativo' com decimal, sem 'confiança' nem '%'", async () => {
    vi.spyOn(api, "detectFaces").mockResolvedValue(detection(0.62));
    render(<DetectionPage />);
    fireEvent.click(screen.getByRole("button", { name: /Capturar/ }));

    expect(await screen.findByText("Tamanho relativo")).toBeInTheDocument();
    expect(screen.getByText("0,62")).toBeInTheDocument();
    expect(panelText()).not.toMatch(/confiança/i);
    expect(panelText()).not.toContain("%");
  });

  it("reconhecimento: 'Similaridade' com 2 casas, sem '%'", async () => {
    setApiKey(CHAVE_TESTE);
    const data: RecognizeResult = {
      recognized: [{ name: "Ana", confidence: 0.912, location: BOX }],
      unknown_count: 0,
      annotated_image: "",
    };
    vi.spyOn(api, "recognizeFaces").mockResolvedValue(data);
    render(<RecognitionPage />);
    fireEvent.click(screen.getByRole("button", { name: /Reconhecer/ }));

    expect(await screen.findByText("Similaridade")).toBeInTheDocument();
    expect(screen.getByText("0,91")).toBeInTheDocument();
    expect(panelText()).not.toMatch(/confiança/i);
    expect(panelText()).not.toContain("%");
  });

  const expression = (method: string): ExpressionResult => ({
    expression: "Feliz",
    scores: { Feliz: 0.5, Neutro: 0.3, Surpresa: 0.2 },
    confidence: 0.5,
    method,
    face_box: BOX,
  });

  it("expressões com heurística: só a dominante com selo, sem '%' nem barras", async () => {
    const data: ExpressionsResponse = {
      faces: [expression("heuristic")],
      annotated_image: "",
      method_used: "Heurística OpenCV (instale deepface para maior precisão)",
    };
    vi.spyOn(api, "analyzeExpressions").mockResolvedValue(data);
    render(<ExpressionsPage />);
    fireEvent.click(screen.getByRole("button", { name: /Analisar Expressão/ }));

    expect(await screen.findByText("estimativa aproximada")).toBeInTheDocument();
    expect(screen.getByText("Feliz")).toBeInTheDocument();
    expect(panelText()).not.toContain("%");
    expect(panelText()).not.toMatch(/confiança/i);
    expect(document.querySelector(".expression-bars")).toBeNull();
  });

  it("expressões com DeepFace: scores do modelo em decimal, com barras e sem '%'", async () => {
    const data: ExpressionsResponse = {
      faces: [expression("deepface")],
      annotated_image: "",
      method_used: "DeepFace (deep learning)",
    };
    vi.spyOn(api, "analyzeExpressions").mockResolvedValue(data);
    render(<ExpressionsPage />);
    fireEvent.click(screen.getByRole("button", { name: /Analisar Expressão/ }));

    expect(await screen.findByText("score do modelo: 0,50")).toBeInTheDocument();
    expect(document.querySelectorAll(".expr-bar-row")).toHaveLength(3);
    expect(panelText()).toContain("0,30");
    expect(panelText()).not.toContain("%");
    expect(panelText()).not.toMatch(/confiança/i);
  });

  it("landmarks indisponíveis: aviso com o motivo sem esconder o resultado do fallback", async () => {
    const data: TrackingResult = {
      landmarks_available: false,
      landmarks_status: "Modelo de landmarks ausente no servidor (rode `make models`).",
      faces: [{ landmarks: [], head_pose: null, box: BOX }],
      annotated_image: "",
    };
    vi.spyOn(api, "getLandmarks").mockResolvedValue(data);
    render(<TrackingPage />);
    fireEvent.click(screen.getByRole("button", { name: /Capturar Landmarks/ }));

    expect(await screen.findByRole("note")).toHaveTextContent(/Modelo de landmarks ausente/);
    expect(screen.getByText("Rosto #1")).toBeInTheDocument();
  });

  it("landmarks disponíveis: sem aviso", async () => {
    const data: TrackingResult = {
      landmarks_available: true,
      landmarks_status: null,
      faces: [],
      annotated_image: "",
    };
    vi.spyOn(api, "getLandmarks").mockResolvedValue(data);
    render(<TrackingPage />);
    fireEvent.click(screen.getByRole("button", { name: /Capturar Landmarks/ }));

    expect(await screen.findByText(/Nenhum rosto detectado/)).toBeInTheDocument();
    expect(screen.queryByRole("note")).toBeNull();
  });
});
