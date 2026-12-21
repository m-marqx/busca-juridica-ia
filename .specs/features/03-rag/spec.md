# 03 — RAG com citações verificáveis — Specification

**Status**: Draft
**PRD**: RF11, RF12; critério de aceite "precisão das citações do RAG reportada e recusa correta em 10 perguntas fora do domínio"
**Depends on**: 02-comparacao-modelos (busca híbrida)
**Scope**: Complex (LLM externo com limite de uso, avaliação parcialmente manual)

## Problem Statement

Gestores e advogados públicos querem perguntar "O TCU admite X? Em quais acórdãos?" e receber uma resposta curta que eles possam conferir. Um LLM sem âncora inventa precedentes. O sistema precisa responder só com base nos documentos recuperados, citar cada afirmação, recusar quando não houver base e provar com números que as citações são relevantes.

## Goals

- [ ] `rag.responder(pergunta)` devolve resposta com citações [n] mapeadas para acórdãos, ou a recusa padrão.
- [ ] `results/rag_metricas.csv` com a precisão das citações (nota ≥ 2) no G3 e a taxa de recusa em 10 perguntas fora do domínio.
- [ ] 30 respostas do G3 revisadas à mão.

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
| Modelos | `OPENROUTER_MODEL` (principal) e `OPENROUTER_MODEL_FALLBACK`; o usuário indicou Nemotron 3.5 Super VL e GLM 5.3; slugs `:free` conferidos em `GET /api/v1/models` na T1 | Não inventar slugs | y (slugs: n) |
| Recuperação | Busca híbrida com o modelo padrão (e5-base), 5 documentos | PRD: "5 melhores documentos" | n |
| Tamanho do contexto | Enunciado completo + primeiras 300 palavras do excerto por documento | Limita o prompt a poucos milhares de tokens | n |
| Recusa | Frase fixa: "Não encontrei base na jurisprudência recuperada para responder a esta pergunta." Detectada por prefixo, sem diferença de maiúsculas e espaços | Recusa verificável por código | n |
| Parâmetros de geração | `temperature = 0`, `max_tokens = 600`, timeout de 60 s | Respostas estáveis e curtas | n |
| Citação não julgada | Conta como não relevante na precisão e é reportada à parte | Mesma regra do gabarito na busca | n |
| Perguntas fora do domínio | 10 perguntas fixas em `tests/fixtures/fora_dominio.json` (ex.: culinária, esporte, geografia, programação); meta 10/10 recusas | PRD | n |
| Limite do OpenRouter gratuito | 20 req/min e 1.000 req/dia: a conta tem 10 créditos comprados, confirmado em `GET /api/v1/key` (`free_model_daily_requests.limit = 1000`, 2026-12-21). Avaliação de um modelo = 60 chamadas; os dois modelos cabem num dia | Evitar surpresa de cota | y |
| Privacidade | As perguntas vão para o provedor do OpenRouter, que pode registrar o conteúdo em modelos gratuitos; o README avisa | Transparência (RNF06) | n |

**Open questions:** none — all resolved or logged above.

---

## User Stories

### P1: Resposta citada ou recusa ⭐ MVP

**User Story**: Como gestor público, quero perguntar em linguagem natural e receber uma resposta com os acórdãos citados, para conferir a fonte antes de decidir.

**Acceptance Criteria** (RF11):

