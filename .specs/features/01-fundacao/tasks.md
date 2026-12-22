# 01 — Fundação — Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Design**: `.specs/features/01-fundacao/design.md`
**Status**: Implementado e verificado (2026-12-21, `validation.md`)

---

## Test Coverage Matrix

> Generated from project guidelines and spec — confirm before Execute. Guidelines found: PRD RNF04 ("testes das métricas num caso conhecido, do RRF e da busca sem acento; lint com ruff; pytest e lint no CI") and AD-006. Repo has no tests yet — strong defaults applied on top.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Lógica pura (`fatiamento`, `modelos`, `dados.ler/validar`, `avaliacao.metricas`, `config`) | unit | Todos os ramos; 1:1 com os ACs; todo edge case listado tem teste | `tests/unit/test_*.py` | `uv run pytest -m "not integration" -q` |
| Embeddings (`embeddings`) | unit (codificador falso via monkeypatch) | Identidade do cache, sha1 do texto, recálculo parcial, normalização, prefixos | `tests/unit/test_embeddings.py` | `uv run pytest -m "not integration" -q` |
| Acesso a dados e SQL (`db`, `ingestao`, `busca`, `avaliacao.avaliar`) | integration (PostgreSQL + pgvector, mini-corpus) | Caminhos principais + edge cases da spec + erros | `tests/integration/test_*.py` | `uv run pytest -m integration -q` |
| CLI (`__main__`) | integration | Cada comando no mini-corpus: sucesso e código de saída de erro | `tests/integration/test_cli.py` | `uv run pytest -m integration -q` |
| Config / infraestrutura (`pyproject`, Compose, CI, `.env.example`) | none | — (build gate) | — | build gate |

## Parallelism Assessment

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --------- | -------------- | --------------- | -------- |
| unit | Yes | Sem estado compartilhado; `tmp_path` por teste; modelos falsos | Design: funções puras e injeção do codificador |
| integration | No | Um banco de teste compartilhado (`projeto_b_test`), esquema recriado por sessão e tabelas truncadas por teste | Fixture `db` em `tests/integration/conftest.py` (T11) |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | Tasks só com testes unitários | `uv run ruff check . && uv run pytest -m "not integration" -q` |
| Full | Tasks com testes de integração | `docker compose up -d db && uv run ruff check . && uv run pytest -q` |
| Build | Fim de fase e tasks de config | `uv run ruff check . && uv run ruff format --check . && docker compose up -d db && uv run pytest -q && docker compose config -q` |

---

## Execution Plan

### Phase 1: Scaffold (Sequential)

```
T1 ──→ T2 ──→ T3
```

### Phase 2: Lógica pura (Parallel OK)

```
T1 ──┬→ T4 [P] ──→ T5 ──→ T6
     ├→ T7 [P] ──┐
     ├→ T8 [P] ──┴→ T9 ──→ T10
     └→ T15 [P]
```

### Phase 3: Banco e busca (Sequential — integração não é paralelizável)

```
T2, T4, T8 ──→ T11 ──→ T12 (+T6, T10) ──→ T13 ──→ T14
```

### Phase 4: Avaliação e carga real (Sequential)

```
T13, T14, T15 ──→ T16 ──→ T17 (+T12) ──→ T18 (+T2)
```

---

## Task Breakdown

### T1: Scaffold do pacote Python

**Effort**: medium
**What**: `pyproject.toml` (Python 3.12, uv, ruff, pytest com marcador `integration`), `uv.lock`, `src/projeto_b/__init__.py`, `tests/unit/test_smoke.py` (importa o pacote).
**Where**: raiz, `src/projeto_b/`, `tests/`
**Depends on**: None
**Reuses**: —
**Requirement**: RNF04

**Tools**:
- MCP: Context7 (uv, ruff, pytest config)
- Skill: NONE

**Done when**:
- [x] `uv sync` instala dependências fixadas: sqlalchemy, psycopg[binary], pgvector, pandas, pyarrow, numpy, huggingface_hub, sentence-transformers, ir_measures; dev: pytest, ruff
- [x] `[tool.pytest.ini_options] markers = ["integration: precisa de PostgreSQL"]`
- [x] Gate check passes: `uv run ruff check . && uv run pytest -m "not integration" -q`
- [x] Test count: 1 test passes

