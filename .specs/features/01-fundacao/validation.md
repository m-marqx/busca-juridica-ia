# 01-fundacao Validation (T1–T18)

**Date**: 2026-12-21
**Spec**: `.specs/features/01-fundacao/spec.md` (+ `design.md`, `tasks.md`, `.specs/STATE.md` AD-001..AD-009)
**Diff range**: `2ad5ea8..1b68fea` (branch `claude/01-fundacao-impl-7e5f77`, 25 commits; `origin/claude/01-fundacao-impl-7e5f77` = `1b68fea`)
**Verifier**: independent sub-agent (author ≠ verifier), evidence-or-zero
**Iterations**:
- Round 1 at `f865d3e` (T1–T17): ❌ FAIL, with 6 surviving mutants, no CI run at HEAD, and docs gaps.
- Round 2 at `1b68fea`: covers fix iteration 1 (`e0ab708`, `550f9d2`, `32c2265`, `6a87a01`) and T18 (`1b68fea`).

## Verdict: ✅ PASS (T1–T18)

All 35 spec acceptance criteria and all 4 edge cases have `file:line` evidence, and the asserted values match the spec outcome. The real-data parts are confirmed by the T18 load.

The 6 round-1 survivors (A7, B3, B8, B9, V4, H2) are now killed by the new tests. There are 0 surviving valid mutants. One new mutant, B8c, is equivalent under the pinned pgvector 1.0.0; see the Sensor section.

Gates:
- Build gate at `1b68fea`: exit 0, 115 passed, 0 skipped.
- CI run 50929561918 on `1b68fea`: lint and test jobs green, 115 passed.

T18 evidence:
- SQL counts 16.045 / 150 (50/50/50) / 2.250.
- `results/metricas.csv` has 6 rows.
- The Verifier re-ran `avaliar` read-only against the dev DB and got an identical table.

Two orchestrator-owned doc items remain open. They do not count against the verdict:
- the `STATE.md` Handoff
- the `spec.md` Traceability, Success Criteria and Goals checkboxes

---

## Task Completion

| Task | Commit | Status | Notes |
| ---- | ------ | ------ | ----- |
| T1 scaffold | `0ab0d88` | ✅ Done | Every dependency named in Done-when is in `pyproject.toml:6-17`/`:44-48`, and the `integration` marker is at `:34`. Smoke test `tests/unit/test_smoke.py:5` |
| T2 compose + .env.example | `65cf8c7` | ✅ Done | Container `healthy`. `SELECT default_version FROM pg_available_extensions WHERE name='vector'` returns `1.0.0` (≥ 0.8). Server is 16.16. `git check-ignore -v .env` matches `.gitignore:2`, and `.env` is absent from `git status` |
| T3 CI | `15eea4b` (+ `f07d45a`) | ✅ Done | Runs 50880798714 and 50881000981 succeeded. Run 50929561918 at HEAD also succeeded |
| T4 config | `38384d5` | ✅ Done | |
| T5 dados ler/validar + mini-corpus | `b48e492` | ✅ Done | Column mapping at `dados.py:17-34` and `design.md:75-79` |
| T6 download | `1b112df` | ✅ Done | |
| (extra) AD-009 HTML strip | `d524e0e` | ✅ Done | Extra commit for user decision AD-009 |
| T7 fatiamento | `6389e6b` | ✅ Done | |
| T8 modelos | `639adb9` | ✅ Done | |
| T9 embeddings cache | `83f1d57` | ✅ Done | |
| T10 truncamento | `2e08eb4` | ✅ Done | |
| T15 métricas | `f0c20c7` (+ `eedd3cd`) | ✅ Done | |
| T11 schema/db | `e967fff` | ✅ Done | |
| T12 ingestão | `3e11f3b` | ✅ Done | |
| T13 busca lexical | `d03dad8` (+ `e0ab708`) | ✅ Done | B3 is now killed by `test_busca_lexical.py:77-90` |
| T14 busca densa | `1f39074` (+ `e0ab708`) | ✅ Done | B8 and B9 are now killed by `test_busca_densa.py:94-109` and `:112-138` |
| T16 avaliar | `26fdff7` (+ `32c2265`) | ✅ Done | A7 is now killed by `test_avaliar.py:115-127` |
| T17 CLI | `f865d3e` | ✅ Done | |
| (fix) dados tests | `550f9d2` | ✅ Done | H2 is killed by `test_dados.py:169-181` and V4 by `:184-191` |
| (fix) docs | `6a87a01` | ✅ Done | `design.md:76` now agrees with AD-009. New `design.md:167` records the EXPLAIN technique, `:171` the pgvector image and `:172` `POSTGRES_PORT` |
| T18 carga real | `1b68fea` | ✅ Done | See the T18 evidence below |

### Commit hygiene

- Each of T1–T18 has one Conventional Commit, and each subject matches the `Commit:` line in `tasks.md`. For T18, `tasks.md:496` reads `chore(results): first metrics table on full JurisTCU`, the same as the `1b68fea` subject.
- There are 3 extra commits from round 1:
  - `f07d45a docs(tasks): mark T3 ci run green` ticks T3 after the CI run.
  - `d524e0e fix(dados): strip html from enunciado and excerto` implements AD-009.
  - `eedd3cd docs(specs): record ndcg gain check against the JurisTCU article`.
- Fix iteration 1 added 4 commits, one per gap group: `e0ab708`, `550f9d2`, `32c2265` and `6a87a01`. Each subject is a Conventional Commit.
- Fix iteration 1 is test-only for code: `git diff --numstat f865d3e..1b68fea -- src sql` is empty.
- Test integrity across the full range:
  - Every test change from round 2 is an addition: `test_avaliar.py` +15/-0, `test_busca_densa.py` +52/-0, `test_busca_lexical.py` +17/-0, `test_dados.py` +25/-0.
  - The only line removed from any test file in the whole range is one import moved in `3e11f3b`.
  - No assertion was weakened. No test was deleted or skipped.
- `tasks.md` boxes are ticked for T1–T18, and each ticked item has evidence in the table below.
- `results/metricas.csv`, `results/truncamento_e5-base.csv` and `results/avisos.txt` are committed in `1b68fea`. The committed `metricas.csv` blob uses LF line endings: `git cat-file -p HEAD:results/metricas.csv` contains no `\r`.

### Done-when evidence (T1–T18)

