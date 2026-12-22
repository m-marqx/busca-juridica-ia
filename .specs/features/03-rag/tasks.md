# 03 — RAG — Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Design**: `.specs/features/03-rag/design.md`
**Status**: Implementada e verificada (2026-12-22). Revisão da T10 feita pelo autor
**Pré-requisito**: busca densa com bge-m3 da feature 02 verificada (AD-011). A rodada comercial da Jina não bloqueia o RAG.

---

## Test Coverage Matrix

> Same guidelines as feature 01 (PRD RNF04, AD-006). Strong defaults applied.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Lógica pura (`rag.montar_prompt`, `rag.analisar_resposta`, `avaliacao_rag.precisao_citacoes`) | unit | Todos os ramos; 1:1 com ACs; todos os edge cases | `tests/unit/test_rag*.py` | `uv run pytest -m "not integration" -q` |
| Codificação da consulta (`embeddings.codificar_consulta`) | unit (CUDA e modelos falsos) | Todos os ramos: GPU utilizável, ausente, falha na carga, falha na consulta, erro que não é da GPU | `tests/unit/test_embeddings.py` | `uv run pytest -m "not integration" -q` |
| Repasse do dispositivo (`busca`, `avaliacao`) | integration (mini-corpus) | Padrão na CPU, repasse na densa e na híbrida, `revisao_id` inalterado | `tests/integration/test_busca_*.py`, `test_revisao.py` | `uv run pytest -m integration -q` |
| Cliente externo (`llm`) | unit (cliente OpenAI falso) | Identidade de cache, fallback permitido/proibido, intervalo por tentativa, variáveis ausentes, bloqueio de variantes pagas, chave fora de logs | `tests/unit/test_llm.py` | `uv run pytest -m "not integration" -q` |
| Orquestração com banco (`rag.responder`, `avaliacao_rag.avaliar_rag`, CLI) | integration (LLM falso + mini-corpus) | Modelo fixo, retomada por execução, exit 2 em 429/exit 1 em indisponibilidade, revisão isolada | `tests/integration/test_rag*.py` | `uv run pytest -m integration -q` |
| Fixtures e execuções reais | none | — | — | build gate |

## Parallelism Assessment

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --------- | -------------- | --------------- | -------- |
| unit | Yes | `tmp_path` para o cache; clientes falsos | Design |
| integration | No | Banco de teste compartilhado | `tests/integration/conftest.py` |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | Tasks só com testes unitários | `uv run ruff check . && uv run pytest -m "not integration" -q` |
| Full | Tasks com testes de integração | `docker compose up -d db && uv run ruff check . && uv run pytest -q` |
| Build | Fim de fase e tasks sem código | `uv run ruff check . && uv run ruff format --check . && docker compose up -d db && uv run pytest -q` |

---

## Execution Plan

### Phase 1: Lógica e cliente (Parallel OK)

```
T1 ──→ T2
{ T3 [P] → T4, T5 [P], T11 [P] }
```

### Phase 2: Orquestração (Sequential)

```
T2, T3, T4, T11 ──→ T6 ──→ T7 (+T5) ──→ T8
```

### Phase 3: Execução real (Sequential)

```
T8 ──→ T9 ──→ T10
```

---

## Task Breakdown

### T1: Confirmar slugs no OpenRouter e `.env.example`

**Effort**: low
**What**: Consultar `GET https://openrouter.ai/api/v1/models`, achar os slugs `:free` do Nemotron 3.5 Super VL e do GLM 5.3, confirmar com o usuário (feito em 2026-12-21) e acrescentar `OPENROUTER_API_KEY`, `OPENROUTER_MODEL`, `OPENROUTER_MODEL_FALLBACK` ao `.env.example` (sem valores secretos). Conferir também se algum deles é modelo de raciocínio e como desativar o raciocínio.
**Where**: `.env.example`
**Depends on**: None
**Requirement**: AD-002

**Tools**: MCP: Context7 (`/websites/openrouter_ai`) · Skill: NONE

