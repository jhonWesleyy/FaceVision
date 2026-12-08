# Plano de correções — FaceVision v2

Diagnóstico feito rodando as ferramentas de verdade numa cópia do projeto.
Execute **em ordem**, uma etapa por vez. Ao final de cada etapa, rode o critério de aceite
e só avance quando passar.

> **Status (revisado em 2026-11-11):** etapas 0 a 4 concluídas conforme os commits
> `b59b1cf` a `5dc5126`; 4B, 5 e 6 (código) no commit `63bea24`. O trabalho seguinte está em
> `PLANO-IMPLEMENTACAO.md`. A Etapa 7 vira a Sessão final de lá.

---

## Etapa 0 — Limpeza

- [x] Remover as pastas vazias criadas por engano:
  `backend/{routers,services,models,tests}` e `frontend/src/{components,hooks,services,pages,types,tests}`
- [x] Iniciar um repositório git (`git init`) e fazer um commit "estado inicial" antes de qualquer mudança.

**Aceite:** `find . -name "{*"` não retorna nada; `git log` mostra o commit inicial.

---

## Etapa 1 — Backend instala (`uv sync` falha hoje)

Problemas encontrados:
- `[build-system]` com hatchling não encontra pacote → `uv sync` quebra.
- `opencv-python>=4.10.0.84` sem teto → instala OpenCV 5.0, que não tem `CascadeClassifier`.
- `requires-python = ">=3.11"` sem teto e sem `.python-version` → uv escolheu Python 3.14.
- `face_recognition_models` precisa de `setuptools<81` (não declarado).
- Dev deps duplicadas em `[project.optional-dependencies].dev` e `[tool.uv].dev-dependencies` (obsoleto).
- `make test-cov` usa `--cov`, mas `pytest-cov` não está instalado.
- `opencv-stubs` é desnecessário: o OpenCV 4.8+ já traz tipos.

Tarefas:
- [x] Remover `[build-system]` e adicionar `[tool.uv] package = false`.
- [x] `requires-python = ">=3.11,<3.13"` e criar `backend/.python-version` com `3.12`.
- [x] `opencv-python>=4.10,<5` e adicionar `setuptools<81` às dependências.
- [x] Mover dev deps para `[dependency-groups] dev = [...]` (incluindo `pytest-cov`), remover duplicatas e `opencv-stubs`.
- [x] Manter `deepface` + `tf-keras` só no extra `expressions`.
- [x] Makefile: `install` → `uv sync`; novo alvo `install-full` → `uv sync --extra expressions`.
- [x] Remover `.ruff.toml` (redundante, a config está no pyproject).

**Aceite:** a partir de um clone limpo (`rm -rf .venv uv.lock`), `uv sync` termina sem erro e
`uv run python -c "import cv2, dlib, face_recognition; print(cv2.__version__)"` mostra 4.x.

---

## Etapa 2 — Backend: ruff e mypy limpos

Hoje: **31 erros de ruff** e **16 de mypy**.

- [x] `make format` e corrigir o restante manualmente (linhas > 100, imports não usados, `TCH002`).
- [x] `routers/tracking.py`: `draw_region` é definida dentro do loop e captura `pts` (ruff B023).
  Extrair para função de módulo que recebe `annotated` e `pts` como parâmetros.
- [x] Remover `# type: ignore` que o mypy aponta como `unused-ignore`.
- [x] Corrigir os erros de dtype (`ndarray[... integer | floating]` vs `NDArray[np.uint8]`)
  em `face_service.py`, `tracking.py` e `expressions.py` sem usar `Any`
  (ex.: `np.asarray(..., dtype=np.uint8)` ou `typing.cast` pontual com comentário).
- [x] Revisar o override de mypy para `cv2.*` (o OpenCV já é tipado).

**Aceite:** `make lint` e `make typecheck` sem erros.

---

## Etapa 3 — Backend: segurança e testes faltantes

- [x] Limitar tamanho da imagem: `image: str = Field(..., max_length=...)` (~5 MB em Base64)
  em todos os payloads; teste que um payload gigante retorna 422.
- [x] CORS: ler origens permitidas de variável de ambiente (`ALLOWED_ORIGINS`, separadas por vírgula),
  com padrão `http://localhost:5173`. Documentar no README.
- [x] Recriar `tests/test_tracking.py` e `tests/test_expressions.py` (existiam na v1):
  schema da resposta, imagem em branco sem rostos, imagem inválida → 400, payload vazio → 422, GET → 405.

**Aceite:** `make check` passa por inteiro.

---

## Etapa 3B — Backend: achados da revisão de segurança

Origem: revisão automática de segurança sobre o commit inicial, achados confirmados no código.
Importa sobretudo para a Etapa 6, quando a API fica exposta na internet via Ngrok.

- [x] **Autenticação nas rotas que alteram dados** (`POST /register`, `DELETE /registered/{name}`,
  `DELETE /registered`): exigir o header `X-API-Key` igual à variável `FACEVISION_API_KEY`,
  comparando com `secrets.compare_digest`. Sem header ou chave errada → 401. Sem a variável
  definida no servidor → 503 (falha fechada: nunca aceitar escrita sem chave configurada).
  `GET /registered` e `POST /recognize` continuam abertos (só leem).
- [x] **Nome duplicado não sobrescreve:** `POST /register` com nome já cadastrado → 409.
- [x] **Limite de resolução** (bomba de descompressão): rejeitar imagens acima de
  ~1920×1080 px *antes* de alocar a imagem decodificada (`OPENCV_IO_MAX_IMAGE_PIXELS`
  definido antes do primeiro `import cv2`) e, como defesa extra, checar `img.shape` após
  decodificar. Imagem grande demais → 400 com mensagem clara.
  *(Implementado de outro jeito, commit f877fc9: o Pillow checa a resolução pelo cabeçalho e
  decodifica com o mesmo parser; `OPENCV_IO_MAX_IMAGE_PIXELS` foi descartado por depender da
  ordem de imports.)*
