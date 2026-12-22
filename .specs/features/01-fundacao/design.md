# 01 — Fundação — Design

**Spec**: `.specs/features/01-fundacao/spec.md`
**Status**: Implementado e verificado (2026-12-21, `validation.md`)

---

## Architecture Overview

Abordagem travada pelo PRD e pelo AD-003: um PostgreSQL com pgvector guarda tudo. As alternativas (Elasticsearch/OpenSearch para o lexical, ou um banco vetorial dedicado como Qdrant) foram descartadas pelo PRD porque somam serviços sem ganho de avaliação. Nenhuma outra arquitetura foi apresentada nesta rodada. Registrado como premissa a confirmar.

```mermaid
graph TD
    HF[Hugging Face<br/>JurisTCU, revisão fixada] -->|dados.baixar| RAW[data/raw/*.csv]
    RAW -->|dados.ler + validar| DADOS[dados validados]
    DADOS -->|fatiamento.fatiar| TR[trechos]
    TR -->|embeddings.gerar| CACHE[data/cache/emb/slug.parquet]
    DADOS --> CARGA[ingestao: publicação em transação única]
    TR --> CARGA
    CACHE --> CARGA
    CARGA --> PG[(PostgreSQL 16 + pgvector)]
    PG --> BL[busca.lexical<br/>tsvector + GIN + ts_rank_cd]
    PG --> BD[busca.densa<br/>HNSW cosseno + max por documento]
    BL --> AV[avaliacao.avaliar]
    BD --> AV
    AV --> CSV[results/metricas.csv]
```

---

## Code Reuse Analysis

### Existing Components to Leverage

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| Script inicial `projeto_b_juristcu.py` | **não encontrado** | O PRD o cita como ponto de partida, testado com dados simulados. Não está na máquina; se o usuário fornecer, a T5 (leitura de CSV) e a T7 (fatiamento) reaproveitam o que servir |
| `huggingface_hub.hf_hub_download` | biblioteca | Download dos CSVs com `repo_type="dataset"` e `revision` fixada |
| `sentence-transformers` | biblioteca | Codificação dos trechos e consultas (prefixos do e5 aplicados explicitamente) |
| `pgvector.sqlalchemy` / `pgvector.psycopg` | biblioteca | Tipo `vector` no Python |
| `ir_measures` | biblioteca | P@10, R@10, RR@10, nDCG@10 (e Judged@10 na feature 02), com convenção do trec_eval |
| Exemplo oficial de busca híbrida com RRF | pgvector-python `examples/hybrid_search/rrf.py` | Referência de consulta (usado na feature 02) |

Conferir via Context7, antes de codificar, a assinatura atual de `hf_hub_download`, `SentenceTransformer.encode` e a sintaxe de medidas do `ir_measures`.

### Integration Points

| System | Integration Method |
| ------ | ------------------ |
| Hugging Face Hub | HTTP via `huggingface_hub`, sem token (dataset público) |
| PostgreSQL | SQLAlchemy Core + psycopg 3, `DATABASE_URL` |

---

## Components

### config

- **Purpose**: Ler variáveis de ambiente num só lugar.
- **Location**: `src/projeto_b/config.py`
- **Interfaces**:
  - `database_url() -> str` — erro "DATABASE_URL não definida" se ausente
  - `DATA_DIR: Path` (padrão `data/`), `RESULTS_DIR: Path` (padrão `results/`)
- **Dependencies**: stdlib (`os`, `pathlib`)

### dados

- **Purpose**: Baixar, ler e validar os três CSVs.
- **Location**: `src/projeto_b/dados.py`
- **Interfaces**:
  - `baixar(destino: Path) -> dict[str, Path]` — pula arquivo existente; baixa para `.part` e renomeia
  - `ler(raw: Path) -> Corpus` — `Corpus(docs: DataFrame, consultas: DataFrame, qrels: DataFrame)` com colunas renomeadas para o esquema (`id`, `numacordao`, ...); `enunciado` e `excerto` saem sem HTML (tags viram espaço, entidades decodificadas, espaços normalizados — AD-009)
  - `validar(c: Corpus) -> None` — levanta `DadosInvalidos(msg)` com contagem e até 20 exemplos
