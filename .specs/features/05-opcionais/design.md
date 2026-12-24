# 05 — Opcionais — Design

**Spec**: `.specs/features/05-opcionais/spec.md`
**Context**: `.specs/features/05-opcionais/context.md`
**Status**: Design original aprovado. Migração para shadcn/ui e correções do RF16 planejadas (AD-017 e AD-018).

Decisões ativas respeitadas: AD-003, AD-004 (interface e filtros passam por `busca.*`), AD-005 (rerank sobre a saída do RRF), AD-007 (só agregados publicados), AD-008 item 8 (densa filtrada exata), AD-011 (padrão `densa` com bge-m3) e AD-013 (GPU só quando quem chama pede).

---

## Architecture Overview

```mermaid
graph LR
    WEB[web: Next.js + shadcn/ui<br/>perfil ui, :3000] -->|fetch NEXT_PUBLIC_API_URL| API[api FastAPI]
    API -->|/filtros, /modelos| DB[(db)]
    API -->|/buscar area tema ano rerank| B[busca.*]
    B -->|filtros antes da busca exata| DB
    B -->|só na híbrida, rerank=True| CE[rerank.CrossEncoder<br/>top 50]
    API -->|/perguntar + filtros| R[rag.responder]
```

---

## Code Reuse Analysis

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| `busca.lexical/densa/hibrida` | `busca.py` | Novo parâmetro `filtros: Filtros \| None` |
| `rag.responder` e `recuperar_documentos` | `rag.py` | Repassam filtros ao mesmo caminho de recuperação; documentos_preparados da avaliação devem respeitar a configuração declarada |
| `api` | `api.py` (feature 04) | Novos parâmetros e rotas `/filtros`, `/modelos` |
| `avaliacao.avaliar` | `avaliacao.py` | Modo `hibrida+rerank` em `avaliar --rerank`, mantendo `avaliar` compatível com a reprodução da 04 |
| Corte de 300 palavras do excerto | `rag.campos_do_prompt` | Mesmo corte no texto do rerank, numa função de `fatiamento.py`, que `rag` e `rerank` já podem importar sem ciclo |
| Identidade das revisões | `avaliacao._parametros` | Os parâmetros novos (`filtros`, `rerank`) ficam fora, como `dispositivo`: os ids gravados e as notas dependem disso |

---

## Components

### Filtros (busca)

- `Filtros(area: str | None, tema: str | None, ano_de: int | None, ano_ate: int | None)`
- Lexical: `AND (CAST(:area AS text) IS NULL OR d.area = :area) AND ...` no WHERE.
- Documento sem ano não satisfaz filtro de ano.
- Densa com qualquer filtro ativo: busca exata em todos os trechos elegíveis, sem top-N global. A agregação ocorre antes de LIMIT k. Sem `ORDER BY vetor <=> ... LIMIT`, o planner não tem como usar o HNSW:
  ```sql
  SELECT t.documento_id, max(1 - (e.vetor <=> :qv)) AS score
  FROM {tabela} e
  JOIN trecho t ON t.id = e.trecho_id
  JOIN documento d ON d.id = t.documento_id
  WHERE (CAST(:area AS text) IS NULL OR d.area = :area)
    AND (CAST(:tema AS text) IS NULL OR d.tema = :tema)
    AND (CAST(:ano_de AS int) IS NULL OR d.anoacordao >= :ano_de)
    AND (CAST(:ano_ate AS int) IS NULL OR d.anoacordao <= :ano_ate)
  GROUP BY t.documento_id
  ORDER BY score DESC, t.documento_id
  LIMIT :k;
  ```
  A versão anterior deste design punha os elegíveis numa CTE `MATERIALIZED`. As duas formas são exatas, mas a CTE copia os vetores: no corpus real, com bge-m3 e um filtro amplo, levou 998 ms contra 335 ms desta (uma execução de cada, em 2026-12-22).
  `{tabela}` vem de modelos.tabela(slug), nunca de interpolação de entrada arbitrária. Sem filtros, mantém a consulta HNSW da feature 01. Com filtros, n_trechos/ef_search não limitam candidatos; não existe alternativa que filtre depois de um top-N global. A híbrida funde lexical filtrada e densa filtrada pelo RRF usual. Conferir o plano exato e medir filtros seletivos/amplos na T1/T5.