1. QUANDO `responder(pergunta)` roda ENTÃO o sistema DEVE recuperar os 5 primeiros documentos da busca híbrida e montar o prompt com eles numerados de [1] a [5], cada um com número/ano do acórdão, área, tema, enunciado e até 300 palavras do excerto.
2. O prompt de sistema DEVE instruir: responder só com base nos documentos; citar [n] após cada afirmação; se os documentos não sustentarem a resposta, responder exatamente a frase de recusa.
3. QUANDO o LLM responde com citações ENTÃO o sistema DEVE retornar `resposta`, `citacoes` (lista de `{n, documento_id, numacordao, anoacordao}` sem repetição, na ordem da primeira aparição), `documentos` (os 5 recuperados), `recusou = false`, `sem_citacao`, `citacoes_invalidas`, `modelo_llm` e `uso` (tokens).
4. O parser DEVE aceitar `[1]`, `[1, 2]` e `[1][2]`; números fora de 1..5 DEVEM ser removidos de `citacoes` e contados em `citacoes_invalidas`.
5. QUANDO a resposta começa com a frase de recusa ENTÃO o sistema DEVE retornar `recusou = true` e `citacoes = []`.
6. QUANDO a resposta não é recusa e não tem nenhuma citação válida ENTÃO o sistema DEVE retornar `sem_citacao = true`.
7. QUANDO a busca não retorna documentos ENTÃO o sistema DEVE retornar a recusa sem chamar o LLM.

**Independent Test**: Testes unitários com LLM falso (resposta com citações, recusa, sem citação, citação [7]).

---

### P1: Cliente LLM resiliente com cache ⭐ MVP

**User Story**: Como autor, quero que as respostas fiquem em cache e que a falha do modelo principal use o reserva, para avaliar dentro do limite gratuito.

**Acceptance Criteria** (RF11, AD-002):

1. QUANDO `OPENROUTER_API_KEY` ou `OPENROUTER_MODEL` não está definida ENTÃO `responder` DEVE levantar `LLMIndisponivel` nomeando a variável.
2. QUANDO a mesma combinação (modelo, prompt de sistema, prompt do usuário) já foi respondida ENTÃO o sistema DEVE devolver a resposta de `data/cache/llm/<sha256>.json` sem chamar a API.
3. QUANDO o modelo principal responde 429, 5xx ou estoura o timeout ENTÃO o sistema DEVE tentar uma vez o `OPENROUTER_MODEL_FALLBACK`, se definido, e registrar `modelo_llm` com o modelo que respondeu.
4. QUANDO principal e reserva falham ENTÃO o sistema DEVE levantar `LLMIndisponivel` com o último status HTTP.
5. A chave NÃO DEVE aparecer em logs, mensagens de erro nem no cache.

**Independent Test**: Testes unitários com cliente falso (cache hit, fallback, falha dupla).

---

### P1: Avaliação das citações e da recusa ⭐ MVP

**User Story**: Como avaliador, quero ver a precisão das citações e se o sistema recusa fora do domínio, para confiar que ele não inventa.

**Acceptance Criteria** (RF12):

1. QUANDO `avaliar-rag` roda ENTÃO o sistema DEVE responder as 50 consultas do G3 e as 10 perguntas fora do domínio, gravando cada resposta em `results/rag_respostas.jsonl` à medida que chegam.
2. A precisão das citações DEVE ser (citações válidas cujo documento tem nota ≥ 2 no gabarito da consulta) ÷ (citações válidas), × 100, só sobre o G3.
3. `results/rag_metricas.csv` DEVE ter `modelo_llm, n_g3, precisao_citacoes, pct_citacoes_nao_julgadas, pct_sem_citacao, pct_recusa_g3, recusas_fora_dominio, tokens_entrada, tokens_saida, custo_usd`, com `recusas_fora_dominio` no formato `x/10` e `custo_usd = 0` para modelos `:free`.
4. QUANDO o LLM fica indisponível no meio (cota diária) ENTÃO o sistema DEVE parar, manter o que já foi gravado, sair com código 2 e a mensagem "cota do LLM atingida; rode avaliar-rag de novo para continuar".
5. QUANDO `avaliar-rag` roda de novo ENTÃO as perguntas já respondidas DEVEM vir do cache, sem chamadas novas.
6. Chamadas não cacheadas DEVEM ter intervalo mínimo de 4 s (≤ 15 por minuto).

**Independent Test**: Integração com LLM falso e gabarito do mini-corpus; teste de retomada após falha simulada na 3ª pergunta.

---

