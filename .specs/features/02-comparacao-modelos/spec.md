# 02 — Comparação de modelos, busca híbrida e análise de erros — Specification

**Status**: Draft
**PRD**: RF03 (bge-m3), RF04 (Jina, substitui Qwen3 — AD-001), RF08, RF09 (restante), RF10; critérios de aceite "tabela completa", "meta mínima", "Julgados@10", "recall do HNSW"
**Depends on**: 01-fundacao
**Scope**: Complex (modelo externo por API, métricas comparadas com artigo)

## Problem Statement

Uma métrica isolada não diz se embeddings ajudam: no artigo do JurisTCU, os modelos BERT ficaram abaixo do BM25. O projeto precisa comparar modos de busca e modelos lado a lado com os números publicados, medir o custo do índice aproximado e explicar onde o gabarito incompleto distorce a avaliação.

## Goals

- [ ] `results/metricas.csv` com lexical e BM25 uma vez por grupo, mais densa e híbrida para cada modelo carregado: `(2 + 2 × M) × 3` linhas; com e5-base, bge-m3 e jina, 24 linhas, ao lado dos números do artigo.
- [ ] Recall do HNSW contra busca exata ≥ 95% com o `ef_search` escolhido, ou a troca documentada.
- [ ] Latência p50/p95 por modo e modelo e Julgados@10 publicados.

## Out of Scope

| Feature | Reason |
| ------- | ------ |
| Qwen3-Embedding-0.6B | Substituído pela Jina (AD-001) |
| Reranqueamento, filtros | Feature 05 |
| Fine-tuning de qualquer modelo | Não objetivo do PRD |
| Embeddings esparsos/multivetor do bge-m3 | Só o vetor denso entra na comparação |
| NormasTCU (generalização) | Questão em aberto do PRD não escolhida pelo usuário |

---

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --------------------- | -------------- | --------- | ---------- |
| Modelo Jina | Definido por `JINA_MODEL`; sugestão `jina-embeddings-v5-text-small` (documentação atual da Jina lista v5-text-small e v5-text-nano) | Usuário pediu escolha por variável de ambiente | y (modelo exato: n) |
| Slug e tabela da Jina | Slug fixo `jina`, tabela `emb_jina`; identidade no parquet e em `modelo_emb`. Divergência exige `embeddar --modelo jina --regenerar --confirmar` e depois `ingerir --modelos jina --substituir-modelo` | A validação funciona também sem banco e numa primeira carga | y (AD-008) |
| Cota da chave Jina | Conta paga (limite de requisições de usuário pagante); saldo de tokens finito e ainda não comparado ao corpus. `embeddar --modelo jina --estimar` mede tokens numa amostra de 200 trechos e extrapola; a geração completa exige `--confirmar` | Ver o custo em tokens contra o saldo antes de gastar; corpus pode ter milhões de tokens | y (conta paga, 2026-12-21) |
| Dimensão Jina | A do retorno da API; acima de 2.000 o comando falha pedindo modelo menor (limite do HNSW para `vector` no pgvector — conferir na execução) | Índice HNSW obrigatório (RF05) | n |
| bge-m3 | Vetor denso via sentence-transformers, sem prefixo, gerado no Colab/Kaggle com GPU e trazido como parquet | PRD | y |
| Listas da híbrida | `n_lex = 100`, `n_densa = 100`, `k_rrf = 60`, todos configuráveis | PRD (k = 60, tamanhos configuráveis) | n |
| BM25 de referência | `bm25s` com `k1=1.2`, `b=0.75`, `method="lucene"`, sobre `ENUNCIADO + EXCERTO`; tokenização alinhada ao artigo quando descrita, senão minúsculas + stopwords em português, sem stemming | k1 e b conferidos no artigo; variante e tokenização não confirmadas são diferenças explícitas, sem alegar reprodução exata | y (parâmetros; tokenização: n) |
| Latência | Uma rodada de aquecimento com 10 consultas descartada; depois as 150 consultas uma vez; inclui codificação da consulta; exclui LLM | Medida repetível em CPU | n |
| Recall do HNSW | Recall@`n_trechos` (300) dos trechos, índice vs `enable_indexscan = off`, para `ef_search` ∈ {40, 100, 200, 400} | PRD pede recall contra busca exata | n |
| Revisão manual de Julgados | Para o par (modo, modelo) com menor Julgados@10 médio, 20 consultas sorteadas com semente 42 (7 G1, 7 G2, 6 G3); o autor dá nota 0–3 aos documentos não julgados do top 10 | PRD: "revisão manual de 20 consultas" | n |
| Meta ambiciosa (≈ 47,3 no G1) | Não é critério de aceite; só reportada | Não verificável como pass/fail | y |