**Done when**:
- [x] Slugs confirmados pelo usuário e anotados no `.env.example` como comentário
- [x] Documentar o envio de perguntas ao provedor no `.env.example` e manter o aviso previsto pelo RNF06 na entrega da feature 04
- [x] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `chore: document OpenRouter variables`

---

### T2: Cliente LLM com cache e fallback

**Effort**: high
**What**: `llm.gerar`, `identidade_geracao` e `LLMIndisponivel`: restrição a variantes `:free`, cache completo de parâmetros, opção `permitir_fallback`, intervalo por tentativa no cliente e retries automáticos do SDK desabilitados.
**Where**: `src/projeto_b/llm.py`, `tests/unit/test_llm.py`
**Depends on**: T1
**Requirement**: RF11 (P1 Cliente 1–8)

**Tools**: MCP: Context7 (openai python SDK, base_url, timeout) · Skill: NONE

**Done when**:
- [x] Sem chave ou variável do modelo selecionado → LLMIndisponivel nomeando a variável; modelo explícito do reserva funciona sem OPENROUTER_MODEL
- [x] Principal pago, reserva paga selecionada após 429 e alvo explícito pago falham antes de acessar cache ou API do modelo inválido. Conferir zero chamadas pagas. Uma troca de configuração após T1 também é rejeitada
- [x] 2ª chamada igual → `do_cache = True` e 0 chamadas ao cliente falso
- [x] Principal 429 → fallback responde e `modelo` = fallback; sem fallback definido → `LLMIndisponivel(429)`
- [x] Falha dupla → `LLMIndisponivel` com último status
- [x] Timeout e perda de conexão no principal → fallback; 400, 401 e 404 → `LLMIndisponivel(status)` sem fallback
- [x] HTTP 200 com `error`, sem `choices` ou com `finish_reason = "error"` → mesma falha que o status em `error.code`, sem gravar cache
- [x] Principal e reserva recebem cada um os próprios parâmetros: raciocínio desligado e 600 tokens por padrão; esforço `low` e 4.000 tokens no `z-ai/glm-5.3:free`
- [x] Valor da chave ausente de logs (caplog), mensagens e arquivo de cache
- [x] Arquivo de cache escrito de forma atômica
- [x] Alterar max_tokens, temperature ou opções de raciocínio muda geracao_id e chama o cliente; cache antigo sem identidade completa é ignorado
- [x] Principal falha → resposta do reserva é salva só na chave do reserva; pedido posterior com permitir_fallback=false não a reutiliza e não chama o reserva
- [x] Relógio falso confirma ≥ 4 s por tentativa remota, incluindo fallback; cache hit não espera; configuração do SDK não adiciona retries
- [x] Gate check passes: quick
- [x] Test count: ≥ 7 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(llm): openrouter client with cache and fallback`

---

### T3: Montagem do prompt [P]

**Effort**: low
**What**: `rag.RECUSA` e `rag.montar_prompt`.
**Where**: `src/projeto_b/rag.py`, `tests/unit/test_rag_prompt.py`
**Depends on**: None
**Requirement**: RF11 (P1 Resposta 1, 2)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Cobrir 1, 2 e 5 documentos numerados apenas até N, na ordem original, com metadados disponíveis, enunciado e excerto cortado em 300 palavras
- [x] Prompt de sistema contém a frase de recusa exata e a instrução de citar [n]
- [x] Gate check passes: quick
- [x] Test count: ≥ 3 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(rag): build numbered prompt with refusal rule`

---

### T4: Análise da resposta

