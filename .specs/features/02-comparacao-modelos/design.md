# 02 — Comparação de modelos — Design

**Spec**: `.specs/features/02-comparacao-modelos/spec.md`
**Context**: `.specs/features/02-comparacao-modelos/context.md`
**Status**: Draft

Decisões ativas respeitadas: AD-001 (Jina só como comparação), AD-003 (tabela por modelo), AD-004 (mesmo caminho de busca), AD-005 (RRF em Python), AD-006, AD-007.

---

## Architecture Overview

```mermaid
graph TD
    subgraph Geração de embeddings
      CO[Colab/Kaggle GPU<br/>embeddar --modelo bge-m3] --> PQ1[bge-m3.parquet]
      JN[API Jina<br/>embeddar --modelo jina --confirmar] --> PQ2[jina.parquet]
      LO[CPU local<br/>e5-base] --> PQ0[e5-base.parquet]
    end
    PQ0 & PQ1 & PQ2 -->|ingerir --modelos| PG[(emb_e5_base / emb_bge_m3 / emb_jina<br/>+ modelo_emb)]
    PG --> LX[busca.lexical]
    PG --> DN[busca.densa]
    LX & DN --> RRF[busca.rrf → busca.hibrida]
    BM[bm25.BM25Ref<br/>bm25s] --> AV
    LX & DN & RRF --> AV[avaliacao.avaliar]
    AV --> M[metricas.csv]
    AV --> L[latencia.csv]
    AV --> H[hnsw_recall.csv]
    AV --> C[comparacao.md]
    ART[artigo.csv<br/>transcrito do artigo] --> C
```

---

## Code Reuse Analysis

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| Registro de modelos | `src/projeto_b/modelos.py` (feature 01) | Acrescentar `bge-m3` e `jina` |
| Cache parquet com identidade e sha1 do texto | `src/projeto_b/embeddings.py` (feature 01) | Reusar validação de metadados antes dos vetores; Jina entra como outro codificador |
| `busca.lexical` / `busca.densa` | `src/projeto_b/busca.py` | Base da híbrida; `densa` ganha parâmetro `ef_search` por modelo |
| `avaliacao.metricas` | `src/projeto_b/avaliacao.py` | Acrescentar `Judged@10` do `ir_measures` |
| `db.criar_tabela_emb` | `src/projeto_b/db.py` | Criar `emb_bge_m3`, `emb_jina` |

---

## Components

### modelos (modificado)

- Novas entradas:
  - `bge-m3`: `provedor="st"`, `hf_id="BAAI/bge-m3"`, sem prefixos, `dim=1024`, `max_tokens=8192`.
  - `jina`: `provedor="jina"`, `hf_id=None`, `modelo_id` lido de `JINA_MODEL` em tempo de execução, `dim=None` (do retorno), `max_tokens=None` (relatório de truncamento usa o campo `usage` e marca "n/d").
- `EF_SEARCH: dict[str, int]` — padrão por modelo, gravado pela T de recall do HNSW.

### jina (novo)

- **Purpose**: Cliente mínimo do endpoint de embeddings.
- **Location**: `src/projeto_b/jina.py`
- **Interfaces**:
  - `codificar(textos: list[str], task: str) -> tuple[np.ndarray, int]` — retorna vetores e tokens usados
  - `estimar(trechos: list[Trecho], amostra=200, semente=42) -> int`
- **Notas**: `httpx` com timeout de 60 s; lote de 64 textos; retry em 429/5xx com espera 1, 2, 4, 8, 16 s; `Authorization: Bearer $JINA_API_KEY`; nunca loga a chave. Cada lote concluído é persistido por substituição atômica do parquet, com a identidade de codificação, antes de iniciar o seguinte.
- **Dependencies**: `httpx`

### embeddings (modificado)