**Open questions:** none — all resolved or logged above.

---

## User Stories

### P1: Segundo modelo aberto (bge-m3) ⭐ MVP

**User Story**: Como autor, quero gerar os embeddings do bge-m3 numa GPU externa e carregá-los no banco, para comparar dois modelos abertos sem esperar horas em CPU.

**Acceptance Criteria** (RF03):

1. QUANDO `embeddar --modelo bge-m3 --dispositivo cuda` roda no Colab ENTÃO o sistema DEVE gravar `bge-m3.parquet` no mesmo formato do e5-base (trecho_id, sha1, vetor normalizado de 1.024 dimensões).
2. QUANDO o parquet está em `data/cache/emb/`, tem identidade de codificação compatível e `ingerir --modelos e5-base,bge-m3` roda ENTÃO o sistema DEVE carregar `emb_bge_m3` sem recodificar nenhum trecho cujo sha1 bate.
3. QUANDO o parquet tem sha1 diferente para um trecho ENTÃO o sistema DEVE recodificar esse trecho localmente e registrar a quantidade no log.
4. `notebooks/gerar_embeddings_colab.ipynb` DEVE conter só: clonar o repositório, instalar, rodar `embeddar` e baixar o parquet.

**Independent Test**: Gerar parquet do mini-corpus num ambiente, carregar em outro e conferir 0 recodificações.

---

### P1: Busca híbrida por RRF ⭐ MVP

**User Story**: Como usuário, quero que a busca junte palavras-chave e significado, para achar documentos que só uma das buscas acharia.

**Acceptance Criteria** (RF08):

1. A função `rrf(listas, k)` DEVE dar a cada documento o score Σ 1/(k + posição), com posição a partir de 1, somando só as listas em que o documento aparece.
2. QUANDO dois documentos empatam no score RRF ENTÃO o desempate DEVE ser por `documento_id` crescente.
3. QUANDO `hibrida(consulta, modelo, k)` roda ENTÃO o sistema DEVE fundir os `n_lex` primeiros da lexical e os `n_densa` primeiros da densa e retornar os `k` primeiros.
4. QUANDO a lexical retorna vazio ENTÃO a híbrida DEVE retornar a ordem da densa.
5. No caso conhecido do teste (listas [A, B, C] e [C, A, D], k = 60) o resultado DEVE ser [A, C, B, D].

**Independent Test**: Teste unitário do caso conhecido; integração no mini-corpus.

---

### P1: Métricas completas, latência e recall do HNSW ⭐ MVP

**User Story**: Como avaliador, quero ver qualidade, custo do índice aproximado e latência de cada configuração, para julgar as trocas.

**Acceptance Criteria** (RF09):

1. QUANDO `avaliar` roda ENTÃO `results/metricas.csv` DEVE ter uma linha por (modo, modelo, grupo) para todo modelo carregado no banco, mais `bm25`, com a coluna adicional `Judged@10` (fração do top 10 presente no gabarito, × 100).
2. QUANDO `avaliar` roda ENTÃO o sistema DEVE gravar `results/latencia.csv` com `modo, modelo, n, p50_ms, p95_ms`.
3. QUANDO `avaliar --hnsw` roda ENTÃO o sistema DEVE gravar `results/hnsw_recall.csv` com `modelo, ef_search, recall_medio, recall_min, p95_ms_indice, p95_ms_exata` para ef_search ∈ {40, 100, 200, 400}.
4. O `ef_search` padrão de cada modelo DEVE ser o menor valor com `recall_medio ≥ 0,95`; QUANDO nenhum chega a 0,95 ENTÃO o sistema DEVE usar 400 e gravar o aviso em `results/avisos.txt`.
5. QUANDO `avaliar` roda ENTÃO o sistema DEVE gravar `results/comparacao.md` com nossa tabela de nDCG@10 por grupo ao lado das linhas de `results/artigo.csv`.

