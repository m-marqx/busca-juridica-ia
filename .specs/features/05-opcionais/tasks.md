# 05 — Opcionais — Tasks

## Execution Protocol (MANDATORY -- do not skip)

Implement these tasks with the `tlc-spec-driven` skill: **activate it by name and follow its Execute flow and Critical Rules.** Do not search for skill files by filesystem path. The skill is the source of truth for the full flow (per-task cycle, sub-agent delegation, adequacy review, Verifier, discrimination sensor).

**If the skill cannot be activated, STOP and tell the user — do not proceed without it.**

---

**Design**: `.specs/features/05-opcionais/design.md`
**Status**: T1–T9 concluídas. T10–T17 implementadas (AD-017 e AD-018), com o registro em [validation-rf16.md](validation-rf16.md). Falta o aceite manual do primeiro minuto (T17).
**Pré-requisito**: features 01–04 verificadas.

---

## Test Coverage Matrix

> Same guidelines as feature 01 (PRD RNF04, AD-006). Strong defaults applied. Interface: no Python guideline applies; strong default for UI = e2e smoke on every AC path.

| Code Layer | Required Test Type | Coverage Expectation | Location Pattern | Run Command |
| ---------- | ------------------ | -------------------- | ---------------- | ----------- |
| Busca com filtros, rotas novas | integration | Todos os filtros × modos; erros 422/503; edge cases | `tests/integration/test_*.py` | `uv run pytest -m integration -q` |
| `rerank` (lógica de reordenação) | unit (cross-encoder falso) | Ordem, corte em 50, lista menor | `tests/unit/test_rerank.py` | `uv run pytest -m "not integration" -q` |
| Interface (`web/`) | e2e (Playwright) | RF16 AC 1–15 nos três navegadores, com axe, teclado e telas estreitas. Conferir o uso de shadcn/ui também na revisão do código | `web/e2e/*.spec.ts` | `cd web && npx playwright test` |
| Infra (`web/Dockerfile`, Compose) | none | — | — | build gate |

## Parallelism Assessment

| Test Type | Parallel-Safe? | Isolation Model | Evidence |
| --------- | -------------- | --------------- | -------- |
| unit | Yes | Sem estado | — |
| integration | No | Banco compartilhado | `tests/integration/conftest.py` |
| e2e | Yes | API interceptada com `page.route` por teste | Design |

## Gate Check Commands

| Gate Level | When to Use | Command |
| ---------- | ----------- | ------- |
| Quick | Tasks só com unit | `uv run ruff check . && uv run pytest -m "not integration" -q` |
| Full | Tasks com integração | `docker compose up -d db && uv run ruff check . && uv run pytest -q` |
| UI | Tasks da interface | `cd web && npm run lint && npm run build && npx playwright test` |
| Build | Fim das fases 1 a 3 | `uv run ruff check . && uv run ruff format --check . && docker compose up -d db && uv run pytest -q && docker compose --profile ui build` |

---

## Execution Plan

As fases 1 a 3 registram a entrega verificada. A migração começa na fase 4, dentro do projeto `web/` existente.

### Phase 1: Filtros e rerank no backend (Sequential — integração)

```
T1 ──→ T2 ──→ T4 (+T3)
T3 [P]
```

### Phase 2: Medição (Sequential)

```
T4 ──→ T5
```

### Phase 3: Interface (Sequential)

```
T2 ──→ T6 ──→ T7 ──→ T8 ──→ T9 (+T5)
```

---

### Phase 4: Migração para shadcn/ui

```
T9 ──→ T10 ──→ T11 ──→ T12
```

