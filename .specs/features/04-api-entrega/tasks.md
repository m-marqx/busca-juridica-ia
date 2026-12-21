# 04 — API, Docker e entrega — Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Design**: `.specs/features/04-api-entrega/design.md`
**Status**: Draft
**Pré-requisito**: features 02 e 03 concluídas.

---

## Test Coverage Matrix

> Same guidelines as feature 01 (PRD RNF04, AD-006). Strong defaults applied.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Rotas FastAPI (`api`) | integration (TestClient + mini-corpus; LLM falso) | Todas as rotas: caminho feliz + todo edge case + erros (422, 503) | `tests/integration/test_api_*.py` | `uv run pytest -m integration -q` |
| Lógica pura (`medir_api` percentis, `grafico` dados) | unit | Todos os ramos | `tests/unit/test_*.py` | `uv run pytest -m "not integration" -q` |
| Infra (Dockerfile, Compose, CI) | none (smoke manual registrado) | — | — | build gate |
| Documentação (README, GIF) | none | — | — | build gate |

## Parallelism Assessment

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --------- | -------------- | --------------- | -------- |
| unit | Yes | Sem estado compartilhado | Igual às features anteriores |
| integration | No | Banco de teste compartilhado | `tests/integration/conftest.py` |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | Tasks só com testes unitários | `uv run ruff check . && uv run pytest -m "not integration" -q` |
| Full | Tasks com testes de integração | `docker compose up -d db && uv run ruff check . && uv run pytest -q` |
| Build | Infra, docs e fim de fase | `uv run ruff check . && uv run ruff format --check . && docker compose up -d db && uv run pytest -q && docker compose build` |

---

## Execution Plan

### Phase 1: API (Sequential)

```
T1 ──→ T2 ──→ T3
```

### Phase 2: Infra e medição (Parallel OK)

```
T3 ──┬→ T4 ──→ T5
     ├→ T6 [P]
     └→ T7 [P]
```

### Phase 3: Entrega (Sequential)

```
T5, T6, T7 ──→ T8 ──→ T9 ──→ T10
```

---

## Task Breakdown

### T1: `GET /saude` e esqueleto da API

**Effort**: high
**What**: `api.py` com lifespan (engine + pré-carga do e5-base, sem ler tabelas da aplicação), /saude usando SELECT 1, handler de banco fora (503), CORS; dependências fastapi e uvicorn[standard].
**Where**: `src/projeto_b/api.py`, `tests/integration/test_api_saude.py`
**Depends on**: None (features 02 e 03)
**Requirement**: RF13 (P1 Saúde 1)

**Tools**: MCP: Context7 (FastAPI lifespan, CORSMiddleware, exception handlers) · Skill: NONE

**Done when**:
- [ ] `/saude` 200 com banco; 503 com engine apontando para porta fechada, sem a URL na resposta
- [ ] Aplicação inicia com esquema ausente: /saude 200 e /docs acessível; nenhum acesso a modelo_emb no lifespan
- [ ] Gate check passes: full
- [ ] Test count: ≥ 2 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(api): app skeleton with health check`

---

### T2: `GET /buscar`

**Effort**: high
**What**: Endpoint de busca com validação e erros.
**Where**: `src/projeto_b/api.py`, `tests/integration/test_api_buscar.py`
**Depends on**: T1
**Requirement**: RF13 (P1 Busca 1–9), RNF03, RNF05, edge cases

**Tools**: MCP: Context7 (FastAPI Query validation) · Skill: NONE

**Done when**:
- [ ] 200 nos três modos com o formato da spec; `modelo = None` no lexical
- [ ] 422: `q` vazio, só espaços, 501 caracteres, `modo=x`, `k=0`, `k=51`, `modelo` inexistente, `modelo` sem tabela
- [ ] 200 com 500 caracteres exatos; 200 com `&|!:` em `q`; 200 com lista vazia só com stopwords
- [ ] `modelo=jina` sem `JINA_API_KEY` → 503 com a mensagem exata
- [ ] Nenhuma variável de chave definida no teste do caminho feliz (RNF03)
- [ ] Mesma instância de API: esquema ausente → /buscar 503 dados ainda não ingeridos; ingerir cria esquema/corpus → /buscar 200 sem reinício
- [ ] Ingestão de novo modelo e invalidação de modelo incompleto aparecem na requisição seguinte; não há cache da disponibilidade no startup
- [ ] Gate check passes: full
- [ ] Test count: ≥ 14 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(api): GET /buscar with validation`

