# 05 — Opcionais: filtros, reranqueamento e interface web — Specification

**Status**: Draft
**PRD**: RF15, RF16, RF17 (todos opcionais; o usuário pediu os três nas specs)
**Depends on**: 04-api-entrega
**Scope**: Large
**Regra do PRD**: só começa depois que os obrigatórios das features 01–04 estiverem verificados.

## Problem Statement

Auditores costumam restringir a busca por área, tema ou período. O reranqueamento pode melhorar o topo da lista, mas tem custo de latência que precisa ser medido. E uma interface visual torna a demonstração mais clara que o Swagger.

## Goals

- [ ] Filtros por área, tema e ano em `/buscar`, `/perguntar` e na interface.
- [ ] Modo com reranqueamento dos 50 primeiros, com ganho de nDCG@10 e custo de latência publicados.
- [ ] Interface Next.js para buscar e perguntar, servida pelo Docker Compose.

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
| Cross-encoder | `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1` (multilíngue, leve para CPU); `BAAI/bge-reranker-v2-m3` como alternativa se o ganho for pequeno | CPU sem GPU; conferir a existência e a licença dos modelos no Hugging Face na T de rerank | n |
| Texto do rerank | Enunciado + primeiras 300 palavras do excerto | Mesmo contexto do RAG | n |
| Filtro de área e tema | Igualdade exata com os valores de `GET /filtros`; valor desconhecido → 200 com lista vazia | Simples e previsível | n |
| Filtro de ano | `ano_de` e `ano_ate` inclusivos, inteiros; `ano_de > ano_ate` → 422 | Intervalo claro | n |
| Densa com filtro | Busca exata sobre todos os trechos elegíveis, agregada por documento antes de LIMIT k; HNSW só no caminho sem filtros | Preserva resultados de filtros seletivos sem depender de um top-N global nem do limite de varredura aproximada | y (AD-008) |
| Stack da interface | Next.js (App Router, TypeScript), sem biblioteca de componentes; Playwright para o teste de fumaça | Menos dependências | n |
| Serviço `web` no Compose | Perfil `ui` (`docker compose --profile ui up`) | Os obrigatórios sobem sem Node | n |

**Open questions:** none — all resolved or logged above.

---

## User Stories

### P3: Filtros por área, tema e ano (RF17)

**User Story**: Como auditor, quero restringir a busca a uma área, um tema ou um período, para achar o entendimento atual sobre o meu assunto.

**Acceptance Criteria**:

1. QUANDO `/buscar` recebe `area`, `tema`, `ano_de` e/ou `ano_ate` ENTÃO todos os resultados DEVEM satisfazer todos os filtros informados, nos três modos.
2. QUANDO há filtro na densa ENTÃO a busca DEVE aplicar os filtros antes de pontuar e cortar resultados, calcular distâncias exatas em todos os trechos elegíveis, agregar pelo melhor trecho de cada documento e retornar os primeiros `min(k, quantidade de documentos elegíveis)` com embeddings válidos. `n_trechos` não limita esse caminho; documentos fora do top-N global sem filtro NÃO DEVEM ser descartados. Empate DEVE seguir documento_id crescente.
3. QUANDO `ano_de > ano_ate` ENTÃO a API DEVE responder 422.
4. QUANDO `area` não existe ENTÃO a API DEVE responder 200 com `resultados = []`.
5. QUANDO `GET /filtros` é chamado ENTÃO a API DEVE responder `{areas: [...], temas: [...], ano_min, ano_max}` com valores distintos ordenados.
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
4. `GET /buscar` DEVE aceitar `rerank=true` apenas com modo híbrido, inclusive quando o modo é omitido. Com lexical ou densa, responder 422 antes de carregar o cross-encoder. O padrão é `false`. Manter `modo=hibrida` e indicar `rerank` na resposta.
5. QUANDO a híbrida retorna menos de 50 documentos ENTÃO o rerank DEVE reordenar só os que existem.
6. Os novos relatórios DEVEM seguir os mesmos diretórios de trabalho e publicação da feature 02. O comando `avaliar` sem `--rerank` DEVE reproduzir a grade base sem baixar o cross-encoder.

---

### P3: Interface web (RF16)

**User Story**: Como avaliador técnico do projeto, quero ver a busca e a resposta citada numa página, para entender o projeto sem ler código.

**Acceptance Criteria**:

1. QUANDO o usuário digita uma consulta e envia ENTÃO a página DEVE mostrar a lista de resultados com número/ano do acórdão, área, tema, enunciado e score, na ordem da API.
2. A página DEVE oferecer modo, modelo (de `GET /modelos`), filtros (de `GET /filtros`) e rerank. Ao sair do modo híbrido, desmarcar e desabilitar o rerank. A página de pergunta também DEVE enviar os filtros selecionados.
3. A página DEVE exibir a resposta e converter as referências válidas de `[1]`, `[1, 2]` e `[1][2]` em links para os respectivos cartões. Preservar a numeração do prompt. Referências inválidas ficam como texto, sem links. Exibir recusa em aviso distinto.
4. Em busca e pergunta, 422 ou 503 DEVE exibir texto legível para `detail` como string ou lista de erros. Associar a mensagem ao campo identificado por `loc` quando possível. Na ausência de formato reconhecido, mostrar aviso genérico sem interromper a página.
5. Todos os campos DEVEM ter rótulo, ser operáveis por teclado e ter contraste mínimo WCAG AA.
6. QUANDO `docker compose --profile ui up -d` roda ENTÃO a interface DEVE ficar em `http://localhost:3000` apontando para a API.

**Independent Test**: Playwright com respostas no formato real da API para busca, pergunta, referências agrupadas, filtros seletivos, restrições de rerank e erros 422/503 nas duas páginas.

---

## Implicit-Requirement Dimensions Sweep

| Dimension | Resolution |
| --------- | ---------- |
| Input validation & bounds | Anos inteiros, `ano_de ≤ ano_ate`; área/tema por igualdade; mesmos limites de `q` da feature 04 |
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
| RF17 | P3: Filtros | Tasks | Pending |
| RF15 | P3: Reranqueamento | Tasks | Pending |
| RF16 | P3: Interface | Tasks | Pending |

**Coverage:** 3 total, 3 mapped to tasks, 0 unmapped.

---

## Success Criteria

- [ ] Ganho e custo do rerank publicados, positivos ou não.
- [ ] Demonstração do README gravada na interface.