| Task | Done-when item | Evidence (`file:line` — assertion, or Verifier command) | Result |
| ---- | -------------- | -------------------------------------------------------- | ------ |
| T1 | `uv sync` installs the pinned deps; `integration` marker; gate quick; 1 test | `pyproject.toml:6-17`, `:45-48`, `:34`; `uv.lock` committed; Quick gate exit 0 (round 1); `test_smoke.py:5` — `projeto_b.__name__ == "projeto_b"` | ✅ |
| T2 | `healthy`; `vector` default_version ≥ 0.8; `.env` not in `git status`; build gate | `docker compose ps` healthy; `default_version` → `1.0.0`; installed `extversion` → `1.0.0`; `git check-ignore -v .env` → `.gitignore:2`; Build gate exit 0 | ✅ |
| T3 | Workflow green on push of the branch; build gate | `gh run list`: 50880798714 (`15eea4b`), 50881000981 (`f07d45a`) and 50929561918 (`1b68fea`) all `success`; Build gate exit 0 | ✅ |
| T4 | Exact message "DATABASE_URL não definida"; returns the value; ≥ 3 tests | `test_config.py:12` — `str(erro.value) == "DATABASE_URL não definida"`; `:18` — `config.database_url() == url`; 3 tests | ✅ |
| T5 | Real column mapping in `dados.py` and design; `DadosInvalidos` for missing documento_id, consulta_id, nota 4, with count and ≤ 20 examples; mini-corpus passes; ≥ 6 tests | `dados.py:17-34`, `design.md:75-79`; `test_dados.py:98-99`, `:110-111`, `:123-124`, `:136-139`, `:184-191`; `:87` — `validar(ler(MINI)) is None`; 12 tests | ✅ |
| T6 | Present files: mock not called; mid-download failure leaves no final file nor `.part`; ≥ 3 tests | `test_dados_baixar.py:30-43`; `:70-72` — `not (tmp_path / "query.csv").exists()`, `not (... "query.csv.part").exists()`; 4 tests | ✅ |
| T7 | 0 / 220 / 221 / 400 words; text, ids from 0, deterministic; ≥ 6 tests | `test_fatiamento.py:22-24`, `:30-31`, `:45`, `:51`; `:57-60`; `:72`; 11 tests | ✅ |
| T8 | `tabela("e5-base") == "emb_e5_base"`; unknown slug or chars outside `[a-z0-9-]` → `KeyError`; ≥ 3 tests | `test_modelos.py:10`; `:14-17`; `:20-28`; 9 tests | ✅ |
| T9 | 2nd run encodes 0, changed text encodes 1; prefixes; norm 1 ± 1e-3; identity in parquet, divergent/missing → error before encoding without DB; `--regenerar` without old rows; atomic write keeps the old file; ≥ 5 tests | `test_embeddings.py:119-124`, `:136`; `:180`; `:200-202`; `:211`, `:261-273`; `:276-291`; `:299-316`; 19 tests | ✅ |
| T10 | Limit 5, chunks of 3 and 8 tokens → 2, 1, 50.0 %, 8; `gerar` writes and updates the report without re-encoding; ≥ 2 tests | `test_truncamento.py:33-41`; `:53-65`; 2 tests | ✅ |
| T11 | `criar_esquema` twice; `pt_unaccent` accent equality; `criar_tabela_emb(slug, 768)` creates table and HNSW `vector_cosine_ops`; ≥ 4 tests | `test_db.py:11-18`; `:39`; `:58-60`; 5 tests | ✅ |
| T12 | Mini counts; 2nd run keeps them; tampered qrel writes nothing and the exception has the count; shortened/removed doc leave no orphans; changed text invalidates every model table; vector-write failure rolls back, no external calls in the transaction; ≥ 3 tests | `test_ingestao.py:95-101`; `:128-136`; `:145-149`; `:198-212`; `:239-246`; `:262-280`, `:303-307`; 11 tests | ✅ |
| T13 | OR; accent; stopwords → `[]`, empty → `[]`; hyphenated term found; tie by id; ≥ 6 tests | `test_busca_lexical.py:25`; `:34`; `:39`, `:49`; `:52-57`; `:64-65`; `ts_rank_cd` score `:90`; 11 tests | ✅ |
| T14 | Multi-chunk doc once with the best score; at most `k`, EXPLAIN shows HNSW; empty → `[]` without the encoder; ≥ 4 tests | `test_busca_densa.py:25-29`; `:47-50`; `:69-70`; HNSW settings `:98-99`, `:107-109`; `n_trechos > ef_search` `:137-138`; 9 tests | ✅ |
| T15 | Known case within 1e-6; unjudged irrelevant, nota 0 not relevant; R@10 exclusion; nDCG gain checked and recorded; `[A, B]` tie → 100.0, scores untouched; ≥ 5 tests | `test_metricas.py:38-40`; `:43-57`; `:64-67`; `design.md:187`, `spec.md:39`; `:112-114`; 6 tests | ✅ |
| T16 | 6 rows with the spec columns, 1 decimal; uses `busca.*`; tie reaches the evaluator unchanged; ≥ 2 tests | `test_avaliar.py:29-42`, `:89`; `:111-112`; `:78-89`; NaN cell `:124`; 4 tests | ✅ |
| T17 | The 3 commands exit 0 on the mini-corpus; `embeddar` without `DATABASE_URL`; incompatible cache rejected and `--regenerar` rebuilds; data error → exit ≠ 0; `ingerir` without `DATABASE_URL` → exit ≠ 0 with message; ≥ 4 tests | `test_cli.py:24`, `:38`, `:44` — `main([...]) == 0`; `:56-57`; `:71-84`; `:94-97`; `:105-108`; 8 tests | ✅ |
| T18 | Counts 16.045 / 150 / 2.250 checked by SQL and recorded in the commit message | The Verifier ran read-only SQL (`BEGIN READ ONLY`) on `projeto_b`, port 5433: `documento` 16045, `consulta` 150 (G1/G2/G3 = 50/50/50), `qrel` 2250, `trecho` 64855, `emb_e5_base` 64855. It found 0 orphan vectors and 0 trechos without a vector. The `1b68fea` body records the same counts | ✅ |
| T18 | `results/metricas.csv` with 6 rows; G1 lexical nDCG@10 annotated against the article's BM25 (27,5) | `results/metricas.csv` has a header and 6 rows (2 modes × G1/G2/G3) with `n_consultas` 50 each. The G1 lexical nDCG@10 is `8.4`. The `1b68fea` body says "nDCG@10 do G1 lexical: 8,4, contra 27,5 do BM25 no artigo". The Verifier re-ran `avaliacao.avaliar()` against the dev DB with `RESULTS_DIR` set to the scratchpad, and the output lines were identical to the committed file. `avisos.txt` came out 0 bytes, also identical | ✅ |
| T18 | CPU embedding time recorded (for the README) | The `1b68fea` body records 64.832 distinct texts in 13.517 s (4,8 texts/s, 24 threads, batch 32, shared CPU). The T18 log `pre_embed.log` agrees: `FIM linhas=64855 geracao_s=13517`, after starting with "64832 textos a codificar" | ✅ |
| T18 | Gate check passes: build | Build gate at `1b68fea` exit 0 (below) | ✅ |

