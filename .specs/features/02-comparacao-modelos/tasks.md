# 02 — Comparação de modelos — Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Design**: `.specs/features/02-comparacao-modelos/design.md`
**Status**: Draft
**Pré-requisito**: feature 01 concluída e verificada.

---

## Test Coverage Matrix

> Same guidelines as feature 01 (PRD RNF04, AD-006). Strong defaults applied.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Lógica pura (`rrf`, `modelos`, `bm25`, `avaliacao.metricas`) | unit | Todos os ramos; 1:1 com ACs; edge cases | `tests/unit/test_*.py` | `uv run pytest -m "not integration" -q` |
| Cliente externo (`jina`) | unit (transporte HTTP falso via `httpx.MockTransport`) | Sucesso, 429→200, falha definitiva, 401, retomada, variáveis ausentes | `tests/unit/test_jina.py` | `uv run pytest -m "not integration" -q` |
| SQL e orquestração (`busca.hibrida`, `densa_trechos`, `ingestao`, `avaliacao.avaliar`) | integration | Caminhos principais + edge cases + erros | `tests/integration/test_*.py` | `uv run pytest -m integration -q` |
| Notebooks e dados transcritos | none | — | `notebooks/`, `results/artigo.csv` | build gate |

## Parallelism Assessment

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --------- | -------------- | --------------- | -------- |
| unit | Yes | Sem estado compartilhado | Igual à feature 01 |
| integration | No | Banco de teste compartilhado | `tests/integration/conftest.py` |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | Tasks só com testes unitários | `uv run ruff check . && uv run pytest -m "not integration" -q` |
| Full | Tasks com testes de integração | `docker compose up -d db && uv run ruff check . && uv run pytest -q` |
| Build | Fim de fase e tasks sem código | `uv run ruff check . && uv run ruff format --check . && docker compose up -d db && uv run pytest -q` |

---

## Execution Plan

### Phase 1: Lógica pura (Parallel OK)

```
{ T1 [P], T2 [P], T3 [P], T4 [P], T5 [P] }
```

### Phase 2: Integração (Sequential)

```
T2, T3 ──→ T6 ──→ T7 (+T1) ──→ T8 (+T4, T5) ──→ T9 ──→ T10
```

### Phase 3: Dados reais e análise (Sequential)

```
T6 ──→ T11 ──→ T12 (+T3) ──→ T13 (+T5, T10) ──→ T14 ──→ T15
```

---

## Task Breakdown

### T1: Função RRF [P]

**Effort**: medium
**What**: `busca.rrf(listas, k=60)`.
**Where**: `src/projeto_b/busca.py`, `tests/unit/test_rrf.py`
**Depends on**: None (feature 01)
**Requirement**: RF08.1, RF08.2, RF08.5

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Caso [A,B,C] + [C,A,D], k=60 → [A, C, B, D] com scores 1/61+1/62, 1/63+1/61, 1/62, 1/63
- [ ] Empate desempatado por id; lista vazia → `[]`; uma lista só → mesma ordem
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 4 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(busca): add reciprocal rank fusion`

---

### T2: Registro de bge-m3 e jina [P]

**Effort**: medium
**What**: Entradas `bge-m3` e `jina` em `modelos.py`; `modelo_id` da Jina lido de `JINA_MODEL`.
**Where**: `src/projeto_b/modelos.py`, `tests/unit/test_modelos.py`
**Depends on**: None
**Requirement**: RF03, RF04

**Tools**: MCP: Context7 (bge-m3 no sentence-transformers) · Skill: NONE

**Done when**:
- [ ] `tabela("bge-m3") == "emb_bge_m3"`, `tabela("jina") == "emb_jina"`
- [ ] `modelo_id("jina")` sem `JINA_MODEL` → erro nomeando a variável
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 3 new tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(modelos): register bge-m3 and jina models`

---

### T3: Cliente Jina com retry e estimativa [P]

