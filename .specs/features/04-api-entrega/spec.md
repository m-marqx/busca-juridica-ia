# 04 — API, Docker e entrega reproduzível — Specification

**Status**: Draft
**PRD**: RF13, RF14, RNF01, RNF02, RNF03, RNF05, RNF06; critérios de aceite "p95 de GET /buscar medido e publicado" e "sobe do zero com docker compose numa máquina limpa"; entregáveis README, gráfico e demonstração
**Depends on**: 02-comparacao-modelos (busca), 03-rag (`rag.responder`)
**Scope**: Large

## Problem Statement

Quem avalia o portfólio tem poucos minutos. Precisa subir o projeto com um comando, chamar a busca e a pergunta por HTTP e ler no README os números reais, as limitações e uma demonstração. A API também é a forma de uso dos auditores e gestores e precisa responder rápido sem GPU.

## Goals

- [ ] `GET /buscar` e `POST /perguntar` documentados em OpenAPI, servidos pelo Docker Compose.
- [ ] p95 de `GET /buscar` abaixo de 500 ms em CPU com o modelo padrão, medido e publicado.
- [ ] README com tabela por modo/modelo/grupo ao lado do artigo, gráfico de nDCG@10, limitações e demonstração em GIF.
- [ ] O repositório sobe do zero numa máquina limpa com `docker compose up` + `ingerir` + `avaliar`.

## Out of Scope

| Feature | Reason |
| ------- | ------ |
| Autenticação, contas, limite por usuário | Demonstração local de portfólio; sem usuários |
| Deploy público na internet | Não pedido no PRD |
| Filtros, reranqueamento e interface web | Feature 05 |
| Divulgação do projeto fora do repositório | Não faz parte do código nem da documentação técnica |

---

## Assumptions & Open Questions

| Assumption / decision | Chosen default | Rationale | Confirmed? |
| --------------------- | -------------- | --------- | ---------- |
| Limite da consulta | 1 a 500 caracteres após `strip()`, em `q` e em `pergunta` | RNF05 pede limite; consultas do JurisTCU são curtas | n |
| `k` em `/buscar` | Padrão 10, de 1 a 50 | Evita respostas enormes | n |
| Modo e modelo padrão | `modo = hibrida`, `modelo = e5-base` | Melhor configuração local esperada; trocar pelo vencedor da feature 02 | n |
| Meta de latência (RNF02) | Vale para modelos locais (e5-base, bge-m3); a Jina é medida e publicada, mas fora da meta | AD-001 | y |
| Medição da latência da API | `medir-api`: 10 requisições de aquecimento, depois as 150 consultas em sequência, modo e modelo padrão, tempo de ida e volta HTTP | Repetível em qualquer máquina | n |
| Imagem do banco | `pgvector/pgvector:<versão exata>-pg16`, fixada na T2 da feature 01 (pgvector ≥ 0.8, para o iterative scan) | Imagem oficial; tag flutuante quebraria o RNF01 | n |
| Pesos dos modelos | Baixados na 1ª execução para o volume `hf_cache`, não embutidos na imagem | Imagem menor; build rápido | n |
| Primeira inicialização | A API inicia sem tabelas da aplicação; /saude testa só a conexão. ingerir cria/publica a carga; disponibilidade é consultada por requisição, sem reiniciar a API | Elimina a dependência circular entre startup e docker compose exec api ingerir | y (AD-008) |
| CORS | Origens de `CORS_ORIGINS` (padrão `http://localhost:3000`) | Necessário para a interface da feature 05 | n |
| Demonstração | GIF de `/docs` (Swagger) ou da interface, gravado manualmente | PRD | n |

**Open questions:** none — all resolved or logged above.

---

## User Stories

### P1: Busca por HTTP ⭐ MVP

**User Story**: Como auditor, quero chamar `GET /buscar` com a minha consulta, para integrar a busca a outras ferramentas.

**Acceptance Criteria** (RF13):