As três tarefas compartilham a folha de estilos e a suíte de testes das duas páginas. Executar em sequência com a skill `shadcn`. Para preparar os testes, rodar `npm ci` e `npx playwright install` em `web/`. O gate UI usa Chromium, Firefox e WebKit. Manter a cobertura dos [88 cenários por navegador](context.md#diagnóstico-do-front-end) e acrescentar as verificações que faltam em cada tarefa.

---

### Phase 5: Demonstração e correções

```
T12 ──→ T13 ──→ T14 ──→ T15 ──→ T16 ──→ T17
```

Executar na ordem indicada. T13 e T14 resolvem o primeiro minuto. T15 reutiliza a apresentação de origem e deve preservar a comparação já testada. T16 liga as páginas e T17 adapta o conjunto ao celular. As tarefas compartilham arquivos e a saída de build. O paralelismo do Playwright vale para cenários isolados, não para builds concorrentes em `web/`.

**Verificação comum de T10 a T17.** Na raiz, executar o gate UI em um shell com suporte a `&&`. Registro por tarefa com total por navegador, falhas, repetições e evidências. Preservar os 88 cenários originais por navegador. Os mínimos abaixo são pisos de planejamento, não resultados observados. De T13 em diante, acrescentar ao menos um novo teste por tarefa e nunca diminuir a contagem anterior. Revisar cobertura por comportamento mesmo se o total passar. Falha ou teste ignorado de um caminho obrigatório deixa a tarefa pendente.

**Compose em T12 e T17.** Na raiz, com a porta 3000 livre, executar `docker compose --profile ui up -d --build web`. Aguardar `web` saudável em `docker compose --profile ui ps`. Conferir a origem da API gravada no build e a interceptação em `web/e2e/api.ts` (padrão `http://localhost:8000`). Em PowerShell, a partir de `web/`, executar `$env:E2E_URL='http://localhost:3000'` e `npx playwright test` em sessão dedicada. A suíte deve usar o contêiner, carregar os recursos das duas rotas e nunca atingir um provedor real. Manter a validação original intacta e registrar a nova em `validation-rf16.md` ao executar.

## Task Breakdown

### T1: Filtros nas buscas

**Effort**: xhigh
**What**: Filtros nos três modos; densa filtrada exata em todos os trechos elegíveis, agregada por documento antes de LIMIT k; caminho sem filtros mantém HNSW.
**Where**: `src/projeto_b/busca.py`, `sql/`, `src/projeto_b/avaliacao.py` (só para manter os ids das revisões), `tests/integration/test_busca_filtros.py`
**Depends on**: None (feature 04)
**Requirement**: RF17 (AC 1, 2)

**Tools**: MCP: Context7 (pgvector distância exata; PostgreSQL EXPLAIN) · Skill: NONE

**Done when**:
- [x] Cada filtro sozinho e combinados: todos os resultados satisfazem, nos três modos
- [x] Densa filtrada retorna documento que estava fora dos `n_trechos` sem filtro
- [x] Fixture seletiva com todos os elegíveis fora do top-N global retorna ranking exato esperado; muitos trechos de um documento não impedem retornar k documentos distintos quando há elegíveis suficientes
- [x] EXPLAIN confirma pontuação exata dos elegíveis e agrupamento antes do corte; caminho sem filtros mantém o teste HNSW da feature 01
- [x] Documento sem ano fica fora quando há filtro de ano
- [x] `revisao_id` e `execucao_id` não mudam: os ids fixados em `tests/integration/test_revisao.py` passam sem edição
- [x] Gate check passes: full
- [x] Test count: ≥ 6 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(busca): area, tema and year filters`

---

### T2: Filtros na API, `/filtros` e `/modelos`

**Effort**: medium
**What**: Parâmetros em /buscar e /perguntar, propagados por rag.responder/recuperar_documentos; rotas de filtros/modelos consultando o estado atual por requisição.
**Where**: `src/projeto_b/api.py`, `src/projeto_b/rag.py`, `tests/integration/test_api_filtros.py`
**Depends on**: T1
**Requirement**: RF17 (AC 3–8), edge cases

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] `ano_de > ano_ate` → 422 com o texto da spec, em `/buscar` e em `/perguntar`; ano fora de 1 a 9999 e NUL em área ou tema → 422; área desconhecida → 200 vazio
- [x] `/filtros` com distintos ordenados e anos min/max; `/modelos` com `exige_chave` e `disponivel`
- [x] Registro inativo com identidade preservada, tabela ausente ou credencial da Jina ausente → `disponivel=false`. Lexical continua disponível
- [x] `/perguntar` com filtro que elimina tudo → recusa sem LLM. Com dois resultados, confirmar a ordem do prompt e da lista de documentos. `[1, 3][2]` só produz fontes 1 e 2, com uma inválida
- [x] Mesma instância da API: /filtros e /modelos recebem novos dados/modelos após ingestão e removem a disponibilidade invalidada, sem restart; antes da carga retornam 503 dados ainda não ingeridos
- [x] Gate check passes: full
- [x] Test count: ≥ 6 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(api): filters, /filtros and /modelos`

---

### T3: Reordenação por cross-encoder [P]

**Effort**: medium
**What**: `rerank.reordenar` com corte em 50; confirmar no Hugging Face o modelo padrão e a licença.
**Where**: `src/projeto_b/rerank.py`, `src/projeto_b/fatiamento.py` e `src/projeto_b/rag.py` (corte compartilhado), `tests/unit/test_rerank.py`
**Depends on**: None
**Requirement**: RF15 (AC 1, 5)

**Tools**: MCP: Context7 (sentence-transformers CrossEncoder) · Skill: NONE

**Done when**:
- [x] Cross-encoder falso com scores conhecidos recebe no máximo 50 documentos. Empate usa documento_id crescente e o corte final ocorre após pontuação
- [x] Lista com 7 documentos → reordena os 7; lista vazia não carrega o modelo
- [x] O par enviado tem a consulta e o texto com enunciado e até 300 palavras do excerto; o prompt do RAG não muda
- [x] Falha ao carregar o modelo → `RerankIndisponivel`
- [x] Gate check passes: quick
- [x] Test count: ≥ 3 tests pass

**Tests**: unit · **Gate**: quick
**Commit**: `feat(rerank): cross-encoder reranking of top 50`

---

### T4: Rerank na híbrida, na API e na avaliação

**Effort**: high
**What**: Integrar `hibrida(..., rerank=True)`, validação de `/buscar`, `avaliar --rerank` e comparativo por grupo. Preservar a reprodução padrão sem rerank.
**Where**: `src/projeto_b/busca.py`, `api.py`, `avaliacao.py`, `__main__.py`, `tests/integration/test_rerank_integrado.py`
**Depends on**: T2, T3
**Requirement**: RF15 (AC 1–6)

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] Testar o caminho completo com k=1, filtros e 51 elegíveis. O falso cross-encoder recebe exatamente os primeiros 50 do RRF filtrado, o 50º vence, o 51º fica fora. Confirmar também lista com menos de 50 e lista vazia
- [x] `modo=hibrida` explícito aceita rerank. Lexical, densa ou modo omitido com rerank=true → 422 com o texto da spec, sem carregar o modelo. Resposta traz o indicador efetivo e padrão false
- [x] `avaliar` sem opção reproduz a grade base sem carregar o modelo. Com `--rerank` há três linhas adicionais em métricas e uma em latência global. Conferir seis chaves no relatório por grupo com n de cada fixture
- [x] Tempos sintéticos distintos por grupo comprovam os três deltas de p95 e nDCG@10, inclusive negativos. Consultas desencontradas ou grupo ausente impedem publicação. `--rerank` sem o e5-base falha antes de medir
- [x] Cross-encoder indisponível → 503 `modelo de rerank indisponível` só com `rerank=true`
- [x] `revisao_id` e `execucao_id` não mudam
- [x] Gate check passes: full
- [x] Test count: ≥ 4 tests pass

