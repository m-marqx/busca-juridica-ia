# LESSONS — auto-maintained by scripts/lessons.py

> Machine-owned. Do NOT hand-edit. Changes are overwritten on the next `lessons.py` write.
> Canonical state lives in `.specs/lessons.json`. Edit lessons only via the script.
> promote_threshold=2 distinct features · window_days=45 · quarantine_threshold=2

## Confirmed (load these at Specify/Design)

Corroborated across multiple features. Safe to apply as guidance.

### L-008 — Include a document judged with nota 0 in every fixture that separates judged from unjudged documents.
- signal: `surviving_mutant` · recurrence: 2 feature(s) · scope: `avaliacao` · harmful: 0
- features: 02-comparacao-modelos, 06-demo-estatica
- evidence: validation.md sensor V7; src/projeto_b/avaliacao.py:410 (avaliacao) (+1 more)
- last seen: 2026-12-24T22:44:12Z

### L-026 — Give every entry of an allow or block list its own test case, because one entry does not cover the others.
- signal: `surviving_mutant` · recurrence: 2 feature(s) · scope: `ci` · harmful: 0
- features: 04-api-entrega, 05-opcionais
- evidence: validation.md round 2, mutant R7; scripts/checar_artefatos.py:28 (ci) (+1 more)
- last seen: 2026-12-23T06:09:38Z

## Candidates (under observation — do NOT load as guidance yet)

Seen once or not yet corroborated. Tracked, not trusted.

### L-001 — Test HNSW query settings with ef_search below n_trechos and seqscan disabled, because the mini-corpus is smaller than the default ef_search.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `busca` · harmful: 0
- features: 01-fundacao
- evidence: validation.md sensor B8,B9; sql/busca_densa.sql:5; src/projeto_b/busca.py:12 (busca)
- last seen: 2026-12-21T22:51:46Z

### L-002 — Assert the score value of the spec-named ranking function, not only the result order.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `busca` · harmful: 0
- features: 01-fundacao
- evidence: validation.md sensor B3; sql/busca_lexical.sql:3 (busca)
- last seen: 2026-12-21T22:51:47Z

### L-003 — Cover each documented text-normalization trade-off with an input that distinguishes the order of the steps.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `dados` · harmful: 0
- features: 01-fundacao
- evidence: validation.md sensor H2; src/projeto_b/dados.py:87; STATE.md AD-009 (dados)
- last seen: 2026-12-21T22:51:49Z

### L-004 — Test count rules defined as distinct with a duplicated input row.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `dados` · harmful: 0
- features: 01-fundacao
- evidence: validation.md sensor V4; src/projeto_b/dados.py:116; design.md:79 (dados)
- last seen: 2026-12-21T22:51:50Z

### L-005 — Assert each documented output-file format decision with a fixture that triggers it, including empty or NaN cells.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `avaliacao` · harmful: 0
- features: 01-fundacao
- evidence: validation.md sensor A7; src/projeto_b/avaliacao.py:95; design.md:182 (avaliacao)
- last seen: 2026-12-21T22:51:51Z

### L-006 — State in the spec what an approximate-index search returns when the requested candidate count exceeds the index search width.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `busca` · harmful: 0
- features: 01-fundacao
- evidence: validation.md Busca AC5 row; design.md:165; spec.md:123 (busca)
- last seen: 2026-12-21T22:51:52Z

### L-007 — Use samples whose mean and median lead to different decisions when the spec requires a median.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `dispositivos` · harmful: 0
- features: 02-comparacao-modelos
- evidence: validation.md sensor D3; src/projeto_b/dispositivos.py:262 (dispositivos)
- last seen: 2026-12-22T04:08:36Z

### L-009 — Test each numeric limit in the spec with one value just inside and one just outside it.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `validation-limits` · harmful: 0
- features: 02-comparacao-modelos
- evidence: validation.md sensor J1,J2,DB6; src/projeto_b/jina.py:22; src/projeto_b/db.py:47 (validation-limits)
- last seen: 2026-12-22T04:08:36Z

### L-010 — Test each combination of table and registry row present or absent when the design defines what counts as a first load.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `db` · harmful: 0
- features: 02-comparacao-modelos
- evidence: validation.md sensor DB5; src/projeto_b/db.py:85 (db)
- last seen: 2026-12-22T04:08:37Z

### L-011 — Assert the value that each CLI option delivers to the code it configures, not only the exit code.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `cli` · harmful: 0
- features: 02-comparacao-modelos
- evidence: validation.md sensor M8; src/projeto_b/__main__.py:44 (cli)
- last seen: 2026-12-22T04:08:37Z

### L-012 — Change each component of a content-derived id in its own test case, because one changed field does not cover the others.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `avaliacao` · harmful: 0
- features: 02-comparacao-modelos
- evidence: validation.md sensor V8,V9,V10; src/projeto_b/avaliacao.py:351,426,430 (avaliacao) (+1 more)
- last seen: 2026-12-22T10:13:14Z