1. QUANDO `GET /buscar?q=<texto>` é chamado ENTÃO a API DEVE responder 200 com `{consulta, modo, modelo, k, latencia_ms, resultados: [{posicao, documento_id, numacordao, anoacordao, area, tema, subtema, enunciado, score}]}`, usando `busca.lexical`, `busca.densa` ou `busca.hibrida` (AD-004).
2. Parâmetros: `modo ∈ {lexical, densa, hibrida}` (padrão `hibrida`), `modelo` ∈ slugs carregados (padrão `e5-base`; ignorado em `lexical`), `k` de 1 a 50 (padrão 10).
3. QUANDO `q` está vazio, só espaços ou tem mais de 500 caracteres ENTÃO a API DEVE responder 422.
4. QUANDO `modo` ou `k` é inválido, ou `modelo` não está no registro ou não tem tabela carregada, ENTÃO a API DEVE responder 422 listando os valores aceitos.
5. QUANDO `modelo = jina` e `JINA_API_KEY` não está definida ENTÃO a API DEVE responder 503 com `detail = "modelo jina indisponível: JINA_API_KEY ausente"`.
6. QUANDO o banco está fora ENTÃO a API DEVE responder 503 sem expor a string de conexão.
7. A busca padrão NÃO DEVE exigir nenhuma chave de API (RNF03).
8. QUANDO o banco ainda não tem o esquema/dados da aplicação ENTÃO `/buscar` DEVE responder 503 com `detail = "dados ainda não ingeridos"`; `/saude` e `/docs` DEVEM continuar acessíveis. Após a primeira ingestão bem-sucedida, a busca DEVE funcionar sem reiniciar a API.
9. A lista de modelos disponíveis DEVE refletir as linhas atuais de `modelo_emb`, que só representam cargas completas e compatíveis. Ingestão, invalidação ou substituição de modelo DEVE ser percebida na requisição seguinte. Com o corpus já carregado, modelo registrado mas indisponível continua recebendo 422 conforme o AC 4.

**Independent Test**: Testes de integração com `TestClient` no mini-corpus.

---

### P1: Pergunta com resposta citada por HTTP ⭐ MVP

**User Story**: Como gestor público, quero `POST /perguntar` e receber a resposta com os acórdãos citados.

**Acceptance Criteria** (RF13):

1. QUANDO `POST /perguntar` recebe `{"pergunta": "..."}` ENTÃO a API DEVE responder 200 com o `RespostaRAG` serializado (resposta, citações, documentos, recusou, sem_citacao, citacoes_invalidas, modelo_llm, uso).
2. QUANDO `pergunta` está vazia, só espaços ou tem mais de 500 caracteres ENTÃO a API DEVE responder 422.
3. QUANDO `rag.responder` levanta `LLMIndisponivel` ENTÃO a API DEVE responder 503 com `detail = "LLM indisponível"` e o status do provedor quando houver, sem a chave.
4. QUANDO o LLM está fora ENTÃO `GET /buscar` DEVE continuar respondendo 200.
5. O endpoint DEVE chamar `rag.responder` com fallback permitido para atendimento; campos extras no corpo HTTP, incluindo `documentos_preparados`, DEVEM receber 422. QUANDO o corpus ainda não foi ingerido ENTÃO DEVE responder 503 `dados ainda não ingeridos`, sem chamar o LLM.

---

### P1: Saúde e documentação ⭐ MVP

**Acceptance Criteria** (RF13, RF14):

1. QUANDO `GET /saude` é chamado com o banco acessível ENTÃO a API DEVE responder 200 `{"status": "ok"}`, inclusive antes da criação das tabelas; com o banco fora, 503. Saúde da conexão não significa que já há dados para buscar.
2. `GET /docs` e `GET /openapi.json` DEVEM descrever os três endpoints com parâmetros, limites e exemplos de resposta.

---

### P1: Docker Compose completo ⭐ MVP

**User Story**: Como avaliador, quero subir banco e API com um comando, para reproduzir tudo numa máquina limpa.

**Acceptance Criteria** (RF14, RNF01):

1. QUANDO `docker compose up -d` roda ENTÃO o sistema DEVE subir `db` e `api`; a `api` DEVE esperar o `db` ficar saudável e expor a porta 8000 com healthcheck em `/saude`.
2. QUANDO `docker compose exec api python -m projeto_b ingerir` e depois `... avaliar` rodam numa máquina limpa ENTÃO DEVEM reproduzir `results/metricas.csv` do e5-base (mesmas linhas; diferença ≤ 0,5 ponto por variação do HNSW).
3. `data/` e `hf_cache` DEVEM ser volumes; reiniciar os contêineres NÃO DEVE perder dados nem caches.
4. A imagem da API DEVE usar `uv.lock` (versões fixadas) e rodar como usuário não root.
5. QUANDO os volumes estão vazios ENTÃO a API DEVE iniciar e permitir `docker compose exec api python -m projeto_b ingerir`; essa carga cria o esquema e publica os modelos. O fluxo DEVE funcionar sem comandos SQL manuais e sem reinício da API após a ingestão.

---

### P1: Latência publicada ⭐ MVP

**Acceptance Criteria** (RNF02):

1. QUANDO `python -m projeto_b medir-api --url http://localhost:8000` roda ENTÃO o sistema DEVE gravar `results/latencia_api.csv` com `modo, modelo, n, p50_ms, p95_ms` seguindo o protocolo das premissas.
2. O p95 do modo e modelo padrão DEVE ser < 500 ms em CPU; QUANDO não for, o README DEVE mostrar o valor real e a causa medida.

---

