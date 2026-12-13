# FaceVision — instruções para o Claude Code

Aplicação full-stack de reconhecimento facial em tempo real.
Toda comunicação, comentários, docstrings e textos de UI em **português do Brasil**.

## Estrutura

- `backend/` — FastAPI + OpenCV + face_recognition + dlib. Gerenciado com **uv**.
  - `main.py` (app + CORS), `routers/` (detection, recognition, tracking, expressions),
    `services/` (face_service.py, storage.py), `models/schemas.py` (todos os schemas Pydantic)
- `frontend/` — React 18 + TypeScript strict + Vite. Gerenciado com **npm**.
  - `src/types/api.ts` espelha `backend/models/schemas.py` — mudou um, mude o outro.

## Comandos

```bash
# backend (sempre via uv, nunca pip direto)
cd backend
uv sync                 # instala deps + grupo dev
make run                # uvicorn na porta 8000
make lint               # uv run ruff check .
make format             # ruff format + ruff check --fix
make typecheck          # uv run mypy .
make test               # uv run pytest
make check              # lint + typecheck + test

# frontend
cd frontend
npm install
npm run dev -- --host   # porta 5173
npm run check           # tsc + eslint + vitest
npm run build
```

## Regras do projeto

- Tipagem estática completa: mypy `strict` no backend, TypeScript `strict` no frontend.
  Nada de `Any`/`any` novo; `# type: ignore` só com código de erro e só se realmente necessário.
- Não use `--no-verify`, não desative regras de lint nem afrouxe o tsconfig/mypy para "passar".
- Uma tarefa só está pronta quando `make check` (backend) e `npm run check` (frontend) passam.
- Antes de dizer que algo funciona, rode o comando e mostre a saída.

## Armadilhas conhecidas

- **OpenCV 5 removeu `cv2.CascadeClassifier`** → manter `opencv-python>=4.10,<5`.
- `face_recognition_models` usa `pkg_resources` → precisa de `setuptools<81`.
- dlib compila do zero (CMake + clang). No macOS Apple Silicon: `brew install cmake`.
  Usar Python 3.12 (dlib/TensorFlow podem não ter suporte a 3.13+).
- `deepface` puxa TensorFlow (pesado) → fica como extra opcional, não entra no `uv sync` padrão.
- Câmera no celular exige HTTPS → acesso externo via Ngrok.
- Testes do frontend rodam em jsdom: `MediaStream` não existe lá; use `globalThis`, não `global`.
- O Vitest roda com `execArgv: ["--no-experimental-webstorage"]` (`vite.config.ts`): no Node 25+
  o webstorage nativo encobre o do jsdom e `localStorage`/`sessionStorage` viram `undefined`.
- A CI (`.github/workflows/ci.yml`) compila o dlib a partir do código-fonte (o `uv.lock` não tem
  wheel) e depende do cache do uv, com chave em `backend/uv.lock`: mudar o lock = recompilar.
