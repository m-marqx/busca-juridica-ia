# 02 — Comparação de modelos, busca híbrida e análise de erros — Specification

**Status**: Implementado e verificado (2026-12-22, `validation.md`). Pendente: confirmar a revisão humana das notas da T14, atribuídas por LLM (Claude Opus 5.6)
**PRD**: RF03 (bge-m3), RF04 (Jina, substitui Qwen3 — AD-001), RF08, RF09 (restante), RF10; critérios de aceite "tabela completa", "meta mínima", "Julgados@10", "recall do HNSW"
**Depends on**: 01-fundacao
**Scope**: Complex (modelo externo por API, métricas comparadas com artigo)

## Problem Statement

Uma métrica isolada não diz se embeddings ajudam: no artigo do JurisTCU, os modelos BERT ficaram abaixo do BM25. O projeto precisa comparar modos de busca e modelos lado a lado com os números publicados, medir o custo do índice aproximado e explicar onde o gabarito incompleto distorce a avaliação.

## Goals

- [x] Publicar `results/metricas.csv` com lexical e BM25 uma vez por grupo, mais densa e híbrida por modelo, ao lado dos números do artigo. A grade base tem `(2 + 2 × M) × 3` linhas.
- [x] Recall do HNSW contra busca exata ≥ 95% com o `ef_search` escolhido, ou a troca documentada. Meta não atingida: com 400, o maior valor da grade, o recall médio é de 89,9% (e5-base), 94,8% (bge-m3) e 94,4% (Jina). Os três usam 400, com aviso em `results/avisos.txt` e no README.
- [x] Latência p50/p95 por modo e modelo e Julgados@10 publicados.
- [x] Selecionar a preferência de geração dos embeddings locais por comparação CPU/GPU, com retomada em CPU quando necessário.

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
| Modelo Jina | Definido por `JINA_MODEL`; a rodada publicada usa `jina-embeddings-v4` | Usuário pediu escolha por variável de ambiente e, em 2026-12-21, manteve o v4 em vez de trocar para `jina-embeddings-v5-text-small` | y (AD-010) |
| Slug e tabela da Jina | Slug fixo `jina`, tabela `emb_jina`; identidade no parquet e em `modelo_emb`. Divergência exige `embeddar --modelo jina --regenerar --confirmar` e depois `ingerir --modelos jina --substituir-modelo` | A validação funciona também sem banco e numa primeira carga | y (AD-008) |
| Cota da chave Jina | Conta paga (limite de requisições de usuário pagante); saldo informado pelo usuário de 920 milhões de tokens. `embeddar --modelo jina --estimar` mede tokens numa amostra de 200 trechos e extrapola; a geração completa exige `--confirmar`. Geração completa autorizada pelo usuário em 2026-12-21, desde que a estimativa fique abaixo do saldo e a API não acuse problema de saldo ou cobrança. Foram gastos 32.201.595 tokens, contra 32.411.611 estimados | Ver o custo em tokens contra o saldo antes de gastar; corpus pode ter milhões de tokens | y (conta paga e geração completa, 2026-12-21) |
| Dimensão Jina | 1.024, fixada no registro de modelos e enviada em `dimensions` em toda requisição. O v4 devolve 2.048 por padrão, acima do limite de 2.000 do HNSW para `vector` no pgvector; a rejeição acima de 2.000 continua como proteção. Resultados publicados informam que são vetores do v4 reduzidos a 1.024 dimensões | Índice HNSW obrigatório (RF05); decisão do usuário em 2026-12-21 | y (AD-010) |
| bge-m3 | Vetor denso via sentence-transformers, sem prefixo. Colab/Kaggle usa a seleção automática e exporta o parquet | RF03 e pedido de comparação | y |
| Dispositivo de geração local | Comparar CPU e GPU na mesma amostra por modelo e ambiente. Se GPU vencer, verificar a cada geração e recorrer à CPU se necessário | Pedido do usuário | y |
| Protocolo de comparação | Até 32 textos distintos, semente 42, um aquecimento e três medições por dispositivo. Menor mediana vence, empate favorece CPU | Limitar o custo da decisão e reduzir ruído | n (aplicado; na máquina do projeto a GPU venceu por 18,78x no e5-base e 14,75x no bge-m3) |
| Listas da híbrida | `n_lex = 100`, `n_densa = 100`, `k_rrf = 60`, todos configuráveis | PRD (k = 60, tamanhos configuráveis) | n |
| BM25 de referência | `bm25s` com `k1=1.2`, `b=0.75`, `method="lucene"`, sobre `ENUNCIADO + EXCERTO`; tokenização alinhada ao artigo quando descrita, senão minúsculas + stopwords em português, sem stemming | k1 e b conferidos no artigo; variante e tokenização não confirmadas são diferenças explícitas, sem alegar reprodução exata | y (parâmetros; tokenização: n) |
| Latência | Uma rodada de aquecimento com 10 consultas descartada; depois as 150 consultas uma vez; inclui codificação da consulta; exclui LLM | Medida repetível em CPU | n (aplicado) |
| Latência do `--hnsw` | `hnsw_recall.csv` descarta uma passada inteira de consultas por configuração, e não só 10 | Com 10, a primeira configuração de cada modelo pagava a leitura do índice em disco: p95 de 83 e 226 ms com `ef_search` 40, contra 12 a 15 ms com o cache quente | n (acrescentado na T13, 2026-12-21) |
| Divisor de Judged@10 | Número de documentos devolvidos, quando são menos de 10. Ranking vazio conta como 0 | É a definição do `ir_measures` | n (acrescentado) |
| Recall do HNSW | Recall@300 de trechos contra busca exata, com planos verificados para `ef_search` ∈ {40, 100, 200, 400} | Medir o índice efetivamente utilizado | n (aplicado) |
| Revisão manual de Julgados | Menor média de Judged@10 por (modo, modelo), desempate pela ordem alfabética do par. Sortear 7 G1, 7 G2 e 6 G3 com semente 42. Notas 0–3 para itens sem julgamento | Preservar as 20 consultas, inclusive as sem itens a anotar. "Consultas avaliadas" são as que têm itens e nenhum pendente | n (aplicado; o par escolhido foi a lexical, com 184 itens; notas atribuídas por LLM, Claude Opus 5.6, com 40,2% positivas; revisão humana não confirmada) |
| Meta ambiciosa (≈ 47,3 no G1) | Não é critério de aceite; só reportada | Não verificável como pass/fail | y |

