# RF16 — migração e experiência do avaliador (T10–T17) — Validation

**Spec**: [spec.md](spec.md), RF16 AC 1–15. A validação da entrega original continua em [validation.md](validation.md).
**Ambiente**: Windows 11, Node 22.11.0, API simulada por `page.route`, servidor standalone na porta 3100.

## Registro do autor por tarefa

Contagem de testes aprovados por navegador, com o gate UI completo (`npm run lint`, `npm run build`, `npx playwright test`).

| Tarefa | Chromium | Firefox | WebKit | Falhas | Repetições | Evidências |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| T10 | 90 | 90 | 90 | 0 | 0 | CLI: base `base` (Base UI), estilo `base-nova`, componente `button`. Em uma cópia sem `node_modules`, `npm ci` e `npm run build` passaram, `/` e `/perguntar` saíram estáticas, e o servidor standalone serviu os CSS e JavaScript das duas com 200. Um só CSS emitido, sem `@import`, `@apply` ou `@theme` por resolver e sem configuração de PostCSS |
| T11 | 95 | 95 | 95 | 0 | 0 | Uma repetição do gate durante o ajuste: no WebKit, a rolagem até o campo cortava uma fração de pixel do rótulo, e o campo ganhou margem de rolagem. O foco (3 px, azul ou branco na navegação) é conferido em todo Tab dos testes, inclusive nos seletores e no `Checkbox`, que é um `button` nativo com o `id`; o input auxiliar oculto só leva o valor. Falhas de `/filtros` e `/modelos`, lista de modelos vazia e 422 em seletor e ano a 375 × 500: `busca.spec.ts` e `perguntar.spec.ts` |
| T12 | 97 | 97 | 97 | 0 | 0 | Standalone: aviso único para a mesma causa, causas distintas separadas, repetição só das leituras que falharam sem perder a digitação nem enviar consulta (`busca.spec.ts`, `perguntar.spec.ts`). Cartões e alertas conferidos por `data-slot`, sem alerta dentro de alerta. Compose: ver a tabela abaixo |
| T13 | 111 | 111 | 111 | 0 | 0 | Resumo, aviso de pendência e os quatro tipos de score em `busca.spec.ts`, bloco "execução". O formulário passou de `FormData` a estado controlado: o rascunho precisa ser comparado a cada edição com o que foi enviado, pelo mesmo serializador (`web/lib/execucao.ts`). Os `name` continuam nos campos, e as requisições não mudaram |
| T14 | 122 | 122 | 122 | 0 | 0 | Primeiro minuto, justificativa do bge-m3, lexical vazia, 503 com repetição só da lexical, clique duplo, fechar durante a espera, nova busca antes do retorno e bge-m3 indisponível: `comparacao.spec.ts`. Capturas conferidas em 1280 e 375 px |
| T15 | 131 | 131 | 131 | 0 | 0 | Uma repetição do gate: 7 falhas por navegador, porque o título do resumo repetia o rótulo do campo. Bloco "procedência" de `perguntar.spec.ts`: rascunho editado depois do envio, modelo principal, alternativo e nulo, `[1, 9][1]` e reenvio durante a espera. Expectativa alterada: com fontes e referências inválidas juntas, o estado passou de "A resposta cita N acórdãos." para a contagem das duas, como pede o AC 13. O resumo se chama "O que foi enviado", porque "Pergunta enviada" repetiria o rótulo do campo |
| T16 | 136 | 136 | 136 | 0 | 0 | Uma repetição do gate: o botão novo tirava o primeiro resultado da tela em 375 px, e foi para a linha de ações; um teste novo tinha uma corrida, corrigida nele. `navegacao.spec.ts`: volta pelo menu e pelo histórico com `/filtros` e `/modelos` atrasados, recarga, transferência única (armazenamento, cookies, `history.state`, endereço e console sem o texto), saída durante busca, lexical e pergunta, e opção que saiu da lista. O layout continua no servidor, e as rotas, estáticas |
| T17 | 148 | 148 | 148 | 0 | 0 | Os filtros recolhem com `Button` e `aria-expanded`, e não com `details`, que o design preferia: em tela larga eles ficam sempre abertos, e um `details` fechado não se abre só com CSS em todos os navegadores. `estreita.spec.ts`: campo, envio, modo, modelo e aviso inteiros em 390 × 844, filtros recolhidos com o resumo dos ativos, 422 imediato em ano recolhido a 375 × 500 com correção pelo teclado, comparação e resposta com referências mistas em 375 e 1280 px. O gate achou no WebKit uma corrida da T16 (8 falhas em 25 repetições): a resposta que chegava logo depois da saída da página ainda entrava na busca guardada. O cancelamento passou para `useLayoutEffect`, e 75 repetições nos três navegadores passaram. Compose: ver a tabela abaixo |