### P1: Revisão manual de 30 respostas ⭐ MVP

**User Story**: Como avaliador, quero uma revisão humana de uma amostra, para checar o que a métrica automática não vê.

**Acceptance Criteria** (RF12):

1. QUANDO `avaliar-rag --revisao` roda pela 1ª vez ENTÃO o sistema DEVE gravar `results/rag_revisao.csv` com 30 consultas do G3 sorteadas com semente 42 e colunas `consulta_id, pergunta, resposta, citacoes, fiel, citacoes_corretas, observacao` (as três últimas vazias).
2. QUANDO `fiel` e `citacoes_corretas` estão preenchidas com `s`/`n` ENTÃO o sistema DEVE acrescentar a `rag_metricas.csv` as colunas `pct_fiel` e `pct_citacoes_corretas` sobre as linhas preenchidas.

---

### P2: Avaliação do modelo reserva

**User Story**: Como autor, quero comparar os dois modelos gratuitos, para escolher o padrão com dados.

**Acceptance Criteria**:

1. QUANDO `avaliar-rag --modelo-llm fallback` roda ENTÃO o sistema DEVE avaliar usando só `OPENROUTER_MODEL_FALLBACK` e acrescentar uma linha em `rag_metricas.csv`.

---

## Implicit-Requirement Dimensions Sweep

| Dimension | Resolution |
| --------- | ---------- |
| Input validation & bounds | Pergunta vazia → recusa sem LLM; limite de tamanho na API (feature 04); contexto limitado a 300 palavras por excerto |
| Failure / partial-failure states | Fallback de modelo; avaliação grava incrementalmente e sai com código 2 na cota |
| Idempotency / retry / duplicate handling | Cache por sha256 do prompt; retomada da avaliação |
| Auth boundaries & rate limits | Chave só de ambiente, nunca registrada; ≤ 15 req/min na avaliação; cota diária tratada |
| Concurrency / ordering | N/A because a avaliação é sequencial e o cache é gravado por arquivo atômico (temp + rename) |
| Data lifecycle / expiry | Cache do LLM em `data/cache/llm/`, fora do git, sem expiração (modelo + prompt determinam a resposta) |
| Observability | `uso` de tokens por resposta; `modelo_llm` efetivo; contagem de citações inválidas |
| External-dependency failure | OpenRouter fora: fallback, depois `LLMIndisponivel` (API traduz para 503 na feature 04) |
| State-transition integrity | N/A because não há estado de negócio |

---

## Edge Cases

- QUANDO o LLM devolve conteúdo vazio ENTÃO o sistema DEVE tratar como `sem_citacao = true` com `resposta = ""`.
- QUANDO a mesma citação aparece várias vezes ENTÃO `citacoes` DEVE listá-la uma vez.
- QUANDO a resposta é recusa mas também tem citações ENTÃO vale a recusa (`citacoes = []`).
- QUANDO a consulta do G3 não tem nenhum documento com nota ≥ 2 no gabarito ENTÃO suas citações contam normalmente (todas não relevantes) e a consulta é listada em `avisos.txt`.

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| -------------- | ----- | ----- | ------ |
| RF11 (prompt, citações, recusa) | P1: Resposta citada | Tasks | Pending |
| RF11 (cliente, cache, fallback) | P1: Cliente LLM | Tasks | Pending |
| RF12 (precisão, fora do domínio) | P1: Avaliação | Tasks | Pending |
| RF12 (revisão de 30) | P1: Revisão manual | Tasks | Pending |
| RF12 (modelo reserva) | P2: Modelo reserva | Tasks | Pending |

**Coverage:** 5 total, 5 mapped to tasks, 0 unmapped.

---

## Success Criteria

- [ ] Precisão das citações reportada para o modelo principal.
- [ ] Recusa em 10/10 perguntas fora do domínio (meta; o valor real é publicado de qualquer jeito).
- [ ] 30 respostas revisadas à mão com `pct_fiel` publicado.
