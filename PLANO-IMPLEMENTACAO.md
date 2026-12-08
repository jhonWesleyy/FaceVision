# Plano de implementação — FaceVision

Este documento organiza a implementação dos ajustes identificados na revisão técnica do FaceVision. O trabalho está dividido em sessões independentes para facilitar revisão, validação e retomada em novas conversas com o Claude Code.

## Instruções para cada sessão do Claude Code

Ao iniciar uma sessão, use uma solicitação semelhante a esta:

> Leia `CLAUDE.md`, `PLANO-CORRECOES.md` e `PLANO-IMPLEMENTACAO.md`. Identifique a primeira sessão pendente e execute somente essa sessão. Siga o escopo e os critérios de aceite do plano. Não inicie sessões posteriores. Atualize o status desta sessão neste arquivo apenas depois de concluir as alterações e executar as verificações previstas. Se houver bloqueio, registre-o em “Status, decisões e pendências” e pare sem marcar a sessão como concluída.

Regras gerais:

- Trabalhe somente na sessão solicitada e não antecipe mudanças de sessões futuras.
- Antes de editar, inspecione os arquivos relevantes e o estado do Git. Preserve alterações preexistentes.
- Siga `CLAUDE.md`: textos, comentários e docstrings em português do Brasil; tipagem estrita; não desative regras de lint nem enfraqueça verificações.
- Mantenha schemas Pydantic, tipos TypeScript, documentação e testes sincronizados quando o contrato mudar.
- Não inclua chaves reais, imagens, Base64 ou embeddings em logs, testes ou documentação.
- Rode as verificações indicadas para a sessão. Não declare sucesso sem executar os comandos e examinar a saída.
- Não faça commit, push, deploy ou publicação, salvo solicitação explícita do usuário.
- Ao terminar, resuma arquivos alterados, decisões, comandos executados e pendências.

## Ordem e status

Marque uma sessão como concluída somente quando seu critério de aceite for atendido. Use `[ ]` para pendente, `[~]` para em andamento e `[x]` para concluída.

- [x] Sessão 1 — autenticação no frontend e proxy/Ngrok
- [x] Sessão 2 — armazenamento seguro, validação do cadastro e falhas do DeepFace
- [x] Sessão 2B — exposição da API: leitura protegida e limite de carga
- [x] Sessão 3 — métricas, pose da cabeça, dlib, chamadas periódicas, câmera, payloads e privacidade
- [x] Sessão final — revisão integrada e verificações completas

---

## Sessão 1 — Autenticação no frontend e proxy/Ngrok

### Objetivo

Completar o fluxo de escrita protegido por chave de API na interface e alinhar a configuração do frontend para uso local e via Ngrok.

### Escopo

1. **Chave de API na interface**
   - Permitir informar, atualizar e apagar a chave `FACEVISION_API_KEY` usada pelo backend.
   - Guardar o valor exclusivamente em `sessionStorage`; nunca em `VITE_*`, código compilado, URL, logs ou telemetria.
   - Depois de salva, indicar apenas que existe uma chave configurada, sem exibir o valor completo.
   - Enviar `X-API-Key` apenas nas operações de escrita protegidas: cadastro e exclusões existentes.
   - Não enviar a chave em leitura, health check ou reconhecimento.
   - Sem chave configurada, orientar a pessoa a configurá-la antes de tentar escrever.
   - Apresentar mensagens úteis para 401 (chave ausente/incorreta), 409 (nome já cadastrado) e 503 (escrita desativada no servidor).

2. **Proxy e acesso externo**
   - Usar chamadas relativas por padrão no cliente HTTP.
   - Configurar o proxy do Vite para `/api` e `/health` apontando ao backend local.
   - Restringir `server.allowedHosts` aos domínios Ngrok necessários, sem aceitar qualquer host.
   - Atualizar `frontend/.env.example` e a seção de acesso pelo celular no README, documentando o fluxo com um único túnel quando compatível com a implementação.
   - Confirmar que o header de autenticação atravessa o proxy sem ser exposto em URL ou logs.

3. **Testes**
   - Cobrir envio do header nas operações de escrita.
   - Cobrir ausência de chave e garantir que não ocorre chamada indevida.
   - Cobrir que chamadas de leitura/reconhecimento não recebem o header.
   - Cobrir mensagens para 401, 409 e 503 e os controles da interface relevantes.
   - Nunca usar uma chave real nos testes.

### Critérios de aceite

- Cadastro e exclusão enviam `X-API-Key` quando configurada e não enviam o header em operações de leitura.
- A chave fica somente em `sessionStorage` e não aparece em bundle, URL, logs ou telemetria.
- As respostas 401, 409 e 503 têm mensagens claras.
- `/health` e `/api` funcionam pela configuração padrão do proxy local.
- README e exemplos correspondem à configuração implementada.
- `npm run check` e `npm run build` passam.

### Verificações

Em `frontend/`:

```bash
npm run check
npm run build
```

---

## Sessão 2 — Armazenamento de embeddings, validação do cadastro e falhas do DeepFace

### Objetivo

Evitar perda/corrupção do banco local de embeddings, impedir cadastros ambíguos ou impossíveis de remover e tornar explícito o resultado de falhas na análise de expressões.

### Escopo A — armazenamento de embeddings

Revise `backend/services/storage.py` e seus usos, especialmente em `backend/routers/recognition.py`.

