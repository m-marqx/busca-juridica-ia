# 02 — Comparação de modelos — Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Design**: `.specs/features/02-comparacao-modelos/design.md`
**Status**: Implementado e verificado (2026-12-22, `validation.md`). Notas da T14 atribuídas por LLM (Claude Opus 5.6) e revisadas pelo autor
**Pré-requisito**: feature 01 concluída e verificada.

---

## Test Coverage Matrix

> Same guidelines as feature 01 (PRD RNF04, AD-006). Strong defaults applied.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Lógica pura (`rrf`, `modelos`, `dispositivos`, `bm25`, `avaliacao.metricas`) | unit | Todos os ramos; 1:1 com ACs; edge cases | `tests/unit/test_*.py` | `uv run pytest -m "not integration" -q` |
| Cliente externo (`jina`) | unit (transporte HTTP falso via `httpx.MockTransport`) | Sucesso, 429→200, falha definitiva, 401, retomada, variáveis ausentes | `tests/unit/test_jina.py` | `uv run pytest -m "not integration" -q` |
| SQL e orquestração (`busca.hibrida`, `densa_trechos`, `ingestao`, `avaliacao.avaliar`) | integration | Caminhos principais + edge cases + erros | `tests/integration/test_*.py` | `uv run pytest -m integration -q` |
| Notebooks e dados transcritos | none | — | `notebooks/`, `results/artigo.csv` | build gate |

## Parallelism Assessment

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --------- | -------------- | --------------- | -------- |
| unit | Yes | Sem estado compartilhado | Igual à feature 01 |
| integration | No | Banco de teste compartilhado | `tests/integration/conftest.py` |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | Tasks só com testes unitários | `uv run ruff check . && uv run pytest -m "not integration" -q` |
| Full | Tasks com testes de integração | `docker compose up -d db && uv run ruff check . && uv run pytest -q` |
| Build | Fim de fase e tasks sem código | `uv run ruff check . && uv run ruff format --check . && docker compose up -d db && uv run pytest -q` |

---

## Execution Plan

### Phase 1: Lógica pura (Parallel OK)

```
{ T1 [P], T2 [P], T3 [P], T4 [P], T5 [P] }
```

### Phase 2: Integração (Sequential)

```
T2 → T16 → T6 (+T3) → T7 (+T1) → T8 (+T4, T5) → T9 → T10
```

### Phase 3: Dados reais e análise (Sequential)

```
T6 → T11 → T13 (+T5, T10) → T14 → T15
     T11 → T12 (+T3, geração completa após autorização) → repetir T13–T15 com Jina
```

T16 foi inserida antes de T6 para preservar os IDs originais. T13–T15 têm uma rodada local independente de T12. A segunda rodada seleciona explicitamente os três modelos após a autorização comercial.

---

## Task Breakdown

### T1: Função RRF [P]

**Effort**: medium
**What**: `busca.rrf(listas, k=60)`.
**Where**: `src/projeto_b/busca.py`, `tests/unit/test_rrf.py`
**Depends on**: None (feature 01)
**Requirement**: RF08.1, RF08.2, RF08.5

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Caso [A,B,C] + [C,A,D], k=60 → [A, C, B, D] com scores 1/61+1/62, 1/63+1/61, 1/62, 1/63
- [x] Empate desempatado por id; lista vazia → `[]`; uma lista só → mesma ordem
- [x] Gate check passes: quick
- [x] Test count: ≥ 4 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(busca): add reciprocal rank fusion`

---

### T2: Registro de bge-m3 e jina [P]

**Effort**: medium
**What**: Entradas `bge-m3` e `jina` em `modelos.py`; `modelo_id` da Jina lido de `JINA_MODEL`.
**Where**: `src/projeto_b/modelos.py`, `tests/unit/test_modelos.py`
**Depends on**: None
**Requirement**: RF03, RF04

**Tools**: MCP: Context7 (bge-m3 no sentence-transformers) · Skill: NONE

**Done when**:
- [x] `tabela("bge-m3") == "emb_bge_m3"`, `tabela("jina") == "emb_jina"`
- [x] `modelo_id("jina")` sem `JINA_MODEL` → erro nomeando a variável
- [x] Gate check passes: quick
- [x] Test count: ≥ 3 new tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(modelos): register bge-m3 and jina models`

---

### T3: Cliente Jina com retry e estimativa [P]