**Tests**: integration · **Gate**: full
**Commit**: `feat(busca): optional rerank mode in API and evaluation`

---

### T5: Medição real do rerank

**Effort**: medium
**What**: Rodar `avaliar --rerank --modelos e5-base,bge-m3` no JurisTCU, na CPU e sem outra carga na máquina. Medir também filtros seletivo e amplo com `scripts/medir_filtros.py`, em `data/resultados/latencia_filtros.csv`. Publicar só os agregados revisados, acrescentando as linhas novas às referências sem trocar a grade base nem `avisos.txt`.
**Where**: `scripts/medir_filtros.py`, `data/resultados/`, `results/` e a lista do `.gitignore`
**Depends on**: T4
**Requirement**: RF15, Success Criteria

**Tools**: MCP: NONE · Skill: NONE

**Done when**:
- [x] `latencia_por_grupo.csv` publicado com seis linhas e n=50 em cada uma. `comparacao.md` traz os três pares de deltas de nDCG@10 e p95 adicional em ms, com o sinal real, e diz que são do e5-base
- [x] As linhas da grade base na mesma rodada batem com as publicadas, ou a diferença está documentada
- [x] Latência com filtros publicada separadamente, com filtros usados, modo, modelo, n, p50_ms e p95_ms; a medição padrão sem filtros não é substituída por ela
- [x] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `chore(results): rerank gain and latency`

---

### T6: App Next.js e página de busca