**Effort**: high
**What**: `jina.codificar` e `jina.estimar`.
**Where**: `src/projeto_b/jina.py`, `tests/unit/test_jina.py`
**Depends on**: None
**Requirement**: RF04 (P2 Jina 1–5)

**Tools**: MCP: Context7 (`/websites/jina_ai` embeddings API, httpx MockTransport) · Skill: NONE

**Done when**:
- [ ] Corpo da requisição tem `model`, `input`, `task`, `normalized: true`, `truncate: true`
- [ ] 429, 429, 200 → sucesso com 3 chamadas; 6×503 → exceção após 5 retries; 401 → exceção sem retry
- [ ] Sem `JINA_API_KEY` → erro nomeando a variável; a chave não aparece em logs nem na mensagem de erro
- [ ] `estimar` usa 200 trechos com semente 42 e extrapola `usage.total_tokens`
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 7 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(jina): embeddings client with retry and token estimate`

---

### T4: Judged@10 nas métricas [P]

**Effort**: high
**What**: Acrescentar `Judged@10` em `avaliacao.metricas`.
**Where**: `src/projeto_b/avaliacao.py`, `tests/unit/test_metricas.py`
**Depends on**: None
**Requirement**: RF09.1

**Tools**: MCP: Context7 (ir_measures Judged) · Skill: NONE

**Done when**:
- [ ] Caso conhecido: top 10 com 6 julgados (um deles nota 0) → Judged@10 = 60,0
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 2 new tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(avaliacao): report Judged@10`

---

### T5: BM25 de referência [P]

**Effort**: xhigh
**What**: `bm25.construir` e `BM25Ref.buscar` com `k1=1.2`, `b=0.75`, `method="lucene"` explícitos; cache identificado por corpus, tokenização e pontuação. Registrar diferenças de preparação não confirmadas no artigo.
**Where**: `src/projeto_b/bm25.py`, `tests/unit/test_bm25.py`
**Depends on**: None
**Requirement**: RF10

**Tools**: MCP: Context7 (bm25s) · Skill: NONE

**Done when**:
- [ ] Mini-corpus: consulta com termo exclusivo de um documento → esse documento em 1º
- [ ] 2ª construção com mesmo corpus lê o cache (sem reindexar); corpus alterado reindexa
- [ ] Construtor recebe explicitamente k1=1.2, b=0.75 e method=lucene; trocar parâmetro ou tokenização invalida cache mesmo com corpus idêntico
- [ ] Tokenização documentada na docstring
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 3 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(bm25): reference BM25 with bm25s`

---

### T6: Provedores no gerador de embeddings e tabela `modelo_emb`

**Effort**: high
**What**: `embeddings.gerar` despacha para sentence-transformers (com `--dispositivo`) ou Jina; persiste cada lote com identidade no parquet; `modelo_emb` publica identidade e disponibilidade. Acrescentar flags de estimativa/confirmação/regeneração e `ingerir --substituir-modelo` à CLI; importar Jina sem chamadas remotas na ingestão.
**Where**: `src/projeto_b/embeddings.py`, `src/projeto_b/ingestao.py`, `src/projeto_b/__main__.py`, `sql/schema.sql`, `tests/integration/test_ingestao_modelos.py`
**Depends on**: T2, T3
**Requirement**: RF03.1–RF03.3, RF04 (P2 Jina 3–9), edge case de modelo incompleto após reingestão

**Tools**: MCP: Context7 (sentence-transformers device) · Skill: NONE

**Done when**:
- [ ] Parquet local compatível gerado "em outro ambiente" carrega com 0 recodificações; sha1 alterado → recodifica 1; identidade ausente/divergente → rejeição
- [ ] Falha da Jina simulada no meio → parquet mantém lotes já feitos; nova execução codifica só o resto
- [ ] Cache Jina A com configuração B da mesma dimensão é rejeitado sem banco e na primeira carga; a identidade é lida do parquet, nunca inferida da variável de ambiente
- [ ] Regeneração com confirmação grava identidade B sem reutilizar vetores A; interrupção preserva cada lote B já concluído e retoma sem `--regenerar`
- [ ] Cache B validado com banco A: ingestão normal rejeita; `--substituir-modelo` troca vetores/índice/metadados atomicamente, incluindo mudança de dimensão; falha simulada mantém A completo
- [ ] Ingestão Jina com cache incompleto faz 0 chamadas HTTP; flags `--estimar`, `--confirmar`, `--dispositivo` e `--regenerar` chegam ao fluxo correto
- [ ] Reingestão que altera um trecho com e5-base e bge-m3 carregados, atualizando só e5-base, invalida o vetor bge-m3 antigo e sua disponibilidade; avaliação pula o modelo até completar nova carga
- [ ] Gate check passes: full
- [ ] Test count: ≥ 4 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(embeddings): support bge-m3 on gpu and jina provider`