### rerank

- **Location**: `src/projeto_b/rerank.py`
- **Interfaces**: `reordenar(consulta: str, docs: Sequence, k: int) -> list[tuple[str, float]]`, pares (documento_id, score) como os de `busca.rrf`. Cada item de `docs` tem `.id`, `.enunciado` e `.excerto`. `RerankIndisponivel` se o modelo não carregar
- **Dependências**: não importa `busca` nem `rag`, porque `busca` importa `rerank` e `rag` importa `busca`
- **Notas**: `sentence_transformers.CrossEncoder(RERANK_MODEL)` na CPU, carregado sob demanda e mantido em memória, com uma trava como a de `embeddings._trava_cpu`. `RERANK_MODEL` padrão `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, na revisão fixada na spec.
- Com rerank, solicitar listas lexical e densa com profundidade configurada de pelo menos 50, respeitando filtros. Selecionar até 50 documentos distintos após RRF, antes de qualquer corte pelo k final. O cross-encoder pontua cada par de consulta e texto (enunciado e até 300 palavras do excerto). Ordenar por score decrescente e documento_id crescente. Devolver até k, com score do cross-encoder. Lista vazia evita carregar o modelo. `busca.hibrida` monta os `Resultado`, como já faz com a saída do RRF.

### Avaliação do reranqueamento

- `avaliar` preserva a grade base sem carregar o cross-encoder. `avaliar --rerank` acrescenta o modo `hibrida+rerank` para e5-base à mesma rodada. Aquecer cada modo com dez consultas descartadas e medir a mesma sequência de 150 consultas em CPU, sem filtros. Manter o protocolo de tempo interno da 02, incluindo a codificação e o rerank quando ativo.
- Gravar em `data/resultados/` a grade estendida de métricas (21 ou 27 linhas para dois ou três modelos), a latência global por modo e modelo e `latencia_por_grupo.csv` com `modo, modelo, grupo, n, p50_ms, p95_ms`. Agrupar as mesmas medições individuais. Exigir as seis combinações híbrida com e sem rerank × G1, G2, G3, cada uma com n=50 no conjunto completo.
- Em `comparacao.md`, juntar pela mesma chave de modelo e grupo e pelos mesmos IDs de consulta. Calcular nDCG@10 com rerank menos o original e p95 com rerank menos o original. Não calcular a média de percentis nem o percentil das diferenças. Se faltar um par, falhar sem publicar deltas incompletos. Se o e5-base não estiver na rodada (`--modelos`) ou no banco, `--rerank` falha antes de medir. Publicar apenas agregados revisados.
- **Filtros**: `scripts/medir_filtros.py` mede `busca.densa` com bge-m3 na CPU, com o filtro seletivo e o amplo da spec, pelo mesmo protocolo (dez consultas de aquecimento, 150 medidas). Grava `data/resultados/latencia_filtros.csv` com `filtro, modo, modelo, n, p50_ms, p95_ms`.

### api (modificado)

- `/buscar` e `/perguntar` aceitam area, tema, ano_de e ano_ate. Intervalo invertido → 422. Em `/buscar`, `rerank=true` exige `modo=hibrida` explícito; com densa, lexical ou modo omitido, 422 antes da recuperação. Manter o padrão false e retornar o indicador efetivo junto de `modo`. Os textos dos erros estão na tabela de premissas da spec. No RAG preservar a ordem dos documentos recuperados para o parser da 03.
- `GET /filtros` → `{areas, temas, ano_min, ano_max}` por DISTINCT nos dados atuais, sem cache no startup.
- `GET /modelos` → `[{slug, exige_chave: bool, disponivel: bool}]`. Combinar a existência da tabela com registro ativo, identidade e credenciais compatíveis. Uma linha inativa preserva a origem sem habilitar o modelo. Ambas as rotas retornam 503 "dados ainda não ingeridos" se o corpus ou esquema não existir.

### web

- **Aplicação existente.** `web/` usa Next.js App Router e TypeScript. `app/layout.tsx` importa `app/globals.css` e compartilha `Navegacao` entre **Busca** e **Pergunta**. As duas rotas usam `lib/api.ts` e `lib/filtros.ts` no navegador.
- **Páginas**: `app/page.tsx` (busca com seletores e filtros; começa em densa com bge-m3 e rerank desabilitado), `app/perguntar/page.tsx` (pergunta, resposta, cartões citados com âncoras `#doc-<n>`)
- **Citações.** `Resposta` identifica grupos e marcadores adjacentes pela mesma gramática da 03. Usar apenas o mapeamento recebido em `citacoes` que corresponda ao documento da posição original. Cada ocorrência válida aponta para `#doc-<n>` com um único cartão por fonte. Manter texto, separadores e referências inválidas sem criar links inexistentes. A recusa aparece como aviso.
- **Formulários.** Compartilhar filtros e normalização de erros entre as páginas. Para `detail` string, exibir o texto. Para lista, extrair `msg` de cada item e usar `loc` para associar o campo, exibindo erros gerais em região de alerta. Se faltar mensagem legível, usar aviso genérico. Nunca renderizar objetos diretamente. Limpar o rerank ao mudar para lexical ou densa.
- **Testes**: `web/e2e/*.spec.ts` (Playwright) com `page.route` interceptando a API, com respostas no formato real e textos fictícios
- **Infra**: `web/Dockerfile` standalone, perfil `ui` no Compose. Passar `NEXT_PUBLIC_API_URL` como argumento de build antes de compilar o cliente. Usar uma URL acessível pelo navegador e reconstruir a imagem se ela mudar.

