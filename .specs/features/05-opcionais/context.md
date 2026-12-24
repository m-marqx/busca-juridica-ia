# 05 — Opcionais — Context

**Gathered:** 2026-12-20
**Spec:** `.specs/features/05-opcionais/spec.md`
**Status:** Entrega original verificada. Migração da interface planejada em 2026-12-23.

---

## Feature Boundary

A feature inclui filtros por área, tema e ano, reranqueamento dos 50 primeiros resultados com um cross-encoder e uma interface Next.js. A revisão do RF16 abrange a apresentação e o comportamento no navegador. Mantém o contrato HTTP e os métodos de recuperação.

---

## Implementation Decisions

### Itens opcionais do PRD

- O usuário pediu os três nas specs: reranqueamento e filtros (RF15, RF17) e interface Next.js (RF16).
- A ordem do PRD continua valendo: estes itens só começam depois dos obrigatórios.

### Interface web (RF16, AD-017)

- O usuário escolheu shadcn/ui para o front Next.js que já existe em `web/`. A migração abrange **Busca** (`/`) e **Pergunta** (`/perguntar`).
- As tarefas T6–T9 registram a entrega original. A migração começa em T10 e mantém a integração com FastAPI, o perfil `ui` do Compose e o Swagger UI em `/docs` para documentação técnica.
- T10–T12 continuam sendo a migração. T13–T17 completam a revisão da interface no mesmo RF16. Esta etapa entrega as especificações. A implementação está pendente.

### Demonstração para o avaliador técnico (AD-018)

- **Decisões do usuário.** O avaliador do portfólio, especialmente um tech lead ou gestor de dados, vem primeiro. O auditor é a referência de utilidade. No primeiro minuto, comparar Densa e Lexical com a mesma consulta e entender a escolha de bge-m3. Incluir as cinco prioridades da crítica, inclusive navegação e celular.
- **Evidência anterior à migração.** Na crítica de 23/12/2026 (25/40), trocar o modo sem reenviar deixava a lista anterior sem identificar sua origem. Uma resposta com referências válidas e inválidas só informava as válidas. Voltar à Busca perdia os resultados. Em 390 × 844, os botões começavam em y=1053 e y=934. A API estava indisponível. Os casos de sucesso usaram dados simulados e passaram 16 testes selecionados no Chromium. A nota avalia usabilidade, sem medir qualidade de recuperação.
- **Escolhas propostas.** Partir da busca densa já executada e pedir só a lexical por ação explícita. Manter uma comparação por aba em memória. Mostrar uma explicação curta com acesso aos [resultados publicados](../../../README.md#resultados). O exemplo vem da demonstração sintética do README e não promete os mesmos acórdãos na base real.
- **Limites.** A seleção de modo da Busca não configura o RAG. Copiar texto para Pergunta não autoriza envio externo. Manter o aviso de privacidade e exigir o envio pelo próprio usuário.

### Diagnóstico do front-end

Revisão de 2026-12-23 sobre `a2580ba`, antes da migração.

| Área | Evidência no projeto | Impacto na migração |
| --- | --- | --- |
| Aplicação | [package.json](../../../web/package.json) fixa Next.js 16.5.3, React e React DOM 19.3.1 e TypeScript 6.0.3. O App Router gera [Busca](../../../web/app/page.tsx) e [Pergunta](../../../web/app/perguntar/page.tsx) como páginas estáticas com interação no navegador. | Manter o layout comum, o alias `@/*` e o build standalone com Turbopack. |
| Interface | [Sete componentes próprios](../../../web/components/) e [CSS global](../../../web/app/globals.css) definem navegação, formulários, avisos, resultados e citações. Em `web/`, `npx shadcn@latest info --json` retornou configuração e versão do Tailwind nulas e lista de componentes vazia. | Instalar o kit na aplicação existente. Conservar a paleta azul e rosa e eliminar conflitos com regras globais por etapa. |
| Integração | [Cliente HTTP](../../../web/lib/api.ts) e [filtros](../../../web/lib/filtros.ts) compartilham o contrato com FastAPI. O navegador recebe a URL da API durante o build. | Comparar parâmetros e corpos das requisições. Manter foco após 422, reenvio durante a espera e links das citações. |

**Verificação antes da migração**

O ESLint local falhou ao carregar `hermes-parser/dist/index.js`. Para isolar a instalação incompleta, os testes abaixo usaram uma cópia temporária de `web/`, com o mesmo código e lockfile, sem reutilizar `node_modules` ou `.next`. Ambiente Windows com Node 22.11.0 e npm 10.9.0. O CI e o Dockerfile fixam Node 22.24.0.

| Comando na cópia de `web/` | Resultado |
| --- | --- |
| `npm ci`, `npm run lint` e `npm run build` | Passaram. O build gerou `/` e `/perguntar` estáticas. |
| `npx playwright test --workers=4` | 261 de 264 passaram. Chromium e Firefox passaram em 88 de 88 cada. No WebKit, três casos de formato desconhecido em `e2e/busca.spec.ts` foram interrompidos pelo fechamento da página, contexto ou navegador. |
| `npx playwright test --project=webkit --workers=2` | 88 de 88 passaram, incluindo os três casos anteriores. A causa do fechamento na primeira execução permanece indeterminada. |

A [suíte Playwright](../../../web/e2e/) usa o servidor standalone e uma API simulada. A verificação cobriu a interface atual, sem testar o Compose, a API real ou a futura versão com shadcn/ui.

### Agent's Discretion

- Integrar Tailwind CSS ao tema atual e compor os componentes locais com shadcn/ui. Preservar a navegação, os textos em português e os testes de teclado, contraste e telas estreitas.
- Cross-encoder leve como padrão.
- Alinhamento de 2026-12-22 ao AD-011 e ao AD-013: a busca padrão é a densa com bge-m3. `rerank=true` sem `modo=hibrida` explícito responde 422, e a interface começa com o rerank desabilitado. A comparação de rerank continua no e5-base, como o RF15 pede.
- Revisão de 2026-12-21: consultas densas com filtros usam busca exata sobre os documentos elegíveis antes do corte em k; HNSW permanece no caminho sem filtros. Isso elimina resultados vazios causados por filtrar um top-N global (AD-008).
- A lista filtrada define os índices de citação e os destinos de cada link. O reranqueamento atua sobre os primeiros 50 candidatos da fusão antes do corte em k, somente no modo híbrido. A comparação de latência por grupo fica separada da medição global.

### Declined / Undiscussed Gray Areas → Assumptions

- A escolha de shadcn/ui está confirmada. A tabela de premissas da spec identifica as escolhas técnicas sobre tema, Drizzle, rerank e filtros.

---

## Specific References

- A consulta HNSW sem filtros permanece no design da feature 01. Para filtros, o design desta feature usa distância exata sobre todos os elegíveis e agregação por documento antes de LIMIT.

---

## Deferred Ideas

- Página de detalhe do acórdão com link para a pesquisa oficial do TCU.
- Rerank na GPU.