<!-- fim da tabela por tarefa -->

### Verificação no Compose

Suíte com `E2E_URL=http://localhost:3000`, no contêiner `web` saudável. As duas rotas e todos os CSS e JavaScript delas responderam 200, e o JavaScript servido traz `http://localhost:8000`, a origem que `web/e2e/api.ts` intercepta. Toda requisição sem interceptação reprova o teste: nenhum provedor real foi chamado.

| Tarefa | Chromium | Firefox | WebKit | Falhas | Comando de subida |
| --- | ---: | ---: | ---: | ---: | --- |
| T12 | 97 | 97 | 97 | 0 | `docker compose --profile ui up -d --build --no-deps web` (sem a API, que a suíte simula) |
| T17 | 148 | 148 | 148 | 0 | `docker compose --profile ui up -d --build web`, com banco, API e interface saudáveis. Fora da suíte, um navegador abriu as duas rotas contra a API real do contêiner, com o banco vazio: os avisos trouxeram o `dados ainda não ingeridos` dela, também ao buscar |
| Versão final (`8f8a4f7`) | 154 | 154 | 154 | 0 | O mesmo comando, depois do PASS e da última correção. Antes, `eb9f9c4` teve o mesmo resultado |

### Aceite manual do primeiro minuto

**Pendente.** Depende de uma pessoa, e nenhuma sessão foi feita. O teste “primeiro minuto” de `comparacao.spec.ts` cobre só o percurso automatizado, e não prova que alguém entende a diferença entre as listas em 60 s. Roteiro: “Aceite manual da revisão”, em [design.md](design.md). Registrar aqui duração, dispositivo, êxito, dificuldades e a origem simulada dos dados.

## Verifier

**Data**: 2026-12-24. **Verificador**: agente independente, que não escreveu o código. **Intervalo**: `72f0422..HEAD` (`9e43094`), T10 a T17.

**Veredito: FAIL.** O gate passa e nenhum fluxo principal dos AC 1–15 falhou. A reprovação vem dos testes: 7 dos 14 mutantes sobreviveram, e um deles mostra uma cláusula do AC 12 sem nenhuma asserção. A leitura do código e as sondas acharam também quatro defeitos menores. Nada disso é bloqueante, e as correções são pequenas.

### Critérios de aceite

“busca”, “perguntar”, “comparacao”, “navegacao” e “estreita” são os arquivos `web/e2e/*.spec.ts`.

