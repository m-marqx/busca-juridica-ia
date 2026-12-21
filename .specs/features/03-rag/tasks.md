# 03 — RAG — Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Design**: `.specs/features/03-rag/design.md`
**Status**: Draft
**Pré-requisito**: feature 02 concluída (busca híbrida).

---

## Test Coverage Matrix

> Same guidelines as feature 01 (PRD RNF04, AD-006). Strong defaults applied.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Lógica pura (`rag.montar_prompt`, `rag.analisar_resposta`, `avaliacao_rag.precisao_citacoes`) | unit | Todos os ramos; 1:1 com ACs; todos os edge cases | `tests/unit/test_rag*.py` | `uv run pytest -m "not integration" -q` |
| Cliente externo (`llm`) | unit (cliente OpenAI falso) | Identidade de cache, fallback permitido/proibido, intervalo por tentativa, variáveis ausentes, chave fora de logs | `tests/unit/test_llm.py` | `uv run pytest -m "not integration" -q` |
| Orquestração com banco (`rag.responder`, `avaliacao_rag.avaliar_rag`, CLI) | integration (LLM falso + mini-corpus) | Modelo fixo, retomada por execução, exit 2 em 429/exit 1 em indisponibilidade, revisão isolada | `tests/integration/test_rag*.py` | `uv run pytest -m integration -q` |
| Fixtures e execuções reais | none | — | — | build gate |

## Parallelism Assessment

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --------- | -------------- | --------------- | -------- |
| unit | Yes | `tmp_path` para o cache; clientes falsos | Design |
| integration | No | Banco de teste compartilhado | `tests/integration/conftest.py` |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | Tasks só com testes unitários | `uv run ruff check . && uv run pytest -m "not integration" -q` |
| Full | Tasks com testes de integração | `docker compose up -d db && uv run ruff check . && uv run pytest -q` |
| Build | Fim de fase e tasks sem código | `uv run ruff check . && uv run ruff format --check . && docker compose up -d db && uv run pytest -q` |

---

## Execution Plan

### Phase 1: Lógica e cliente (Parallel OK)

```
T1 ──→ T2
{ T3 [P], T4 [P], T5 [P] }
```

### Phase 2: Orquestração (Sequential)

```
T2, T3, T4 ──→ T6 ──→ T7 (+T5) ──→ T8
```

### Phase 3: Execução real (Sequential)

```
T8 ──→ T9 ──→ T10
```

---

## Task Breakdown

### T1: Confirmar slugs no OpenRouter e `.env.example`

**Effort**: low
**What**: Consultar `GET https://openrouter.ai/api/v1/models`, achar os slugs `:free` do Nemotron 3.5 Super VL e do GLM 5.3, confirmar com o usuário e acrescentar `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, `OPENROUTER_MODEL_FALLBACK` ao `.env.example` (sem valores secretos). Conferir também se algum deles é modelo de raciocínio e como desativar o raciocínio.
**Where**: `.env.example`
**Depends on**: None
**Requirement**: AD-002

**Tools**: MCP: Context7 (`/websites/openrouter_ai`) · Skill: NONE

**Done when**:
- [ ] Slugs confirmados pelo usuário e anotados no `.env.example` como comentário
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `chore: document OpenRouter variables`

---

### T2: Cliente LLM com cache e fallback

**Effort**: high
**What**: `llm.gerar`, `identidade_geracao` e `LLMIndisponivel`: cache completo de parâmetros, opção `permitir_fallback`, intervalo por tentativa no cliente e retries automáticos do SDK desabilitados.
**Where**: `src/projeto_b/llm.py`, `tests/unit/test_llm.py`
**Depends on**: T1
**Requirement**: RF11 (P1 Cliente 1–7)

**Tools**: MCP: Context7 (openai python SDK, base_url, timeout) · Skill: NONE

**Done when**:
- [ ] Sem chave ou variável do modelo selecionado → LLMIndisponivel nomeando a variável; modelo explícito do reserva funciona sem OPENROUTER_MODEL
- [ ] 2ª chamada igual → `do_cache = True` e 0 chamadas ao cliente falso
- [ ] Principal 429 → fallback responde e `modelo` = fallback; sem fallback definido → `LLMIndisponivel(429)`
- [ ] Falha dupla → `LLMIndisponivel` com último status
- [ ] Valor da chave ausente de logs (caplog), mensagens e arquivo de cache
- [ ] Arquivo de cache escrito de forma atômica
- [ ] Alterar max_tokens, temperature ou opções de raciocínio muda geracao_id e chama o cliente; cache antigo sem identidade completa é ignorado
- [ ] Principal falha → resposta do reserva é salva só na chave do reserva; pedido posterior com permitir_fallback=false não a reutiliza e não chama o reserva
- [ ] Relógio falso confirma ≥ 4 s por tentativa remota, incluindo fallback; cache hit não espera; configuração do SDK não adiciona retries
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 7 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(llm): openrouter client with cache and fallback`

