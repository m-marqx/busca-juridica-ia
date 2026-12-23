# Validação da feature 05-opcionais (T1–T9)

**Data**: 2026-12-23 (3 rodadas, o máximo)
**Spec**: `.specs/features/05-opcionais/spec.md` (com `design.md`, `context.md`, `tasks.md` e AD-004, 005, 007, 008, 011, 013, 014 e 015 de `.specs/STATE.md`)
**Intervalo**: `884ee15..c761159`, 13 commits (rodada 1 até `1b47824`; rodada 2 em `e4598e8`; rodada 3 em `c761159`)
**Verificador**: subagente independente (autor ≠ verificador), com a regra "evidência ou zero"

**Rodadas**:
- Rodada 1, em `1b47824`: ❌ FAIL por duas lacunas na interface: espaços do filtro alterados no envio, e cinco nomes do `loc` sem teste.
- Rodada 2, em `e4598e8`: as duas estão fechadas. ❌ FAIL por um teste que faltava: o do erro de `ano_ate` na página de pergunta. A rodada 1 dizia que ele existia, mas só existia na página de busca. O erro foi do verificador.
- Rodada 3, em `c761159`: ✅ PASS. O teste existe, e cada nome do `loc`, retirado sozinho em cada página, derruba a suíte.

## Veredito: ✅ PASS

Todos os critérios têm evidência, e nenhum defeito conhecido continua aberto. Seis mutantes da rodada 3 continuam vivos e não bloqueiam. Quatro mudam o que a spec não define. Dois mudam o tratamento de respostas que a API não produz com o que as páginas enviam. A seção "Vivos que não bloqueiam" explica cada um e aponta o teste que os mata.

| Parte | Resultado |
| ----- | --------- |
| Critérios de aceite | 20 de 20 com evidência |
| Casos de borda | 2 de 2 |
| Gate Python | 716 unitários e 614 de integração passam; `ruff check` e `ruff format --check` sem erros. São da rodada 1: depois de `1b47824`, só mudaram três arquivos de `web/` |
| Gate da interface | `lint`, `build` e 85 testes Playwright passam em `c761159` |
| Gate de build | `docker compose --profile ui build` sem erro na rodada 1; não repetido |
| Sensor | Rodada 1: 81 mutantes, 80 mortos. Rodada 2: 19 mutantes, 18 mortos. Rodada 3: 80 mutantes (13 repetidos), 74 mortos e 6 vivos que não bloqueiam |
| Documentos | Deltas e linhas recalculados sem diferença; linhas publicadas antes não mudaram |
| Lacunas de precisão da spec | 5, todas resolvidas na tabela de premissas da spec |

Nas tabelas, `I/` é `tests/integration/`, `U/` é `tests/unit/` e `W/` é `web/e2e/`.

---

## Tasks

| Task | Situação | Observação |
| ---- | -------- | ---------- |
| T1 a T5 | ✅ | "Done when" abaixo |
| T6 | ✅ | Lacunas da rodada 1 fechadas em `e4598e8` |
| T7 | ✅ | Lacuna da rodada 2 fechada em `c761159` |
| T8 e T9 | ✅ | Conferidas na pilha em execução e no GIF |

Itens de "Done when" que não aparecem nas tabelas de critérios:

| Task | Item | Evidência | Situação |
| ---- | ---- | --------- | -------- |
| T1 | Sem filtros, mantém o HNSW | `I/test_busca_filtros.py:297-306`: `"emb_e5_base_hnsw"` no plano; `:342`: 12 usos do índice, só das buscas sem filtro | ✅ |
| T1, T4 | `revisao_id` e `execucao_id` não mudam | Seção "Consequências fora do diff" | ✅ |
| T2 | Registro inativo conserva a identidade | `I/test_api_filtros.py:456-467` | ✅ |
| T2 | Lexical continua disponível sem nenhum modelo | `I/test_api_filtros.py:470-475` | ✅ |
| T3 | Falha ao carregar vira `RerankIndisponivel` | `U/test_rerank.py:159-174`; a chamada seguinte tenta de novo | ✅ |
| T3 | O prompt do RAG não muda | `U/test_rag_prompt.py`, sem edição, passa e mata o mutante X09 | ✅ |
| T4 | Grupo ausente, ou rodada sem o e5-base, falha antes de medir | `I/test_rerank_integrado.py:537-547` e `:558-573`: mensagem exata, `medicoes == []` | ✅ |
| T5 | Latência com filtros publicada à parte | `results/latencia_filtros.csv`: filtro, modo, modelo, n=150, p50 e p95 | ✅ |
| T1 a T7 | Número mínimo de testes | T1: 54 (≥ 6). T2: 138 (≥ 6). T3: 22 (≥ 3). T4: 32 (≥ 4). T6 e T7: 85 no total (≥ 3 cada) | ✅ |
| T8 | Outra porta da API muda o destino no navegador | Imagem refeita com a porta 8123 e aberta no Chromium | ✅ |
| T8 | Sem perfil, `web` não sobe | Lista de `docker compose config --services`, sem um `up` real | ✅ |
| T9 | GIF com busca e pergunta com citação | Quadros de `docs/demo.gif` | ✅ |

---

## Critérios de aceite

### RF17: filtros

