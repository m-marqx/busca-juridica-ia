# 01 — Fundação: ingestão, índices e primeira métrica — Specification

**Status**: Implementado e verificado (2026-12-21, `validation.md`)
**PRD**: Projeto B — busca semântica em jurisprudência do TCU (RF01, RF02, RF03, RF05, RF06, RF07, RF09 parcial, RNF04 parcial)
**Scope**: Large (fatia vertical: dados → banco → busca → métrica)

## Problem Statement

A busca por palavra-chave na jurisprudência do TCU perde documentos quando o usuário usa outras palavras ou escreve uma pergunta inteira. Antes de comparar modelos ou gerar respostas, o projeto precisa de uma base reproduzível: o JurisTCU carregado no PostgreSQL, uma busca lexical e uma busca densa funcionando, e uma primeira tabela de métricas medida contra o gabarito público.

## Goals

- [x] `python -m projeto_b ingerir` carrega os 16.045 documentos, as 150 consultas e os 2.250 julgamentos no PostgreSQL, gera os trechos e os embeddings do multilingual-e5-base e cria os índices.
- [x] `python -m projeto_b avaliar` grava `results/metricas.csv` com P@10, R@10, MRR@10 e nDCG@10 para os modos lexical e densa (e5-base), por grupo G1, G2 e G3.
- [x] Testes unitários e de integração e lint com ruff rodam no CI.

## Out of Scope

| Feature | Reason |
| ------- | ------ |
| bge-m3, Jina, busca híbrida, BM25, recall do HNSW, latência, Julgados@10 | Feature 02-comparacao-modelos |
| RAG | Feature 03-rag |
| API FastAPI e serviço `api` no Docker Compose | Feature 04-api-entrega (aqui o Compose sobe só o banco) |
| Filtros, reranqueamento, interface | Feature 05-opcionais |
| Texto integral dos acórdãos, outros tribunais, legislação | Não objetivo do PRD |
| Fine-tuning | Não objetivo do PRD |

---

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --------------------- | -------------- | --------- | ---------- |
| Script inicial `projeto_b_juristcu.py` | Não encontrado na máquina; o projeto começa do zero. Se o usuário fornecer o arquivo, a T de ingestão reaproveita o que servir | O PRD cita o script como ponto de partida, mas ele não foi encontrado | n |
| Nomes das colunas de ID em `doc.csv`, `query.csv` e `qrel.csv` | Lidos do cabeçalho real na T5 e fixados em `dados.py`; o PRD só nomeia ENUNCIADO, EXCERTO, NUMACORDAO, ANOACORDAO, AREA, TEMA, SUBTEMA | Não inventar nomes de coluna | n |
| Revisão do dataset | Fixar o commit hash do repositório `LeandroRibeiro/JurisTCU` no código | Reprodutibilidade (RNF01) | y (AD-007) |
| Texto indexado no full-text | `ENUNCIADO || ' ' || EXCERTO`, sem pesos | O PRD diz "ENUNCIADO e EXCERTO indexados, como no artigo" | n |
| Relevante nas métricas binárias | Nota > 0 | PRD | y |
| Ganho do nDCG@10 | Ganho linear igual à nota (convenção do trec_eval, usada por `ir_measures`). Conferido na T15: o artigo não informa ferramenta nem fórmula de ganho (design, "avaliacao") | Precisa bater com a forma do artigo para comparar números | n |
| Escala das métricas | Valores × 100 com uma casa decimal, como no artigo | Comparação direta com 27,5 / 47,3 | y |
| Documento sem EXCERTO | Gera um único trecho só com o enunciado | Não perder documentos na busca densa | n |
| Contagem de palavras do fatiamento | Separação por espaço em branco (`str.split()`) | Simples e determinística | n |
| HTML em ENUNCIADO e EXCERTO | `dados.ler` troca tags por espaço, decodifica entidades e normaliza espaços antes de qualquer uso | O CSV real traz HTML em quase todos os excertos (AD-009) | y |
| Falha de checagem de IDs | Ingestão aborta com código ≠ 0 e lista até 20 IDs faltantes; não há modo "ignorar" | O PRD pede checagem automática; gabarito inconsistente invalida as métricas | n |

**Open questions:** none — all resolved or logged above.

---

## User Stories

### P1: Ingestão reproduzível do JurisTCU ⭐ MVP

**User Story**: Como avaliador do portfólio, quero rodar um comando que baixa e carrega o JurisTCU no PostgreSQL, para reproduzir os resultados numa máquina limpa.

