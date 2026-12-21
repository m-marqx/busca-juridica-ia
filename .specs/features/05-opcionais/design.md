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
    B -->|filtros antes da busca exata| DB
    B -->|rerank=True| CE[rerank.CrossEncoder<br/>top 50]
    API -->|/perguntar + filtros| R[rag.responder]
```

---

## Code Reuse Analysis

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| `busca.lexical/densa/hibrida` | `busca.py` | Novo parâmetro `filtros: Filtros | None` |
| `rag.responder` e `recuperar_documentos` | `rag.py` | Repassam filtros ao mesmo caminho de recuperação; documentos_preparados da avaliação devem respeitar a configuração declarada |
| `api` | `api.py` (feature 04) | Novos parâmetros e rotas `/filtros`, `/modelos` |
| `avaliacao.avaliar` | `avaliacao.py` | Novo modo `hibrida+rerank` |
| Corte de 300 palavras do excerto | `rag.montar_prompt` | Mesmo corte no texto do rerank (extrair função compartilhada) |

---

## Components

### Filtros (busca)

- `Filtros(area: str | None, tema: str | None, ano_de: int | None, ano_ate: int | None)`
- Lexical: `AND (:area IS NULL OR d.area = :area) AND ...` no WHERE.
- Densa com qualquer filtro ativo: busca exata em todos os trechos elegíveis, sem top-N global. A materialização separa a seleção dos elegíveis da pontuação, e a agregação ocorre antes de LIMIT k:
  ```sql
  WITH elegiveis AS MATERIALIZED (
    SELECT t.documento_id, e.vetor
    FROM emb_e5_base e
    JOIN trecho t ON t.id = e.trecho_id
    JOIN documento d ON d.id = t.documento_id
    WHERE (:area IS NULL OR d.area = :area)
      AND (:tema IS NULL OR d.tema = :tema)
      AND (:ano_de IS NULL OR d.anoacordao >= :ano_de)
      AND (:ano_ate IS NULL OR d.anoacordao <= :ano_ate)
  )
  SELECT documento_id, max(1 - (vetor <=> :qv)) AS score
  FROM elegiveis
  GROUP BY documento_id
  ORDER BY score DESC, documento_id
  LIMIT :k;
  ```
  A tabela vem de modelos.tabela(slug), nunca de interpolação de entrada arbitrária. Sem filtros, mantém a consulta HNSW da feature 01. Com filtros, n_trechos/ef_search não limitam candidatos; não existe alternativa que filtre depois de um top-N global. A híbrida funde lexical filtrada e densa filtrada pelo RRF usual. Conferir o plano exato e medir filtros seletivos/amplos na T1/T5.

### rerank

- **Location**: `src/projeto_b/rerank.py`
- **Interfaces**: `reordenar(consulta: str, docs: list[Documento], k: int) -> list[Resultado]`
- **Notas**: `sentence_transformers.CrossEncoder(RERANK_MODEL)` carregado sob demanda e mantido em memória; `RERANK_MODEL` padrão `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`.

### api (modificado)

- /buscar e /perguntar aceitam area, tema, ano_de e ano_ate; ano_de > ano_ate → 422. /buscar também aceita rerank: bool = False, conforme RF15.
- `GET /filtros` → `{areas, temas, ano_min, ano_max}` por DISTINCT nos dados atuais, sem cache no startup.
- `GET /modelos` → `[{slug, exige_chave: bool, disponivel: bool}]`, consultando disponibilidade atual de modelo_emb e configuração do provedor; modelo invalidado pela reingestão não é oferecido como carregado. Ambos os endpoints retornam 503 dados ainda não ingeridos se o corpus/esquema ainda não existe.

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
| Busca exata com filtro amplo pode ser mais lenta | busca densa filtrada | Latência maior que a busca padrão aproximada | Medir filtros seletivos e amplos; preservar correção mesmo se a latência aumentar, sem pós-filtrar top-N global |
| Escopo opcional compete com prazo | feature inteira | Atraso dos obrigatórios | Só começa após verificação das features 01–04 |

---

## Tech Decisions

| Decision | Choice | Rationale |
| -------- | ------ | --------- |
| Sem Drizzle | Interface → API | Uma única implementação de busca (AD-004) |
| Perfil `ui` | Compose | Obrigatórios sobem sem Node |
| Rerank opcional por requisição | `rerank=false` padrão | Latência previsível |
| Densa filtrada exata | Filtrar todos os elegíveis, agregar por documento e só então cortar | Garantir completude do top-k filtrado no corpus pequeno; caminho sem filtros continua HNSW |
