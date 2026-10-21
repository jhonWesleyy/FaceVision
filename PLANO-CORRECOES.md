# Plano de correções — FaceVision v2

Diagnóstico feito rodando as ferramentas de verdade numa cópia do projeto.
Execute **em ordem**, uma etapa por vez. Ao final de cada etapa, rode o critério de aceite
e só avance quando passar.

---

## Etapa 0 — Limpeza

- [ ] Remover as pastas vazias criadas por engano:
  `backend/{routers,services,models,tests}` e `frontend/src/{components,hooks,services,pages,types,tests}`
- [ ] Iniciar um repositório git (`git init`) e fazer um commit "estado inicial" antes de qualquer mudança.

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
- [ ] Remover `[build-system]` e adicionar `[tool.uv] package = false`.
- [ ] `requires-python = ">=3.11,<3.13"` e criar `backend/.python-version` com `3.12`.
- [ ] `opencv-python>=4.10,<5` e adicionar `setuptools<81` às dependências.
- [ ] Mover dev deps para `[dependency-groups] dev = [...]` (incluindo `pytest-cov`), remover duplicatas e `opencv-stubs`.
- [ ] Manter `deepface` + `tf-keras` só no extra `expressions`.
- [ ] Makefile: `install` → `uv sync`; novo alvo `install-full` → `uv sync --extra expressions`.
- [ ] Remover `.ruff.toml` (redundante, a config está no pyproject).

**Aceite:** a partir de um clone limpo (`rm -rf .venv uv.lock`), `uv sync` termina sem erro e
`uv run python -c "import cv2, dlib, face_recognition; print(cv2.__version__)"` mostra 4.x.

---

## Etapa 2 — Backend: ruff e mypy limpos

Hoje: **31 erros de ruff** e **16 de mypy**.

- [ ] `make format` e corrigir o restante manualmente (linhas > 100, imports não usados, `TCH002`).
- [ ] `routers/tracking.py`: `draw_region` é definida dentro do loop e captura `pts` (ruff B023).
  Extrair para função de módulo que recebe `annotated` e `pts` como parâmetros.
- [ ] Remover `# type: ignore` que o mypy aponta como `unused-ignore`.
- [ ] Corrigir os erros de dtype (`ndarray[... integer | floating]` vs `NDArray[np.uint8]`)
  em `face_service.py`, `tracking.py` e `expressions.py` sem usar `Any`
  (ex.: `np.asarray(..., dtype=np.uint8)` ou `typing.cast` pontual com comentário).
- [ ] Revisar o override de mypy para `cv2.*` (o OpenCV já é tipado).

**Aceite:** `make lint` e `make typecheck` sem erros.

---

## Etapa 3 — Backend: segurança e testes faltantes

- [ ] Limitar tamanho da imagem: `image: str = Field(..., max_length=...)` (~5 MB em Base64)
  em todos os payloads; teste que um payload gigante retorna 422.
- [ ] CORS: ler origens permitidas de variável de ambiente (`ALLOWED_ORIGINS`, separadas por vírgula),
  com padrão `http://localhost:5173`. Documentar no README.
- [ ] Recriar `tests/test_tracking.py` e `tests/test_expressions.py` (existiam na v1):
  schema da resposta, imagem em branco sem rostos, imagem inválida → 400, payload vazio → 422, GET → 405.

**Aceite:** `make check` passa por inteiro.

---

## Etapa 4 — Frontend abre (`npm run dev` / `build` falham hoje)

- [ ] `src/main.tsx` importa `./index.css`, que não existe. Restaurar a partir da v1:
  `~/Downloads/p_projects/facial-app/frontend/src/index.css`.
- [ ] Instalar `@types/node` e `jiti` (ESLint 9 precisa de jiti para ler `eslint.config.ts`).
- [ ] `tsconfig.json`: adicionar `"types": ["vite/client", "vitest/globals", "node"]`.

**Aceite:** `npx vite build` termina sem erro e `npm run dev` abre a interface em http://localhost:5173.

---

## Etapa 5 — Frontend: tsc, ESLint e Vitest limpos

Hoje: ~20 erros de tsc, 40 de ESLint, 5 testes falhando (31/36).

- [ ] `CameraFeed`: com `exactOptionalPropertyTypes`, `annotatedImage` precisa aceitar `undefined`
  (`annotatedImage?: string | null | undefined`) — erro nas 4 páginas.
- [ ] Testes: trocar `global` por `globalThis`.
- [ ] `useCamera.stop()`: não usar `instanceof MediaStream` (não existe no jsdom); checar se
  `srcObject` tem `getTracks`. Isso corrige os 5 testes do `useCamera`.
- [ ] Corrigir os 40 erros de ESLint (`npm run lint:fix` + manual) sem desativar regras.

**Aceite:** `npm run check` e `npm run build` passam.

---

## Etapa 6 — Acesso pelo celular (Ngrok)

Problemas: o CORS do backend só aceita localhost e o Vite 5.4.21 bloqueia hosts desconhecidos.
Solução mais simples: **um único túnel**, no frontend, com o Vite fazendo proxy para a API.

- [ ] `src/services/api.ts`: `BASE_URL` padrão vazio (`""`) → chamadas relativas a `/api` e `/health`.
- [ ] `vite.config.ts`: proxy para `/api` **e** `/health` → `http://localhost:8000`;
  `server.allowedHosts: [".ngrok-free.app", ".ngrok.app"]`.
- [ ] `.env.example`: explicar que `VITE_API_URL` só é necessário se o backend estiver em outro host.
- [ ] README: atualizar a seção "Acesso pelo celular" para o fluxo com um único túnel (`ngrok http 5173`).

**Aceite:** com backend e frontend rodando e `ngrok http 5173`, a URL HTTPS abre no celular,
a câmera liga e a detecção retorna resultado.

---

## Etapa 7 — Fechamento

- [ ] Atualizar README (comandos novos, Python 3.12, `install-full`, contagem real de testes).
- [ ] Rodar tudo do zero uma última vez: `make check`, `npm run check`, `npm run build`.
- [ ] Commit final.