**Why P1**: Sem dados no banco não existe busca nem métrica.

**Acceptance Criteria** (RF01):

1. QUANDO `ingerir` roda com o banco vazio ENTÃO o sistema DEVE baixar `doc.csv`, `query.csv` e `qrel.csv` da revisão fixada do dataset para `data/raw/` e carregar 16.045 linhas em `documento`, 150 em `consulta` (50 por grupo G1, G2, G3) e 2.250 em `qrel`.
2. QUANDO os arquivos já existem em `data/raw/` ENTÃO o sistema DEVE usar a cópia local sem baixar de novo.
3. QUANDO algum `documento_id` de `qrel.csv` não existe em `doc.csv`, ou algum `consulta_id` não existe em `query.csv`, ENTÃO o sistema DEVE abortar antes de gravar no banco, com código de saída ≠ 0, a contagem de IDs faltantes e até 20 exemplos na mensagem.
4. QUANDO uma nota do gabarito está fora de 0 a 3 ENTÃO o sistema DEVE abortar com a mesma regra do item 3.
5. QUANDO `ingerir` roda duas vezes seguidas ENTÃO as contagens das tabelas DEVEM continuar 16.045 / 150 / 2.250 (sem duplicar linhas).
6. QUANDO um documento muda ou sai da carga ENTÃO o sistema DEVE sincronizar os trechos com o conjunto atual: remover IDs antigos ausentes, invalidar vetores de textos alterados e remover vetores de trechos excluídos em todas as tabelas de embeddings.
7. QUANDO qualquer escrita da carga falha ENTÃO a atualização inteira do banco DEVE ser revertida. Download, validação e geração dos vetores DEVEM terminar antes da transação que publica documentos, gabarito, trechos e embeddings.

**Independent Test**: Conferir contagens no mini-corpus; rejeitar `qrel` adulterado; encurtar um documento de três trechos para um e verificar remoção dos dois antigos e seus vetores; simular falha na carga de vetores e conferir rollback de todas as tabelas.

---

### P1: Fatiamento com relatório de truncamento ⭐ MVP

**User Story**: Como autor, quero dividir cada excerto em janelas com o enunciado como cabeçalho, para que trechos longos caibam no limite do modelo e eu saiba quanto texto é truncado.

**Why P1**: A busca densa opera sobre trechos.

**Acceptance Criteria** (RF02):

1. QUANDO um EXCERTO tem N palavras ENTÃO o sistema DEVE gerar janelas de 220 palavras com passo de 180 (sobreposição de 40), na ordem, e a última janela DEVE terminar na última palavra do excerto.
2. QUANDO N ≤ 220 ENTÃO o sistema DEVE gerar exatamente uma janela.
3. QUANDO o EXCERTO é vazio ou nulo ENTÃO o sistema DEVE gerar um único trecho com o texto do enunciado.
4. Cada trecho DEVE ter o texto `ENUNCIADO + "\n\n" + janela`, `id = "<documento_id>:<ordem>"` com ordem a partir de 0, e `n_palavras` da janela.
5. QUANDO o fatiamento roda duas vezes sobre os mesmos dados ENTÃO os ids e textos dos trechos DEVEM ser idênticos.
6. QUANDO os embeddings de um modelo são gerados ENTÃO o sistema DEVE gravar `results/truncamento_<slug>.csv` com: total de trechos, trechos acima do limite de tokens do modelo, percentual, e máximo de tokens observado.

**Independent Test**: Testes unitários com excertos de 0, 220, 221 e 400 palavras.

---

### P1: Embeddings locais com cache ⭐ MVP

**User Story**: Como autor, quero gerar os embeddings do multilingual-e5-base uma vez e reaproveitá-los, para não pagar de novo o custo de CPU a cada ingestão.

**Why P1**: A busca densa depende deles; gerar em CPU é o maior risco de tempo do PRD.

**Acceptance Criteria** (RF03, parte e5-base):

