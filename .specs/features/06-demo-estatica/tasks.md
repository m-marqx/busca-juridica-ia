# 06 — Demonstração estática — Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Design**: [design.md](design.md)
**Status**: In Progress

## Test Coverage Matrix

> Guidelines found: AD-006 (STATE.md), `web/AGENTS.md`, `.github/workflows/ci.yml`. No resto, strong defaults.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| `demo.py`, funções puras | unit | Regra das sugeridas e conferência: cada limite por dentro e por fora | `tests/unit/test_demo.py` | `uv run pytest tests/unit -q` |
| `exportar-demo` | integration | DEMO-01, com cada falha do item 6 | `tests/integration/test_exportar_demo.py` | `uv run pytest tests/integration/test_exportar_demo.py -q` |
| `checar_artefatos.py` | unit | Caminho exato, caminho vizinho, chave, licença | `tests/unit/test_checar_artefatos.py` | `uv run pytest tests/unit -q` |
| Interface da demonstração | e2e | DEMO-03 a 05 nos três navegadores, com axe | `web/e2e-demo/*.spec.ts` | `npx playwright test -c playwright.demo.config.ts` |
| Configuração e deploy | none | Build | — | build gate |

## Parallelism Assessment

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --------- | -------------- | --------------- | -------- |
| unit | Yes | `tmp_path` | `tests/unit/conftest.py` |
| integration | No | Banco compartilhado | `tests/integration/conftest.py` |
| e2e | Yes, dentro de cada modo | Site só de leitura. Os dois modos não: dividem `.next` | `next.config.ts` |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | T2 | `uv run ruff check . && uv run pytest tests/unit -q` |
| Full | T1 | `uv run ruff check . && uv run pytest -q` |
| UI | T3 a T5 | em `web/`: `npm run lint`, build com `NEXT_PUBLIC_MODO=demo`, `npx playwright test -c playwright.demo.config.ts` |
| Build | Fim | Full, UI e, em `web/`, `npm run build && npx playwright test` sem a variável |

## Execution Plan

```
Fase 1: T1 → T2
Fase 2: T3 → T4 → T5
Fase 3: T6 → Verifier
```

## Task Breakdown

| Task | O que | Onde | Depends on | Requirement | Tests | Done when |
| ---- | ----- | ---- | ---------- | ----------- | ----- | --------- |
| T1 | Comando `exportar-demo` com a conferência | `src/projeto_b/demo.py`, `__main__.py` | — | DEMO-01 | unit, integration | Gate Full; no banco real, as seis linhas dentro do AD-015 |
| T2 | Exceção de caminho exato e publicação do JSON | `scripts/checar_artefatos.py`, `web/demo/juristcu.json` | T1 | DEMO-02 | unit | Gate Quick; `checar_artefatos.py --corpus data/raw` sem violação nova |
| T3 | Build da demonstração, moldura e infraestrutura de teste | `web/next.config.ts`, `app/*.demo.tsx`, `lib/demo.ts`, `playwright.demo.config.ts` | T2 | DEMO-03 | e2e | Gate UI |
| T4 | Sugeridas, escolha e comparação | `app/page.demo.tsx`, `app/consulta/`, `components/demo/`, `Cartao`, `PorQueBgeM3` | T3 | DEMO-04 | e2e | Gate UI |
| T5 | Perguntas, respostas e recusa | `app/perguntar/**/page.demo.tsx` | T4 | DEMO-05 | e2e | Gate UI |
| T6 | Vercel, CI e documentação | `web/vercel.json`, `ci.yml`, `README.md`, `docs/avaliacao.md` | T5 | DEMO-06 | none | Gate Build |

**Desvio**: T3, T4 e T5 saíram num commit só. O build da demonstração exige todas as rotas, e `site.spec.ts` confere todas: um commit parcial não passaria no gate.

Granularidade: cada task é um entregável. As dependências da tabela são as do diagrama. Cada camada com teste obrigatório leva os testes na mesma task.