**T18 extra checks by the Verifier on the real load (read-only):**
- Truncation: the Verifier recomputed it with `embeddings.relatorio_truncamento("e5-base", trechos)` from the DB trechos. The result was 3007 of 64855 (4.6 %), max 1217 tokens, limit 512. That is byte-identical to `results/truncamento_e5-base.csv`.
- Dense plan on the real corpus: `EXPLAIN` of the inner subquery uses `Index Scan using emb_e5_base_hnsw`. With `ef_search=100` and `iterative_scan='strict_order'` set in the same transaction, `LIMIT 300` returns **300** rows. With `iterative_scan='off'` it returns **100**. This closes the T14 note at `design.md:167` ("o plano no corpus real é conferido na T18"). The T18 `checks.log` shows the same plan for the full `busca_densa.sql`: plain `EXPLAIN` uses `emb_e5_base_hnsw` (line 13).
- Indexes present: `documento_tsv_gin`, `emb_e5_base_hnsw`, plus both primary keys.
- T18 run logs: `ingerir` exit 0 in 77 s with a warm cache (0 texts encoded) and the message "carga publicada"; `avaliar` exit 0 in 41 s, with 150 queries per mode.

---

## Gate Check (run by the Verifier on the real tree, read-only)

Environment: `DATABASE_URL=postgresql+psycopg://projeto_b:projeto_b@localhost:5433/projeto_b`. Container `01-fundacao-impl-7e5f77-db-1` runs `pgvector/pgvector:1.0.0-pg16-trixie`, is healthy, and publishes host port 5433 via `.env` `POSTGRES_PORT=5433`.

| Gate | Command (tasks.md) | Commit | Exit | Result |
| ---- | ------------------ | ------ | ---- | ------ |
| Build | `uv run ruff check . && uv run ruff format --check . && docker compose up -d db && uv run pytest -q && docker compose config -q` | `1b68fea` | 0 | ruff: all checks passed; 29 files already formatted; **115 passed**, 0 failed, 0 skipped; compose config valid |
| Full | `docker compose up -d db && uv run ruff check . && uv run pytest -q` | `f865d3e` (round 1) | 0 | 109 passed. At `1b68fea` the Build gate is a superset of Full |
| Quick | `uv run ruff check . && uv run pytest -m "not integration" -q` | `f865d3e` (round 1) | 0 | 65 passed, 44 deselected. At `1b68fea` the unit tests ran inside Build |
| CI | `.github/workflows/ci.yml` (push) | `1b68fea` | success | Run 50929561918: job `lint` (`ruff check .`, `ruff format --check .`) success; job `test` (`uv run pytest -q` against the pgvector service) success, `115 passed in 8.63s` |

Test counts:
- Before the feature (`2ad5ea8`) there were 0 tests. There are now 115: 67 unit and 48 integration. Delta: +115. There are no skips.
- Unit tests per file: config 3, dados 12, dados_baixar 4, embeddings 19, fatiamento 11, metricas 6, modelos 9, smoke 1, truncamento 2.
- Integration tests per file: avaliar 4, busca_densa 9, busca_lexical 11, cli 8, db 5, ingestao 11.
- Each count meets the "Test count ≥ N" in its task's Done-when.

---

## Spec-Anchored Acceptance Criteria

### P1 Ingestão reproduzível (RF01)

| # | Spec-defined outcome | `file:line` — assertion | Result |
| - | -------------------- | ----------------------- | ------ |
| 1 | Download from the pinned revision into `data/raw/`, then load 16.045 / 150 (50 per grupo) / 2.250 | Pinned revision: `test_dados_baixar.py:60` — `(c["repo_id"], c["repo_type"], c["revision"]) == (DATASET, "dataset", REVISAO)`; `:54`. Load on the mini-corpus: `test_ingestao.py:95-101` — `contagens == {"documento": 30, "consulta": 6, "qrel": 21, "trecho": 33, "emb_e5_base": 33}`; `:102-105`. Real load: the Verifier's SQL found 16045 / 150 (50/50/50) / 2250 | ✅ |
| 2 | Existing files in `data/raw/` are used and not downloaded again | `test_dados_baixar.py:30-43` — the download stub raises; `read_text(...) == f"local {nome}"`. Ingestion fixture forbids network: `tests/integration/conftest.py:99-102` | ✅ |
| 3 | Missing documento_id/consulta_id: abort before writing, exit ≠ 0, missing count, ≤ 20 examples | `test_dados.py:98-99` — `"2 documento_id" in msg`, examples `["99901", "99902"]`; `:110-111` (consulta_id); `:136-138` — `"25 documento_id"`, 20 examples. Distinct-ID count (`design.md:79`): `:191` — `str(erro.value) == "1 documento_id de qrel.csv ausentes em doc.csv; exemplos: 99901"` for one ID in 2 rows. Nothing written: `test_ingestao.py:145-148`, `:155-162`. Exit code: `test_cli.py:94-97` | ✅ The consulta_id path is asserted at unit level and shares the `validar` → `DadosInvalidos` → exit 1 path |
| 4 | Nota outside 0–3: same rule as #3 | `test_dados.py:114-124` — notas 4 and -1: `"1 nota" in msg`, `_exemplos(msg) == [f"1/10002={nota}"]` | ✅ |
| 5 | Two runs keep the counts (no duplicates) | `test_ingestao.py:128-136` — counts equal, `depois == antes`, `codificador.textos == []` | ✅ |
| 6 | Sync chunks: remove absent IDs, invalidate vectors of changed text, remove vectors of excluded chunks in every emb table | `test_ingestao.py:198-205`, `:207-210`, `:239`, `:241-246` | ✅ Removal of excluded-chunk vectors is asserted directly on `emb_e5_base`. Other tables rely on the FK `ON DELETE CASCADE` (`db.py:39`); mutant S5 was killed |
| 7 | Any write failure rolls back the whole load. Download, validation and vectors finish before the transaction | `test_ingestao.py:262-280` — inside the transaction `tuple(visto) == (NOVO_ENUNCIADO, 0, 1)`, then `_estado(db) == antes`; `:303-307` — no external event after the transaction starts | ✅ |

### P1 Fatiamento (RF02)

| # | Spec-defined outcome | `file:line` — assertion | Result |
| - | -------------------- | ----------------------- | ------ |
| 1 | Windows of 220 words with step 180, in order; the last window ends on the last word | `test_fatiamento.py:45` — `janelas(p) == [p[0:220], p[180:221]]`; `:51`; `:81-85` | ✅ |
| 2 | N ≤ 220 gives exactly 1 window | `:30` (220) and `:39` (5) — `janelas(p) == [p]` | ✅ |
| 3 | Empty or null excerto gives 1 chunk with the enunciado | `:20-24` — `[Trecho("10:0", "10", 0, ENUNCIADO, 0)]` for `None`, `""` and whitespace | ✅ (n_palavras = 0: documented decision, `design.md:89`) |
| 4 | Text `ENUNCIADO + "\n\n" + janela`; id `"<doc>:<ordem>"` from 0; `n_palavras` of the window | `:57-60`, `:66` | ✅ |
| 5 | Same ids and texts on 2 runs | `:72` — `fatiar(...) == fatiar(...)` | ✅ |
| 6 | `results/truncamento_<slug>.csv` with total, above limit, percent, max tokens | `test_truncamento.py:33-41`, `:56`, `:65`. Real file: `e5-base,64855,3007,4.6,1217,512`, recomputed identically by the Verifier | ✅ |

