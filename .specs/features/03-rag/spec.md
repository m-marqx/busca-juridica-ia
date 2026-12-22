# 03 — RAG com citações verificáveis — Specification

**Status**: Implementada e verificada (2026-12-22). Revisão da T10 feita pelo autor
**PRD**: RF11, RF12; critério de aceite "precisão das citações do RAG reportada e recusa correta em 10 perguntas fora do domínio"
**Depends on**: 02-comparacao-modelos (busca densa com bge-m3, AD-011)
**Scope**: Complex (LLM externo com limite de uso, avaliação parcialmente manual)

## Problem Statement

Gestores e advogados públicos querem perguntar "O TCU admite X? Em quais acórdãos?" e receber uma resposta curta que eles possam conferir. Um LLM sem âncora inventa precedentes. O sistema precisa responder só com base nos documentos recuperados, citar cada afirmação, recusar quando não houver base e provar com números que as citações são relevantes.

## Goals

- [x] `rag.responder(pergunta)` devolve resposta com citações [n] mapeadas para acórdãos, ou a recusa padrão.
- [x] Publicar os agregados de `data/resultados/rag_metricas.csv` em `results/rag_metricas.csv`, com precisão das citações (nota ≥ 2) no G3 e taxa de recusa fora do domínio.
- [x] 30 respostas do G3 revisadas à mão.

## Out of Scope

| Feature | Reason |
| ------- | ------ |
| Endpoint `POST /perguntar` | Feature 04 (usa `rag.responder`) |
| LLM pago ou local (Ollama) | Usuário escolheu OpenRouter gratuito (AD-002) |
| Conversa com histórico (multi-turno) | PRD só pede pergunta única |
| BR-TaxQA-R | Dado opcional do PRD, não escolhido |
| Streaming da resposta | Não pedido |

