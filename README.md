# Projeto B — busca semântica em jurisprudência do TCU

Buscador da jurisprudência selecionada do Tribunal de Contas da União que entende perguntas em linguagem natural e responde citando os acórdãos usados. A qualidade da busca é medida com o gabarito público do [JurisTCU](https://huggingface.co/datasets/LeandroRibeiro/JurisTCU) e comparada com os resultados publicados no [artigo do dataset](https://arxiv.org/abs/2503.08379).

> **Status:** em desenvolvimento. As features 01, 02 e 03 estão implementadas. As revisões manuais [do gabarito](#revisão-manual-do-gabarito) e [das respostas do RAG](#revisão-manual-das-respostas) estão concluídas. As specs estão em [`.specs/`](.specs/).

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
| `--modelo` | `e5-base` (padrão), `bge-m3` ou `jina` (veja [Modelo da Jina](#modelo-da-jina-opcional)) |
| `--dispositivo auto\|cpu\|cuda` | `auto` (padrão) usa a medição; `cpu` e `cuda` valem só para a execução e não mudam a preferência |
| `--batch-size N` | Tamanho do lote (padrão: 32). Em um teste, o bge-m3 usou até 3,2 GB de memória da GPU com lote 16 e 4,1 GB com lote 32 |
| `--comparar-dispositivos` | Só refaz a medição, sem gerar vetores |
| `--regenerar` | Descarta o cache e começa outro |

### Modelo da Jina (opcional)

A busca não precisa de chave de API. O modelo da Jina AI entra só na comparação, com `JINA_API_KEY` e `JINA_MODEL` definidas no ambiente. A rodada publicada usa o `jina-embeddings-v4` com vetores reduzidos a 1.024 dimensões; o padrão dele é 2.048, acima do limite do índice HNSW do pgvector.

```
uv run python -m projeto_b embeddar --modelo jina --estimar
uv run python -m projeto_b embeddar --modelo jina --confirmar
```

O primeiro comando codifica 200 trechos e estima os tokens do corpus inteiro. O segundo gera os vetores e gasta tokens da conta. Sem `--confirmar`, nada é gerado.

Cada lote é gravado ao terminar, e rodar de novo retoma do ponto em que parou. Isso importa em chaves com limite baixo: com 100.000 tokens por minuto, a API recusa parte dos lotes, e o comando pode sair com erro várias vezes antes de terminar o corpus.

### Carregar no banco

Com o PostgreSQL no ar (`docker compose up -d`) e `DATABASE_URL` definida como em [`.env.example`](.env.example), `--modelos` recebe a lista separada por vírgula:

```
uv run python -m projeto_b ingerir --modelos e5-base,bge-m3
```

Vetores que já estão no cache não são recodificados. Os que faltam são gerados nesse comando, que também aceita `--dispositivo`. A exceção é a Jina: a ingestão só aceita o cache completo e nunca chama a API.

Se o banco já tem o modelo com outra configuração, ou uma tabela de origem desconhecida, o comando para e mostra o que fazer. `--substituir-modelo` autoriza a troca.

## Avaliar

```
uv run python -m projeto_b avaliar --modelos e5-base,bge-m3
```

O comando roda as 150 consultas do gabarito em cada modo e grava os relatórios em `data/resultados/`, que fica fora do git. A pasta [`results/`](results/) guarda a versão publicada, copiada à mão, e nenhum comando a altera.

| Opção | Efeito |
| ----- | ------ |
| `--modelos a,b` | Restringe a avaliação a esses modelos. Sem a opção, entram todos os carregados, inclusive a Jina, que chama a API a cada consulta |
| `--hnsw` | Mede também o recall do índice HNSW contra a busca exata e indica o `ef_search` de cada modelo |
| `--revisao` | Cria ou retoma a revisão manual dos documentos sem julgamento |

| Arquivo | Conteúdo |
| ------- | -------- |
| `metricas.csv` | P@10, R@10, MRR@10, nDCG@10 e Judged@10 por modo, modelo e grupo de consultas |
| `latencia.csv` | p50 e p95 por modo e modelo, com a codificação da consulta na CPU |
| `hnsw_recall.csv` | Recall médio e mínimo e p95 por `ef_search` (com `--hnsw`) |
| `comparacao.md` | nosso nDCG@10 ao lado dos números do artigo |
| `avisos.txt` | Modelos pulados, avisos do HNSW e contagens da revisão do gabarito |

### Revisão manual do gabarito

Um documento sem julgamento no gabarito conta como irrelevante. Para saber quanto isso pesa, `--revisao` sorteia 20 consultas da configuração com menor Judged@10 e grava em `data/revisoes/julgados/<id>/` o arquivo `revisao_julgados.csv`, com os documentos do top 10 que ninguém julgou.

Preencha `nota_manual` com 0 a 3, sem mudar as outras colunas, e rode o mesmo comando de novo. O texto de cada consulta está em `manifesto.json`, na mesma pasta. O resumo vai para `avisos.txt`; as notas individuais nunca são publicadas.

Na revisão publicada em [`results/avisos.txt`](results/avisos.txt), 74 das 184 notas são positivas (40,2%). O número vale só para a busca lexical, a de menor Judged@10, nas 20 consultas sorteadas.

**Essas notas foram atribuídas por um LLM (Claude Opus 5.6) em 2026-12-22, a pedido do autor, e depois revisadas pelo autor, que mudou algumas.** Elas são separadas das notas do JurisTCU, que o artigo descreve como geradas pelo GPT-4 e revisadas por um especialista. As métricas deste projeto usam só as notas do JurisTCU.

## Perguntas com resposta citada (RAG)

`rag.responder` busca cinco documentos, pede a resposta a um LLM gratuito do [OpenRouter](https://openrouter.ai/) e devolve o texto com as citações `[n]` ligadas aos acórdãos. Se os documentos não sustentam uma resposta, devolve uma recusa fixa. O endpoint HTTP vem na feature 04.

A busca é a densa com bge-m3. A pergunta é codificada na GPU quando a CUDA funciona, e na CPU quando não: 9,3 ms contra 61,6 ms por consulta (p50) em uma RTX 3070. As duas recuperaram os mesmos cinco documentos nas 60 perguntas da avaliação.

> **Privacidade:** a pergunta e os trechos recuperados vão para o provedor do modelo no OpenRouter, que pode registrar o conteúdo nas variantes gratuitas. Não envie dados pessoais nem sigilosos.

Defina `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` e, para ter um reserva, `OPENROUTER_MODEL_FALLBACK`, como em [`.env.example`](.env.example). Só identificadores terminados em `:free` são aceitos. O reserva entra quando o principal responde 429 ou 5xx, fica 60 s sem enviar dados ou perde a conexão.

### Avaliar as respostas

```
uv run python -m projeto_b avaliar-rag
uv run python -m projeto_b avaliar-rag --modelo-llm fallback
```

O comando responde as 50 consultas do G3 e [10 perguntas fora do domínio](tests/fixtures/fora_dominio.json) com um só modelo, sem trocar para o reserva. Cada resposta é gravada ao chegar em `data/revisoes/rag/`. Se o limite do modelo acabar, ele para com código 2, e rodar de novo continua de onde parou. As métricas saem em `data/resultados/rag_metricas.csv`.

| Modelo | Precisão das citações | Citações não julgadas | Respostas sem citação | Recusas no G3 | Recusas fora do domínio |
| ------ | ---: | ---: | ---: | ---: | ---: |
| `nvidia/nemotron-3.5-super-vl:free` (principal) | 77,8% | 21,0% | 0,0% | 0,0% | 10/10 |
| `nvidia/nemotron-3-ultra-550b-a55b:free` (reserva) | 81,1% | 18,9% | 0,0% | 0,0% | 10/10 |

- **Precisão das citações** é a parte das citações cujo documento tem nota 2 ou 3 no gabarito. Um documento que ninguém julgou conta como errado, então o número tende a subestimar a qualidade.
- **A métrica não lê a resposta.** Ela diz se o documento citado é relevante para a pergunta, não se ele sustenta a frase. Isso depende da revisão manual.
- Rodadas de 2026-12-22, com consultas na GPU. Tabela completa: [`rag_metricas.csv`](results/rag_metricas.csv).

### Revisão manual das respostas

`avaliar-rag --revisao` sorteia 30 respostas do G3 e grava em `data/revisoes/rag/` a planilha `rag_revisao.csv` e um arquivo `.md` com os documentos que o modelo recebeu. Preencha `fiel` e `citacoes_corretas` com `s` ou `n` e rode o mesmo comando de novo: os percentuais entram em `rag_metricas.csv`.

Na revisão das 30 respostas do modelo principal:

- **Fiéis:** 23 de 30 (76,7%). Tudo o que a resposta afirma está nos documentos recebidos.
- **Citações corretas:** 20 de 30 (66,7%). Cada citação da resposta sustenta a afirmação que acompanha.

As notas são do autor deste projeto. Depois, a pedido do autor, um LLM (Claude) releu a revisão e corrigiu o texto de 9 observações, sem mudar nenhuma nota. As respostas do modelo reserva não foram revisadas, por isso os dois percentuais dele estão vazios em `rag_metricas.csv`.

## Resultados

nDCG@10 × 100 por grupo de consultas do JurisTCU:

| Busca | Modelo | G1 | G2 | G3 | p50 | p95 |
| ----- | ------ | ---: | ---: | ---: | ---: | ---: |
| Lexical (PostgreSQL) | - | 8,4 | 15,1 | 11,7 | 76 ms | 392 ms |
| BM25 de referência | - | 28,2 | 56,1 | 53,0 | 0,4 ms | 0,8 ms |
| Densa | e5-base | 28,6 | 46,5 | 51,3 | 37 ms | 41 ms |
| Híbrida | e5-base | 20,4 | 36,6 | 36,8 | 126 ms | 306 ms |
| Densa | bge-m3 | **43,3** | **60,1** | **63,7** | 77 ms | 85 ms |
| Híbrida | bge-m3 | 25,7 | 39,8 | 40,8 | 170 ms | 339 ms |
| Densa | Jina v4, 1.024 dimensões | 28,7 | 46,8 | 54,3 | 660 ms | 9.166 ms |
| Híbrida | Jina v4, 1.024 dimensões | 19,3 | 37,3 | 36,4 | 606 ms | 1.092 ms |
| Artigo: BM25 | - | 27,5 | 51,1 | 53,3 | | |
| Artigo: OpenAI.large | - | 47,3 | 61,8 | 60,8 | | |

Tabelas completas: [métricas](results/metricas.csv), [latência](results/latencia.csv), [comparação com o artigo](results/comparacao.md) e [recall do HNSW](results/hnsw_recall.csv).

- **Meta mínima atingida.** A densa com bge-m3 passa os 27,5 do BM25 do artigo no G1.
- **A híbrida perde para a densa.** A fusão dá o mesmo peso à busca lexical do PostgreSQL, que é fraca nesse corpus. O notebook [`analise_erros.ipynb`](notebooks/analise_erros.ipynb) detalha.
- **O recall do HNSW fica abaixo da meta de 95%.** Com o maior `ef_search` testado (400), é de 89,9% no e5-base, 94,8% no bge-m3 e 94,4% na Jina. Os três usam 400, e o aviso está em [`avisos.txt`](results/avisos.txt). A latência do índice quase não muda entre 40 e 400.
- **O modelo comercial fica atrás do bge-m3.** Reduzido a 1.024 dimensões, o `jina-embeddings-v4` tem resultado próximo ao do e5-base. A dimensão completa não foi medida.
- **A latência da Jina depende da rede.** Ela inclui a chamada à API e as esperas das novas tentativas. O p95 da densa foi de 1,8 s em uma rodada e 9,2 s na publicada. As métricas da Jina também mudam um pouco entre execuções, porque a API não devolve vetores idênticos para o mesmo texto: até 0,2 ponto no nDCG@10 e 1,1 no MRR@10.
- **Comparação com o artigo.** O artigo não informa a fórmula de ganho do nDCG. Aqui o ganho é linear, igual à nota, então diferenças pequenas podem vir daí.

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