**Tests**: none (config) — o smoke test só prova o gate
**Gate**: quick (Compose só passa a existir na T2)
**Commit**: `chore: scaffold python package with uv, ruff and pytest`

---

### T2: Docker Compose com o banco e `.env.example`

**Effort**: medium
**What**: `docker-compose.yml` com o serviço `db` (`pgvector/pgvector:<versão>-pg16` com tag exata conferida no Docker Hub, pgvector ≥ 0.8, healthcheck `pg_isready`, volume `pgdata`, porta 5432) e `.env.example` com `DATABASE_URL`, `POSTGRES_*`.
**Where**: `docker-compose.yml`, `.env.example`
**Depends on**: T1
**Reuses**: —
**Requirement**: RNF04, RNF05

**Tools**:
- MCP: Context7 (pgvector Docker image)
- Skill: NONE

**Done when**:
- [x] `docker compose up -d db` fica `healthy` e `SELECT default_version FROM pg_available_extensions WHERE name='vector'` retorna ≥ 0.8
- [x] `.env` não aparece em `git status` após `cp .env.example .env`
- [x] Gate check passes: build gate

**Tests**: none
**Gate**: build
**Commit**: `chore: add docker compose with postgres 16 and pgvector`

---

### T3: CI no GitHub Actions

**Effort**: medium
**What**: Workflow com jobs `lint` (ruff check + format --check) e `test` (service container com a mesma tag exata da T2, `uv run pytest -q` com `DATABASE_URL` do service).
**Where**: `.github/workflows/ci.yml`
**Depends on**: T1, T2
**Reuses**: tag da imagem fixada na T2
**Requirement**: RNF04

**Tools**:
- MCP: Context7 (setup-uv action), `gh`
- Skill: NONE

**Done when**:
- [x] Workflow roda verde no push da branch
- [x] Gate check passes: build gate

**Tests**: none
**Gate**: build
**Commit**: `ci: run ruff and pytest with pgvector service`

---

### T4: Módulo de configuração [P]

**Effort**: medium
**What**: `config.py` com `database_url()`, `DATA_DIR`, `RESULTS_DIR`.
**Where**: `src/projeto_b/config.py`, `tests/unit/test_config.py`
**Depends on**: T1
**Requirement**: RF01 (edge case DATABASE_URL)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Sem `DATABASE_URL`: erro com a mensagem exata "DATABASE_URL não definida"
- [x] Com variável: retorna o valor
- [x] Gate check passes: quick
- [x] Test count: ≥ 3 tests pass

**Tests**: unit
**Gate**: quick
**Commit**: `feat(config): read environment settings`

---

### T5: Leitura e validação dos CSVs + mini-corpus de fixture

**Effort**: high
**What**: `dados.ler` e `dados.validar`; fixture `tests/fixtures/mini/{doc,query,qrel}.csv` (≈30 documentos sintéticos no formato real, 6 consultas, 2 por grupo, notas 0–3, incluindo acentos, termo hifenizado, documento sem excerto e excerto de 400 palavras). Baixar uma vez os CSVs reais para conferir cabeçalhos e fixar o mapeamento de colunas.
**Where**: `src/projeto_b/dados.py`, `tests/unit/test_dados.py`, `tests/fixtures/mini/`
**Depends on**: T4
**Reuses**: script inicial, se fornecido
**Requirement**: RF01.3, RF01.4

**Tools**: MCP: Context7 (huggingface_hub) · Skill: NONE

**Done when**:
- [x] Mapeamento de colunas real documentado em `dados.py` e no design
- [x] `validar` levanta `DadosInvalidos` para documento_id faltante, consulta_id faltante e nota 4, com contagem e no máximo 20 exemplos
- [x] Mini-corpus válido passa sem erro
- [x] Gate check passes: quick
- [x] Test count: ≥ 6 tests pass

**Tests**: unit
**Gate**: quick
**Commit**: `feat(dados): read and validate JurisTCU csv files`

---

### T6: Download com revisão fixada

**Effort**: high
**What**: `dados.baixar(destino)` com `hf_hub_download(repo_type="dataset", revision=REVISAO)`, escrita em `.part` e rename, pulando arquivos existentes. Fixar `REVISAO` com o commit hash atual do dataset.
**Where**: `src/projeto_b/dados.py`, `tests/unit/test_dados_baixar.py`
**Depends on**: T5
**Requirement**: RF01.1, RF01.2, edge case de download interrompido