| AC | Resultado que a spec define | Evidência (`arquivo:linha` e asserção) | Resultado |
| --- | --- | --- | --- |
| 1 | Campos e ordem da API, score | busca:99-110, `toHaveText` dos três títulos e das três listas, com `0,7124` | PASS |
| 2 | Padrões da API; rerank só na híbrida; filtros na pergunta | busca:347-360, busca:454-463; perguntar:135-143 | PASS |
| 3 | Links só em citações válidas, com a numeração do prompt; recusa à parte | perguntar:256-259, `links` e `idsDosCartoes` iguais aos esperados; perguntar:491-495 | PASS |
| 4 | 422 e 503 legíveis, no campo do `loc`; formato desconhecido dá aviso genérico | busca:517-519, busca:599-613; perguntar:602-607, perguntar:671-685 | PASS |
| 5 | Rótulo, teclado e contraste AA | busca:788-831, busca:837-867; perguntar:814-850, perguntar:856-893 | PASS, com ressalva: ver os defeitos 1 e 2 |
| 6 | Perfil `ui` em `localhost:3000` | Só a tabela “Verificação no Compose”, do autor. Não repeti | Evidência do autor |
| 7 | Tema e botões comuns, página ativa, título, foco visível, sem `/docs` | perguntar:764-773 (cores, `type`, `data-slot`, contorno de 3 px), perguntar:777-787, perguntar:792 | PASS. A parte do Compose é evidência do autor |
| 8 | Mesmos valores e tipos, espaços preservados, sem filtro vazio; 422 com foco e descrição, que some no acerto | busca:407-409, busca:735-738, busca:767-783; perguntar:116-119, perguntar:163-165, perguntar:570-579, perguntar:702-713 | PASS no comportamento. Gap de teste: ano só com espaços (M01) |
| 9 | Cartões e alertas do kit; clique e Enter no mesmo cartão com foco; estados distintos; só o último pedido vale | busca:104, busca:571-573; perguntar:318-343, perguntar:491, perguntar:505, perguntar:534-540; busca:133-139 | PASS |
| 9, metadados | Um aviso para a mesma causa; repetir só o que falhou; digitação preservada; nenhum envio | busca:654-688, `expect(leituras).toEqual(["/filtros"])` e `expect(buscas).toEqual([])`; perguntar:722-736 | PASS |
| Duas rotas | 375 e 1280 px sem rolagem e sem violações do axe; 422 imediato a 375 × 500; movimento reduzido | busca:837-867, busca:178-185, busca:154-155; perguntar:856-893, perguntar:556-560, perguntar:528-529 | PASS |
| 10 | Execução identificada, inclusive vazia; score por método; pendência que some ao restaurar; resposta atrasada ignorada | busca:206-217 (quatro métodos), busca:226-234, busca:246-290, busca:307-317, busca:334-336 | PASS |
| 11 | Exemplo sem requisição; lexical com a mesma consulta, filtros e limite; listas separadas; falha não apaga a densa; repetir e fechar | comparacao:72, comparacao:78-91, comparacao:130-132, comparacao:152-169, comparacao:181-197, comparacao:213-223, comparacao:231-236 | PASS no comportamento. Gaps de teste: M05, M06 e M07 |
| 12 | Resultados no JurisTCU, métrica, escala, três grupos de 50, origem; distinguir da latência individual; sem porcentagem; motivo se faltar o modelo | comparacao:94, comparacao:98-108, comparacao:259-266 | **GAP.** Nenhuma asserção cobre a distinção entre avaliação e latência (M08) nem o que é cada grupo (M09). O texto existe em `web/components/PorQueBgeM3.tsx:50-57`, e os valores conferem com o README |
| 13 | Pergunta, filtros e `modelo_llm`; pendência; contagens; texto literal; links só confirmados | perguntar:360-393, perguntar:399-417, perguntar:425-444, perguntar:475-482 | PASS |
| 14 | Busca e comparação preservadas; transferência explícita e única; nenhum POST antes de “Perguntar”; recarga descarta | navegacao:112-148, navegacao:166-191, navegacao:205-213, navegacao:237-270 | PASS, com imprecisão da spec |
| 15 | 390 × 844 com campo e envio inteiros; filtros ativos resumidos; erro interno abre antes do foco; comparação sem rolagem horizontal | estreita:89-101, estreita:131-138, estreita:161-184, estreita:219-264, estreita:277-282 | PASS no comportamento. Gap de teste: texto longo no resumo (M13) |