| Critério | Resultado definido na spec | Evidência | Situação |
| -------- | -------------------------- | --------- | -------- |
| 1 | Todos os resultados satisfazem todos os filtros, nos três modos | `I/test_busca_filtros.py:90` e `:109`: `_conferir_modos` compara ids, ordem e scores com uma referência em numpy, para k=2 e k=30. Pela API, `I/test_api_filtros.py:129-143` | ✅ |
| 2, filtro antes do corte | Elegíveis fora do top-N global não são descartados | `I/test_busca_filtros.py:220-234`: sem filtro, `["10001"]`; com filtro, os cinco elegíveis | ✅ |
| 2, exata em todos os trechos | Pontua todos os elegíveis, sem HNSW | `:267-283`: no plano, `Actual Rows` igual ao total de trechos elegíveis, nenhum nó com o índice HNSW e um só `Limit` | ✅ |
| 2, agregação e `min(k, elegíveis)` | Melhor trecho por documento; `n_trechos` não limita | `:230-234`: k=3 traz três documentos, apesar de um deles ter 350 trechos; `n_trechos=1` e `ef_search=1` dão a mesma lista | ✅ |
| 2, empate | `documento_id` crescente | `:160-169`: `[("10020", 1.0), ("10021", 1.0)]`, também com k=1 | ✅ |
| 3 | 422 em `/buscar` e em `/perguntar` | `I/test_api_filtros.py:230-241`: corpo exato, com `query` ou `body` no `loc`, antes do banco. Conferido também na pilha | ✅ |
| 4 | 200 com `resultados = []` | `I/test_api_filtros.py:149-152`: nos três modos, inclusive `""` e `" Licitação"` | ✅ |
| 5 | Distintos, ordenados, sem nulos, `ano_min` e `ano_max` | `I/test_api_filtros.py:368-389`: corpo inteiro; nulos fora; tudo nulo dá listas vazias e anos nulos | ✅ |
| 6, lista | Slugs registrados, `exige_chave` e `disponivel` | `I/test_api_filtros.py:395-403`: corpo inteiro | ✅ |
| 6, condições | Tabela, registro ativo, identidade e provedor | `:413-453`: sete causas no banco e quatro no ambiente, cada uma derruba só o modelo atingido | ✅ |
| 6, interface | Só permite selecionar disponíveis | `W/busca.spec.ts:238-265` | ✅ |
| 7, filtros | Aplicados à recuperação | `I/test_api_filtros.py:304-311`: ids na ordem exata para cada filtro | ✅ |
| 7, referências 1..N | Só os N documentos | `:270-290`: `[1, 3][2]` com dois documentos dá as fontes 1 e 2 e uma inválida; o prompt tem a mesma ordem | ✅ |
| 7, campos extras | Continuam recusados | `:357-362`: seis campos, inclusive `rerank`, dão 422 com `["body", campo]` | ✅ |
| 8, estado atual | Sem cache; reflete ingestão e invalidação | `:481-512` e `:515-535`, na mesma instância da API | ✅ |
| 8, antes da carga | 503 `dados ainda não ingeridos` | `:482-487`: sem esquema e com tabelas vazias | ✅ |

### RF15: rerank

| Critério | Resultado definido na spec | Evidência | Situação |
| -------- | -------------------------- | --------- | -------- |
| 1 | Filtros, RRF, 50 primeiros no cross-encoder e só então k, também com k=1 | `I/test_rerank_integrado.py:120-132`: recebe os 50 primeiros na ordem da fusão, o 50º vence com k=1 e o 51º não volta nem com k=100 | ✅ |
| 2, linhas | Três em métricas, uma em latência | `:378-396`: linhas no fim, e os arquivos começam com a grade base intacta | ✅ |
| 2, por grupo | Seis linhas | `:353-361`: arquivo inteiro. Publicado: seis linhas com n=50 | ✅ |
| 3 | Deltas de nDCG@10 e de p95 em ms, com sinal | `:362-373`: `+50.0`, `-50.0`, `-14.2`, `+270.50`, `-10.00`, `+2.01`. Pares desencontrados não publicam: `:508-533` | ✅ |
| 4, 422 | Texto da spec na densa, na lexical e com o modo omitido, antes de carregar | `:217-225`: corpo exato, com o banco fora do ar e nenhuma tentativa de carga | ✅ |
| 4, resposta | Padrão `false`; `modo=hibrida` e `rerank` | `:173-204` | ✅ |
| 5 | Menos de 50: reordena os que existem | `:135-150` (30 documentos) e `U/test_rerank.py:83` (7) | ✅ |
| 6, diretórios | `data/resultados/`; `results/` só por publicação | `:353` lê `latencia_por_grupo.csv` em `data/resultados/`. `I/test_avaliar.py:416` confere que `results/` não muda, mas sem `--rerank`; com a opção, os arquivos saem pelo mesmo laço de escrita, na mesma pasta | ✅ |
| 6, sem a opção | Grade base igual, sem o cross-encoder | `:439-449`: quatro arquivos iguais, byte a byte, aos do código anterior; `sem_modelo == []` | ✅ |

### RF16: interface

| Critério | Resultado definido na spec | Evidência | Situação |
| -------- | -------------------------- | --------- | -------- |
| 1 | Número/ano, área, tema, enunciado e score, na ordem da API | `W/busca.spec.ts:82-99`. Na pilha, a ordem da página foi igual à da resposta | ✅ |
| 2, padrões | `densa`, `bge-m3`, rerank desabilitado | `W/busca.spec.ts:168-187` | ✅ |
| 2, rerank | Só na híbrida; ao sair, desmarca e desabilita | `W/busca.spec.ts:267-291`, para lexical e densa, com a query enviada | ✅ |
| 2, filtros | Os valores selecionados são enviados | `W/busca.spec.ts:189-214` e `W/perguntar.spec.ts:116-143`. Valor com espaço dobrado ou na borda enviado como a API o listou: `W/busca.spec.ts:225-236` e `W/perguntar.spec.ts:145-156` | ✅ |
| 3, links | `[1]`, `[1, 2]`, `[1][2]`; numeração do prompt; inválidas como texto | `W/perguntar.spec.ts:174-254`: texto, destino, cartões sem repetição e o texto da resposta caractere a caractere | ✅ |
| 3, `documento_id` | Só o documento da posição original | `W/perguntar.spec.ts:216-226` | ✅ |
| 3, recusa | Aviso distinto | `W/perguntar.spec.ts:334-344` | ✅ |
| 4, texto e lista | Legíveis nas duas páginas | `W/busca.spec.ts:296-383`, `W/perguntar.spec.ts:401-486` | ✅ |
| 4, campo do `loc` | Mensagem junto do campo | Busca, os oito nomes: `W/busca.spec.ts:296-346` e `:348-369`. Pergunta: os cinco nomes: `W/perguntar.spec.ts:401-469`. O foco vai para o primeiro campo com erro nas duas | ✅ |
| 4, desconhecido | Aviso genérico, sem interromper | `W/busca.spec.ts:392-422`, `W/perguntar.spec.ts:488-515` | ✅ |
| 5, rótulos e teclado | Todos os campos | `W/busca.spec.ts:449-500`, `W/perguntar.spec.ts:544-585` | ✅ |
| 5, contraste | WCAG AA | axe em todos os estados, em 1280 e 375 px: `W/busca.spec.ts:506`, `W/perguntar.spec.ts:591`. Recalculado dos tokens: menor texto 6,21:1; borda dos campos 3,45:1. Na pilha, 0 violações | ✅ |
| 6 | Interface em `http://localhost:3000` apontando para a API | Pilha `f05-ui`: página, `/filtros`, `/modelos`, busca, filtro, rerank e pergunta com citação, com requisições para `http://localhost:8000` | ✅ |

---

## Casos de borda e premissas