---

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --------------------- | -------------- | --------- | ---------- |
| Cliente do LLM | SDK `openai` com `base_url="https://openrouter.ai/api/v1"` e `OPENROUTER_API_KEY` | Decisão do usuário | y |
| Modelos | Variantes `:free` escolhidas em `OPENROUTER_MODEL` e `OPENROUTER_MODEL_FALLBACK`. Conferir Nemotron 3.5 Super VL e GLM 5.3 em `GET /api/v1/models` na T1 e validar o identificador antes de cada uso | Evitar chamadas pagas após mudanças de configuração | y (slugs confirmados em 2026-12-21: `nvidia/nemotron-3.5-super-vl:free` e `z-ai/glm-5.3:free`; reserva trocado pelo usuário em 2026-12-22 para `nvidia/nemotron-3-ultra-550b-a55b:free`, AD-014) |
| Recuperação | Busca densa com bge-m3, até 5 documentos. Híbrida e e5-base só como escolha explícita | AD-011; PRD: "5 melhores documentos" | y |
| Dispositivo da consulta | GPU quando a CUDA é utilizável, com volta para a CPU. Só o caminho do RAG pede a GPU; `avaliar` continua na CPU. O dispositivo não entra no `execucao_id`, porque os documentos recuperados já entram, mas é registrado junto da rodada publicada | AD-011; protocolo publicado da feature 02 | y |
| Tamanho do contexto | Enunciado completo + primeiras 300 palavras do excerto por documento | Limita o prompt a poucos milhares de tokens | n (aplicado) |
| Recusa | Frase fixa “Não encontrei base na jurisprudência recuperada para responder a esta pergunta.” Comparar o conteúdo inteiro, ignorando caixa, espaços nas bordas e diferenças na quantidade de espaços | Impedir falso acerto quando o modelo continua respondendo | n (aplicado) |
| Parâmetros de geração | `temperature = 0`, `max_tokens = 600` e raciocínio desligado; timeout de 60 s por leitura, não para a chamada inteira: um provedor que envia dados aos poucos pode passar disso. Exceção por modelo: `z-ai/glm-5.3:free` usa `max_tokens = 4000` e raciocínio `low` | Respostas estáveis e curtas | n (aplicado) |
| Raciocínio | `reasoning: {"enabled": false}` por padrão. No GLM 5.3, `reasoning: {"effort": "low"}`, o menor nível que ele aceita. Os parâmetros são resolvidos para cada modelo tentado, inclusive o reserva | Conferido em 2026-12-22 no catálogo, na documentação e na API. Nemotron: `mandatory: false`; em uma pergunta de teste, o padrão gastou 507 tokens só pensando, de 600, e desligado gastou 0. GLM: `mandatory: true`; desligar devolve HTTP 400, e o padrão é o esforço máximo. Um modelo novo que exija raciocínio falha com 400, em vez de devolver resposta vazia | n (aplicado) |
| Denominadores das métricas | Citações contadas depois de deduplicar dentro de cada resposta. `pct_citacoes_nao_julgadas` sobre as citações válidas; `pct_sem_citacao` e `pct_recusa_g3` sobre `n_g3`; `pct_fiel` e `pct_citacoes_corretas` sobre as linhas com a respectiva coluna preenchida. Denominador zero dá célula vazia. Percentuais com uma casa. Tokens somam as 60 perguntas, inclusive as respondidas pelo cache, e no GLM incluem o raciocínio | Evitar duas leituras do mesmo número | n (aplicado) |
| Avaliação por modelo | Resolver principal/reserva para um slug concreto e desabilitar fallback na rodada; atendimento mantém fallback | Comparar modelos sem misturar autores das respostas | y (AD-008) |
| Identidade de cache e execução | Cache inclui modelo efetivo, prompts e parâmetros; execucao_id distingue modelo-alvo, prompts/contextos efetivos, parâmetros, recuperação e gabarito | Mudar limites ou raciocínio não reutiliza respostas/revisões antigas como novas | y (AD-008) |
| Citação não julgada | Conta como não relevante na precisão e é reportada à parte | Mesma regra do gabarito na busca | n (aplicado) |
| Perguntas fora do domínio | 10 perguntas fixas em `tests/fixtures/fora_dominio.json` (ex.: culinária, esporte, geografia, programação); meta 10/10 recusas | PRD | n (aplicado) |
| Limite do OpenRouter gratuito | 20 req/min e 1.000 req/dia: a conta tem 10 créditos comprados, confirmado em `GET /api/v1/key` (`free_model_daily_requests.limit = 1000`, 2026-12-21). Avaliação de um modelo = 60 chamadas; os dois modelos cabem num dia | Evitar surpresa de cota | y |
| Privacidade | As perguntas vão para o provedor do OpenRouter, que pode registrar o conteúdo em modelos gratuitos; o README avisa | Transparência (RNF06) | n (aplicado) |

**Open questions:** none — all resolved or logged above.

---

## User Stories

### P1: Resposta citada ou recusa ⭐ MVP

**User Story**: Como gestor público, quero perguntar em linguagem natural e receber uma resposta com os acórdãos citados, para conferir a fonte antes de decidir.

**Acceptance Criteria** (RF11):