1. QUANDO `embeddar --modelo e5-base` roda ENTÃO o sistema DEVE gravar `data/cache/emb/e5-base.parquet` com `trecho_id`, `sha1` do texto e vetor normalizado (norma L2 = 1 ± 1e-3), um por trecho. Os metadados do próprio parquet DEVEM identificar versão do formato, modelo, revisão dos pesos/tokenizer, dimensão e parâmetros de codificação (prefixos/tasks, normalização e truncamento).
2. Textos de trecho DEVEM ser codificados com o prefixo `passage: ` e consultas com `query: `.
3. QUANDO a identidade de codificação do cache é compatível e ele já tem um trecho com o mesmo `sha1` ENTÃO o sistema NÃO DEVE recalcular esse vetor. Igualdade do texto sozinha não autoriza reutilizar um cache de outro modelo ou configuração.
4. QUANDO o texto de um trecho mudou (sha1 diferente) ENTÃO o sistema DEVE recalcular só esse vetor.
5. QUANDO `embeddar` roda fora do banco (Colab/Kaggle) ENTÃO ele DEVE funcionar só com os CSVs, sem `DATABASE_URL`.
6. QUANDO `ingerir` roda ENTÃO o sistema DEVE carregar em `emb_e5_base` os vetores do cache, calculando os que faltarem.
7. QUANDO o parquet não tem os metadados exigidos ou sua identidade diverge da configuração atual ENTÃO geração e ingestão DEVEM falhar antes de reutilizar vetores, mesmo sem banco. A mensagem DEVE indicar `embeddar --modelo <slug> --regenerar`; essa flag autoriza iniciar um cache com a nova identidade, sem misturar vetores antigos.

**Independent Test**: Rodar `embeddar` duas vezes no mini-corpus e conferir que a segunda execução não codifica nada; mudar somente a identidade do modelo, mantendo texto e dimensão, e conferir a rejeição do cache.

---

### P1: Índices e buscas lexical e densa ⭐ MVP

**User Story**: Como auditor, quero buscar por palavras-chave ou por pergunta e receber os documentos mais relevantes, para achar o entendimento do TCU sem acertar as palavras exatas.

**Why P1**: É o produto.

**Acceptance Criteria** (RF05, RF06, RF07):

1. O esquema DEVE criar índice GIN sobre `documento.tsv` (tsvector com configuração `pt_unaccent`: português com stemming e sem acentos) e índice HNSW `vector_cosine_ops` em `emb_<slug>.vetor`.
2. QUANDO a consulta lexical é "licitação dispensa" ENTÃO a busca DEVE combinar os termos com OU e ordenar por `ts_rank_cd` decrescente; um documento com só "dispensa" DEVE aparecer.
3. QUANDO a consulta é "licitacao" (sem acento) ENTÃO a busca lexical DEVE retornar os mesmos documentos que "licitação".
4. QUANDO a consulta lexical só tem stopwords ou pontuação ENTÃO a busca DEVE retornar lista vazia sem erro.
5. QUANDO a busca densa roda com `n_trechos` e `k` ENTÃO o sistema DEVE pegar os `n_trechos` trechos mais próximos pelo HNSW, agrupar por documento com a maior similaridade do documento e retornar os `k` documentos de maior similaridade, sem documento repetido.
6. Empates de score DEVEM ser desempatados por `documento_id` crescente, para o ranking ser determinístico.

**Independent Test**: Testes de integração no mini-corpus: consulta sem acento, consulta só com stopwords, documento com vários trechos aparece uma vez.

---

### P1: Primeira tabela de métricas ⭐ MVP

**User Story**: Como avaliador, quero ver P@10, R@10, MRR@10 e nDCG@10 por modo e grupo, para saber se a busca funciona.

**Why P1**: O projeto precisa provar com métricas quando funciona.

**Acceptance Criteria** (RF09 parcial):

1. QUANDO `avaliar` roda ENTÃO o sistema DEVE executar as 150 consultas nos modos `lexical` e `densa` (modelo e5-base) com `k = 10`, pela mesma função de busca da API (AD-004).
2. O sistema DEVE gravar `results/metricas.csv` com uma linha por (modo, modelo, grupo) e colunas `modo, modelo, grupo, n_consultas, P@10, R@10, MRR@10, nDCG@10`, valores × 100 com uma casa decimal; o modo lexical usa `modelo = "-"`.
3. Documento não julgado no gabarito DEVE contar como irrelevante; relevante é nota > 0.
4. R@10 DEVE ser relevantes recuperados no top 10 ÷ total de relevantes julgados da consulta; consulta sem nenhum relevante julgado DEVE ficar fora da média de R@10 e ser contada em `results/avisos.txt`.
5. QUANDO as métricas rodam no caso conhecido de teste (fixture com ranking e gabarito calculados à mão) ENTÃO os quatro valores DEVEM bater com o esperado com tolerância de 1e-6.
6. QUANDO há scores empatados ENTÃO a avaliação DEVE preservar exatamente a ordem retornada por `busca.*`. A conversão para `ir_measures` DEVE usar score de avaliação `-posicao`, sem modificar o score publicado pela busca.