| Item | Evidência | Situação |
| ---- | --------- | -------- |
| Filtro elimina tudo: 200 vazio; `/perguntar` recusa sem LLM | `I/test_api_filtros.py:149` e `:324-341` (`pedidos == []`) | ✅ |
| Modelo inativo prevalece: 503 | `I/test_api_filtros.py:344-354` | ✅ |
| `jina` sem chave aparece desabilitado | `W/busca.spec.ts:238-245`; também na pilha | ✅ |
| Anos de 1 a 9999, 500 caracteres, NUL | `I/test_api_filtros.py:158-225`, nas duas rotas, dos dois lados de cada limite | ✅ |
| Documento sem ano | `I/test_busca_filtros.py:113-120` | ✅ |
| 503 `modelo de rerank indisponível` só com `rerank=true` | `I/test_rerank_integrado.py:243-251`. No contêiner, um modelo inexistente levanta `RerankIndisponivel` | ✅ |
| Revisão fixada só no modelo padrão; sempre CPU | `U/test_rerank.py:133-149` | ✅ |
| Enunciado e até 300 palavras do excerto | `U/test_rerank.py:104-112` (299, 300 e 301) | ✅ |
| Lista vazia não carrega o modelo | `U/test_rerank.py:94`, `I/test_rerank_integrado.py:153` | ✅ |
| `latencia_ms` inclui o rerank | `I/test_rerank_integrado.py:228-240`; 2.775 ms na pilha | ✅ |

---

## Consequências fora do diff

| Verificação | Resultado |
| ----------- | --------- |
| Ids das revisões | `re9ccee000d1588a6` e `r24220b5cf5708cb7` continuam em `I/test_revisao.py:424-425`, sem edição |
| `execucao_id` | Nenhum teste o fixa. Calculado com o código de `884ee15` e com o atual, no mesmo mini-corpus: `e59cc26dfb33b21ec` nos dois |
| Testes de `884ee15` sobre o código novo (unitários e cinco arquivos de integração) | 905 passam e 5 falham. Quatro são mudanças declaradas do contrato: campo `rerank`, parâmetros e rotas no OpenAPI, e um espião que não aceitava argumento nomeado. O quinto falha porque a cópia não é um repositório git (`git ls-files` sai com 128) |
| `conferir` | Mesmas 12 linhas (`conferencia.py` sem mudança); ignora as linhas novas da referência; código 0 |
| Compose sem perfil | Serviços `db`, `permissoes` e `api`; `web` só com `--profile ui` |
| `NEXT_PUBLIC_API_URL` | `API_PORT` e a variável chegam ao argumento de build. Imagem refeita com a porta 8123: o navegador chamou `http://localhost:8123` |
| CORS | Só `http://localhost:3000` recebe o cabeçalho, como diz o README |

## Números publicados

- **Deltas** recalculados: nDCG@10 `+18.6`, `+21.3`, `+24.0`; p95 `+3517.93`, `+3198.94`, `+2899.45` ms. Iguais a `comparacao.md`, com o sinal; o README arredonda certo.
- **Linhas anteriores a `884ee15`**: `metricas.csv` e `latencia.csv` começam com o conteúdo antigo, e nenhuma linha de `comparacao.md` sumiu.
- **Grade base da rodada nova** (`data/resultados/`): métricas iguais às publicadas, exceto a Jina, que não foi medida. A diferença dos p95 está explicada em `docs/avaliacao.md`.
- **Filtros**: no corpus, 153 documentos em `Desestatização`, 15.838 com ano a partir de 2003 e 207 sem ano, de 16.045. Iguais à spec e aos documentos.
- **README**: parâmetros, limites, erros, comandos, portas, tamanho da imagem (328 MB) e do cross-encoder (470 MB) conferem. Nenhum link relativo quebrado. Gráfico e texto alternativo batem com a tabela. O GIF mostra a busca com filtro e a pergunta com citação, com dados fictícios.

---

## Gate

| Comando | Resultado |
| ------- | --------- |
| Gate paralelo em quatro bancos, no lugar de `uv run pytest -q` | 1.330 passam, 0 falham, 0 pulados; `pytest --collect-only` também conta 1.330 |
| `npm run lint && npm run build && npx playwright test`, numa cópia de `c761159` | 85 passam (77 na rodada 1) |
| `docker compose --profile ui build` | Código 0, com camadas em cache |
| `scripts/checar_artefatos.py` | 160 arquivos, 0 violações; `--commits 884ee15..HEAD --corpus data/raw`: 85 arquivos, 0 violações |

**Antes e depois**: Python 1.082 → 1.330 (+248); e2e 0 → 85. A rodada 2 só acrescenta oito testes. A rodada 3 amplia um: ele passa a conferir três campos em vez de dois, sem perder nenhuma verificação.
**Integridade dos testes**: nenhum teste removido, pulado ou enfraquecido. Nos arquivos que já existiam, as mudanças são o campo `rerank`, os parâmetros e as rotas novas, `**kwargs` num espião e a proibição de carregar o cross-encoder em `conftest.py`.

---

## Sensor

### Rodada 1

Mutantes em cópias temporárias; `projeto_b.__file__` conferido na cópia.

| Área | Mutantes | Mortos |
| ---- | -------- | ------ |
| Densa filtrada | Pós-filtro do top-300 global; corte de 300 trechos antes de agrupar; empate invertido; pior trecho; `ano_de` exclusivo; documento sem ano aceito; área vazia como sem filtro | 7 de 7 |
| Lexical e híbrida filtradas | `ano_ate` exclusivo; sem ano aceito; tema ignorado; área sem diferenciar caixa; cada lista da híbrida sem filtro | 6 de 6 |
| Validação na API | Anos iguais recusados; intervalo invertido aceito em cada rota; `loc` trocado; limite 10000; NUL; campo extra aceito; filtros não repassados em `/perguntar` | 8 de 8 |
| `/filtros` e `/modelos` | Resposta guardada (cada rota); sem o 503 (cada rota); sem conferir chave; sem conferir identidade; ordem decrescente; ordem por código de caractere; nulo na lista; anos trocados | 10 de 10 |
| Rerank na API | Densa aceita em silêncio; 422 só depois da busca; indicador fixo; queda silenciosa para a híbrida; latência sem a busca | 5 de 5 |
| Rerank | Corte em 51; corte em k antes; ordem crescente; empate pela fusão; 51º de volta no fim; dispositivo automático; sem revisão fixada; par sem excerto; 301 palavras; sem trava | 10 de 10 |
| Avaliação | Sinal invertido; p95 em módulo; p50 no lugar do p95; tempos de todos os grupos; consultas ou grupo sem conferência; modelo não carregado antes; rerank no par revisado; rerank na identidade; CLI ignora a opção; carga sem a opção | 11 de 11 |
| Citações na interface | Sem conferir `documento_id`; `[1, 2]` não reconhecido; cartões renumerados; link para qualquer número; recusa como resposta | 5 de 5 |
| Formulários da interface | Rerank não desmarcado; desmarcado só na lexical; habilitado sempre; modo inicial; modelo indisponível selecionável; sem troca do modelo ausente; anos como texto; ano enorme; tema não enviado | 9 de 9 |
| Erros, acessibilidade e lista | `loc[0]`; erro sem campo descartado; `detail` em texto ignorado; **campos do `loc` reduzidos**; contraste; `label` solto; erro sem descrição; resposta antiga; score ausente; ordem invertida | 9 de 10 |