**Casos de borda.** `jina` sem chave aparece desabilitado (busca:415-418). Filtro que elimina tudo: a página mostra a recusa sem modelo (perguntar:404-412), e a API é coberta por `tests/integration/test_api_filtros.py:334-337`, fora do intervalo.

**Contrato com a API.** Os validadores novos de `web/lib/api.ts:132-143` e `:162-173` foram comparados, por leitura, com `RespostaBusca` em `src/projeto_b/api.py` e `RespostaRAG` em `src/projeto_b/rag.py`. Modelo nulo só na lexical, `rerank` booleano, `k` inteiro, contagem de inválidas por ocorrência e `modelo_llm` nulo na recusa sem LLM: tudo confere. Não testei a interface contra uma API real com dados. O autor só o fez com o banco vazio.

**Imprecisões da spec**

- AC 14: “preserva o formulário” não diz qual. O design restringe à Busca, e o código segue: o rascunho e a resposta da Pergunta se perdem ao trocar de página.
- AC 13: com citações só inválidas, a spec não diz se a contagem delas deve ser anunciada. A página mostra apenas a ressalva de resposta sem fonte, como no design.
- AC 10 e 13: “indicar alterações pendentes” não diz se um leitor de tela deve ser avisado. O aviso é visível, mas não fica em região de estado (`web/components/ResumoExecucao.tsx:29`).

### Defeitos encontrados no código

Reproduzidos com sondas numa cópia descartada. Os dois primeiros ocorrem nos três navegadores. Os outros dois só foram sondados no Chromium.

1. **Rolagem horizontal da Busca em 320 px, já na abertura.** `web/app/page.tsx:129-136`: o botão “Usar exemplo: obra com imprevisto no solo” não quebra linha, e o documento mede 334 px. Abrir `/` a 320 px, ou a 1280 px com zoom de 400%, basta. A spec só exige 375 e 1280 px, mas `estreita.spec.ts:280-282` já cobra os 320 px na Pergunta. A largura também depende da fonte instalada: com Arial no lugar da Bahnschrift, o botão invade a margem interna do cartão em 375 px. Com Verdana, a página rola até em 390 px.
2. **O foco se perde ao repetir uma leitura.** `web/components/Comparacao.tsx:137-141`: Enter em “Repetir a Lexical” remove o botão, e o foco vai para `body`, durante a espera e depois dela. O mesmo ocorre em `web/components/AvisoMetadados.tsx:15-25` quando “Tentar novamente” dá certo. “Fechar comparação” já devolve o foco, então falta só o mesmo cuidado aqui.
3. **Dica sem o nome do modelo.** `web/app/page.tsx:77` guarda `modelo: ""` se nenhum estava disponível no envio. Buscar na Lexical assim, ir à Pergunta e voltar com os modelos no ar mostra “ não está disponível agora. No lugar dele, bge-m3.” (`web/app/page.tsx:267`).
4. **Aviso de indisponibilidade ao lado do botão de comparar.** `web/app/page.tsx:227` e `:242`: se o bge-m3 sai do ar depois de uma busca guardada, a página diz que a comparação guiada não está disponível e ainda mostra “Comparar com Lexical”, desabilitado por alteração pendente.

### Integridade dos testes anteriores

Nenhum teste de `busca.spec.ts` ou `perguntar.spec.ts` foi removido, pulado ou renomeado, e não há `skip`, `only` nem `fixme` nas linhas novas. O texto do estado com citações válidas e inválidas mudou em perguntar:260-267. A mudança é legítima: o AC 13 pede as duas contagens, e a asserção continua exata. As outras trocas endurecem: a mensagem de erro é localizada pelo ID, a borda do rerank passou a ser conferida, e `tab()` exige também cor e espessura do contorno. O desvio do WebKit que foca links sem Tab já existia antes do intervalo.

### Gate

`npm run lint` e `npm run build` saíram com 0, e `/` e `/perguntar` continuam estáticas. `npx playwright test --workers=20`: 444 aprovados, 148 por navegador, nenhuma falha, nenhum pulado, em 1,4 min. Antes do intervalo eram 88 por navegador, portanto 60 a mais. Não houve evento 2004 no log do Windows.

