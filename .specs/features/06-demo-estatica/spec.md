# 06 — Demonstração estática — Specification

**Status**: Verificada em 2026-12-24
**Origem**: pedido do usuário em 2026-12-24
**Depends on**: 04-api-entrega, 05-opcionais (RF16)
**Scope**: Large

## Problem Statement

Quem avalia o portfólio hoje precisa do Docker, dos pesos do bge-m3 e de horas de embeddings para ver uma busca com dados reais. O GIF do README usa acórdãos fictícios. Falta uma página pública, sem backend, que mostre em dois minutos o que o projeto mediu.

## Goals

- [x] Um avaliador técnico abre um endereço e entende a comparação sem digitar nada.
- [x] Todo número mostrado vem de um arquivo conferido contra `results/`.
- [x] O modo ao vivo (Compose e API) continua igual.

## Out of Scope

| Item | Motivo |
| ---- | ------ |
| Busca por texto livre na demonstração | Exige o modelo e o banco; o aviso aponta para a instalação local |
| Filtros, híbrida, rerank, lexical do PostgreSQL e outros modelos na demonstração | Fora do pedido |
| Respostas do modelo reserva | O pedido é só a execução publicada do principal |
| Criar conta, projeto ou deploy na Vercel | O usuário faz na conta dele |
| Mudar buscas, corpus ou referências em `results/` | Restrição do pedido |

## Assumptions & Open Questions

| Decisão | Escolha | Motivo | Confirmada? |
| ------- | ------- | ------ | ----------- |
| Excerto no JSON | As primeiras 300 palavras (`fatiamento.PALAVRAS_EXCERTO`), com marca de corte | É o que o LLM recebeu; o excerto inteiro mais que dobra o arquivo | n (AD-020) |
| Escala do nDCG@10 por consulta | × 100, uma casa, como em `metricas.csv` | A pessoa compara com a tabela da mesma página | n |
| Consulta típica | Mediana da diferença, e não o extremo | Os extremos podem ser buscas que o HNSW perdeu (AD-015), e não o caso comum | n (AD-021) |
| Modelo principal do RAG | `nvidia/nemotron-3.5-super-vl:free`, pela decisão AD-014 | `rag_metricas.csv` não marca qual é o principal | n |
| Documentos da resposta | Os guardados na execução publicada, sem buscar de novo | O índice foi reconstruído: os cinco podem não ser os cinco primeiros da densa da demonstração | n |
| Linhas novas de "Por que bge-m3?" | Só na demonstração | O pedido as lista no modo de demonstração, e o modo ao vivo não muda | n |

**Open questions:** nenhuma.

## User Stories

### P1: Exportar os dados (DEMO-01)

**User Story**: Como autor, quero um arquivo com os resultados reais, conferido, para publicar a demonstração sem backend.

1. QUANDO `python -m projeto_b exportar-demo` roda com o bge-m3 carregado ENTÃO grava `data/resultados/juristcu.json` com as 150 consultas e, em cada uma, até 10 resultados da densa com bge-m3 e do BM25 de referência, obtidos pelas mesmas funções do `avaliar` (AD-004).
2. Cada resultado DEVE ter `documento_id`, `posicao` (de 1 em diante, na ordem da busca), `score` (4 casas) e `nota`: inteiro de 0 a 3, ou `null` se o gabarito não julga o par. Nota 0 e ausência de nota são casos diferentes.
3. Cada consulta DEVE trazer `gabarito`, com todas as notas dela, e `ndcg10` da densa e do BM25, × 100 com uma casa.
4. Cada acórdão citado em resultados ou respostas DEVE aparecer uma única vez em `documentos`, por id, com `numacordao`, `anoacordao`, `colegiado`, `area`, `tema`, `enunciado`, `excerto` (até 300 palavras) e `excerto_cortado`. Nenhum outro acórdão entra.
5. O arquivo DEVE ter as 60 respostas (50 do G3 e 10 fora do domínio) da execução do modelo principal que está em `results/rag_metricas.csv`, com as citações por `n` e `documento_id`. O comando NÃO chama o LLM nem exige a chave dele.
6. QUANDO falta uma das 60 respostas, há um documento diferente do corpus, uma citação que não corresponde ao documento `n`, ou uma pergunta do G3 diferente da consulta, ENTÃO sai com código 1, diz o motivo e não troca o arquivo anterior.
7. ANTES de publicar o arquivo, o comando DEVE reler o JSON gravado, recalcular só com ele o nDCG@10 por grupo da densa e do BM25 e comparar com `results/metricas.csv`, com o limite do AD-015 (4 na densa, 0,5 no BM25), e imprimir as seis linhas com valor, referência e diferença. Fora do limite: código 1, e o arquivo anterior fica.
8. Pela mesma leitura, as métricas das respostas (`n_g3`, `precisao_citacoes`, `pct_citacoes_nao_julgadas`, `pct_sem_citacao`, `pct_recusa_g3`, `recusas_fora_dominio`) DEVEM ser iguais às de `results/rag_metricas.csv`; diferentes, código 1.
9. `metadados` DEVE ter a data, o commit (com `-dirty` se há mudança não commitada em arquivo rastreado), o modelo e a revisão dele, a revisão do dataset, `execucao_id`, o modelo do LLM e a atribuição CC BY 4.0 do JurisTCU, com as mudanças feitas no texto.
10. O comando imprime o tamanho do arquivo em bytes e o caminho de publicação.
11. As consultas sugeridas DEVEM sair da regra: a diferença é o `ndcg10` da densa menos o do BM25, com as casas do arquivo. Em cada grupo, na ordem G1, G2 e G3, entram uma vitória da densa (diferença > 0) e depois uma derrota (< 0). Cada uma é a mediana: entre as `n` vitórias ou derrotas do grupo, em ordem crescente de diferença e depois de id numérico, a de índice `(n − 1) // 2`, a partir de 0. São 6. Um grupo sem vitória ou sem derrota é erro, código 1.
12. As perguntas sugeridas são as duas sugeridas do G3 e a primeira pergunta fora do domínio que terminou em recusa. Se nenhuma terminou, é erro, código 1.

