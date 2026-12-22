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
| `busca.lexical/densa/hibrida` | `busca.py` | Novo parâmetro `filtros: Filtros \| None` |
| `rag.responder` e `recuperar_documentos` | `rag.py` | Repassam filtros ao mesmo caminho de recuperação; documentos_preparados da avaliação devem respeitar a configuração declarada |
| `api` | `api.py` (feature 04) | Novos parâmetros e rotas `/filtros`, `/modelos` |
| `avaliacao.avaliar` | `avaliacao.py` | Modo `hibrida+rerank` em `avaliar --rerank`, mantendo `avaliar` compatível com a reprodução da 04 |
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
- Com rerank, solicitar listas lexical e densa com profundidade configurada de pelo menos 50, respeitando filtros. Selecionar até 50 documentos distintos após RRF, antes de qualquer corte pelo k final. O cross-encoder pontua cada par de consulta e texto (enunciado e até 300 palavras do excerto). Ordenar por score decrescente e documento_id crescente. Devolver até k, com score do cross-encoder. Lista vazia evita carregar o modelo.

### Avaliação do reranqueamento

- `avaliar` preserva a grade base sem carregar o cross-encoder. `avaliar --rerank` acrescenta o modo `hibrida+rerank` para e5-base à mesma rodada. Aquecer cada modo com dez consultas descartadas e medir a mesma sequência de 150 consultas em CPU, sem filtros. Manter o protocolo de tempo interno da 02, incluindo a codificação e o rerank quando ativo.
- Gravar em `data/resultados/` a grade estendida de métricas (21 ou 27 linhas para dois ou três modelos), a latência global por modo e modelo e `latencia_por_grupo.csv` com `modo, modelo, grupo, n, p50_ms, p95_ms`. Agrupar as mesmas medições individuais. Exigir as seis combinações híbrida com e sem rerank × G1, G2, G3, cada uma com n=50 no conjunto completo.
- Em `comparacao.md`, juntar pela mesma chave de modelo e grupo e pelos mesmos IDs de consulta. Calcular nDCG@10 com rerank menos o original e p95 com rerank menos o original. Não calcular a média de percentis nem o percentil das diferenças. Se faltar um par, falhar sem publicar deltas incompletos. Publicar apenas agregados revisados.

### api (modificado)

- `/buscar` e `/perguntar` aceitam area, tema, ano_de e ano_ate. Intervalo invertido → 422. Em `/buscar`, validar `rerank=true` só para `modo=hibrida` antes da recuperação. Manter o padrão false e retornar o indicador efetivo junto de `modo`. No RAG preservar a ordem dos documentos recuperados para o parser da 03.
- `GET /filtros` → `{areas, temas, ano_min, ano_max}` por DISTINCT nos dados atuais, sem cache no startup.
- `GET /modelos` → `[{slug, exige_chave: bool, disponivel: bool}]`. Combinar a existência da tabela com registro ativo, identidade e credenciais compatíveis. Uma linha inativa preserva a origem sem habilitar o modelo. Ambas as rotas retornam 503 "dados ainda não ingeridos" se o corpus ou esquema não existir.

### web

- **Location**: `web/` (Next.js App Router, TypeScript)
- **Páginas**: `app/page.tsx` (busca com seletores e filtros), `app/perguntar/page.tsx` (pergunta, resposta, cartões citados com âncoras `#doc-<n>`)
- **Citações.** `Resposta` identifica grupos e marcadores adjacentes pela mesma gramática da 03. Usar apenas o mapeamento recebido em `citacoes` que corresponda ao documento da posição original. Cada ocorrência válida aponta para `#doc-<n>` com um único cartão por fonte. Manter texto, separadores e referências inválidas sem criar links inexistentes. A recusa aparece como aviso.
- **Formulários.** Compartilhar filtros e normalização de erros entre as páginas. Para `detail` string, exibir o texto. Para lista, extrair `msg` de cada item e usar `loc` para associar o campo, exibindo erros gerais em região de alerta. Se faltar mensagem legível, usar aviso genérico. Nunca renderizar objetos diretamente. Limpar o rerank ao mudar para lexical ou densa.
- **Testes**: `web/e2e/*.spec.ts` (Playwright) com `page.route` interceptando `/perguntar` e o 503
- **Infra**: `web/Dockerfile` standalone, perfil `ui` no Compose. Passar `NEXT_PUBLIC_API_URL` como argumento de build antes de compilar o cliente. Usar uma URL acessível pelo navegador e reconstruir a imagem se ela mudar.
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
| Intervalo de anos invertido ou rerank fora da híbrida | 422 | Mensagem legível junto do campo ou em alerta |
| Cross-encoder não baixa | 503 "modelo de rerank indisponível" só com `rerank=true` | Busca sem rerank segue |
| API fora | `fetch` falha → aviso "API indisponível" | Página não quebra |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| ------- | -------- | ------ | ---------- |
| Rerank de 50 documentos em CPU pode passar de 500 ms | `rerank.reordenar` | p95 alto | Publicar o custo real para os 50 candidatos, preservando `rerank=false` por padrão |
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