**Effort**: high
**What**: `jina.codificar` e `jina.estimar`.
**Where**: `src/projeto_b/jina.py`, `tests/unit/test_jina.py`
**Depends on**: None
**Requirement**: RF04 (P2 Jina 1–5)

**Tools**: MCP: Context7 (`/websites/jina_ai` embeddings API, httpx MockTransport) · Skill: NONE

**Done when**:
- [x] Corpo da requisição tem `model`, `input`, `task`, `dimensions: 1024`, `normalized: true`, `truncate: true`
- [x] Vetor devolvido com dimensão ≠ 1.024 ou norma não unitária → exceção (AD-010)
- [x] 429, 429, 200 → sucesso com 3 chamadas; 6×503 → exceção após 5 retries; 401 → exceção sem retry
- [x] Sem `JINA_API_KEY` → erro nomeando a variável; a chave não aparece em logs nem na mensagem de erro
- [x] `estimar` usa 200 trechos com semente 42 e extrapola `usage.total_tokens`
- [x] Gate check passes: quick
- [x] Test count: ≥ 7 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(jina): embeddings client with retry and token estimate`

---

### T4: Judged@10 nas métricas [P]

**Effort**: high
**What**: Acrescentar `Judged@10` em `avaliacao.metricas`.
**Where**: `src/projeto_b/avaliacao.py`, `tests/unit/test_metricas.py`
**Depends on**: None
**Requirement**: RF09.1

**Tools**: MCP: Context7 (ir_measures Judged) · Skill: NONE

**Done when**:
- [x] Caso conhecido: top 10 com 6 julgados (um deles nota 0) → Judged@10 = 60,0
- [x] Gate check passes: quick
- [x] Test count: ≥ 2 new tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(avaliacao): report Judged@10`

---

### T5: BM25 de referência [P]

**Effort**: xhigh
**What**: `bm25.construir` e `BM25Ref.buscar` com `k1=1.2`, `b=0.75`, `method="lucene"` explícitos; cache identificado por corpus, tokenização e pontuação. Registrar diferenças de preparação não confirmadas no artigo.
**Where**: `src/projeto_b/bm25.py`, `tests/unit/test_bm25.py`
**Depends on**: None
**Requirement**: RF10

**Tools**: MCP: Context7 (bm25s) · Skill: NONE

**Done when**:
- [x] Mini-corpus: consulta com termo exclusivo de um documento → esse documento em 1º
- [x] 2ª construção com mesmo corpus lê o cache (sem reindexar); corpus alterado reindexa
- [x] Construtor recebe explicitamente k1=1.2, b=0.75 e method=lucene; trocar parâmetro ou tokenização invalida cache mesmo com corpus idêntico
- [x] Tokenização documentada na docstring
- [x] Gate check passes: quick
- [x] Test count: ≥ 3 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(bm25): reference BM25 with bm25s`

---

### T16: Comparação CPU/GPU para geração local

**Effort**: high
**What**: Medir a mesma amostra de trechos na CPU e na GPU quando utilizável, selecionar a preferência e persistir a medição por ambiente conforme o design.
**Where**: `src/projeto_b/dispositivos.py`, `tests/unit/test_dispositivos.py`
**Depends on**: T2
**Requirement**: RF03.5–10

**Tools**: MCP: Context7 (PyTorch, CUDA e sincronização) · Skill: NONE

**Done when**:
- [x] Codificadores falsos recebem os mesmos textos, na mesma ordem e com os mesmos parâmetros, primeiro CPU e depois GPU. Testar 0, 7 e mais de 32 textos distintos, sem ler ou alterar o parquet
- [x] Relógio falso comprova aquecimento descartado, três rodadas por dispositivo, sincronização e medianas. Tempos CPU [80, 120, 100] e GPU [60, 50, 40] ms dão aceleração 2×. Cobrir CPU mais rápida e empate
- [x] Runtime sem CUDA, falha de inicialização, falta de memória ou vetores GPU inválidos levam à CPU com motivo e sem tempo GPU inventado. Erro da CPU interrompe a medição
- [x] Preferência compatível é reutilizada. Mudança de modelo, lote ou ambiente invalida a escolha. Uma falha transitória permite usar a GPU de novo após recuperação
- [x] Relatório local contém identificação da amostra sem texto, metadados, medianas, vazões, razão e preferência. CI executa sem hardware CUDA
- [x] Gate check passes: quick
- [x] Test count: ≥ 6 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(embeddings): benchmark local generation devices on a shared sample`