- Evitar que gravações concorrentes sobrescrevam alterações umas das outras.
- Usar gravação atômica: arquivo temporário no mesmo diretório, gravação completa e substituição do destino somente ao final; sincronizar os dados quando apropriado.
- Escolher e documentar sincronização compatível com o servidor ASGI e o modelo de execução adotado. Se necessário, tornar a sequência de leitura-modificação-gravação uma operação coordenada, não apenas proteger a gravação final.
  - **Decisão do planejamento:** o modelo suportado é **um único processo** uvicorn (é o que `make run` faz). As rotas são `def` síncronas e rodam no threadpool, então um `threading.Lock` de módulo envolvendo toda a sequência carregar → alterar → gravar basta. Gravação com arquivo temporário no mesmo diretório + `flush` + `os.fsync` + `os.replace`. Vários workers **não** são suportados; documentar isso no README em vez de implementar trava entre processos.
- Validar JSON, nomes, dimensão 128 dos embeddings, conversão para `float64` e valores finitos.
- Não sobrescrever automaticamente banco inválido ou corrompido. Retornar erro controlado e registrar diagnóstico sem expor dados biométricos.
- Manter compatibilidade com arquivos atuais que sejam válidos.
- Adicionar testes para arquivo corrompido, dados inválidos, falha de gravação e operações concorrentes relevantes.

### Escopo B — validação do cadastro (achados da revisão de 2026-11-10)

Revise `backend/models/schemas.py`, `backend/routers/recognition.py` e o `RegisterModal`.

- **Nomes:** normalizar com `strip()` e Unicode NFC antes de validar e comparar (evita "José" duplicado em duas formas). Recusar com 422: nome vazio após o `strip`, caracteres de controle e `/`. Manter o limite de 100 caracteres. A regra fica num único lugar (validador Pydantic) e a mensagem é clara em português.
- **Remoção de nomes legados:** trocar a rota para `DELETE /registered/{name:path}`, para que um nome antigo com `/` (cadastrado antes da regra) ainda possa ser removido. O carregamento do banco aceita esses nomes legados; só o cadastro novo aplica a regra.
- **"Apagar tudo":** `DELETE /registered` continua só na API (operação destrutiva, protegida por chave). Não criar botão na interface; documentar no README.
- **Rosto único no cadastro:** `register_face` hoje usa `encodings[0]` (rosto arbitrário). Recusar com 422 quando não houver exatamente um rosto, com mensagens distintas para "nenhum rosto" e "mais de um rosto". Confirmar que o `RegisterModal` mostra o `detail` recebido.
- Testes: nome só com espaços, com `/`, com caractere de controle e em formas Unicode equivalentes (409 na segunda); remoção de nome legado com `/`; cadastro com 0, 1 e 2 rostos (mockando `face_recognition`).

### Escopo C — análise de expressões

Revise `backend/routers/expressions.py`.

- Remover captura indiscriminada de exceções sem diagnóstico.
- Distinguir ausência de rosto de erro do modelo.
- Em falha do DeepFace, usar o fallback heurístico, se disponível, e identificar corretamente método e resultado.
- Se não houver fallback utilizável, responder com erro HTTP adequado e mensagem segura.
- Registrar detalhes técnicos usando logger, sem imagem, Base64 ou dados biométricos.
- Adicionar testes para DeepFace ausente, exceção durante análise, fallback e resposta de sucesso. O `deepface` não é instalado pelo `uv sync` padrão: os testes simulam o módulo (monkeypatch em `DEEPFACE_AVAILABLE` e `_DeepFace`), sem instalar TensorFlow.

### Critérios de aceite

- Gravação incompleta não substitui o arquivo válido existente.
- Atualizações simultâneas não são perdidas silenciosamente no processo suportado.
- Dados inválidos não são aceitos nem sobrescritos automaticamente.
- Respostas não dizem que DeepFace foi usado quando o fallback foi aplicado.
- Cadastro recusa nomes inválidos e fotos sem exatamente um rosto; nomes legados com `/` podem ser removidos.
- Logs ajudam a diagnosticar falhas sem conter dados sensíveis.
- `make check` passa em `backend/`; se o frontend for alterado, `npm run check` também passa.

### Verificações

Em `backend/`:

```bash
make check
```

Em `frontend/`, se algum arquivo dele mudar:

```bash
npm run check
```

---

## Sessão 2B — Exposição da API: leitura protegida e limite de carga

### Objetivo

Fechar o que fica exposto quando a URL do Ngrok está ativa: dados biométricos legíveis sem chave e rotas pesadas sem nenhum limite.

### Contexto

Hoje `GET /api/recognition/registered` e `POST /api/recognition/recognize` não exigem chave. Com o túnel ligado, qualquer pessoa com a URL lista os nomes cadastrados e identifica pessoas enviando uma foto. Todas as rotas de imagem rodam dlib/OpenCV em CPU sem limite de chamadas.

### Decisões do planejamento (o usuário pode vetar antes de executar)

- **Leitura biométrica protegida:** `GET /registered` e `POST /recognize` passam a exigir `X-API-Key`, com a mesma regra de falha fechada (503 sem chave no servidor, 401 sem chave ou com chave errada). Detecção, landmarks e expressões continuam abertas: não leem dados armazenados.
- **Limite por concorrência, não por IP:** atrás do proxy do Vite e do Ngrok todo cliente chega como `127.0.0.1`, então limite por IP não funciona, e confiar em `X-Forwarded-For` sem validação permite burlar. Usar um semáforo global para as rotas de imagem: aquisição sem espera; ocupado → **429** com `Retry-After`. Máximo configurável por `FACEVISION_MAX_CONCURRENT` (padrão 2), documentado no `.env.example`.

### Escopo