**Resultado**: 80 de 81 mortos. Um mutante a mais não compilou e foi refeito.

**Vivo na rodada 1, W25** (morto na rodada 2): em `web/lib/api.ts`, `conhecidos` reduzido a `q`, `pergunta`, `ano_de` e `ano_ate`. Os 77 testes passam. Não é equivalente: a mensagem sairia do campo e iria para o alerta geral. O alcance é pequeno: a página não envia rerank fora da híbrida, o 422 de `modelo` vem em texto, e as áreas e os temas vêm de `/filtros`.

---

### Rodada 2

Cada mutante rodou com `npm run build` e os 85 testes Playwright.

| Id | Arquivo | Mudança | Falhas | Resultado |
| -- | ------- | ------- | ------ | --------- |
| W26 | `web/components/CamposFiltros.tsx:63` | correção revertida | 2 | Morto |
| W27 | `web/components/CamposFiltros.tsx:63` | `value` sem os espaços das bordas | 2 | Morto |
| W28 | `web/components/CamposFiltros.tsx:63` | `value` com os espaços dobrados juntados | 2 | Morto |
| W29 | `web/lib/filtros.ts:4` | valor do filtro sem os espaços das bordas no envio | 2 | Morto |
| W30 | `web/components/CamposFiltros.tsx:60` | opção "Todas" sem `value` vazio | 16 | Morto |
| W25 | `web/lib/api.ts:135` | os cinco nomes fora das duas listas (repetido) | 6 | Morto |
| W25-q | `web/lib/api.ts:135` | busca: sem `q` | 1 | Morto |
| W25-modo | `web/lib/api.ts:135` | busca: sem `modo` | 1 | Morto |
| W25-modelo | `web/lib/api.ts:135` | busca: sem `modelo` | 1 | Morto |
| W25-rerank | `web/lib/api.ts:135` | busca: sem `rerank` | 1 | Morto |
| W25-area | `web/lib/api.ts:135` | busca: sem `area` | 1 | Morto |
| W25-tema | `web/lib/api.ts:135` | busca: sem `tema` | 1 | Morto |
| W25-ano_de | `web/lib/api.ts:135` | busca: sem `ano_de` | 2 | Morto |
| W25-ano_ate | `web/lib/api.ts:135` | busca: sem `ano_ate` | 3 | Morto |
| W25-pergunta | `web/lib/api.ts:161` | pergunta: sem `pergunta` | 4 | Morto |
| W25-area | `web/lib/api.ts:161` | pergunta: sem `area` | 1 | Morto |
| W25-tema | `web/lib/api.ts:161` | pergunta: sem `tema` | 1 | Morto |
| W25-ano_de | `web/lib/api.ts:161` | pergunta: sem `ano_de` | 2 | Morto |
| W25-ano_ate | `web/lib/api.ts:161` | pergunta: sem `ano_ate` | 0 | **Vivo** |

**Resultado**: 18 de 19 mortos. Os mutantes da rodada 1 não foram repetidos: fora do `<option>`, o código é o mesmo, e nenhum teste mudou.

**Regressões da correção**, conferidas na cópia, nas duas páginas: voltar para "Todas as áreas" tira o filtro da requisição; escolher uma área e voltar só com o teclado funciona; axe dá 0 violações, sem erro no console.

### Rodada 3

A rodada 2 mostrou uma regra provada numa página só. Por isso, a rodada 3 repetiu cada regra nas duas páginas e cada filtro em cada consulta. Os mutantes da interface rodaram com `npm run build` e os 85 testes; os do Python, com `test_busca_filtros.py` ou `test_api_filtros.py`.

**Um nome do `loc` por vez** (`web/lib/api.ts:135` e `:161`): 13 de 13 mortos. O de `ano_ate` na pergunta, vivo na rodada 2, agora derruba `W/perguntar.spec.ts:418`.

**Regras que cada página repete** (`web/app/page.tsx` e `web/app/perguntar/page.tsx`), com o número de testes que falham:

| Mudança | Busca | Pergunta |
| ------- | ----- | -------- |
| Sem foco no campo com erro | 8 | 3 |
| Foco no último campo com erro, e não no primeiro | 1 | 1 |
| Pedido abortado ainda muda a página | 1 | 1 |
| Pedido anterior não é abortado | 1 | 1 |
| Erro antigo continua depois de um acerto | 11 | 7 |
| Alerta geral vazio | 16 | 15 |
| Erros não chegam aos campos de filtro | 6 | 3 |
| Sem o texto "Corrija o campo marcado" | 1 | 1 |
| Esse texto também quando nenhum campo tem erro | 1 | 5 |
| `area` não enviada | 3 | 3 |
| `tema` não enviado | 2 | 3 |
| `ano_de` não enviado | 3 | 6 |
| `ano_ate` não enviado | 2 | 5 |
| Valor do filtro sem os espaços das bordas | 1 | 1 |
| Só um dos anos vai como inteiro (dois mutantes) | não se aplica | 5 e 2 |
| Erro e resultado antigos continuam durante a espera | **0, vivo** | **0, vivo** |
| Resultado antigo continua junto de um erro novo | **0, vivo** | **0, vivo** |

**Código comum às duas páginas** (`web/lib/api.ts`), onde um teste em qualquer uma vale para as duas: só o primeiro aviso geral aparece (`:79`) e só a última mensagem do mesmo campo aparece (`:75`). **Os dois continuam vivos.** Também ficam nesse código a falha de rede, o HTML no lugar de JSON e os itens sem `msg`. Esses casos têm teste na página de busca (a falha de rede, nas duas), e não há código próprio de cada página para eles.

**Cada filtro em cada consulta**, 31 de 31 mortos:

| Onde | Mudança | Mortos |
| ---- | ------- | ------ |
| `sql/busca_densa_filtrada.sql` e `sql/busca_lexical.sql` | Cada um dos quatro filtros ignorado; cada ano exclusivo; documento sem ano aceito em cada ano | 16 de 16 |
| `src/projeto_b/api.py`, `/buscar` e `/perguntar` | Cada um dos quatro filtros não repassado | 8 de 8 |
| `src/projeto_b/api.py`, tipos dos quatro filtros | Sem os limites | 4 de 4 |
| `src/projeto_b/api.py`, `/filtros` | Temas em ordem decrescente; temas por código de caractere; área nula na lista | 3 de 3 |

Sem mutação, `test_api_filtros.py` passa (138). `test_busca_filtros.py` deu 53 aprovados e 1 erro (não uma falha de teste) numa execução. A mensagem não foi guardada, e o erro não voltou em 23 repetições, nos quatro bancos.

**Resultado**: 74 de 80 mortos; 6 vivos, que não bloqueiam.

<details>
<summary>Os 81 mutantes da rodada 1, um por um</summary>

P, A, R, E e X rodaram com pytest; W, com `npm run build` e os 77 testes Playwright. A linha é a do arquivo original.

| Id | Arquivo | Mudança | Testes rodados | Falhas | Resultado |
| -- | ------- | ------- | -------------- | ------ | --------- |
| P01 | `sql/busca_densa_filtrada.sql:6` | pós-filtro: top-300 global antes do filtro | `test_busca_filtros.py` | 6 | Morto |
| P02 | `sql/busca_densa_filtrada.sql:6` | corte de 300 trechos elegíveis antes de agrupar | `test_busca_filtros.py` | 5 | Morto |
| P03 | `sql/busca_densa_filtrada.sql:14` | empate da densa filtrada por id decrescente | `test_busca_filtros.py` | 6 | Morto |
| P04 | `sql/busca_densa_filtrada.sql:5` | densa filtrada agrega pelo pior trecho | `test_busca_filtros.py` | 5 | Morto |
| P05 | `sql/busca_densa_filtrada.sql:11` | densa: ano_de exclusivo | `test_busca_filtros.py` | 8 | Morto |
| P06 | `sql/busca_lexical.sql:10` | lexical: ano_ate exclusivo | `test_busca_filtros.py` | 6 | Morto |
| P07 | `sql/busca_densa_filtrada.sql:11` | densa: documento sem ano passa em ano_de | `test_busca_filtros.py` | 7 | Morto |
| P08 | `sql/busca_lexical.sql:10` | lexical: documento sem ano passa em ano_ate | `test_busca_filtros.py` | 5 | Morto |
| P09 | `sql/busca_lexical.sql:8` | lexical ignora o tema | `test_busca_filtros.py` | 13 | Morto |
| P10 | `sql/busca_lexical.sql:7` | lexical: área sem diferenciar caixa | `test_busca_filtros.py` | 2 | Morto |
| P11 | `src/projeto_b/busca.py:83` | área vazia vale como sem filtro na densa | `test_busca_filtros.py` | 4 | Morto |
| P12 | `src/projeto_b/busca.py:179` | híbrida não filtra a lista lexical | `test_busca_filtros.py` | 26 | Morto |
| P13 | `src/projeto_b/busca.py:180` | híbrida não filtra a lista densa | `test_busca_filtros.py` | 26 | Morto |
| A01 | `src/projeto_b/api.py:322` | anos iguais viram 422 | `test_api_filtros.py` | 5 | Morto |
| A02 | `src/projeto_b/api.py:322` | intervalo invertido aceito em /perguntar | `test_api_filtros.py` | 2 | Morto |
| A03 | `src/projeto_b/api.py:322` | intervalo invertido aceito em /buscar | `test_api_filtros.py` | 2 | Morto |
| A04 | `src/projeto_b/api.py:324` | loc do intervalo sempre query | `test_api_filtros.py` | 2 | Morto |
| A05 | `src/projeto_b/api.py:303` | /modelos ignora a falta de chave | `test_api_filtros.py` | 2 | Morto |
| A06 | `src/projeto_b/api.py:303` | /modelos ignora a identidade | `test_api_filtros.py` | 4 | Morto |
| A07 | `src/projeto_b/api.py:359` | /filtros guardado na primeira resposta | `test_api_filtros.py` | 3 | Morto |
| A08 | `src/projeto_b/api.py:302` | /modelos guardado por slug | `test_api_filtros.py` | 15 | Morto |
| A09 | `src/projeto_b/api.py:349` | /filtros sem o 503 antes da ingestão | `test_api_filtros.py` | 2 | Morto |
| A10 | `src/projeto_b/api.py:447` | rerank com densa é aceito em silêncio | `test_rerank_integrado.py` | 2 | Morto |
| A11 | `src/projeto_b/api.py:447` | 422 do rerank só depois da busca | `test_rerank_integrado.py` | 3 | Morto |
| A12 | `src/projeto_b/api.py:534` | /perguntar não repassa os filtros | `test_api_filtros.py` | 15 | Morto |
| A13 | `src/projeto_b/api.py:129` | /perguntar aceita campo desconhecido | `test_api_filtros.py` | 6 | Morto |
| A14 | `src/projeto_b/api.py:86` | ano até 10000 | `test_api_filtros.py` | 5 | Morto |
| A15 | `src/projeto_b/api.py:85` | NUL aceito em área e tema | `test_api_filtros.py` | 4 | Morto |
| A16 | `src/projeto_b/api.py:475` | indicador rerank da resposta fixo em false | `test_rerank_integrado.py` | 1 | Morto |
| A17 | `src/projeto_b/busca.py:187` | rerank indisponível cai para a híbrida pura | `test_rerank_integrado.py` | 1 | Morto |
| A18 | `src/projeto_b/api.py:353` | áreas em ordem decrescente | `test_api_filtros.py` | 3 | Morto |
| R01 | `src/projeto_b/rerank.py:12` | corte de 51 candidatos | `test_rerank.py`, `test_rerank_integrado.py` | 4 | Morto |
| R02 | `src/projeto_b/busca.py:184` | corte em k antes do cross-encoder | `test_rerank_integrado.py` | 2 | Morto |
| R03 | `src/projeto_b/rerank.py:55` | ordem crescente de score | `test_rerank.py`, `test_rerank_integrado.py` | 6 | Morto |
| R04 | `src/projeto_b/rerank.py:55` | empate pela ordem da fusão | `test_rerank.py`, `test_rerank_integrado.py` | 2 | Morto |
| R05 | `src/projeto_b/busca.py:187` | candidatos após o 50º voltam no fim | `test_rerank_integrado.py` | 1 | Morto |
| R06 | `src/projeto_b/rerank.py:30` | cross-encoder no dispositivo automático | `test_rerank.py` | 4 | Morto |
| R07 | `src/projeto_b/rerank.py:28` | modelo padrão sem revisão fixada | `test_rerank.py` | 3 | Morto |
| E01 | `src/projeto_b/avaliacao.py:358` | sinal do nDCG invertido junto com o do p95 | `test_rerank_integrado.py` | 1 | Morto |
| E02 | `src/projeto_b/avaliacao.py:360` | p95 em módulo | `test_rerank_integrado.py` | 1 | Morto |
| E03 | `src/projeto_b/avaliacao.py:354` | delta com o p50 | `test_rerank_integrado.py` | 1 | Morto |
| E04 | `src/projeto_b/avaliacao.py:345` | tempos de todos os grupos em cada grupo | `test_rerank_integrado.py` | 1 | Morto |
| E05 | `src/projeto_b/avaliacao.py:339` | sem conferir as consultas dos dois modos | `test_rerank_integrado.py` | 6 | Morto |
| E06 | `src/projeto_b/avaliacao.py:331` | cross-encoder não é carregado antes de medir | `test_rerank_integrado.py` | 1 | Morto |
| E07 | `src/projeto_b/avaliacao.py:632` | rerank entra na escolha do par revisado | `test_revisao.py` | 1 | Morto |
| E08 | `src/projeto_b/avaliacao.py:405` | rerank entra na identidade da revisão | `test_revisao.py` | 1 | Morto |
| E09 | `src/projeto_b/__main__.py:154` | CLI ignora --rerank | `test_rerank_integrado.py` | 13 | Morto |
| E10 | `src/projeto_b/avaliacao.py:607` | avaliar sem --rerank carrega o cross-encoder | `test_rerank_integrado.py` | 4 | Morto |
| X01 | `src/projeto_b/api.py:353` | áreas em ordem de código de caractere | `test_api_filtros.py` | 1 | Morto |
| X02 | `src/projeto_b/api.py:354` | tema nulo entra em /filtros | `test_api_filtros.py` | 1 | Morto |
| X03 | `src/projeto_b/api.py:462` | latencia_ms sem a busca nem o rerank | `test_rerank_integrado.py` | 1 | Morto |
| X04 | `src/projeto_b/rerank.py:39` | par do rerank sem o excerto | `test_rerank.py`, `test_rerank_integrado.py` | 4 | Morto |
| X05 | `src/projeto_b/avaliacao.py:329` | grupo ausente não é conferido | `test_rerank_integrado.py` | 3 | Morto |
| X06 | `src/projeto_b/api.py:365` | /modelos sem o 503 antes da ingestão | `test_api_filtros.py` | 2 | Morto |
| X07 | `src/projeto_b/api.py:356` | ano_min e ano_max trocados | `test_api_filtros.py` | 2 | Morto |
| X08 | `src/projeto_b/rerank.py:52` | predict sem trava | `test_rerank.py` | 1 | Morto |
| X09 | `src/projeto_b/fatiamento.py:15` | excerto com 301 palavras | `test_rerank.py`, `test_rag_prompt.py` | 3 | Morto |
| W01 | `web/components/Resposta.tsx:15` | citação não confere o documento_id | Playwright, 77 | 1 | Morto |
| W02 | `web/components/Resposta.tsx:7` | grupo [1, 2] deixa de ser reconhecido | Playwright, 77 | 5 | Morto |
| W03 | `web/components/Resposta.tsx:15` | cartões renumerados em sequência | Playwright, 77 | 6 | Morto |
| W04 | `web/components/Resposta.tsx:26` | link criado para qualquer número | Playwright, 77 | 5 | Morto |
| W05 | `web/app/page.tsx:91` | sair da híbrida não desmarca o rerank | Playwright, 77 | 2 | Morto |
| W06 | `web/app/page.tsx:91` | rerank só desmarca ao ir para a lexical | Playwright, 77 | 1 | Morto |
| W07 | `web/app/page.tsx:138` | rerank habilitado em qualquer modo | Playwright, 77 | 3 | Morto |
| W08 | `web/app/page.tsx:22` | modo inicial híbrida | Playwright, 77 | 5 | Morto |
| W09 | `web/app/page.tsx:115` | modelo indisponível selecionável | Playwright, 77 | 1 | Morto |
| W10 | `web/app/page.tsx:40` | sem o bge-m3, continua nele | Playwright, 77 | 2 | Morto |
| W11 | `web/lib/api.ts:72` | erro mapeado pelo primeiro item do loc | Playwright, 77 | 10 | Morto |
| W12 | `web/lib/api.ts:76` | erro de campo desconhecido é descartado | Playwright, 77 | 6 | Morto |
| W13 | `web/lib/api.ts:66` | detail em texto vira aviso genérico | Playwright, 77 | 8 | Morto |
| W14 | `web/app/perguntar/page.tsx:28` | anos como texto em /perguntar | Playwright, 77 | 6 | Morto |
| W15 | `web/app/perguntar/page.tsx:78` | ano enorme vira número inexato | Playwright, 77 | 1 | Morto |
| W16 | `web/lib/filtros.ts:3` | /perguntar sem o filtro de tema | Playwright, 77 | 3 | Morto |
| W17 | `web/app/perguntar/page.tsx:68` | recusa exibida como resposta comum | Playwright, 77 | 1 | Morto |
| W18 | `web/app/perguntar/page.tsx:36` | resposta antiga substitui a nova | Playwright, 77 | 1 | Morto |
| W19 | `web/app/globals.css:6` | contraste abaixo do AA nas dicas | Playwright, 77 | 4 | Morto |
| W20 | `web/components/Campo.tsx:28` | label sem ligação com o campo | Playwright, 77 | 77 | Morto |
| W22 | `web/components/Cartao.tsx:34` | score nunca aparece no cartão | Playwright, 77 | 1 | Morto |
| W23 | `web/components/ListaResultados.tsx:7` | resultados em ordem inversa | Playwright, 77 | 2 | Morto |
| W24 | `web/components/Campo.tsx:33` | mensagem de erro sem ligação com o campo | Playwright, 77 | 7 | Morto |
| W25 | `web/lib/api.ts:135` | loc de area, tema, modo, modelo e rerank vai para o alerta | Playwright, 77 | 0 | **Vivo** |

