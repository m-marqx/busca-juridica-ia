# Avaliação: comandos e referência

Os resultados estão no [README](../README.md#resultados). Este documento traz os comandos, as opções e os detalhes do método.

## Métricas da busca

```
uv run python -m projeto_b avaliar --modelos e5-base,bge-m3
```

O comando roda as 150 consultas do gabarito em cada modo e grava os relatórios em `data/resultados/`, que fica fora do git. Dentro do Compose, use `docker compose exec api python` no lugar de `uv run python`. A pasta [`results/`](../results/) guarda a versão publicada, copiada à mão, e nenhum comando a altera.

| Opção | Efeito |
| ----- | ------ |
| `--modelos a,b` | Restringe a avaliação a esses modelos. Sem a opção, entram todos os carregados, inclusive a Jina, que chama a API a cada consulta |
| `--hnsw` | Mede também o recall do índice HNSW contra a busca exata e indica o `ef_search` de cada modelo |
| `--revisao` | Cria ou retoma a revisão manual dos documentos sem julgamento |
| `--rerank` | Mede também a híbrida do e5-base com rerank por cross-encoder na CPU e a compara, por grupo, com a híbrida sem rerank. Exige o e5-base em `--modelos` |

| Arquivo | Conteúdo |
| ------- | -------- |
| `metricas.csv` | P@10, R@10, MRR@10, nDCG@10 e Judged@10 por modo, modelo e grupo de consultas |
| `latencia.csv` | p50 e p95 por modo e modelo, com a codificação da consulta na CPU |
| `latencia_por_grupo.csv` | p50 e p95 da híbrida do e5-base com e sem rerank, por grupo (com `--rerank`) |
| `hnsw_recall.csv` | Recall médio e mínimo e p95 por `ef_search` (com `--hnsw`) |
| `comparacao.md` | nosso nDCG@10 ao lado dos números do artigo e, com `--rerank`, as diferenças por grupo |
| `avisos.txt` | Modelos pulados, avisos do HNSW e contagens da revisão do gabarito |

## Rerank e filtros

```
uv run python -m projeto_b avaliar --modelos e5-base,bge-m3 --rerank
uv run python scripts/medir_filtros.py
```

`--rerank` acrescenta a `metricas.csv` e a `latencia.csv` as linhas `hibrida+rerank` e não muda as da grade base. O resultado publicado está em [`comparacao.md`](../results/comparacao.md#efeito-do-rerank-por-grupo) e [`latencia_por_grupo.csv`](../results/latencia_por_grupo.csv).

- **Os números do rerank são do e5-base.** O padrão da API é outro: a busca densa com bge-m3, sem rerank.
- **Uma rodada, uma máquina.** A medição é de 2026-12-22, na CPU do Intel Core i9-14900K da [seção de latência do README](../README.md#latência), sem outra carga pesada. As métricas da grade base saíram iguais às publicadas; a Jina não foi medida de novo.
- **Compare os tempos em `latencia_por_grupo.csv`.** Ele traz a híbrida com e sem rerank na mesma rodada. Em `latencia.csv`, a linha `hibrida` vem de uma rodada anterior à da linha `hibrida+rerank`.
- **O cache frio aumenta o p95 da densa.** Na rodada do rerank, o da densa sem filtros foi de 192 ms com e5-base e 341 ms com bge-m3, contra 41 e 85 ms na publicada. Duas passadas seguidas repetiram o efeito: 223 e 381 ms na primeira, 44 e 82 ms na segunda. A híbrida de cada modelo é medida depois da densa, já com o índice em cache.

`scripts/medir_filtros.py` mede a busca densa com bge-m3, na CPU, com as mesmas 150 consultas e um filtro por vez. Ele grava `latencia_filtros.csv` em `data/resultados/` e roda só fora do contêiner, porque a imagem da API não traz `scripts/`. Com filtro, a busca é exata em todos os trechos elegíveis e não usa o HNSW, então o custo cresce com o número de documentos que o filtro aceita. Estes tempos não substituem os da busca sem filtros, em `latencia.csv`:

| Filtro | Documentos | p50 | p95 |
| ------ | ---: | ---: | ---: |
| `area=Desestatização` | 153 (1,0%) | 70 ms | 77 ms |
| `ano_de=2003` | 15.838 (98,7%) | 301 ms | 324 ms |

Os valores exatos estão em [`latencia_filtros.csv`](../results/latencia_filtros.csv).

## Revisão manual do gabarito

Um documento sem julgamento no gabarito conta como irrelevante. Para saber quanto isso pesa, `--revisao` sorteia 20 consultas da configuração com menor Judged@10 e grava em `data/revisoes/julgados/<id>/` o arquivo `revisao_julgados.csv`, com os documentos do top 10 que ninguém julgou.

Preencha `nota_manual` com 0 a 3, sem mudar as outras colunas, e rode o mesmo comando de novo. O texto de cada consulta está em `manifesto.json`, na mesma pasta. O resumo vai para `avisos.txt`; as notas individuais nunca são publicadas.

O resultado da revisão e a origem das notas estão no [README](../README.md#métricas-e-julgados10).

## Respostas do RAG

Defina `OPENROUTER_API_KEY`, `OPENROUTER_MODEL` e, para ter um reserva, `OPENROUTER_MODEL_FALLBACK`, como em [`.env.example`](../.env.example). Só identificadores terminados em `:free` são aceitos. No atendimento, o reserva entra quando o principal responde 429 ou 5xx, fica 60 s sem enviar dados ou perde a conexão.

```
uv run python -m projeto_b avaliar-rag
uv run python -m projeto_b avaliar-rag --modelo-llm fallback
```

O comando responde as 50 consultas do G3 e [10 perguntas fora do domínio](../tests/fixtures/fora_dominio.json) com um só modelo, sem trocar para o reserva. Cada resposta é gravada ao chegar em `data/revisoes/rag/`. Se o limite do modelo acabar, ele para com código 2, e rodar de novo continua de onde parou. As métricas saem em `data/resultados/rag_metricas.csv`.

A imagem da API não traz as perguntas fora do domínio, então `avaliar-rag` roda só fora do contêiner.

- **Precisão das citações** é a parte das citações cujo documento tem nota 2 ou 3 no gabarito. Um documento que ninguém julgou conta como errado, então o número tende a subestimar a qualidade.
- **A métrica não lê a resposta.** Ela diz se o documento citado é relevante para a pergunta, não se ele sustenta a frase. Isso depende da revisão manual.
- Rodadas de 2026-12-22, com consultas na GPU. Tabela completa: [`rag_metricas.csv`](../results/rag_metricas.csv).
- A pergunta foi codificada na GPU em 9,3 ms e, na CPU, em 61,6 ms (p50, RTX 3070). As duas recuperaram os mesmos cinco documentos nas 60 perguntas da avaliação.

## Revisão manual das respostas

`avaliar-rag --revisao` sorteia 30 respostas do G3 e grava em `data/revisoes/rag/` a planilha `rag_revisao.csv` e um arquivo `.md` com os documentos que o modelo recebeu. Preencha `fiel` e `citacoes_corretas` com `s` ou `n` e rode o mesmo comando de novo: os percentuais entram em `rag_metricas.csv`.

O resultado e a origem das notas estão no [README](../README.md#rag).

## Observações sobre a latência e a Jina

- **A latência da Jina depende da rede.** Ela inclui a chamada à API e as esperas das novas tentativas. O p95 da densa foi de 1,8 s em uma rodada e 9,2 s na publicada. As métricas da Jina também mudam um pouco entre execuções, porque a API não devolve vetores idênticos para o mesmo texto: até 0,2 ponto no nDCG@10 e 1,1 no MRR@10.
- **A latência do índice HNSW quase não muda** entre `ef_search` 40 e 400.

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
