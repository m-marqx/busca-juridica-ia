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
- Alinhamento de 2026-12-22 ao AD-011 e ao AD-013: a busca padrão é a densa com bge-m3. `rerank=true` sem `modo=hibrida` explícito responde 422, e a interface começa com o rerank desabilitado. A comparação de rerank continua no e5-base, como o RF15 pede.
- Revisão de 2026-12-21: consultas densas com filtros usam busca exata sobre os documentos elegíveis antes do corte em k; HNSW permanece no caminho sem filtros. Isso elimina resultados vazios causados por filtrar um top-N global (AD-008).
- A lista filtrada define os índices de citação e os destinos de cada link. O reranqueamento atua sobre os primeiros 50 candidatos da fusão antes do corte em k, somente no modo híbrido. A comparação de latência por grupo fica separada da medição global.

### Declined / Undiscussed Gray Areas → Assumptions

- Drizzle, modelo de rerank, semântica dos filtros e stack da interface: registrados na tabela de premissas da spec, todos com Confirmed? = n.

---

## Specific References

- A consulta HNSW sem filtros permanece no design da feature 01. Para filtros, o design desta feature usa distância exata sobre todos os elegíveis e agregação por documento antes de LIMIT.

---

## Deferred Ideas

- Página de detalhe do acórdão com link para a pesquisa oficial do TCU.
- Rerank na GPU.
