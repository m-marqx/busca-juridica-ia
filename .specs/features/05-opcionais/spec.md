# 05 — Opcionais: filtros, reranqueamento e interface web — Specification

**Status**: Implementada e verificada (2026-12-23)
**PRD**: RF15, RF16, RF17 (todos opcionais; o usuário pediu os três nas specs)
**Depends on**: 04-api-entrega
**Scope**: Large
**Regra do PRD**: só começa depois que os obrigatórios das features 01–04 estiverem verificados.

## Problem Statement

Auditores costumam restringir a busca por área, tema ou período. O reranqueamento pode melhorar o topo da lista, mas tem custo de latência que precisa ser medido. E uma interface visual torna a demonstração mais clara que o Swagger.

## Goals

- [x] Filtros por área, tema e ano em `/buscar`, `/perguntar` e na interface.
- [x] Modo com reranqueamento dos 50 primeiros, com ganho de nDCG@10 e custo de latência publicados.
- [x] Interface Next.js para buscar e perguntar, servida pelo Docker Compose.

## Out of Scope

| Feature | Reason |
| ------- | ------ |
| Drizzle ORM na interface | A interface só chama a API; a lógica de busca fica num lugar só (AD-004). Ver premissas |
| Login, histórico, favoritos | Não pedido |
| Filtro por subtema ou relator | PRD só cita área, tema e ano |
| Deploy da interface na internet | Não pedido |

---

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --------------------- | -------------- | --------- | ---------- |
| Drizzle | Não usar; o Next.js chama só a API FastAPI | PRD dizia "Next.js com Drizzle", mas consultar o banco direto duplicaria a busca | n |
| Busca padrão | `modo=densa`, `modelo=bge-m3`, na API, no RAG e na interface | AD-011 e AD-013. Esta spec foi escrita antes deles, com a híbrida como padrão | y (AD-011) |
| Cross-encoder | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (multilíngue, leve para CPU), na revisão `1427fd652930e4ba29e8149678df786c240d8825`. `RERANK_MODEL` troca o modelo, e a revisão fixada só vale para o padrão | Conferido no Hugging Face em 2026-12-22: existe, sem acesso restrito, licença Apache 2.0. `BAAI/bge-reranker-v2-m3` também é Apache 2.0 e fica como alternativa manual; não será medido | n |
| Dispositivo do rerank | Sempre a CPU. `dispositivo` continua valendo só para a codificação da consulta | A medição publicada é na CPU (AC de medição); a GPU pediria outra regra de queda para a CPU, que ninguém pediu | n |
| Texto do rerank | Enunciado + primeiras 300 palavras do excerto | Mesmo contexto do RAG. O que passar do limite de tokens do cross-encoder é cortado por ele | n |
| Modo omitido com `rerank=true` | 422 antes de carregar o cross-encoder, com a mensagem `rerank=true exige modo=hibrida` | Decisão do usuário (2026-12-22). O modo padrão agora é `densa` (AD-011). Trocar o modo em silêncio devolveria outra busca, e aceitar sem reordenar esconderia o pedido ignorado. O rerank também não se estende à densa | y (usuário) |
| Modelo da comparação de rerank | Só e5-base, como no AC 2. A documentação diz que os números são do e5-base e que o padrão da API é bge-m3 | Mantém o que foi pedido, sem medições extras | n |
| Filtro de área e tema | Igualdade exata com os valores de `GET /filtros`, sem tirar espaços; valor desconhecido, inclusive vazio → 200 com lista vazia. Até 500 caracteres e sem NUL, como `q`; fora disso → 422 | Simples e previsível. NUL e texto sem limite chegariam ao banco | n |
| Filtro de ano | `ano_de` e `ano_ate` inclusivos, inteiros de 1 a 9999; fora disso ou com `ano_de > ano_ate` → 422 | Intervalo claro. Um inteiro grande demais viraria erro 500 no banco | n |
| Tipo dos anos no JSON de `/perguntar` | A conversão padrão do Pydantic: `"2020"` vale 2020 e `true` vale 1 | Recusar esses valores pediria um modo estrito só para os anos. A interface envia como número só o inteiro exato; o resto vai como foi digitado, e a API responde 422 | n |
| Documento sem ano | Fica fora sempre que `ano_de` ou `ano_ate` é informado; `ano_min` e `ano_max` o ignoram | 207 dos 16.045 documentos não têm ano, e não há como dizer que satisfazem o filtro | n |
| Ordem de `areas` e `temas` em `GET /filtros` | A alfabética do banco (collation `en_US.utf8`): acentos e maiúsculas não separam palavras vizinhas | É a ordem que a pessoa espera na lista, sem código a mais | n |
| Texto dos erros novos | Intervalo: `[{"loc": ["query", "ano_de"], "msg": "ano_de deve ser menor ou igual a ano_ate"}]`, com `body` no lugar de `query` em `/perguntar`. Rerank fora da híbrida: `[{"loc": ["query", "rerank"], "msg": "rerank=true exige modo=hibrida"}]`. Cross-encoder ausente: `"modelo de rerank indisponível"` | A lista com `loc` deixa a interface associar o erro ao campo (RF16 AC 4) | n |
| Densa com filtro | Busca exata sobre todos os trechos elegíveis, agregada por documento antes de LIMIT k; HNSW só no caminho sem filtros | Preserva resultados de filtros seletivos sem depender de um top-N global nem do limite de varredura aproximada | y (AD-008) |
| Latência com filtros | Densa com bge-m3, na CPU, 150 consultas. Filtro seletivo `area=Desestatização` (153 documentos, 1,0%) e amplo `ano_de=2003` (15.838 documentos, 98,7%), medidos por `scripts/medir_filtros.py` | É a busca padrão nos dois extremos de custo. O script versionado torna o número reproduzível | n |
| Stack da interface | Next.js (App Router, TypeScript), sem biblioteca de componentes; Playwright para o teste de fumaça | Menos dependências | n |
| Estado inicial da interface | Os padrões da API: `densa` e `bge-m3`, com rerank desmarcado e desabilitado. Se o bge-m3 não estiver disponível, entra o primeiro modelo disponível | A página mostra a mesma busca que a API faz sem parâmetros | n |
| Detalhes da interface | Score com quatro casas decimais. A página de pergunta só mostra cartões dos acórdãos citados. Se `GET /modelos` falhar, a página avisa e mantém o bge-m3 selecionado; a API ainda recusa um modelo indisponível | A spec não definia; o design pede "cartões citados" | n |
| Serviço `web` no Compose | Perfil `ui` (`docker compose --profile ui up`) | Os obrigatórios sobem sem Node | n |