**Tools**: MCP: Context7 (huggingface_hub) · Skill: NONE

**Done when**:
- [x] Com arquivos já presentes, a função de download (mock) não é chamada
- [x] Falha simulada no meio não deixa arquivo final nem `.part`
- [x] Gate check passes: quick
- [x] Test count: ≥ 3 tests pass

**Tests**: unit (download mockado)
**Gate**: quick
**Commit**: `feat(dados): download dataset at pinned revision`

---

### T7: Fatiamento em janelas [P]

**Effort**: high
**What**: `janelas()` e `fatiar()` conforme RF02.
**Where**: `src/projeto_b/fatiamento.py`, `tests/unit/test_fatiamento.py`
**Depends on**: T1
**Requirement**: RF02.1–RF02.5

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Excerto de 0 palavras → 1 trecho só com enunciado; 220 → 1 janela; 221 → 2 janelas ([0,220) e [180,221)); 400 → 2 janelas ([0,220) e [180,400))
- [x] Texto `enunciado + "\n\n" + janela`; ids `"<doc>:<ordem>"` a partir de 0; determinístico
- [x] Gate check passes: quick
- [x] Test count: ≥ 6 tests pass

**Tests**: unit
**Gate**: quick
**Commit**: `feat(fatiamento): split excerpts into overlapping windows`

---

### T8: Registro de modelos [P]

**Effort**: high
**What**: `modelos.py` com `ModeloEmb`, `MODELOS` (`e5-base`), revisão dos pesos/tokenizer fixada e `tabela(slug)`.
**Where**: `src/projeto_b/modelos.py`, `tests/unit/test_modelos.py`
**Depends on**: T1
**Requirement**: RF03, RF05 (nome de tabela seguro)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] `tabela("e5-base") == "emb_e5_base"`; slug desconhecido ou com caracteres fora de `[a-z0-9-]` levanta `KeyError`
- [x] Gate check passes: quick
- [x] Test count: ≥ 3 tests pass

**Tests**: unit
**Gate**: quick
**Commit**: `feat(modelos): add embedding model registry`

---

### T9: Embeddings com cache em parquet

**Effort**: xhigh
**What**: `embeddings.gerar` e `codificar_consulta` com prefixos, normalização, identidade nos metadados do parquet e reutilização por sha1 apenas dentro dessa identidade; suporte a `regenerar`.
**Where**: `src/projeto_b/embeddings.py`, `tests/unit/test_embeddings.py`
**Depends on**: T7, T8
**Reuses**: `sentence-transformers`
**Requirement**: RF03.1–RF03.5, RF03.7 (P1 Embeddings)

**Tools**: MCP: Context7 (sentence-transformers encode, normalize_embeddings) · Skill: NONE

**Done when**:
- [x] Codificador falso registra chamadas: 2ª execução codifica 0 textos; texto alterado → codifica só 1
- [x] Prefixos `passage: ` / `query: ` chegam ao codificador
- [x] Vetores com norma 1 ± 1e-3
- [x] Parquet contém identidade de codificação; sem banco, modelo/revisão/parâmetros divergentes ou metadados ausentes causam erro antes de codificar, mesmo com textos e dimensões iguais
- [x] Regeneração explícita cria cache com identidade nova sem reutilizar linhas antigas; escrita atômica preserva o arquivo anterior se falhar antes da substituição
- [x] Gate check passes: quick
- [x] Test count: ≥ 5 tests pass

**Tests**: unit
**Gate**: quick
**Commit**: `feat(embeddings): encode chunks with parquet cache`

---

### T10: Relatório de truncamento

**Effort**: high
**What**: `relatorio_truncamento(slug, trechos)` → `results/truncamento_<slug>.csv`, chamado por `gerar` para os trechos atuais, inclusive em cache hit.
**Where**: `src/projeto_b/embeddings.py`, `tests/unit/test_truncamento.py`
**Depends on**: T9
**Requirement**: RF02.6

**Tools**: MCP: Context7 (tokenizer do sentence-transformers) · Skill: NONE

**Done when**:
- [x] Com tokenizer falso e limite 5, trechos de 3 e 8 tokens → total 2, acima 1, 50,0%, máximo 8
- [x] `gerar` grava o relatório na primeira execução e o atualiza quando o conjunto de trechos muda, mesmo sem precisar recodificar vetores
- [x] Gate check passes: quick
- [x] Test count: ≥ 2 tests pass

