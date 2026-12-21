# 05 — Opcionais — Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Design**: `.specs/features/05-opcionais/design.md`
**Status**: Draft
**Pré-requisito**: features 01–04 verificadas.

---

## Test Coverage Matrix

> Same guidelines as feature 01 (PRD RNF04, AD-006). Strong defaults applied. Interface: no Python guideline applies; strong default for UI = e2e smoke on every AC path.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Busca com filtros, rotas novas | integration | Todos os filtros × modos; erros 422/503; edge cases | `tests/integration/test_*.py` | `uv run pytest -m integration -q` |
| `rerank` (lógica de reordenação) | unit (cross-encoder falso) | Ordem, corte em 50, lista menor | `tests/unit/test_rerank.py` | `uv run pytest -m "not integration" -q` |
| Interface (`web/`) | e2e (Playwright) | Cada AC do RF16: caminho feliz + 422/503 + citação clicável | `web/e2e/*.spec.ts` | `cd web && npx playwright test` |
| Infra (`web/Dockerfile`, Compose) | none | — | — | build gate |

## Parallelism Assessment

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --------- | -------------- | --------------- | -------- |
| unit | Yes | Sem estado | — |
| integration | No | Banco compartilhado | `tests/integration/conftest.py` |
| e2e | Yes | API interceptada com `page.route` por teste | Design |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | Tasks só com unit | `uv run ruff check . && uv run pytest -m "not integration" -q` |
| Full | Tasks com integração | `docker compose up -d db && uv run ruff check . && uv run pytest -q` |
| UI | Tasks da interface | `cd web && npm run lint && npm run build && npx playwright test` |
| Build | Fim de fase | `uv run ruff check . && uv run ruff format --check . && docker compose up -d db && uv run pytest -q && docker compose --profile ui build` |

---

## Execution Plan

### Phase 1: Filtros e rerank no backend (Sequential — integração)

```
T1 ──→ T2 ──→ T4 (+T3)
T3 [P]
```

### Phase 2: Medição (Sequential)

```
T4 ──→ T5
```

### Phase 3: Interface (Sequential)

```
T2 ──→ T6 ──→ T7 ──→ T8 ──→ T9
```

---

## Task Breakdown

### T1: Filtros nas buscas

**Effort**: xhigh
**What**: Filtros nos três modos; densa filtrada exata em todos os trechos elegíveis, agregada por documento antes de LIMIT k; caminho sem filtros mantém HNSW.
**Where**: `src/projeto_b/busca.py`, `tests/integration/test_busca_filtros.py`
**Depends on**: None (feature 04)
**Requirement**: RF17 (AC 1, 2)

**Tools**: MCP: Context7 (pgvector distância exata; PostgreSQL CTE MATERIALIZED e EXPLAIN) · Skill: NONE

**Done when**:
- [ ] Cada filtro sozinho e combinados: todos os resultados satisfazem, nos três modos
- [ ] Densa filtrada retorna documento que estava fora dos `n_trechos` sem filtro
- [ ] Fixture seletiva com todos os elegíveis fora do top-N global retorna ranking exato esperado; muitos trechos de um documento não impedem retornar k documentos distintos quando há elegíveis suficientes
- [ ] EXPLAIN confirma pontuação exata dos elegíveis e agrupamento antes do corte; caminho sem filtros mantém o teste HNSW da feature 01
- [ ] Gate check passes: full
- [ ] Test count: ≥ 6 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(busca): area, tema and year filters`

---

### T2: Filtros na API, `/filtros` e `/modelos`

**Effort**: medium
**What**: Parâmetros em /buscar e /perguntar, propagados por rag.responder/recuperar_documentos; rotas de filtros/modelos consultando o estado atual por requisição.
**Where**: `src/projeto_b/api.py`, `src/projeto_b/rag.py`, `tests/integration/test_api_filtros.py`
**Depends on**: T1
**Requirement**: RF17 (AC 3–8), edge cases

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] `ano_de > ano_ate` → 422; área desconhecida → 200 vazio
- [ ] `/filtros` com distintos ordenados e anos min/max; `/modelos` com `exige_chave` e `disponivel`
- [ ] `/perguntar` com filtro que elimina tudo → recusa sem LLM
- [ ] Mesma instância da API: /filtros e /modelos recebem novos dados/modelos após ingestão e removem a disponibilidade invalidada, sem restart; antes da carga retornam 503 dados ainda não ingeridos
- [ ] Gate check passes: full
- [ ] Test count: ≥ 6 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(api): filters, /filtros and /modelos`