**Effort**: medium
**What**: `rag.analisar_resposta`.
**Where**: `src/projeto_b/rag.py`, `tests/unit/test_rag_analise.py`
**Depends on**: T3
**Requirement**: RF11 (P1 Resposta 3–6), edge cases

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] `[1]`, `[1, 2]`, `[1][2]` reconhecidos; `[7]` removido e `citacoes_invalidas = 1`
- [x] Com duas fontes, `[1, 3][2]` produz 1, 2 e um inválido. Com uma, `[3]` produz zero fontes e `sem_citacao=true`. `[0]` nunca aponta para o último documento
- [x] Repetidas listadas uma vez, na ordem da 1ª aparição
- [x] Frase inteira com variações de caixa e espaços → recusa sem citações. Frase seguida de marcador ou de afirmação com [1] → análise normal, sem recusa, preservando [1] se válida
- [x] Sem citação válida e sem recusa → `sem_citacao = true`; texto vazio → `sem_citacao = true`
- [x] Gate check passes: quick
- [x] Test count: ≥ 8 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(rag): parse citations and refusal`

---

### T5: Métrica de precisão das citações [P]

**Effort**: medium
**What**: `avaliacao_rag.precisao_citacoes` e fixture `tests/fixtures/fora_dominio.json` (10 perguntas).
**Where**: `src/projeto_b/avaliacao_rag.py`, `tests/unit/test_rag_metricas.py`, `tests/fixtures/fora_dominio.json`
**Depends on**: None
**Requirement**: RF12 (P1 Avaliação 2, 3), edge case sem nota ≥ 2

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Caso conhecido: 4 citações válidas, notas 3, 2, 1, não julgada → precisão 50,0; não julgadas 25,0
- [x] Execução sem nenhuma citação válida → precisão null, sem divisão por zero nem 100% artificial
- [x] `recusas_fora_dominio` usa `x/10`. Nove recusas exatas e uma frase seguida de afirmação dão 9/10. Conferir custo zero com variante `:free` e excluir índices inválidos do denominador da precisão
- [x] Fixture com exatamente 10 perguntas sem relação com controle externo
- [x] Gate check passes: quick
- [x] Test count: ≥ 4 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(avaliacao): citation precision metric`

---

### T6: `rag.responder`

**Effort**: high
**What**: Orquestração recuperar_documentos (busca densa com bge-m3 e consulta na GPU, compartilhada) → prompt → LLM → análise, repassando modelo, parâmetros e permitir_fallback; aceitar documentos_preparados somente como argumento interno.
**Where**: `src/projeto_b/rag.py`, `tests/integration/test_rag_responder.py`
**Depends on**: T2, T3, T4, T11
**Requirement**: RF11 (P1 Resposta 1, 3, 7)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Mini-corpus + LLM falso que cita [1] e [3] → `citacoes` com os documentos 1 e 3 da busca, `documentos` com 5
- [x] Com dois documentos, o prompt só contém 1 e 2. Resposta com `[1, 3][2]` é analisada sem acesso à posição ausente
- [x] Padrão: `busca.densa` com `bge-m3`, k = 5 e `dispositivo="cuda"`. `modo="hibrida"` e `modelo_emb="e5-base"` funcionam quando pedidos
- [x] Busca vazia → recusa e 0 chamadas ao LLM; `modelo_llm = None`
- [x] Avaliação passa documentos_preparados e não executa outra recuperação; a ordem usada no prompt coincide com a identidade calculada antes da geração
- [x] permitir_fallback=false chega ao cliente; padrão do atendimento continua true
- [x] Gate check passes: full
- [x] Test count: ≥ 3 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(rag): answer questions with cited acórdãos`

---

### T7: Comando `avaliar-rag`

**Effort**: high
**What**: `avaliacao_rag.avaliar_rag` + CLI: slug alvo fixo e fallback desabilitado, execucao_id derivado da configuração e dos prompts/contextos preparados pelo caminho compartilhado, gravação incremental e retomada por execução; intervalo no cliente LLM; exit 2 em 429 e exit 1 em outras falhas.
**Where**: `src/projeto_b/avaliacao_rag.py`, `src/projeto_b/__main__.py`, `tests/integration/test_avaliar_rag.py`
**Depends on**: T6, T5
**Requirement**: RF12 (P1 Avaliação 1, 3–6), P2 Modelo reserva

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Mini-corpus + LLM falso: JSONL em `data/revisoes/rag/` e métricas em `data/resultados/` com os campos da spec. Rodar duas vezes sem alterar o diretório de publicação
- [x] 429 na 3ª pergunta → 2 linhas gravadas, exit 2 e mensagem da spec; timeout/503 → exit 1 e mensagem de indisponibilidade; nenhuma falha chama o reserva
- [x] Mesma configuração retoma da 3ª pergunta, sem duplicar linhas; linha JSONL final interrompida é descartada sem perder as completas; métricas finais só após concluir o conjunto
- [x] Alterar max_tokens, raciocínio, prompt/contexto, recuperação, gabarito ou slug produz outro execucao_id; registros antigos não são tratados como respostas dessa execução
- [x] `--modelo-llm fallback` usa exclusivamente o slug do reserva; modelo efetivo diferente do alvo é rejeitado; recusa sem LLM continua na execução do alvo
- [x] Intervalo por tentativa verificado no cliente; avaliação não adiciona outro sleep; reexecutar a mesma execução completa atualiza uma linha de métricas, sem duplicá-la
- [x] Gate check passes: full
- [x] Test count: ≥ 5 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(cli): avaliar-rag with resume and rate limiting`