**Open questions:** none — all resolved or logged above.

---

## User Stories

### P3: Filtros por área, tema e ano (RF17)

**User Story**: Como auditor, quero restringir a busca a uma área, um tema ou um período, para achar o entendimento atual sobre o meu assunto.

**Acceptance Criteria**:

1. QUANDO `/buscar` recebe `area`, `tema`, `ano_de` e/ou `ano_ate` ENTÃO todos os resultados DEVEM satisfazer todos os filtros informados, nos três modos.
2. QUANDO há filtro na densa ENTÃO a busca DEVE aplicar os filtros antes de pontuar e cortar resultados, calcular distâncias exatas em todos os trechos elegíveis, agregar pelo melhor trecho de cada documento e retornar os primeiros `min(k, quantidade de documentos elegíveis)` com embeddings válidos. `n_trechos` não limita esse caminho; documentos fora do top-N global sem filtro NÃO DEVEM ser descartados. Empate DEVE seguir documento_id crescente.
3. QUANDO `ano_de > ano_ate` ENTÃO a API DEVE responder 422, em `/buscar` e em `/perguntar`.
4. QUANDO `area` não existe ENTÃO a API DEVE responder 200 com `resultados = []`.
5. QUANDO `GET /filtros` é chamado ENTÃO a API DEVE responder `{areas: [...], temas: [...], ano_min, ano_max}` com valores distintos ordenados, sem nulos.
6. `GET /modelos` DEVE listar os slugs registrados com `exige_chave` e `disponivel`. Só habilitar um modelo com tabela presente, registro ativo, identidade compatível e configuração de provedor válida. A interface só DEVE permitir selecionar modelos disponíveis.
7. `POST /perguntar` DEVE aceitar e aplicar os mesmos filtros à recuperação. Com N documentos, usar apenas as referências 1..N da feature 03. Preservar a validação de campos extras da 04 para qualquer parâmetro não aceito.
8. `/filtros` e `/modelos` DEVEM consultar os dados/metadados atuais por requisição, sem cache no startup; uma ingestão ou invalidação de modelo DEVE ser refletida sem reiniciar a API. Antes da primeira ingestão, DEVEM responder 503 `dados ainda não ingeridos`.

**Independent Test**: Fixture com documentos elegíveis fora do top-N global e muitos trechos de um único documento; conferir ranking exato filtrado, preenchimento de k quando há documentos suficientes, e atualização dos endpoints após ingestão sem reinício.

---

### P3: Reranqueamento (RF15)

**User Story**: Como avaliador, quero saber se um cross-encoder melhora o topo da lista e quanto custa, para decidir se vale ligar.

**Acceptance Criteria**:

