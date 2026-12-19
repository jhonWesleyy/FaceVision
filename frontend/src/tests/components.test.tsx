import { render, screen, fireEvent, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { ApiKeyField } from "@/components/ApiKeyField";
import { CameraFeed } from "@/components/CameraFeed";
import { FaceList } from "@/components/FaceList";
import { RegisterModal } from "@/components/RegisterModal";
import { ResultPanel } from "@/components/ResultPanel";
import { RecognitionPage } from "@/pages/RecognitionPage";
import { getApiKey, hasApiKey, setApiKey } from "@/services/api";

/** Chave fictícia: nunca usar uma chave real nos testes. */
const CHAVE_TESTE = "chave-de-teste";

/** Faz o fetch responder com erro `status` e `{ detail }`. */
function mockFetchError(status: number, detail: string): ReturnType<typeof vi.fn> {
  const fn = vi.fn().mockResolvedValue({
    ok: false,
    status,
    json: (): Promise<{ detail: string }> => Promise.resolve({ detail }),
  });
  globalThis.fetch = fn;
  return fn;
}

beforeEach(() => {
  sessionStorage.clear();
});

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
    setApiKey(CHAVE_TESTE);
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
    setApiKey(CHAVE_TESTE);
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: (): Promise<{ names: string[]; total: number }> =>
        Promise.resolve({ names: [], total: 0 }),
    });
  });

  it("renderiza título da lista", async () => {
    render(<FaceList refreshTrigger={0} keyConfigured />);
    expect(await screen.findByText("Rostos Registrados")).toBeTruthy();
  });

  it("mostra mensagem de lista vazia", async () => {
    render(<FaceList refreshTrigger={0} keyConfigured />);
    expect(await screen.findByText(/Nenhum rosto registrado/i)).toBeTruthy();
  });

  it("mostra nomes quando há rostos registrados", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: (): Promise<{ names: string[]; total: number }> =>
        Promise.resolve({ names: ["João", "Maria"], total: 2 }),
    });

    render(<FaceList refreshTrigger={0} keyConfigured />);

    await waitFor(() => {
      expect(screen.getByText("João")).toBeTruthy();
      expect(screen.getByText("Maria")).toBeTruthy();
    });
  });

  it("exibe badge com total correto", async () => {
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: (): Promise<{ names: string[]; total: number }> =>
        Promise.resolve({ names: ["A", "B", "C"], total: 3 }),
    });

    render(<FaceList refreshTrigger={0} keyConfigured />);
    expect(await screen.findByText("3")).toBeTruthy();
  });
});

// ── ApiKeyField ──────────────────────────────────────────────────────────────

describe("ApiKeyField", () => {
  it("sem chave: orienta a configurar antes de escrever", () => {
    render(<ApiKeyField configured={false} onChange={vi.fn()} />);
    expect(
      screen.getByText(/necessária para listar, reconhecer, cadastrar ou remover/i),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: /Apagar chave/i })).not.toBeInTheDocument();
  });

  it("salva em sessionStorage e avisa a página", () => {
    const onChange = vi.fn();
    render(<ApiKeyField configured={false} onChange={onChange} />);
    const input = screen.getByLabelText(/Chave de API/i);
    expect(input).toHaveAttribute("type", "password");
    fireEvent.change(input, { target: { value: CHAVE_TESTE } });
    fireEvent.click(screen.getByRole("button", { name: /Salvar chave/i }));
    expect(getApiKey()).toBe(CHAVE_TESTE);
    expect(onChange).toHaveBeenCalledWith(true);
  });

  it("Salvar fica desabilitado com campo vazio", () => {
    render(<ApiKeyField configured={false} onChange={vi.fn()} />);
    expect(screen.getByRole("button", { name: /Salvar chave/i })).toBeDisabled();
  });

  it("configurada: indica que existe chave sem exibir o valor", () => {
    setApiKey(CHAVE_TESTE);
    const { container } = render(<ApiKeyField configured={true} onChange={vi.fn()} />);
    expect(screen.getByText(/Chave configurada/i)).toBeInTheDocument();
    expect(container.textContent).not.toContain(CHAVE_TESTE);
    expect(container.innerHTML).not.toContain(CHAVE_TESTE);
  });

  it("Apagar remove a chave e avisa a página", () => {
    setApiKey(CHAVE_TESTE);
    const onChange = vi.fn();
    render(<ApiKeyField configured={true} onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: /Apagar chave/i }));
    expect(hasApiKey()).toBe(false);
    expect(onChange).toHaveBeenCalledWith(false);
  });

  it("Trocar mostra o campo de novo para atualizar a chave", () => {
    setApiKey(CHAVE_TESTE);
    const onChange = vi.fn();
    render(<ApiKeyField configured={true} onChange={onChange} />);
    fireEvent.click(screen.getByRole("button", { name: /Trocar chave/i }));
    fireEvent.change(screen.getByLabelText(/Chave de API/i), { target: { value: "outra-chave" } });
    fireEvent.click(screen.getByRole("button", { name: /Salvar chave/i }));
    expect(getApiKey()).toBe("outra-chave");
    expect(onChange).toHaveBeenCalledWith(true);
  });
});