1. `responder(pergunta)` DEVE recuperar até cinco documentos por `busca.densa(conn, pergunta, "bge-m3", k=5)`, com a consulta codificada na GPU quando possível (P1 GPU). `modo="hibrida"` e `modelo_emb="e5-base"` DEVEM funcionar como escolha explícita. Para N documentos, numerar de 1 a N na ordem recuperada, com número/ano do acórdão quando disponíveis, área, tema, enunciado e até 300 palavras do excerto. Marcadores como `[3]` que já venham no enunciado ou no excerto (87 excertos do corpus têm algum de `[1]` a `[5]` nesse trecho) DEVEM entrar no prompt como `(3)`: só os documentos numerados podem usar colchetes. A pergunta, o tema e a área entram como estão: nenhum deles tem esses marcadores nos dados usados.
2. O prompt de sistema DEVE instruir: responder só com base nos documentos; citar [n] após cada afirmação; se os documentos não sustentarem a resposta, responder exatamente a frase de recusa.
3. QUANDO o LLM responde com citações ENTÃO o sistema DEVE retornar `resposta`, `citacoes` (lista de `{n, documento_id, numacordao, anoacordao}` sem repetição, na ordem da primeira aparição), `documentos` (os N recuperados, na ordem do prompt), `recusou = false`, `sem_citacao`, `citacoes_invalidas`, `modelo_llm` e `uso` (tokens).
4. O parser DEVE aceitar `[1]`, `[01]`, `[1, 2]` e `[1][2]`, validar cada número contra `1..N` antes de acessar a lista e contar cada ocorrência inválida em `citacoes_invalidas`. Nenhuma referência inexistente DEVE entrar em `citacoes` ou nas métricas como válida.
5. Somente a igualdade integral com a frase de recusa normalizada DEVE produzir `recusou=true` e `citacoes=[]` na análise do LLM. Qualquer sufixo, inclusive uma citação, exige análise normal e não conta como recusa correta.
6. QUANDO a resposta não é recusa e não tem nenhuma citação válida ENTÃO o sistema DEVE retornar `sem_citacao = true`.
7. QUANDO a busca não retorna documentos ENTÃO o sistema DEVE retornar a recusa sem chamar o LLM.

**Independent Test**: Testes unitários com LLM falso (resposta com citações, recusa, sem citação, citação [7]).

---

### P1: Consulta codificada na GPU ⭐ MVP

**User Story**: Como gestor público, quero que a pergunta use a GPU quando houver uma, para esperar menos pela resposta.

**Acceptance Criteria** (RF11, AD-011):

1. QUANDO o RAG recupera documentos e a CUDA é utilizável ENTÃO a consulta DEVE ser codificada na GPU, com o mesmo modelo, revisão, precisão e prefixo da CPU.
2. QUANDO a CUDA está ausente ou não passa em `dispositivos.verificar_cuda` ENTÃO a consulta DEVE ser codificada na CPU, sem erro.
3. QUANDO a GPU falha ao carregar o modelo ou ao codificar (`dispositivos.falha_cuda`) ENTÃO a mesma consulta DEVE ser refeita na CPU, a memória da GPU liberada, e as consultas seguintes do modelo DEVEM ficar na CPU até o fim do processo. Erro que não é da GPU DEVE ser propagado.
4. Verificar a CUDA e carregar o modelo na GPU DEVE acontecer uma vez por processo e modelo, não a cada consulta. O dispositivo escolhido e o motivo da volta para a CPU DEVEM ser impressos nesse momento.
5. Sem pedido explícito da GPU, `codificar_consulta`, `busca.densa` e `busca.hibrida` DEVEM usar a CPU, como em `avaliar`. A opção nova NÃO DEVE mudar o `revisao_id` da revisão manual da feature 02.
6. Na Jina, a opção não tem efeito.

**Independent Test**: CUDA falsa utilizável, ausente, com falha na carga, com falha na 2ª consulta e com erro que não é da GPU.

---

### P1: Cliente LLM resiliente com cache ⭐ MVP

**User Story**: Como autor, quero que as respostas fiquem em cache e que a falha do modelo principal use o reserva, para avaliar dentro do limite gratuito.

**Acceptance Criteria** (RF11, AD-002):

