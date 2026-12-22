# LESSONS — auto-maintained by scripts/lessons.py

> Machine-owned. Do NOT hand-edit. Changes are overwritten on the next `lessons.py` write.
> Canonical state lives in `.specs/lessons.json`. Edit lessons only via the script.
> promote_threshold=2 distinct features · window_days=45 · quarantine_threshold=2

## Confirmed (load these at Specify/Design)

Corroborated across multiple features. Safe to apply as guidance.

_none_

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

## Quarantined (failed when applied — ignore)

A confirmed lesson that recurred alongside failure. Kept for the maintainer to review.

_none_
