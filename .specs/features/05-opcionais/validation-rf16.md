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
| T15 | 131 | 131 | 131 | 0 | 0 | Bloco "procedência" de `perguntar.spec.ts`: rascunho editado depois do envio, modelo principal, alternativo e nulo, `[1, 9][1]` e reenvio durante a espera. Expectativa alterada: com fontes e referências inválidas juntas, o estado passou de "A resposta cita N acórdãos." para a contagem das duas, como pede o AC 13. O resumo se chama "O que foi enviado", porque "Pergunta enviada" repetiria o rótulo do campo |
| T16 | 136 | 136 | 136 | 0 | 0 | `navegacao.spec.ts`: volta pelo menu e pelo histórico com `/filtros` e `/modelos` atrasados, recarga, transferência única (armazenamento, cookies, `history.state`, endereço e console sem o texto), saída durante busca, lexical e pergunta, e opção que saiu da lista. O layout continua no servidor, e as rotas, estáticas |
| T17 | 148 | 148 | 148 | 0 | 0 | `estreita.spec.ts`: campo, envio, modo, modelo e aviso inteiros em 390 × 844, filtros recolhidos com o resumo dos ativos, 422 imediato em ano recolhido a 375 × 500 com correção pelo teclado, comparação e resposta com referências mistas em 375 e 1280 px. O gate achou no WebKit uma corrida da T16 (8 falhas em 25 repetições): a resposta que chegava logo depois da saída da página ainda entrava na busca guardada. O cancelamento passou para `useLayoutEffect`, e 75 repetições nos três navegadores passaram. Compose: ver a tabela abaixo |

<!-- fim da tabela por tarefa -->

### Verificação no Compose

Suíte com `E2E_URL=http://localhost:3000`, no contêiner `web` saudável. As duas rotas e todos os CSS e JavaScript delas responderam 200, e o JavaScript servido traz `http://localhost:8000`, a origem que `web/e2e/api.ts` intercepta. Toda requisição sem interceptação reprova o teste: nenhum provedor real foi chamado.

| Tarefa | Chromium | Firefox | WebKit | Falhas | Comando de subida |
| --- | ---: | ---: | ---: | ---: | --- |
| T12 | 97 | 97 | 97 | 0 | `docker compose --profile ui up -d --build --no-deps web` (sem a API, que a suíte simula) |
| T17 | 148 | 148 | 148 | 0 | `docker compose --profile ui up -d --build web`, com banco, API e interface saudáveis. Fora da suíte, um navegador abriu as duas rotas contra a API real do contêiner, com o banco vazio: os avisos trouxeram o `dados ainda não ingeridos` dela, também ao buscar |

### Aceite manual do primeiro minuto

**Pendente.** Depende de uma pessoa, e nenhuma sessão foi feita. O teste “primeiro minuto” de `comparacao.spec.ts` cobre só o percurso automatizado, e não prova que alguém entende a diferença entre as listas em 60 s. Roteiro: “Aceite manual da revisão”, em [design.md](design.md). Registrar aqui duração, dispositivo, êxito, dificuldades e a origem simulada dos dados.