**Tests**: unit
**Gate**: quick
**Commit**: `feat(embeddings): report truncation per model`

---

### T11: Esquema SQL e conexão

**Effort**: high
**What**: `sql/schema.sql`, `db.py` (`engine`, `criar_esquema`, `criar_tabela_emb`) e `tests/integration/conftest.py` com banco de teste.
**Where**: `sql/schema.sql`, `src/projeto_b/db.py`, `tests/integration/`
**Depends on**: T2, T4, T8
**Requirement**: RF05.1, edge case de extensões

**Tools**: MCP: Context7 (pgvector HNSW, SQLAlchemy 2) · Skill: NONE

**Done when**:
- [x] `criar_esquema` roda duas vezes sem erro
- [x] `to_tsvector('pt_unaccent','licitação') = to_tsvector('pt_unaccent','licitacao')`
- [x] `criar_tabela_emb(slug, 768)` cria tabela e índice HNSW `vector_cosine_ops` (conferido em `pg_indexes`)
- [x] Gate check passes: full
- [x] Test count: ≥ 4 tests pass

**Tests**: integration
**Gate**: full
**Commit**: `feat(db): create schema with full-text and pgvector`

---

### T12: Orquestração da ingestão

**Effort**: xhigh
**What**: `ingestao.ingerir()` prepara dados e vetores antes de publicar toda a carga numa transação, com upsert, remoção de trechos obsoletos e invalidação de vetores de textos alterados em todas as tabelas de embeddings.
**Where**: `src/projeto_b/ingestao.py`, `tests/integration/test_ingestao.py`
**Depends on**: T6, T10, T11
**Requirement**: RF01.1, RF01.3, RF01.5–RF01.7, RF03.6–RF03.7

**Tools**: MCP: Context7 (SQLAlchemy upsert) · Skill: NONE

**Done when**:
- [x] Mini-corpus: contagens de documento/consulta/qrel/trecho/emb batem com a fixture
- [x] 2ª execução mantém as contagens
- [x] `qrel` adulterado: nada é gravado e a exceção sai com a contagem
- [x] Documento encurtado de três trechos para um: os dois IDs obsoletos e seus vetores somem; documento removido não deixa qrels, trechos ou vetores órfãos
- [x] Mesmo trecho_id com texto alterado invalida vetores antigos em todas as tabelas de modelos; a carga solicitada recebe os vetores novos
- [x] Falha na escrita dos embeddings reverte mudanças em documentos, qrels e trechos; não há chamadas externas durante a transação
- [x] Gate check passes: full
- [x] Test count: ≥ 3 tests pass

**Tests**: integration
**Gate**: full
**Commit**: `feat(ingestao): load corpus, chunks and embeddings idempotently`

---

### T13: Busca lexical

**Effort**: high
**What**: `busca.lexical` e `sql/busca_lexical.sql`.
**Where**: `src/projeto_b/busca.py`, `sql/busca_lexical.sql`, `tests/integration/test_busca_lexical.py`
**Depends on**: T12
**Requirement**: RF06, RF05.1–RF05.4, RF05.6

**Tools**: MCP: Context7 (PostgreSQL full-text) · Skill: NONE

**Done when**:
- [x] OU entre termos (documento só com "dispensa" aparece para "licitação dispensa")
- [x] "licitacao" e "licitação" retornam a mesma lista
- [x] Só stopwords → `[]`; consulta vazia → `[]`
- [x] Termo hifenizado da fixture é encontrado (risco do design)
- [x] Empate desempatado por id
- [x] Gate check passes: full
- [x] Test count: ≥ 6 tests pass

**Tests**: integration
**Gate**: full
**Commit**: `feat(busca): lexical search with OR and ts_rank_cd`

---

### T14: Busca densa

**Effort**: high
**What**: `busca.densa` e `sql/busca_densa.sql`.
**Where**: `src/projeto_b/busca.py`, `sql/busca_densa.sql`, `tests/integration/test_busca_densa.py`
**Depends on**: T13
**Requirement**: RF07, RF05.5, RF05.6

**Tools**: MCP: Context7 (pgvector) · Skill: NONE

**Done when**:
- [x] Documento com vários trechos aparece uma vez, com o score do melhor trecho
- [x] Retorna no máximo `k`; `EXPLAIN` mostra uso do índice HNSW
- [x] Consulta vazia → `[]` sem chamar o codificador
- [x] Gate check passes: full
- [x] Test count: ≥ 4 tests pass