1. QUANDO `OPENROUTER_API_KEY` ou a variável do modelo selecionado não está definida ENTÃO `responder`/avaliação DEVE levantar `LLMIndisponivel` nomeando a variável. Sem modelo explícito, exigir `OPENROUTER_MODEL`; avaliar exclusivamente o reserva não exige a variável do principal.
2. QUANDO a mesma combinação (versão do formato, modelo efetivo, prompts de sistema/usuário e todos os parâmetros de geração, incluindo temperature, max_tokens e opções de raciocínio) já foi respondida ENTÃO o sistema DEVE devolver a resposta de `data/cache/llm/<sha256>.json` sem chamar a API. Mudar qualquer campo DEVE mudar a chave; cache antigo sem esses metadados DEVE ser ignorado.
3. QUANDO o principal responde 429, 5xx, estoura o timeout ou perde a conexão e `permitir_fallback=true` ENTÃO o sistema DEVE tentar uma vez o `OPENROUTER_MODEL_FALLBACK`, se definido, registrando o modelo que respondeu. Com `permitir_fallback=false`, DEVE propagar a falha sem chamar o reserva.
4. QUANDO principal e reserva falham ENTÃO o sistema DEVE levantar `LLMIndisponivel` com o status da última tentativa: `None` se ela terminou em timeout ou perda de conexão, mesmo que a anterior tenha dado 429.
5. A chave NÃO DEVE aparecer em logs, mensagens de erro nem no cache.
6. Resposta do reserva DEVE ser armazenada apenas sob a identidade do reserva, nunca sob a do principal. Avaliação do principal NÃO DEVE consumir uma resposta gerada pelo reserva, mesmo com os mesmos prompts.
7. Cada tentativa remota, inclusive fallback, DEVE respeitar intervalo mínimo de 4 s no processo; hits de cache não consomem intervalo. O SDK NÃO DEVE adicionar retries automáticos às tentativas definidas aqui.
8. O cliente DEVE rejeitar identificadores vazios, pagos ou sem o sufixo literal `:free` antes de consultar o cache ou enviar aquela tentativa. Validar o principal, o alvo explícito e a reserva quando selecionados. Usar `LLMIndisponivel` com erro de configuração, sem repetir nem substituir um modelo inválido. Um alvo de avaliação válido independe das variáveis dos demais modelos.
9. Os parâmetros de geração DEVEM ser resolvidos para cada modelo tentado: o reserva usa os dele, nunca os do principal. `parametros` explícitos têm prioridade.
10. QUANDO a API responde HTTP 200 com um objeto `error`, sem `choices` ou com `finish_reason = "error"` ENTÃO o cliente DEVE tratar como falha com o status de `error.code` (`None` quando não é um inteiro, tratado como indisponibilidade), sem gravar cache. 429 e 5xx seguem o AC 3. Os outros 4xx, inclusive 408, falham sem passar para o reserva.

**Independent Test**: Cliente falso para cache hit, mudança de parâmetros, fallback, falha dupla e avaliação sem fallback; relógio falso para espaçar cada tentativa; cache do reserva nunca atende avaliação do principal.

---

### P1: Avaliação das citações e da recusa ⭐ MVP

**User Story**: Como avaliador, quero ver a precisão das citações e se o sistema recusa fora do domínio, para confiar que ele não inventa.

**Acceptance Criteria** (RF12):