### Sensor de discriminação

Nível ampliado, em cópia de `git archive HEAD web` com `npm ci` próprio. Sem mutação, a cópia passou os 148 testes no Chromium. Cada mutante foi compilado e enfrentou os cinco arquivos de teste no Chromium. Todos compilaram, e cada mutante morto reprovou os testes nomeados abaixo enquanto os demais passaram na mesma execução.

| # | AC | Mutação | Resultado |
| --- | --- | --- | --- |
| M01 | 8 | `web/lib/filtros.ts:16`: espaços contam como filtro preenchido | **Sobreviveu.** Gap real: a requisição passa a levar `ano_de=++` |
| M02 | 9 | `web/lib/metadados.ts:24`: repetir relê também os modelos que já carregaram | Morto por busca:639 |
| M03 | 10 | `web/app/page.tsx:237`: os filtros do resumo saem do rascunho | Morto por busca:293 |
| M04 | 10 | `web/app/page.tsx:74`: reenviar não cancela o pedido anterior | Morto por busca:123 e busca:293 |
| M05 | 11 | `web/lib/execucao.ts:42`: limite da lexical fixo em 10 | **Sobreviveu.** Gap de teste sem efeito hoje: a página não envia `k`, e a API sempre confirma 10 |
| M06 | 11, 15 | `web/components/Comparacao.tsx:63`: fechar não volta à Densa | **Sobreviveu.** Gap real: em 375 px, ver a Lexical, fechar, comparar de novo e receber 503 deixa a página sem nenhuma lista |
| M07 | 11 | `web/components/Comparacao.tsx:51`: 422 por campo na lexical não mostra mensagem | **Sobreviveu.** Gap de teste em caminho improvável: a densa já validou os mesmos parâmetros |
| M08 | 12 | `web/components/PorQueBgeM3.tsx:54-57`: some a distinção entre avaliação e latência | **Sobreviveu.** Gap real: cláusula do AC sem asserção |
| M09 | 12 | `web/components/PorQueBgeM3.tsx:51`: descrições de G1 e G2 trocadas | **Sobreviveu.** Gap real: informação errada passaria |
| M10 | 13 | `web/app/perguntar/page.tsx:162`: referências mistas sem destaque | Morto por perguntar:420 |
| M11 | 14 | `web/app/page.tsx:70`: sair da Busca não cancela o pedido | Morto por navegacao:216 |
| M12 | 15 | `web/components/CamposFiltros.tsx:31`: erro não abre os filtros | Morto por busca:753, estreita:142 (duas rotas) e perguntar:688 |
| M13 | 15 | `web/app/globals.css:225`: o resumo não quebra palavra longa | **Sobreviveu.** Gap real: com 80 letras sem espaço em 375 px, o documento vai a 610 px |
| M14 | 8, 15 | `web/app/page.tsx:82`: a rolagem até a espera ignora o 422 imediato | Morto por busca:178 e estreita:142 |

**Resultado**: 7 mortos e 7 sobreviventes. Nenhum sobrevivente é equivalente, mas M05 e M07 não têm efeito com a API atual.

### Lacunas, por prioridade

1. AC 12: conferir em comparacao:98 a distinção entre avaliação e latência e a descrição de G1, G2 e G3 (M08, M09).
2. AC 11 e 15: em estreita:258-262, comparar de novo com a lexical em falha e exigir a lista da Densa à vista (M06).
3. AC 15 e verificação a 375 px: consulta e filtro longos sem espaço, com a largura medida depois da busca (M13).
4. AC 8: ano só com espaços fora da requisição, nas duas rotas (M01).
5. AC 5: devolver o foco depois de “Repetir a Lexical” e de “Tentar novamente” (defeito 2).
6. AC 15: deixar o botão do exemplo quebrar linha e medir a Busca a 320 px (defeito 1).
7. AC 11: limite diferente de 10 e 422 por campo na lexical (M05, M07).
8. Defeitos 3 e 4, de texto.