### L-013 — State in the spec the divisor of a top-k metric when a search returns fewer than k results.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `avaliacao` · harmful: 0
- features: 02-comparacao-modelos
- evidence: validation.md precision gaps; RF09.1; src/projeto_b/avaliacao.py:52 (avaliacao)
- last seen: 2026-12-22T04:08:37Z

### L-014 — Check that transaction-local settings are reset after a commit, because a rollback also reverts session-level settings.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `busca` · harmful: 0
- features: 02-comparacao-modelos
- evidence: validation.md sensor S3; sql/busca_densa.sql:9; tests/integration/test_busca_densa.py:100 (busca)
- last seen: 2026-12-22T04:12:45Z

### L-015 — When two commands write the same report file, state in the spec which lines each one keeps and test both run orders.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `avaliacao` · harmful: 0
- features: 03-rag
- evidence: validation.md observation 1; src/projeto_b/avaliacao.py:591; src/projeto_b/avaliacao_rag.py (avaliacao)
- last seen: 2026-12-22T19:20:32Z

### L-016 — State in the spec whether a timeout applies to each read or to the whole call.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `external-calls` · harmful: 0
- features: 03-rag
- evidence: validation.md precision gaps; src/projeto_b/llm.py (external-calls)
- last seen: 2026-12-22T19:20:33Z

### L-017 — When a manual field must stay empty in some case, define and test what happens if it is filled.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `avaliacao` · harmful: 0
- features: 03-rag
- evidence: validation.md observation 2; src/projeto_b/avaliacao_rag.py:260-262,331-334 (avaliacao)
- last seen: 2026-12-22T19:20:33Z

### L-018 — Classify every HTTP error status in a fallback rule, 408 included, as retryable, fallback or fatal.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `external-calls` · harmful: 0
- features: 03-rag
- evidence: validation.md precision gaps; src/projeto_b/llm.py:164 (external-calls)
- last seen: 2026-12-22T19:20:33Z

### L-019 — When a spec sentence names a specific value, add that value to the test in the same change.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `testes` · harmful: 0
- features: 03-rag
- evidence: validation.md round 2, mutant P408; tests/unit/test_llm.py:521 (testes)
- last seen: 2026-12-22T19:24:40Z

### L-020 — Assert the elements a chart must show on the figure object, not only the input data and the PNG header.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `grafico` · harmful: 0
- features: 04-api-entrega
- evidence: validation.md sensor U10,U19; src/projeto_b/grafico.py:57,73; P1 README AC2 (grafico)
- last seen: 2026-12-23T01:53:25Z

### L-021 — Test a git-history scan with a merge commit whose content is in neither parent.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `ci` · harmful: 0
- features: 04-api-entrega
- evidence: validation.md sensor U16; scripts/checar_artefatos.py:140 (ci)
- last seen: 2026-12-23T01:53:25Z

### L-022 — List in the spec the file formats and names that an artifact rule must block.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `ci` · harmful: 0
- features: 04-api-entrega
- evidence: validation.md precision gap 4; P1 Seguranca AC4; scripts/checar_artefatos.py:51 (ci)
- last seen: 2026-12-23T01:53:25Z

### L-023 — Set a reproduction tolerance from repeated runs of every configuration it covers, with margin above the largest observed difference.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `avaliacao` · harmful: 0
- features: 04-api-entrega
- evidence: validation.md precision gap 2; P1 Docker AC2; AD-015; src/projeto_b/conferencia.py:25 (avaliacao)
- last seen: 2026-12-23T01:53:25Z

### L-024 — State in the spec where a latency client runs, how many rounds it takes and which round is published.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `medicao` · harmful: 0
- features: 04-api-entrega
- evidence: validation.md precision gap 3; P1 Latencia AC1,AC2; results/latencia_api.csv (medicao)
- last seen: 2026-12-23T01:53:25Z

### L-025 — Give the exact error text in the spec for every error response that tests compare literally.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `api` · harmful: 0
- features: 04-api-entrega
- evidence: validation.md precision gaps 1,5; P1 Busca AC5,AC6; src/projeto_b/api.py:167,173,187 (api)
- last seen: 2026-12-23T01:53:25Z

### L-027 — Give each HTML option an explicit value attribute when the backend compares the value exactly, because the browser collapses the spaces of the option text.
- signal: `ac_gap` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 05-opcionais
- evidence: validation.md round 1 gap 1; RF16 AC 2; web/components/CamposFiltros.tsx:62 (web)
- last seen: 2026-12-23T06:09:38Z

### L-028 — State the sort criterion in the spec, collation included, whenever an endpoint returns an ordered list of texts.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `api` · harmful: 0
- features: 05-opcionais
- evidence: validation.md precision gap 1; RF17 AC 5 (api)
- last seen: 2026-12-23T06:09:38Z

### L-029 — State in the spec which JSON types an integer field accepts, because the default validation converts booleans and numeric strings.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `api` · harmful: 0
- features: 05-opcionais
- evidence: validation.md precision gap 5; src/projeto_b/api.py Pergunta (api)
- last seen: 2026-12-23T06:09:39Z