---

### T3: Montagem do prompt [P]

**Effort**: low
**What**: `rag.RECUSA` e `rag.montar_prompt`.
**Where**: `src/projeto_b/rag.py`, `tests/unit/test_rag_prompt.py`
**Depends on**: None
**Requirement**: RF11 (P1 Resposta 1, 2)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] 5 documentos numerados [1]..[5] com número/ano, área, tema, enunciado e excerto cortado em 300 palavras
- [ ] Prompt de sistema contém a frase de recusa exata e a instrução de citar [n]
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 3 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(rag): build numbered prompt with refusal rule`

---

### T4: Análise da resposta [P]

**Effort**: medium
**What**: `rag.analisar_resposta`.
**Where**: `src/projeto_b/rag.py`, `tests/unit/test_rag_analise.py`
**Depends on**: None
**Requirement**: RF11 (P1 Resposta 3–6), edge cases

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] `[1]`, `[1, 2]`, `[1][2]` reconhecidos; `[7]` removido e `citacoes_invalidas = 1`
- [ ] Repetidas listadas uma vez, na ordem da 1ª aparição
- [ ] Recusa (com variação de maiúsculas/espaços) → `recusou = true`, `citacoes = []`, mesmo com [n] no texto
- [ ] Sem citação válida e sem recusa → `sem_citacao = true`; texto vazio → `sem_citacao = true`
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 8 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(rag): parse citations and refusal`

---

### T5: Métrica de precisão das citações [P]

**Effort**: medium
**What**: `avaliacao_rag.precisao_citacoes` e fixture `tests/fixtures/fora_dominio.json` (10 perguntas).
**Where**: `src/projeto_b/avaliacao_rag.py`, `tests/unit/test_rag_metricas.py`, `tests/fixtures/fora_dominio.json`
**Depends on**: None
**Requirement**: RF12 (P1 Avaliação 2, 3), edge case sem nota ≥ 2

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Caso conhecido: 4 citações válidas, notas 3, 2, 1, não julgada → precisão 50,0; não julgadas 25,0
- [ ] Execução sem nenhuma citação válida → precisão null, sem divisão por zero nem 100% artificial
- [ ] `recusas_fora_dominio` formatado `x/10`; `custo_usd = 0` para slug terminado em `:free`
- [ ] Fixture com exatamente 10 perguntas sem relação com controle externo
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 4 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(avaliacao): citation precision metric`

---

### T6: `rag.responder`

**Effort**: high
**What**: Orquestração recuperar_documentos (busca híbrida compartilhada) → prompt → LLM → análise, repassando modelo, parâmetros e permitir_fallback; aceitar documentos_preparados somente como argumento interno.
**Where**: `src/projeto_b/rag.py`, `tests/integration/test_rag_responder.py`
**Depends on**: T2, T3, T4
**Requirement**: RF11 (P1 Resposta 1, 3, 7)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Mini-corpus + LLM falso que cita [1] e [3] → `citacoes` com os documentos 1 e 3 da busca, `documentos` com 5
- [ ] Busca vazia → recusa e 0 chamadas ao LLM; `modelo_llm = None`
- [ ] Avaliação passa documentos_preparados e não executa outra recuperação; a ordem usada no prompt coincide com a identidade calculada antes da geração
- [ ] permitir_fallback=false chega ao cliente; padrão do atendimento continua true
- [ ] Gate check passes: full
- [ ] Test count: ≥ 3 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(rag): answer questions with cited acórdãos`

---

### T7: Comando `avaliar-rag`