### O que não foi verificado aqui

- O Compose (AC 6 e parte do AC 7) é evidência do autor, de T12 e T17.
- O aceite manual do “primeiro minuto” continua **pendente**, por depender de uma pessoa. Não conta como falha.

### Rodada 2

**Data**: 2026-12-24. **Intervalo**: `9e43094..e6c6ccf`, mesmo verificador. As linhas citadas abaixo são as de `e6c6ccf`.

**Veredito: FAIL, por uma única correção.** As oito lacunas da rodada 1 fecharam, e os sete sobreviventes agora morrem. Resta um defeito que a correção do foco introduziu em `AvisoMetadados.tsx`, na parte que nenhum teste cobre. Todos os AC 1–15 têm agora asserção no resultado da spec. A exceção continua a ser o Compose, que é evidência do autor.

#### Lacunas da rodada 1

| # | Situação | Evidência |
| --- | --- | --- |
| 1. AC 12, textos da justificativa | Fechada | comparacao:100-105 exige as duas frases inteiras. M08 e M09 morrem |
| 2. Reabrir em tela estreita com falha | Fechada | estreita:291-294: 503 ao comparar de novo, e a Densa continua com dois itens. M06 morre |
| 3. Texto longo a 375 px | Fechada | estreita:198-219: consulta de 80 letras em 320 e 375 px, nas duas rotas. M13 morre |
| 4. Ano só com espaços | Fechada | estreita:127 e estreita:139, nas duas rotas. M01 morre |
| 5. Foco ao repetir uma leitura | Fechada no caso relatado, com regressão | `web/components/Comparacao.tsx:145` e comparacao:184; `web/components/AvisoMetadados.tsx:7-9` e busca:683-684. Ver o defeito 5 |
| 6. Busca a 320 px | Fechada | `web/app/page.tsx:137` e estreita:206. Nas sondas, nos três navegadores, o documento coube em 320, 375 e 390 px também com Arial e Verdana, e em 390 × 844 o botão “Buscar” termina no máximo em 734 px |
| 7. Limite e 422 por campo na lexical | Fechada | comparacao:171-174 e comparacao:215-223. M05 e M07 morrem |
| 8. Dica sem nome e aviso ao lado do botão | Fechada | `web/app/page.tsx:78` com navegacao:371; `web/app/page.tsx:101-106` com navegacao:345-355 |

#### Defeitos novos

Reproduzidos com sondas nos três navegadores.

5. **A página pula sozinha quando as opções terminam de carregar.** `web/components/AvisoMetadados.tsx:7-9`: a condição é o foco estar em `body`, e isso também acontece ao clicar ou tocar em qualquer texto. Com `/filtros` lento, a 375 × 500: clicar em “Tentar novamente”, buscar, rolar até o terceiro resultado e clicar no texto dele. Quando os filtros chegam, o foco vai para “Opções carregadas.”, e a rolagem cai de 1.792 para 117 px no Chromium e no Firefox. No WebKit, de 1.793 para 1.718 px. O certo é mover o foco só se ele estava no próprio botão quando ele sumiu.
6. **Foco perdido ao fechar uma comparação guardada sem o bge-m3.** `web/app/page.tsx:103-106` e `web/components/Comparacao.tsx:59-65`: fechar devolve o foco a “Comparar com Lexical”, mas esse botão deixa de existir no mesmo instante, e o foco vai para `body`. Menor.
7. **A comparação some se os modelos chegam sem o bge-m3 durante a espera ou a falha da lexical.** `web/app/page.tsx:106` só preserva a comparação concluída. Voltar à Busca com `/modelos` lento, comparar, receber 503 e então chegar a lista sem o bge-m3 retira o erro e “Repetir a Lexical”. O aviso de indisponibilidade aparece, e a lista da Densa fica. Menor e raro.