#### Migração em `web/` (AD-017)

**Configuração proposta para T10.** Executar os comandos npm dentro de `web/`. O build atual usa Turbopack. Conforme o [guia de CSS do Next.js](https://nextjs.org/docs/app/getting-started/css) e o guia instalado em `node_modules/next/dist/docs/app/getting-started/css.md`, integrar Tailwind CSS 4 via `@tailwindcss/turbopack` em `turbopack.rules["*.css"].loaders` de `next.config.ts`. Conservar `output: "standalone"` e a importação única de `app/globals.css` pelo layout. Evitar processar o mesmo CSS novamente via PostCSS.

Seguir o [guia do shadcn/ui para um projeto existente](https://ui.shadcn.com/docs/installation/next#existing-project). Depois de preparar o Tailwind, rodar `npx shadcn@latest init` em `web/` e revisar as mudanças antes de adicionar os componentes de cada tarefa. Manter TypeScript, RSC e o alias `@/*`. Versionar `components.json`, `lib/utils.ts` com `cn`, os arquivos usados em `components/ui/` e o par `package.json` e `package-lock.json` de `web/`. Manter a lógica de consulta nos componentes de domínio e em `lib/`.

**Tema.** Em `app/globals.css`, importar Tailwind e expor as [variáveis semânticas](https://ui.shadcn.com/docs/theming) via `@theme inline`. Usar `--fundo` para o fundo, `--papel` para os cartões, `--tinta` para texto, `--acao` para ação primária e foco em superfícies claras, `--cartolina` para destaque e `--erro` para erros. Manter o contorno claro na navegação escura. Mover estilos básicos para `@layer base` e retirar as regras globais de `button`, `label` e `select` ao migrar cada controle. Conservar a grade responsiva, a rolagem e o destaque de citações.

| Ponto de integração em `web/` | Componentes do shadcn/ui | Comportamento a preservar |
| --- | --- | --- |
| `app/page.tsx` e `app/perguntar/page.tsx` | `Button` de envio, `Input` de busca e `Textarea` de pergunta | Manter `type="search"`, o aviso sobre o provedor externo e o cancelamento do pedido anterior com `AbortController` |
| `components/Campo.tsx` | [`Field`, `FieldLabel`, `FieldDescription` e `FieldError`](https://ui.shadcn.com/docs/components/field) | Preservar `id`, `name`, `htmlFor` e `aria-describedby`. Aplicar `data-invalid` ao grupo e `aria-invalid` apenas ao controle com erro para manter o foco correto |
| `components/CamposFiltros.tsx` e seletores da busca | `FieldSet`, `FieldLegend`, `FieldGroup`, `Input` e [`NativeSelect` com `NativeSelectOption`](https://ui.shadcn.com/docs/components/native-select) | Manter `FormData`, `value` explícito nas opções e a omissão dos filtros vazios. Usar texto com `inputMode="numeric"` nos anos. No POST, converter apenas inteiros exatos e seguros |
| Rerank em `app/page.tsx` | [`Checkbox`](https://ui.shadcn.com/docs/components/checkbox) com estado controlado | Associar o rótulo ao controle visível. A barra de espaço alterna a seleção na híbrida. Só incluir `rerank=true` se marcado e habilitado. Conferir o valor de `FormData` ao trocar de modo |
| `components/Cartao.tsx` | `Card`, `CardHeader`, `CardTitle` e `CardContent` | Reutilizar o cartão em `ListaResultados` e `Resposta`. Manter a lista ordenada, o título, o excerto expansível e o destino de foco `li#doc-<n>` nas citações |
| `components/Avisos.tsx` | [`Alert` e `AlertDescription`](https://ui.shadcn.com/docs/components/alert) | Manter a região de alerta montada e evitar anúncios duplicados. Preservar o `role="status"` das páginas para espera, contagem, recusa e resposta sem fonte |

**Cuidados com o DOM e os testes**

- Registrar a base de componentes selecionada no [CLI](https://ui.shadcn.com/docs/cli). Consultar `npx shadcn@latest docs <componente>` para a base instalada. Revisar dependências e lockfile em cada adição. Em `Field`, refletir `data-invalid` e `data-disabled` no campo individual e usar `disabled` no controle desabilitado. Conferir no DOM o foco do controle visível, não o de um input auxiliar.

- As páginas consultam `[aria-invalid]` para mover o foco e decidir se devem rolar até o resultado. Omitir o atributo em campos válidos, pois até `aria-invalid="false"` satisfaz o seletor. A dica deve preceder o erro em `aria-describedby`.
- Em `web/e2e/`, localizar erros pelos IDs associados ao controle. O pai imediato de um seletor pode mudar com `NativeSelect`. Contar os controles acessíveis e verificar seus rótulos visíveis, pois `Checkbox` pode gerar um input auxiliar oculto. Conservar os testes de foco, contraste e teclado quando o HTML mudar.
- Manter o cartão dentro de `ol > li`, com `h3`, `dl` e, quando houver excerto, `details/summary`. Nos cartões citados manter `id` e `tabIndex={-1}` no `li`. Exibir a resposta como texto, inclusive se contiver HTML.
- Usar uma região de alerta persistente por grupo de avisos, sem aninhar dois `role="alert"`. Conservar a área de estado separada. O simulador em `web/e2e/api.ts` distingue a API em `localhost:8000` da página Next.js com o mesmo caminho `/perguntar`.
- T12 coordena os erros de `obterFiltros` e `obterModelos` no nível do formulário. Agrupar pela causa antes de adicionar o nome do recurso. Oferecer `Button type="button"` para repetir só os GETs pendentes. Preservar opções válidas, distinguir lista vazia de falha e ignorar retorno antigo. Delimitar testes de avisos gerais a `Avisos`, sem contar `FieldError`.

#### Execuções e comparação (AD-018)

**T13 · Separar rascunho e execução.** Em `web/lib/execucao.ts`, montar os parâmetros efetivos com o mesmo serializador usado no envio. Capturar uma cópia antes do primeiro `await`, junto do identificador do pedido. Guardar filtros no cliente, pois a resposta de busca não os devolve. Em `lib/api.ts`, validar os novos campos consumidos antes de usá-los. Para uma resposta incompatível, reutilizar o aviso de resposta inesperada.

| Estado no cliente | Conteúdo | Fonte |
| --- | --- | --- |
| Rascunho | Valores editáveis, inclusive texto original dos anos | Formulário de cada rota |
| Busca concluída | Parâmetros enviados e `RespostaBusca` | Consulta, modo, modelo, rerank, k, tempo e lista confirmados pela API |
| Comparação | Identificador da busca base e estado da lexical (pendente, concluída ou falha) | Segundo GET, sem alterar o formulário |
| Pergunta concluída | Parâmetros enviados e `RespostaPergunta` | Pergunta, modelo gerador, documentos e contagens da API |

Em `ResumoExecucao`, comparar o rascunho serializado ao pedido enviado. Ignorar controles desabilitados e preservar espaços de área e tema. Marcar “Alterações ainda não aplicadas” enquanto divergirem, inclusive se a edição ocorreu durante a espera. Nunca obter o rótulo do resultado do seletor atual. Distinguir “Tempo da busca” de tempo de rede ou geração. O servidor mede o intervalo em [api.py](../../../src/projeto_b/api.py) antes de carregar os metadados dos acórdãos.

| Execução | Explicação do score junto à lista |
| --- | --- |
| Densa | Similaridade de cosseno do melhor trecho recuperado por documento ([SQL](../../../sql/busca_densa.sql)) |
| Lexical | Relevância textual calculada por `ts_rank_cd` ([SQL](../../../sql/busca_lexical.sql)) |
| Híbrida | Fusão das posições nas duas listas por RRF ([busca.py](../../../src/projeto_b/busca.py)) |
| Híbrida com rerank | Pontuação do cross-encoder, que substitui a da fusão e pode ser negativa |

**T14 · Percurso inicial.** Oferecer “Usar exemplo” junto à consulta com “obra com imprevisto no solo” do [README](../../../README.md#demonstração). Usar botões sem submit para preencher, comparar, repetir e fechar. A busca manual mantém os três modos. A comparação guiada fica junto ao resumo de Densa com bge-m3, inclusive quando a lista está vazia. Se houver edições pendentes, orientar a aplicar ou desfazer as alterações antes de iniciar outra comparação.

1. Reusar a resposta densa. Derivar a lexical do pedido concluído com os mesmos `q`, filtros e `k` efetivo, `modo=lexical`, sem `modelo` nem `rerank`. Usar `buscar` existente. Conferir modo, consulta e limite recebidos. Manter a comparação vinculada ao pedido base, mesmo entre consultas iguais com filtros diferentes.
2. Renderizar duas seções nomeadas com `ListaResultados` e `Cartao`. Em tela larga, alinhar os dois primeiros resultados. Em tela estreita, mostrar os dois resumos e permitir alternar a lista com botões de estado acessíveis. Conservar posição e número/ano. Um mesmo documento pode aparecer em posições diferentes. Não deduplicar entre métodos nem calcular diferença entre scores.
3. Usar cancelamento e verificação de identidade do pedido. Uma nova busca invalida a comparação anterior. Fechar cancela só a lexical e mantém a densa. Durante a comparação, impedir duplicação do GET lexical. Erro, espera e zero resultados ficam associados ao método correspondente. Não publicar erro de pedido cancelado.
4. Em “Por que bge-m3?”, explicar que, entre os métodos medidos no projeto, a densa com bge-m3 obteve o maior nDCG@10 nos três grupos e teve latência menor que a híbrida com o mesmo modelo. Identificar JurisTCU, nDCG@10 × 100 (maior é melhor), G1 log de busca, G2 expressões extraídas de perguntas geradas e G3 perguntas geradas, 50 consultas por grupo. Se exibir valores, conferir Densa 43,3 / 60,1 / 63,7 e Lexical 8,4 / 15,1 / 11,7 no [README](../../../README.md#resultados). Informar a limitação do gabarito incompleto. Usar [link público para os resultados](https://github.com/m-marqx/projeto-b-juristcu#resultados), sem depender de arquivo local servido pelo Next ou enviar dados da consulta. Manter a explicação disponível offline com a página aberta.

**T15 · Resposta citada.** Reusar a captura de execução com o corpo do POST. Exibir `modelo_llm` recebido quando presente, inclusive se houve troca de provedor ou modelo. O RAG recupera até cinco documentos com Densa e bge-m3 independentemente da Busca. Reusar `documentosCitados` para o total de fontes distintas e `citacoes_invalidas` para as ocorrências inválidas. Validar o contador inteiro não negativo e o modelo anulável. Preservar esta ordem de apresentação em uma única região de estado.

| Condição | Estado e conteúdo |
| --- | --- |
| Recusa | Aviso com orientação, sem lista nem resposta duplicada |
| Nenhum documento citado | Ressalva de resposta sem fonte, texto literal sem links inválidos |
| Fontes e referências inválidas | Exemplo “1 acórdão citado · 1 referência sem correspondência”. Descrever que o usuário precisa conferir o trecho. Somente números confirmados recebem link |
| Somente válidas | Contagem de fontes distintas e cartões atuais, mantendo numeração original |

**T16 · Navegação.** Em `app/layout.tsx`, envolver as rotas com um provedor cliente de escopo restrito à aba. Manter o layout servidor e a saída estática. Guardar somente rascunho da Busca, última execução concluída, comparação concluída e transferência explícita de uma pergunta. Cancelar requisições ao sair e ignorar respostas tardias. A troca interna restaura a busca sem refazer `/buscar`. Os metadados podem ser carregados novamente. Aguardar opções antes de restaurar seletores. Se uma opção deixou de existir, avisar e distinguir o resultado anterior dos parâmetros disponíveis.

“Usar como pergunta” copia o texto e os filtros da execução identificada. Consumir a transferência uma vez, focar a pergunta e manter o aviso antes de “Perguntar”. Nenhum envio implícito ao montar, voltar ou tentar reconectar. Não gravar consultas em URL de navegação, cookies, armazenamento persistente nem logs do cliente. O GET da API mantém o contrato de query string.

**T17 · Hierarquia em telas estreitas.** Na Busca, priorizar campo, exemplo, modo/modelo e envio. Na Pergunta, manter o aviso junto ao campo. Em ambas, usar um controle de expansão com resumo dos filtros. Preferir `details/summary` mantendo controles montados e habilitados. Abrir antes do foco em um 422 e cancelar a rolagem agendada para o estado de espera. O teste de visibilidade inicial usa metadados mínimos determinísticos, sem erros, filtros ativos ou teclado aberto. Testar também textos longos sem corte.

**Aceite manual da revisão.** Reutilizar as interceptações locais do Playwright com duas listas diferentes e respostas imediatas. Abrir a Busca limpa em modo interativo, por exemplo com `npx playwright test --project=chromium --debug -g "primeiro minuto"` e pausa após carregar os metadados. Começar a contagem com a tela pronta e parar quando a pessoa identificar a diferença de ordem e justificar bge-m3. Não incluir compilação ou instruções no tempo. Registrar duração, dispositivo, êxito, dificuldades e origem simulada dos dados. Sem sessão humana, deixar o aceite pendente mesmo se a automação passar.

---

## Data Models

```typescript
type Resultado = {
  posicao: number; documento_id: string; numacordao: string | null;
  anoacordao: number | null; area: string | null; tema: string | null;
  subtema: string | null; enunciado: string; score: number;
};
type Filtros = { areas: string[]; temas: string[]; ano_min: number | null; ano_max: number | null };
type Modelo = { slug: string; exige_chave: boolean; disponivel: boolean };
```

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| -------------- | -------- | ----------- |
| Intervalo de anos invertido, ou rerank sem `modo=hibrida` explícito | 422 | Mensagem legível junto do campo ou em alerta |
| Cross-encoder não baixa | 503 "modelo de rerank indisponível" só com `rerank=true` | Busca sem rerank segue |
| API fora | `fetch` falha → aviso "API indisponível" | Página não quebra |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| ------- | -------- | ------ | ---------- |
| Rerank de 50 documentos em CPU pode passar de 500 ms | `rerank.reordenar` | p95 alto | Publicar o custo real para os 50 candidatos, preservando `rerank=false` por padrão |
| Busca exata com filtro amplo pode ser mais lenta | busca densa filtrada | Latência maior que a busca padrão aproximada | Medir filtros seletivos e amplos; preservar correção mesmo se a latência aumentar, sem pós-filtrar top-N global |
| Escopo opcional compete com prazo | feature inteira | Atraso dos obrigatórios | Só começa após verificação das features 01–04 |

---

## Tech Decisions

| Decision | Choice | Rationale |
| -------- | ------ | --------- |
| Apresentação (AD-017) | shadcn/ui nos componentes existentes | Compartilhar tema e controles entre as páginas e conservar a lógica de domínio atual |
| Sem Drizzle | Interface → API | Uma única implementação de busca (AD-004) |
| Perfil `ui` | Compose | Obrigatórios sobem sem Node |
| Rerank opcional por requisição | `rerank=false` padrão | Latência previsível |
| Densa filtrada exata | Filtrar todos os elegíveis, agregar por documento e só então cortar, sem CTE materializada | Garantir completude do top-k filtrado no corpus pequeno; caminho sem filtros continua HNSW |
