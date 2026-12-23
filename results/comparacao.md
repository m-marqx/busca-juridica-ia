# nDCG@10 por grupo: projeto e artigo

Valores de nDCG@10 × 100 (de 0 a 100), média das consultas de cada grupo.

Linhas `artigo`: JurisTCU, [arXiv:2503.08379v2](https://arxiv.org/abs/2503.08379v2), Tabelas 5 (G1), 6 (G2) e 7 (G3).

Modelo `jina`: vetores do `jina-embeddings-v4` reduzidos a 1024 dimensões.

| origem | método | modelo | G1 | G2 | G3 |
| --- | --- | --- | ---: | ---: | ---: |
| projeto | lexical | - | 8.4 | 15.1 | 11.7 |
| projeto | bm25 | - | 28.2 | 56.1 | 53.0 |
| projeto | densa | e5-base | 28.6 | 46.5 | 51.3 |
| projeto | hibrida | e5-base | 20.4 | 36.6 | 36.8 |
| projeto | densa | bge-m3 | 43.3 | 60.1 | 63.7 |
| projeto | hibrida | bge-m3 | 25.7 | 39.8 | 40.8 |
| projeto | densa | jina | 28.7 | 46.8 | 54.3 |
| projeto | hibrida | jina | 19.3 | 37.3 | 36.4 |
| projeto | hibrida+rerank | e5-base | 39.0 | 57.9 | 60.8 |
| artigo | BM25 (baseline) | - | 27.5 | 51.1 | 53.3 |
| artigo | BM25.dT5q | - | 38.5 | 54.6 | 55.6 |
| artigo | BM25.Syn(GPT3.5) | - | 30.1 | 54.4 | 54.6 |
| artigo | BM25.Syn(GPT4o) | - | 29.7 | 53.6 | 55.2 |
| artigo | BM25.Syn(Llama3) | - | 30.8 | 53.0 | 54.1 |
| artigo | BM25.dT5q.Syn(GPT35) | - | 40.4 | 56.6 | 55.7 |
| artigo | BM25.dT5q.Syn(GPT4o) | - | 39.2 | 56.3 | 56.4 |
| artigo | BM25.dT5q.Syn(Llama3) | - | 40.2 | 56.5 | 56.4 |
| artigo | BERT.pt.TCU | - | 5.6 | 13.4 | 28.8 |
| artigo | BERT.pt.large | - | 8.3 | 18.7 | 28.9 |
| artigo | BERT.pt.large.legal | - | 22.6 | 38.5 | 46.0 |
| artigo | BERT.ml | - | 16.1 | 31.5 | 45.2 |
| artigo | OpenAI.small | - | 44.5 | 58.8 | 60.9 |
| artigo | OpenAI.large | - | 47.3 | 61.8 | 60.8 |

## Efeito do rerank por grupo

Híbrida com rerank menos híbrida sem rerank, com o mesmo modelo e as mesmas consultas. No nDCG@10 × 100, positivo é ganho e negativo é perda; no p95, positivo é busca mais lenta e negativo é mais rápida.

Diferenças entre os valores arredondados de `metricas.csv` e entre os p95 de cada modo em `latencia_por_grupo.csv`.

Os números são do `e5-base`. O padrão da API é outro: a busca densa com `bge-m3`, sem rerank.

| grupo | diferença de nDCG@10 | diferença de p95 (ms) |
| --- | ---: | ---: |
| G1 | +18.6 | +3517.93 |
| G2 | +21.3 | +3198.94 |
| G3 | +24.0 | +2899.45 |