**Independent Test**: Integração no mini-corpus gerando os três CSVs; recall = 1,0 com `ef_search` alto no mini-corpus.

---

### P2: Modelo da Jina AI (RF04)

**User Story**: Como autor, quero comparar um modelo de embedding comercial (Jina) com os abertos, para mostrar onde os abertos chegam.

**Acceptance Criteria**:

1. QUANDO `embeddar --modelo jina` roda sem `JINA_API_KEY` ou sem `JINA_MODEL` ENTÃO o sistema DEVE sair com código ≠ 0 e nomear a variável ausente.
2. Trechos DEVEM ser enviados com `task = "retrieval.passage"` e consultas com `task = "retrieval.query"`, `normalized = true`, `truncate = true`.
3. QUANDO `embeddar --modelo jina --estimar` roda ENTÃO o sistema DEVE codificar 200 trechos sorteados (semente 42), ler o uso de tokens da resposta e imprimir a estimativa de tokens do corpus inteiro, sem gerar o resto.
4. QUANDO `embeddar --modelo jina` roda sem `--confirmar` ENTÃO o sistema DEVE imprimir a estimativa e sair sem gerar.
5. QUANDO a API responde 429 ou 5xx ENTÃO o sistema DEVE tentar de novo até 5 vezes com espera exponencial (1, 2, 4, 8, 16 s) e, se falhar, sair com código ≠ 0 mantendo no parquet os lotes já gerados.
6. QUANDO o comando roda de novo depois de uma falha ENTÃO o sistema DEVE retomar só os trechos ausentes do cache.
7. QUANDO a identidade atual da Jina diverge dos metadados do parquet ENTÃO `embeddar` sem `--regenerar` e `ingerir` DEVEM rejeitar o cache antes de reutilizar vetores, inclusive sem banco ou com banco vazio, mesmo que dimensão e textos coincidam. Parquet sem metadados também DEVE ser rejeitado.
8. QUANDO a identidade do cache validado diverge da identidade publicada em `modelo_emb` ENTÃO busca e ingestão normal DEVEM rejeitar a configuração. Após gerar um cache compatível, `ingerir --modelos jina --substituir-modelo` DEVE substituir tabela, índice e metadados na mesma transação, inclusive se a dimensão mudou; falha DEVE preservar a versão anterior.
9. `ingerir --modelos jina` DEVE apenas importar um cache completo e validado para os trechos atuais. Se faltarem vetores, DEVE pedir `embeddar --modelo jina --confirmar`, sem chamar a API nem consumir tokens implicitamente.

**Independent Test**: Cliente falso para retry e retomada; cache do modelo A com configuração B de mesma dimensão rejeitado sem banco e na primeira ingestão; substituição explícita bem-sucedida e rollback de falha simulada.

---

### P2: BM25 de referência (RF10)

**User Story**: Como avaliador, quero um BM25 com os parâmetros publicados no artigo e diferenças de preparação explícitas, para interpretar a comparação.

**Acceptance Criteria**:

1. QUANDO `avaliar` roda ENTÃO o modo `bm25` DEVE aparecer em `metricas.csv` com `modelo = "-"`.
2. O índice BM25 DEVE ser salvo em `data/cache/bm25/` e reaproveitado apenas se corpus, tokenização e parâmetros de pontuação mantiverem a mesma identidade.
3. Tokenização, variante e parâmetros usados DEVEM estar descritos no README e na docstring, distinguindo o que foi confirmado no artigo das escolhas do projeto.
4. A construção DEVE passar explicitamente `k1=1.2`, `b=0.75` e `method="lucene"` ao `bm25s`; não DEVE depender dos valores padrão da biblioteca. Mudança de qualquer parâmetro ou da tokenização DEVE invalidar o índice salvo.

---

### P2: Análise de erros e revisão do gabarito

**User Story**: Como avaliador, quero saber quanto do resultado baixo é falta de julgamento no gabarito, para não punir modelos novos injustamente.

