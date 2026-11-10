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
- [ ] Sessão 2 — armazenamento seguro e falhas do DeepFace
- [ ] Sessão 3 — métricas, inicialização do dlib, chamadas periódicas, payloads e privacidade
- [ ] Sessão final — revisão integrada e verificações completas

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

## Sessão 2 — Armazenamento de embeddings e falhas do DeepFace

### Objetivo

Evitar perda/corrupção do banco local de embeddings e tornar explícito o resultado de falhas na análise de expressões.

### Escopo A — armazenamento de embeddings

Revise `backend/services/storage.py` e seus usos, especialmente em `backend/routers/recognition.py`.

- Evitar que gravações concorrentes sobrescrevam alterações umas das outras.
- Usar gravação atômica: arquivo temporário no mesmo diretório, gravação completa e substituição do destino somente ao final; sincronizar os dados quando apropriado.
- Escolher e documentar sincronização compatível com o servidor ASGI e o modelo de execução adotado. Se necessário, tornar a sequência de leitura-modificação-gravação uma operação coordenada, não apenas proteger a gravação final.
- Validar JSON, nomes, dimensão 128 dos embeddings, conversão para `float64` e valores finitos.
- Não sobrescrever automaticamente banco inválido ou corrompido. Retornar erro controlado e registrar diagnóstico sem expor dados biométricos.
- Manter compatibilidade com arquivos atuais que sejam válidos.
- Adicionar testes para arquivo corrompido, dados inválidos, falha de gravação e operações concorrentes relevantes.

### Escopo B — análise de expressões

Revise `backend/routers/expressions.py`.

- Remover captura indiscriminada de exceções sem diagnóstico.
- Distinguir ausência de rosto de erro do modelo.
- Em falha do DeepFace, usar o fallback heurístico, se disponível, e identificar corretamente método e resultado.
- Se não houver fallback utilizável, responder com erro HTTP adequado e mensagem segura.
- Registrar detalhes técnicos usando logger, sem imagem, Base64 ou dados biométricos.
- Adicionar testes para DeepFace ausente, exceção durante análise, fallback e resposta de sucesso.

### Critérios de aceite

- Gravação incompleta não substitui o arquivo válido existente.
- Atualizações simultâneas não são perdidas silenciosamente no processo suportado.
- Dados inválidos não são aceitos nem sobrescritos automaticamente.
- Respostas não dizem que DeepFace foi usado quando o fallback foi aplicado.
- Logs ajudam a diagnosticar falhas sem conter dados sensíveis.
- `make check` passa em `backend/`.

### Verificações

Em `backend/`:

```bash
make check
```

---

## Sessão 3 — Métricas, dlib, chamadas periódicas, payloads e privacidade

### Objetivo

Resolver os demais pontos de atenção sem misturar esta sessão às alterações de autenticação, armazenamento ou DeepFace.

### Escopo A — semântica dos indicadores

- Revise os valores chamados `confidence` na detecção Haar e no reconhecimento.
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

### Escopo C — modo contínuo de análise

- Evite disparar nova análise enquanto a requisição anterior estiver pendente.
- Evite que respostas antigas sobrescrevam resultados mais recentes.
- Ao parar a câmera, desativar o modo contínuo ou desmontar a página, ignore/cancele resultados obsoletos e libere o estado de carregamento corretamente.
- Adicione testes para chamadas concorrentes, ordenação de respostas e encerramento do modo contínuo.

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
- O modo contínuo não acumula chamadas nem aplica respostas obsoletas.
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

### Sessão 1 (concluída em 2026-11-10, sem commit)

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