**Effort**: medium
**What**: Entrega original de `web/` (TypeScript, App Router), página de busca com seletores e filtros e configuração do Playwright.
**Where**: `web/app/page.tsx`, `web/components/`, `web/e2e/busca.spec.ts`
**Depends on**: T2
**Requirement**: RF16 (AC 1, 2, 4, 5)

**Tools**: MCP: Context7 (Next.js, Playwright) · Skill: `frontend-design`

**Done when**:
- [x] e2e: busca mostra resultados em ordem. Cobrir 422 usando a lista real de validação do FastAPI, mensagem junto ao campo, 503 textual e formato desconhecido sem quebra
- [x] e2e: a página começa em densa com bge-m3 e rerank desabilitado. Modelo indisponível fica desabilitado. Escolher híbrida habilita o rerank; voltar para lexical ou densa desmarca e desabilita, sem enviar combinação inválida
- [x] e2e: navegação só por teclado envia a busca; campos com `<label>`
- [x] Gate check passes: UI
- [x] Test count: ≥ 3 e2e tests pass

**Tests**: e2e · **Gate**: UI
**Commit**: `feat(web): search page`

---

### T7: Página de pergunta com citações

**Effort**: medium
**What**: `app/perguntar/page.tsx` com `[n]` → âncora para o cartão; recusa como aviso.
**Where**: `web/app/perguntar/page.tsx`, `web/components/Resposta.tsx`, `web/e2e/perguntar.spec.ts`
**Depends on**: T6
**Requirement**: RF16 (AC 2–5), RF17 (AC 7)

**Tools**: MCP: NONE · Skill: `frontend-design`

**Done when**:
- [x] e2e: confirmar filtros enviados e links para `[2]`, `[1, 2]` e `[1][2]`. Com duas fontes, `[1, 3][2]` oferece links 1 e 2, nenhum link 3 e nenhum cartão duplicado
- [x] e2e: recusa em aviso, 503 textual, 422 com lista de erros associada ao campo, formato desconhecido com aviso geral. Conferir rótulos, teclado e contraste AA nas duas páginas
- [x] Gate check passes: UI
- [x] Test count: ≥ 3 e2e tests pass

**Tests**: e2e · **Gate**: UI
**Commit**: `feat(web): question page with clickable citations`

---

### T8: Serviço `web` no Compose

**Effort**: medium
**What**: `web/Dockerfile` e serviço no perfil `ui` com `NEXT_PUBLIC_API_URL` no `.env.example` e repasse explícito no build.
**Where**: `web/Dockerfile`, `docker-compose.yml`, `.env.example`
**Depends on**: T7
**Requirement**: RF16 (AC 6)

**Tools**: MCP: Context7 (Next.js standalone output) · Skill: NONE

**Done when**:
- [x] `docker compose --profile ui up -d` → `http://localhost:3000` busca na API real
- [x] Recompilar com outra porta da API e conferir o destino efetivo da requisição no navegador
- [x] `docker compose up -d` sem perfil não sobe `web`
- [x] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `build: add web service under ui profile`

---

### T9: Demonstração na interface

**Effort**: low
**What**: Regravar `docs/demo.gif` na interface com dados sintéticos e atualizar o README com os comandos e a tabela estendida.
**Where**: `docs/demo.gif`, `README.md`
**Depends on**: T8, T5
**Requirement**: Success Criteria

**Tools**: MCP: navegador · Skill: NONE

**Done when**:
- [x] GIF mostra busca e pergunta com citação
- [x] Gate check passes: build

**Tests**: none · **Gate**: build
**Commit**: `docs: demo recorded on web interface`

---

### T10: Tema e botões do shadcn/ui no Next.js existente

**Effort**: medium
**What**: Integrar Tailwind CSS e shadcn/ui em `web/`, mapear as cores atuais para o tema e usar `Button` nos dois formulários.
**Where**: `web/package.json`, `web/package-lock.json`, `web/next.config.ts`, `web/components.json`, `web/lib/utils.ts`, `web/components/ui/`, `web/app/globals.css`, `web/app/page.tsx`, `web/app/perguntar/page.tsx` e `web/e2e/`
**Depends on**: T9
**Requirement**: RF16 (AC 5–7)
**Reuses**: App Router, alias `@/*`, layout, scripts npm e Playwright existentes.

