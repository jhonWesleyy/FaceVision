# ◈ FaceVision

> Plataforma de reconhecimento facial em tempo real — FastAPI · OpenCV · face_recognition · React · TypeScript

[![CI](https://github.com/jhonWesleyy/FaceVision/actions/workflows/ci.yml/badge.svg)](https://github.com/jhonWesleyy/FaceVision/actions/workflows/ci.yml)
![Python](https://img.shields.io/badge/Python-3.12-3776AB?style=flat&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-0.158-009688?style=flat&logo=fastapi&logoColor=white)
![React](https://img.shields.io/badge/React-18-61DAFB?style=flat&logo=react&logoColor=black)
![TypeScript](https://img.shields.io/badge/TypeScript-5.9-3178C6?style=flat&logo=typescript&logoColor=white)
![uv](https://img.shields.io/badge/uv-package%20manager-DE5FE9?style=flat)
![Ruff](https://img.shields.io/badge/Ruff-linter-D7FF64?style=flat)
[![License](https://img.shields.io/badge/license-MIT-green?style=flat)](LICENSE)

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
- [Privacidade e dados biométricos](#privacidade-e-dados-biométricos)
- [Testes](#testes)
- [Integração contínua](#integração-contínua)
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
Backend FastAPI (Python 3.12)
  ├── /api/detection   → OpenCV Haar Cascade
  ├── /api/recognition → face_recognition + dlib embeddings
  ├── /api/tracking    → dlib 68 landmarks + cv2.solvePnP
  └── /api/expressions → DeepFace (ou fallback por landmarks)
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
| Python | 3.12 | Linguagem (`.python-version`; `requires-python` `>=3.11,<3.13`) |
| FastAPI | 0.158 | Framework web |
| uvicorn | 0.54 | Servidor ASGI |
| OpenCV | 4.14 (`<5`) | Visão computacional |
| face_recognition | 1.3 | Embeddings faciais |
| dlib | 20.0 | Landmarks + HOG |
| Pillow | 13.0 | Leitura do cabeçalho (limite de resolução) |
| DeepFace | 0.0.103 | Expressões (extra opcional `expressions`) |
| Pydantic | 2.14 | Validação e schemas |
| **uv** | latest | Gerenciador de pacotes |
| **ruff** | 0.17 | Linter + formatter |
| **mypy** | 2.4 (`strict`) | Tipagem estática |
| pytest | 9.1 | Testes (TestClient via `httpx2`) |

### Frontend
| Ferramenta | Versão | Papel |
|------------|--------|-------|
| React | 18.3 | UI |
| TypeScript | 5.9 (`strict`) | Tipagem estática |
| Vite | 7.3 | Dev server, proxy e build |
| Vitest | 4.1 | Testes (jsdom 25) |
| Testing Library | 16.3 | Testes de componentes |
| ESLint | 9.39 + typescript-eslint 8.75 | Linter |
| Prettier | 3.9 | Formatter |

As versões são as travadas em `backend/uv.lock` e `frontend/package-lock.json`.

---

## Pré-requisitos

### Backend
- Python 3.12 (o dlib e o TensorFlow podem não ter suporte a 3.13+; o `uv` usa o `.python-version`)
- CMake 3.18+ (compilação do dlib)
- Compilador C++ (`gcc`/`clang`)
- [uv](https://docs.astral.sh/uv/) instalado

```bash
# Instalar uv
curl -LsSf https://astral.sh/uv/install.sh | sh
```

### Frontend
- Node.js ≥ 20.19 (exigência do Vite 7); a CI usa Node 22
- npm 10+

### Acesso externo (celular)
- Conta gratuita no [Ngrok](https://ngrok.com)

---

## Instalação

### Backend

```bash
cd backend

# 1. Instalar dependências de produção + grupo dev (cria .venv automaticamente)
make install          # = uv sync (sem DeepFace/TensorFlow)

# 2. Baixar o modelo de landmarks do dlib (~100 MB)
make models           # = uv run python download_models.py
```

Expressões usam o DeepFace só se o extra opcional `expressions` (deepface + tf-keras, que puxa o
TensorFlow, pesado) estiver instalado; sem ele, a rota cai na heurística por landmarks:

```bash
make install-full     # = uv sync --extra expressions
```

> **opencv-contrib:** o deepface traz `opencv-contrib-python-headless` (OpenCV 5), que divide o
> pacote `cv2` com o `opencv-python` 4.x. Se depois você voltar para `make install`, a remoção do
> contrib pode apagar arquivos de `cv2/`; nesse caso, rode
> `uv sync --reinstall-package opencv-python`.

> **Apple Silicon (M1/M2/M3/M4/M5):** instale `openblas` antes:
> ```bash
> brew install openblas cmake
> export OPENBLAS="$(brew --prefix openblas)"
> make install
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

### Limites de requisição

| Situação | Resposta | Valor |
|----------|----------|-------|
| Corpo HTTP grande demais | **413** | acima de 5.065.536 bytes (`MAX_REQUEST_BODY_BYTES` em `services/limits.py`: o limite do Base64 + 64 KiB para o resto do JSON) |
| Campo `image` grande demais | **422** | Base64 com mais de 5.000.000 caracteres (`MAX_IMAGE_B64_CHARS` em `models/schemas.py`, cerca de 3,7 MB de imagem) |
| Imagem inválida ou com resolução alta demais | **400** | Base64 inválido, formato fora de JPEG/PNG/WebP ou mais pixels que 1920×1080 (`MAX_IMAGE_PIXELS`) |
| Servidor ocupado | **429** | mais de `FACEVISION_MAX_CONCURRENT` imagens ao mesmo tempo (padrão 2), com `Retry-After: 1` |

- O 413 vem do `BodySizeLimitMiddleware`, que age **antes** de o JSON ser lido. Com
  `Content-Length` acima do limite, o corpo é descartado sem ser guardado e a resposta sai com
  `Connection: close`. Isso também funciona atrás do proxy do Vite e do Ngrok. Um corpo sem
  `Content-Length` (chunked) é cortado ao passar do limite.
- Os limites de 413, 422 e 400 **não são configuráveis** por variável de ambiente; só o
  limite de concorrência é. O frontend pede 640×480 à câmera e envia quadros em JPEG, bem
  abaixo dos limites.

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

{ "image": "<base64>", "mirrored": true }
```

`mirrored` (opcional, padrão `false`, aceito nas rotas de detecção, reconhecimento, landmarks e
expressões): com `true`, os rótulos da `annotated_image` saem invertidos para ficarem legíveis
quando a interface exibe a imagem espelhada (`scaleX(-1)`). Caixas, coordenadas e pose não mudam.
O frontend sempre envia `true`.

```json
{
  "faces": [{ "x": 120, "y": 80, "width": 140, "height": 160, "confidence": 0.91 }],
  "face_count": 1,
  "processing_time_ms": 34.2,
  "annotated_image": "<base64>"
}
```

> **`confidence` na detecção é um tamanho relativo, não uma confiança.** É uma heurística,
> não uma probabilidade: área do rosto dividida por 8% da área do quadro, limitada a 0,5–1,0
> (no exemplo, 140×160 num quadro 640×480 dá 0,91). O Haar Cascade não dá confiança; o nome do
> campo foi mantido por compatibilidade. A interface mostra o valor como "Tamanho relativo".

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

Resposta de `recognize`:

```json
{
  "recognized": [{
    "name": "João Silva",
    "confidence": 0.58,
    "location": { "top": 60, "right": 280, "bottom": 240, "left": 100 }
  }],
  "unknown_count": 0,
  "annotated_image": "<base64>"
}
```

- **`confidence` no reconhecimento é uma similaridade, não uma confiança:** `1 − distância
  euclidiana` entre o embedding do rosto da imagem e o cadastro mais próximo. **Não é
  probabilidade** de a identificação estar correta. O nome do campo foi mantido por
  compatibilidade; a interface mostra o valor como "Similaridade". Um rosto só entra em
  `recognized` quando a distância é ≤ `tolerance` (com o padrão 0,6, a similaridade fica ≥ 0,4);
  os demais contam em `unknown_count`.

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
  "landmarks_status": null,
  "faces": [{
    "landmarks": [{ "x": 120, "y": 80 }, "...68 pontos"],
    "head_pose": { "pitch": 3.1, "yaw": 22.4, "roll": -1.8, "direction": "Virado para direita" },
    "box": { "top": 60, "right": 280, "bottom": 240, "left": 100 }
  }],
  "annotated_image": "<base64>"
}
```

**Pose da cabeça:** ângulos em graus, no referencial da **pessoa filmada** (imagem não
espelhada, como o navegador captura).

| Ângulo | Sinal positivo |
|--------|----------------|
| `pitch` | olhando para **cima** (negativo: para baixo) |
| `yaw` | virado para a **direita da pessoa**, que aparece à esquerda da imagem (negativo: para a esquerda dela) |
| `roll` | cabeça girada no sentido **horário** na imagem |

`direction` é "Frente" quando `|pitch|` e `|yaw|` ficam abaixo de 15°. Caso contrário, vale o
eixo que mais se moveu: "Virado para direita/esquerda" (yaw) ou "Olhando para cima/baixo"
(pitch); no empate, vale o yaw. O `roll` não entra na `direction`. No exemplo, o yaw de 22,4°
domina, então a direção é "Virado para direita". `head_pose` é `null` quando a estimativa falha.

**Sem landmarks (fallback):** se o dlib não estiver instalado, o modelo
`shape_predictor_68_face_landmarks.dat` faltar ou falhar ao carregar, a rota continua
respondendo: localiza os rostos com `face_recognition` e devolve `landmarks_available: false`,
cada rosto só com `box` (`landmarks: []`, `head_pose: null`) e o motivo em `landmarks_status`.
Esse motivo é uma mensagem fixa em português, sem caminhos locais nem o texto bruto da exceção,
para três casos: dlib não instalado, modelo ausente (rode `make models` no backend) ou falha ao
carregar o modelo. A interface mostra o aviso na página de landmarks. O detalhe técnico (nome do
arquivo e tipo da exceção) vai só para o log do servidor.

### Expressões

```http
POST /api/expressions/analyze
{ "image": "<base64>" }
```
```json
{
  "faces": [{
    "expression": "Feliz",
    "scores": { "Feliz": 0.71, "Neutro": 0.18, "Surpresa": 0.06, "Triste": 0.03, "Raiva": 0.01, "Medo": 0.01, "Nojo": 0.0 },
    "confidence": 0.71,
    "method": "deepface",
    "face_box": { "top": 60, "right": 280, "bottom": 240, "left": 100 }
  }],
  "annotated_image": "<base64>",
  "method_used": "DeepFace (deep learning)"
}
```

O que `scores` e `confidence` significam depende de `method`:

- **`"deepface"`:** os `scores` são a saída do modelo (0–1 por expressão) e **não são
  probabilidades calibradas**. `confidence` repete o score da expressão dominante. A interface
  mostra os valores em decimal ("score do modelo: 0,71"), sem "%".
- **`"heuristic"`:** quando o DeepFace não está instalado ou falha, a expressão (Feliz, Surpresa
  ou Neutro) vem da geometria dos 68 landmarks do dlib — largura e cantos da boca, abertura dos
  lábios e altura das sobrancelhas, relativas à distância entre os olhos —, sem depender da
  iluminação. Sem o modelo de landmarks, cai no brilho e no contraste do rosto (fraco). Os
  limiares são estimativas, não calibradas. Os `scores` são **valores fixos** por classe
  (ex.: 0,6 / 0,2 / 0,2). É uma
  estimativa aproximada, **não** uma probabilidade nem uma medida estatística, e `confidence` é
  só o valor fixo da expressão dominante. A interface mostra apenas a expressão com o selo
  "estimativa aproximada", sem números nem barras. `method_used` diz qual dos dois caminhos foi
  usado.

**Tolerância no reconhecimento:**

| Valor | Comportamento | Caso de uso |
|-------|---------------|-------------|
| 0.3–0.4 | Muito restritivo | Controle de acesso |
| 0.5–0.6 | Balanceado (padrão) | Uso geral |
| 0.7–0.9 | Permissivo | Testes / demos |

---

## Privacidade e dados biométricos

**O que fica guardado.** Para cada pessoa cadastrada, o backend guarda só o **nome** e um
**embedding**: um vetor de 128 números calculado a partir do rosto. Tudo fica num único arquivo
local, `backend/data/known_faces.json`, que está no `.gitignore`. **As imagens não são
armazenadas:** o cadastro e as demais rotas processam a foto em memória e a descartam ao
responder.

**Proteção que existe de fato:**

- **Permissão 0600:** o arquivo sai com permissão só do dono (0600) a cada gravação. A gravação
  cria um temporário 0600 e o põe no lugar do arquivo antigo. Um arquivo copiado ou criado por
  fora e nunca regravado mantém a permissão que tinha. A pasta `data/` segue a umask do sistema.
- **Gravação atômica:** temporário no mesmo diretório + `fsync` + `os.replace`. Uma falha no
  meio não corrompe o arquivo anterior, e um arquivo inválido nunca é sobrescrito
  automaticamente.
- **Chave de API:** listar nomes, reconhecer, cadastrar e remover exigem `X-API-Key` (veja
  [API Reference](#api-reference)).
- **Limite de concorrência** nas rotas de imagem (429 quando ocupado).

**O que não existe:**

- criptografia em repouso: o arquivo é JSON em texto puro;
- controle de acesso por usuário: a chave é única e compartilhada;
- registro de auditoria de quem leu, cadastrou ou removeu;
- política de retenção ou expiração: um cadastro fica até ser removido.

**Riscos fora do controle do app.** Um embedding é um **dado biométrico**: quem copiar o
`known_faces.json` (backup, sincronização de pasta, outra conta com acesso ao disco, cópia do
repositório com o arquivo) pode usá-lo para comparar rostos em outro sistema, sem precisar da
chave de API. A chave só protege o acesso pela API, não o arquivo no disco.

**Como remover:**

- uma pessoa: `DELETE /api/recognition/registered/{name}` (ou o botão de remover na lista da
  página Reconhecimento);
- todas: `DELETE /api/recognition/registered` (só pela API);
- ou apague `backend/data/known_faces.json` **com o backend parado**. Ele é recriado vazio no
  próximo cadastro.

As duas rotas exigem `X-API-Key`. Cópias e backups que você fez do arquivo não são afetados.

**Envio a terceiros.** O app não envia imagens, embeddings nem resultados a terceiros e não
tem telemetria. O processamento é todo local (OpenCV, dlib, face_recognition). O DeepFace,
extra opcional `expressions`, também analisa as imagens localmente, mas **baixa os pesos do
modelo pela internet na primeira execução**. Eles ficam em `~/.deepface/weights` (ou
`$DEEPFACE_HOME/.deepface/weights`), e só esses arquivos de pesos trafegam. O modelo de landmarks
do dlib também é baixado uma vez, por `make models`.

**Ngrok.** Com o túnel ligado, as imagens da câmera passam pelo serviço do Ngrok até o seu
computador. O que fica acessível para quem tiver a URL está descrito em
[Acesso pelo celular](#acesso-pelo-celular).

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

# Por nome (expressão do -k)
uv run pytest -k "pose or landmarks" -v
```

Contagem de `uv run pytest --collect-only` (2026-12-18): **237 testes em 10 arquivos**.

| Arquivo | Testes | Cobertura |
|---------|-------:|-----------|
| `test_main.py` | 26 | App, CORS (`ALLOWED_ORIGINS`), limites de payload (413/422) |
| `test_face_service.py` | 28 | decode/encode Base64, Haar Cascade, limite de resolução, parser único |
| `test_detection.py` | 13 | `POST /detect` |
| `test_recognition.py` | 53 | Cadastro, reconhecimento, listagem, remoção, chave (401/503), duplicado (409), regras de nome, quantidade de rostos, banco corrompido e falha de gravação |
| `test_storage.py` | 25 | Leitura, gravação atômica, permissão 0600, edição |
| `test_limits.py` | 24 | Limite de concorrência (429), parse da env, descarte do corpo (413) |
| `test_tracking.py` | 20 | `POST /landmarks`, geometria da pose, carga do dlib e fallback (`landmarks_status`) |
| `test_expressions.py` | 31 | `POST /analyze`, DeepFace simulado, heurística por landmarks, rótulo da imagem anotada |
| `test_download_models.py` | 5 | Download do modelo do dlib |
| `test_mirrored_labels.py` | 12 | Rótulos invertidos com `mirrored` e repasse do campo nas quatro rotas |

### Frontend

```bash
cd frontend

npm test              # executa uma vez
npm run test:watch    # modo watch
npm run test:coverage # com cobertura HTML
```

Contagem de `npm test` (2026-12-18): **117 testes em 6 arquivos**.

| Arquivo | Testes | Cobertura |
|---------|-------:|-----------|
| `api.test.ts` | 49 | Todos os métodos do cliente HTTP, chave de API, mensagens de 401/409/413/429/503, envio de `mirrored` |
| `components.test.tsx` | 43 | ResultPanel, CameraFeed, RegisterModal (chave no próprio modal), FaceList, ApiKeyField, RecognitionPage sem chave |
| `pages.test.tsx` | 9 | Modo contínuo (um quadro por vez) e rótulos dos indicadores |
| `useAnalysis.test.ts` | 7 | Análise única/contínua, descarte de respostas obsoletas |
| `useCamera.test.ts` | 5 | Estados, erro de permissão |
| `useCameraLifecycle.test.tsx` | 4 | Stream que chega depois de `stop()`/desmonte, falha do `play()` |

Verificação completa: `make check` no backend e `npm run check` + `npm run build` no frontend.

---

## Integração contínua

O workflow [`.github/workflows/ci.yml`](.github/workflows/ci.yml) roda em todo push e pull request na `main` (e manualmente, por `workflow_dispatch`), com dois jobs em paralelo no `ubuntu-latest`:

| Job | O que roda |
|-----|-----------|
| `backend` | `uv sync --locked` (Python do `.python-version`, sem o extra `expressions`) e `make check` (ruff + mypy + pytest) |
| `frontend` | `npm ci`, `npm run check` (tsc + eslint + vitest) e `npm run build`, em Node 22 |

A CI não baixa o modelo `.dat` do dlib, não instala o TensorFlow e não usa `.env` nem segredos: os testes não dependem disso.

**Primeira execução lenta:** o `uv.lock` só traz o código-fonte do dlib, então ele é compilado com CMake + C++ na primeira vez (vários minutos). A wheel compilada fica no cache do uv, com a chave derivada de `backend/uv.lock`; as execuções seguintes a reaproveitam enquanto o lock não mudar.

---

## Estrutura do projeto

```
facial-app/
├── .gitignore
├── LICENSE                     # MIT
├── README.md
├── CLAUDE.md                   # instruções do projeto para o Claude Code
├── PLANO-CORRECOES.md          # checklist das correções por etapa
├── PLANO-IMPLEMENTACAO.md      # sessões, decisões e pendências
│
├── backend/
│   ├── .python-version         # 3.12
│   ├── .env.example            # FACEVISION_API_KEY, ALLOWED_ORIGINS, FACEVISION_MAX_CONCURRENT
│   ├── pyproject.toml          # deps + extra expressions + ruff + mypy + pytest
│   ├── uv.lock
│   ├── Makefile                # install, install-full, run, check, models…
│   ├── main.py                 # FastAPI app + CORS + middleware de limite + routers
│   ├── download_models.py      # baixa o shape_predictor_68 do dlib
│   │
│   ├── models/
│   │   ├── schemas.py          # todos os schemas Pydantic tipados
│   │   └── *.dat               # modelo dlib (gitignored, ~100 MB)
│   │
│   ├── routers/
│   │   ├── detection.py        # POST /api/detection/detect
│   │   ├── recognition.py      # /api/recognition/*
│   │   ├── tracking.py         # POST /api/tracking/landmarks
│   │   └── expressions.py      # POST /api/expressions/analyze
│   │
│   ├── services/
│   │   ├── auth.py             # X-API-Key (falha fechada: 503/401)
│   │   ├── face_service.py     # decode/encode Base64, Haar Cascade
│   │   ├── limits.py           # concorrência (429) e corpo HTTP (413)
│   │   └── storage.py          # persistência JSON de embeddings (atômica, 0600)
│   │
│   ├── data/                   # gitignored
│   │   └── known_faces.json    # banco de embeddings
│   │
│   └── tests/
│       ├── conftest.py         # fixtures tipadas
│       ├── test_main.py
│       ├── test_face_service.py
│       ├── test_detection.py
│       ├── test_recognition.py
│       ├── test_storage.py
│       ├── test_limits.py
│       ├── test_tracking.py
│       ├── test_expressions.py
│       ├── test_download_models.py
│       └── test_mirrored_labels.py
│
└── frontend/
    ├── .env.example            # VITE_API_URL (opcional)
    ├── package.json            # deps + scripts
    ├── package-lock.json
    ├── tsconfig.json           # TypeScript strict
    ├── vite.config.ts          # Vite (proxy, allowedHosts) + Vitest
    ├── eslint.config.ts        # ESLint 9 flat config
    ├── .prettierrc
    ├── index.html
    │
    └── src/
        ├── main.tsx            # entry point
        ├── App.tsx             # roteamento entre abas
        ├── index.css
        ├── vite-env.d.ts       # tipos de env vars
        │
        ├── types/
        │   └── api.ts          # interfaces que espelham schemas do backend
        │
        ├── services/
        │   └── api.ts          # cliente HTTP tipado + chave de API
        │
        ├── utils/
        │   └── format.ts       # formatação decimal dos indicadores
        │
        ├── hooks/
        │   ├── useCamera.ts    # webcam, captura, lifecycle
        │   ├── useAnalysis.ts  # análise única/contínua, um quadro por vez
        │   └── useInterval.ts  # timer do modo contínuo
        │
        ├── components/
        │   ├── ApiKeyField.tsx # campo da chave (sessionStorage)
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
            ├── components.test.tsx
            ├── pages.test.tsx
            ├── useAnalysis.test.ts
            ├── useCamera.test.ts
            └── useCameraLifecycle.test.tsx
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
   cd backend && make install   # ou make install-full para o extra expressions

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

Distribuído sob a licença MIT. Copyright (c) 2026 Jhonatta Wesley. Veja [`LICENSE`](LICENSE).

---

<p align="center">
  Construído com FastAPI · OpenCV · face_recognition · React · TypeScript
</p>