**Open questions:** none — all resolved or logged above.

---

## User Stories

### P1: Segundo modelo aberto (bge-m3) ⭐ MVP

**User Story**: Como autor, quero gerar embeddings locais no dispositivo mais rápido disponível e transportar o parquet entre ambientes.

**Acceptance Criteria** (RF03):

1. QUANDO `embeddar --modelo bge-m3` roda no Colab ENTÃO o sistema DEVE selecionar o dispositivo conforme RF03.5–10 e gravar `bge-m3.parquet` com trecho_id, sha1 e vetor normalizado de 1.024 dimensões.
2. QUANDO o parquet está em `data/cache/emb/`, tem identidade de codificação compatível e `ingerir --modelos e5-base,bge-m3` roda ENTÃO o sistema DEVE carregar `emb_bge_m3` sem recodificar nenhum trecho cujo sha1 bate.
3. QUANDO o parquet tem sha1 diferente para um trecho ENTÃO o sistema DEVE recodificar esse trecho localmente e registrar a quantidade no log.
4. `notebooks/gerar_embeddings_colab.ipynb` DEVE conter só: clonar o repositório, instalar, rodar `embeddar` e baixar o parquet.
5. `embeddar` e a recodificação de faltantes em `ingerir` DEVEM usar `--dispositivo auto` por padrão para e5-base e bge-m3. Com cache completo, nenhuma calibração automática. O mecanismo não se aplica à Jina nem à codificação de consultas.
6. Antes de definir a preferência em um ambiente ainda sem medição compatível, o sistema DEVE sortear uma única amostra dos textos pendentes, codificá-la primeiro na CPU e depois na GPU se CUDA for utilizável. Mesma ordem, modelo, revisão, prefixos, normalização, precisão, limite de tokens e tamanho de lote. O comparativo ignora o cache de vetores e não o modifica.
7. Cada dispositivo DEVE fazer um aquecimento descartado e três rodadas cronometradas com os vetores materializados em memória da CPU. O relatório DEVE mostrar quantidade, identificação da amostra sem texto, medianas em ms, trechos/s, razão tempo CPU/GPU, preferência, dispositivo usado e motivo de eventual fallback. Ausência ou falha da GPU deixa suas medidas e a razão nulas.
8. Se a mediana válida da GPU for estritamente menor, a preferência DEVE ser GPU. Caso contrário, inclusive empate, a preferência DEVE ser CPU. Uma decisão CPU válida dispensa tentar GPU na geração. Uma decisão GPU exige checar sua disponibilidade antes de cada geração. CUDA ausente, incompatível ou sem memória DEVE levar à CPU, preservando os lotes concluídos.
9. Persistir a comparação local por modelo, configuração e ambiente. Uma GPU que reaparece após indisponibilidade temporária DEVE voltar a ser considerada. `embeddar --modelo <slug> --comparar-dispositivos` DEVE refazer só a medição, inclusive com parquet completo. Sem textos, informar a ausência de amostra sem escolher um vencedor.
10. `--dispositivo cpu` e `--dispositivo cuda` permitem uma execução explícita sem alterar a preferência medida. CUDA solicitada e indisponível também recorre à CPU. Erros de dados ou de modelo comuns aos dois dispositivos DEVEM ser propagados.