---

### T7: Busca híbrida

**Effort**: high
**What**: `busca.hibrida` sobre `lexical` + `densa` + `rrf`.
**Where**: `src/projeto_b/busca.py`, `tests/integration/test_busca_hibrida.py`
**Depends on**: T6, T1
**Requirement**: RF08.3, RF08.4, edge case de lista densa menor

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Documento achado só pela lexical e documento achado só pela densa aparecem na híbrida
- [ ] Lexical vazia → ordem da densa
- [ ] Gate check passes: full
- [ ] Test count: ≥ 3 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(busca): hybrid search with RRF`

---

### T8: Avaliação completa e latência

**Effort**: high
**What**: `avaliar` cobre lexical, bm25, densa e híbrida para todo modelo carregado, com `Judged@10` e `results/latencia.csv`.
**Where**: `src/projeto_b/avaliacao.py`, `tests/integration/test_avaliar.py`
**Depends on**: T7, T4, T5
**Requirement**: RF09.1, RF09.2, edge case de modelo sem tabela

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Mini-corpus com e5-base e um 2º modelo falso: linhas = (lexical + bm25 + 2×densa + 2×hibrida) × 3 grupos
- [ ] Modelo registrado sem tabela é pulado com aviso
- [ ] Modelo com tabela mas sem linha de disponibilidade em `modelo_emb` também é pulado; empates do RRF/BM25 preservam a ordem de `busca.*` nas métricas
- [ ] `latencia.csv` com p50 ≤ p95 para cada linha
- [ ] Gate check passes: full
- [ ] Test count: ≥ 3 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(avaliacao): full metrics grid and latency`

---

### T9: Recall do HNSW e escolha do `ef_search`

**Effort**: xhigh
**What**: `busca.densa_trechos` (índice/exata) e `avaliar --hnsw` gravando `hnsw_recall.csv` e a regra de escolha do `ef_search`.
**Where**: `src/projeto_b/busca.py`, `src/projeto_b/avaliacao.py`, `tests/integration/test_hnsw.py`
**Depends on**: T8
**Requirement**: RF09.3, RF09.4

**Tools**: MCP: Context7 (pgvector ef_search, enable_indexscan) · Skill: NONE

**Done when**:
- [ ] `exata=True` não usa o índice (conferido via `EXPLAIN`)
- [ ] Mini-corpus: recall = 1,0 com ef_search 400
- [ ] Regra de escolha: unit sobre tabela sintética (0,93 / 0,96 / 0,99 → escolhe o 2º; nenhum ≥ 0,95 → 400 + aviso)
- [ ] Gate check passes: full
- [ ] Test count: ≥ 4 tests pass

**Tests**: integration (+ unit da regra) · **Gate**: full
**Commit**: `feat(avaliacao): measure HNSW recall against exact search`

---

### T10: Tabela comparativa com o artigo