**Tests**: integration (codificador falso determinístico)
**Gate**: full
**Commit**: `feat(busca): dense search aggregated by best chunk`

---

### T15: Métricas no caso conhecido [P]

**Effort**: xhigh
**What**: `avaliacao.metricas` sobre `ir_measures`, × 100, com conversão dos rankings ordenados para scores `-posicao`; caso conhecido calculado à mão em `tests/fixtures/metricas_caso.json`.
**Where**: `src/projeto_b/avaliacao.py`, `tests/unit/test_metricas.py`
**Depends on**: T1
**Requirement**: RF09 (P/R/MRR/nDCG), RF09.3–RF09.6 (P1 Primeira tabela)

**Tools**: MCP: Context7 (ir_measures) · Skill: NONE

**Done when**:
- [x] Caso conhecido: P@10, R@10, MRR@10, nDCG@10 batem com o esperado (tolerância 1e-6)
- [x] Documento não julgado conta como irrelevante; nota 0 não é relevante
- [x] Consulta sem relevante julgado fica fora da média de R@10
- [x] Convenção de ganho do nDCG conferida contra o artigo e registrada no design (conferida e registrada; o artigo não informa ferramenta nem fórmula de ganho, então não há confirmação nem divergência; ver design "avaliacao")
- [x] `[A, B]` com scores originais iguais e apenas A relevante mantém A em primeiro: MRR@10 = nDCG@10 = 100,0; scores originais não são modificados
- [x] Gate check passes: quick
- [x] Test count: ≥ 5 tests pass

**Tests**: unit
**Gate**: quick
**Commit**: `feat(avaliacao): compute IR metrics with ir_measures`

---

### T16: Comando de avaliação

**Effort**: high
**What**: `avaliacao.avaliar(configs)` gravando `results/metricas.csv` e `results/avisos.txt`.
**Where**: `src/projeto_b/avaliacao.py`, `tests/integration/test_avaliar.py`
**Depends on**: T13, T14, T15
**Requirement**: RF09.1, RF09.2

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Mini-corpus: CSV com 6 linhas (lexical/densa × G1/G2/G3) e as colunas da spec, uma casa decimal
- [x] Usa `busca.lexical`/`busca.densa` (sem cópia de lógica)
- [x] Ranking empatado atravessa busca → avaliação sem reordenação por ID do avaliador
- [x] Gate check passes: full
- [x] Test count: ≥ 2 tests pass

**Tests**: integration
**Gate**: full
**Commit**: `feat(avaliacao): write metrics table per mode and group`

---

### T17: CLI

**Effort**: medium
**What**: `python -m projeto_b ingerir | embeddar | avaliar`, incluindo `embeddar --regenerar`.
**Where**: `src/projeto_b/__main__.py`, `tests/integration/test_cli.py`
**Depends on**: T12, T16
**Requirement**: RF01, RF03.5, RF09

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Os três comandos rodam no mini-corpus com exit 0
- [x] `embeddar` funciona sem `DATABASE_URL`
- [x] Cache incompatível é rejeitado; `embeddar --regenerar` permite reconstruí-lo com a identidade atual
- [x] Erro de dados → exit ≠ 0; sem `DATABASE_URL` em `ingerir` → exit ≠ 0 e mensagem
- [x] Gate check passes: full
- [x] Test count: ≥ 4 tests pass

**Tests**: integration
**Gate**: full
**Commit**: `feat(cli): add ingerir, embeddar and avaliar commands`

---

### T18: Carga real e primeira tabela

**Effort**: medium
**What**: Rodar `ingerir` e `avaliar` no JurisTCU completo; versionar `results/metricas.csv` e `results/truncamento_e5-base.csv`.
**Where**: `results/`
**Depends on**: T17, T2
**Requirement**: RF01.1, RF09, Success Criteria da feature

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Contagens 16.045 / 150 / 2.250 conferidas por SQL e registradas na mensagem do commit
- [x] `results/metricas.csv` com 6 linhas; nDCG@10 do G1 lexical anotado para comparar com o BM25 do artigo (27,5)
- [x] Tempo de geração dos embeddings em CPU registrado (para o README)
- [x] Gate check passes: build

**Tests**: none (execução de dados real)
**Gate**: build
**Commit**: `chore(results): first metrics table on full JurisTCU`

