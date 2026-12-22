# 02 — Comparação de modelos — Context

**Gathered:** 2026-12-20
**Spec:** `.specs/features/02-comparacao-modelos/spec.md`
**Status:** Ready for design

---

## Feature Boundary

Comparar lexical, densa e híbrida com e5-base e bge-m3, incluir Jina após autorização, medir latência e recall do HNSW, comparar com BM25 e revisar o gabarito. A geração local escolhe CPU ou GPU por medição.

---

## Implementation Decisions

### Terceiro modelo de embedding

- O RF04 usa modelos de embedding da Jina AI, não o Qwen3-Embedding-0.6B.
- A chave vem de `JINA_API_KEY` e o modelo de `JINA_MODEL`.
- Em 2026-12-21 o usuário manteve `jina-embeddings-v4` com vetores reduzidos a 1.024 dimensões (AD-010) e autorizou a geração completa.
- A busca padrão continua local e sem chave (AD-001).

### Escopo extra do PRD

- O BM25 de referência (`bm25s`) entra.

### Geração local de embeddings

- O usuário pediu uma comparação na mesma amostra, primeiro CPU e depois GPU quando utilizável. O vencedor define a preferência automática para aquele modelo e ambiente. Com preferência por GPU, verificar a disponibilidade antes da geração e continuar em CPU se necessário.
- A regra cobre os trechos dos modelos locais em `embeddar` e os faltantes em `ingerir`. A codificação de consultas e o protocolo de latência em CPU permanecem independentes. Jina usa seu provedor remoto.
- Tamanho da amostra, repetições, desempate e persistência são propostas técnicas da spec. Nenhuma medição foi executada nesta revisão.

### Agent's Discretion

- Slug fixo `jina`. A identidade fica no parquet e em `modelo_emb` mesmo quando a disponibilidade é suspensa. Uma identidade diferente exige substituição explícita.
- Estimativa de tokens antes da geração completa e flag `--confirmar`.
- Retry exponencial e retomada pelo cache.
- Troca de identidade exige regeneração explícita do cache e substituição atômica da tabela de embeddings; a ingestão da Jina apenas importa um cache completo, sem fazer chamadas pagas.
- A publicação local com dois modelos não depende da autorização da Jina. A rodada comercial continua pendente até ser concluída. Dados de revisão ficam separados por amostra em `data/revisoes/`.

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