- `gerar(slug, trechos, cache, dispositivo="cpu", regenerar=False)` despacha para sentence-transformers ou `jina` conforme `provedor`, após validar a identidade do cache.
- Flag `--dispositivo cuda` repassada ao `SentenceTransformer(device=...)`.
- Jina grava `modelo_id=JINA_MODEL`, `revisao=null` (provedor remoto sem revisão dos pesos exposta), dimensão retornada e tasks/normalização/truncamento nos metadados do próprio parquet. Validar dimensão de todos os vetores; a checagem de origem funciona sem PostgreSQL. `--regenerar --confirmar` inicia um cache da nova identidade; após interrupção, retomar sem `--regenerar` para preservar os lotes novos.

### db / ingestao (modificados)

- Tabela nova `modelo_emb (slug text PK, modelo_id text NOT NULL, dim int NOT NULL, identidade jsonb NOT NULL, gerado_em timestamptz NOT NULL)`. `identidade` reproduz os metadados de codificação do parquet.
- `ingerir --modelos a,b,c` valida cache → configuração atual → identidade já publicada no banco, nessa ordem. Para modelos locais, calcula faltantes antes da transação; para Jina, exige parquet completo e não chama a API.
- `ingerir(..., substituir_modelo=False)`: divergência com a identidade já publicada falha por padrão. A flag `--substituir-modelo` autoriza substituir tabela/índice e metadados dos modelos solicitados cuja identidade mudou, após validar os caches completos; todas as mudanças usam a transação única da feature 01. Uma falha preserva a tabela e metadados anteriores, inclusive quando a dimensão muda.
- `modelo_emb` indica disponibilidade, além da origem: inserir/atualizar a linha só após carregar todos os vetores atuais. Se a sincronização do corpus deixar um modelo não solicitado sem vetor válido para algum trecho atual, remover sua linha nessa mesma transação. API e avaliação consultam as linhas atuais, sem cache de disponibilidade no startup.

### busca (modificado)

- **Interfaces novas**:
  - `rrf(listas: list[list[str]], k: int = 60) -> list[tuple[str, float]]`
  - `hibrida(conn, consulta, modelo, k=10, n_lex=100, n_densa=100, k_rrf=60) -> list[Resultado]`
  - `densa(..., ef_search: int | None = None)` — `None` usa `EF_SEARCH[modelo]`
  - `densa_trechos(conn, vetor, modelo, n, exata: bool, ef_search)` — retorna ids de trechos; `exata=True` faz `SET LOCAL enable_indexscan = off`. Usada pelo recall do HNSW.

### bm25 (novo)

- **Purpose**: BM25 de referência em memória.
- **Location**: `src/projeto_b/bm25.py`
- **Interfaces**:
  - `construir(docs: DataFrame, cache: Path) -> BM25Ref` — reaproveita índice somente quando corpus, tokenização e parâmetros de pontuação têm a mesma identidade
  - `BM25Ref.buscar(consulta: str, k=10) -> list[Resultado]`