---

## Parallel Execution Map

```
Phase 1:  T1 ──→ T2 ──→ T3
Phase 2:  T1 done ──→ { T4 [P], T7 [P], T8 [P], T15 [P] }
          T4 ──→ T5 ──→ T6
          T7, T8 ──→ T9 ──→ T10
Phase 3:  T2, T4, T8 ──→ T11 ──→ T12 (+T6, T10) ──→ T13 ──→ T14      (integração: sequencial)
Phase 4:  T16 ──→ T17 ──→ T18
```

---

## Task Granularity Check

| Task | Scope | Status |
| ---- | ----- | ------ |
| T1 | Config do pacote | ✅ Granular (config coesa) |
| T2 | Compose + .env.example | ⚠️ OK (2 arquivos de infra coesos) |
| T3 | 1 workflow | ✅ Granular |
| T4 | 1 módulo | ✅ Granular |
| T5 | 2 funções + fixture | ⚠️ OK (fixture é dado de teste do mesmo módulo) |
| T6 | 1 função | ✅ Granular |
| T7 | 2 funções coesas | ✅ Granular |
| T8 | 1 registro | ✅ Granular |
| T9 | 2 funções coesas | ✅ Granular |
| T10 | 1 função | ✅ Granular |
| T11 | Esquema + conexão | ⚠️ OK (coesos; conftest é o harness) |
| T12 | 1 função | ✅ Granular |
| T13 | 1 função + 1 SQL | ✅ Granular |
| T14 | 1 função + 1 SQL | ✅ Granular |
| T15 | 1 função | ✅ Granular |
| T16 | 1 função | ✅ Granular |
| T17 | 1 módulo CLI | ✅ Granular |
| T18 | 1 execução | ✅ Granular |

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| ---- | ---------------------- | ------------- | ------ |
| T1 | None | — | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | T1, T2 | T2 → T3 (T1 transitivo, declarado) | ✅ Match |
| T4 | T1 | T1 → T4 | ✅ Match |
| T5 | T4 | T4 → T5 | ✅ Match |
| T6 | T5 | T5 → T6 | ✅ Match |
| T7 | T1 | T1 → T7 | ✅ Match |
| T8 | T1 | T1 → T8 | ✅ Match |
| T9 | T7, T8 | T7, T8 → T9 | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |
| T11 | T2, T4, T8 | T2, T4, T8 → T11 | ✅ Match |
| T12 | T6, T10, T11 | T11 → T12 (+T6, T10) | ✅ Match |
| T13 | T12 | T12 → T13 | ✅ Match |
| T14 | T13 | T13 → T14 | ✅ Match |
| T15 | T1 | T1 → T15 | ✅ Match |
| T16 | T13, T14, T15 | T13, T14, T15 → T16 | ✅ Match |
| T17 | T12, T16 | T16 → T17 (+T12) | ✅ Match |
| T18 | T17, T2 | T17 → T18 (+T2) | ✅ Match |

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| ---- | --------------------------- | --------------- | --------- | ------ |
| T1 | Config | none | none | ✅ OK |
| T2 | Infra | none | none | ✅ OK |
| T3 | Infra | none | none | ✅ OK |
| T4 | Lógica pura | unit | unit | ✅ OK |
| T5 | Lógica pura | unit | unit | ✅ OK |
| T6 | Lógica pura | unit | unit | ✅ OK |
| T7 | Lógica pura | unit | unit | ✅ OK |
| T8 | Lógica pura | unit | unit | ✅ OK |
| T9 | Embeddings | unit | unit | ✅ OK |
| T10 | Embeddings | unit | unit | ✅ OK |
| T11 | Acesso a dados | integration | integration | ✅ OK |
| T12 | Acesso a dados | integration | integration | ✅ OK |
| T13 | Acesso a dados | integration | integration | ✅ OK |
| T14 | Acesso a dados | integration | integration | ✅ OK |
| T15 | Lógica pura | unit | unit | ✅ OK |
| T16 | Acesso a dados | integration | integration | ✅ OK |
| T17 | CLI | integration | integration | ✅ OK |
| T18 | Execução de dados (sem código novo) | none | none | ✅ OK |

---

## Tools per task (to confirm before Execute)

Premissa: Context7 para toda API de biblioteca, `gh` para CI e GitHub, nenhuma outra skill. Confirmar com o usuário antes da T1.