**Done when**:
- [x] Registrar a base e os componentes do CLI. Verificar alias, tema azul e rosa, contraste AA e ausência de processamento CSS duplicado. A instalação e o lockfile ficam em `web/`.
- [x] Em `web/`, verificar com `npx shadcn@latest info --json` que o CLI reconhece o App Router, TypeScript, Tailwind e o componente `button`. Com `npm ci` e `npm run build`, as duas rotas continuam estáticas e o servidor standalone inicia.
- [x] Conferir o tema compartilhado nos dois botões `Button` com `type="submit"`, a 375 e 1280 px. Testar envio por teclado, foco visível, idioma, título e `aria-current="page"` ao trocar de rota. Registrar as requisições e verificar que nenhuma usa `/docs`, inclusive na origem da página.
- [x] Gate UI aprovado.

**Tests**: e2e · **Gate**: UI
**Verify**: `cd web && npm run lint && npm run build && npx playwright test`. Pelo menos 88 testes aprovados por navegador e duas rotas estáticas.
**Commit**: `feat(web): integrate shadcn theme and submit buttons`

---

### T11: Campos e seletores compartilhados

**Effort**: medium
**What**: Compor os formulários com `Field`, `Input`, `Textarea`, `NativeSelect` e `Checkbox` conforme o design.
**Where**: `web/components/{Campo,CamposFiltros}.tsx`, `web/components/ui/`, `web/app/page.tsx`, `web/app/perguntar/page.tsx`, `web/app/globals.css`, `web/e2e/` e, se necessário, `web/package{,-lock}.json`
**Depends on**: T10
**Requirement**: RF16 (AC 2, 4, 5, 8), RF17 (AC 6, 7)
**Reuses**: `FormData`, `filtrosPreenchidos`, `anoParaJson` e a normalização de erros de `lib/api.ts`.

**Done when**:
- [x] Adaptar `web/e2e/api.ts` para localizar a mensagem pelo ID associado ao campo e verificar foco visível com cor e espessura, inclusive em seletores e checkbox.
- [x] Conferir que as duas requisições omitem os filtros vazios e preservam os espaços dos valores selecionados. Os anos mantêm a conversão do formulário de pergunta.
- [x] Confirmar o padrão densa com bge-m3, as opções indisponíveis e o envio sem modelo na lexical. Marcar o rerank com Espaço na híbrida, conferir a requisição e verificar que sair da híbrida limpa, desabilita e omite o controle.
- [x] Simular falha em `/filtros` nas duas páginas e em `/modelos` na busca. Exibir aviso e permitir o envio. Distinguir a falha de uma lista sem modelos disponíveis, que exige omitir o modelo.
- [x] Provocar 422 em mais de um campo, inclusive um seletor. Verificar foco no primeiro inválido, rótulo, dica, erro e visibilidade a 375 × 500 px. Corrigir e reenviar remove o erro. Verificar que o aviso sobre o provedor externo integra a descrição acessível da pergunta antes do envio.
- [x] Gate UI aprovado.

**Tests**: e2e · **Gate**: UI
**Verify**: `cd web && npm run lint && npm run build && npx playwright test`. Pelo menos 88 testes aprovados por navegador e cobertura de T10 preservada.
**Commit**: `refactor(web): migrate shared search and question fields to shadcn`

---

### T12: Cartões de acórdãos e avisos

**Effort**: medium
**What**: Aplicar `Card` aos acórdãos e `Alert` aos avisos gerais das duas páginas. Retirar apenas as regras de CSS que esses componentes substituírem.
**Where**: `web/components/{Cartao,Avisos,CamposFiltros}.tsx`, `web/components/ui/`, `web/app/{page,perguntar/page}.tsx`, `web/app/globals.css`, `web/e2e/` e, se necessário, `web/package{,-lock}.json`
**Depends on**: T11
**Requirement**: RF16 (AC 1, 3–6, 9)
**Reuses**: `ListaResultados`, `Resposta`, `documentosCitados`, as regiões de estado e a imagem standalone.