### P1: README e limitações ⭐ MVP

**User Story**: Como avaliador técnico do projeto, quero avaliar o projeto em poucos minutos.

**Acceptance Criteria** (RNF06, entregáveis):

1. O README DEVE ter, nesta ordem: o que é, demonstração (GIF), resultados (tabela de nDCG@10 por modo/modelo/grupo ao lado do artigo, gerada de `results/`), como rodar (3 comandos), arquitetura, avaliação (métricas, Julgados@10, recall do HNSW, latência, RAG), limitações, licença e atribuição.
2. QUANDO `python -m projeto_b grafico` roda ENTÃO o sistema DEVE gerar `results/ndcg10.png` (nDCG@10 por configuração no G1, com as linhas de referência 27,5 do BM25 e 47,3 da OpenAI do artigo).
3. A seção de limitações DEVE cobrir: gabarito incompleto (não julgado = irrelevante), notas geradas por GPT-4 revisadas por especialista, só jurisprudência selecionada (sem texto integral), não é aconselhamento jurídico, perguntas enviadas a um provedor externo no `/perguntar`, variação do HNSW entre reconstruções.
4. O README DEVE atribuir o JurisTCU (CC BY 4.0) com link para o dataset e o artigo.

---

### P1: Segurança e CI completo ⭐ MVP

**Acceptance Criteria** (RNF04, RNF05):

1. O CI DEVE rodar lint, testes unitários, testes de integração (incluindo a API) e `docker compose build`.
2. Teste DEVE provar que consulta de 501 caracteres recebe 422.
3. Nenhum segredo no repositório: o CI DEVE falhar se um arquivo `.env` for versionado.

---

## Implicit-Requirement Dimensions Sweep

| Dimension | Resolution |
| --------- | ---------- |
| Input validation & bounds | `q`/`pergunta` 1–500, `k` 1–50, `modo`/`modelo` enumerados (422) |
| Failure / partial-failure states | Banco fora → 503; corpus ainda ausente → 503 dados ainda não ingeridos; LLM fora → 503 só no /perguntar |
| Idempotency / retry / duplicate handling | GETs idempotentes; /perguntar reutiliza cache somente para o mesmo modelo efetivo, prompts/contextos e parâmetros de geração |
| Auth boundaries & rate limits | N/A because é uma demonstração local sem usuários nem deploy público; o limite do OpenRouter é tratado na feature 03 |
| Concurrency / ordering | Pool do SQLAlchemy e modelo padrão em memória; disponibilidade consultada por requisição. Ingestão publica dados/metadados numa transação; uma requisição não reutiliza lista de modelos de antes da carga |
| Data lifecycle / expiry | Volumes `pgdata`, `data`, `hf_cache` persistem entre reinícios |
| Observability | `latencia_ms` em cada resposta; log de acesso do uvicorn; `/saude` |
| External-dependency failure | Jina sem chave → 503 só para `modelo=jina`; OpenRouter fora → 503 só em `/perguntar` |
| State-transition integrity | N/A because a API é só leitura |

---

## Edge Cases

- QUANDO `q` tem só stopwords no modo lexical ENTÃO a API DEVE responder 200 com `resultados = []`.
- QUANDO `q` tem caracteres especiais de tsquery (`&`, `|`, `!`, `:`) ENTÃO a API DEVE responder 200 sem erro de sintaxe.
- QUANDO `q` tem 500 caracteres exatos ENTÃO a API DEVE responder 200.

---

## Requirement Traceability

| Requirement ID | Story | Phase | Status |
| -------------- | ----- | ----- | ------ |
| RF13 (/buscar) | P1: Busca por HTTP | Tasks | Pending |
| RF13 (/perguntar) | P1: Pergunta por HTTP | Tasks | Pending |
| RF13 (/saude, OpenAPI) | P1: Saúde e documentação | Tasks | Pending |
| RF14, RNF01 | P1: Docker Compose | Tasks | Pending |
| RNF02 | P1: Latência | Tasks | Pending |
| RNF03 | P1: Busca por HTTP (AC 7) | Tasks | Pending |
| RNF06 + entregáveis | P1: README | Tasks | Pending |
| RNF04, RNF05 | P1: Segurança e CI | Tasks | Pending |

**Coverage:** 8 total, 8 mapped to tasks, 0 unmapped.

---

## Success Criteria

- [ ] Máquina limpa: clone → `cp .env.example .env` → `docker compose up -d` → `docker compose exec api python -m projeto_b ingerir` → `docker compose exec api python -m projeto_b avaliar` funciona sem chave de API; /buscar passa de 503 dados ainda não ingeridos para 200 sem reiniciar a API.
- [ ] p95 de `GET /buscar` publicado no README.
- [ ] README com tabela, gráfico, GIF e limitações.