**Acceptance Criteria**:

1. QUANDO `avaliar --revisao` roda ENTÃO o sistema DEVE gravar `results/revisao_julgados.csv` com as 20 consultas da regra das premissas e os documentos não julgados do top 10, com colunas `consulta_id, grupo, posicao, documento_id, enunciado, nota_manual` (vazia).
2. QUANDO `nota_manual` está preenchida ENTÃO `avaliar --revisao` DEVE reportar em `results/avisos.txt` o percentual de não julgados com nota_manual > 0.
3. `notebooks/analise_erros.ipynb` DEVE mostrar, para o G1, consultas em que a densa perde da lexical por mais de 0,2 de nDCG@10, com os enunciados do top 3 de cada modo.

---

## Implicit-Requirement Dimensions Sweep

| Dimension | Resolution |
| --------- | ---------- |
| Input validation & bounds | Slug validado no registro; dimensão Jina ≤ 2.000; `n_lex`, `n_densa` ≥ k |
| Failure / partial-failure states | Jina: lotes gravados incrementalmente no parquet; falha preserva progresso (P2 Jina 5) |
| Idempotency / retry / duplicate handling | Identidade no parquet antes do sha1 do texto; retomada Jina somente na mesma identidade; cache BM25 identificado por corpus, tokenização e pontuação |
| Auth boundaries & rate limits | `JINA_API_KEY` só lida de ambiente, nunca logada; retry exponencial em 429 |
| Concurrency / ordering | N/A because comandos são de processo único; desempate determinístico do RRF |
| Data lifecycle / expiry | Parquets e índice BM25 em `data/cache/`, fora do git; `modelo_emb` publica identidade apenas de modelos com vetores válidos para todos os trechos atuais |
| Observability | Log de progresso por lote; tokens consumidos pela Jina impressos ao fim; `avisos.txt` |
| External-dependency failure | API Jina fora do ar: retry e saída com código ≠ 0; busca padrão não depende dela (AD-001) |
| State-transition integrity | Regeneração de cache e substituição de modelo explícitas; publicação atômica. Reingestão invalida modelos não atualizados que ficaram sem vetores válidos para algum trecho atual |

---

## Edge Cases

- QUANDO um modelo não tem tabela `emb_<slug>` carregada ENTÃO `avaliar` DEVE pulá-lo e registrar em `avisos.txt`, sem falhar.
- QUANDO uma reingestão altera/adiciona trechos sem atualizar um modelo já carregado ENTÃO sua linha de disponibilidade em `modelo_emb` DEVE ser removida na transação; avaliação e API DEVEM tratá-lo como indisponível até uma carga completa e compatível.
- QUANDO a densa retorna menos de `n_densa` documentos (muitos trechos do mesmo documento) ENTÃO a híbrida DEVE funcionar com a lista menor.
- QUANDO `results/artigo.csv` não existe ENTÃO `comparacao.md` DEVE ser gerado só com nossas linhas e um aviso.

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| -------------- | ----- | ----- | ------ |
| RF03 (bge-m3, GPU externa) | P1: bge-m3 | Tasks | Pending |
| RF08 | P1: Híbrida | Tasks | Pending |
| RF09 (Judged, latência, HNSW, comparação) | P1: Métricas completas | Tasks | Pending |
| RF04 (Jina) | P2: Jina | Tasks | Pending |
| RF10 | P2: BM25 | Tasks | Pending |
| CA-Julgados (revisão de 20 consultas) | P2: Análise de erros | Tasks | Pending |

**Coverage:** 6 total, 6 mapped to tasks, 0 unmapped.

---

## Success Criteria

- [ ] Tabela completa: `(2 + 2 × M) × 3` linhas para M ≥ 2 modelos, sem duplicar lexical/BM25 por modelo; 18 linhas com dois modelos, 24 com três, ao lado do artigo.
- [ ] Meta mínima: algum modo com nDCG@10 > 27,5 no G1; se nenhum, `analise_erros.ipynb` explica por quê.
- [ ] Recall do HNSW ≥ 95% com o `ef_search` escolhido, ou troca documentada em `avisos.txt` e no README.
