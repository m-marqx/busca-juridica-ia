# 05 — Opcionais — Context

**Gathered:** 2026-12-20
**Spec:** `.specs/features/05-opcionais/spec.md`
**Status:** Ready for design

---

## Feature Boundary

Filtros por área, tema e ano; reranqueamento dos 50 primeiros com cross-encoder; interface Next.js para buscar e perguntar.

---

## Implementation Decisions

### Itens opcionais do PRD

- O usuário pediu os três nas specs: reranqueamento e filtros (RF15, RF17) e interface Next.js (RF16).
- A ordem do PRD continua valendo: estes itens só começam depois dos obrigatórios.

### Agent's Discretion

- Interface chama só a API, sem Drizzle; serviço `web` em perfil separado do Compose.
- Cross-encoder leve como padrão.

### Declined / Undiscussed Gray Areas → Assumptions

- Drizzle, modelo de rerank, semântica dos filtros e stack da interface: registrados na tabela de premissas da spec, todos com Confirmed? = n.

---

## Specific References

- Iterative index scans do pgvector (`hnsw.iterative_scan`) para filtrar sem perder resultados (README do pgvector, via Context7, 2026-12-20).

---

## Deferred Ideas

- Página de detalhe do acórdão com link para a pesquisa oficial do TCU.
