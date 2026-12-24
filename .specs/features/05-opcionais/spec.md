# 05 — Opcionais: filtros, reranqueamento e interface web — Specification

**Status**: Entrega original verificada em 2026-12-23. [Migração T10–T12](tasks.md#phase-4-migração-para-shadcnui) e [correções T13–T17](tasks.md#phase-5-demonstração-e-correções) do RF16 verificadas em 2026-12-24 ([validação](validation-rf16.md)). Falta o aceite manual do primeiro minuto.
**PRD**: RF15, RF16, RF17 (todos opcionais; o usuário pediu os três nas specs)
**Depends on**: 04-api-entrega
**Scope**: Large
**Regra do PRD**: só começa depois que os obrigatórios das features 01–04 estiverem verificados.

## Problem Statement

Auditores costumam restringir a busca por área, tema ou período. O reranqueamento pode melhorar o topo da lista, mas tem custo de latência que precisa ser medido.

A aplicação Next.js em `web/` já permite buscar acórdãos e fazer perguntas. Hoje, componentes próprios e regras de CSS global definem os campos, cartões e avisos. A migração para shadcn/ui deve dar às duas páginas uma base visual comum e preservar os fluxos já verificados.

O avaliador técnico pode confundir o modo selecionado com o que gerou os resultados. Precisa também descobrir por conta própria como comparar métodos e interpretar uma referência sem documento. As [decisões da demonstração](context.md#demonstração-para-o-avaliador-técnico-ad-018) orientam esta revisão.

O [diagnóstico do front-end](context.md#diagnóstico-do-front-end) registra a versão avaliada e os testes anteriores à migração. O [design da migração](design.md#migração-em-web-ad-017) identifica os componentes que entram em cada página.

## Goals

- [x] Filtros por área, tema e ano em `/buscar`, `/perguntar` e na interface.
- [x] Modo com reranqueamento dos 50 primeiros, com ganho de nDCG@10 e custo de latência publicados.
- [x] Interface Next.js para buscar e perguntar, servida pelo Docker Compose.
- [x] Migrar formulários, cartões e avisos dessa interface para shadcn/ui, mantendo as rotas, a acessibilidade e o contrato com a API.
- [x] Permitir comparar Densa e Lexical no primeiro minuto, conferir a procedência dos resultados e das citações e investigar o mesmo caso nas duas páginas, inclusive no celular.

## Out of Scope

| Feature | Reason |
| ------- | ------ |
| Novo aplicativo Next.js, novas rotas ou remoção do Swagger UI | A mudança se limita ao cliente em `web/`. `/docs` continua como documentação da API |
| Redesenho da marca, modo escuro e atualização de Next.js ou React | O RF16 troca o kit de componentes e mantém a identidade visual e as versões atuais |
| Drizzle ORM na interface | A interface só chama a API; a lógica de busca fica num lugar só (AD-004). Ver premissas |
| Login, histórico persistente, favoritos, novo benchmark ou alterações no backend | Uma comparação temporária usa os endpoints e as medições existentes |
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
| Stack da interface | Adotar shadcn/ui no Next.js existente (App Router e TypeScript) | Decisão do usuário para as páginas de busca e pergunta | y (AD-017) |
| Tema | Integrar Tailwind CSS ao `web/app/globals.css` e conservar a identidade visual atual | Reutilizar as cores de foco, erro e aviso nos componentes compartilhados | n |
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

#### Migração para shadcn/ui

Como pessoa que pesquisa jurisprudência, quero reconhecer os mesmos filtros e avisos nas duas páginas e conseguir conferir a fonte de uma resposta usando apenas o teclado.

7. QUANDO o usuário alterna entre **Busca** (`/`) e **Pergunta** (`/perguntar`) ENTÃO as duas páginas DEVEM compartilhar tema e botões de envio do shadcn/ui, indicar a página ativa, atualizar o título e manter o foco visível por teclado. Ambas DEVEM funcionar pelo perfil `ui` sem depender do Swagger UI.
8. QUANDO o usuário envia um formulário ENTÃO os controles do shadcn/ui DEVEM preservar rótulos, dicas e o aviso sobre o provedor externo na pergunta. `GET /buscar` e `POST /perguntar` DEVEM receber os mesmos valores e tipos de antes, com os espaços originais de área e tema, sem filtros vazios nem controles desabilitados. Em um 422 por campo, o primeiro controle inválido DEVE receber foco e ter a mensagem associada à sua descrição. Após correção e envio válido, a mensagem DEVE desaparecer.
9. QUANDO a API devolve resultados, fontes ou erros gerais ENTÃO a interface DEVE usar cartões e alertas do shadcn/ui. Clique e Enter em cada citação válida DEVEM levar ao mesmo cartão único da fonte, com foco e destaque. Carregamento, busca vazia, recusa e resposta sem fonte DEVEM continuar distinguíveis por texto. Durante a espera, o usuário DEVE poder reenviar e só o pedido mais recente pode atualizar a tela.

**Recuperação de metadados (AC 9).** Se modelos e filtros falharem pela mesma causa, apresentar um único aviso que identifique os dois. Manter causas diferentes distinguíveis. “Tentar novamente” repete só as leituras que falharam, preserva a digitação e nunca envia uma consulta ou pergunta. Enquanto isso, o formulário continua utilizável.

**Verificação nas duas rotas.** Em 375 e 1280 px, conferir ausência de rolagem horizontal e de violações detectadas pelo axe. Em 375 × 500 px, conferir que a rolagem até o estado de espera respeita um erro 422 imediato e mantém a mensagem visível. Com movimento reduzido, o indicador de espera deve parar de girar.

**Independent Test**: Conferir no código o uso dos componentes nas duas rotas. No Playwright, enviar filtros com espaços, provocar e corrigir um erro 422, buscar e seguir uma citação pelo teclado. Verificar também 503, recusa e lista vazia. Repetir os testes com a API simulada no Chromium, Firefox e WebKit.

---

### Revisão do RF16 — experiência do avaliador

As prioridades abaixo ordenam as correções dentro do RF16. O PRD mantém a classificação original da feature. Os AC 1–9 continuam obrigatórios.

#### P1 · Conferir a execução (AC 10)

Como tech lead, quero saber quais parâmetros produziram a lista, mesmo enquanto preparo outra busca.

10. Após uma busca, inclusive vazia, mostrar consulta executada, modo, modelo efetivo quando aplicável, rerank, filtros enviados, quantidade e tempo de busca da API. Explicar o score conforme o método e preservar quatro casas. Ao editar qualquer parâmetro efetivo, indicar alterações pendentes sem reatribuir a lista. Restaurar os valores elimina o aviso. Uma resposta atrasada nunca substitui a mais recente.

**Teste independente.** Buscar com Densa, mudar para Lexical sem enviar, voltar ao modo inicial e depois enviar a híbrida com rerank. Verificar o resumo e a explicação em cada passo.

#### P1 · Comparar com a mesma consulta (AC 11–12)

Como gestor de dados, quero reproduzir uma comparação simples e localizar a evidência que justifica o padrão.

11. Oferecer um exemplo editável em Busca. Preenchê-lo não dispara requisição. Após uma execução Densa com bge-m3, “Comparar com Lexical” executa somente a lexical com a mesma consulta, filtros e limite, sem modelo nem rerank. Mostrar os dois rankings identificados por método, com posição, acórdão, quantidade e tempo separados. Preservar a ordem de cada lista. Impedir a comparação de parâmetros divergentes. Falha ou lista vazia na lexical não apaga a densa. Permitir repetir a lexical e fechar a comparação.
12. “Por que bge-m3?” explica a escolha com os resultados do projeto no JurisTCU, indica a métrica, a escala, os três grupos de 50 consultas e a origem publicada. Distinguir essa avaliação da latência da execução individual. Não apresentar scores de métodos diferentes como porcentagens, diferenças de qualidade ou confiança. Se o modelo estiver indisponível, explicar o motivo de a comparação guiada não estar disponível e manter a busca manual.

**Teste independente.** Partir de uma página limpa, preencher o exemplo, buscar, comparar e abrir a justificativa. Conferir os dois pedidos e rankings com acórdãos em ordens diferentes. Repetir com filtros, falha parcial e resposta vazia.

#### P1 · Conferir resposta e referências (AC 13)

Como auditor, quero identificar a pergunta respondida e distinguir uma referência encontrada de uma que não corresponde a documento algum.

13. Mostrar a pergunta enviada, filtros e `modelo_llm` quando informado. Editar o rascunho sinaliza alterações pendentes. Com citações válidas e inválidas juntas, anunciar a contagem de acórdãos distintos citados e a de referências sem correspondência. Conservar o texto literal e criar links apenas para fontes confirmadas. Manter recusa e resposta sem fonte distintas. A correspondência de uma referência com um documento não atesta a afirmação.

**Teste independente.** Para um documento e a resposta `[1, 9][1]`, esperar um cartão, dois links ao mesmo destino, uma referência inválida anunciada uma vez e nenhum link para 9. Editar a pergunta e conferir a origem da resposta anterior.

#### P2 · Continuar o mesmo caso (AC 14)

Como avaliador, quero voltar de Pergunta à comparação sem refazer a busca.

14. A navegação interna preserva o formulário e a última busca concluída, inclusive a comparação. “Usar como pergunta” transfere texto e filtros daquela execução para um rascunho, sem transferir modo ou modelo. Nenhum POST antes de “Perguntar”. Navegar pelo menu não copia o caso. Um recarregamento completo descarta os resultados em memória.

**Teste independente.** Comparar, transferir, verificar o aviso de privacidade e ausência de POST, enviar uma vez e voltar pelo menu e pelo histórico do navegador. Conferir filtros, listas e ausência de novas buscas automáticas.

#### P2 · Enviar no celular (AC 15)

Como avaliador em uma tela estreita, quero iniciar uma consulta sem passar por todos os filtros opcionais.

15. Em 390 × 844, com metadados carregados, zoom de 100% e teclado virtual fechado, campo e botão de envio devem estar inteiramente visíveis na abertura de cada rota. Preservar modo e modelo em Busca e o aviso do provedor em Pergunta. Filtros recolhidos indicam os ativos, continuam no envio e abrem antes de focar um erro interno. A comparação funciona sem rolagem horizontal.

**Teste independente.** Medir os limites dos controles, preencher e recolher filtros, enviar e provocar 422 imediato em um ano a 375 × 500. Verificar mensagem, foco, correção e reenvio pelo teclado.

## Implicit-Requirement Dimensions Sweep

| Dimension | Resolution |
| --------- | ---------- |
| Input validation & bounds | Anos inteiros de 1 a 9999, `ano_de ≤ ano_ate`; área/tema por igualdade, com até 500 caracteres e sem NUL; mesmos limites de `q` da feature 04 |
| Failure / partial-failure states | Erros da API exibidos na interface (AC 4); rerank sem modelo baixado falha com 503 "modelo de rerank indisponível" |
| Idempotency / retry / duplicate handling | Repetir só a consulta lexical que falhou. Nenhum reenvio automático da pergunta ao provedor externo |
| Auth boundaries & rate limits | N/A because demonstração local sem usuários (igual à feature 04) |
| Concurrency / ordering | Cross-encoder em memória; metadados de filtros/modelos consultados por requisição; ordem da busca filtrada determinística por score e documento_id |
| Data lifecycle / expiry | Uma busca e sua comparação em memória por aba, sem histórico persistente |
| Observability | `latencia_ms` na resposta inclui o rerank |
| Custo dos filtros | Medir a busca exata filtrada separadamente, incluindo filtro seletivo e filtro amplo; não atribuir seu custo à medição padrão sem filtros da feature 04 |
| External-dependency failure | Download do cross-encoder na 1ª execução; falha → 503 só para `rerank=true` |
| State-transition integrity | Na busca e na pergunta, apenas a requisição mais recente atualiza o resultado. Um erro de campo leva o foco ao primeiro controle inválido |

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
| RF16 (AC 1–6) | P3: Interface Next.js original (T6–T8) | Execute | Verified |
| RF16 (AC 7) | P3 · Tema, navegação e envio (T10) | Execute | Verified |
| RF16 (AC 8) | P3 · Formulários e erros por campo (T11) | Execute | Verified |
| RF16 (AC 9) | P3 · Cartões, citações e avisos (T12) | Execute | Verified |
| RF16 (AC 10) | P1 · Identificação da busca (T13) | Execute | Verified |
| RF16 (AC 11–12) | P1 · Comparação e justificativa (T14) | Execute | Verified |
| RF16 (AC 13) | P1 · Origem da resposta e referências mistas (T15) | Execute | Verified |
| RF16 (AC 14) | P2 · Continuidade entre rotas (T16) | Execute | Verified |
| RF16 (AC 15) | P2 · Formulários e comparação no celular (T17) | Execute | Verified |

**Coverage:** Os três requisitos do PRD estão mapeados. A [validação original](validation.md) cobre os AC 1–6 do RF16. A [validação da revisão](validation-rf16.md) repete esses fluxos e cobre os AC 7–15.

---

## Success Criteria

- [x] Ganho e custo do rerank publicados, positivos ou não.
- [x] Demonstração do README gravada na interface.
- [x] Componentes do shadcn/ui em uso em ambas as páginas, com lint e build aprovados. A suíte Playwright com axe passa nos três navegadores e o contêiner `web` serve o CSS e o JavaScript das duas rotas.
- [ ] Em sessão local com respostas simuladas imediatas, um avaliador consegue partir da Busca vazia, comparar os métodos e explicar a escolha de bge-m3 em até 60 s sem abrir código. Registrar tempo e caminho no aceite manual. O limite avalia a interação, sem impor meta de latência ao backend.
- [x] AC 10–15 demonstrados com cenários positivos, falhas parciais e navegação por teclado. Registrar evidências da revisão separadamente da validação original.