---

### T6: Provedores no gerador de embeddings e tabela `modelo_emb`

**Effort**: high
**What**: Integrar T16 a `embeddar` e `ingerir`. Acrescentar `--dispositivo auto|cpu|cuda`, `--comparar-dispositivos` e as flags de estimativa/confirmação/regeneração da Jina. Importar Jina sem chamadas externas. Separar identidade persistente e disponibilidade de `modelo_emb`. Admitir troca de identidade só com `--substituir-modelo`.
**Where**: `src/projeto_b/embeddings.py`, `src/projeto_b/ingestao.py`, `src/projeto_b/__main__.py`, `src/projeto_b/db.py`, `sql/schema.sql`, `tests/integration/test_ingestao_modelos.py`
**Depends on**: T16, T3
**Requirement**: RF03.1–3, RF03.5–10, RF05 (dimensão indexável), RF04 (P2 Jina 3–9), modelo incompleto após reingestão

**Tools**: MCP: Context7 (sentence-transformers device) · Skill: NONE

**Done when**:
- [x] Parquet local compatível gerado "em outro ambiente" carrega com 0 recodificações; sha1 alterado → recodifica 1; identidade ausente/divergente → rejeição
- [x] Em `auto`, calibrar só quando há faltantes sem decisão compatível. Medição explícita funciona com cache completo e não altera os vetores. CPU vencedora gera em CPU mesmo com GPU disponível. Modos manuais não alteram a preferência
- [x] GPU vencedora passa por nova checagem antes de gerar. Simular CUDA ausente e erro de memória no segundo bloco. Retomar em CPU sem repetir o primeiro bloco, preservando a preferência e registrando o dispositivo efetivo. Jina e consultas não usam o comparativo
- [x] Falha da Jina simulada no meio → parquet mantém lotes já feitos; nova execução codifica só o resto
- [x] Rejeitar dimensão Jina acima de 2.000 antes de criar a tabela ou publicar uma carga
- [x] Cache Jina A com configuração B da mesma dimensão é rejeitado sem banco e na primeira carga; a identidade é lida do parquet, nunca inferida da variável de ambiente
- [x] Regeneração com confirmação grava identidade B sem reutilizar vetores A; interrupção preserva cada lote B já concluído e retoma sem `--regenerar`
- [x] Cache B validado com banco A: ingestão normal rejeita; `--substituir-modelo` troca vetores/índice/metadados atomicamente, incluindo mudança de dimensão; falha simulada mantém A completo
- [x] Ingestão Jina com cache incompleto faz 0 chamadas HTTP; flags `--estimar`, `--confirmar`, `--dispositivo` e `--regenerar` chegam ao fluxo correto
- [x] Atualizar só e5-base após alterar um trecho. A linha bge-m3 permanece com identidade A e `disponivel=false`. Completar A reativa o modelo. Tentar B com dimensões iguais e diferentes exige substituição explícita mesmo após invalidação. Falha restaura A inativo
- [x] Tabela física órfã sem metadados também exige reconstrução explícita. Migração de registros existentes preserva a identidade e confere cobertura antes de ativar
- [x] Gate check passes: full
- [x] Test count: ≥ 4 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(embeddings): support bge-m3 on gpu and jina provider`

---

### T7: Busca híbrida

**Effort**: high
**What**: `busca.hibrida` sobre `lexical` + `densa` + `rrf`.
**Where**: `src/projeto_b/busca.py`, `tests/integration/test_busca_hibrida.py`
**Depends on**: T6, T1
**Requirement**: RF08.3, RF08.4, edge case de lista densa menor

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Documento achado só pela lexical e documento achado só pela densa aparecem na híbrida
- [x] Lexical vazia → ordem da densa
- [x] Gate check passes: full
- [x] Test count: ≥ 3 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(busca): hybrid search with RRF`

---

### T8: Avaliação completa e latência