**Effort**: medium
**What**: `results/artigo.csv` transcrito do artigo (todas as linhas da tabela de resultados; nenhuma estimada) e geração de `results/comparacao.md`.
**Where**: `results/artigo.csv`, `src/projeto_b/avaliacao.py`, `tests/integration/test_comparacao.py`
**Depends on**: T9
**Requirement**: RF09.5, edge case sem artigo.csv

**Tools**: MCP: navegador/arXiv para ler a tabela · Skill: NONE

**Done when**:
- [ ] `artigo.csv` contém pelo menos BM25 G1 27,5 / G2 51,1 / G3 53,3 e OpenAI G1 47,3, e cada linha cita a tabela do artigo no commit
- [ ] `comparacao.md` gerado; sem `artigo.csv` → só nossas linhas + aviso
- [ ] Gate check passes: full
- [ ] Test count: ≥ 2 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(avaliacao): compare results with JurisTCU paper`

---

### T11: Notebook do Colab e geração do bge-m3

**Effort**: medium
**What**: `notebooks/gerar_embeddings_colab.ipynb` e execução real; parquet do bge-m3 trazido para `data/cache/emb/`.
**Where**: `notebooks/gerar_embeddings_colab.ipynb`
**Depends on**: T6
**Requirement**: RF03.1, RF03.4, RF02.6 (bge-m3)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Notebook só clona, instala, roda `embeddar --modelo bge-m3 --dispositivo cuda` e baixa o parquet
- [ ] `ingerir --modelos e5-base,bge-m3` carrega com 0 recodificações (log)
- [ ] `results/truncamento_bge-m3.csv` gerado e versionado (RF02.6)
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `feat(notebooks): colab notebook to generate bge-m3 embeddings`

---

### T12: Geração Jina (estimar → confirmar → carregar)

**Effort**: medium
**What**: Rodar `embeddar --modelo jina --estimar`, decidir com o usuário se a cota comporta, rodar com `--confirmar`, `ingerir --modelos e5-base,bge-m3,jina`.
**Where**: `results/jina_uso.json` (versionado: `JINA_MODEL`, dimensão, trechos, tokens consumidos); `data/cache/emb/jina.parquet` fica fora do git
**Depends on**: T11, T3
**Requirement**: RF04

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Estimativa de tokens mostrada ao usuário antes da geração completa
- [ ] `emb_jina` com contagem igual à de `trecho`; `modelo_emb` registra o `JINA_MODEL`
- [ ] `results/jina_uso.json` gravado com modelo, dimensão, trechos e tokens
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `chore(results): record jina model and token usage` (só metadados; nenhum vetor no git)

---

### T13: Avaliação completa no JurisTCU

**Effort**: medium
**What**: `avaliar --hnsw` no corpus completo; atualizar `EF_SEARCH` com a escolha; rodar `avaliar` de novo; versionar CSVs e `comparacao.md`.
**Where**: `results/`, `src/projeto_b/modelos.py`
**Depends on**: T12, T5, T10
**Requirement**: RF09, RF10, critérios "tabela completa", "recall do HNSW", "meta mínima"

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] `metricas.csv` com 24 linhas: (lexical + bm25 + 3×densa + 3×hibrida) × 3 grupos; sem duplicar lexical/bm25 por modelo
- [ ] `EF_SEARCH` gravado por modelo; recall ≥ 0,95 ou aviso documentado
- [ ] Resultado da meta mínima (nDCG@10 G1 > 27,5?) anotado na mensagem do commit
- [ ] Gate check passes: build

**Tests**: none (execução real; código já testado) · **Gate**: build
**Commit**: `chore(results): full comparison on JurisTCU`

---

### T14: Revisão manual do gabarito

**Effort**: low
**What**: `avaliar --revisao` gera `revisao_julgados.csv` (20 consultas); o usuário preenche `nota_manual`; rodar de novo para o percentual.
**Where**: `src/projeto_b/avaliacao.py`, `tests/integration/test_revisao.py`, `results/revisao_julgados.csv`
**Depends on**: T13
**Requirement**: CA-Julgados (P2 Análise 1, 2)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Teste: sorteio com semente 42 dá 7/7/6 por grupo e só documentos não julgados
- [ ] Teste: com notas preenchidas, percentual correto em `avisos.txt`
- [ ] Revisão humana feita (passo manual do usuário) e percentual versionado
- [ ] Gate check passes: full
- [ ] Test count: ≥ 2 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(avaliacao): manual review of unjudged documents`