- Backend: aplicar `require_api_key` nas duas rotas de leitura; criar a dependência de concorrência em `services/` e aplicá-la às cinco rotas de imagem; testes de 401/503 nas leituras e de 429 com o semáforo cheio.
- Frontend: `auth: true` em `listRegistered` e `recognizeFaces`. O `FaceList` hoje engole erros e mostra lista vazia: sem chave ou com 401, mostrar orientação para configurar a chave em vez de "Nenhum rosto registrado". Os botões de reconhecimento orientam quando falta chave. No modo contínuo, 429 descarta o quadro em silêncio (sem piscar erro na tela).
- Mensagem para 429 em `messageFor`.
- README: tabela de rotas indicando quais exigem chave; seção do Ngrok avisando o que fica exposto.
- Testes no frontend: header presente nas novas rotas protegidas, ausência de chamada sem chave, estado do `FaceList` sem chave, tratamento de 429.

### Critérios de aceite

- Sem chave, nenhuma rota que leia nomes ou embeddings responde com dados.
- Com mais requisições simultâneas que o limite, as excedentes recebem 429 e o servidor continua respondendo.
- A interface não mostra "nenhum rosto registrado" quando o motivo real é falta de chave.
- `make check`, `npm run check` e `npm run build` passam.

### Dependência

A Sessão 3 (Escopo C) evita disparar um quadro com o anterior pendente, o que reduz os 429 do modo contínuo. As duas mudanças são independentes; esta sessão só precisa tratar o 429.

---

## Sessão 3 — Métricas, pose da cabeça, dlib, chamadas periódicas, câmera, payloads e privacidade

### Objetivo

Resolver os demais pontos de atenção sem misturar esta sessão às alterações de autenticação, armazenamento, DeepFace ou exposição da API.

### Escopo A — semântica dos indicadores

- Revise os valores chamados `confidence` na detecção Haar e no reconhecimento, e os `scores` fixos da heurística de expressões (0,6/0,2/0,2 escolhidos por brilho e contraste), que a interface hoje mostra como porcentagem de confiança.
- Não os apresente como probabilidades calibradas.
- Na detecção, renomeie ou documente o valor como heurística relacionada ao tamanho, preservando compatibilidade quando razoável.
- No reconhecimento, explique que o valor deriva da distância entre embeddings e não é probabilidade de identidade correta.
- Se alterar schemas, alinhe Pydantic, TypeScript, interface, documentação e testes na mesma mudança.
- Se houver quebra necessária, documente a alteração e a estratégia de compatibilidade.

### Escopo B — inicialização do dlib e modelo

- Substitua falhas silenciosas de inicialização por logging claro.
- Preserve o fallback de detecção quando os landmarks não estiverem disponíveis.
- Exponha o estado de disponibilidade de forma compreensível, sem revelar caminhos locais sensíveis.
- Adicione testes para modelo ausente e falha de inicialização.

### Escopo B2 — pose da cabeça: pitch deslocado em 180° (bug confirmado em 2026-11-11)

Confirmado rodando o backend com fotos reais: todo rosto frontal sai com
`pitch` perto de ±180° e `direction = "Olhando para cima"` (ex.: retrato frontal → pitch 166°;
outros retratos frontais → 152,9° e 175,2°/−175,0°). O `yaw` está coerente (inverte o sinal em
imagem espelhada); só o `pitch` está errado.

- **Causa confirmada em 2026-11-22** (simulação com `cv2.projectPoints`): `_MODEL_POINTS_3D` usa
  Y para cima e Z para fora do rosto, enquanto a câmera do OpenCV usa Y para baixo e Z para a
  frente. Rosto frontal sintético → código atual devolve pitch −180°. Convertendo o modelo para a
  convenção da câmera (multiplicar por `diag(1, −1, −1)`), o frontal dá 0/0/0 e "Frente".
- **Segunda causa (confirmada em 2026-11-24):** `cv2.SOLVEPNP_ITERATIVE` sem estimativa inicial
  converge para a solução espelhada, com a cabeça **atrás** da câmera (`tvec[2] < 0`, roll ≈ 180°),
  mesmo com o modelo convertido. Com `cv2.SOLVEPNP_SQPNP` a solução é a correta (tz > 0, erro de
  reprojeção < 1 px). Corrigir as duas coisas: converter o modelo **e** trocar o solver, rejeitando
  (`None`) qualquer solução com `tvec[2] <= 0`.
- **Correção de premissa (2026-11-24):** a versão anterior deste plano dizia "queixo se afastando →
  olhando para cima". **Está invertido.** Quando o queixo se afasta da câmera, o nariz aponta para
  baixo: a pessoa olha **para baixo**. Olhar para cima aproxima o queixo da câmera.
- **Convenção de sinais adotada** (definida na Sessão 3, checkpoint de 2026-11-24): pitch > 0 =
  olhando para cima; yaw > 0 = virado para a **direita da pessoa**; roll > 0 = giro horário na
  imagem. Na `direction`, vale o eixo que mais se moveu. Resultados simulados com modelo
  convertido + SQPNP, antes de ajustar o sinal do yaw: frontal 0/0/0 "Frente"; nariz para baixo
  −17,5° "Olhando para baixo"; nariz para cima +18,5° "Olhando para cima"; virar para cada lado
  |yaw| ≈ 27,4°; roll puro 25° "Frente".
- Corrigir de forma fundamentada (ex.: espelhar o Y do modelo 3D ou normalizar os ângulos
  extraídos), sem "−180 no final" sem justificativa escrita no código.
- Validar também as faixas de `direction` depois da correção: com pitch correto, "Olhando para
  cima/baixo" e "Virado para esquerda/direita" precisam corresponder ao movimento real
  (atenção ao sinal do yaw: a convenção atual chama yaw > 15 de "esquerda" — conferir com a
  simulação e documentar qual referencial vale, o da pessoa ou o do espectador).