1. QUANDO `avaliar-rag` roda ENTÃO o sistema DEVE resolver o modelo escolhido para um slug concreto, responder as 50 consultas do G3 e as 10 perguntas fora do domínio via `rag.responder(..., modelo_llm=<slug>, permitir_fallback=false)` e gravar cada resposta em `data/revisoes/rag/rag_respostas.jsonl` à medida que chega. Toda geração DEVE ter `modelo_llm = modelo_alvo`; recusa sem LLM pode ter `modelo_llm = null`.
2. A precisão das citações DEVE ser (citações válidas cujo documento tem nota ≥ 2 no gabarito da consulta) ÷ (citações válidas), × 100, só sobre o G3 da execução selecionada. Sem citações válidas, DEVE ser `null` (não definida), nunca 100%.
3. `data/resultados/rag_metricas.csv` DEVE ter `execucao_id, modelo_llm, n_g3, precisao_citacoes, pct_citacoes_nao_julgadas, pct_sem_citacao, pct_recusa_g3, recusas_fora_dominio, tokens_entrada, tokens_saida, custo_usd`. `modelo_llm` é o slug alvo, `recusas_fora_dominio` usa `x/10` e `custo_usd = 0` para os modelos `:free` permitidos. Publicar a linha final apenas após completar as 60 perguntas; repetir a execução atualiza essa linha sem duplicá-la.
4. QUANDO o modelo escolhido retorna 429 ENTÃO a avaliação DEVE parar sem fallback, preservar progresso, sair com código 2 e informar "limite do LLM atingido; rode avaliar-rag de novo para continuar". Com timeout ou 5xx, DEVE preservar progresso e sair com código 1 e "LLM indisponível; rode avaliar-rag de novo para continuar", sem afirmar esgotamento de cota. Os outros erros da API, como 401 e 404, saem com o mesmo código 1 e a mesma frase, depois de uma linha com a causa.
5. Cada rodada DEVE ter `execucao_id` calculado a partir do slug alvo, parâmetros de geração, prompts/contextos efetivos das perguntas, configuração de recuperação e gabarito. Cada resposta DEVE incluir esse ID, `modelo_alvo`, `consulta_id` e a identidade de geração. Retomar a mesma execução DEVE reutilizar respostas concluídas sem duplicar linhas ou chamadas; mudar qualquer elemento da identidade DEVE criar outra execução, sem tratar registros ou notas manuais anteriores como pertencentes à nova rodada. O cache LLM só pode ser reutilizado se a identidade completa da geração continuar igual; as métricas são recalculadas para a nova execução.
6. O cliente LLM DEVE aplicar intervalo mínimo de 4 s a cada tentativa remota (≤ 15 por minuto no processo), sem limitar hits de cache.

**Independent Test**: Falha na 3ª pergunta preserva duas respostas e não chama o reserva; retomada igual continua da 3ª; mudar max_tokens, raciocínio, prompt/contexto ou modelo cria outra execução; reexecutar sem mudança não duplica resultados.

---

### P1: Revisão manual de 30 respostas ⭐ MVP

**User Story**: Como avaliador, quero uma revisão humana de uma amostra, para checar o que a métrica automática não vê.

**Acceptance Criteria** (RF12):

1. QUANDO `avaliar-rag --revisao` roda pela 1ª vez para uma execução completa ENTÃO o sistema DEVE gravar em `data/revisoes/rag/rag_revisao.csv` 30 consultas do G3 sorteadas com semente 42, a partir dos ids ordenados como texto, e colunas `execucao_id, modelo_alvo, consulta_id, pergunta, resposta, citacoes, fiel, citacoes_corretas, observacao` (as três últimas vazias), em UTF-8 com BOM e separador `;`, que o Excel em português abre em colunas. DEVE gravar também `data/revisoes/rag/rag_revisao_<execucao_id>.md`, com a pergunta, a resposta e os documentos do prompt de cada linha: sem eles não dá para julgar a fidelidade. A chave é `(execucao_id, consulta_id)`; execuções anteriores e notas preenchidas DEVEM ser preservadas.
2. `fiel = s` quando tudo o que a resposta afirma está nos documentos do prompt; `citacoes_corretas = s` quando cada citação sustenta a afirmação que ela acompanha, e fica vazia quando a resposta não tem citação; se vier preenchida nesse caso, não entra no percentual. Numa recusa, `fiel = s` quando os documentos de fato não respondem à pergunta. QUANDO fiel e citacoes_corretas estão preenchidas com s/n ENTÃO o sistema DEVE atualizar pct_fiel e pct_citacoes_corretas somente na linha do mesmo `execucao_id` em `rag_metricas.csv`, calculadas sobre as linhas preenchidas dessa execução. Valor diferente de s, n ou vazio DEVE parar o comando com erro, sem alterar arquivos; maiúsculas e espaços em volta são aceitos. Só as linhas da execução atual são conferidas.
3. Perguntas, respostas, documentos, citações individuais e anotações DEVEM permanecer em `data/`. A publicação em `results/` inclui somente métricas agregadas e metadados de execução sem conteúdo do corpus.

---

### P2: Avaliação do modelo reserva