### P1 Embeddings (RF03, e5-base)

| # | Spec-defined outcome | `file:line` — assertion | Result |
| - | -------------------- | ----------------------- | ------ |
| 1 | `data/cache/emb/e5-base.parquet` holds `trecho_id`, `sha1`, vector with norm 1 ± 1e-3, one row per chunk. Metadata holds format version, model, revision, dim, parameters | `test_cli.py:39`; `test_embeddings.py:113-117`, `:169-170`, `:200-202`, `:211` (identity fields at `:19-30`) | ✅ |
| 2 | Prefixes `passage: ` and `query: ` | `test_embeddings.py:180` — `cod.chamadas == [["passage: " + ...], ["query: dispensa de licitação"]]` | ✅ |
| 3 | Compatible identity and same sha1: no recompute. Same text alone does not authorize reuse | `:119-124`; `:151-158`; `:240-273` | ✅ |
| 4 | Changed text: recompute only that vector | `:136` — `cod.textos == ["passage: " + novo.texto]`; `:140-142` | ✅ |
| 5 | `embeddar` without `DATABASE_URL` | `test_cli.py:54-57`; `test_embeddings.py:262` | ✅ |
| 6 | `ingerir` loads `emb_e5_base` from the cache and computes what is missing | `test_ingestao.py:106-113`, `:246`, `:329-345`. Real: `ingerir.log` "64855 trechos, 0 textos a codificar" then "64855 vetores em emb_e5_base" | ✅ |
| 7 | Missing metadata or divergent identity fails before reuse, even without a DB. Message names `embeddar --modelo <slug> --regenerar`, and the flag starts a clean cache | `test_embeddings.py:240-273` (7 cases), `:276-291`; `test_ingestao.py:310-326`; `test_cli.py:71-84` | ✅ |

### P1 Índices e buscas (RF05, RF06, RF07)

| # | Spec-defined outcome | `file:line` — assertion | Result |
| - | -------------------- | ----------------------- | ------ |
| 1 | GIN on `documento.tsv` (`pt_unaccent`); HNSW `vector_cosine_ops` on `emb_<slug>.vetor` | `test_db.py:39-40`; `:58-60`; `test_ingestao.py:118`. Real DB: `documento_tsv_gin`, `emb_e5_base_hnsw` | ✅ |
| 2 | "licitação dispensa": OR, sorted by `ts_rank_cd` desc; a doc with only "dispensa" appears | `test_busca_lexical.py:25` — `_ids(res) == LICITACAO_DISPENSA` (contains 10004); `:27`; `:90` — `{r.documento_id: r.score for r in res} == pytest.approx(esperado, abs=1e-6)`, where `esperado` is `ts_rank_cd(tsv, to_tsquery('pt_unaccent', 'licitação \| dispensa'))` computed in SQL. Ordering by score desc: `:73` | ✅ |
| 3 | "licitacao" returns the same as "licitação" | `test_busca_lexical.py:34` — `_buscar(db, "licitacao") == com_acento` | ✅ |
| 4 | Only stopwords or punctuation gives `[]` without error | `:37-39` | ✅ |
| 5 | Dense: `n_trechos` nearest by HNSW, max per doc, top `k`, no repeats | `test_busca_densa.py:25-29`; `:47-50` — `len(res) == 3`, `"emb_e5_base_hnsw" in plano`; `:56`. `n_trechos > ef_search` through HNSW: `:112-138` sets `EF_SEARCH=5`, `enable_seqscan=off` and `n_trechos=20`, then asserts the exact documents and max scores of the 20 nearest trechos, computed outside the DB (`:137-138`). Settings: `:98-99` — `hnsw.ef_search == "100"`, `hnsw.iterative_scan == "strict_order"`, and they are reset after rollback (`:107-109`). Real corpus: `LIMIT 300` returns 300 | ✅ |
| 6 | Ties broken by `documento_id` ascending | Lexical `test_busca_lexical.py:64-65`; dense `test_busca_densa.py:77-79` | ✅ |

### P1 Primeira tabela de métricas (RF09)

| # | Spec-defined outcome | `file:line` — assertion | Result |
| - | -------------------- | ----------------------- | ------ |
| 1 | `avaliar` runs the 150 queries, lexical and densa, k = 10, through the shared search functions | `test_avaliar.py:111-112`. Real: `avaliar.log` reads "lexical - (150 consultas)" and "densa e5-base (150 consultas)"; `n_consultas` is 50 in each of the 6 rows | ✅ |
| 2 | `results/metricas.csv`: one row per (modo, modelo, grupo); columns `modo, modelo, grupo, n_consultas, P@10, R@10, MRR@10, nDCG@10`; × 100 with 1 decimal; lexical `modelo = "-"` | `test_avaliar.py:29-39`; `:89` — exact row; `:124` — the NaN mean is an empty cell, `"lexical,-,G3,2,0.0,,0.0,0.0"`; `:125-127` — every other value matches `\d+\.\d`; `test_cli.py:47-51`. Real file: header plus 6 rows, every value with 1 decimal | ✅ |
| 3 | Unjudged doc counts as irrelevant; relevant means nota > 0 | `test_metricas.py:43-57` | ✅ |
| 4 | R@10 = retrieved relevants ÷ judged relevants. A query with none is left out of R@10 and listed in `avisos.txt` | `test_metricas.py:64-67`; `test_avaliar.py:65` — `_avisos() == ["102\tG3"]`. Real: `avisos.txt` is empty because every one of the 150 queries has a relevant judgment | ✅ |
| 5 | Known case matches within 1e-6 | `test_metricas.py:38-40`. In round 1 the Verifier recomputed the case independently with stdlib only, without `ir_measures`: 6.0 / 25.0 / 16.666667 / 11.72688 (linear gain) | ✅ |
| 6 | Ties keep the order from `busca.*`; the evaluation score is `-posicao`; the published score is unchanged | `test_metricas.py:105-114`; `test_avaliar.py:78-89` | ✅ |

### P1 Qualidade e banco local (RNF04, RNF05)

| # | Spec-defined outcome | Evidence | Result |
| - | -------------------- | -------- | ------ |
| 1 | `docker compose up -d db`: PG 16 with pgvector, healthcheck, port 5432, persistent volume | `docker-compose.yml:4`, `:9-10` (`${POSTGRES_PORT:-5432}:5432`, default 5432, recorded at `design.md:172`), `:12`, `:13-17`, `:19-20`. PG 16.16, pgvector 1.0.0 (`design.md:171`). `docker compose config -q` exit 0 | ✅ |
| 2 | On push/PR, CI runs `ruff check`, `ruff format --check`, unit and integration tests against PG + pgvector | `.github/workflows/ci.yml:3-5`, `:17-18`, `:20-45`. Run 50929561918 on `1b68fea`: `lint` and `test` green, `115 passed` | ✅ |
| 3 | `.env.example` lists every variable; no `.env` is versioned | `.env.example` lists `POSTGRES_USER/PASSWORD/DB/PORT` and `DATABASE_URL`, which are every variable read (`config.py:11`, `docker-compose.yml:6-10`). `git ls-files` contains only `.env.example`; `.gitignore:2-4` | ✅ |