- **Teste sem fotos no repositório:** gerar os 6 pontos 2D com `cv2.projectPoints` a partir de um
  rosto sintético **definido no teste, na convenção da câmera** (queixo abaixo do nariz na imagem,
  nariz mais perto da câmera). **Não** projetar o próprio `_MODEL_POINTS_3D`: com rotação
  identidade isso gera um rosto de cabeça para baixo que o código atual aceita como "Frente"
  (verificado), ou seja, o teste passaria com o bug. Casos mínimos, descritos pelo movimento
  físico e não só pelo número: frontal → "Frente"; nariz apontando para baixo (queixo se
  afastando) → "Olhando para baixo"; nariz apontando para cima (queixo se aproximando) →
  "Olhando para cima"; virar para cada lado → rótulo coerente com o
  referencial documentado; roll puro → "Frente". Tolerância de poucos graus nos ângulos. Isso exige testar `_estimate_head_pose` com os pontos 2D injetados
  (hoje ela recebe um `shape` do dlib; extrair a parte geométrica para uma função testável que
  recebe os 6 pontos é aceitável e não muda o contrato HTTP).
- Schemas e frontend não mudam: só os valores passam a ser corretos.

### Escopo C — modo contínuo de análise e ciclo de vida da câmera

- Evite disparar nova análise enquanto a requisição anterior estiver pendente.
- Evite que respostas antigas sobrescrevam resultados mais recentes.
- Ao parar a câmera, desativar o modo contínuo ou desmontar a página, ignore/cancele resultados obsoletos e libere o estado de carregamento corretamente.
- **Câmera órfã:** em `useCamera.start()`, se o componente desmontar (troca de aba) ou `stop()` for chamado enquanto `getUserMedia` está pendente, o stream criado depois nunca é parado e a câmera fica ligada. Ao resolver, verificar se a captura ainda é desejada (ref de montagem ou contador de geração) e, se não for, parar as tracks na hora. O mesmo vale se `video.play()` falhar.
- Adicione testes para chamadas concorrentes, ordenação de respostas, encerramento do modo contínuo e para o stream que chega depois do desmonte (as tracks recebem `stop()`).

### Escopo D — limites de payload

- Revise o limite atual de Base64 considerando corpo JSON, memória de decodificação e as imagens realmente enviadas pelo navegador.
- Ajuste limite, configuração do servidor e validação somente com justificativa técnica.
- Garanta mensagens claras e testes para payload acima do limite.

### Escopo E — privacidade biométrica

- Documente onde os embeddings são armazenados, como removê-los e as limitações da proteção atual do arquivo local.
- Não alegue conformidade legal, criptografia ou controles que não estejam implementados.
- Não adicione coleta externa, telemetria ou envio de imagens/embeddings a terceiros.

### Critérios de aceite

- A interface não exibe os indicadores como probabilidades calibradas.
- Falhas de inicialização do dlib são observáveis e o fallback permanece funcional.
- Rosto frontal produz pitch/yaw/roll próximos de zero e `direction = "Frente"`; o teste por projeção cobre rotações conhecidas.
- O modo contínuo não acumula chamadas nem aplica respostas obsoletas.
- Nenhum caminho deixa a câmera ligada depois de parar ou trocar de aba.
- Limites de payload e mensagens têm cobertura de testes.
- Documentação explica o armazenamento biométrico e suas limitações sem promessas não implementadas.
- `make check` em `backend/`, `npm run check` e `npm run build` passam.

### Verificações

```bash
# Em backend/
make check

# Em frontend/
npm run check
npm run build
```

---

## Sessão final — Revisão integrada e verificações completas

### Objetivo

Revisar o conjunto de alterações das sessões anteriores, detectar inconsistências entre camadas e executar todas as verificações finais.

### Escopo

- Ler o diff completo e revisar a consistência de autenticação, proxy, persistência, respostas de erro, schemas, tipos, interface e documentação.
- Procurar segredos, Base64, imagens ou embeddings adicionados acidentalmente ao repositório ou aos logs.
- Confirmar que não houve enfraquecimento de lint, mypy, TypeScript ou testes.
- Corrigir problemas encontrados que pertençam ao escopo deste plano; se uma correção exigir decisão de produto, registrar a pendência em vez de inventar comportamento.
- Não iniciar funcionalidades novas nem refatorações sem relação com os objetivos.
- **Documentação defasada (revisão de 2026-11-10):**
  - README: alinhar as versões das tabelas de stack com `package.json` e `pyproject.toml` (hoje cita Vite 5.4 e Vitest 2.1; o projeto usa Vite 7.3 e Vitest 4.1), Python 3.12 e a contagem real de testes.
  - Licença: o README exibe selo MIT, mas não há `LICENSE`. **Decisão do usuário:** confirmar MIT (e o nome do titular) para criar o arquivo; sem confirmação, remover o selo. Não inventar o titular.
  - Absorver a Etapa 7 do `PLANO-CORRECOES.md` e marcá-la lá ao final.

### Critérios de aceite

- Todas as sessões anteriores estão marcadas como concluídas e os critérios correspondentes continuam satisfeitos.
- Backend e frontend passam as verificações completas.
- README, `.env.example`, schemas Pydantic e tipos TypeScript estão coerentes com a implementação.
- O relatório final lista alterações, comandos executados, resultados e limitações remanescentes.

### Verificações finais

Em `backend/`:

```bash
make check
```

Em `frontend/`:

```bash
npm run check
npm run build
```

---

## Status, decisões e pendências

Registre abaixo decisões que afetem sessões futuras, verificações que não puderam ser executadas, bloqueios e riscos aceitos. Não registre chaves, imagens, Base64 ou embeddings.