**Effort**: high
**What**: `avaliacao_rag.avaliar_rag` + CLI: slug alvo fixo e fallback desabilitado, execucao_id derivado da configuração e dos prompts/contextos preparados pelo caminho compartilhado, gravação incremental e retomada por execução; intervalo no cliente LLM; exit 2 em 429 e exit 1 em outras falhas.
**Where**: `src/projeto_b/avaliacao_rag.py`, `src/projeto_b/__main__.py`, `tests/integration/test_avaliar_rag.py`
**Depends on**: T6, T5
**Requirement**: RF12 (P1 Avaliação 1, 3–6), P2 Modelo reserva

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Mini-corpus + LLM falso: `rag_respostas.jsonl` e `rag_metricas.csv` com as colunas da spec
- [ ] 429 na 3ª pergunta → 2 linhas gravadas, exit 2 e mensagem da spec; timeout/503 → exit 1 e mensagem de indisponibilidade; nenhuma falha chama o reserva
- [ ] Mesma configuração retoma da 3ª pergunta, sem duplicar linhas; linha JSONL final interrompida é descartada sem perder as completas; métricas finais só após concluir o conjunto
- [ ] Alterar max_tokens, raciocínio, prompt/contexto, recuperação, gabarito ou slug produz outro execucao_id; registros antigos não são tratados como respostas dessa execução
- [ ] `--modelo-llm fallback` usa exclusivamente o slug do reserva; modelo efetivo diferente do alvo é rejeitado; recusa sem LLM continua na execução do alvo
- [ ] Intervalo por tentativa verificado no cliente; avaliação não adiciona outro sleep; reexecutar a mesma execução completa atualiza uma linha de métricas, sem duplicá-la
- [ ] Gate check passes: full
- [ ] Test count: ≥ 5 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(cli): avaliar-rag with resume and rate limiting`

---

### T8: Revisão manual (`--revisao`)

**Effort**: medium
**What**: Geração e leitura de `results/rag_revisao.csv`.
**Where**: `src/projeto_b/avaliacao_rag.py`, `tests/integration/test_rag_revisao.py`
**Depends on**: T7
**Requirement**: RF12 (P1 Revisão 1, 2)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] 1ª execução: 30 linhas (ou todas as G3 do mini-corpus), semente 42, colunas da spec vazias
- [ ] Com `s`/`n` preenchidos: `pct_fiel` e `pct_citacoes_corretas` corretos sobre as linhas preenchidas
- [ ] Execução seguinte não sobrescreve as notas já preenchidas
- [ ] Notas de outro execucao_id/modelo não entram nas métricas atuais; criar revisão para nova configuração preserva as notas antigas e inicia as novas vazias
- [ ] Gate check passes: full
- [ ] Test count: ≥ 3 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(avaliacao): manual review sheet for RAG answers`

---

### T9: Avaliação real do RAG

**Effort**: medium
**What**: Rodar `avaliar-rag` (principal) no JurisTCU até completar 60 perguntas; depois `--modelo-llm fallback`, cada rodada sem troca automática de modelo. Executar sem tráfego concorrente da API/outros processos. Com 1.000 req/dia e sem outras cargas, os dois cabem num dia.
**Where**: `results/rag_respostas.jsonl`, `results/rag_metricas.csv`
**Depends on**: T8
**Requirement**: RF12, critério de aceite do RAG

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] `rag_metricas.csv` com a linha do modelo principal e `recusas_fora_dominio`
- [ ] Linhas principal/reserva com execucao_id distintos e n_g3=50; em cada execução, toda geração foi feita pelo slug alvo
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `chore(results): RAG evaluation on G3 and out-of-domain`

---

### T10: Revisão humana das 30 respostas

**Effort**: low
**What**: `avaliar-rag --revisao` para a execução completa do principal; o usuário preenche fiel/citacoes_corretas; rodar de novo e versionar, preservando execucao_id nas respostas, revisão e métricas.
**Where**: `results/rag_revisao.csv`, `results/rag_metricas.csv`
**Depends on**: T9
**Requirement**: RF12 (revisão de 30)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] 30 linhas preenchidas pelo usuário (passo manual)
- [ ] `pct_fiel` publicado em `rag_metricas.csv`
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `chore(results): manual review of 30 RAG answers`

---

## Parallel Execution Map

```
Phase 1:  T1 ──→ T2        { T3 [P], T4 [P], T5 [P] }
Phase 2:  T2, T3, T4 ──→ T6 ──→ T7 (+T5) ──→ T8
Phase 3:  T8 ──→ T9 ──→ T10
```

---

## Task Granularity Check

| Task | Scope | Status |
| ---- | ----- | ------ |
| T1 | Pesquisa + 1 arquivo de config | ✅ Granular |
| T2 | 1 módulo | ✅ Granular |
| T3, T4 | 1 função cada | ✅ Granular |
| T5 | 1 função + fixture | ⚠️ OK (fixture é dado do mesmo teste) |
| T6 | 1 função | ✅ Granular |
| T7 | 1 comando | ✅ Granular |
| T8 | 1 opção do comando | ✅ Granular |
| T9, T10 | 1 execução cada | ✅ Granular |

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| ---- | ---------------------- | ------------- | ------ |
| T1 | None | — | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3, T4, T5 | None | Phase 1 [P] | ✅ Match |
| T6 | T2, T3, T4 | T2, T3, T4 → T6 | ✅ Match |
| T7 | T6, T5 | T6 → T7 (+T5) | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| ---- | --------------------------- | --------------- | --------- | ------ |
| T1 | Config | none | none | ✅ OK |
| T2 | Cliente externo | unit | unit | ✅ OK |
| T3 | Lógica pura | unit | unit | ✅ OK |
| T4 | Lógica pura | unit | unit | ✅ OK |
| T5 | Lógica pura | unit | unit | ✅ OK |
| T6 | Orquestração com banco | integration | integration | ✅ OK |
| T7 | Orquestração + CLI | integration | integration | ✅ OK |
| T8 | Orquestração | integration | integration | ✅ OK |
| T9 | Execução real | none | none | ✅ OK |
| T10 | Execução real | none | none | ✅ OK |