---

### T3: Reordenação por cross-encoder [P]

**Effort**: medium
**What**: `rerank.reordenar` com corte em 50; confirmar no Hugging Face o modelo padrão e a licença.
**Where**: `src/projeto_b/rerank.py`, `tests/unit/test_rerank.py`
**Depends on**: None
**Requirement**: RF15 (AC 1, 5)

**Tools**: MCP: Context7 (sentence-transformers CrossEncoder) · Skill: NONE

**Done when**:
- [ ] Cross-encoder falso com scores conhecidos → ordem esperada; só os 50 primeiros entram
- [ ] Lista com 7 documentos → reordena os 7
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 3 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(rerank): cross-encoder reranking of top 50`

---

### T4: Rerank na híbrida, na API e na avaliação

**Effort**: high
**What**: `hibrida(..., rerank=True)`, parâmetro `rerank` em `/buscar`, modo `hibrida+rerank` em `avaliar` e na `comparacao.md`.
**Where**: `src/projeto_b/busca.py`, `api.py`, `avaliacao.py`, `tests/integration/test_rerank_integrado.py`
**Depends on**: T2, T3
**Requirement**: RF15 (AC 2–4)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] `/buscar?rerank=true` usa a reordenação (cross-encoder falso); padrão `false`
- [ ] `metricas.csv`/`latencia.csv` do mini-corpus têm `hibrida+rerank`
- [ ] Cross-encoder indisponível → 503 só com `rerank=true`
- [ ] Gate check passes: full
- [ ] Test count: ≥ 4 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(busca): optional rerank mode in API and evaluation`

---

### T5: Medição real do rerank

**Effort**: medium
**What**: avaliar no JurisTCU com rerank; versionar ganho/p95. Medir também consultas com um filtro seletivo e um amplo, registrando configuração e latência da busca exata filtrada separadamente em results/latencia_filtros.csv.
**Where**: `results/`
**Depends on**: T4
**Requirement**: RF15, Success Criteria

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] Ganho de nDCG@10 e p95 adicional publicados em `comparacao.md`
- [ ] Latência com filtros publicada separadamente, com filtros usados, modo, modelo, n, p50_ms e p95_ms; a medição padrão sem filtros não é substituída por ela
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `chore(results): rerank gain and latency`

---

### T6: App Next.js e página de busca

**Effort**: medium
**What**: Criar `web/` (TypeScript, App Router), página de busca com seletores e filtros, Playwright configurado.
**Where**: `web/app/page.tsx`, `web/components/`, `web/e2e/busca.spec.ts`
**Depends on**: T2
**Requirement**: RF16 (AC 1, 2, 4, 5)

**Tools**: MCP: Context7 (Next.js, Playwright) · Skill: `frontend-design`

**Done when**:
- [ ] e2e: busca mostra resultados na ordem da API; 422 interceptado mostra `detail`
- [ ] e2e: navegação só por teclado envia a busca; campos com `<label>`
- [ ] Gate check passes: UI
- [ ] Test count: ≥ 3 e2e tests pass

**Tests**: e2e · **Gate**: UI
**Commit**: `feat(web): search page`

---

### T7: Página de pergunta com citações