- **Constantes**: `DATASET = "LeandroRibeiro/JurisTCU"`, `REVISAO = "<commit hash>"` (preenchido na T6), mapeamento de colunas lido do cabeçalho real
- **Mapeamento real** (T5, revisão `3315ff726bd0870cf857623a4c88860c9c60ec6a`; arquivos na raiz do repositório; UTF-8 sem BOM, vírgula, LF; constantes `COLUNAS_DOC`, `COLUNAS_CONSULTA`, `COLUNAS_QREL`, `GRUPOS` em `dados.py`):
  - `doc.csv` (21 colunas): `KEY→id`, `NUMACORDAO→numacordao`, `ANOACORDAO→anoacordao`, `AREA→area`, `TEMA→tema`, `SUBTEMA→subtema`, `ENUNCIADO→enunciado`, `EXCERTO→excerto`. As demais (`COLEGIADO`, `NUMSUMULA`, `DATASESSAOFORMATADA`, ... `PARADIGMATICO`) são descartadas. `NUMACORDAO`/`ANOACORDAO` vêm como `"358.0"`/`"2020.0"` e são nulos em 207 linhas: `numacordao` vira texto sem `.0`, `anoacordao` vira inteiro anulável. Campo vazio vira nulo (`EXCERTO` vazio = sem excerto); `ENUNCIADO` e `EXCERTO` trazem HTML (`<b>`, `</p><p>`), removido em `ler` (AD-009): primeiro as tags viram espaço, depois as entidades são decodificadas, então `&lt;url&gt;` escapado fica como texto literal `<url>`.
  - `query.csv`: `ID→id`, `TEXT→texto`, `SOURCE→grupo` (ver regra do grupo em Data Models).
  - `qrel.csv`: `QUERY_ID→consulta_id`, `DOC_ID→documento_id`, `SCORE→nota` (inteiro). `ENGINE` e `RANK` são descartadas.
  - IDs são lidos como texto. Contagem de IDs faltantes em `validar` = IDs distintos; notas inválidas = linhas.
- **Dependencies**: `huggingface_hub`, `pandas`

### fatiamento

- **Purpose**: Gerar trechos de um documento.
- **Location**: `src/projeto_b/fatiamento.py`
- **Interfaces**:
  - `janelas(palavras: list[str], tamanho=220, sobreposicao=40) -> list[list[str]]`
  - `fatiar(doc_id: str, enunciado: str, excerto: str | None) -> list[Trecho]` — `Trecho(id, documento_id, ordem, texto, n_palavras)`
- **Excerto vazio/nulo**: um trecho `"<doc>:0"` com `texto = enunciado` (sem `"\n\n"`) e `n_palavras = 0`, pois não há janela. O chamador converte NaN em `None`.
- **Dependencies**: stdlib

### modelos

- **Purpose**: Registro dos modelos de embedding; única fonte de slugs válidos (AD-003).
- **Location**: `src/projeto_b/modelos.py`
- **Interfaces**:
  - `MODELOS: dict[str, ModeloEmb]` — nesta feature só `e5-base`
  - `ModeloEmb(slug, provedor, hf_id, revisao, prefixo_consulta, prefixo_trecho, dim, max_tokens)` — revisão dos pesos/tokenizer fixada para modelos locais
  - `tabela(slug) -> str` — `emb_` + slug com `-` trocado por `_`; `KeyError` se o slug não existe
- **Entrada e5-base**: `hf_id="intfloat/multilingual-e5-base"`, `prefixo_consulta="query: "`, `prefixo_trecho="passage: "`, `dim=768`, `max_tokens=512`

### embeddings

- **Purpose**: Codificar textos com cache em parquet.
- **Location**: `src/projeto_b/embeddings.py`
- **Interfaces**:
  - `codificar_consulta(slug: str, texto: str) -> np.ndarray`
  - `gerar(slug: str, trechos: list[Trecho], cache: Path, regenerar: bool = False) -> pd.DataFrame` — valida identidade do parquet antes de reutilizar vetores; codifica apenas textos novos/alterados de um cache compatível; retorna `trecho_id, sha1, vetor`
  - `relatorio_truncamento(slug, trechos) -> dict` — usa o tokenizer do modelo; grava `results/truncamento_<slug>.csv`