### Sessão 1 (concluída em 2026-11-10, commit `63bea24`)

Decisões:
- Para o aceite (`npm run check` verde) foi preciso incluir a base da Etapa 5 do
  `PLANO-CORRECOES.md` (tsc, ESLint, testes do `useCamera`) e aplicar antes a Etapa 4B
  (Vite 7.3 / Vitest 4.1 / plugin-react 5.2), que remove o erro de tipos vite×rollup sem `skipLibCheck`.
- Cliente HTTP: `request()` único, `ApiRequestError` com `status`, URL relativa por padrão
  (`VITE_API_URL` opcional). Chave em `sessionStorage` (`facevision.apiKey`); `X-API-Key` só em
  `registerFace` e `deleteRegistered`; sem chave, a chamada é recusada antes do `fetch`; 401 apaga
  a chave salva. `DELETE /registered` (apagar tudo) não existe no cliente e continua fora.
- Interface: componente `ApiKeyField` na página Reconhecimento (só indica "Chave configurada");
  `RegisterModal` orienta quando falta chave; `FaceList` troca o `alert` por erro inline (`role="alert"`).
- Vitest roda com `execArgv: ["--no-experimental-webstorage"]`: no Node 25+ o webstorage nativo
  encobre o do jsdom (`localStorage` vira `undefined`). Não afrouxa nenhuma verificação.
- Proxy de `/api` e `/health`; `allowedHosts: [".ngrok-free.app", ".ngrok.app"]`. Verificado com
  backend real (chave fictícia): `/health` e `/api/...` 200 via proxy; DELETE sem header/errado 401,
  com header certo 404 (header atravessa o proxy); host fora da lista 403; chave ausente dos logs.

Pendências e riscos aceitos:
- `npm audit`: 7 moderate — `minimatch` (GHSA-g3hv-75wg-m249) via `typescript-eslint` ≤8.72.2,
  dependência só de desenvolvimento, sem versão estável corrigida (só 8.72.3-alpha). Não foi forçado
  override fora do semver declarado. Revisar quando sair `typescript-eslint` estável > 8.72.2.
- Teste real no celular via `ngrok http 5173` (aceite da Etapa 6) não foi executado: é manual.
- Sugestão (não aplicada): registrar a armadilha do webstorage do Node 25+ no `CLAUDE.md`.

### Sessão 2 (concluída em 2026-11-11, commit `199ab18`)

Decisões:
- Armazenamento (`services/storage.py`): `edit_known_faces()` (context manager) faz
  carregar → alterar → gravar sob um `threading.Lock` de módulo; exceção dentro do bloco não
  grava. Gravação atômica: `NamedTemporaryFile` no mesmo diretório + `flush` + `os.fsync` +
  `os.replace` + `fsync` do diretório (melhor esforço); em falha o temporário é apagado. O
  arquivo novo nasce com permissão 0600 (antes seguia a umask). Só um processo uvicorn é
  suportado (documentado no README e na docstring).
- Validação na leitura: raiz objeto, nome texto não vazio (legados com `/` aceitos sem
  normalizar), 128 números finitos (sem `bool`) convertidos para `float64`. Falha gera
  `FacesDatabaseError`; handler em `main.py` responde **500** com mensagem segura (distinta para
  falha de gravação, `FacesDatabaseWriteError`). Log só com caminho, tipo do erro e índice da
  entrada. Banco inválido nunca é sobrescrito, **inclusive pelo `DELETE /registered`**.
- Cadastro: `field_validator` em `RegisterPayload.name` (strip + NFC; vazio, `/`, categoria
  Unicode `Cc` e >100 após normalizar → 422 via `PydanticCustomError`, mensagem em pt-BR). O
  409 compara com os nomes existentes também em strip + NFC (pega legado em outra forma).
  Detecção e embedding rodam fora da trava; a checagem de duplicata é refeita sob a trava.
  Exatamente um rosto: `face_locations` → 0 ou >1 dão 422 com mensagens distintas.
- `DELETE /registered/{name:path}` remove por nome **exato** (literal ou `%2F`).
- Frontend: `readDetail` junta os `msg` quando `detail` é lista (422 do Pydantic), senão o
  modal mostraria "HTTP 422". Formato dos schemas não mudou; `types/api.ts` só ganhou comentário.
- Expressões: `_analyze_deepface` não captura exceções e valida o formato da resposta
  (`DeepFaceResultError`); `face_confidence <= 0` = sem rosto (lista vazia, método DeepFace).
  Falha do DeepFace → `logger.warning` só com o tipo da exceção e heurística com
  `method_used = "Heurística OpenCV (DeepFace falhou nesta imagem)"` e `method="heuristic"`.
  Heurística falhando → 500 "Não foi possível analisar as expressões desta imagem.".
  Saíram os dois `# type: ignore` do parse.

Verificações (2026-11-11): `make check` em `backend/` — ruff ok, mypy ok (23 arquivos), 162
testes passando; `npm run check` em `frontend/` — tsc ok, eslint ok, 79 testes passando. O teste
de concorrência (20 threads) foi conferido falhando com a trava trocada por `nullcontext`.

Pendências:
- Tabela de testes do README está defasada (contagens antigas, sem `test_storage.py`) → Sessão final.
- Comportamento com o DeepFace real (formato de `face_confidence` sem rosto) só foi testado com
  simulação; vale conferir manualmente se o extra `expressions` for instalado.

### Sessão 2B (concluída em 2026-11-11, commit `ff0bb01`)

