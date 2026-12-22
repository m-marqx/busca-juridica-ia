# Projeto B — busca semântica em jurisprudência do TCU

Buscador da jurisprudência selecionada do Tribunal de Contas da União que entende perguntas em linguagem natural e responde citando os acórdãos usados. A qualidade da busca é medida com o gabarito público do [JurisTCU](https://huggingface.co/datasets/LeandroRibeiro/JurisTCU) e comparada com os resultados publicados no [artigo do dataset](https://arxiv.org/abs/2503.08379).

> **Status:** em desenvolvimento. A feature 01 está concluída e a 02 está em andamento; as specs estão em [`.specs/`](.specs/).

## O que vai ter

- Busca lexical (full-text do PostgreSQL), densa (pgvector + HNSW) e híbrida (Reciprocal Rank Fusion).
- Comparação de modelos de embedding: multilingual-e5-base, bge-m3 e um modelo da Jina AI.
- Avaliação com P@10, R@10, MRR@10, nDCG@10 e Judged@10 por grupo de consulta, recall do HNSW e latência.
- RAG com citações verificáveis e recusa quando não há base.
- API FastAPI, Docker Compose e interface web opcional.

## Specs

| Feature | Conteúdo | Requisitos do PRD |
| ------- | -------- | ----------------- |
| [01-fundacao](.specs/features/01-fundacao/) | Ingestão, fatiamento, embeddings e5-base, índices, buscas lexical e densa, primeira tabela de métricas | RF01, RF02, RF03, RF05, RF06, RF07, RF09, RNF04, RNF05 |
| [02-comparacao-modelos](.specs/features/02-comparacao-modelos/) | bge-m3, Jina, busca híbrida, BM25 de referência, Judged@10, latência, recall do HNSW, análise de erros | RF03, RF04, RF08, RF09, RF10 |
| [03-rag](.specs/features/03-rag/) | Respostas citadas via OpenRouter, avaliação das citações e da recusa | RF11, RF12 |
| [04-api-entrega](.specs/features/04-api-entrega/) | API, Docker Compose, latência publicada, README final | RF13, RF14, RNF01, RNF02, RNF03, RNF05, RNF06 |
| [05-opcionais](.specs/features/05-opcionais/) | Filtros, reranqueamento, interface Next.js | RF15, RF16, RF17 |

Decisões de projeto: [`.specs/STATE.md`](.specs/STATE.md).

## Gerar embeddings localmente

O ambiente padrão roda em CPU e precisa só do [uv](https://docs.astral.sh/uv/):

```
uv sync
uv run python -m projeto_b embeddar --modelo bge-m3
```

`embeddar` baixa o corpus e grava `data/cache/emb/<modelo>.parquet`, sem usar o banco. Se for interrompido, rode de novo: só o que falta é codificado.

### GPU NVIDIA (opcional)

O `uv.lock` fixa o PyTorch de CPU, e um `uv sync` ou `uv run` comum o reinstala. Por isso a versão CUDA fica em um ambiente separado, usado com `--no-sync`. O CUDA 13 exige [driver NVIDIA 580 ou mais novo](https://docs.nvidia.com/deploy/cuda-compatibility/minor-version-compatibility.html).

No PowerShell:

```powershell
$env:UV_PROJECT_ENVIRONMENT = ".venv-cuda"
uv sync --locked --no-install-package torch
uv pip install --python .venv-cuda --index-url https://download.pytorch.org/whl/cu132 "torch==2.16.0"
uv run --no-sync python -m projeto_b embeddar --modelo bge-m3
```

No bash, troque a primeira linha por `export UV_PROJECT_ENVIRONMENT=.venv-cuda`. A variável vale só para o terminal atual. Enquanto ela estiver definida, use `--no-sync` em todo `uv run`, inclusive no `ingerir`. A versão do PyTorch deve ser a mesma do `uv.lock`.

Sem GPU local, o notebook [`gerar_embeddings_colab.ipynb`](notebooks/gerar_embeddings_colab.ipynb) gera o parquet do bge-m3 no Colab.

### Escolha do dispositivo

Na primeira geração de cada modelo, o comando mede até 32 textos na CPU e na GPU e usa o mais rápido. A decisão fica em `data/cache/dispositivos/` e é refeita quando mudam o hardware, o lote ou as versões. Se a GPU não estiver disponível ou falhar, a geração segue na CPU.

Medianas para os mesmos 32 textos no Windows, com uma RTX 3070 de 8 GB:

| Modelo | Lote | CPU | GPU | CPU/GPU |
| ------ | ---- | --- | --- | ------- |
| e5-base | 32 | 6.331,8 ms | 337,2 ms | 18,78x |
| bge-m3 | 16 | 14.755,8 ms | 1.000,7 ms | 14,75x |

Opções de `embeddar`:

| Opção | Efeito |
| ----- | ------ |
| `--modelo` | `e5-base` (padrão) ou `bge-m3` |
| `--dispositivo auto\|cpu\|cuda` | `auto` (padrão) usa a medição; `cpu` e `cuda` valem só para a execução e não mudam a preferência |
| `--batch-size N` | Tamanho do lote (padrão: 32). Em um teste, o bge-m3 usou até 3,2 GB de memória da GPU com lote 16 e 4,1 GB com lote 32 |
| `--comparar-dispositivos` | Só refaz a medição, sem gerar vetores |
| `--regenerar` | Descarta o cache e começa outro |

### Carregar no banco

Com o PostgreSQL no ar (`docker compose up -d`) e `DATABASE_URL` definida como em [`.env.example`](.env.example), `--modelos` recebe a lista separada por vírgula:

```
uv run python -m projeto_b ingerir --modelos e5-base,bge-m3
```

Vetores que já estão no cache não são recodificados. Os que faltam são gerados nesse comando, que também aceita `--dispositivo`.

## BM25 de referência

O modo `bm25` da avaliação usa a biblioteca [`bm25s`](https://github.com/xhluca/bm25s) para interpretar os números do [artigo do JurisTCU](https://arxiv.org/html/2503.08379v1). Ele não é uma reprodução exata do BM25 publicado: o artigo informa os parâmetros e os campos, mas não o preparo do texto.

| Item | Neste projeto | No artigo (seções 4.1.1 e 4.1.3) |
| ---- | ------------- | -------------------------------- |
| `k1` e `b` | 1,2 e 0,75, passados explicitamente | Confirmado |
| Campos indexados | ENUNCIADO e EXCERTO | Confirmado |
| Junção dos campos | Um texto só, com o mesmo peso | Não informado |
| Variante do BM25 | `method="lucene"` do `bm25s` | Não informado; o motor de busca também não |
| HTML do dataset | Removido na leitura dos CSVs | Não informado |
| Separação em termos | Sequências de letras, dígitos e `_`, inclusive de um caractere: `8.666/93` vira `8`, `666` e `93` | Não informado |
| Maiúsculas | Convertidas em minúsculas | Não informado |
| Stopwords | Removidas: as 207 da lista em português do `bm25s`, que inclui "não" | Não informado |
| Stemming | Nenhum: "licitação" e "licitações" são termos distintos | Não informado |
| Acentos | Preservados: "licitacao" não encontra "licitação". Isso afeta 3 dos 836 termos das 150 consultas. O texto passa só pela forma Unicode NFC | Não informado |

Consultas e documentos passam pela mesma tokenização. Um documento sem nenhum termo da consulta não aparece no resultado, e empates saem por `documento_id` crescente.

O índice fica em `data/cache/bm25/`. Ele é refeito quando mudam o corpus, a tokenização, os parâmetros ou a versão do `bm25s`, e também quando algum arquivo está ausente ou danificado.

## Dados e licença

Os dados vêm do JurisTCU (Fernandes et al.), publicado sob [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Os arquivos não são versionados neste repositório; um comando os baixa. Decisões e atos oficiais não têm proteção de direito autoral (Lei 9.610/1998, art. 8º, IV).

Este projeto não dá aconselhamento jurídico e não substitui a pesquisa oficial de jurisprudência do TCU.