**Done when**:
- [x] A ordem e os campos da busca permanecem iguais. Clique e Enter em citações válidas levam ao único cartão correspondente, com foco e destaque visíveis. Referências inválidas continuam como texto.
- [x] Verificar espera, busca vazia, recusa, resposta sem fonte e erros gerais 422/503 sem alertas duplicados. Nas duas páginas, enviar outra consulta durante a espera e confirmar que a resposta anterior não substitui a mais recente.
- [x] Gate UI aprovado. Conferir axe e ausência de rolagem horizontal a 375 e 1280 px. Testar movimento reduzido também na espera da pergunta. Preservar o texto literal da resposta, o score com quatro casas e a abertura do excerto por teclado.
- [x] Simular falhas idênticas de modelos e filtros e conferir um aviso comum. Com causas distintas, mostrar ambas. Repetir só os GETs que falharam e conferir preservação dos campos e ausência de envio automático.
- [x] Executar a verificação no Compose descrita no plano. Conferir CSS e JavaScript nas duas rotas.

**Tests**: e2e · **Gate**: UI e verificação no Compose
**Verify**: `cd web && npm run lint && npm run build && npx playwright test`. Pelo menos 88 testes aprovados por navegador no standalone e no Compose, com cobertura de T11 preservada.
**Commit**: `refactor(web): use shadcn for ruling cards and alerts`

---

### T13: Resumo da busca executada

**Effort**: medium
**What**: Vincular resultados e interpretação do score à execução concluída.
**Where**: `web/app/page.tsx`, `web/lib/{api,execucao}.ts`, `web/components/{ResumoExecucao,Cartao}.tsx`, `web/e2e/busca.spec.ts`
**Depends on**: T12
**Requirement**: RF16 (AC 10)
**Reuses**: `buscar`, `filtrosPreenchidos`, `RespostaBusca`, `AbortController` e a região de estado.

**Done when**:
- [x] Validar modo, modelo anulável, rerank e k retornados. Exibir parâmetros e tempo da execução, inclusive com zero resultados. Conferir os quatro tipos de score e a formatação local.
- [x] Executar Densa, mudar para Lexical sem reenviar e verificar que o resumo continua Densa com aviso. Reverter e conferir que o aviso some. Repetir alterando área durante a espera e recebendo respostas fora de ordem.
- [x] Simular metadados de execução incompatíveis. Mostrar erro legível sem inventar método ou associar o resultado ao rascunho.
- [x] Gate UI aprovado com os novos cenários no mesmo commit.

**Tests**: e2e · **Gate**: UI
**Verify**: `cd web && npm run lint && npm run build && npx playwright test`. Pelo menos 89 testes aprovados por navegador, sem regressão na contagem da tarefa anterior.
**Commit**: `feat(web): identify completed search runs`

---

### T14: Comparação guiada e justificativa do bge-m3

**Effort**: medium
**What**: Permitir o primeiro experimento com a mesma consulta e dois rankings.
**Where**: `web/app/page.tsx`, `web/components/Comparacao.tsx`, `web/lib/execucao.ts`, `web/e2e/{api,comparacao.spec}.ts`
**Depends on**: T13
**Requirement**: RF16 (AC 11–12)
**Reuses**: `buscar`, `ResumoExecucao`, `ListaResultados`, o exemplo e as medições do README.

**Done when**:
- [x] Criar o teste “primeiro minuto”. Com o exemplo editável, esperar zero buscas até o envio, um GET denso e um GET lexical após comparar. Conferir igualdade de consulta, filtros com espaços e limite efetivo, omissão de modelo e rerank na lexical e zero POST.
- [x] Usar dois acórdãos em ordem inversa e tempos diferentes. Conferir ordem, títulos, tempos de cada método e acesso à justificativa com fonte, escala e grupos. Validar o destino do link sem exigir rede externa.
- [x] Testar lexical vazia, falha 503, repetir só a lexical, clique duplo, fechar durante a espera e nova busca com filtros diferentes antes do retorno. Nunca misturar listas. Com bge-m3 indisponível, manter a busca manual sem apresentar outro modelo como bge-m3.
- [x] Gate UI aprovado com os novos cenários no mesmo commit.

**Tests**: e2e · **Gate**: UI
**Verify**: `cd web && npm run lint && npm run build && npx playwright test`. Pelo menos 90 testes aprovados por navegador, sem regressão na contagem da tarefa anterior.
**Commit**: `feat(web): compare dense and lexical rankings for one query`

---

### T15: Procedência e referências da resposta

**Effort**: medium
**What**: Identificar a pergunta respondida e comunicar referências parcialmente inválidas.
**Where**: `web/app/perguntar/page.tsx`, `web/components/{Resposta,ResumoExecucao}.tsx`, `web/lib/api.ts`, `web/e2e/perguntar.spec.ts`
**Depends on**: T14
**Requirement**: RF16 (AC 13)
**Reuses**: `documentosCitados`, `citacoes_invalidas`, `modelo_llm`, dados do POST e região de estado.