</details>

---

## Lacunas

Nenhuma lacuna aberta bloqueia.

### Vivos que não bloqueiam

O código de `c761159` se comporta bem nos seis casos, conferidos nas duas páginas com um teste temporário na cópia. Com esse teste na suíte, os seis morrem.

| Mutante | Por que não bloqueia | Teste que o mata |
| ------- | -------------------- | ---------------- |
| Erro e resultado antigos durante a espera (duas páginas) | A spec e o design não dizem o que a página mostra enquanto espera | Enviar de novo depois de um erro e depois de um acerto, e conferir que os alertas, os `[aria-invalid]` e os cartões somem |
| Resultado antigo junto de um erro novo (duas páginas) | Mesmo motivo | Um acerto, depois um 503, e nenhum cartão |
| Só o primeiro de dois avisos gerais | O design manda ler cada item da lista, mas nenhum pedido das páginas gera um item sem campo. Com sete parâmetros inválidos de uma vez, a API devolveu sete erros, todos de campos da página | Um 422 com dois itens sem campo na página |
| Só a última de duas mensagens do mesmo campo | Cada campo é um valor simples, e a validação para no primeiro erro dele: com o tamanho e o NUL errados ao mesmo tempo, veio um item por campo | Um 422 com dois itens de `ano_de` |