**Independent Test**: Caso conhecido e ranking empatado `[A, B]`, com apenas A relevante: MRR@10 e nDCG@10 devem ser 100,0; integração do `avaliar` no mini-corpus conferindo a mesma ordem da busca.

---

### P1: Qualidade e banco local ⭐ MVP

**User Story**: Como autor, quero subir o banco com um comando e ter lint e testes no CI, para não quebrar o que já funciona.

**Acceptance Criteria** (RNF04 parcial, RNF05 parcial):

1. QUANDO `docker compose up -d db` roda ENTÃO o sistema DEVE subir PostgreSQL 16 com pgvector, com healthcheck, porta 5432 e volume persistente.
2. QUANDO há push ou pull request ENTÃO o CI DEVE rodar `ruff check`, `ruff format --check`, testes unitários e testes de integração contra um PostgreSQL com pgvector.
3. `.env.example` DEVE listar todas as variáveis usadas; nenhum arquivo `.env` DEVE ser versionado.

---

## Implicit-Requirement Dimensions Sweep

| Dimension | Resolution |
| --------- | ---------- |
| Input validation & bounds | CSVs: checagem de IDs e notas (P1 ingestão 3–4). Consultas de busca: limite de tamanho fica na API (feature 04) |
| Failure / partial-failure states | Dados e vetores preparados antes de uma transação única de publicação; falha reverte todas as tabelas da carga (P1 ingestão 7) |
| Idempotency / retry / duplicate handling | Upsert e remoção de trechos obsoletos (P1 ingestão 5–6); cache valida identidade de codificação antes do sha1 do texto; download pula arquivos existentes |
| Auth boundaries & rate limits | N/A because não há API nem usuários nesta feature |
| Concurrency / ordering | N/A because a ingestão é um processo único, rodado à mão; ordem determinística dos rankings garantida por desempate (P1 busca 6) |
| Data lifecycle / expiry | Dados e cache ficam em `data/`, fora do git (AD-007); sem expiração |
| Observability | Logs de progresso por etapa (contagens, tempo) no stdout; relatório de truncamento; `results/avisos.txt` |
| External-dependency failure | Download do Hugging Face: erro claro e código ≠ 0; cópia local evita depender do site (risco "dataset fora do ar") |
| State-transition integrity | A carga publica um conjunto consistente de documentos, trechos e vetores; falhas preservam a versão anterior |

---

## Edge Cases

- QUANDO `DATABASE_URL` não está definida e o comando precisa do banco ENTÃO o sistema DEVE sair com código ≠ 0 e a mensagem "DATABASE_URL não definida".
- QUANDO o banco não tem as extensões `vector` e `unaccent` ENTÃO a criação do esquema DEVE criá-las (`CREATE EXTENSION IF NOT EXISTS`).
- QUANDO a consulta densa é vazia (só espaços) ENTÃO a função de busca DEVE retornar lista vazia sem chamar o modelo.
- QUANDO o download é interrompido ENTÃO o arquivo parcial NÃO DEVE ser usado como cópia local (baixar para `.part` e renomear no fim).

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| -------------- | ----- | ----- | ------ |
| RF01 | P1: Ingestão reproduzível | Execute | Verified |
| RF02 | P1: Fatiamento | Execute | Verified |
| RF03 (e5-base) | P1: Embeddings locais | Execute | Verified |
| RF05 | P1: Índices e buscas | Execute | Verified |
| RF06 | P1: Índices e buscas | Execute | Verified |
| RF07 | P1: Índices e buscas | Execute | Verified |
| RF09 (P/R/MRR/nDCG) | P1: Primeira tabela | Execute | Verified |
| RNF04 (parcial) | P1: Qualidade | Execute | Verified |
| RNF05 (parcial) | P1: Qualidade | Execute | Verified |

**Coverage:** 9 total, 9 mapped to tasks, 0 unmapped.

---

## Success Criteria

- [x] Numa máquina limpa, `docker compose up -d db`, `ingerir` e `avaliar` geram `results/metricas.csv` com 6 linhas (2 modos × 3 grupos). (verificado em 2026-12-21 com cache de embeddings já gerado; download e codificação não foram refeitos numa máquina limpa — `validation.md`)
- [x] Os testes do caso conhecido das métricas, do fatiamento e da busca sem acento passam no CI.