- [x] **`download_models.py`:** baixar por HTTPS, conferir SHA-256 fixado no código antes de
  descompactar, apagar o arquivo e abortar se não bater; descompactar em blocos (não `read()` inteiro).
  O hash vem de fonte confiável (anotar no código de onde veio), não do primeiro download.
- [x] **`make run`:** bind em `127.0.0.1` (com o túnel único da Etapa 6 o backend só é
  acessado via proxy do Vite, nunca direto).
- [x] Documentar `FACEVISION_API_KEY` no README e num `backend/.env.example`.

**Testes novos:** escrita sem chave → 401; chave errada → 401; servidor sem chave configurada → 503;
nome duplicado → 409; imagem acima do limite de pixels → 400; hash divergente → download abortado
e arquivo removido (com o download simulado, sem rede).

**Frontend** (feito na Etapa 5, quando o frontend já compila): enviar `X-API-Key` nas rotas de
escrita, com a chave digitada pelo usuário na interface e guardada só em `sessionStorage`,
**nunca** embutida no bundle via `VITE_*` (ficaria pública para quem abrir a URL do Ngrok);
mostrar mensagens claras para 401 e 409.

**Aceite:** `make check` passa por inteiro.

---

## Etapa 4 — Frontend abre (`npm run dev` / `build` falham hoje)

- [x] `src/main.tsx` importa `./index.css`, que não existe. Restaurar a partir da v1:
  `~/Downloads/p_projects/facial-app/frontend/src/index.css`.
- [x] Instalar `@types/node` e `jiti` (ESLint 9 precisa de jiti para ler `eslint.config.ts`).
- [x] `tsconfig.json`: adicionar `"types": ["vite/client", "vitest/globals", "node"]`.

**Aceite:** `npx vite build` termina sem erro e `npm run dev` abre a interface em http://localhost:5173.

---

## Etapa 4B — Frontend: Vite 7 / Vitest 4

Motivo: o Vite 5.4 com rollup 4.64 gera erro de tipos (`Plugin.load`) sob `exactOptionalPropertyTypes`
e o audit acusava vulnerabilidades. O override do rollup 4.56 foi descartado (advisory high de path
traversal, <4.59). Vite 8 / Vitest 5 descartados: o jest-dom (até 7.0.1) dá 3 erros de tsc com Vitest 5.

- [x] devDeps: `vite ^7.3.7`, `vitest ^4.1.12`, `@vitest/coverage-v8 ^4.1.12`,
  `@vitejs/plugin-react ^5.2.0`; lockfile regenerado.

**Aceite:** `vite build` OK e sem regressão de testes. `npm audit`: restam 7 moderate do
`minimatch` via `typescript-eslint` ≤8.72.2 (advisory publicado depois da proposta; sem versão
estável corrigida — ver pendências no `PLANO-IMPLEMENTACAO.md`).

---

## Etapa 5 — Frontend: tsc, ESLint e Vitest limpos

Hoje: ~20 erros de tsc, 40 de ESLint, 5 testes falhando (31/36).

- [x] `CameraFeed`: com `exactOptionalPropertyTypes`, `annotatedImage` precisa aceitar `undefined`
  (`annotatedImage?: string | null | undefined`) — erro nas 4 páginas.
- [x] Testes: trocar `global` por `globalThis`.
- [x] `useCamera.stop()`: não usar `instanceof MediaStream` (não existe no jsdom); checar se
  `srcObject` tem `getTracks`. Isso corrige os 5 testes do `useCamera`.
- [x] Corrigir os 40 erros de ESLint (`npm run lint:fix` + manual) sem desativar regras.
- [x] Parte frontend da Etapa 3B: `X-API-Key` nas rotas de escrita (chave digitada pelo usuário,
  em `sessionStorage`, nunca em `VITE_*`) e mensagens para 401/409, com testes.

**Aceite:** `npm run check` e `npm run build` passam.

---

## Etapa 6 — Acesso pelo celular (Ngrok)

Problemas: o CORS do backend só aceita localhost e o Vite 5.4.21 bloqueia hosts desconhecidos.
Solução mais simples: **um único túnel**, no frontend, com o Vite fazendo proxy para a API.

- [x] `src/services/api.ts`: `BASE_URL` padrão vazio (`""`) → chamadas relativas a `/api` e `/health`.
- [x] `vite.config.ts`: proxy para `/api` **e** `/health` → `http://localhost:8000`;
  `server.allowedHosts: [".ngrok-free.app", ".ngrok.app"]`.
- [x] `.env.example`: explicar que `VITE_API_URL` só é necessário se o backend estiver em outro host.
- [x] README: atualizar a seção "Acesso pelo celular" para o fluxo com um único túnel (`ngrok http 5173`).

**Aceite:** com backend e frontend rodando e `ngrok http 5173`, a URL HTTPS abre no celular,
a câmera liga e a detecção retorna resultado. *(Código feito na Sessão 1 do `PLANO-IMPLEMENTACAO.md`;
teste manual no celular ainda pendente.)*

---

## Etapa 7 — Fechamento

- [x] Atualizar README (comandos novos, Python 3.12, `install-full`, contagem real de testes).
- [x] Rodar tudo do zero uma última vez: `make check`, `npm run check`, `npm run build`.
- [x] Commit final. *(`8a9fa50`, 2026-12-08)*
