# RF16 — migração e experiência do avaliador (T10–T17) — Validation

**Spec**: [spec.md](spec.md), RF16 AC 1–15. A validação da entrega original continua em [validation.md](validation.md).
**Ambiente**: Windows 11, Node 22.11.0, API simulada por `page.route`, servidor standalone na porta 3100.

## Registro do autor por tarefa

Contagem de testes aprovados por navegador, com o gate UI completo (`npm run lint`, `npm run build`, `npx playwright test`).

| Tarefa | Chromium | Firefox | WebKit | Falhas | Repetições | Evidências |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| T10 | 90 | 90 | 90 | 0 | 0 | CLI: base `base` (Base UI), estilo `base-nova`, componente `button`. Em uma cópia sem `node_modules`, `npm ci` e `npm run build` passaram, `/` e `/perguntar` saíram estáticas, e o servidor standalone serviu os CSS e JavaScript das duas com 200. Um só CSS emitido, sem `@import`, `@apply` ou `@theme` por resolver e sem configuração de PostCSS |
| T11 | 95 | 95 | 95 | 0 | 0 | Uma repetição do gate durante o ajuste: no WebKit, a rolagem até o campo cortava uma fração de pixel do rótulo, e o campo ganhou margem de rolagem. O foco (3 px, azul ou branco na navegação) é conferido em todo Tab dos testes, inclusive nos seletores e no `Checkbox`, que é um `button` nativo com o `id`; o input auxiliar oculto só leva o valor. Falhas de `/filtros` e `/modelos`, lista de modelos vazia e 422 em seletor e ano a 375 × 500: `busca.spec.ts` e `perguntar.spec.ts` |