**Status**: 35/35 ACs and 4/4 edge cases have evidence and match the spec outcome.

---

## Edge Cases

- [x] No `DATABASE_URL` when a command needs the DB: exit ≠ 0 with "DATABASE_URL não definida".
  - `test_config.py:12`.
  - `test_cli.py:105-108`: `main(["ingerir"]) == 1`, the stderr is exact, nothing is encoded and no cache is written.
  - The check runs before download and encoding (`__main__.py:45-54`); mutant C2 was killed.
- [x] Missing `vector`/`unaccent` extensions are created by the schema: `sql/schema.sql:2-3`; `test_db.py:21-25`; mutant S1 was killed.
- [x] Empty dense query returns `[]` without calling the model: `test_busca_densa.py:65-70`. The lexical equivalent is `test_busca_lexical.py:47-49`.
- [x] An interrupted download leaves no usable partial file: `test_dados_baixar.py:70-72`, `:85-87`.

---

## Discrimination Sensor

**Method**: the sensor uses a throwaway `git worktree add --detach`, each with its own `uv sync --locked`. Round 1 ran on `f865d3e` and round 2 on `1b68fea`. Each mutation is an exact single-match replacement; zero matches would abort. Integration mutants ran one at a time on `projeto_b_test`, port 5433. The file was restored after each run and `git diff --quiet` was confirmed. Both throwaway trees were removed afterwards (`git worktree remove --force` + `prune`).

**Round 2 (`1b68fea`)**: the unmutated baseline in the throwaway tree gave 115 passed.
- Re-run: the 6 round-1 survivors, 3 spot-checks of earlier kills (I4b, E2, F1), B8 against the behavioural test alone, and one new mutant (B8c).
- Carry-over: the other 52 round-1 kills stand without re-running. The basis is that `git diff f865d3e..1b68fea -- src sql` is empty and every test change in the range is an addition.

**Sensor depth**: P0 expanded tier.
- Injected: 63 (62 from round 1 plus B8c). Excluded: I4 (invalid) and B8c (equivalent under the pinned image). Valid: 61.
- Valid mutants per critical path:

| Path | Mutants |
| ---- | ------- |
| Metrics conversion and averaging | 6 (A1–A6) |
| Metrics output files | 4 (A7–A10) |
| Ingestion sync, rollback and invalidation | 9 (I1–I3, I4b, I5–I8, S5) |
| Cache identity and reuse | 8 (E1–E8) |
| Chunk windows | 5 (F1–F5) |
| Lexical OR, ranking and tie-break | 4 (B1–B4) |
| Dense aggregation, HNSW settings and tie-break | 6 (B5–B10) |
| Qrel validation | 4 (V1–V4) |
| HTML stripping | 5 (H1–H5) |
| Download | 3 |
| CLI and config | 3 |
| Schema | 4 |