// ── RegisterModal: autenticação ─────────────────────────────────────────────

describe("RegisterModal com chave de API", () => {
  const props = {
    onClose: vi.fn(),
    onSuccess: vi.fn(),
    capturedImage: "data:image/jpeg;base64,abc",
  };

  function preencherERegistrar(): void {
    fireEvent.change(screen.getByLabelText(/Nome da pessoa/i), { target: { value: "João" } });
    fireEvent.click(screen.getByText("Registrar"));
  }

  it("sem chave: mostra o campo no modal, desabilita Registrar e não chama o backend", () => {
    const fn = vi.fn();
    globalThis.fetch = fn;
    render(<RegisterModal {...props} />);
    expect(screen.getByText(/Configure a chave de API/i)).toBeInTheDocument();
    expect(screen.getByLabelText("Chave de API")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Registrar" })).toBeDisabled();
    preencherERegistrar();
    expect(fn).not.toHaveBeenCalled();
  });

  it("salvar a chave no modal habilita Registrar e avisa a página", () => {
    const onAuthChange = vi.fn();
    render(<RegisterModal {...props} onAuthChange={onAuthChange} />);
    fireEvent.change(screen.getByLabelText("Chave de API"), { target: { value: CHAVE_TESTE } });
    fireEvent.click(screen.getByText("Salvar chave"));
    expect(getApiKey()).toBe(CHAVE_TESTE);
    expect(onAuthChange).toHaveBeenCalled();
    expect(screen.queryByLabelText("Chave de API")).not.toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Registrar" })).toBeEnabled();
  });

  it("com chave: não mostra o campo de chave", () => {
    setApiKey(CHAVE_TESTE);
    render(<RegisterModal {...props} />);
    expect(screen.queryByLabelText("Chave de API")).not.toBeInTheDocument();
    expect(screen.queryByText(/Configure a chave de API/i)).not.toBeInTheDocument();
  });

  it("401: mensagem clara e avisa a página que a chave foi descartada", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError(401, "Chave de API ausente ou inválida.");
    const onAuthChange = vi.fn();
    render(<RegisterModal {...props} onAuthChange={onAuthChange} />);
    preencherERegistrar();
    expect(await screen.findByRole("alert")).toHaveTextContent(/ausente ou inválida/i);
    expect(onAuthChange).toHaveBeenCalled();
    expect(hasApiKey()).toBe(false);
    // A chave descartada volta a ser pedida no próprio modal.
    expect(screen.getByLabelText("Chave de API")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Registrar" })).toBeDisabled();
  });

  it("409: mostra que o nome já está cadastrado", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError(409, "'João' já está registrado. Remova antes de registrar de novo.");
    render(<RegisterModal {...props} />);
    preencherERegistrar();
    expect(await screen.findByRole("alert")).toHaveTextContent(/já está registrado/i);
  });

  it("422 de nome inválido: mostra a mensagem de validação do backend", async () => {
    setApiKey(CHAVE_TESTE);
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: false,
      status: 422,
      json: (): Promise<object> =>
        Promise.resolve({
          detail: [{ loc: ["body", "name"], msg: "O nome não pode conter '/'." }],
        }),
    });
    render(<RegisterModal {...props} />);
    preencherERegistrar();
    expect(await screen.findByRole("alert")).toHaveTextContent("O nome não pode conter '/'.");
  });

  it("422 com mais de um rosto: mostra o detail do backend", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError(422, "Mais de um rosto detectado (2). Envie uma foto com apenas uma pessoa.");
    render(<RegisterModal {...props} />);
    preencherERegistrar();
    expect(await screen.findByRole("alert")).toHaveTextContent(/Mais de um rosto detectado/);
  });

  it("503: explica que a escrita está desativada no servidor", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError(
      503,
      "Rotas protegidas desativadas: FACEVISION_API_KEY não configurada no servidor.",
    );
    render(<RegisterModal {...props} />);
    preencherERegistrar();
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Rotas protegidas desativadas no servidor/i,
    );
  });
});