- **Integração**: `gerar` chama `relatorio_truncamento` para os trechos atuais antes de codificar, tanto via `embeddar` quanto via ingestão, inclusive quando os vetores vêm do cache.
- **Dependencies**: `sentence-transformers`, `pyarrow`, `numpy`
- **Notas**: modelo carregado uma vez por processo (cache em módulo); `normalize_embeddings=True`; `batch_size` padrão 32, configurável por flag na CLI.
- **Identidade do cache**: metadados no próprio parquet com `versao_formato`, `modelo_id`, `revisao` (pesos/tokenizer locais), `dim` e `parametros` (prefixos/tasks, normalização, limite/truncamento). Validar também dimensões e cobertura dos trechos atuais. Sem metadados ou com identidade divergente, levantar `CacheIncompativel` antes de chamar o codificador; a checagem não depende do banco. `--regenerar` inicia um cache novo com metadados atuais e substituição atômica do arquivo, sem incorporar linhas antigas. Retomada posterior usa o novo cache sem essa flag.

### db

- **Purpose**: Conexão e esquema.
- **Location**: `src/projeto_b/db.py`, `sql/schema.sql`
- **Interfaces**:
  - `engine() -> Engine`
  - `criar_esquema(conn) -> None` — executa `sql/schema.sql`
  - `criar_tabela_emb(conn, slug, dim) -> None` — `CREATE TABLE IF NOT EXISTS emb_<slug> (...)` + índice HNSW
- **Dependencies**: `sqlalchemy`, `psycopg[binary]`, `pgvector`

### ingestao

- **Purpose**: Orquestrar `ingerir`.
- **Location**: `src/projeto_b/ingestao.py`
- **Interfaces**:
  - `ingerir(modelos: list[str] = ["e5-base"]) -> None` — baixar → ler → validar → fatiar → gerar/validar caches solicitados → transação única: esquema + sincronização documento/consulta/qrel/trecho + carga de vetores → commit → `ANALYZE`
- **Notas**: upsert pela chave de cada tabela (`id`; em `qrel`, `(consulta_id, documento_id)`; em embeddings, `trecho_id`). Comparar todos os IDs e textos dos trechos atuais, inclusive quando um documento continua existindo mas ficou menor. Remover qrels obsoletos antes de documentos/consultas removidos; apagar trechos ausentes e deixar `ON DELETE CASCADE` remover seus vetores. Para o mesmo ID com texto alterado, invalidar vetores em todas as tabelas `emb_*` antes de carregar os novos dos modelos solicitados. A feature 02 controla a disponibilidade dos demais modelos incompletos em `modelo_emb`. Não há chamada externa nem codificação dentro da transação; erro em qualquer escrita reverte a carga inteira.

### busca

- **Purpose**: Funções de busca usadas por avaliação e API (AD-004).
- **Location**: `src/projeto_b/busca.py`, `sql/busca_lexical.sql`, `sql/busca_densa.sql`
- **Interfaces**:
  - `lexical(conn, consulta: str, k: int = 10) -> list[Resultado]`
  - `densa(conn, consulta: str, modelo: str, k: int = 10, n_trechos: int = 300) -> list[Resultado]`
  - `Resultado(documento_id: str, score: float, posicao: int)`
- **SQL lexical**:
  ```sql
  WITH q AS (SELECT replace(plainto_tsquery('pt_unaccent', :consulta)::text, '&', '|')::tsquery AS q)
  SELECT d.id, ts_rank_cd(d.tsv, q.q) AS score
  FROM documento d, q
  WHERE d.tsv @@ q.q
  ORDER BY score DESC, d.id
  LIMIT :k;
  ```