Decisões confirmadas pelo usuário em 2026-11-11: leitura biométrica protegida por chave; limite
padrão 2; sem chave, Reconhecer e Contínuo ficam desabilitados com aviso.

Decisões:
- `GET /registered` e `POST /recognize` usam `require_api_key` (falha fechada: 503/401). A
  mensagem 503 virou genérica ("Rotas protegidas desativadas…"), no backend e no frontend.
  Detecção, landmarks e expressões seguem abertas.
- `services/limits.py`: `ConcurrencyLimiter` (`BoundedSemaphore`, `acquire(blocking=False)`) e a
  dependência `limit_image_concurrency` nas 5 rotas de imagem; sem vaga → 429 com
  `Retry-After: 1`, sem fila. `FACEVISION_MAX_CONCURRENT` (padrão 2) é lido no import; valor
  inválido (não inteiro ou < 1) impede a inicialização. A chave é checada **antes** do limite
  (requisição recusada não ocupa vaga). `GET /registered` e os DELETE não entram no limite.
- Frontend: `auth: true` em `listRegistered`/`recognizeFaces`; helpers `isBusyError`,
  `isAuthError` e `uiErrorMessage(err, fromInterval)`. As 4 páginas usam `analyze(true)` no
  intervalo: 429 no modo contínuo descarta o quadro sem mensagem; no clique manual mostra
  "Servidor ocupado…". `FaceList` recebe `keyConfigured` (recarrega quando a chave muda) e, sem
  chave/401/erro, mostra o motivo em vez de "Nenhum rosto registrado". Na página de
  Reconhecimento um 401 relê a chave e o modo contínuo desliga quando ela some.
- Textos do `ApiKeyField`, `.env.example` e README (tabela de rotas com chave/limite, aviso do que
  fica exposto no Ngrok, variável `FACEVISION_MAX_CONCURRENT`) atualizados.

Verificações (2026-11-11): `make check` — ruff ok, mypy ok (25 arquivos), 188 testes passando;
`npm run check` — tsc ok, eslint ok, 89 testes passando; `npm run build` ok. Teste com threads
confirma 429 para a requisição excedente enquanto a primeira roda e `/health` respondendo.
`FACEVISION_MAX_CONCURRENT=0` derruba o import de `main` com mensagem clara.

Pendências:
- Teste manual pelo celular (Ngrok) com o modo contínuo e a chave configurada não foi executado.

### Sessão 3 (concluída em 2026-12-07, commits `d8cffb2`, `f2cc046`, `81bcd2f` + fechamento do Escopo E)

O código de A a D entrou nos três commits de 2026-11-24 a 2026-11-27. O fechamento de 2026-12-07
auditou os critérios contra o código, corrigiu a lacuna do Escopo A no DeepFace, escreveu o
Escopo E e atualizou o README, que nenhum dos três commits tinha tocado.

Decisões:
- **A — semântica dos indicadores:** os nomes dos campos foram mantidos por compatibilidade e o
  contrato não quebrou. O significado de cada um está no `description` (Pydantic) e no
  comentário espelhado em `types/api.ts`:
  - detecção `confidence` = tamanho relativo (área ÷ 8% do quadro, limitada a 0,5–1,0);
  - reconhecimento `confidence` = similaridade 1 − distância, não probabilidade;
  - expressões: `scores` são do modelo (DeepFace) ou valores fixos (heurística).

  A interface usa os rótulos "Tamanho relativo" e "Similaridade", em decimal (`formatDecimal`),
  sem "%". A heurística mostra só a expressão com o selo "estimativa aproximada". **Correção de
  2026-12-07 (decisão do usuário):** o DeepFace ainda mostrava "87,0% (score do modelo)", "%" nas
  barras e "Feliz 50%" na imagem anotada. Agora mostra "score do modelo: 0,87", barras com o
  valor em decimal e "Feliz (score 0.50)" na imagem. Testes: `pages.test.tsx` (sem "%" em
  nenhuma página) e `test_expressions.py::TestAnnotatedLabel`.
- **B — dlib:** `load_landmarks()` separa três falhas: dlib ausente, modelo ausente e falha ao
  carregar. Cada uma gera um log `warning` com o nome do arquivo e o tipo da exceção, nunca o
  caminho nem a mensagem bruta, e vira uma mensagem fixa em `TrackingResult.landmarks_status`
  (`str | None`, espelhado em TS). O fallback via `face_recognition` foi preservado. A
  `TrackingPage` mostra o aviso. Testes: `test_tracking.py::TestLoadLandmarks` (4 casos,
  inclusive caminho ausente do log e do status) e `TestTrackingFallback` (HTTP).
- **B2 — pose:** o modelo 3D foi levado para a convenção da câmera com `diag(1, −1, −1)`
  (rotação, não espelho), o solver passou a ser o `SOLVEPNP_SQPNP` e soluções com
  `tvec[2] <= 0` são rejeitadas. A parte geométrica foi extraída para
  `_head_pose_from_points`. Convenção: pitch > 0 = para cima; yaw > 0 = direita da pessoa;
  roll > 0 = horário. Para a `direction`, o limiar é 15° e vale o eixo que mais se moveu (yaw no
  empate). Testes por projeção (`cv2.projectPoints`) cobrem frontal, nariz para baixo, nariz
  para cima, os dois lados e roll puro.
- **C — contínuo e câmera:** o hook `useAnalysis` processa um quadro por vez (o tick é pulado
  enquanto há requisição pendente) e usa uma geração para descartar respostas obsoletas depois
  de `cancel()`, desmonte, parar a câmera ou desligar o contínuo. O `useCamera` também usa
  geração: um stream que chega depois de `stop()` ou do desmonte, ou cujo `play()` falha, tem as
  tracks paradas. Testes: `useAnalysis.test.ts`, `useCameraLifecycle.test.tsx` e
  `pages.test.tsx`.
