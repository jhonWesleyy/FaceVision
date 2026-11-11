# ◈ FaceVision

> Plataforma de reconhecimento facial em tempo real — FastAPI · OpenCV · face_recognition · React · TypeScript

![Python](https://img.shields.io/badge/Python-3.11+-3776AB?style=flat&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.115-009688?style=flat&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?style=flat&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.6-3178C6?style=flat&logo=typescript&logoColor=white)
![uv](https://img.shields.io/badge/uv-package%20manager-DE5FE9?style=flat)
![Ruff](https://img.shields.io/badge/Ruff-linter-D7FF64?style=flat)
![License](https://img.shields.io/badge/license-MIT-green?style=flat)

---

## Índice

- [Sobre o projeto](#sobre-o-projeto)
- [Funcionalidades](#funcionalidades)
- [Arquitetura](#arquitetura)
- [Stack](#stack)
- [Pré-requisitos](#pré-requisitos)
- [Instalação](#instalação)
  - [Backend](#backend)
  - [Frontend](#frontend)
- [Como rodar](#como-rodar)
- [Acesso pelo celular](#acesso-pelo-celular)
- [API Reference](#api-reference)
- [Testes](#testes)
- [Estrutura do projeto](#estrutura-do-projeto)
- [Variáveis de ambiente](#variáveis-de-ambiente)
- [Contribuindo](#contribuindo)
- [Licença](#licença)

---

## Sobre o projeto

FaceVision é uma aplicação full-stack de visão computacional que processa vídeo em tempo real diretamente no navegador. A câmera do dispositivo (incluindo celular) captura frames, que são enviados via HTTPS ao backend Python para processamento, e o resultado anotado é exibido instantaneamente na interface.

O projeto foi construído com foco em:
- **Tipagem estática** em toda a stack (mypy no backend, TypeScript strict no frontend)
- **Qualidade de código** com ruff (linter + formatter) e ESLint + Prettier
- **Testabilidade** com pytest + HTTPX no backend e Vitest + Testing Library no frontend
- **Gerenciamento moderno** com `uv` no backend substituindo pip/venv manualmente

---

## Funcionalidades

| Módulo | Descrição | Endpoint |
|--------|-----------|----------|
| **Detecção** | Bounding boxes via Haar Cascade + cantos estilizados | `POST /api/detection/detect` |
| **Reconhecimento** | Identificação por embeddings de 128D (dlib HOG) | `POST /api/recognition/recognize` |
| **Landmarks** | 68 pontos faciais + pitch/yaw/roll via solvePnP | `POST /api/tracking/landmarks` |
| **Expressões** | 7 emoções via DeepFace ou fallback heurístico | `POST /api/expressions/analyze` |

---

## Arquitetura

```
Celular / Navegador (React + TypeScript)
        │  HTTPS (Ngrok) ou HTTP local
        ▼
Vite dev server :5173 (proxy de /api e /health)
        │  HTTP local (127.0.0.1)
        ▼
Backend FastAPI (Python 3.11+)
  ├── /api/detection   → OpenCV Haar Cascade
  ├── /api/recognition → face_recognition + dlib embeddings
  ├── /api/tracking    → dlib 68 landmarks + cv2.solvePnP
  └── /api/expressions → DeepFace (ou fallback OpenCV)
        │
        ▼
 data/known_faces.json  (banco de embeddings)
 models/*.dat           (modelo pré-treinado dlib)
```

**Fluxo de uma requisição:**

```
Frame da câmera → Base64 JPEG → POST /api/* → decode → OpenCV/dlib
→ anotação → encode Base64 → resposta JSON → overlay no vídeo
```

---

## Stack

### Backend
| Ferramenta | Versão | Papel |
|------------|--------|-------|
| Python | 3.11+ | Linguagem |
| FastAPI | 0.115 | Framework web |
| uvicorn | 0.30 | Servidor ASGI |
| OpenCV | 4.10 | Visão computacional |
| face_recognition | 1.3 | Embeddings faciais |
| dlib | 19.24 | Landmarks + HOG |
| DeepFace | 0.0.92 | Expressões (opcional) |
| Pydantic | 2.8 | Validação e schemas |
| **uv** | latest | Gerenciador de pacotes |
| **ruff** | 0.6+ | Linter + formatter |
| **mypy** | 1.11+ | Tipagem estática |
| pytest | 8.3 | Testes |

### Frontend
| Ferramenta | Versão | Papel |
|------------|--------|-------|
| React | 18.3 | UI |
| TypeScript | 5.6 | Tipagem estática |
| Vite | 5.4 | Build tool |
| Vitest | 2.1 | Testes |
| Testing Library | 16 | Testes de componentes |
| ESLint | 9 | Linter |
| Prettier | 3.3 | Formatter |

---

## Pré-requisitos

### Backend
- Python 3.11+
- CMake 3.18+ (compilação do dlib)
- Compilador C++ (`gcc`/`clang`)
- [uv](https://docs.astral.sh/uv/) instalado

```bash
# Instalar uv
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Frontend
- Node.js 18+
- npm 9+

### Acesso externo (celular)
- Conta gratuita no [Ngrok](https://ngrok.com)

---

## Instalação

### Backend

```bash
cd backend

# 1. Instalar todas as dependências (cria .venv automaticamente)
uv sync --all-extras

# 2. Baixar o modelo de landmarks do dlib (~100 MB)
uv run python download_models.py
```

> **Apple Silicon (M1/M2/M3/M4/M5):** instale `openblas` antes:
> ```bash
> brew install openblas cmake
> export OPENBLAS="$(brew --prefix openblas)"
> uv sync --all-extras
> ```

> **Linux (Fedora/Ubuntu):** instale as dependências do sistema:
> ```bash
> # Fedora
> sudo dnf install cmake gcc gcc-c++ opencv-devel boost-devel
>
> # Ubuntu
> sudo apt install cmake build-essential libopencv-dev libboost-all-dev
> ```

### Frontend

```bash
cd frontend

npm install
# opcional: cp .env.example .env (só se o backend estiver em outro host)
```

---

## Como rodar

Abra **3 terminais** — um para cada processo:

**Terminal 1 — Backend:**
```bash
cd backend
make run      # uvicorn em 127.0.0.1:8000 (carrega backend/.env se existir)
```

**Terminal 2 — Frontend:**
```bash
cd frontend
npm run dev -- --host
```

**Terminal 3 — Ngrok (opcional, para acesso externo):**
```bash
ngrok http 5173
```

| Acesso | URL |
|--------|-----|
| Navegador local | http://localhost:5173 |
| Docs da API (Swagger) | http://localhost:8000/docs |
| Painel Ngrok | http://localhost:4040 |

Ou use o `Makefile` no backend:

```bash
cd backend
make run      # inicia o servidor
make check    # lint + tipos + testes
```

---

## Acesso pelo celular

Câmeras em navegadores móveis **exigem HTTPS**. Use o Ngrok com **um único túnel**, apontado
para o frontend. O Vite serve a interface e repassa `/api` e `/health` para o backend local,
então o backend nunca fica exposto diretamente (ele escuta só em `127.0.0.1`).

1. Rode o backend (`make run`) e o frontend (`npm run dev -- --host`).
2. Inicie o túnel: `ngrok http 5173`.
3. Abra no celular a URL HTTPS mostrada pelo Ngrok (ex.: `https://abc123.ngrok-free.app`).

> **O que fica exposto com o túnel ligado:** qualquer pessoa com a URL abre a interface e usa
> detecção, landmarks e expressões (rotas abertas, mas sujeitas ao limite de concorrência).
> Listar nomes, reconhecer pessoas, cadastrar e remover exigem a chave de API. Desligue o túnel
> quando não estiver usando.

Não é preciso mudar o `frontend/.env` nem o `ALLOWED_ORIGINS`: as chamadas são relativas
e passam pelo mesmo host da página. O Vite aceita apenas `localhost` e subdomínios
`.ngrok-free.app` / `.ngrok.app` (`server.allowedHosts` em `vite.config.ts`).

### Chave de API na interface

Listar, reconhecer, cadastrar e remover rostos exige a `FACEVISION_API_KEY` configurada no backend
(veja [Variáveis de ambiente](#variáveis-de-ambiente)). Na página **Reconhecimento**, informe a
mesma chave no campo **Chave de API**:

- ela fica só no `sessionStorage` da aba (some ao fechar a aba) e não é exibida depois de salva;
- é enviada apenas no header `X-API-Key` das rotas protegidas (listar, reconhecer, cadastrar e
  remover), nunca em URL nem nas rotas abertas; o proxy do Vite repassa o header ao backend;
- sem chave, a lista de rostos orienta a configurá-la e os botões Reconhecer e Contínuo ficam
  desabilitados;
- se o servidor recusar a chave (401), ela é apagada e a interface pede outra;
- 409 indica nome já cadastrado; 503 indica que o servidor está sem `FACEVISION_API_KEY`;
  429 indica servidor ocupado (tente de novo em instantes).

> Nunca coloque a chave em `VITE_*`: essas variáveis vão para o bundle público.

---

## API Reference

A documentação interativa completa está em **http://localhost:8000/docs** após iniciar o servidor.

| Rota | Exige `X-API-Key` | Limite de concorrência |
|------|:-----------------:|:----------------------:|
| `GET /health` | não | não |
| `POST /api/detection/detect` | não | sim |
| `POST /api/recognition/register` | **sim** | sim |
| `POST /api/recognition/recognize` | **sim** | sim |
| `GET /api/recognition/registered` | **sim** | não |
| `DELETE /api/recognition/registered/{name}` | **sim** | não |
| `DELETE /api/recognition/registered` | **sim** | não |
| `POST /api/tracking/landmarks` | não | sim |
| `POST /api/expressions/analyze` | não | sim |

- **Chave:** as rotas que leem ou alteram dados biométricos armazenados exigem a chave. Falha
  fechada: sem `FACEVISION_API_KEY` no servidor respondem 503; sem a chave ou com chave errada, 401.
- **Concorrência:** as rotas de imagem dividem um limite global de processamento simultâneo
  (`FACEVISION_MAX_CONCURRENT`, padrão 2). Sem vaga, a resposta é **429** com `Retry-After: 1`,
  sem fila. O limite não é por IP: atrás do proxy do Vite e do Ngrok todo cliente chega como
  `127.0.0.1`. No modo contínuo a interface descarta o quadro recusado em silêncio.

### Health

```http
GET /health
```
```json
{ "status": "ok", "version": "1.0.0" }
```

### Detecção

```http
POST /api/detection/detect
Content-Type: application/json

{ "image": "<base64>" }
```
```json
{
  "faces": [{ "x": 120, "y": 80, "width": 140, "height": 160, "confidence": 0.87 }],
  "face_count": 1,
  "processing_time_ms": 34.2,
  "annotated_image": "<base64>"
}
```

### Reconhecimento

```http
POST /api/recognition/register
{ "image": "<base64>", "name": "João Silva" }

POST /api/recognition/recognize
{ "image": "<base64>", "tolerance": 0.6 }

GET  /api/recognition/registered
DELETE /api/recognition/registered/{name}   # {name:path}: aceita nomes legados com "/"
DELETE /api/recognition/registered          # apaga tudo — só pela API (exige X-API-Key)
```

- **Cadastro:** o nome passa por `strip` + normalização Unicode NFC e é recusado (422) se ficar
  vazio, tiver `/` ou caracteres de controle, ou passar de 100 caracteres. Formas Unicode
  equivalentes contam como o mesmo nome (409). A foto precisa ter **exatamente um rosto**
  (422 com mensagens distintas para nenhum rosto e para mais de um).
- **Apagar tudo** é intencionalmente só pela API (operação destrutiva): não há botão na interface.
- **Banco de embeddings** (`data/known_faces.json`): gravação atômica (temporário no mesmo
  diretório + `fsync` + `os.replace`) e um `threading.Lock` coordenando carregar → alterar →
  gravar. Por isso o backend suporta **um único processo** uvicorn (o que `make run` faz);
  `--workers N` não é suportado. Se o arquivo estiver inválido ou corrompido, as rotas que o usam
  respondem 500 e ele **não** é sobrescrito: corrija ou restaure o arquivo manualmente.

### Landmarks e Pose

```http
POST /api/tracking/landmarks
{ "image": "<base64>" }
```
```json
{
  "landmarks_available": true,
  "faces": [{
    "landmarks": [{ "x": 120, "y": 80 }, "...68 pontos"],
    "head_pose": { "pitch": -5.2, "yaw": 12.1, "roll": 0.3, "direction": "Frente" },
    "box": { "top": 60, "right": 280, "bottom": 240, "left": 100 }
  }],
  "annotated_image": "<base64>"
}
```

### Expressões

```http
POST /api/expressions/analyze
{ "image": "<base64>" }
```
```json
{
  "faces": [{
    "expression": "Feliz",
    "scores": { "Feliz": 0.87, "Neutro": 0.08, "Surpresa": 0.05 },
    "confidence": 0.87,
    "method": "deepface",
    "face_box": { "top": 60, "right": 280, "bottom": 240, "left": 100 }
  }],
  "annotated_image": "<base64>",
  "method_used": "DeepFace (deep learning)"
}
```

**Tolerância no reconhecimento:**

| Valor | Comportamento | Caso de uso |
|-------|---------------|-------------|
| 0.3–0.4 | Muito restritivo | Controle de acesso |
| 0.5–0.6 | Balanceado (padrão) | Uso geral |
| 0.7–0.9 | Permissivo | Testes / demos |

---

## Testes

### Backend

```bash
cd backend

# Todos os testes
make test

# Com cobertura
make test-cov

# Arquivo específico
uv run pytest tests/test_detection.py -v

# Por marcador
uv run pytest -m unit -v
```

| Arquivo | Testes | Cobertura |
|---------|--------|-----------|
| `test_main.py` | 7 | App, CORS, OpenAPI |
| `test_face_service.py` | 17 | decode/encode, Haar Cascade |
| `test_detection.py` | 12 | POST /detect |
| `test_recognition.py` | 14 | Register, recognize, list, delete |

### Frontend

```bash
cd frontend

npm test              # executa uma vez
npm run test:watch    # modo watch
npm run test:coverage # com cobertura HTML
```

| Arquivo | Testes | Cobertura |
|---------|--------|-----------|
| `api.test.ts` | 12 | Todos os métodos do cliente HTTP |
| `useCamera.test.ts` | 5 | Estados, erro de permissão |
| `components.test.tsx` | 18 | ResultPanel, CameraFeed, Modal, FaceList |

---

## Estrutura do projeto

```
facevision/
├── .gitignore
├── README.md
│
├── backend/
│   ├── pyproject.toml          # uv + ruff + mypy + pytest
│   ├── Makefile                # atalhos de desenvolvimento
│   ├── main.py                 # FastAPI app + CORS + routers
│   ├── download_models.py      # baixa shape_predictor_68.dat
│   │
│   ├── models/
│   │   └── schemas.py          # todos os schemas Pydantic tipados
│   │
│   ├── routers/
│   │   ├── detection.py        # POST /api/detection/detect
│   │   ├── recognition.py      # /api/recognition/*
│   │   ├── tracking.py         # POST /api/tracking/landmarks
│   │   └── expressions.py      # POST /api/expressions/analyze
│   │
│   ├── services/
│   │   ├── face_service.py     # decode/encode Base64, Haar Cascade
│   │   └── storage.py          # persistência JSON de embeddings
│   │
│   ├── data/
│   │   └── known_faces.json    # banco de embeddings (gitignored)
│   │
│   ├── models/ (pasta)
│   │   └── *.dat               # modelo dlib (gitignored, ~100 MB)
│   │
│   └── tests/
│       ├── conftest.py         # fixtures tipadas
│       ├── test_main.py
│       ├── test_face_service.py
│       ├── test_detection.py
│       └── test_recognition.py
│
└── frontend/
    ├── package.json            # deps + scripts
    ├── tsconfig.json           # TypeScript strict
    ├── vite.config.ts          # Vite + Vitest
    ├── eslint.config.ts        # ESLint 9 flat config
    ├── .prettierrc
    ├── index.html
    │
    └── src/
        ├── main.tsx            # entry point
        ├── App.tsx             # roteamento entre abas
        ├── vite-env.d.ts       # tipos de env vars
        │
        ├── types/
        │   └── api.ts          # interfaces que espelham schemas do backend
        │
        ├── services/
        │   └── api.ts          # cliente HTTP tipado
        │
        ├── hooks/
        │   ├── useCamera.ts    # webcam, captura, lifecycle
        │   └── useInterval.ts  # análise contínua
        │
        ├── components/
        │   ├── CameraFeed.tsx  # vídeo + overlay anotado
        │   ├── ResultPanel.tsx # painel de resultados
        │   ├── RegisterModal.tsx
        │   └── FaceList.tsx
        │
        ├── pages/
        │   ├── DetectionPage.tsx
        │   ├── RecognitionPage.tsx
        │   ├── TrackingPage.tsx
        │   └── ExpressionsPage.tsx
        │
        └── tests/
            ├── setup.ts
            ├── api.test.ts
            ├── useCamera.test.ts
            └── components.test.tsx
```

---

## Variáveis de ambiente

### Frontend (`frontend/.env`)

| Variável | Padrão | Descrição |
|----------|--------|-----------|
| `VITE_API_URL` | vazio (chamadas relativas via proxy do Vite) | URL base do backend. Só é necessária se o backend estiver em outro host; para Ngrok, deixe vazia. |

### Backend

| Variável | Padrão | Descrição |
|----------|--------|-----------|
| `FACEVISION_API_KEY` | — | Chave exigida no header `X-API-Key` para listar, reconhecer, registrar e remover rostos. Sem ela, essas rotas respondem 503 (detecção, landmarks e expressões continuam funcionando). |
| `FACEVISION_MAX_CONCURRENT` | `2` | Máximo de imagens processadas ao mesmo tempo nas rotas de imagem; as excedentes recebem 429 com `Retry-After`. Inteiro ≥ 1; valor inválido impede o servidor de iniciar. |
| `ALLOWED_ORIGINS` | `http://localhost:5173` | Origens aceitas pelo CORS, separadas por vírgula. Ex.: `ALLOWED_ORIGINS="http://localhost:5173,https://abc123.ngrok-free.app" make run` |

Copie `backend/.env.example` para `backend/.env` e preencha: o `make run` carrega o arquivo automaticamente. O caminho do banco de embeddings (`data/known_faces.json`) e do modelo dlib (`models/shape_predictor_68_face_landmarks.dat`) são relativos ao diretório do projeto.

---

## Contribuindo

1. Fork o repositório
2. Crie uma branch: `git checkout -b feat/minha-feature`
3. Instale as dependências de dev:
   ```bash
   # Backend
   cd backend && uv sync --all-extras

   # Frontend
   cd frontend && npm install
   ```
4. Faça suas alterações e rode o pipeline de qualidade:
   ```bash
   # Backend
   make check   # ruff + mypy + pytest

   # Frontend
   npm run check  # tsc + eslint + vitest
   ```
5. Commit com mensagem descritiva: `git commit -m "feat: adiciona suporte a múltiplas câmeras"`
6. Abra um Pull Request

---

## Licença

Distribuído sob a licença MIT. Veja `LICENSE` para mais informações.

---

<p align="center">
  Construído com FastAPI · OpenCV · face_recognition · React · TypeScript
</p>