**Done when**:
- [x] Editar o rascunho após o envio, conferir pergunta e filtros originais e testar modelo principal, alternativo e nulo. Ausência de geração não pode exibir o nome de um modelo presumido.
- [x] Testar `[1, 9][1]`, citações agrupadas, repetidas, só inválidas, ausência de citações e recusa. Verificar aviso único, contagens, texto literal, destinos, foco e excerto pelo teclado.
- [x] Reenviar antes da conclusão e garantir que pergunta, estado e fontes mudam juntos para o último pedido.
- [x] Gate UI aprovado com os novos cenários no mesmo commit.

**Tests**: e2e · **Gate**: UI
**Verify**: `cd web && npm run lint && npm run build && npx playwright test`. Pelo menos 91 testes aprovados por navegador, sem regressão na contagem da tarefa anterior.
**Commit**: `fix(web): disclose unmatched citations and answer provenance`

---

### T16: Continuidade do caso entre as rotas

**Effort**: medium
**What**: Preservar a Busca durante a navegação e transferir o caso por ação explícita.
**Where**: `web/app/{layout,page,perguntar/page}.tsx`, `web/components/{SessaoBusca,CamposFiltros}.tsx`, `web/e2e/navegacao.spec.ts`
**Depends on**: T15
**Requirement**: RF16 (AC 14)
**Reuses**: Layout compartilhado, `Navegacao`, serialização de filtros e comparação concluída.

**Done when**:
- [x] Testar Busca → Pergunta → Busca por menu e histórico com carregamento tardio dos seletores. Restaurar rascunho, filtros, dois rankings e aviso de edição sem repetir buscas. Recarregar descarta a comparação.
- [x] Conferir transferência única do texto executado e dos filtros, sem modo nem modelo. Focar a pergunta com aviso associado. Confirmar zero POST até envio explícito e um POST após enviar. O menu comum não transfere dados.
- [x] Sair durante uma consulta e voltar. Não reaplicar resposta tardia, persistir dados em armazenamento do navegador ou expor texto na URL de navegação.
- [x] Gate UI aprovado com os novos cenários no mesmo commit.

**Tests**: e2e · **Gate**: UI
**Verify**: `cd web && npm run lint && npm run build && npx playwright test`. Pelo menos 92 testes aprovados por navegador, sem regressão na contagem da tarefa anterior.
**Commit**: `feat(web): preserve the active comparison across routes`

---

### T17: Envio e comparação em telas estreitas

**Effort**: medium
**What**: Adaptar a hierarquia das duas páginas ao celular e concluir o aceite integrado.
**Where**: `web/components/{CamposFiltros,Comparacao}.tsx`, `web/app/{page,perguntar/page}.tsx`, `web/app/globals.css`, `web/e2e/`
**Depends on**: T16
**Requirement**: RF16 (AC 15)
**Reuses**: `Campo`, filtros existentes, controles de expansão, `conferirErroAntesDoQuadro` e axe.

**Done when**:
- [x] Em 390 × 844, exigir 100% do campo principal e do botão dentro da janela inicial em ambas as rotas. Verificar modo, modelo e aviso do provedor. Testar envio com filtros recolhidos e resumo dos ativos.
- [x] Provocar 422 imediato em ano recolhido a 375 × 500. Conferir expansão, foco, mensagem visível e correção sem perder os demais filtros. Adaptar a navegação por Tab dos testes às novas ações.
- [x] Verificar teclado, axe e ausência de rolagem horizontal na comparação e na resposta com referências mistas em 375 e 1280 px. Em tela estreita, alternar os rankings sem gerar requisições.
- [ ] Repetir a verificação no Compose de T12 com a versão final. Registrar evidências e aceite manual do primeiro minuto conforme o design, separando resultados automáticos e humanos. *Compose e evidências automáticas: feitos. Falta o aceite manual, que depende de uma pessoa.*
- [x] Gate UI aprovado com os novos cenários no mesmo commit.

**Tests**: e2e · **Gate**: UI e verificação no Compose
**Verify**: `cd web && npm run lint && npm run build && npx playwright test`. Pelo menos 93 testes aprovados por navegador, sem regressão na contagem da tarefa anterior.
**Commit**: `feat(web): keep primary actions and rankings accessible on mobile`