**User Story**: Como autor, quero comparar os dois modelos gratuitos, para escolher o padrão com dados.

**Acceptance Criteria**:

1. QUANDO `avaliar-rag --modelo-llm fallback` roda ENTÃO o sistema DEVE resolver `OPENROUTER_MODEL_FALLBACK` para o slug alvo, avaliar usando somente ele, sem fallback para outro modelo, e publicar a linha da sua execução em `rag_metricas.csv`.

---

## Implicit-Requirement Dimensions Sweep

| Dimension | Resolution |
| --------- | ---------- |
| Input validation & bounds | Pergunta vazia → recusa sem LLM; limite de tamanho na API (feature 04); contexto limitado a 300 palavras por excerto |
| Failure / partial-failure states | Fallback no atendimento; avaliação fixa o modelo, salva progresso e distingue limite (exit 2) de indisponibilidade (exit 1) |
| Idempotency / retry / duplicate handling | Cache por identidade completa de geração; respostas únicas por execução/consulta; nenhuma revisão humana atravessa execuções |
| Auth boundaries & rate limits | Somente variantes `:free`. Chave só de ambiente; cliente espaça cada tentativa remota por ≥ 4 s no processo, inclusive fallback; sem retries ocultos do SDK |
| Concurrency / ordering | N/A because a avaliação é sequencial e o cache é gravado por arquivo atômico (temp + rename) |
| Data lifecycle / expiry | Cache em `data/cache/llm/`. Respostas e revisões em `data/revisoes/rag/` com execucao_id. Apenas métricas e metadados revisados em `results/` |
| Observability | `uso` de tokens por resposta; `modelo_llm` efetivo; contagem de citações inválidas |
| External-dependency failure | OpenRouter fora: fallback, depois `LLMIndisponivel` (API traduz para 503 na feature 04) |
| State-transition integrity | N/A because não há estado de negócio |

---

## Edge Cases

- QUANDO o LLM devolve conteúdo vazio ENTÃO o sistema DEVE tratar como `sem_citacao = true` com `resposta = ""`.
- QUANDO a mesma citação aparece várias vezes ENTÃO `citacoes` DEVE listá-la uma vez.
- Com dois documentos, `[1, 3][2]` produz fontes 1 e 2 e uma inválida. Com um documento, `[3]` isolado produz `sem_citacao=true` e uma inválida.
- Frase de recusa seguida por “Porém, o procedimento é permitido [1]” mantém a citação válida, se houver fonte 1, e não soma uma recusa.
- QUANDO a consulta do G3 não tem nenhum documento com nota ≥ 2 no gabarito ENTÃO suas citações contam normalmente (todas não relevantes) e a consulta é listada em `avisos.txt`. `avaliar` reescreve esse arquivo inteiro, então `avaliar-rag` roda depois dele. Nos dados atuais nenhuma consulta do G3 está nesse caso.

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| -------------- | ----- | ----- | ------ |
| RF11 (prompt, citações, recusa) | P1: Resposta citada | Execute | Verified |
| RF11 (consulta na GPU, AD-011) | P1: Consulta na GPU | Execute | Verified |
| RF11 (cliente, cache, fallback) | P1: Cliente LLM | Execute | Verified |
| RF12 (precisão, fora do domínio) | P1: Avaliação | Execute | Verified |
| RF12 (revisão de 30) | P1: Revisão manual | Execute | Verified; 30 notas do autor |
| RF12 (modelo reserva) | P2: Modelo reserva | Execute | Verified |

**Coverage:** 6 total, 6 mapped to tasks, 0 unmapped.

---

## Success Criteria

- [x] Precisão das citações reportada para o modelo principal: 77,8%.
- [x] Recusa em 10/10 perguntas fora do domínio (meta; o valor real é publicado de qualquer jeito): 10/10 nos dois modelos.
- [x] 30 respostas revisadas à mão com `pct_fiel` publicado: 76,7%, com 66,7% de citações corretas.