// ── FaceList: remoção ───────────────────────────────────────────────────────

describe("FaceList remoção", () => {
  function mockListaEDelete(deleteResponse: { ok: boolean; status: number; body: object }): void {
    globalThis.fetch = vi.fn().mockImplementation((_url: unknown, init?: RequestInit) =>
      Promise.resolve(
        init?.method === "DELETE"
          ? {
              ok: deleteResponse.ok,
              status: deleteResponse.status,
              json: (): Promise<object> => Promise.resolve(deleteResponse.body),
            }
          : {
              ok: true,
              status: 200,
              json: (): Promise<object> => Promise.resolve({ names: ["João"], total: 1 }),
            },
      ),
    );
  }

  it("com chave: remove o nome da lista", async () => {
    setApiKey(CHAVE_TESTE);
    mockListaEDelete({ ok: true, status: 200, body: { success: true, message: "ok" } });
    render(<FaceList refreshTrigger={0} keyConfigured />);
    fireEvent.click(await screen.findByRole("button", { name: "Remover João" }));
    await waitFor(() => {
      expect(screen.queryByText("João")).not.toBeInTheDocument();
    });
  });

  it("401: mensagem inline e avisa a página", async () => {
    setApiKey(CHAVE_TESTE);
    mockListaEDelete({
      ok: false,
      status: 401,
      body: { detail: "Chave de API ausente ou inválida." },
    });
    const onAuthChange = vi.fn();
    render(<FaceList refreshTrigger={0} keyConfigured onAuthChange={onAuthChange} />);
    fireEvent.click(await screen.findByRole("button", { name: "Remover João" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(/ausente ou inválida/i);
    expect(onAuthChange).toHaveBeenCalled();
    expect(screen.getByText("João")).toBeInTheDocument();
  });

  it("503: mensagem inline de rotas protegidas desativadas", async () => {
    setApiKey(CHAVE_TESTE);
    mockListaEDelete({ ok: false, status: 503, body: { detail: "Rotas protegidas desativadas" } });
    render(<FaceList refreshTrigger={0} keyConfigured />);
    fireEvent.click(await screen.findByRole("button", { name: "Remover João" }));
    expect(await screen.findByRole("alert")).toHaveTextContent(
      /Rotas protegidas desativadas no servidor/i,
    );
  });
});

// ── FaceList: leitura protegida ─────────────────────────────────────────────

describe("FaceList sem chave ou com chave recusada", () => {
  it("sem chave: orienta, não chama o backend e não diz que a lista está vazia", async () => {
    const fn = vi.fn();
    globalThis.fetch = fn;
    render(<FaceList refreshTrigger={0} keyConfigured={false} />);
    expect(await screen.findByRole("status")).toHaveTextContent(
      /Configure a chave de API acima para ver os rostos/i,
    );
    expect(screen.queryByText(/Nenhum rosto registrado/i)).not.toBeInTheDocument();
    expect(fn).not.toHaveBeenCalled();
  });

  it("401 na listagem: orienta, descarta a chave e avisa a página", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError(401, "Chave de API ausente ou inválida.");
    const onAuthChange = vi.fn();
    render(<FaceList refreshTrigger={0} keyConfigured onAuthChange={onAuthChange} />);
    expect(await screen.findByRole("status")).toHaveTextContent(/Configure a chave de API/i);
    expect(screen.queryByText(/Nenhum rosto registrado/i)).not.toBeInTheDocument();
    expect(onAuthChange).toHaveBeenCalled();
    expect(hasApiKey()).toBe(false);
  });

  it("outro erro na listagem: mostra a mensagem em vez de lista vazia", async () => {
    setApiKey(CHAVE_TESTE);
    mockFetchError(500, "Banco de rostos inválido ou ilegível no servidor.");
    render(<FaceList refreshTrigger={0} keyConfigured />);
    expect(await screen.findByRole("status")).toHaveTextContent(/Banco de rostos inválido/i);
    expect(screen.queryByText(/Nenhum rosto registrado/i)).not.toBeInTheDocument();
  });

  it("envia X-API-Key ao listar", async () => {
    setApiKey(CHAVE_TESTE);
    const fn = vi.fn().mockResolvedValue({
      ok: true,
      status: 200,
      json: (): Promise<object> => Promise.resolve({ names: ["Ana"], total: 1 }),
    });
    globalThis.fetch = fn;
    render(<FaceList refreshTrigger={0} keyConfigured />);
    expect(await screen.findByText("Ana")).toBeInTheDocument();
    const [, init] = fn.mock.calls[0] as [string, RequestInit];
    expect(new Headers(init.headers).get("X-API-Key")).toBe(CHAVE_TESTE);
  });
});

// ── RecognitionPage: sem chave ──────────────────────────────────────────────

describe("RecognitionPage sem chave", () => {
  beforeEach(() => {
    globalThis.fetch = vi.fn();
  });

  it("orienta e desabilita Reconhecer e Contínuo", async () => {
    render(<RecognitionPage />);
    // Espera o FaceList terminar de carregar (sem chave, ele pede a chave), para que nenhuma
    // atualização de estado aconteça depois do fim do teste.
    expect(await screen.findByText(/para ver os rostos registrados/i)).toBeInTheDocument();
    expect(screen.getByText(/Configure a chave de API acima para reconhecer/i)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: /Reconhecer/ })).toBeDisabled();
    expect(screen.getByRole("button", { name: /Contínuo/ })).toBeDisabled();
  });

  it("com chave: não mostra a orientação de reconhecimento", async () => {
    setApiKey(CHAVE_TESTE);
    globalThis.fetch = vi.fn().mockResolvedValue({
      ok: true,
      json: (): Promise<{ names: string[]; total: number }> =>
        Promise.resolve({ names: [], total: 0 }),
    });
    render(<RecognitionPage />);
    expect(await screen.findByText("Nenhum rosto registrado ainda.")).toBeInTheDocument();
    expect(screen.queryByText(/Configure a chave de API acima para reconhecer/i)).toBeNull();
  });
});

// ── ApiKeyField: dois campos na mesma tela ─────────────────────────────────

describe("ApiKeyField duplicado", () => {
  it("página e modal sem chave: cada rótulo aponta para o seu campo", () => {
    render(
      <>
        <ApiKeyField configured={false} onChange={vi.fn()} />
        <RegisterModal onClose={vi.fn()} onSuccess={vi.fn()} capturedImage={null} />
      </>,
    );
    const inputs = screen.getAllByLabelText("Chave de API");
    expect(inputs).toHaveLength(2);
    expect(inputs[0]?.id).not.toBe(inputs[1]?.id);
  });
});