- **SQL densa** (tabela vem de `modelos.tabela(slug)`, nunca do usuário direto):
  ```sql
  -- SET não aceita parâmetro de bind; set_config(..., true) vale só para a transação
  SELECT set_config('hnsw.ef_search', :ef_search, true),
         set_config('hnsw.iterative_scan', 'strict_order', true);
  WITH viz AS (
    SELECT trecho_id, vetor <=> :qv AS dist
    FROM emb_e5_base ORDER BY vetor <=> :qv LIMIT :n_trechos
  )
  SELECT t.documento_id, max(1 - viz.dist) AS score
  FROM viz JOIN trecho t ON t.id = viz.trecho_id
  GROUP BY t.documento_id
  ORDER BY score DESC, t.documento_id
  LIMIT :k;
  ```
  A subconsulta só sobre `emb_*` garante que o planner use o índice HNSW antes do JOIN. Como `ef_search` (100) é menor que `n_trechos` (300), o iterative scan explícito (pgvector ≥ 0.8) garante que o `LIMIT` seja preenchido; sem ele, o HNSW devolve no máximo `ef_search` linhas.
- **Padrões**: `n_trechos=300`, `ef_search=100` (ajustado na feature 02 pelo recall).
- **Teste "EXPLAIN mostra HNSW" (T14, nota de precisão da spec)**: roda com `SET LOCAL enable_seqscan = off` na transação da busca, porque com as 33 linhas do mini-corpus o planner prefere seq scan. Isso prova que a consulta é elegível ao índice; o plano no corpus real é conferido na T18.

### Infraestrutura

- **Imagem**: `pgvector/pgvector:1.0.0-pg16-trixie` fixada em `docker-compose.yml` e no serviço do CI (PostgreSQL 16, pgvector 1.0.0; atende ao requisito pgvector ≥ 0.8). No pgvector 1.0 o padrão de `hnsw.iterative_scan` já é `strict_order`; `busca.densa` o define mesmo assim, para não depender do padrão da versão.
- **Porta**: o Compose publica `${POSTGRES_PORT:-5432}:5432`. O padrão é 5432, como pede a spec; defina `POSTGRES_PORT` no `.env` quando a porta do host estiver ocupada, e ajuste `DATABASE_URL` para a mesma porta.

### avaliacao

- **Purpose**: Rodar consultas e calcular métricas.
- **Location**: `src/projeto_b/avaliacao.py`
- **Interfaces**:
  - `metricas(rankings: dict[str, list[Resultado]], qrels: DataFrame) -> dict[str, float]` — converte listas já ordenadas em run de `ir_measures` com score `-posicao`; calcula `P(rel=1)@10, R(rel=1)@10, RR(rel=1)@10, nDCG@10`, × 100
  - `sem_relevantes(qrels: DataFrame, consultas: Iterable[str]) -> list[str]` — consultas sem nenhuma nota > 0 no gabarito (inclui as ausentes dele), na ordem de entrada; alimenta `results/avisos.txt`
  - `avaliar(configs: list[tuple[modo, modelo]]) -> pd.DataFrame` — grava `results/metricas.csv`
- **Notas**: consultas sem relevante julgado ficam fora da média de R@10 e entram em `results/avisos.txt`.
  - Médias calculadas pelo projeto sobre as chaves de `rankings`, a partir dos valores por consulta de `ir_measures.iter_calc`: o `ir_measures` omite consultas ausentes do gabarito e preenche com 0 as que só estão no gabarito, então `calc_aggregate` daria outra média. Quem chama passa em `rankings` exatamente as consultas do grupo, inclusive as de lista vazia.
  - Consulta sem relevante julgado entra em P@10, MRR@10 e nDCG@10 com 0. A spec só define a exclusão em R@10; foi adotada a regra mínima (lacuna de precisão da spec). Média sem nenhuma consulta elegível vale `NaN`.
  - Posição = índice + 1 na lista recebida (só a ordem e `.documento_id` são lidos). O score original não é tocado.
  - `RR@10` é calculado pelo provedor `msmarco` do `ir_measures` 0.4.3, porque o `pytrec_eval` não aceita corte em RR. As outras três medidas usam `pytrec_eval`. O `msmarco` desempata por doc_id crescente; o trec_eval, por docno decrescente. O score `-posicao` torna os dois irrelevantes.
  - **Ganho do nDCG (conferido em 2026-12-21)**: o artigo do JurisTCU (arXiv 2503.08379, v1 e v2, seção 4.2) só diz que documentos com nota diferente de 0 são relevantes em algum grau. Não informa a ferramenta (trec_eval, pytrec_eval, ir_measures ou outra) nem a fórmula de ganho do nDCG@10; o cartão do dataset no Hugging Face também não. Mantido o ganho linear igual à nota (padrão do trec_eval/`ir_measures`) como premissa não confirmada; se o artigo usou ganho exponencial (2^nota − 1), o nDCG@10 do projeto não é diretamente comparável. No caso conhecido a diferença é 11,73 contra 10,38.
  - **Formatos de saída (T16)**: `avaliar(configs=(("lexical", "-"), ("densa", "e5-base")))` lê `consulta` e `qrel` do banco e chama `busca.lexical`/`busca.densa` com `k=10` numa só conexão. `results/metricas.csv`: UTF-8, separador `,`, cabeçalho `modo,modelo,grupo,n_consultas,P@10,R@10,MRR@10,nDCG@10`, uma linha por (config, grupo) na ordem das configs e G1, G2, G3; valores × 100 arredondados com `round(v, 1)` do Python e separador decimal `.` (ex.: `27.5`, `100.0`). Média `NaN` (grupo sem consulta elegível) é gravada como célula vazia (lacuna de precisão da spec). `results/avisos.txt`: UTF-8, uma linha `<consulta_id>\t<grupo>` por consulta sem relevante julgado, na ordem `grupo, id`; arquivo vazio quando não há avisos (lacuna de precisão da spec).