### P1: Publicar o arquivo no git (DEMO-02)

1. A cópia publicada fica em `web/demo/juristcu.json`. `scripts/checar_artefatos.py`, com ou sem `--corpus`, DEVE aceitar o texto do corpus só nesse caminho exato; o mesmo conteúdo em outro caminho continua barrado.
2. Nesse caminho, as outras regras valem: chave de API é barrada, e um JSON sem a licença `CC BY 4.0` em `metadados.atribuicao` também.

### P1: Modo de demonstração (DEMO-03)

1. QUANDO o build roda com `NEXT_PUBLIC_MODO=demo` ENTÃO gera um site estático em `web/out/`, que funciona num servidor de arquivos, sem Node nem API. Sem a variável, o build DEVE continuar `standalone`, com as mesmas rotas e o mesmo menu de hoje.
2. Em toda página, um aviso visível DEVE dizer: "Resultados pré-calculados do JurisTCU. Para buscar qualquer texto, rode o projeto localmente." com link para a seção "Como rodar" do README; e o rodapé DEVE trazer a atribuição ao JurisTCU com link para a licença CC BY 4.0, a data e o commit da exportação.
3. Nenhuma página DEVE pedir nada fora da própria origem, nem usar outro método que não GET.

### P1: Comparar uma consulta (DEMO-04)

1. A página inicial DEVE mostrar as 6 consultas sugeridas como links, com grupo, texto, nDCG@10 dos dois métodos e quem vence, além da regra que as escolheu e da contagem de vitórias, empates e derrotas da densa nas 150.
2. No lugar do campo livre, uma lista com as 150 consultas agrupadas por G1, G2 e G3 (50 em cada) e um botão que abre a escolhida. Não há campo de texto.
3. A página de uma consulta DEVE mostrar a Densa com bge-m3 e o BM25 de referência com o nDCG@10 daquela consulta em cada coluna, e os cartões na ordem da busca.
4. Cada cartão DEVE mostrar "Nota no gabarito": "0 de 3" a "3 de 3", ou "Não julgado"; e número, ano, colegiado, área, tema, enunciado, score e excerto, com a indicação de que o excerto foi cortado, quando foi.
5. Em tela estreita, uma lista por vez. Os dois nDCG@10 ficam juntos, acima da lista, com qualquer uma das duas aberta.
6. "Por que bge-m3?" DEVE ter também as linhas "BM25 de referência" (28,2 / 56,1 / 53,0) e "OpenAI.large (artigo)" (47,3 / 61,8 / 60,8), e dizer que o OpenAI.large fica acima do bge-m3 no G1 e no G2.

### P1: Ler uma resposta (DEMO-05)

1. A página de perguntas DEVE sugerir as 3 perguntas da exportação, uma delas fora do domínio, e listar as 60 em dois grupos: "Perguntas do G3" (50) e "Fora do domínio" (10).
2. Uma resposta DEVE mostrar as citações `[n]` como links que levam o foco ao cartão do acórdão `n`, com a nota do gabarito para aquela pergunta.
3. Uma pergunta fora do domínio DEVE mostrar a frase de recusa e nenhum cartão.
4. A página DEVE dizer que o texto foi gerado por um LLM, com o nome do modelo, e que os documentos são os da execução publicada.

### P2: Deploy e documentação (DEMO-06)

1. `web/vercel.json` DEVE definir o build da demonstração, sem variável a configurar na conta.
2. O README DEVE ter a seção da demonstração: os passos na Vercel, como regenerar o JSON e o que a demonstração não faz.
3. O CI DEVE construir a demonstração e rodar os testes dela nos três navegadores, além dos testes atuais.

## Edge Cases

- Consulta com menos de 10 resultados: a lista sai com os que existem.
- Endereço de uma consulta que não existe: página "não encontrada" estática, com link para o início.
- Área, tema, colegiado, número ou ano nulos: o cartão diz que não foi informado, como hoje.
- Largura de 320 px: sem rolagem horizontal.

## Implicit-requirement dimensions

| Dimensão | Resolução |
| -------- | --------- |
| Validação de entrada | N/A na interface: só há opções fixas. No comando: DEMO-01.6 |
| Falha parcial | DEMO-01.6 a 01.8: troca atômica, só depois de conferir |
| Idempotência | Rodar de novo troca o arquivo inteiro; só data e commit mudam com o mesmo banco |
| Autenticação e limites | N/A: site público, só leitura |
| Concorrência | N/A: um autor, um arquivo |
| Ciclo de vida dos dados | Regenerar é manual, documentado no README |
| Observabilidade | Saída do comando; data e commit no rodapé |
| Falha externa | N/A: nada externo em execução |
| Transições de estado | N/A |

## Requirement Traceability

| ID | Task | Status |
| -- | ---- | ------ |
| DEMO-01 | T1 | Verified |
| DEMO-02 | T2 | Verified |
| DEMO-03 | T3 | Verified |
| DEMO-04 | T4 | Verified |
| DEMO-05 | T5 | Verified |
| DEMO-06 | T6 | Verified |

## Success Criteria

- [x] nDCG@10 recalculado do JSON dentro do AD-015 nos seis pares.
- [x] Testes da demonstração e do modo ao vivo passam no Chromium, no Firefox e no WebKit.