**Independent Test**: Codificadores e relógio falsos provam igualdade e ordem da amostra, medianas, empate, reutilização e fallback. Um parquet válido transportado para outra máquina carrega com zero recodificações e sem disparar a comparação.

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

1. QUANDO `avaliar` roda ENTÃO `data/resultados/metricas.csv` DEVE conter a grade base para os modelos disponíveis e compatíveis, com `Judged@10` (fração do top 10 presente no gabarito, × 100). A reprodução DEVE preservar todas as referências publicadas em `results/`. Para a rodada local, `avaliar --modelos e5-base,bge-m3` DEVE restringir todas as etapas aos modelos selecionados, sem chamar a Jina mesmo que esteja carregada.
2. QUANDO `avaliar` roda ENTÃO o sistema DEVE gravar `data/resultados/latencia.csv` com `modo, modelo, n, p50_ms, p95_ms`.
3. QUANDO `avaliar --hnsw` roda ENTÃO o sistema DEVE gravar `data/resultados/hnsw_recall.csv` com `modelo, ef_search, recall_medio, recall_min, p95_ms_indice, p95_ms_exata` para ef_search ∈ {40, 100, 200, 400}. Para cada modelo e valor, confirmar fora da cronometragem que o caminho aproximado usa seu índice HNSW e a referência faz busca exata. Isolar as configurações em transações distintas.
4. Selecionar o menor `ef_search` com `recall_medio ≥ 0,95` apenas para uma grade completa com planos válidos. Se nenhuma medição válida atingir a meta na grade completa, usar 400 e avisar em `data/resultados/avisos.txt`. Um plano incorreto invalida a rodada. Sair com erro sem escolher um padrão ou substituir resultados válidos.
5. QUANDO `avaliar` roda ENTÃO o sistema DEVE gravar `data/resultados/comparacao.md` com nossa tabela de nDCG@10 por grupo ao lado das linhas de `results/artigo.csv`.

**Independent Test**: Alternar exata → aproximada → exata na mesma conexão, confirmar planos distintos e rejeitar dois planos exatos mesmo com recall 1,0. Verificar os CSVs em uma carga com índice utilizável.

---

### P2: Modelo da Jina AI (RF04)

**User Story**: Como autor, quero comparar um modelo de embedding comercial (Jina) com os abertos, para mostrar onde os abertos chegam.

**Acceptance Criteria**:

1. QUANDO `embeddar --modelo jina` roda sem `JINA_API_KEY` ou sem `JINA_MODEL` ENTÃO o sistema DEVE sair com código ≠ 0 e nomear a variável ausente.
2. Trechos DEVEM ser enviados com `task = "retrieval.passage"` e consultas com `task = "retrieval.query"`, ambos com `dimensions = 1024`, `normalized = true`, `truncate = true`. Vetor devolvido com outra dimensão ou sem norma unitária (tolerância de 0,01) DEVE ser rejeitado (AD-010). A tolerância vem de um teste real em 2026-12-21: a API devolve o v4 em precisão reduzida, com norma de 0,998.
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

1. QUANDO `avaliar` roda ENTÃO o modo `bm25` DEVE aparecer em `data/resultados/metricas.csv` com `modelo = "-"`.
2. O índice BM25 DEVE ser salvo em `data/cache/bm25/` e reaproveitado apenas se corpus, tokenização e parâmetros de pontuação mantiverem a mesma identidade.
3. Tokenização, variante e parâmetros usados DEVEM estar descritos no README e na docstring, distinguindo o que foi confirmado no artigo das escolhas do projeto.
4. A construção DEVE passar explicitamente `k1=1.2`, `b=0.75` e `method="lucene"` ao `bm25s`; não DEVE depender dos valores padrão da biblioteca. Mudança de qualquer parâmetro ou da tokenização DEVE invalidar o índice salvo.

---

### P2: Análise de erros e revisão do gabarito

**User Story**: Como avaliador, quero saber quanto do resultado baixo é falta de julgamento no gabarito, para não punir modelos novos injustamente.

**Acceptance Criteria**:

1. `avaliar --revisao` DEVE salvar em `data/revisoes/julgados/<revisao_id>/` um manifesto com o par selecionado, configuração, identidade do corpus e gabarito, rankings e as 20 consultas sorteadas, inclusive as sem documentos a anotar. `revisao_julgados.csv` contém apenas itens não julgados do top 10 com `revisao_id, consulta_id, grupo, posicao, documento_id, enunciado, nota_manual`.
2. A repetição da mesma revisão DEVE preservar notas por (revisao_id, consulta_id, documento_id). Mudança no par, configuração, corpus, gabarito, amostra ou ranking DEVE iniciar revisão distinta. Em `data/resultados/avisos.txt`, reportar consultas sorteadas, consultas com itens, consultas avaliadas, itens pendentes e avaliados e percentual de notas positivas sobre notas preenchidas. Sem notas, percentual indefinido. Rejeitar duplicatas e notas fora de 0–3.
3. `notebooks/analise_erros.ipynb` DEVE mostrar, para o G1, consultas em que a densa perde da lexical por mais de 0,2 de nDCG@10, com os enunciados do top 3 de cada modo.
4. Somente agregados e metadados de execução aprovados podem ser publicados em `results/`. Arquivos com perguntas, enunciados, documentos, respostas ou notas individuais DEVEM ficar fora do Git e dos outputs versionados dos notebooks (AD-007).

---

## Implicit-Requirement Dimensions Sweep

| Dimension | Resolution |
| --------- | ---------- |
| Input validation & bounds | Slug validado no registro; dimensão Jina fixada em 1.024 e nunca acima de 2.000; `n_lex`, `n_densa` ≥ k |
| Failure / partial-failure states | Jina: lotes gravados incrementalmente no parquet; falha preserva progresso (P2 Jina 5) |
| Idempotency / retry / duplicate handling | Identidade no parquet antes do sha1 do texto; retomada Jina somente na mesma identidade; cache BM25 identificado por corpus, tokenização e pontuação |
| Auth boundaries & rate limits | `JINA_API_KEY` só lida de ambiente, nunca logada; retry exponencial em 429 |
| Concurrency / ordering | N/A because comandos são de processo único; desempate determinístico do RRF |
| Data lifecycle / expiry | Parquets, preferências locais, revisões e relatórios de trabalho ficam em `data/`. A identidade em `modelo_emb` persiste durante a indisponibilidade |
| Observability | Log de progresso por lote; tokens consumidos pela Jina impressos ao fim; `avisos.txt` |
| External-dependency failure | API Jina fora do ar: retry e saída com código ≠ 0; busca padrão não depende dela (AD-001) |
| State-transition integrity | Regeneração de cache e substituição de modelo explícitas; publicação atômica. Reingestão invalida modelos não atualizados que ficaram sem vetores válidos para algum trecho atual |

---

## Edge Cases

- QUANDO um modelo não tem tabela `emb_<slug>` carregada ENTÃO `avaliar` DEVE pulá-lo e registrar em `avisos.txt`, sem falhar.
- QUANDO a reingestão deixa um modelo incompleto ENTÃO marcar `disponivel=false` na mesma transação e preservar sua identidade. API e avaliação devem excluí-lo até a carga completa. A troca de identidade exige `--substituir-modelo` mesmo inativo. Tabela existente sem metadados confiáveis exige reconstrução explícita.
- QUANDO a densa retorna menos de `n_densa` documentos (muitos trechos do mesmo documento) ENTÃO a híbrida DEVE funcionar com a lista menor.
- QUANDO `results/artigo.csv` não existe ENTÃO `comparacao.md` DEVE ser gerado só com nossas linhas e um aviso.

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| -------------- | ----- | ----- | ------ |
| RF03 (bge-m3, seleção CPU/GPU) | P1: Segundo modelo aberto | Execute (T2, T6, T11, T16) | Verified |
| RF08 | P1: Híbrida | Execute (T1, T7) | Verified |
| RF09 (Judged, latência, HNSW, comparação) | P1: Métricas completas | Execute (T4, T8, T9, T10, T13) | Verified |
| RF04 (Jina) | P2: Jina | Execute (T3, T6, T12, T13) | Verified |
| RF10 | P2: BM25 | Execute (T5) | Verified |
| CA-Julgados (revisão de 20 consultas) | P2: Análise de erros | Execute (T14, T15) | Verified; notas atribuídas por LLM (Claude Opus 5.6), revisão humana não confirmada |

**Coverage:** 6 total, 6 mapped to tasks, 0 unmapped.

---

## Success Criteria

- [x] Comparação local completa com 18 linhas (e5-base e bge-m3), sem depender de autorização comercial. Com a Jina, a grade base publicada tem 24 linhas. A feature 05 acrescenta o reranqueamento separadamente.
- [x] Preferência de geração local justificada por medição ou indisponibilidade registrada, sem pressupor o vencedor.
- [x] Meta mínima: algum modo com nDCG@10 > 27,5 no G1; se nenhum, `analise_erros.ipynb` explica por quê. Atingida pela densa com bge-m3 (43,3), Jina (28,7) e e5-base (28,6), e pelo BM25 de referência (28,2).
- [x] Recall do HNSW ≥ 95% com o `ef_search` escolhido, ou troca documentada em `avisos.txt` e no README.