- **Ordem avaliada**: o score sintético só existe na conversão para o avaliador; os scores originais permanecem na busca/API. Isso impede que o desempate interno por docno do [trec_eval](https://github.com/usnistgov/trec_eval/blob/master/form_res_rels.c) inverta a ordem crescente de IDs do projeto. Testar `[A, B]` empatados, com apenas A relevante, diretamente e pelo comando `avaliar`.

### cli

- **Purpose**: Comandos `ingerir`, `embeddar`, `avaliar`.
- **Location**: `src/projeto_b/__main__.py`
- **Interfaces**: `python -m projeto_b ingerir [--modelos e5-base]`, `embeddar --modelo e5-base [--batch-size 32] [--regenerar]`, `avaliar`
- **Dependencies**: `argparse` (stdlib)

---

## Data Models

```sql
-- sql/schema.sql
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS unaccent;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_ts_config WHERE cfgname = 'pt_unaccent') THEN
    CREATE TEXT SEARCH CONFIGURATION pt_unaccent (COPY = portuguese);
    ALTER TEXT SEARCH CONFIGURATION pt_unaccent
      ALTER MAPPING FOR hword, hword_part, word WITH unaccent, portuguese_stem;
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS documento (
  id          text PRIMARY KEY,
  numacordao  text,
  anoacordao  int,
  area        text,
  tema        text,
  subtema     text,
  enunciado   text NOT NULL,
  excerto     text,
  tsv tsvector GENERATED ALWAYS AS
      (to_tsvector('pt_unaccent', coalesce(enunciado, '') || ' ' || coalesce(excerto, ''))) STORED
);
CREATE INDEX IF NOT EXISTS documento_tsv_gin ON documento USING gin (tsv);

CREATE TABLE IF NOT EXISTS consulta (
  id     text PRIMARY KEY,
  grupo  text NOT NULL CHECK (grupo IN ('G1', 'G2', 'G3')),
  texto  text NOT NULL
);

CREATE TABLE IF NOT EXISTS qrel (
  consulta_id  text REFERENCES consulta(id),
  documento_id text REFERENCES documento(id),
  nota         smallint NOT NULL CHECK (nota BETWEEN 0 AND 3),
  PRIMARY KEY (consulta_id, documento_id)
);

CREATE TABLE IF NOT EXISTS trecho (
  id           text PRIMARY KEY,           -- "<documento_id>:<ordem>"
  documento_id text NOT NULL REFERENCES documento(id) ON DELETE CASCADE,
  ordem        int  NOT NULL,
  texto        text NOT NULL,
  n_palavras   int  NOT NULL
);
CREATE INDEX IF NOT EXISTS trecho_documento ON trecho (documento_id);

-- uma por modelo, criada por db.criar_tabela_emb(slug, dim):
-- CREATE TABLE IF NOT EXISTS emb_<slug> (
--   trecho_id text PRIMARY KEY REFERENCES trecho(id) ON DELETE CASCADE,
--   vetor     vector(<dim>) NOT NULL
-- );
-- CREATE INDEX IF NOT EXISTS emb_<slug>_hnsw ON emb_<slug>
--   USING hnsw (vetor vector_cosine_ops) WITH (m = 16, ef_construction = 64);
```

O grupo da consulta (G1/G2/G3) vem de `query.csv`; se o arquivo não tiver a coluna, a T5 deriva da faixa de IDs documentada no artigo e registra a regra aqui.

**Regra do grupo (T5)**: `query.csv` não tem coluna de grupo; a coluna `SOURCE` o identifica, conforme o README do dataset: `"search log"` → G1 (consultas reais), `"expression from LLM question"` → G2 (palavras-chave sintéticas), `"LLM"` → G3 (perguntas completas). Na revisão fixada isso coincide com os IDs 1–50, 51–100 e 101–150. `SOURCE` desconhecido levanta `DadosInvalidos`.

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| -------------- | -------- | ----------- |
| IDs ou notas inválidos no gabarito | `DadosInvalidos` antes de qualquer escrita | Exit ≠ 0 com contagem e até 20 exemplos |
| Falha de rede no download | Exceção do `huggingface_hub` propagada com URL; `.part` removido | Exit ≠ 0; rodar de novo retoma |
| `DATABASE_URL` ausente | `config.database_url()` levanta erro claro | Exit ≠ 0, "DATABASE_URL não definida" |
| Slug de modelo desconhecido | `KeyError` em `modelos.tabela` vira mensagem com slugs válidos | Exit ≠ 0 |
| Cache sem identidade ou incompatível | `CacheIncompativel` antes de reutilizar vetores | Exit ≠ 0; instrução de regeneração explícita |
| Falha em uma escrita da ingestão | Rollback da transação única | Banco mantém a carga anterior completa |
| Consulta vazia | Retorno `[]` sem tocar no banco/modelo | Lista vazia |

---

## Risks & Concerns

| Concern | Location (file:line) | Impact | Mitigation |
| ------- | -------------------- | ------ | ---------- |
| e5-base em CPU pode levar dezenas de minutos para todos os trechos | `embeddings.gerar` | Atraso da primeira carga | Cache por sha1; `embeddar` roda no Colab; logar trechos/s para estimar |
| `plainto_tsquery` com palavras hifenizadas pode gerar operador `<->` em vez de `&`, que o `replace` não converte | `sql/busca_lexical.sql` | Termo hifenizado vira frase obrigatória | Teste de integração com termo hifenizado; se falhar, montar o tsquery no Python a partir de `to_tsvector` dos termos |
| Nome de tabela dinâmico no SQL | `busca.densa`, `db.criar_tabela_emb` | Injeção de SQL se o slug vier do usuário | O nome só sai de `modelos.tabela(slug)`, que valida contra `MODELOS` |
| Gabarito usa IDs que podem não bater com `doc.csv` | `dados.validar` | Métricas erradas | Checagem obrigatória (RF01.3) |
| Construção do HNSW é não determinística | `db.criar_tabela_emb` | Métricas densas podem variar na 2ª casa entre reconstruções | Documentar no README; recall medido contra busca exata (feature 02) |

---

## Tech Decisions (only non-obvious ones)

| Decision | Choice | Rationale |
| -------- | ------ | --------- |
| Configuração full-text | `pt_unaccent` (cópia de `portuguese` com `unaccent` antes do stemmer) | Busca sem acento (RNF04) com índice GIN e coluna gerada imutável |
| OU entre termos | `replace(plainto_tsquery(...)::text, '&', '\|')::tsquery` | Mantém stemming e stopwords do Postgres sem parser próprio |
| Agregação densa | Máximo da similaridade dos trechos | PRD: "agregados por documento pelo melhor trecho" |
| Métricas | `ir_measures` em vez de código próprio | Mesma convenção do trec_eval usada em artigos de RI; teste com caso conhecido garante a leitura certa |
| Formato do cache | Um parquet por modelo | Evita dezenas de milhares de arquivos; lido inteiro em memória (~40 mil × 1024 floats ≈ 160 MB no pior caso) |

Decisões de projeto: ver AD-003, AD-004, AD-006, AD-007 em `.specs/STATE.md`.