---

## Parallel Execution Map

```
Phase 1:  T1 ──→ T2 ──→ T4 (+T3)        T3 [P]
Phase 2:  T4 ──→ T5
Phase 3:  T2 ──→ T6 ──→ T7 ──→ T8 ──→ T9 (+T5)
Phase 4:  T9 ──→ T10 ──→ T11 ──→ T12
Phase 5:  T12 ──→ T13 ──→ T14 ──→ T15 ──→ T16 ──→ T17
```

---

## Task Granularity Check

| Task | Scope | Status |
| ---- | ----- | ------ |
| T1 | 1 parâmetro em 3 funções do mesmo módulo | ⚠️ OK (mesma mudança) |
| T2 | Parâmetros + 2 rotas pequenas | ⚠️ OK (mesmo arquivo) |
| T3 | 1 função | ✅ Granular |
| T4 | Ligação do rerank em 3 pontos | ⚠️ OK (uma opção ponta a ponta) |
| T5 | 1 execução | ✅ Granular |
| T6 | 1 página + setup | ⚠️ OK (setup necessário para testar) |
| T7 | 1 página | ✅ Granular |
| T8 | 1 serviço | ✅ Granular |
| T9 | 1 gravação | ✅ Granular |
| T10 | Tema aplicado aos botões de envio | ✅ Granular |
| T11 | Controles de formulário compartilhados | ✅ Granular |
| T12 | Apresentação dos retornos da API | ✅ Granular |
| T13 | Resumo da busca executada | ✅ Granular |
| T14 | Comparação guiada e justificativa do bge-m3 | ✅ Granular |
| T15 | Procedência e referências da resposta | ✅ Granular |
| T16 | Continuidade do caso entre as rotas | ✅ Granular |
| T17 | Envio e comparação em telas estreitas | ✅ Granular |

## Diagram-Definition Cross-Check

| Task | Depends On (task body) | Diagram Shows | Status |
| ---- | ---------------------- | ------------- | ------ |
| T1 | None | — | ✅ Match |
| T2 | T1 | T1 → T2 | ✅ Match |
| T3 | None | T3 [P] | ✅ Match |
| T4 | T2, T3 | T2 → T4 (+T3) | ✅ Match |
| T5 | T4 | T4 → T5 | ✅ Match |
| T6 | T2 | T2 → T6 | ✅ Match |
| T7 | T6 | T6 → T7 | ✅ Match |
| T8 | T7 | T7 → T8 | ✅ Match |
| T9 | T8, T5 | T8 → T9 (+T5) | ✅ Match |
| T10 | T9 | T9 → T10 | ✅ Match |
| T11 | T10 | T10 → T11 | ✅ Match |
| T12 | T11 | T11 → T12 | ✅ Match |
| T13 | T12 | T12 → T13 | ✅ Match |
| T14 | T13 | T13 → T14 | ✅ Match |
| T15 | T14 | T14 → T15 | ✅ Match |
| T16 | T15 | T15 → T16 | ✅ Match |
| T17 | T16 | T16 → T17 | ✅ Match |

## Test Co-location Validation

| Task | Code Layer Created/Modified | Matrix Requires | Task Says | Status |
| ---- | --------------------------- | --------------- | --------- | ------ |
| T1 | Busca com filtros | integration | integration | ✅ OK |
| T2 | Rotas | integration | integration | ✅ OK |
| T3 | rerank | unit | unit | ✅ OK |
| T4 | Busca + rotas + avaliação | integration | integration | ✅ OK |
| T5 | Execução real | none | none | ✅ OK |
| T6 | Interface | e2e | e2e | ✅ OK |
| T7 | Interface | e2e | e2e | ✅ OK |
| T8 | Infra | none | none | ✅ OK |
| T9 | Documentação | none | none | ✅ OK |
| T10 | Interface | e2e | e2e | ✅ OK |
| T11 | Interface | e2e | e2e | ✅ OK |
| T12 | Interface | e2e | e2e | ✅ OK |
| T13 | Interface | e2e | e2e | ✅ OK |
| T14 | Interface | e2e | e2e | ✅ OK |
| T15 | Interface | e2e | e2e | ✅ OK |
| T16 | Interface | e2e | e2e | ✅ OK |
| T17 | Interface | e2e | e2e | ✅ OK |