---

### T3: `POST /perguntar`

**Effort**: medium
**What**: Endpoint do RAG com tradução de `LLMIndisponivel` para 503.
**Where**: `src/projeto_b/api.py`, `tests/integration/test_api_perguntar.py`
**Depends on**: T2
**Requirement**: RF13 (P1 Pergunta 1–5), P1 Saúde 2

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] LLM falso: 200 com o formato de `RespostaRAG`
- [ ] 422 para vazia, só espaços, 501 caracteres
- [ ] `LLMIndisponivel(429)` → 503 com "LLM indisponível" e 429; sem a chave na resposta
- [ ] Com LLM fora, `/buscar` continua 200
- [ ] Corpus ainda ausente → 503 dados ainda não ingeridos, sem chamar LLM; atendimento permite fallback; documentos_preparados ou outros campos extras enviados pelo cliente → 422
- [ ] `/openapi.json` lista os três endpoints com limites
- [ ] Gate check passes: full
- [ ] Test count: ≥ 6 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(api): POST /perguntar with cited answers`

---

### T4: Dockerfile da API

**Effort**: medium
**What**: Imagem com `uv sync --frozen --no-dev`, usuário não root, healthcheck.
**Where**: `Dockerfile`, `.dockerignore`
**Depends on**: T3
**Requirement**: RF14, RNF01 (P1 Docker 4)

**Tools**: MCP: Context7 (uv Docker guide) · Skill: NONE

**Done when**:
- [ ] `docker build .` conclui; `docker run ... id -u` ≠ 0
- [ ] `.dockerignore` exclui `data/`, `.env`, `.venv`, `web/`
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `build: dockerfile for the API`

---

### T5: Serviço `api` no Compose

**Effort**: medium
**What**: Acrescentar `api` ao `docker-compose.yml` com `depends_on` saudável, volumes e `env_file`; atualizar `.env.example` (`CORS_ORIGINS`, `JINA_*`, `OPENROUTER_*`).
**Where**: `docker-compose.yml`, `.env.example`
**Depends on**: T4
**Requirement**: RF14, RNF01 (P1 Docker 1, 3, 5)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] `docker compose up -d` → `api` healthy; `curl localhost:8000/saude` 200
- [ ] `docker compose restart` mantém dados e cache
- [ ] Com volumes novos, API inicia antes da ingestão; exec api ingerir funciona e a busca fica disponível sem restart
- [ ] Gate check passes: build

**Tests**: none (smoke registrado no commit) · **Gate**: build
**Commit**: `build: add api service to docker compose`

---

### T6: Comando `medir-api` [P]

**Effort**: low
**What**: Medição p50/p95 por HTTP com aquecimento.
**Where**: `src/projeto_b/medir_api.py`, `src/projeto_b/__main__.py`, `tests/unit/test_medir_api.py`
**Depends on**: T3
**Requirement**: RNF02 (P1 Latência 1)

**Tools**: MCP: Context7 (httpx) · Skill: NONE

**Done when**:
- [ ] Transporte falso: 10 aquecimentos descartados, 150 medidas, CSV com colunas da spec
- [ ] Percentis conferidos num caso conhecido (1..100 ms → p50 = 50,5, p95 = 95,05, interpolação linear)
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 3 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(cli): medir-api latency command`

---

### T7: Comando `grafico` [P]

**Effort**: low
**What**: `results/ndcg10.png` a partir de `metricas.csv`.
**Where**: `src/projeto_b/grafico.py`, `tests/unit/test_grafico.py`
**Depends on**: T3
**Requirement**: entregáveis (P1 README 2)

**Tools**: MCP: NONE · Skill: `dataviz`