| ID | File | Mutation | Result | Killing test |
| -- | ---- | -------- | ------ | ------------ |
| A1 | `src/projeto_b/avaliacao.py:36` | eval score `-float(i)` → `float(r.score)` | ✅ Killed | `test_metricas.py::test_empate_mantem_a_ordem_da_busca_sem_alterar_os_scores[1-2]` |
| A2 | `avaliacao.py:50` | no R@10 exclusion | ✅ Killed | `test_metricas.py::test_caso_conhecido_bate_com_o_calculo_a_mao` |
| A3 | `avaliacao.py:50` | exclusion applied to every measure | ✅ Killed | `test_caso_conhecido_bate_com_o_calculo_a_mao` |
| A4 | `avaliacao.py:52` | average only over queries returned by ir_measures | ✅ Killed | `test_consulta_sem_relevante_julgado_fica_fora_da_media_de_r10` |
| A5 | `avaliacao.py:15` | `P(rel=1)` → `P(rel=2)` | ✅ Killed | `test_caso_conhecido_bate_com_o_calculo_a_mao` |
| A6 | `avaliacao.py:24` | `sem_relevantes` uses `nota >= 0` | ✅ Killed | `test_caso_conhecido_bate_com_o_calculo_a_mao` |
| A7 | `avaliacao.py:95` | `to_csv(..., na_rep="NaN")` | ✅ Killed (round 2; survived round 1) | `test_avaliar.py::test_media_nan_vira_celula_vazia_no_csv` |
| A8 | `avaliacao.py:87` | `round(v, 1)` → `round(v, 2)` | ✅ Killed | `test_avaliar.py::test_tabela_por_modo_e_grupo_igual_as_metricas_da_busca` |
| A9 | `avaliacao.py:98` | avisos line without grupo | ✅ Killed | `test_tabela_por_modo_e_grupo_igual_as_metricas_da_busca` |
| A10 | `avaliacao.py:78` | lexical evaluated with `k=20` | ✅ Killed | `test_avaliar.py::test_usa_as_funcoes_de_busca_com_k_10` |
| I1 | `src/projeto_b/ingestao.py:29` | stale-trecho DELETE removed | ✅ Killed | `test_ingestao.py::test_documento_e_consulta_alterados_ou_removidos_nao_deixam_orfaos` |
| I2 | `ingestao.py:149` | no vector invalidation for changed text | ✅ Killed | `test_ingestao.py::test_texto_alterado_invalida_vetores_em_todas_as_tabelas` |
| I3 | `ingestao.py:146` | invalidation only in `emb_e5_base` | ✅ Killed | `test_texto_alterado_invalida_vetores_em_todas_as_tabelas` |
| I4 | `ingestao.py:91` | `conn.commit()` after sync | ⚪ Invalid | SQLAlchemy API misuse (`InvalidRequestError`), not a behaviour fault. Replaced by I4b |
| I4b | `ingestao.py:92-93` | vectors published in a second transaction | ✅ Killed (round 1; spot-checked in round 2) | `test_ingestao.py::test_falha_na_escrita_dos_vetores_reverte_a_carga` |
| I5 | `ingestao.py:43` | changed documento rows not updated (`IS NOT DISTINCT FROM`) | ✅ Killed | `test_documento_e_consulta_alterados_ou_removidos_nao_deixam_orfaos` |
| I6 | `ingestao.py:168` | existing vector never updated (`WHERE false`) | ✅ Killed | `test_ingestao.py::test_banco_espelha_o_cache_validado` |
| I7 | `ingestao.py:67` | `dados.validar` skipped | ✅ Killed | `test_ingestao.py::test_qrel_adulterado_apos_carga_valida_nao_grava_nada` |
| I8 | `ingestao.py:27` | obsolete qrels kept | ✅ Killed | `test_documento_e_consulta_alterados_ou_removidos_nao_deixam_orfaos` |
| S5 | `src/projeto_b/db.py:39` | emb FK without `ON DELETE CASCADE` | ✅ Killed | `test_documento_e_consulta_alterados_ou_removidos_nao_deixam_orfaos` |
| E1 | `src/projeto_b/embeddings.py:96` | identity check only on `modelo_id` | ✅ Killed | `test_cache_incompativel_falha_sem_banco_antes_de_codificar[outra-revisao]` |
| E2 | `embeddings.py:142` | `regenerar` ignored | ✅ Killed (round 1; spot-checked in round 2) | `test_embeddings.py::test_regenerar_cria_cache_com_identidade_nova_sem_linhas_antigas` |
| E3 | `embeddings.py:141` | cache key = trecho id, not text sha1 | ✅ Killed | `test_primeira_execucao_codifica_tudo_e_a_segunda_nao_codifica_nada` |
| E4 | `embeddings.py:102` | dimension check removed | ✅ Killed | `test_cache_incompativel_falha_sem_banco_antes_de_codificar[vetores-de-outra-dimensao]` |
| E5 | `embeddings.py:154` | `normalize_embeddings=False` | ✅ Killed | `test_primeira_execucao_codifica_tudo_e_a_segunda_nao_codifica_nada` |
| E6 | `embeddings.py:142` | `regenerar` reuses the old rows | ✅ Killed | `test_regenerar_cria_cache_com_identidade_nova_sem_linhas_antigas` |
| E7 | `embeddings.py:143` | truncation report only when no cache exists | ✅ Killed | `test_truncamento.py::test_gerar_grava_relatorio_e_atualiza_quando_os_trechos_mudam_sem_recodificar` |
| E8 | `embeddings.py:152` | `passage: ` prefix dropped | ✅ Killed | `test_primeira_execucao_codifica_tudo_e_a_segunda_nao_codifica_nada` |
| F1 | `src/projeto_b/fatiamento.py:14` | range end `len` instead of `len - 40` | ✅ Killed (round 1; spot-checked in round 2) | `test_fatiamento.py::test_excerto_de_220_palavras_gera_uma_janela` |
| F2 | `fatiamento.py:14` | step 181 | ✅ Killed | `test_excerto_de_221_palavras_gera_janelas_0_220_e_180_221` |
| F3 | `fatiamento.py:25` | ordem starts at 1 | ✅ Killed | `test_excerto_de_220_palavras_gera_uma_janela` |
| F4 | `fatiamento.py:24` | separator `"\n"` | ✅ Killed | `test_excerto_de_220_palavras_gera_uma_janela` |
| F5 | `fatiamento.py:22` | empty excerto gives `[]` | ✅ Killed | `test_excerto_vazio_ou_nulo_gera_um_trecho_so_com_enunciado[None]` |
| B1 | `sql/busca_lexical.sql:2` | `'&' → '&'` (AND) | ✅ Killed | `test_busca_lexical.py::test_termos_combinados_com_ou` |
| B2 | `busca_lexical.sql:6` | tie-break `d.id DESC` | ✅ Killed | `test_termos_combinados_com_ou` |
| B3 | `busca_lexical.sql:3` | `ts_rank_cd` → `ts_rank` | ✅ Killed (round 2; survived round 1) | `test_busca_lexical.py::test_score_e_ts_rank_cd_da_consulta_com_ou` |
| B4 | `busca_lexical.sql:2` | query parsed with `portuguese` (no unaccent) | ✅ Killed | `test_termos_combinados_com_ou` |
| B5 | `sql/busca_densa.sql:14` | `max` → `min` | ✅ Killed | `test_busca_densa.py::test_documento_com_varios_trechos_aparece_uma_vez_com_o_melhor` |
| B6 | `busca_densa.sql:17` | tie-break `documento_id DESC` | ✅ Killed | `test_busca_densa.py::test_empate_desempatado_por_documento_id` |
| B7 | `busca_densa.sql:12` | `LIMIT :n_trechos + 1000` | ✅ Killed | `test_busca_densa.py::test_so_os_n_trechos_mais_proximos_entram_na_agregacao` |
| B8 | `busca_densa.sql:5` | `hnsw.iterative_scan` `strict_order` → `off` | ✅ Killed (round 2; survived round 1) | `test_busca_densa.py::test_ajustes_do_hnsw_valem_so_na_transacao_da_busca`. Also killed by the behavioural test alone: `test_n_trechos_maior_que_ef_search_agrega_os_n_trechos_exatos` (run "B8b") |
| B8c | `busca_densa.sql:4-5` | `set_config('hnsw.iterative_scan', ...)` removed | ⚪ Equivalent under the pinned image | See below. 9 passed |
| B9 | `src/projeto_b/busca.py:12` | `EF_SEARCH = 100` → `1` | ✅ Killed (round 2; survived round 1) | `test_busca_densa.py::test_ajustes_do_hnsw_valem_so_na_transacao_da_busca` |
| B10 | `busca.py:33-34` | empty-query guard removed (densa) | ✅ Killed | `test_consulta_vazia_retorna_vazio_sem_codificar_nem_consultar[]` |
| V1 | `src/projeto_b/dados.py:122` | `between(0, 4)` | ✅ Killed | `test_dados.py::test_nota_fora_de_0_a_3_levanta[4]` |
| V2 | `dados.py:110` | 21 examples | ✅ Killed | `test_mais_de_20_ids_faltantes_mostra_contagem_total_e_20_exemplos` |
| V3 | `dados.py:119` | missing consulta_id not detected | ✅ Killed | `test_consulta_id_faltante_levanta_com_contagem` |
| V4 | `dados.py:116` | count qrel rows, not distinct IDs | ✅ Killed (round 2; survived round 1) | `test_dados.py::test_mesmo_documento_id_faltante_em_duas_linhas_conta_uma_vez` |
| H1 | `dados.py:87` | tag replaced by `""`, not a space | ✅ Killed | `test_dados.py::test_ler_remove_html_de_enunciado_e_excerto` |
| H2 | `dados.py:87` | `html.unescape` before tag strip | ✅ Killed (round 2; survived round 1) | `test_dados.py::test_url_escapada_vira_texto_literal_e_nao_some_como_tag` |
| H3 | `dados.py:94` | enunciado not stripped | ✅ Killed | `test_ler_remove_html_de_enunciado_e_excerto` |
| H4 | `dados.py:87` | whitespace not normalized | ✅ Killed | `test_ler_remove_html_de_enunciado_e_excerto` |
| H5 | `dados.py:87` | entities not decoded | ✅ Killed | `test_ler_remove_html_de_enunciado_e_excerto` |
| D1 | `dados.py:44` | existing files downloaded again | ✅ Killed | `test_dados_baixar.py::test_arquivos_existentes_nao_sao_baixados` |
| D2 | `dados.py:49` | `revision="main"` | ✅ Killed | `test_diretorio_vazio_baixa_os_tres_na_revisao_fixada` |
| D3 | `dados.py:53` | `.part` not removed | ✅ Killed | `test_diretorio_vazio_baixa_os_tres_na_revisao_fixada` |
| C1 | `src/projeto_b/__main__.py:57-58` | data or cache error exits 0 | ✅ Killed | `test_cli.py::test_cache_incompativel_rejeitado_e_regenerar_reconstroi` |
| C2 | `__main__.py:47-48` | `DATABASE_URL` not checked before download/encode | ✅ Killed | `test_cli.py::test_ingerir_sem_database_url` |
| K1 | `src/projeto_b/config.py:13` | different message | ✅ Killed | `test_config.py::test_database_url_ausente_levanta_erro_com_mensagem_exata` |
| S1 | `sql/schema.sql:3` | `CREATE EXTENSION unaccent` removed | ✅ Killed by setup error | session fixture: `text search dictionary "unaccent" does not exist`. This error is a direct consequence of the mutation, not an import error |
| S2 | `db.py:44` | HNSW `vector_l2_ops` | ✅ Killed | `test_db.py::test_criar_tabela_emb_cria_tabela_e_hnsw_cosseno` |
| S3 | `schema.sql:9` | `pt_unaccent` without `unaccent` | ✅ Killed | `test_db.py::test_pt_unaccent_ignora_acento` |
| S4 | `schema.sql:25` | GIN index removed | ✅ Killed | `test_pt_unaccent_ignora_acento` |