---

### T8: Revisão manual (`--revisao`)

**Effort**: medium
**What**: Geração e leitura de `data/revisoes/rag/rag_revisao.csv` e do `.md` com os documentos de cada linha.
**Where**: `src/projeto_b/avaliacao_rag.py`, `src/projeto_b/__main__.py`, `src/projeto_b/rag.py` (só a extração de `campos_do_prompt`), `tests/integration/test_rag_revisao.py`
**Depends on**: T7
**Requirement**: RF12 (P1 Revisão 1–3)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] 1ª execução: 30 linhas (ou todas as G3 do mini-corpus), semente 42, colunas da spec vazias
- [x] Com `s`/`n` preenchidos: `pct_fiel` e `pct_citacoes_corretas` corretos sobre as linhas preenchidas
- [x] `rag_revisao_<execucao_id>.md` traz pergunta, resposta e documentos do prompt das linhas sorteadas
- [x] Valor diferente de s, n ou vazio → exit 1, sem alterar arquivos
- [x] Execução seguinte não sobrescreve as notas já preenchidas
- [x] Notas de outro execucao_id/modelo não entram nas métricas atuais; criar revisão para nova configuração preserva as notas antigas e inicia as novas vazias
- [x] Gate check passes: full
- [x] Test count: ≥ 3 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(avaliacao): manual review sheet for RAG answers`

---

### T9: Avaliação real do RAG

**Effort**: medium
**What**: Rodar `avaliar-rag` (principal) no JurisTCU até completar 60 perguntas; depois `--modelo-llm fallback`, cada rodada sem troca automática de modelo. Executar sem tráfego concorrente da API/outros processos. Com 1.000 req/dia e sem outras cargas, os dois cabem num dia.
**Where**: `data/revisoes/rag/rag_respostas.jsonl` e `data/resultados/rag_metricas.csv`. Publicar somente `results/rag_metricas.csv`, liberado por nome no `.gitignore`
**Depends on**: T8
**Requirement**: RF12, critério de aceite do RAG

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] `rag_metricas.csv` com a linha do modelo principal e `recusas_fora_dominio`
- [x] Linhas principal/reserva com execucao_id distintos e n_g3=50; em cada execução, toda geração foi feita pelo slug alvo
- [x] Dispositivo e ambiente da rodada registrados aqui, com a comparação dos cinco documentos entre GPU e CPU nas 60 perguntas
- [x] Verificar que o texto sentinela de uma pergunta e de um documento não aparece nos arquivos publicados. Confirmar que respostas e cache permanecem ignorados pelo Git
- [x] Gate check passes: build

**Rodada do principal** (2026-12-22, 13:33–13:38, sem interrupção): `nvidia/nemotron-3.5-super-vl:free`, execução `ea164064d6cb0218f`, RTX 3070, `.venv-cuda` com torch 2.16.0+cu132, consultas codificadas na GPU. Precisão das citações 77,8%; citações não julgadas 21,0%; 0,0% sem citação; 0,0% de recusa no G3; 10/10 recusas fora do domínio; 217.733 tokens de entrada e 8.252 de saída. Nenhuma citação inválida e nenhuma resposta vazia.

**GPU e CPU**: a recuperação refeita nos dois dispositivos deu os mesmos cinco documentos, na mesma ordem, e o mesmo `execucao_id` nas 60 perguntas. O Verifier repetiu a comparação com o mesmo resultado.

**Rodada do reserva** (2026-12-22, 14:40–14:45, mesmo ambiente): `nvidia/nemotron-3-ultra-550b-a55b:free`, execução `e34771321071ba68a`, com os parâmetros padrão e sem nenhum 429. O usuário pediu o teste e, vendo os números, escolheu esse modelo no lugar do GLM (AD-014). Precisão das citações 81,1%; citações não julgadas 18,9%; 0,0% sem citação; 0,0% de recusa no G3; 10/10 recusas fora do domínio; 217.733 tokens de entrada e 7.267 de saída. Nenhuma citação inválida e nenhuma resposta vazia.

**Reserva anterior, rodada incompleta** (2026-12-22): `z-ai/glm-5.3:free`, execução `eb611e42b32cbd74f`. Das 12 tentativas entre 13:38 e 14:39, 11 pararam em 429 já na primeira chamada, e a das 14:33 respondeu 3 das 60 perguntas antes do 429. As 20 chamadas de sondagem entre 12:45 e 13:15 também deram 429. O limite é do provedor, compartilhado entre os usuários (`upstream_provider_shared_pool`), não da conta. As três respostas continuam em `data/`. Nenhuma linha desse modelo foi publicada.

**Tests**: none · **Gate**: build
**Commit**: `chore(results): RAG evaluation on G3 and out-of-domain`

---

### T10: Revisão humana das 30 respostas

**Effort**: low
**What**: Executar `avaliar-rag --revisao` para o principal. O usuário preenche as notas localmente. Rodar de novo, preservar o execucao_id e publicar apenas as métricas agregadas.
**Where**: `data/revisoes/rag/rag_revisao.csv` e `data/resultados/rag_metricas.csv`. Versionar apenas `results/rag_metricas.csv`
**Depends on**: T9
**Requirement**: RF12 (revisão de 30)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] 30 linhas preenchidas pelo usuário (passo manual)
- [x] Percentuais de fidelidade e citações corretas publicados. Revisões individuais permanecem ignoradas e disponíveis para retomada local
- [x] Gate check passes: build

**Resultado** (2026-12-22): execução `ea164064d6cb0218f`, 30 linhas preenchidas e nenhuma pendente. `fiel`: 23 de 30 (76,7%). `citacoes_corretas`: 20 de 30 (66,7%). O comando usou as respostas gravadas, sem chamar o LLM. A linha do reserva fica sem esses percentuais, porque só o principal foi revisado.

**Origem das notas**: dadas pelo autor. Depois, a pedido do autor, um LLM (Claude) releu a revisão e corrigiu o texto de 9 observações. A comparação do arquivo anterior com o final deu 0 notas diferentes.

**Gate**: só resultados e documentos mudaram. O gate vale pelo CI verde em `main` (`924c316`), com o mesmo código; lint, formatação e testes unitários foram repetidos aqui. Os testes de integração não foram repetidos.

**Tests**: none · **Gate**: build
**Commit**: `chore(results): manual review of 30 RAG answers`

---

### T11: Codificação da consulta na GPU [P]

**Effort**: medium
**What**: `embeddings.codificar_consulta` com `dispositivo="cuda"` e volta para a CPU, repassado por `busca.densa` e `busca.hibrida`. O padrão continua `"cpu"`. O número segue a ordem de criação: a task roda na fase 1, antes da T6.
**Where**: `src/projeto_b/embeddings.py`, `src/projeto_b/busca.py`, `src/projeto_b/avaliacao.py` (só `_parametros`), `tests/unit/test_embeddings.py`, `tests/integration/test_busca_densa.py`, `tests/integration/test_busca_hibrida.py`, `tests/integration/test_revisao.py`
**Depends on**: None
**Requirement**: RF11 (P1 GPU 1–6), AD-011

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] CUDA utilizável → a consulta, com o prefixo do modelo, chega ao codificador da GPU e a CPU não é usada
- [x] CUDA ausente ou reprovada em `verificar_cuda` → CPU, sem erro
- [x] Falha própria da GPU na carga ou na 2ª consulta → a mesma consulta sai da CPU, a memória é liberada e a consulta seguinte não tenta a GPU
- [x] Erro que não é da GPU é propagado, sem passar para a CPU
- [x] Várias consultas → uma verificação e uma carga por modelo; o dispositivo e o motivo da volta são impressos uma vez
- [x] Sem o argumento, `codificar_consulta`, `busca.densa` e `busca.hibrida` usam a CPU mesmo com CUDA utilizável; a Jina ignora a opção
- [x] `_parametros` da densa e da híbrida tem as mesmas chaves e valores de antes, e o `revisao_id` não muda
- [x] Rodada real na RTX 3070, fora dos testes: p50 por consulta na GPU e na CPU e cosseno mínimo entre as duas
- [x] Os 486 testes anteriores continuam verdes, sem alteração
- [x] Gate check passes: full
- [x] Test count: ≥ 7 tests pass

**Tests**: unit, integration · **Gate**: full
**Commit**: `feat(embeddings): encode queries on the gpu with cpu fallback`

---

## Parallel Execution Map

```
Phase 1:  T1 → T2        { T3 [P] → T4, T5 [P], T11 [P] }
Phase 2:  T2, T3, T4, T11 ──→ T6 ──→ T7 (+T5) ──→ T8
Phase 3:  T8 ──→ T9 ──→ T10
```

---

## Task Granularity Check

| Task | Scope | Status |
| ---- | ----- | ------ |
| T1 | Pesquisa + 1 arquivo de config | ✅ Granular |
| T2 | 1 módulo | ✅ Granular |
| T3, T4 | 1 função cada | ✅ Granular |
| T5 | 1 função + fixture | ⚠️ OK (fixture é dado do mesmo teste) |
| T6 | 1 função | ✅ Granular |
| T7 | 1 comando | ✅ Granular |
| T8 | 1 opção do comando | ✅ Granular |
| T9, T10 | 1 execução cada | ✅ Granular |
| T11 | 1 função e o repasse do argumento | ✅ Granular |

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| ---- | ---------------------- | ------------- | ------ |
| T1 | None | — | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3, T5, T11 | None | Phase 1 [P] | ✅ Match |
| T4 | T3 | T3 → T4 | ✅ Match |
| T6 | T2, T3, T4, T11 | T2, T3, T4, T11 → T6 | ✅ Match |
| T7 | T6, T5 | T6 → T7 (+T5) | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |
| T9 | T8 | T8 → T9 | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| ---- | --------------------------- | --------------- | --------- | ------ |
| T1 | Config | none | none | ✅ OK |
| T2 | Cliente externo | unit | unit | ✅ OK |
| T3 | Lógica pura | unit | unit | ✅ OK |
| T4 | Lógica pura | unit | unit | ✅ OK |
| T5 | Lógica pura | unit | unit | ✅ OK |
| T6 | Orquestração com banco | integration | integration | ✅ OK |
| T7 | Orquestração + CLI | integration | integration | ✅ OK |
| T8 | Orquestração | integration | integration | ✅ OK |
| T9 | Execução real | none | none | ✅ OK |
| T10 | Execução real | none | none | ✅ OK |
| T11 | Codificação da consulta + repasse | unit, integration | unit, integration | ✅ OK |