A diferença para o W25, que bloqueou a rodada 1: ali o formato existe na API, e a spec pede a mensagem junto do campo do `loc`. Nos dois últimos casos desta tabela, a API atual não gera a resposta. Se ela passar a gerar, os testes passam a ser necessários.

### Observação, sem bloquear

Uma área ou um tema feito só de espaços aparece como opção em branco, mas `web/lib/filtros.ts:5` o trata como não preenchido, e a busca sai sem o filtro. O JurisTCU não tem nenhum valor assim, e quem usa a página não teria como reconhecer a opção.

### Fechada na rodada 3

**Erro de `ano_ate` na página de pergunta sem teste.** `c761159` põe o campo no 422 de `W/perguntar.spec.ts:418` e confere a mensagem em "Ano final".

### Fechadas na rodada 2

1. **Filtro com espaço dobrado ou na borda não achava nada.** O `<option>` não tinha `value`, e o navegador juntava os espaços. `e4598e8` acrescenta `value={valor}`. Sem a correção, os dois testes novos falham (W26).
2. **Associação do erro sem teste para `area`, `tema`, `modo`, `modelo` e `rerank`.** Os testes novos matam o W25 e cada um desses nomes tirado sozinho, nas páginas que os têm.

---

## Lacunas de precisão da spec

As cinco lacunas das rodadas anteriores foram resolvidas em linhas novas da tabela de premissas de `spec.md`. O código e os testes seguem o que elas dizem.

1. **Ordem de `/filtros`** (RF17 AC 5): a alfabética do banco. A collation é `en_US.utf8`, conferida na pilha e no banco de teste.
2. **`/modelos` fora do ar** (RF17 AC 6): a interface avisa e mantém o `bge-m3`; a API recusa um modelo indisponível.
3. **Formato do score** (RF16 AC 1): quatro casas decimais.
4. **Documentos recuperados e não citados** (RF16 AC 3): a página só mostra os cartões citados.
5. **Tipo dos anos no JSON** (premissa do filtro de ano): conversão padrão do Pydantic. Conferido: `"2020"` vale 2020 e `true` vale 1.

---

## Qualidade do código

| Princípio | Situação |
| --------- | -------- |
| Código mínimo e sem abstração à toa | ✅ |
| Mudanças cirúrgicas | ✅ O corte de 300 palavras foi movido para `fatiamento.py`, e o prompt do RAG não mudou |
| Sem escopo extra | ⚠️ A interface traz itens que a spec não pede: excerto recolhível, `prefers-reduced-motion` e rolagem em 375 px. São pequenos e têm teste |
| Segue os padrões do projeto | ✅ AD-004: a API só chama `busca` e `rag` |
| Valores dos testes iguais aos da spec | ✅ |
| Cobertura por camada | ✅ Os seis vivos da rodada 3 estão fora do que a spec define ou do que a API produz |
| Todo teste ligado à spec | ⚠️ Os dos itens extras acima não têm critério próprio |
| Diretrizes | PRD RNF04 e AD-006 no Python; para a interface, a matriz de `tasks.md` |

---

## Não verificado