- **D — payload:**
  - `MAX_IMAGE_B64_CHARS = 5_000_000` foi mantido, com medições na justificativa do
    `schemas.py`; acima disso a resposta é 422 em pt-BR.
  - Novo `BodySizeLimitMiddleware` (`services/limits.py`): **413** acima de
    `MAX_REQUEST_BODY_BYTES = 5_065_536` (Base64 + 64 KiB). Com `Content-Length` o corpo é
    descartado (com teto de 2× o limite) e a resposta sai com `Connection: close`, para o 413
    atravessar os proxies do Vite e do Ngrok; um corpo chunked é cortado no meio.
  - O limite não é configurável por env, de propósito: nenhuma variável nova, e o
    `.env.example` não mudou.
  - Testes: `test_main.py::TestPayloadLimits` e `test_limits.py::TestBodyDiscard`.
- **E — privacidade:** nova seção "Privacidade e dados biométricos" no README. Ela cobre:
  - o que fica guardado: nome + 128 números em `backend/data/known_faces.json`, sem imagens;
  - a proteção que existe: 0600 a cada gravação, gravação atômica, chave para ler e escrever e
    limite de concorrência;
  - o que não existe: criptografia em repouso, controle por usuário, auditoria e retenção;
  - o risco de cópia do arquivo;
  - a remoção: duas rotas DELETE ou apagar o arquivo com o backend parado;
  - os downloads da primeira execução: só os pesos do DeepFace e o modelo do dlib, com nada
    enviado a terceiros;
  - um link para o aviso do Ngrok.

  Não há alegação de conformidade legal. O 0600 não tinha teste: foi criado
  `test_storage.py::TestSave::test_file_is_owner_only_after_each_save`.
- **README alinhado:**
  - `confidence` explicado por rota, com exemplo de resposta do `recognize`;
  - `scores` do DeepFace × heurística;
  - `landmarks_status` e o fallback;
  - tabela "Limites de requisição" (413/422/400/429 com os valores reais);
  - convenção de sinais da pose, com o exemplo `head_pose` 3.1/22.4/−1.8 "Virado para direita".

Verificações (2026-12-07, macOS, Python 3.12, Node 26.14):
- `make check` em `backend/`: ruff ok, mypy ok (25 arquivos), **216 testes** passando;
- `npm run check` em `frontend/`: tsc ok, eslint ok, **110 testes** (6 arquivos) passando;
- `npm run build`: ok.

Cada comportamento HTTP citado no README tem teste: 413 (`test_main.py`, 3 casos), 422 do Base64
(`test_main.py`, `test_detection.py`), 400 (várias rotas), 429 (`test_limits.py`) e
`landmarks_status` (`test_tracking.py`).

Pendências (→ Sessão final):
- 8 avisos de `act(...)` nos testes do frontend: 6 no `FaceList` (antigos) e **2 novos no
  `DetectionPage`**, vindos do `pages.test.tsx` da Sessão 3. Os testes passam, mas os avisos
  sujam a saída.
- Depreciação do `httpx` no `TestClient` do Starlette (aviso no pytest).
- README: versões da stack, Python 3.12, contagem e tabela de testes, árvore do projeto (faltam
  `test_storage.py`, `test_limits.py`, `test_tracking.py`, `test_expressions.py`,
  `useAnalysis.ts`, `ApiKeyField.tsx`, `pages.test.tsx` etc.) e licença.
- DeepFace real não testado. Falta confirmar o formato dos scores, o texto "score do modelo"
  com valores reais e o host exato de onde ele baixa os pesos: só o `weight_utils.py`
  upstream foi lido; o `Emotion.py` deu 404. O README diz apenas que ele baixa pela internet
  para `~/.deepface/weights`.
- A pasta `backend/data/` é criada com a umask do sistema. Restringi-la (0700) seria mudança de
  comportamento: fica só documentado.
- Teste manual pelo celular (Ngrok) com o modo contínuo, a pose real e o aviso de landmarks
  não foi executado.

### Sessão final (concluída em 2026-12-07, sem commit: o usuário faz o commit final)

Decisões:
- **Licença (decisão do usuário):** MIT, titular "Jhonatta Wesley", 2026.
  - `LICENSE` na raiz com o texto oficial;
  - selo e seção do README apontam para ele;
  - `license = "MIT"` em `backend/pyproject.toml` e `"license": "MIT"` em `frontend/package.json`.
- **Revisão integrada (diff `9df3f67..HEAD`):** nenhuma inconsistência de código entre as camadas.
  - Autenticação: o backend exige `X-API-Key` em register, recognize, GET registered e nos dois
    DELETE; o `api.ts` usa `auth: true` nas quatro rotas que tem cliente (o "apagar tudo" não
    tem); a tabela do README bate.
  - Proxy/Ngrok: `allowedHosts` (`.ngrok-free.app`, `.ngrok.app`), proxy de `/api` e `/health`,
    os dois `.env.example` e o README dizem o mesmo.
  - Erros: `messageFor` cobre 401/409/413/429/503. 400/404/422/500 usam o `detail` do backend,
    que vem em pt-BR e sem dado bruto. `uiErrorMessage` silencia o 429 do contínuo. O README
    bate.
  - Contrato: `schemas.py` × `types/api.ts` conferidos campo a campo, inclusive `HealthResponse`.