**Effort**: high
**What**: `avaliar` cobre lexical, bm25, densa e híbrida para os modelos disponíveis, com `Judged@10` e `data/resultados/latencia.csv`. Isolar a saída gerada da referência publicada.
**Where**: `src/projeto_b/avaliacao.py`, `src/projeto_b/config.py`, `src/projeto_b/__main__.py`, `tests/integration/test_avaliar.py`
**Depends on**: T7, T4, T5
**Requirement**: RF09.1, RF09.2, edge case de modelo sem tabela

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Mini-corpus com e5-base e um 2º modelo falso: linhas = (lexical + bm25 + 2×densa + 2×hibrida) × 3 grupos
- [x] Modelo registrado sem tabela é pulado com aviso
- [x] Modelo inativo ou sem metadados é pulado. Empates do RRF/BM25 preservam a ordem de `busca.*` nas métricas
- [x] Com Jina carregada, `avaliar --modelos e5-base,bge-m3` restringe métricas e latência aos dois modelos locais e não faz requisição à Jina
- [x] Ingerir e avaliar com referências preexistentes preserva todos os arquivos de `results/`, incluindo relatórios de truncamento e avisos. A saída da execução fica em `data/resultados/`
- [x] `latencia.csv` com p50 ≤ p95 para cada linha
- [x] Gate check passes: full
- [x] Test count: ≥ 3 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(avaliacao): full metrics grid and latency`

---

### T9: Recall do HNSW e escolha do `ef_search`

**Effort**: xhigh
**What**: `busca.densa_trechos` (índice/exata) e `avaliar --hnsw` gravando `hnsw_recall.csv` e a regra de escolha do `ef_search`.
**Where**: `src/projeto_b/busca.py`, `src/projeto_b/avaliacao.py`, `src/projeto_b/__main__.py`, `tests/integration/test_hnsw.py`
**Depends on**: T8
**Requirement**: RF09.3, RF09.4

**Tools**: MCP: Context7 (pgvector ef_search, enable_indexscan) · Skill: NONE

**Done when**:
- [x] Alternar exata → aproximada → exata na mesma conexão em transações independentes. Conferir os planos fora da medição, por modelo e valor de ef_search. Exigir o HNSW esperado só na aproximada
- [x] Simular dois planos exatos, índice incorreto ou grade incompleta. Mesmo com recall 1,0, a rodada falha sem escolher padrão ou substituir os resultados válidos
- [x] Fixture com dados suficientes para exercitar HNSW e vizinhos conhecidos retorna recall 1,0 com ef_search 400
- [x] Regra de escolha em tabela sintética completa (0,93 / 0,96 / 0,99 / 1,0 → 100. Se nenhum atingir 0,95 → 400 + aviso)
- [x] Gate check passes: full
- [x] Test count: ≥ 4 tests pass

**Tests**: integration (+ unit da regra) · **Gate**: full
**Commit**: `feat(avaliacao): measure HNSW recall against exact search`

---

### T10: Tabela comparativa com o artigo

**Effort**: medium
**What**: `results/artigo.csv` transcrito do artigo (todas as linhas da tabela de resultados; nenhuma estimada) e geração de `data/resultados/comparacao.md`.
**Where**: `results/artigo.csv`, `src/projeto_b/avaliacao.py`, `tests/integration/test_comparacao.py`
**Depends on**: T9
**Requirement**: RF09.5, edge case sem artigo.csv

**Tools**: MCP: navegador/arXiv para ler a tabela · Skill: NONE

**Done when**:
- [x] `artigo.csv` contém pelo menos BM25 G1 27,5 / G2 51,1 / G3 53,3 e OpenAI G1 47,3, e cada linha cita a tabela do artigo no commit
- [x] `comparacao.md` gerado; sem `artigo.csv` → só nossas linhas + aviso
- [x] Gate check passes: full
- [x] Test count: ≥ 2 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(avaliacao): compare results with JurisTCU paper`

---

### T11: Notebook e geração com seleção automática de dispositivo

**Effort**: medium
**What**: Documentar o ambiente CPU e a instalação CUDA opcional. Executar a comparação por ambiente na geração de e5-base e bge-m3, exportando o parquet do bge-m3.
**Where**: `notebooks/gerar_embeddings_colab.ipynb`, `README.md`, `pyproject.toml`, `uv.lock`, `results/truncamento_bge-m3.csv`
**Depends on**: T6
**Requirement**: RF03.1, RF03.4–10, RF02.6 (bge-m3)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Notebook clona, instala, roda `embeddar --modelo bge-m3` com seleção automática e baixa o parquet. Versão publicada sem outputs
- [x] Registrar a comparação por modelo no ambiente de geração ou a indisponibilidade real de CUDA. Com GPU utilizável, apresentar as duas medianas na mesma amostra e o dispositivo vencedor. Conferir o caminho CPU sem GPU. CI continua instalável em CPU
- [x] `ingerir --modelos e5-base,bge-m3` carrega com 0 recodificações (log)
- [x] Copiar apenas o relatório agregado `data/resultados/truncamento_bge-m3.csv` para `results/`
- [x] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `feat(notebooks): colab notebook to generate bge-m3 embeddings`