Esta lista é a do Verifier, no fechamento da rodada 3. O que mudou desde então está em [Depois da validação](#depois-da-validação).

- **Medição no corpus real.** As latências e os nDCG@10 não foram medidos de novo; foram comparados com os arquivos da rodada em `data/resultados/`. As duas passadas extras da densa citadas em `docs/avaliacao.md` (223 e 381 ms; 44 e 82 ms) não têm arquivo que as comprove.
- **EXPLAIN no corpus real.** O plano exato foi provado na fixture.
- **Download do cross-encoder e licença no Hugging Face.** A pilha usa o cache local.
- **`docker compose --profile ui up -d` a partir do zero.** A pilha já estava no ar, com um arquivo de ajustes local; o build usou cache.
- **Interface corrigida em contêiner.** A pilha `f05-ui` ainda serve a imagem de `1b47824`; a correção de `e4598e8` foi conferida com `next start` numa cópia.
- **CI.** O GitHub Actions não roda `lint`, `build` nem os testes de `web/`. A spec não pede, mas uma regressão na interface não seria barrada lá.
- **Outros navegadores e leitor de tela.** Só Chromium e axe.
- **UAT com o usuário.** Não foi feita.

---

## Depois da validação

**Data**: 2026-12-23, no branch `feat/05-pendencias-a0d250`, depois do merge da feature. Esta seção é do autor das correções, não do Verifier, e não muda o veredito acima.

### 1. CI de `web/`

O job `web` roda `npm ci`, lint, build e os testes nos três navegadores. O job `docker` passou a construir e subir também a imagem `web` e confere que ela entrega a página e o JavaScript dela.

Os comandos do job `web`, repetidos num contêiner `ubuntu:24.04` com Node 22.24.0, passam. Os do job `docker` também, num projeto novo do Compose, com volumes vazios e build com cache. Com `web/` quebrado de propósito, cada etapa falha no que lhe cabe:

| Quebra | Etapa que falha |
| ------ | --------------- |
| `package.json` diferente do lockfile | `npm ci` |
| Hook dentro de um `if` | lint |
| Tipo errado em `useState` | build, e também `docker compose build` |
| Sair da híbrida não desmarca o rerank | testes: 6 falhas |
| Imagem sem `.next/static` | a conferência do JavaScript; a página sozinha responde 200 |

Os testes sobem o `server.js` do build, o mesmo da imagem, e não mais o `next start`, que o Next não suporta com `output: standalone`. **Falta a execução no GitHub Actions**, que só acontece depois do push.

### 2. Erro em `test_busca_filtros.py`

**Causa provável: o Windows deu a uma conexão nova uma porta local usada havia pouco para o mesmo servidor.** A conexão falha com `Address already in use (0x00002740/10048)`. O mecanismo foi reproduzido, mas só num teste de carga à parte: **a suíte nunca deu esse erro**, e a mensagem original se perdeu.

A favor:

- O log do Windows tem um só evento Tcpip 4227, que descreve essa falha, naquela madrugada: às 06:23:37 UTC. A execução com o erro foi de 06:23:24 a 06:23:39 UTC.
- O erro foi ao montar uma fixture (53 aprovados e 1 erro em 54 testes), e é nas fixtures que esses testes abrem conexões. O log do servidor não tinha erro, porque a conexão não chega a ele.
- Conexões abertas e fechadas em sequência contra um servidor descartável deram essa mensagem uma vez perto da de número 10.000 e mais duas perto da 14.000, com o evento 4227 no mesmo segundo da primeira e nenhum erro no log do servidor.

O que não fecha:

- O teste de carga precisou de cerca de 10.000 conexões em segundos. Uma execução de `test_busca_filtros.py` abre 111, e a suíte de integração inteira abria 1.856. O Verifier rodava quatro execuções ao mesmo tempo, mas não se sabe quantas conexões a máquina abriu naqueles minutos.
- `test_busca_filtros.py` rodou 120 vezes em seis servidores ao mesmo tempo, sem erro. Durante essas repetições houve outro evento 4227, e nenhum teste Python falhou. No mesmo intervalo, um teste do Firefox falhou uma vez ao abrir a página. Pode ter sido a mesma causa, mas a mensagem não foi guardada, e a falha não voltou em 15 repetições desse teste nem nas suítes completas seguintes.

**Correção:** os testes de integração usam uma só engine por sessão, e a suíte abre 1.264 conexões no lugar de 1.856. Cada empréstimo da conexão desfaz os ajustes de sessão do teste anterior. `tests/integration/test_conexoes.py` falha sem a correção; ele prova que a conexão é a mesma e que os ajustes não passam, não que o erro sumiu. **A correção diminui a exposição, não a elimina:** as conexões que o próprio código abre, como a da ingestão, continuam uma por chamada. Nenhum teste ganhou repetição, `skip` ou `xfail`.

Se um erro de fixture voltar, `tests/conftest.py` grava a mensagem completa em `erros-pytest.log`, e `tests/unit/test_registro_de_erros.py` prova isso lendo só a última linha da saída. No CI, o log do job já mostra a mensagem inteira.

### 3. Tempos sem arquivo

Saíram os números que nenhum arquivo versionado comprova: em `docs/avaliacao.md` e `STATE.md`, os das passadas extras da densa; em `docs/avaliacao.md`, o p95 da Jina numa rodada não publicada; no README, as faixas das três rodadas da API, os dois p95 com cache frio e o tempo da primeira busca. As tabelas de resultados do README foram conferidas com os CSVs de `results/`, sem diferença.

Continuam sem arquivo versionado, e o texto diz que são medidas únicas ou de um teste: o tempo e o tamanho da instalação (README) e a memória de GPU por lote (`docs/embeddings.md`). O tempo de codificar a consulta (9,3 ms na GPU e 61,6 ms na CPU) foi medido de novo pelo Verifier da feature 03, com valores próximos (`validation.md` dela). As medianas de CPU e GPU de `docs/embeddings.md` são iguais às do relatório que `embeddar` grava em `data/cache/dispositivos/`, fora do git.

### 4. Outros navegadores, Linux e modo GPU

- **Defeito corrigido.** No Firefox, apertar Enter logo depois de editar um campo desfazia a rolagem até o resultado, e em tela de celular ele ficava fora da vista. As duas páginas agora rolam no quadro seguinte. A primeira versão dessa correção tinha outro defeito: com um 422 antes do quadro, a rolagem tirava da tela o campo com erro. Um teste novo em cada página cobre isso.
- **Testes que dependiam do navegador.** O contorno do foco é conferido por largura, estilo e cor, porque cada navegador escreve o atalho `outline` de um jeito. Fora do Linux, o Tab do WebKit pula os links, como no Safari, e o teste põe o foco neles direto. As regras conferidas são as mesmas.
- **Linux.** Os 88 testes passam nos três navegadores (264 de 264) em contêiner, no Docker Desktop, que não é um host Linux nativo: três execuções seguidas, com 4 CPUs.
- **Windows.** 264 de 264 em três execuções seguidas com o comando padrão. Antes, o processo do WebKit caía no meio dos testes. Nas oito execuções do WebKit com horário registrado, o aviso do Windows de memória virtual insuficiente (evento 2004) aparece durante as duas com queda e em nenhuma das seis sem queda. O WebKit agora roda no máximo quatro de cada vez. Com a máquina sem memória por outro motivo, ele ainda falha: com a pilha de GPU no ar, 3 de 264 testes falharam, todos no WebKit, dois deles em asserções.
- **Imagem `web`.** Contra o `server.js` do contêiner, sem outra carga, 264 de 264 em duas execuções.
- **No CI ficam os três.** O defeito da rolagem só aparece no Firefox.
- **Modo GPU.** Com `docker-compose.gpu.yml` e o perfil `ui`, sobre o corpus real aberto só para leitura, a API registrou `consultas usando cuda` para o `bge-m3` e o `e5-base`. No Chromium, no Firefox e no WebKit, a busca funcionou (densa com os dois modelos, filtro de ano, híbrida com rerank). Na página de perguntas, funcionaram a resposta com citações clicáveis, a recusa sem documentos elegíveis e o 422 no campo. Foram duas perguntas reais ao LLM, uma no Chromium e uma no Firefox; o WebKit recebeu a resposta do Firefox repetida. A recusa e o 422 foram conferidos no Firefox e no WebKit.

### 5. Avaliação no corpus real

`avaliar --modelos e5-base,bge-m3 --rerank` rodou sobre o banco carregado, em transações somente leitura. `conferir` achou diferença máxima de 0 ponto para `results/metricas.csv`, e as linhas `hibrida+rerank` saíram iguais às publicadas. A Jina não foi medida. Os tempos dessa execução não valem, porque a máquina tinha outras cargas. Uma tentativa anterior, junto com a pilha de GPU, parou por falta de memória do Windows.

### Continua sem verificação

- Os jobs novos no GitHub Actions, até o push.
- Um host Linux nativo, o Safari de um Mac ou iPhone e um leitor de tela real.
- Uma resposta do LLM pedida a partir do WebKit.
- Os demais itens da lista do Verifier: EXPLAIN no corpus real, download do cross-encoder e UAT.