#### Gate

Lint e build saíram com 0, e as duas rotas continuam estáticas. Playwright com `--workers=20`: 459 aprovados, 153 por navegador, nenhuma falha e nenhum pulado, em 1,5 min. Nenhuma asserção foi enfraquecida. Em estreita, `expect(buscas).toBe(2)` passou para dentro dos dois ramos, porque o ramo estreito agora faz uma terceira busca de propósito.

#### Sensor

Mesmo método. Sem mutação, a cópia passou os 153 testes no Chromium. Todos os mutantes mortos caíram numa asserção.

| # | Mutação | Resultado |
| --- | --- | --- |
| M01, M05, M06, M07, M08, M09, M13 | Os sobreviventes da rodada 1 | Todos mortos, por estreita:105, comparacao:215, estreita:225, comparacao:150, comparacao:62 (dois) e estreita:199 |
| M15 | `web/app/perguntar/page.tsx:39`: sair não cancela a pergunta. Não tinha sido rodado na rodada 1 | Morto por navegacao:216, que agora confere o sinal do `fetch` |
| M16 | `web/components/AvisoMetadados.tsx:8`: a confirmação toma o foco sempre | **Sobreviveu.** Gap real: tiraria o foco de quem já digita na consulta, e o AC 9 pede o formulário utilizável durante a repetição |
| M17 | `web/components/Comparacao.tsx:145`: repetir não move o foco | Morto por comparacao:150 |
| M18 | `web/app/page.tsx:106`: a comparação já feita some sem o bge-m3 | Morto por navegacao:328 |
| M19 | `web/app/page.tsx:137`: o botão do exemplo não quebra linha | Morto por estreita:199, em 320 px |

**Resultado**: 11 mortos e 1 sobrevivente.

#### O que falta

1. AC 9: corrigir o defeito 5 e testar que, com o foco em outro campo ou em `body` por um clique, a chegada das opções não move o foco nem a rolagem (M16).
2. Opcionais, menores: defeitos 6 e 7.

O aceite manual do “primeiro minuto” continua **pendente**, e o Compose não foi repetido com `e6c6ccf`.

### Rodada 3

**Data**: 2026-12-24. **Intervalo**: `e6c6ccf..eb9f9c4`, mesmo verificador. As linhas citadas abaixo são as de `eb9f9c4`.

**Veredito final: PASS.** As três lacunas da rodada 2 fecharam, os cinco mutantes morreram e nenhum AC ficou sem asserção. Resta uma ressalva visual, que não bloqueia. O Compose é evidência do autor, e o aceite manual segue pendente.

#### Lacunas da rodada 2

| # | Situação | Evidência |
| --- | --- | --- |
| 1. A página pulava quando as opções chegavam (defeito 5, M16) | Fechada | `web/components/AvisoMetadados.tsx:18-32`: o botão usado fica no lugar, e não há mais código de foco. busca:694-737 confere o foco na consulta e, com o foco em `body`, a posição do texto. Repeti o cenário nos três navegadores: o texto ficou na mesma altura (107 ou 108 px), e o foco não mudou |
| 2. Foco perdido ao fechar sem o bge-m3 (defeito 6) | Fechada | `web/app/page.tsx:102-103` não desmonta mais a comparação. navegacao:358-361 fecha com Enter e exige o foco em “Comparar com Lexical”. Confirmado nos três navegadores |
| 3. A falha da lexical sumia quando os modelos chegavam (defeito 7) | Fechada, sem teste próprio | Mesma mudança. Na sonda, nos três navegadores, o erro e “Repetir a Lexical” continuaram, o foco não se perdeu, e repetir funcionou |

**Defeito 4 da rodada 1.** Continua resolvido, agora de outro modo. O botão de comparar aparece desabilitado, mas o motivo é o certo: a descrição dele é o aviso de indisponibilidade, e a orientação “busque de novo ou desfaça” não aparece (`web/components/Comparacao.tsx:47` e `:81`, navegacao:346-348).