**Done when**:
- [ ] CSV de fixture → PNG gerado; a função de dados retorna só linhas do G1 e as referências 27,5 e 47,3
- [ ] Gate check passes: quick
- [ ] Test count: ≥ 2 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(cli): nDCG@10 chart`

---

### T8: CI completo e checagem de segredos

**Effort**: medium
**What**: Job `build` com `docker compose build`; passo que falha se `.env` estiver versionado.
**Where**: `.github/workflows/ci.yml`
**Depends on**: T5, T6, T7
**Requirement**: RNF04, RNF05 (P1 Segurança 1, 3)

**Tools**: MCP: `gh` · Skill: NONE

**Done when**:
- [ ] CI verde no push
- [ ] Checagem de `.env` comprovada localmente (arquivo de teste fora do commit)
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `ci: build images and block committed env files`

---

### T9: Reprodução em máquina limpa e latência real

**Effort**: medium
**What**: Clonar em diretório novo (ou VM/Codespace), usar volumes novos e seguir o roteiro de instalação desta spec; rodar ingerir, avaliar e medir-api; versionar results/latencia_api.csv. A T10 incorpora ao README o roteiro efetivamente verificado aqui.
**Where**: `results/latencia_api.csv`
**Depends on**: T8
**Requirement**: RNF01 (P1 Docker 2), RNF02 (P1 Latência 2), critério "sobe do zero"

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [ ] `metricas.csv` do e5-base reproduzido (diferença ≤ 0,5 ponto)
- [ ] Sem SQL manual: API saudável com banco vazio, busca 503 antes da carga e 200 após ingerir, sem reiniciar o serviço
- [ ] p95 do padrão registrado; < 500 ms ou causa medida
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `chore(results): clean-machine reproduction and API latency`

---

### T10: README final e demonstração

**Effort**: low
**What**: Reescrever `README.md` com as seções da spec, tabela, gráfico, limitações e atribuição; gravar `docs/demo.gif`.
**Where**: `README.md`, `docs/demo.gif`
**Depends on**: T9
**Requirement**: RNF06, entregáveis (P1 README 1, 3, 4)

**Tools**: MCP: navegador (gravação) · Skill: NONE

**Done when**:
- [ ] Todas as seções da spec, na ordem
- [ ] Todos os números do README batem com `results/`
- [ ] Limitações cobrem os 6 itens da spec
- [ ] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `docs: README with results, limitations and demo`

---

## Parallel Execution Map

```
Phase 1:  T1 ──→ T2 ──→ T3
Phase 2:  T3 ──→ T4 ──→ T5        T3 ──→ { T6 [P], T7 [P] }
Phase 3:  T5, T6, T7 ──→ T8 ──→ T9 ──→ T10
```

---

## Task Granularity Check

| Task | Scope | Status |
| ---- | ----- | ------ |
| T1 | Esqueleto + 1 rota | ✅ Granular |
| T2, T3 | 1 rota cada | ✅ Granular |
| T4 | 1 Dockerfile | ✅ Granular |
| T5 | Compose + `.env.example` | ⚠️ OK (mesma mudança de config) |
| T6, T7 | 1 comando cada | ✅ Granular |
| T8 | 1 workflow | ✅ Granular |
| T9 | 1 execução | ✅ Granular |
| T10 | README + GIF | ⚠️ OK (mesma entrega) |

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| ---- | ---------------------- | ------------- | ------ |
| T1 | None | — | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T2 | T2 → T3 | ✅ Match |
| T4 | T3 | T3 → T4 | ✅ Match |
| T5 | T4 | T4 → T5 | ✅ Match |
| T6 | T3 | T3 → T6 | ✅ Match |
| T7 | T3 | T3 → T7 | ✅ Match |
| T8 | T5, T6, T7 | T5, T6, T7 → T8 | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| ---- | --------------------------- | --------------- | --------- | ------ |
| T1 | Rotas | integration | integration | ✅ OK |
| T2 | Rotas | integration | integration | ✅ OK |
| T3 | Rotas | integration | integration | ✅ OK |
| T4 | Infra | none | none | ✅ OK |
| T5 | Infra | none | none | ✅ OK |
| T6 | Lógica pura | unit | unit | ✅ OK |
| T7 | Lógica pura | unit | unit | ✅ OK |
| T8 | Infra | none | none | ✅ OK |
| T9 | Execução real | none | none | ✅ OK |
| T10 | Documentação | none | none | ✅ OK |
