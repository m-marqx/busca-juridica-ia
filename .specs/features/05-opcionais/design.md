# 05 — Opcionais — Design

**Spec**: `.specs/features/05-opcionais/spec.md`
**Context**: `.specs/features/05-opcionais/context.md`
**Status**: Draft

Decisões ativas respeitadas: AD-003, AD-004 (interface e filtros passam por `busca.*`), AD-005 (rerank sobre a saída do RRF).

---

## Architecture Overview

```mermaid
graph LR
    WEB[web: Next.js<br/>perfil ui, :3000] -->|fetch NEXT_PUBLIC_API_URL| API[api FastAPI]
    API -->|/filtros, /modelos| DB[(db)]
    API -->|/buscar area tema ano rerank| B[busca.*]
    B -->|filtros no WHERE / iterative scan| DB
    B -->|rerank=True| CE[rerank.CrossEncoder<br/>top 50]
    API -->|/perguntar + filtros| R[rag.responder]
```

---

## Code Reuse Analysis

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| `busca.lexical/densa/hibrida` | `busca.py` | Novo parâmetro `filtros: Filtros | None` |
| `rag.responder` | `rag.py` | Repassa `filtros` |
| `api` | `api.py` (feature 04) | Novos parâmetros e rotas `/filtros`, `/modelos` |
| `avaliacao.avaliar` | `avaliacao.py` | Novo modo `hibrida+rerank` |
| Corte de 300 palavras do excerto | `rag.montar_prompt` | Mesmo corte no texto do rerank (extrair função compartilhada) |

---

## Components

### Filtros (busca)

- `Filtros(area: str | None, tema: str | None, ano_de: int | None, ano_ate: int | None)`
- Lexical: `AND (:area IS NULL OR d.area = :area) AND ...` no WHERE.
- Densa com filtro:
  ```sql
  SELECT set_config('hnsw.iterative_scan', 'strict_order', true),
         set_config('hnsw.ef_search', :ef_search, true);
  WITH viz AS (
    SELECT e.trecho_id, e.vetor <=> :qv AS dist
    FROM emb_e5_base e
    JOIN trecho t ON t.id = e.trecho_id
    JOIN documento d ON d.id = t.documento_id
    WHERE (:area IS NULL OR d.area = :area) AND ...
    ORDER BY e.vetor <=> :qv LIMIT :n_trechos
  ) ...
  ```
  Sem filtro, mantém a consulta da feature 01 (subconsulta só sobre `emb_*`). Conferir o comportamento de `iterative_scan` com JOIN via Context7/`EXPLAIN` na T1.

### rerank

- **Location**: `src/projeto_b/rerank.py`
- **Interfaces**: `reordenar(consulta: str, docs: list[Documento], k: int) -> list[Resultado]`
- **Notas**: `sentence_transformers.CrossEncoder(RERANK_MODEL)` carregado sob demanda e mantido em memória; `RERANK_MODEL` padrão `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`.

### api (modificado)

- `/buscar` e `/perguntar`: `area`, `tema`, `ano_de`, `ano_ate`, `rerank: bool = False`; validação `ano_de ≤ ano_ate` → 422.
- `GET /filtros` → `{areas, temas, ano_min, ano_max}` (consulta `DISTINCT`, cacheada no startup).
- `GET /modelos` → `[{slug, exige_chave: bool, disponivel: bool}]`.

### web

- **Location**: `web/` (Next.js App Router, TypeScript)
- **Páginas**: `app/page.tsx` (busca com seletores e filtros), `app/perguntar/page.tsx` (pergunta, resposta, cartões citados com âncoras `#doc-<n>`)
- **Componentes**: `ResultadoCard`, `Filtros`, `Resposta` (converte `[n]` em `<a href="#doc-n">`)
- **Testes**: `web/e2e/*.spec.ts` (Playwright) com `page.route` interceptando `/perguntar` e o 503
- **Infra**: `web/Dockerfile` (build standalone), serviço `web` no Compose com `profiles: ["ui"]`
- Conferir via Context7 a versão atual do Next.js e do Playwright antes de criar o app.

---

## Data Models

```typescript
type Resultado = {
  posicao: number; documento_id: string; numacordao: string | null;
  anoacordao: number | null; area: string | null; tema: string | null;
  subtema: string | null; enunciado: string; score: number;
};
type Filtros = { areas: string[]; temas: string[]; ano_min: number; ano_max: number };
type Modelo = { slug: string; exige_chave: boolean; disponivel: boolean };
```

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| -------------- | -------- | ----------- |
| `ano_de > ano_ate` | 422 | Mensagem na interface |
| Cross-encoder não baixa | 503 "modelo de rerank indisponível" só com `rerank=true` | Busca sem rerank segue |
| API fora | `fetch` falha → aviso "API indisponível" | Página não quebra |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| ------- | -------- | ------ | ---------- |
| Rerank de 50 documentos em CPU pode passar de 500 ms | `rerank.reordenar` | p95 alto | Medir e publicar; manter `rerank=false` padrão; reduzir para top 20 se necessário |
| JOIN com filtro pode impedir o uso do HNSW | busca densa filtrada | Busca lenta (seq scan) | `EXPLAIN` no teste; alternativa: filtrar após top-N maior com aviso |
| Escopo opcional compete com prazo | feature inteira | Atraso dos obrigatórios | Só começa após verificação das features 01–04 |

---

## Tech Decisions

| Decision | Choice | Rationale |
| -------- | ------ | --------- |
| Sem Drizzle | Interface → API | Uma única implementação de busca (AD-004) |
| Perfil `ui` | Compose | Obrigatórios sobem sem Node |
| Rerank opcional por requisição | `rerank=false` padrão | Latência previsível |