**Result**: 63 injected. I4 is invalid and B8c is equivalent, leaving 61 valid mutants. All 61 were killed: 60 by an assertion, and S1 by a setup error the mutation caused directly. 0 survived.

**B8c equivalence proof**:
- On the pinned server (`pgvector/pgvector:1.0.0-pg16-trixie`, the same image in Compose and CI), `pg_settings` shows `hnsw.iterative_scan` with `boot_val = strict_order`, `reset_val = strict_order` and `source = default`. So with the `set_config` removed, the search runs exactly as before. The settings test reads `strict_order` and the behavioural test sees all `n_trechos`.
- The mutant only changes behaviour on a pgvector version whose default is `off`, such as 0.8.x. There, B8b shows the behavioural test would kill it, because the inner `LIMIT` would be capped at `ef_search`.
- `design.md:171` records why the explicit setting stays: "para não depender do padrão da versão". The hardening note H-1 below covers this. It does not block the verdict.

**Round-1 survivors, now killed** (for the record): A7, B3, B8, B9, V4 and H2 were each non-equivalent. The round-1 proofs were:
- B8: 5 vs 20 rows with `ef_search=5`.
- B3: `ts_rank` 0.0304 vs `ts_rank_cd` 0.1.
- H2: the escaped URL vanished.
- V4: a count of 2 vs 1.
- A7: `NaN` vs an empty cell.

Fix iteration 1 added one discriminating assertion for each, and each now fails under its mutant.

---

## Spec-Precision Gaps and Documented Decisions

| Item | Where it is documented | Implementation | Test | Status |
| ---- | ---------------------- | -------------- | ---- | ------ |
| `n_palavras = 0` for a chunk that is only the enunciado | `design.md:89` | `fatiamento.py:22` | `test_fatiamento.py:20-24` | ✅ consistent |
| No relevant judged: out of R@10, 0 in P/MRR/nDCG | `design.md:184` ("lacuna de precisão da spec") | `avaliacao.py:49-52` | `test_metricas.py:60-74` | ✅ consistent |
| Mean with no eligible query = NaN, written as an empty CSV cell | `design.md:184`, `:188` | `avaliacao.py:52`, `:95` | `test_metricas.py:67`; `test_avaliar.py:124` | ✅ consistent |
| `avisos.txt` format `<id>\t<grupo>`, order `grupo, id`, empty file when none | `design.md:188` | `avaliacao.py:96-100` | `test_avaliar.py:65` | ✅ consistent. The empty-file case has no test; T18 produced an empty file on the real data |
| nDCG linear gain, not confirmed against the article | `spec.md:39` (Confirmed? n), `design.md:187` | `avaliacao.py:13-18` | `metricas_caso.json` (linear; exponential alternative recorded) | ✅ documented open assumption |
| Accent-insensitive query via `pt_unaccent` | `design.md:296` | `schema.sql`, `busca_lexical.sql:2` | `test_db.py:39`, `test_busca_lexical.py:34` | ✅ |
| HTML stripped in `dados.ler` (AD-009), tags first, then entities | `STATE.md:77-83`, `spec.md:43`, `design.md:72`, `:76` | `dados.py:82-95` | `test_dados.py:142-166`, `:169-181` | ✅ consistent. The round-1 contradiction at `design.md:76` is fixed |
| EXPLAIN with `enable_seqscan=off` on the mini corpus | `design.md:167` | — | `test_busca_densa.py:40-50` | ✅ recorded. The real-corpus plan was checked in T18 |
| pgvector image `1.0.0-pg16-trixie` | `design.md:171` | `docker-compose.yml:4`, `ci.yml` | container check | ✅ recorded |
| Compose host port via `POSTGRES_PORT` (default 5432) | `design.md:172`, `.env.example:7-8` | `docker-compose.yml:10` | — (infra) | ✅ recorded |
| Busca AC5 when `n_trechos > ef_search` | `design.md:165` (iterative scan); the spec itself does not say | `busca_densa.sql:4-5` | `test_busca_densa.py:112-138` | ✅ designed and tested. The spec text is unchanged (see lesson L-006) |

**Payload/conjunction rule notes**
- Ingestão AC3/AC4: the `consulta_id` and nota-out-of-range branches are asserted at unit level. They share one exception and one exit path with the end-to-end `documento_id` branch, so this is accepted as composed evidence.
- Ingestão AC6: removal of vectors "em todas as tabelas" is asserted directly only on `emb_e5_base`. Other tables rely on the FK cascade, which S5 shows is needed.
- `test_avaliar.py:57` computes its expected values with `avaliacao.metricas` and `busca.*` themselves, so it is wiring evidence only. Values are anchored by `metricas_caso.json`, recomputed by hand, and the literal rows at `test_avaliar.py:89` and `:124`.
- T18 `metricas.csv`: the Verifier's re-run gives byte-identical lines. This shows the table is reproducible from the loaded DB. It does not prove the values independently. Correctness rests on the metrics sensor (A1–A10, all killed) and the hand-recomputed known case.