**Effort**: medium
**What**: `app/perguntar/page.tsx` com `[n]` → âncora para o cartão; recusa como aviso.
**Where**: `web/app/perguntar/page.tsx`, `web/components/Resposta.tsx`, `web/e2e/perguntar.spec.ts`
**Depends on**: T6
**Requirement**: RF16 (AC 3, 4)

**Tools**: MCP: NONE · Skill: `frontend-design`

**Done when**:
- [ ] e2e: resposta interceptada com [2] → clique leva ao cartão `#doc-2`
- [ ] e2e: recusa aparece como aviso; 503 mostra "LLM indisponível"
- [ ] Gate check passes: UI
- [ ] Test count: ≥ 3 e2e tests pass

**Tests**: e2e · **Gate**: UI
**Commit**: `feat(web): question page with clickable citations`

---

### T8: Serviço `web` no Compose

**Effort**: medium
**What**: `web/Dockerfile` e serviço com `profiles: ["ui"]`; `NEXT_PUBLIC_API_URL` no `.env.example`.
**Where**: `web/Dockerfile`, `docker-compose.yml`, `.env.example`
**Depends on**: T7
**Requirement**: RF16 (AC 6)

**Tools**: MCP: Context7 (Next.js standalone output) · Skill: NONE

**Done when**:
- [ ] `docker compose --profile ui up -d` → `http://localhost:3000` busca na API real
- [ ] `docker compose up -d` sem perfil não sobe `web`
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `build: add web service under ui profile`

---

### T9: Demonstração na interface

**Effort**: low
**What**: Regravar `docs/demo.gif` na interface e atualizar o README.
**Where**: `docs/demo.gif`, `README.md`
**Depends on**: T8
**Requirement**: Success Criteria

**Tools**: MCP: navegador · Skill: NONE

**Done when**:
- [ ] GIF mostra busca e pergunta com citação
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `docs: demo recorded on web interface`

---

## Parallel Execution Map

```
Phase 1:  T1 ──→ T2 ──→ T4 (+T3)        T3 [P]
Phase 2:  T4 ──→ T5
Phase 3:  T2 ──→ T6 ──→ T7 ──→ T8 ──→ T9
```

---

## Task Granularity Check

| Task | Scope | Status |
| ---- | ----- | ------ |
| T1 | 1 parâmetro em 3 funções do mesmo módulo | ⚠️ OK (mesma mudança) |
| T2 | Parâmetros + 2 rotas pequenas | ⚠️ OK (mesmo arquivo) |
| T3 | 1 função | ✅ Granular |
| T4 | Ligação do rerank em 3 pontos | ⚠️ OK (uma opção ponta a ponta) |
| T5 | 1 execução | ✅ Granular |
| T6 | 1 página + setup | ⚠️ OK (setup necessário para testar) |
| T7 | 1 página | ✅ Granular |
| T8 | 1 serviço | ✅ Granular |
| T9 | 1 gravação | ✅ Granular |

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| ---- | ---------------------- | ------------- | ------ |
| T1 | None | — | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | None | T3 [P] | ✅ Match |
| T4 | T2, T3 | T2 → T4 (+T3) | ✅ Match |
| T5 | T4 | T4 → T5 | ✅ Match |
| T6 | T2 | T2 → T6 | ✅ Match |
| T7 | T6 | T6 → T7 | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| ---- | --------------------------- | --------------- | --------- | ------ |
| T1 | Busca com filtros | integration | integration | ✅ OK |
| T2 | Rotas | integration | integration | ✅ OK |
| T3 | rerank | unit | unit | ✅ OK |
| T4 | Busca + rotas + avaliação | integration | integration | ✅ OK |
| T5 | Execução real | none | none | ✅ OK |
| T6 | Interface | e2e | e2e | ✅ OK |
| T7 | Interface | e2e | e2e | ✅ OK |
| T8 | Infra | none | none | ✅ OK |
| T9 | Documentação | none | none | ✅ OK |