- **Higiene:**
  - histórico (16 commits) sem binários, `.env`, `.dat`, `known_faces.json`, Base64 longo ou
    segredos;
  - `backend/.env` é ignorado e não é rastreado;
  - lacuna corrigida: o `.gitignore` passou de `backend/data/known_faces.json` para
    `backend/data/`, e assim cobre os `.known_faces.*.tmp` que uma queda no meio da gravação
    atômica deixa.
- **Configurações × `9df3f67`:** nada afrouxado.
  - Ruff: só saíram do `ignore` ANN101/ANN102, regras removidas do próprio ruff.
  - Mypy: saiu o `cv2.*` do `ignore_missing_imports`, o que endurece.
  - tsconfig: só ganhou `types`. ESLint: sem mudança.
  - Vitest: só o `execArgv` justificado na Sessão 1.
- **Avisos de `act(...)` (8 → 0, só nos testes):**
  - Os 6 do `FaceList` vinham do `components.test.tsx` › "RecognitionPage sem chave", não do
    `pages.test.tsx`: os testes eram síncronos e o FaceList terminava de carregar depois deles.
    Agora esperam o estado final com `findByText` (sem chave: pedido da chave; com chave: lista
    vazia, com `fetch` simulado).
  - Os 2 do `DetectionPage` vinham do último tick do teste "um quadro por vez" do
    `pages.test.tsx`. Ele virou `await act(async () => …)`, porque com timers falsos
    `waitFor`/`findBy` não avançam o relógio.
  - Nenhum componente mudou e o `console` não foi silenciado.
- **Depreciação do httpx:** o caminho oficial é o que o próprio Starlette 1.9 indica no aviso
  ("install `httpx2` instead"). O `httpx2` 2.18.1 é estável ("Production/Stable"). No grupo
  `dev`, `httpx>=0.27.2` virou `httpx2>=2.18`, com `uv lock` e `uv sync`. Nenhum teste importa
  `httpx` direto. O aviso sumiu.
- **npm audit:** `npm audit fix`, sem `--force` e sem `overrides`. Antes eram 9 alertas (7
  moderate, 1 high, 1 critical); depois, 0. As versões ficaram dentro do semver do
  `package.json`:
  - typescript-eslint 8.72.2 → 8.75.0 (minimatch 10.2.6 → 11.0.11);
  - ws 8.22.0 → 8.23.1 (via jsdom);
  - cross-spawn → 7.1.2.
- **README:**
  - selos e tabelas da stack com as versões do `uv.lock`/`package-lock.json`;
  - Python 3.12 e Node `^20.19 || >=22.12` (exigência do Vite 7);
  - `make install` / `make install-full` (extra `expressions`) / `make models` no lugar de
    `uv sync --all-extras`, que puxava o TensorFlow;
  - exemplo `pytest -m unit` trocado por `-k`, porque nenhum teste usa marcador;
  - tabelas de testes por arquivo com as contagens reais;
  - árvore refeita a partir do `git ls-files`.

Verificações (2026-12-07, macOS, Python 3.12):
- `make check` em `backend/`: ruff "All checks passed!", mypy "no issues found in 25 source
  files", **216 testes** passando (9 arquivos). Resta 1 aviso, o de `pkg_resources` (ver
  pendências).
- `npm run check` em `frontend/`: tsc ok, eslint ok (`--max-warnings 0`), **110 testes**
  (6 arquivos) passando, **0** avisos de `act(...)` e nenhum stderr.
- `npm run build`: ok. `npm audit`: 0 vulnerabilidades.

Pendências (manuais ou de decisão do usuário):
- Teste pelo celular via Ngrok com a chave, o modo contínuo, a pose real e o aviso de
  landmarks: não foi executado.
- DeepFace real com o extra `expressions`: falta confirmar o formato dos scores e o host de
  onde ele baixa os pesos.
- A pasta `backend/data/` é criada com a umask do sistema. Restringi-la a 0700 é decisão de
  produto.
- O pytest ainda mostra o `UserWarning` de `pkg_resources`, que vem do
  `face_recognition_models` (terceiros). Ele está contido pelo `setuptools<81`, e o aviso não
  foi filtrado.
- `npm install` avisa que os scripts de instalação de `esbuild` e `fsevents` não estão no
  `allowScripts`. O build funciona; aprovar ou não é escolha do usuário.

### Revisão do plano (2026-11-11)

Itens incorporados a partir da análise de 2026-11-10:
- Leitura aberta e falta de limite de carga → nova **Sessão 2B**.
- Nomes com `/`, só com espaços e "apagar tudo" → Sessão 2, Escopo B.
- Cadastro com mais de um rosto → Sessão 2, Escopo B.
- Câmera órfã no `useCamera.start()` → Sessão 3, Escopo C.
- README defasado e `LICENSE` ausente → Sessão final.
- `PLANO-CORRECOES.md`: etapas 0 a 4 marcadas conforme os commits; o status da Sessão 1 aqui foi corrigido.

Verificação executada em 2026-11-11 (clone limpo, Linux arm64, Python 3.12, Node 22):
- `make check` (ruff, mypy, 188 testes) e `npm run check` + `npm run build` (89 testes) passam.
- Fumaça ponta a ponta com backend + proxy do Vite e fotos reais: 21/21 (401/409/422/429,
  cadastro, reconhecimento de duas pessoas, limite de concorrência, remoção).
- **Bug novo encontrado:** pitch da pose da cabeça deslocado em ~180° → Sessão 3, Escopo B2.
- Menores (sem sessão própria; tratar na Sessão 3/final se barato): 6 avisos de `act(...)` no
  `FaceList` nos testes; aviso de depreciação do TestClient do Starlette (httpx); contagem de
  testes do README defasada.

Decisões pendentes do usuário:
- Sessão final: licença (MIT e titular) ou remoção do selo.