**Observations (not gaps)**
- **Tag-like text left in the real DB.** 12 `excerto` rows still match the tag regex `</?[A-Za-z][^<>]*>`. Every match is a URL such as `<https://legis.senado.leg.br/...>` or `<www.tcu.gov.br>`, which came from escaped `&lt;url&gt;` in the source. This is the literal text AD-009 says to keep. It also confirms the tag-strip-then-unescape order on the real corpus. 0 `enunciado` rows match.
- **G1 lexical nDCG@10 is 8.4 against the article's BM25 at 27.5.** T18 asks only for this annotation, and no AC sets a target, so it does not count against the verdict. The `1b68fea` body attributes the gap to the method: lexical search here is `tsvector` + `ts_rank_cd` with OR terms, not BM25. The body also notes that every query returns 10 documents, which rules out an ID mismatch. The dense row for G1 (27.1) gives a sanity anchor on the same qrels. Feature 02 can look into lexical ranking quality.
- **Line endings.** On Windows, `results/metricas.csv` is written with CRLF in the working tree. The committed blob is LF, because `core.autocrlf=true` normalizes it.

---

## Code Quality

Checked against `references/coding-principles.md` (Simplicity, Surgical Changes, Test Integrity) and the `validate.md` §6 checklist.

| Principle | Status |
| --------- | ------ |
| Minimum code / no scope creep | ✅ Fix iteration 1 changed tests and docs only. T18 committed data files only |
| Surgical changes, one task per commit | ✅ |
| Matches patterns | ✅ The new tests reuse the existing fixtures (`corpus_mini`, `db`, `_copia`, `_anexar_qrels`, `_buscar`) |
| Test integrity (no weakened, deleted or skipped tests) | ✅ Round-2 test diffs are additions only |
| Spec-anchored outcome check | ✅ 35/35 |
| Per-layer coverage (domain 1:1 with ACs; integration happy + edge + error paths) | ✅ |
| Every test maps to an AC, edge case or Done-when | ✅ The new tests map to Busca AC2 and AC5, Ingestão AC3, Métricas AC2 and AD-009 |
| Documented guidelines followed | ✅ |

---

## Success Criteria

- [x] ✅ "Numa máquina limpa, `docker compose up -d db`, `ingerir` e `avaliar` geram `results/metricas.csv` com 6 linhas."
  - T18 logs:
    - `pre_embed.log`: a full encode from an empty cache, 64832 texts in 13517 s.
    - `ingerir.log`: exit 0; "16045 documentos, 150 consultas e 2250 qrels validados"; "carga publicada".
    - `avaliar.log`: exit 0; 150 queries per mode.
  - `results/metricas.csv` has 6 rows.
  - The Verifier confirmed the counts by SQL and re-ran `avaliar` read-only with identical output.
  - In CI, on a clean runner, the clean-environment command sequence passes on the mini-corpus: `test_cli.py:24`, `:38`, `:44`, `:47-51`.
  - Limit: the real JurisTCU sequence was not replayed on a fresh machine by the Verifier. The T18 `ingerir` ran with a warm cache, and the download of `data/raw` was not re-run.
- [x] ✅ "Os testes do caso conhecido das métricas, do fatiamento e da busca sem acento passam no CI." Run 50929561918 on `1b68fea` (job `test`, `115 passed`) includes:
  - `test_metricas.py:37` `test_caso_conhecido_bate_com_o_calculo_a_mao`
  - all 11 tests in `test_fatiamento.py`
  - `test_busca_lexical.py:30` `test_consulta_sem_acento_igual_com_acento`

---

## Gaps

**Blocking**: none.

**Round-1 gaps, now closed**:

| # | Gap | Closed by |
| - | --- | --------- |
| 1 | B8/B9 | `e0ab708` |
| 2 | B3 | `e0ab708` |
| 3 | H2 | `550f9d2` |
| 4 | V4 | `550f9d2` |
| 5 | A7 | `32c2265` |
| 6 | CI at HEAD | run 50929561918 |
| 7 | design.md docs | `6a87a01` |

**Open, orchestrator-owned (not counted against the verdict)**:
- O-1: the `STATE.md` Handoff (`:85-95`) is stale. It still reads "nenhuma task de implementação executada" and "Branch: main".
- O-2: in `spec.md`, the Traceability statuses, the Goals checkbox (`:15`) and the Success Criteria checkboxes (`:206-207`) are unticked. Update them from the table below.

**Non-blocking hardening (optional)**:
- H-1 (B8c): to keep `busca.densa` independent of the server default, as `design.md:171` intends, add one assertion to `test_ajustes_do_hnsw_valem_so_na_transacao_da_busca`. The assertion runs `SET hnsw.iterative_scan = off` at session level before `busca.densa`, then asserts that `SHOW hnsw.iterative_scan` reads `strict_order` inside the search transaction.
- H-2: one test for the empty `avisos.txt` case (`design.md:188`).

---

## Requirement Traceability Update (recorded here; spec.md not edited by the Verifier)

| Requirement | Previous | New |
| ----------- | -------- | --- |
| RF01 | Pending | ✅ Verified (mini + real counts) |
| RF02 | Pending | ✅ Verified |
| RF03 (e5-base) | Pending | ✅ Verified |
| RF05 | Pending | ✅ Verified |
| RF06 | Pending | ✅ Verified |
| RF07 | Pending | ✅ Verified |
| RF09 (P/R/MRR/nDCG) | Pending | ✅ Verified (real table committed) |
| RNF04 (parcial) | Pending | ✅ Verified (CI green at HEAD) |
| RNF05 (parcial) | Pending | ✅ Verified |

---

## Summary

**Overall**: ✅ Ready (T1–T18).
**Spec-anchored check**: 35/35 ACs and 4/4 edge cases have evidence that matches the spec outcome. The real-data parts are confirmed by SQL and by a re-run.
**Sensor**: 63 injected and 61 valid. All 61 valid mutants were killed and 0 survived. I4 is invalid, and B8c is equivalent under the pinned pgvector 1.0.0.
**Gate**: Build at `1b68fea` exit 0 (115 passed, 0 skipped). CI run 50929561918 green.

**Next steps (orchestrator)**: update `STATE.md` Handoff and `spec.md` traceability and checkboxes (O-1, O-2). H-1 and H-2 are optional.

## Lessons distilled

The six candidates from round 1 stay as they are in `.specs/lessons.json` and `.specs/LESSONS.md`. They are grounded in real round-1 signals, and fix iteration 1 confirmed each one as the right remedy.

| Lesson | Round-1 signal | Fixed by |
| ------ | -------------- | -------- |
| L-001 | B8/B9 | `e0ab708` |
| L-002 | B3 | `e0ab708` |
| L-003 | H2 | `550f9d2` |
| L-004 | V4 | `550f9d2` |
| L-005 | A7 | `32c2265` |
| L-006 | Busca AC5 spec-precision gap | `design.md:165` records it, but the spec text still does not state it |

How the lessons are handled:
- `scripts/lessons.py` has no "resolve" command. Per `references/lessons.md`, a candidate is promoted to confirmed only when it is corroborated by a second distinct feature. So the lessons were not hand-edited.
- No new lesson was added. B8c is an equivalent mutant, not a failure signal. The open items O-1 and O-2 are process bookkeeping.