---

### T12: Geração Jina (estimar → confirmar → carregar)

**Effort**: medium
**What**: Rodar `embeddar --modelo jina --estimar`, confirmar o orçamento com o usuário e, se autorizado, rodar com `--confirmar` e `ingerir --modelos e5-base,bge-m3,jina`. Sem autorização ou saldo para a geração completa, manter T12 e RF04 pendentes e prosseguir com T13 local.
**Where**: `data/resultados/jina_uso.json` (publicar apenas modelo, dimensão, trechos e tokens em `results/`). `data/cache/emb/jina.parquet` fica fora do git
**Depends on**: T11, T3
**Requirement**: RF04

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Estimativa de tokens mostrada ao usuário antes da geração completa
- [x] `emb_jina` com contagem igual à de `trecho`; `modelo_emb` registra o `JINA_MODEL`
- [x] `results/jina_uso.json` gravado com modelo, dimensão, trechos e tokens
- [x] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `chore(results): record jina model and token usage` (só metadados; nenhum vetor no git)

---

### T13: Comparação local e publicação da rodada com Jina

**Effort**: medium
**What**: Executar `avaliar --modelos e5-base,bge-m3 --hnsw`, atualizar `EF_SEARCH` após validar os planos e repetir sem `--hnsw`. Publicar relatórios agregados de `data/resultados/` por cópia explícita e revisada. Após T12, repetir o protocolo incluindo `jina`.
**Where**: `results/`, `src/projeto_b/modelos.py`
**Depends on**: T11, T5, T10
**Requirement**: RF04 (rodada comercial), RF09, RF10, critérios "tabela completa", "recall do HNSW", "meta mínima"

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Rodada local com e5-base e bge-m3, sem chamadas à Jina, produz 18 linhas. Após T12, a rodada comercial exige 24 para concluir RF04. Nunca duplicar lexical ou BM25
- [x] Publicação seleciona apenas métricas, latências, recall, comparação e avisos revisados. Uma reprodução local não substitui a versão publicada
- [x] `EF_SEARCH` gravado por modelo; recall ≥ 0,95 ou aviso documentado
- [x] Resultado da meta mínima (nDCG@10 G1 > 27,5?) anotado na mensagem do commit
- [x] Gate check passes: build

**Tests**: none (execução real; código já testado) · **Gate**: build
**Commit**: `chore(results): full comparison on JurisTCU`

---

### T14: Revisão manual do gabarito

**Effort**: low
**What**: `avaliar --revisao` cria ou retoma uma amostra por identidade. O usuário preenche notas individuais localmente. Publicar apenas os agregados, com lista de arquivos permitidos no Git.
**Where**: `src/projeto_b/avaliacao.py`, `src/projeto_b/__main__.py`, `tests/integration/test_revisao.py`, `.gitignore`, `data/revisoes/julgados/<revisao_id>/`
**Depends on**: T13
**Requirement**: CA-Julgados (P2 Análise 1, 2, 4), AD-007

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Teste com semente 42 reproduz 7/7/6 no manifesto, incluindo consulta sem itens. CSV contém apenas não julgados. Resolver empate do pior par deterministicamente
- [x] Repetir preserva notas. Trocar par, configuração, ranking, corpus ou gabarito cria nova revisão vazia sem apagar a anterior. Rejeitar duplicatas e notas inválidas
- [x] Conferir contagens e percentual com revisão parcial, completa e sem notas. Nenhuma pergunta, resposta, trecho ou nota individual entra em `results/`
- [x] Substituir a exceção ampla de CSVs por uma lista de artefatos autorizados e ignorar também os antigos caminhos de revisão e respostas em `results/`. `git check-ignore` cobre revisao_julgados.csv, rag_revisao.csv e rag_respostas.jsonl
- [x] Revisão humana feita (passo manual do usuário) e percentual versionado
  - Percentual versionado em 2026-12-22: 184 de 184 itens com nota, 40,2% positivas. As notas foram atribuídas por um LLM (Claude Opus 5.6) em 2026-12-22, a pedido do autor, e depois revisadas pelo autor, que mudou algumas. O autor confirmou a revisão em 2026-12-22, e o percentual não mudou
