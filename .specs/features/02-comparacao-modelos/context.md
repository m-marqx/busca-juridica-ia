# 02 — Comparação de modelos — Context

**Gathered:** 2026-12-20
**Spec:** `.specs/features/02-comparacao-modelos/spec.md`
**Status:** Ready for design

---

## Feature Boundary

Comparar lexical, densa e híbrida com e5-base, bge-m3 e um modelo Jina, mais o BM25 de referência, contra o gabarito e os números do artigo; medir latência e recall do HNSW; revisar à mão o gabarito incompleto.

---

## Implementation Decisions

### Terceiro modelo de embedding

- O RF04 usa modelos de embedding da Jina AI, não o Qwen3-Embedding-0.6B.
- A chave vem de `JINA_API_KEY` e o modelo de `JINA_MODEL`.
- A busca padrão continua local e sem chave (AD-001).

### Escopo extra do PRD

- O BM25 de referência (`bm25s`) entra.

### Agent's Discretion

- Slug fixo `jina`; identidade de codificação no próprio parquet e em `modelo_emb`, validada antes de reutilizar qualquer vetor (revisão de 2026-12-21).
- Estimativa de tokens antes da geração completa e flag `--confirmar`.
- Retry exponencial e retomada pelo cache.
- Troca de identidade exige regeneração explícita do cache e substituição atômica da tabela de embeddings; a ingestão da Jina apenas importa um cache completo, sem fazer chamadas pagas.

### Declined / Undiscussed Gray Areas → Assumptions

- Modelo Jina exato, tamanho das listas da híbrida, tokenização do BM25, protocolo de latência e regra de sorteio da revisão: todos registrados na tabela de premissas da spec.

---

## Specific References

- Endpoint `POST https://api.jina.ai/v1/embeddings`, com campos `model`, `input`, `task` (`retrieval.query` / `retrieval.passage`), `dimensions`, `normalized`, `truncate` (documentação da Jina via Context7, 2026-12-20).
- Exemplo de RRF do pgvector-python (`examples/hybrid_search/rrf.py`).

---

## Deferred Ideas

- Usar o endpoint assíncrono `/v1/batch/embeddings` da Jina se a cota ou o tempo da API síncrona não bastarem.
- Qwen3-Embedding-0.6B como quarto modelo, se sobrar tempo.