- **Notas**: construir com `bm25s.BM25(k1=1.2, b=0.75, method="lucene")`. O [artigo, seção 4.1.3](https://arxiv.org/html/2503.08379v1#S4.SS1.SSS3) fixa k1 e b; o [bm25s](https://github.com/xhluca/bm25s/blob/main/bm25s/__init__.py) usa k1=1.5 por padrão. Tokenização e variante não comprovadas no artigo são documentadas como escolhas do projeto, não como reprodução exata. O cache inclui a configuração de tokenização/pontuação; alterar stopwords, stemming, variante, k1 ou b exige reconstrução.

### avaliacao (modificado)

- `avaliar(configs, hnsw=False, revisao=False)`:
  - roda (lexical, -), (bm25, -) e, para cada modelo carregado, (densa, m) e (hibrida, m)
  - acrescenta `Judged@10` ao CSV
  - usa a conversão por `-posicao` da feature 01 para todos os rankings, inclusive BM25 e RRF; não duplica lexical/BM25 por modelo (`(2 + 2 × M) × 3` linhas)
  - mede latência (aquecimento de 10 consultas descartado; `time.perf_counter` em volta da função de busca, incluindo codificação da consulta)
  - `--hnsw`: recall dos trechos índice vs exata por `ef_search` ∈ {40, 100, 200, 400}
  - `--revisao`: gera/consome `results/revisao_julgados.csv`
  - escreve `results/comparacao.md` juntando `results/artigo.csv`

### Artefatos de análise

- `results/artigo.csv` — transcrito à mão do artigo (arXiv:2503.08379): `metodo, grupo, metrica, valor`. Conhecidos pelo PRD: BM25 nDCG@10 G1 27,5 / G2 51,1 / G3 53,3; OpenAI G1 47,3. Demais linhas transcritas na T de transcrição, nunca estimadas.
- `notebooks/gerar_embeddings_colab.ipynb`, `notebooks/analise_erros.ipynb`.

---

## Data Models

```sql
CREATE TABLE IF NOT EXISTS modelo_emb (
  slug      text PRIMARY KEY,
  modelo_id text NOT NULL,     -- hf_id ou JINA_MODEL
  dim       int  NOT NULL,
  identidade jsonb NOT NULL,  -- metadados de codificação validados no próprio parquet
  gerado_em timestamptz NOT NULL DEFAULT now()
);
```

```text
results/metricas.csv     modo, modelo, grupo, n_consultas, P@10, R@10, MRR@10, nDCG@10, Judged@10
results/latencia.csv     modo, modelo, n, p50_ms, p95_ms
results/hnsw_recall.csv  modelo, ef_search, recall_medio, recall_min, p95_ms_indice, p95_ms_exata
results/artigo.csv       metodo, grupo, metrica, valor
results/revisao_julgados.csv  consulta_id, grupo, posicao, documento_id, enunciado, nota_manual
```

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| -------------- | -------- | ----------- |
| `JINA_API_KEY`/`JINA_MODEL` ausente | Erro antes de qualquer chamada | Exit ≠ 0 nomeando a variável |
| Jina 429/5xx | Retry exponencial ×5; depois grava progresso e sai | Exit ≠ 0; rodar de novo retoma |
| Jina 401/403 | Sem retry | Exit ≠ 0, "chave Jina inválida" |
| Dimensão > 2.000 | Erro antes de criar tabela | Pede modelo/dimensão menor |
| Modelo sem tabela | `avaliar` pula e avisa | Linha ausente + aviso |
| Parquet sem identidade ou divergente da configuração | Erro antes de usar vetores, inclusive sem banco | Pede `embeddar --modelo jina --regenerar --confirmar` |
| Identidade validada divergente de `modelo_emb` | Busca/ingestão normal rejeitam; substituição só com flag explícita | Pede `ingerir --modelos jina --substituir-modelo` após regeneração |
| Cache Jina incompleto | Ingestão rejeita, sem chamar API | Pede completar `embeddar --modelo jina --confirmar` |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| ------- | -------- | ------ | ---------- |
| Corpus pode ter milhões de tokens e consumir boa parte do saldo da conta paga da Jina | `jina.estimar` | Geração incompleta | Estimativa + `--confirmar`; retomada; endpoint batch como ideia adiada |
| Latência da Jina inclui rede | `avaliacao` latência | Comparação injusta com modelos locais | Coluna reportada, mas fora do RNF02 (AD-001) |
| GPU gratuita do Colab pode não estar disponível | geração do bge-m3 | Atraso | Kaggle como alternativa; em último caso CPU com `--batch-size` menor durante a noite |
| BM25 do artigo pode usar outra tokenização | `bm25.py` | Diferença atribuída ao método errado | Ler a seção de métodos; documentar a diferença |
| `ir_measures` `Judged` conta documentos julgados com qualquer nota | `avaliacao.metricas` | Interpretação errada | Teste com caso conhecido incluindo nota 0 julgada |

---

## Tech Decisions

| Decision | Choice | Rationale |
| -------- | ------ | --------- |
| Cliente Jina | `httpx` direto, sem SDK | Um endpoint; menos dependências |
| Slug Jina fixo | `jina` + identidade no parquet e em `modelo_emb` | Origem verificável sem banco; troca explícita e atômica |
| Recall do HNSW | Nível de trecho, não de documento | Mede o índice, não a agregação |