1. `busca.hibrida(..., rerank=True)` DEVE aplicar os filtros, fundir as listas pelo RRF, reordenar os primeiros 50 candidatos pelo cross-encoder e só então retornar os k primeiros, mesmo para k=1. Candidatos após a posição 50 não participam.
2. `avaliar --rerank` DEVE acrescentar três linhas `hibrida+rerank` para e5-base em `metricas.csv`, uma por grupo, e uma linha global em `latencia.csv`. Preservar a grade base da feature 02. Em `latencia_por_grupo.csv`, registrar seis linhas para comparar híbrida com e sem rerank nos três grupos.
3. `comparacao.md` DEVE mostrar por grupo as diferenças de nDCG@10 e de p95 em ms entre os dois modos para o mesmo modelo e as mesmas consultas. Conservar o sinal de ganhos ou perdas.
4. `GET /buscar` DEVE aceitar `rerank=true` apenas com `modo=hibrida` explícito. Com lexical, densa ou modo omitido (que vale `densa`, AD-011), responder 422 com `rerank=true exige modo=hibrida`, antes de carregar o cross-encoder. O padrão é `false`. Manter `modo=hibrida` e indicar `rerank` na resposta.
5. QUANDO a híbrida retorna menos de 50 documentos ENTÃO o rerank DEVE reordenar só os que existem.
6. Os novos relatórios DEVEM seguir os mesmos diretórios de trabalho e publicação da feature 02. O comando `avaliar` sem `--rerank` DEVE reproduzir a grade base sem baixar o cross-encoder.

---

### P3: Interface web (RF16)

**User Story**: Como avaliador técnico do projeto, quero ver a busca e a resposta citada numa página, para entender o projeto sem ler código.

**Acceptance Criteria**:

1. QUANDO o usuário digita uma consulta e envia ENTÃO a página DEVE mostrar a lista de resultados com número/ano do acórdão, área, tema, enunciado e score, na ordem da API.
2. A página DEVE oferecer modo, modelo (de `GET /modelos`), filtros (de `GET /filtros`) e rerank, e começar com os padrões da API (`densa`, `bge-m3`, rerank desabilitado). O rerank só DEVE ser habilitado no modo híbrido; ao sair dele, desmarcar e desabilitar. A página de pergunta também DEVE enviar os filtros selecionados.
3. A página DEVE exibir a resposta e converter as referências válidas de `[1]`, `[1, 2]` e `[1][2]` em links para os respectivos cartões. Preservar a numeração do prompt. Referências inválidas ficam como texto, sem links. Exibir recusa em aviso distinto.
4. Em busca e pergunta, 422 ou 503 DEVE exibir texto legível para `detail` como string ou lista de erros. Associar a mensagem ao campo identificado por `loc` quando possível. Na ausência de formato reconhecido, mostrar aviso genérico sem interromper a página.
5. Todos os campos DEVEM ter rótulo, ser operáveis por teclado e ter contraste mínimo WCAG AA.
6. QUANDO `docker compose --profile ui up -d` roda ENTÃO a interface DEVE ficar em `http://localhost:3000` apontando para a API.

**Independent Test**: Playwright com respostas no formato real da API para busca, pergunta, referências agrupadas, filtros seletivos, restrições de rerank e erros 422/503 nas duas páginas.

---

## Implicit-Requirement Dimensions Sweep

| Dimension | Resolution |
| --------- | ---------- |
| Input validation & bounds | Anos inteiros de 1 a 9999, `ano_de ≤ ano_ate`; área/tema por igualdade, com até 500 caracteres e sem NUL; mesmos limites de `q` da feature 04 |
| Failure / partial-failure states | Erros da API exibidos na interface (AC 4); rerank sem modelo baixado falha com 503 "modelo de rerank indisponível" |
| Idempotency / retry / duplicate handling | N/A because tudo é leitura; sem efeitos colaterais |
| Auth boundaries & rate limits | N/A because demonstração local sem usuários (igual à feature 04) |
| Concurrency / ordering | Cross-encoder em memória; metadados de filtros/modelos consultados por requisição; ordem da busca filtrada determinística por score e documento_id |
| Data lifecycle / expiry | N/A because não há dados novos |
| Observability | `latencia_ms` na resposta inclui o rerank |
| Custo dos filtros | Medir a busca exata filtrada separadamente, incluindo filtro seletivo e filtro amplo; não atribuir seu custo à medição padrão sem filtros da feature 04 |
| External-dependency failure | Download do cross-encoder na 1ª execução; falha → 503 só para `rerank=true` |
| State-transition integrity | N/A because sem estados |

---

## Edge Cases

- QUANDO o filtro elimina todos os documentos e a recuperação está disponível ENTÃO a busca DEVE responder 200 com lista vazia e `/perguntar` DEVE recusar sem chamar o LLM. Com o modelo interno inativo, prevalece o 503 definido na feature 04.
- QUANDO `/modelos` lista `jina` sem chave ENTÃO a interface DEVE mostrá-lo desabilitado.

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| -------------- | ----- | ----- | ------ |
| RF17 | P3: Filtros | Execute | Verified |
| RF15 | P3: Reranqueamento | Execute | Verified |
| RF16 | P3: Interface | Execute | Verified |

**Coverage:** 3 total, 3 mapped to tasks, 0 unmapped.

---

## Success Criteria

- [x] Ganho e custo do rerank publicados, positivos ou não.
- [x] Demonstração do README gravada na interface.