---

### T15: Notebook de análise de erros

**Effort**: medium
**What**: `notebooks/analise_erros.ipynb` conforme P2 Análise 3.
**Where**: `notebooks/analise_erros.ipynb`
**Depends on**: T14
**Requirement**: P2 Análise 3, critério "meta mínima" (explicação se não atingida)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Lista consultas do G1 com nDCG@10 densa < lexical − 0,2, com top 3 de cada modo
- [ ] Conclusão escrita em markdown no notebook
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `docs(notebooks): error analysis of dense vs lexical`

---

## Parallel Execution Map

```
Phase 1:  { T1 [P], T2 [P], T3 [P], T4 [P], T5 [P] }
Phase 2:  T2, T3 → T6 → T7 (+T1) → T8 (+T4, T5) → T9 → T10
Phase 3:  T6 → T11 → T12 (+T3) → T13 (+T5, T10) → T14 → T15
```

---

## Task Granularity Check

| Task | Scope | Status |
| ---- | ----- | ------ |
| T1–T5 | 1 função/módulo cada | ✅ Granular |
| T6 | Despacho de provedor + tabela de metadados | ⚠️ OK (mesma mudança de ingestão) |
| T7, T8, T10 | 1 função cada | ✅ Granular |
| T9 | 1 função de busca + 1 rotina de avaliação | ⚠️ OK (uma só medida) |
| T11–T15 | 1 artefato/execução cada | ✅ Granular |

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| ---- | ---------------------- | ------------- | ------ |
| T1–T5 | None | Phase 1 sem setas | ✅ Match |
| T6 | T2, T3 | T2, T3 → T6 | ✅ Match |
| T7 | T6, T1 | T6 → T7 (+T1) | ✅ Match |
| T8 | T7, T4, T5 | T7 → T8 (+T4, T5) | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |
| T11 | T6 | T6 → T11 | ✅ Match |
| T12 | T11, T3 | T11 → T12 (+T3) | ✅ Match |
| T13 | T12, T5, T10 | T12 → T13 (+T5, T10) | ✅ Match |
| T14 | T13 | T13 → T14 | ✅ Match |
| T15 | T14 | T14 → T15 | ✅ Match |

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| ---- | --------------------------- | --------------- | --------- | ------ |
| T1 | Lógica pura | unit | unit | ✅ OK |
| T2 | Lógica pura | unit | unit | ✅ OK |
| T3 | Cliente externo | unit | unit | ✅ OK |
| T4 | Lógica pura | unit | unit | ✅ OK |
| T5 | Lógica pura | unit | unit | ✅ OK |
| T6 | Orquestração/SQL | integration | integration | ✅ OK |
| T7 | SQL/orquestração | integration | integration | ✅ OK |
| T8 | Orquestração | integration | integration | ✅ OK |
| T9 | SQL + orquestração | integration | integration | ✅ OK |
| T10 | Orquestração + dados transcritos | integration | integration | ✅ OK |
| T11 | Notebook | none | none | ✅ OK |
| T12 | Execução de dados | none | none | ✅ OK |
| T13 | Execução + constante `EF_SEARCH` (valor, sem lógica nova) | none | none | ✅ OK |
| T14 | Orquestração | integration | integration | ✅ OK |
| T15 | Notebook | none | none | ✅ OK |