- [x] Gate check passes: full
- [x] Test count: ≥ 2 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(avaliacao): manual review of unjudged documents`

---

### T15: Notebook de análise de erros

**Effort**: medium
**What**: `notebooks/analise_erros.ipynb` conforme P2 Análise 3.
**Where**: `notebooks/analise_erros.ipynb`
**Depends on**: T14
**Requirement**: P2 Análise 3, critério "meta mínima" (explicação se não atingida)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Lista consultas do G1 com nDCG@10 densa < lexical − 0,2, com top 3 de cada modo
- [x] Conclusão agregada em Markdown. Remover outputs e exemplos reais do arquivo versionado. Confirmar que um enunciado sentinela não aparece no notebook salvo
- [x] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `docs(notebooks): error analysis of dense vs lexical`

---

## Parallel Execution Map

```
Phase 1:  { T1 [P], T2 [P], T3 [P], T4 [P], T5 [P] }
Phase 2:  T2 → T16 → T6 (+T3) → T7 (+T1) → T8 (+T4, T5) → T9 → T10
Phase 3:  T6 → T11 → T13 (+T5, T10) → T14 → T15
               T11 → T12 (+T3, geração completa após autorização) → repetir T13–T15 com Jina
```

---

## Task Granularity Check

| Task | Scope | Status |
| ---- | ----- | ------ |
| T1–T5 | 1 função/módulo cada | ✅ Granular |
| T16 | Medição e decisão por dispositivo | ✅ Granular |
| T6 | Despacho de provedor + tabela de metadados | ⚠️ OK (mesma mudança de ingestão) |
| T7, T8, T10 | 1 função cada | ✅ Granular |
| T9 | 1 função de busca + 1 rotina de avaliação | ⚠️ OK (uma só medida) |
| T11–T13, T15 | Geração, publicação ou notebook | ✅ Granular |
| T14 | Revisão com persistência local e regras dos arquivos | ⚠️ Validar o ciclo completo |

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| ---- | ---------------------- | ------------- | ------ |
| T1–T5 | None | Phase 1 sem setas | ✅ Match |
| T16 | T2 | T2 → T16 | ✅ Match |
| T6 | T16, T3 | T16 → T6 (+T3) | ✅ Match |
| T7 | T6, T1 | T6 → T7 (+T1) | ✅ Match |
| T8 | T7, T4, T5 | T7 → T8 (+T4, T5) | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |
| T11 | T6 | T6 → T11 | ✅ Match |
| T12 | T11, T3 | T11 → T12 (+T3) | ✅ Match |
| T13 | T11, T5, T10 | T11 → T13 (+T5, T10) | ✅ Match |
| T14 | T13 | T13 → T14 | ✅ Match |
| T15 | T14 | T14 → T15 | ✅ Match |

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| ---- | --------------------------- | --------------- | --------- | ------ |
| T1 | Lógica pura | unit | unit | ✅ OK |
| T2 | Lógica pura | unit | unit | ✅ OK |
| T3 | Cliente externo | unit | unit | ✅ OK |
| T4 | Lógica pura | unit | unit | ✅ OK |
| T5 | Lógica pura | unit | unit | ✅ OK |
| T16 | Decisão de dispositivo e cronômetro falso | unit | unit | ✅ OK |
| T6 | Orquestração/SQL | integration | integration | ✅ OK |
| T7 | SQL/orquestração | integration | integration | ✅ OK |
| T8 | Orquestração | integration | integration | ✅ OK |
| T9 | SQL + orquestração | integration | integration | ✅ OK |
| T10 | Orquestração + dados transcritos | integration | integration | ✅ OK |
| T11 | Notebook | none | none | ✅ OK |
| T12 | Execução de dados | none | none | ✅ OK |
| T13 | Execução + constante `EF_SEARCH` (valor, sem lógica nova) | none | none | ✅ OK |
| T14 | Orquestração | integration | integration | ✅ OK |
| T15 | Notebook | none | none | ✅ OK |