**O teste de rolagem.** Medir a posição do texto na tela está certo. Quando o aviso de erro some acima, o navegador compensa a altura: o `scrollY` cai 63 px, e o texto fica parado. Exigir `scrollY` constante reprovaria o comportamento correto. A folga de 5 px é pequena perto dos saltos que o teste precisa pegar, e o teste também exige `scrollY` acima de 500 antes da chegada. M21 e M22 mostram que ele detecta tanto o defeito da rodada 2 quanto uma rolagem sem mudança de foco.

#### Gate

Lint e build saíram com 0, e as duas rotas continuam estáticas. Playwright com `--workers=20`: 462 aprovados, 154 por navegador, nenhuma falha e nenhum pulado, em 1,4 min. Em navegacao:346, `toHaveCount(0)` virou `toBeDisabled()` com a descrição conferida. A troca acompanha a mudança de desenho e não enfraquece o teste.

#### Sensor

Mesmo método. Sem mutação, a cópia passou os 154 testes no Chromium. Todos caíram numa asserção.

| # | Mutação | Resultado |
| --- | --- | --- |
| M20 | `AvisoMetadados.tsx`: o botão toma o foco sempre que as opções chegam (a intenção do M16) | Morto por busca:694 |
| M21 | `AvisoMetadados.tsx`: toma o foco só se ele estiver em `body` (o defeito da rodada 2) | Morto por busca:694 |
| M22 | `AvisoMetadados.tsx`: puxa só a rolagem, sem mudar o foco | Morto por busca:694 |
| M23 | `Comparacao.tsx:47`: a orientação de alterações pendentes aparece sem o bge-m3 | Morto por navegacao:328 |
| M24 | `AvisoMetadados.tsx:19`: o botão some depois de carregar | Morto por busca:639 e busca:694 |

**Resultado**: 5 mortos, nenhum sobrevivente.

#### Ressalva que não bloqueia

**Botões desabilitados parecem ativos.** `web/components/ui/button.tsx:6`: o estilo de desabilitado usa `disabled:`, mas `focusableWhenDisabled` marca só `aria-disabled`. “Comparar com Lexical” desabilitado tem a mesma opacidade, as mesmas cores e o mesmo cursor de quando está ativo, nos três navegadores. O mesmo vale para “Opções carregadas”, que se apresenta como um botão clicável e não faz nada. O caso de “Comparar com Lexical” existe desde a T14 e me escapou nas rodadas anteriores. O leitor de tela recebe o estado certo, e o clique não tem efeito. A spec não define a aparência. Basta repetir o estilo com `aria-disabled:`.

#### O que continua fora desta verificação

- O aceite manual do “primeiro minuto” está **pendente**.
- O Compose com `eb9f9c4` está na tabela do autor e não foi repetido aqui.
- A interface ainda não rodou contra uma API real com dados.

## Depois do PASS

O autor corrigiu a lacuna visual da rodada 3: um botão desabilitado que ainda recebe foco agora tem a mesma aparência de um desabilitado comum (`web/components/ui/button.tsx`, conferido em `comparacao.spec.ts`). O Verifier não reviu essa mudança. O gate e a verificação no Compose foram repetidos depois dela.

Na primeira execução do gate, um teste do Firefox falhou ao abrir `/perguntar`: os seletores não carregaram. O Windows registrou o evento 4227 (reuso de portas locais) durante essa execução, depois de várias suítes seguidas. É a causa provável, não provada. Com as portas liberadas, o teste passou 20 vezes seguidas, e o gate completo passou com 154 por navegador.

No CI, com as fontes do Linux, o primeiro resultado saía da tela em 375 px nos três navegadores: o resumo da execução ocupava mais linhas. No Windows sobravam só 13 px, e nenhuma rodada viu isso. Em tela estreita, o estado passou a parar mais alto, e o teste ganhou uma variante com Verdana, que falhava antes da correção. São 155 testes por navegador.