### L-030 — State in the spec what a page shows and allows when the endpoint that fills its options fails.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 05-opcionais
- evidence: validation.md precision gap 2; RF17 AC 6; web/app/page.tsx (web)
- last seen: 2026-12-23T06:09:39Z

### L-031 — Assert the full explanatory sentence when the spec requires the page to state something, not only keywords from it.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 05-opcionais
- evidence: validation-rf16.md M08,M09; RF16 AC 12; web/e2e/comparacao.spec.ts (web)
- last seen: 2026-12-24T19:28:07Z

### L-032 — Test a panel by closing and reopening it, because state left from the first use only shows on the second.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 05-opcionais
- evidence: validation-rf16.md M06; RF16 AC 11,15; web/components/Comparacao.tsx (web)
- last seen: 2026-12-24T19:28:07Z

### L-033 — Measure the page width with a long unbroken text in every place that echoes user input.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 05-opcionais
- evidence: validation-rf16.md M13; RF16 AC 15; web/app/globals.css (web)
- last seen: 2026-12-24T19:28:08Z

### L-034 — Move the focus to a stable element when an action removes the button that started it.
- signal: `ac_gap` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 05-opcionais
- evidence: validation-rf16.md defeito 2; RF16 AC 5; web/components/AvisoMetadados.tsx,Comparacao.tsx (web)
- last seen: 2026-12-24T19:28:08Z

### L-035 — Name in the spec which page state survives navigation and which is lost.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 05-opcionais
- evidence: validation-rf16.md imprecisoes; RF16 AC 14 (web)
- last seen: 2026-12-24T19:28:08Z

### L-036 — Keep a used control mounted and disabled instead of moving the focus from code when its action finishes, and test that focus and scroll stay put.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 05-opcionais
- evidence: validation-rf16.md Rodada 2, M16 e gap 1; web/components/AvisoMetadados.tsx (web)
- last seen: 2026-12-24T19:59:38Z

### L-037 — Test optional text filters with only spaces, not only empty.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 05-opcionais
- evidence: validation-rf16.md M01; RF16 AC 8; web/lib/filtros.ts (web)
- last seen: 2026-12-24T19:59:38Z

### L-038 — Test a rule that picks the first item with a property on data whose first item lacks that property.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `exportacao` · harmful: 0
- features: 06-demo-estatica
- evidence: validation.md mutant P17; src/projeto_b/demo.py:188; DEMO-01.12 (exportacao)
- last seen: 2026-12-24T22:40:25Z

### L-039 — Test a required field with a case that has the right value in the wrong place.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `ci` · harmful: 0
- features: 06-demo-estatica
- evidence: validation.md mutant A3; scripts/checar_artefatos.py _tem_licenca; DEMO-02.2 (ci)
- last seen: 2026-12-24T22:40:25Z

### L-040 — Use a viewport assertion when the spec says something stays in view, because a visibility assertion also passes for content far down the page.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 06-demo-estatica
- evidence: validation.md mutant W23; web/e2e-demo/consulta.spec.ts:135; DEMO-04.5 (web)
- last seen: 2026-12-24T22:40:25Z

### L-041 — Test a reference check with an id that does not exist, not only with an id whose content differs.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `exportacao` · harmful: 0
- features: 06-demo-estatica
- evidence: validation.md mutant P20; src/projeto_b/demo.py:161; DEMO-01.6 (exportacao)
- last seen: 2026-12-24T22:40:25Z

### L-042 — Test the not-found page of every build mode after a change to shared navigation.
- signal: `ac_gap` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 06-demo-estatica
- evidence: validation.md gap 5; web/components/Navegacao.tsx:17 (web)
- last seen: 2026-12-24T22:40:25Z

### L-043 — Cover null and zero display branches with synthetic data when the published data does not contain them.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 06-demo-estatica
- evidence: validation.md mutants W5 and W8; web/app/perguntar/[id]/page.demo.tsx:65; web/components/Cartao.tsx:50 (web)
- last seen: 2026-12-24T22:40:26Z

### L-044 — State in the spec whether an element that must stay in view stays there during scrolling.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 06-demo-estatica
- evidence: validation.md precision gap 1; DEMO-04.5 (web)
- last seen: 2026-12-24T22:40:26Z

### L-045 — State in the spec what a selection rule does when no item qualifies.
- signal: `spec_precision_gap` · recurrence: 1 feature(s) · scope: `exportacao` · harmful: 0
- features: 06-demo-estatica
- evidence: validation.md precision gap 2; DEMO-01.12 (exportacao)
- last seen: 2026-12-24T22:40:26Z

### L-046 — Check a value that depends on the page parameter on at least two pages with different expected values.
- signal: `surviving_mutant` · recurrence: 1 feature(s) · scope: `web` · harmful: 0
- features: 06-demo-estatica
- evidence: validation.md mutant W17; web/app/perguntar/[id]/page.demo.tsx:25; DEMO-05.2 (web)
- last seen: 2026-12-24T22:44:12Z

## Quarantined (failed when applied — ignore)

A confirmed lesson that recurred alongside failure. Kept for the maintainer to review.

_none_
