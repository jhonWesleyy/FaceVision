import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { CameraFeed } from "@/components/CameraFeed";
import { FaceList } from "@/components/FaceList";
import { RegisterModal } from "@/components/RegisterModal";
import { ResultPanel } from "@/components/ResultPanel";

// ── ResultPanel ──────────────────────────────────────────────────────────────

describe("ResultPanel", () => {
  it("renderiza o título", () => {
    render(<ResultPanel title="Detecção" />);
    expect(screen.getByText("Detecção")).toBeTruthy();
  });

  it("mostra mensagem de erro", () => {
    render(<ResultPanel title="X" error="Algo deu errado" />);
    expect(screen.getByText(/Algo deu errado/)).toBeTruthy();
  });

  it("renderiza children quando não está carregando", () => {
    render(
      <ResultPanel title="X" loading={false}>
        <span>Conteúdo visível</span>
      </ResultPanel>,
    );
    expect(screen.getByText("Conteúdo visível")).toBeTruthy();
  });

  it("renderiza stats corretamente", () => {
    render(<ResultPanel title="X" stats={[{ label: "Rostos", value: 3 }]} />);
    expect(screen.getByText("Rostos")).toBeTruthy();
    expect(screen.getByText("3")).toBeTruthy();
  });

  it("mostra indicador de loading", () => {
    const { container } = render(<ResultPanel title="X" loading={true} />);
    expect(container.querySelector(".pulse-dot")).toBeTruthy();
  });
});

// ── CameraFeed ───────────────────────────────────────────────────────────────

describe("CameraFeed", () => {
  const baseProps = {
    videoRef: { current: null } as React.RefObject<HTMLVideoElement>,
    canvasRef: { current: null } as React.RefObject<HTMLCanvasElement>,
    active: false,
    error: null,
    onStart: vi.fn(),
    onStop: vi.fn(),
  };

  it("mostra placeholder quando inativo", () => {
    render(<CameraFeed {...baseProps} />);
    expect(screen.getByText("Câmera inativa")).toBeTruthy();
  });

  it("mostra botão Iniciar Câmera quando inativo", () => {
    render(<CameraFeed {...baseProps} />);
    expect(screen.getByText(/Iniciar Câmera/i)).toBeTruthy();
  });

  it("mostra botão Parar quando ativo", () => {
    render(<CameraFeed {...baseProps} active={true} />);
    expect(screen.getByText(/Parar/i)).toBeTruthy();
  });

  it("chama onStart ao clicar em Iniciar", () => {
    const onStart = vi.fn();
    render(<CameraFeed {...baseProps} onStart={onStart} />);
    fireEvent.click(screen.getByText(/Iniciar Câmera/i));
    expect(onStart).toHaveBeenCalledTimes(1);
  });

  it("chama onStop ao clicar em Parar", () => {
    const onStop = vi.fn();
    render(<CameraFeed {...baseProps} active={true} onStop={onStop} />);
    fireEvent.click(screen.getByText(/Parar/i));
    expect(onStop).toHaveBeenCalledTimes(1);
  });

  it("mostra mensagem de erro", () => {
    render(<CameraFeed {...baseProps} error="Sem permissão" />);
    expect(screen.getByText("Sem permissão")).toBeTruthy();
  });
});

// ── RegisterModal ────────────────────────────────────────────────────────────

describe("RegisterModal", () => {
  const baseProps = {
    onClose: vi.fn(),
    onSuccess: vi.fn(),
    capturedImage: null,
  };

  it("renderiza título", () => {
    render(<RegisterModal {...baseProps} />);
    expect(screen.getByText("Registrar Rosto")).toBeTruthy();
  });

  it("chama onClose ao clicar em Cancelar", () => {
    const onClose = vi.fn();
    render(<RegisterModal {...baseProps} onClose={onClose} />);
    fireEvent.click(screen.getByText("Cancelar"));
    expect(onClose).toHaveBeenCalledTimes(1);
  });

  it("mostra erro ao registrar sem nome", async () => {
    render(<RegisterModal {...baseProps} />);
    fireEvent.click(screen.getByText("Registrar"));
    expect(await screen.findByText(/Informe um nome/i)).toBeTruthy();
  });

  it("mostra preview quando capturedImage é fornecida", () => {
    render(<RegisterModal {...baseProps} capturedImage="data:image/jpeg;base64,abc" />);
    expect(document.querySelector(".modal-preview")).toBeTruthy();
  });
});

// ── FaceList ─────────────────────────────────────────────────────────────────

describe("FaceList", () => {
  beforeEach(() => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async (): Promise<{ names: string[]; total: number }> => ({ names: [], total: 0 }),
    });
  });

  it("renderiza título da lista", async () => {
    render(<FaceList refreshTrigger={0} />);
    expect(await screen.findByText("Rostos Registrados")).toBeTruthy();
  });

  it("mostra mensagem de lista vazia", async () => {
    render(<FaceList refreshTrigger={0} />);
    expect(await screen.findByText(/Nenhum rosto registrado/i)).toBeTruthy();
  });

  it("mostra nomes quando há rostos registrados", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async (): Promise<{ names: string[]; total: number }> => ({
        names: ["João", "Maria"],
        total: 2,
      }),
    });

    render(<FaceList refreshTrigger={0} />);

    await waitFor(() => {
      expect(screen.getByText("João")).toBeTruthy();
      expect(screen.getByText("Maria")).toBeTruthy();
    });
  });

  it("exibe badge com total correto", async () => {
    global.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: async (): Promise<{ names: string[]; total: number }> => ({
        names: ["A", "B", "C"],
        total: 3,
      }),
    });

    render(<FaceList refreshTrigger={0} />);
    expect(await screen.findByText("3")).toBeTruthy();
  });
});
