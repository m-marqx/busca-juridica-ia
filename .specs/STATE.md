# STATE

## Decisions

### AD-001
- **Decision**: A busca padrão roda 100% com modelos abertos e locais (multilingual-e5-base). Os modelos da Jina AI entram apenas como terceiro modelo de comparação (RF04), via `JINA_API_KEY` e `JINA_MODEL`, e substituem o Qwen3-Embedding-0.6B do PRD.
- **Reason**: Decisão do usuário na sessão de especificação (2026-12-20). Mantém o RNF03 do PRD ("nenhuma chave de API exigida para buscar") e acrescenta um modelo comercial de referência.
- **Trade-off**: O Qwen3-Embedding-0.6B sai da comparação. A busca com o modelo Jina depende de rede e do saldo de tokens da conta paga, então fica fora da meta de latência (RNF02).
- **Scope**: features 02-comparacao-modelos, 04-api-entrega
- **Date**: 2026-12-20
- **Status**: active
- **Ver também**: AD-011 muda o modelo e o modo padrão da busca

### AD-002
- **Decision**: A geração do RAG usa o SDK `openai` apontado para o OpenRouter (`https://openrouter.ai/api/v1`), com modelos gratuitos (`:free`) definidos em `OPENROUTER_MODEL` (principal) e `OPENROUTER_MODEL_FALLBACK` (reserva). Os modelos indicados pelo usuário são o Nemotron 3.5 Super VL e o GLM 5.3; os slugs exatos são conferidos em `GET /api/v1/models` antes do uso.
- **Reason**: Decisão do usuário (2026-12-20). Custo zero e troca de modelo por variável de ambiente.
- **Trade-off**: Modelos gratuitos têm limite de 20 req/min e cota diária. A conta tem 10 créditos comprados; `GET /api/v1/key` em 2026-12-21 confirmou `free_model_daily_requests.limit = 1000`, e os 60 pedidos por modelo da avaliação cabem num dia. Cache em disco e execução retomável continuam, para o limite por minuto e para falhas do provedor.
- **Scope**: features 03-rag, 04-api-entrega
- **Date**: 2026-12-20
- **Status**: active
- **Ver também**: AD-014 troca o modelo reserva

### AD-003
- **Decision**: PostgreSQL 16 com pgvector é o único banco: documentos, trechos, tsvector, vetores e gabarito ficam nele. Cada modelo de embedding tem sua própria tabela `emb_<slug>` com `vector(<dim>)` e índice HNSW por cosseno.
- **Reason**: O PRD exige full-text e vetores no mesmo banco. Uma tabela por modelo resolve dimensões diferentes (768, 1024 e a dimensão do modelo Jina, conhecida só em tempo de execução) sem índices parciais por expressão.
- **Trade-off**: O nome da tabela é dinâmico. O slug precisa ser validado contra o registro de modelos antes de entrar no SQL.
- **Scope**: todas as features
- **Date**: 2026-12-20
- **Status**: active

### AD-004
- **Decision**: A avaliação offline (`avaliar`, `avaliar-rag`) chama as mesmas funções de src/projeto_b/busca.py e src/projeto_b/rag.py que a API usa. O avaliador preserva as posições da busca; no RAG, fixa o slug alvo e passa permitir_fallback=false à função compartilhada, enquanto o atendimento permite fallback.
- **Reason**: O número publicado precisa ser o do sistema que roda (PRD, seção de arquitetura).
- **Trade-off**: A API não pode ter atalhos próprios de busca. A comparação de LLMs mede cada modelo isoladamente; não mede a disponibilidade da política de fallback do atendimento.
- **Scope**: features 01, 02, 03, 04
- **Date**: 2026-12-20
- **Status**: active

### AD-005
- **Decision**: A fusão RRF é uma função Python pura (`rrf(listas, k=60)`) aplicada às listas lexical e densa, que vêm de duas consultas SQL na mesma conexão.
- **Reason**: Uma única implementação, fácil de testar (RNF04), que também serve para fundir o BM25 de referência e alimentar o reranqueamento.
- **Trade-off**: Diverge da frase do PRD "junta os dois numa consulta SQL"; o custo é uma ida extra ao banco, de poucos milissegundos.
- **Scope**: features 02, 04, 05
- **Date**: 2026-12-20
- **Status**: active

### AD-006
- **Decision**: Python 3.12, dependências fixadas com `uv` (`pyproject.toml` + `uv.lock`), pacote em `src/projeto_b/`, CLI única `python -m projeto_b <comando>`. Testes com pytest (marcador `integration` para os que usam PostgreSQL), lint e formatação com ruff, CI no GitHub Actions.
- **Reason**: Reprodutibilidade (RNF01) e qualidade (RNF04) do PRD.
- **Trade-off**: Quem clonar precisa do `uv` para rodar fora do Docker.
- **Scope**: todas as features
- **Date**: 2026-12-20
- **Status**: active

### AD-007
- **Decision**: O repositório é público desde o primeiro commit. Nenhum dado do JurisTCU, cache de embeddings, cache do LLM ou segredo entra no git. Entre os arquivos de ambiente, só `.env.example` é versionado, e a revisão do dataset no Hugging Face fica fixada no código.
- **Aplicação nas features 02–05**: gerar relatórios em `data/resultados/` e guardar respostas e revisões em `data/revisoes/`. `results/` contém referências publicadas. Apenas a etapa explícita de publicação copia agregados e metadados revisados. A reprodução lê as referências sem alterá-las.
- **Reason**: Decisão do usuário (repositório público já) e restrições de dados do PRD.
- **Trade-off**: Quem clonar precisa baixar os dados e gerar ou baixar os embeddings.
- **Scope**: todas as features
- **Date**: 2026-12-20
- **Status**: active

### AD-008
- **Decision**: Aplicar os oito ajustes da revisão técnica solicitados em 2026-12-21, com os seguintes contratos compartilhados:
  1. API inicia sem esquema da aplicação; /saude verifica conexão e os endpoints de dados retornam 503 antes da carga. Disponibilidade de modelos/filtros é consultada por requisição, sem reinício após ingestão.
  2. Parquets carregam sua própria identidade de codificação. Cache incompatível é rejeitado mesmo sem banco; regeneração e substituição de modelo no banco exigem flags explícitas. Jina só é chamada no comando de geração, nunca implicitamente na ingestão.
  3. Métricas convertem a ordem final da busca em scores de avaliação -posicao, evitando que empates sejam reordenados pelo avaliador.
  4. Reingestão sincroniza trechos e invalida vetores obsoletos em todos os modelos; publica dados, embeddings e disponibilidade numa transação, após preparar os vetores.
  5. Avaliação RAG usa um único slug sem fallback; atendimento mantém fallback. Respostas do reserva nunca ocupam o cache do principal.
  6. Cache LLM inclui prompts e parâmetros de geração. Respostas, métricas e revisão humana usam execucao_id para separar configurações e impedir retomada indevida.
  7. BM25 recebe k1=1.2 e b=0.75 conforme o artigo; variante lucene e preparação não confirmada são escolhas documentadas do projeto. Cache inclui parâmetros e tokenização.
  8. Busca densa com filtros é exata sobre todos os elegíveis, agregada por documento antes de LIMIT. Busca sem filtros mantém HNSW; não há pós-filtro de top-N global.
- **Reason**: Corrigir os bloqueios de primeira instalação, risco de mistura de vetores, métricas com ordem/modelo incorretos e perda de resultados filtrados apontados na revisão.
- **Trade-off**: Ingestão usa uma transação maior, preparada sem chamadas externas; filtros amplos podem custar mais e têm latência medida separadamente. As correções documentais não demonstram desempenho nem correção de código ainda inexistente.
- **Scope**: features 01–05; requisitos, design, contextos e tarefas correspondentes
- **Date**: 2026-12-21
- **Status**: active

### AD-009
- **Decision**: `dados.ler` remove o HTML de ENUNCIADO e EXCERTO: cada tag (`</?[A-Za-z][^<>]*>`) vira espaço, entidades são decodificadas (`html.unescape`) e espaços repetidos viram um só. Banco, full-text, trechos e embeddings usam esse texto puro.
- **Reason**: Decisão do usuário (2026-12-21) na T5. O CSV real tem HTML em 15.983 de 16.045 excertos e 571 enunciados (`<p>`, `<b>`, `<i>`, `<acordao_decisao_tcu ...>`, tabelas, entidades). Com tags, `str.split()` cola tag e palavra no fatiamento e as tags entram no texto do e5.
- **Trade-off**: Parágrafos e tabelas viram texto corrido, e uma tag no meio de uma palavra a divide em duas. URLs escapadas (`&lt;https://...&gt;`) passam a aparecer como texto literal.
- **Scope**: todas as features
- **Date**: 2026-12-21
- **Status**: active

### AD-010
- **Decision**: O modelo comercial da comparação é o `jina-embeddings-v4` com vetores reduzidos a 1.024 dimensões. O valor fica fixo na entrada `jina` do registro de modelos, vai no campo `dimensions` de toda requisição (trechos, consultas e estimativa) e faz parte da identidade gravada no parquet e em `modelo_emb`. Todo resultado publicado diz que são vetores do v4 reduzidos a 1.024 dimensões.
- **Reason**: Decisão do usuário (2026-12-21). O v4 devolve 2.048 dimensões por padrão, acima do limite de 2.000 do índice HNSW do pgvector para `vector`, e a API aceita `dimensions`. A alternativa era trocar para `jina-embeddings-v5-text-small`.
- **Trade-off**: A tabela não mede o v4 na dimensão completa. Mudar a dimensão exige alterar o código, regenerar o cache e substituir o modelo no banco.
- **Scope**: features 02-comparacao-modelos, 04-api-entrega
- **Date**: 2026-12-21
- **Status**: active

### AD-011
- **Decision**: A busca padrão do RAG e da API é `modo=densa` com `modelo=bge-m3`. Os embeddings dos trechos e a codificação das consultas usam a GPU quando a CUDA é utilizável e voltam para a CPU quando não é. Híbrida, lexical e e5-base continuam disponíveis como escolha explícita.
- **Reason**: Decisão do usuário (2026-12-21), com base na T13 da feature 02: nDCG@10 de 43,3 / 60,1 / 63,7 (G1 / G2 / G3) para a densa com bge-m3, contra 20,4 / 36,6 / 36,8 para a híbrida com e5-base, e p95 menor (89 ms contra 330 ms na rodada que baseou a decisão e 85 ms contra 306 ms na publicada, com a consulta codificada na CPU).
- **Trade-off**: Uma instalação nova precisa gerar os embeddings do bge-m3: cerca de 35 minutos em uma RTX 3070 e cerca de 8 horas na CPU desta máquina, tempo estimado pela mediana de 32 textos. O padrão deixa de ser o e5-base citado no AD-001. A busca continua sem exigir chave de API. Em 2026-12-21, `embeddings.codificar_consulta` só usa a CPU; a feature 03 acrescenta a GPU. As tabelas publicadas pela feature 02 mantêm o protocolo dela, com consultas codificadas na CPU.
- **Scope**: features 03, 04 e 05
- **Date**: 2026-12-21
- **Status**: active

### AD-012
- **Decision**: Os parâmetros de geração são resolvidos por modelo tentado, em `llm.parametros_do_modelo`. O padrão é `temperature=0`, `max_tokens=600` e raciocínio desligado (`reasoning: {"enabled": false}`). O `z-ai/glm-5.3:free` usa `max_tokens=4000` e `reasoning: {"effort": "low"}`.
- **Reason**: Conferido em 2026-12-22 na API do OpenRouter. No Nemotron, o raciocínio padrão gastou 507 dos 600 tokens numa pergunta de teste e pode deixar a resposta vazia. O GLM devolve HTTP 400 quando se tenta desligar o raciocínio.
- **Trade-off**: O GLM não seria comparado ao Nemotron com os mesmos parâmetros; o par atual (AD-014) usa o padrão nos dois. Um modelo novo que exija raciocínio falha com 400 até ganhar uma entrada própria. Mudar um parâmetro muda o `execucao_id` e separa as notas da revisão manual.
- **Scope**: features 03-rag, 04-api-entrega
- **Date**: 2026-12-22
- **Status**: active

### AD-013
- **Decision**: A GPU na codificação da consulta é pedida por quem chama, com `dispositivo="cuda"` em `codificar_consulta`, `busca.densa` e `busca.hibrida`. O padrão é `"cpu"`. O RAG pede a GPU; `avaliar` não pede. O dispositivo fica fora do `revisao_id` e do `execucao_id`.
- **Reason**: Aplica o AD-011 sem mudar o protocolo das latências publicadas na feature 02 nem separar as notas já dadas. As duas opções recuperaram os mesmos cinco documentos nas 60 perguntas da avaliação do RAG.
- **Trade-off**: Um chamador novo que esqueça o argumento usa a CPU sem aviso (61,6 ms contra 9,3 ms por consulta, p50 na RTX 3070).
- **Scope**: features 02, 03 e 04
- **Date**: 2026-12-22
- **Status**: active

### AD-014
- **Decision**: O modelo reserva do RAG passa a ser o `nvidia/nemotron-3-ultra-550b-a55b:free`, no lugar do `z-ai/glm-5.3:free`. O principal continua o `nvidia/nemotron-3.5-super-vl:free`.
- **Reason**: Decisão do usuário (2026-12-22). O GLM respondeu 3 de 60 perguntas em 12 tentativas, por limite do provedor. O Nemotron 3 Ultra respondeu as 60 sem 429, com 81,1% de precisão das citações e 10/10 recusas fora do domínio.
- **Trade-off**: Os dois modelos são da NVIDIA, então uma falha comum pode atingir os dois. A entrada de parâmetros do GLM em `llm.py` fica, para quem quiser escolhê-lo. O principal não foi trocado, embora o reserva tenha precisão um pouco maior: a revisão manual da T10 é das respostas do principal.
- **Scope**: features 03-rag, 04-api-entrega
- **Date**: 2026-12-22
- **Status**: active

### AD-015
- **Decision**: `conferir` aceita até 0,5 ponto de diferença na lexical e no BM25 e até 4 pontos na densa e na híbrida, em cada métrica e grupo.
- **Reason**: Decisão do usuário (2026-12-22), com base na T9 da feature 04. O pgvector sorteia os níveis do grafo HNSW, então cada construção devolve vizinhos um pouco diferentes. Às vezes uma consulta perde o top 10 inteiro, e uma consulta em 50 vale até 2 pontos. Em 10 reconstruções com os mesmos vetores, só 2 ficaram em 0,5 e a maior diferença foi 4,0.
- **Trade-off**: Um erro que mude a densa ou a híbrida em menos de 4 pontos passa pela conferência. As referências publicadas não mudaram. Comparar pela busca exata seria mais sensível, mas pede código e referências novas.
- **Scope**: feature 04-api-entrega
- **Date**: 2026-12-22
- **Status**: active

### AD-016
- **Decision**: O rerank é opcional e só existe na busca híbrida. `rerank=true` exige `modo=hibrida` explícito; com `densa`, `lexical` ou `modo` omitido, a API responde 422. O cross-encoder roda sempre na CPU. O padrão continua `densa` com bge-m3, sem rerank (AD-011).
- **Reason**: O 422 com `modo` omitido é decisão do usuário (2026-12-22): trocar o modo em silêncio devolveria outra busca. A medição da feature 05 não justifica mudar o padrão. Com rerank, a híbrida com e5-base sobe de 20,4 / 36,6 / 36,8 para 39,0 / 57,9 / 60,8 de nDCG@10 (G1 / G2 / G3), mas fica abaixo da densa com bge-m3 (43,3 / 60,1 / 63,7) e custa cerca de 3 s a mais por consulta na CPU.
- **Trade-off**: O rerank só foi medido com o e5-base, em uma rodada. Não se sabe se ele melhoraria o bge-m3, na híbrida ou na densa.
- **Scope**: feature 05-opcionais
- **Date**: 2026-12-23
- **Status**: active

### AD-017
- **Decision**: Adotar shadcn/ui nas páginas de busca e pergunta do Next.js existente em `web/`. Preservar as rotas, as chamadas à API FastAPI e o serviço `web` do Compose.
- **Reason**: O usuário escolheu shadcn/ui para as duas páginas e confirmou o escopo desta etapa como diagnóstico e especificação. A interface já faz as consultas e abre as fontes citadas.
- **Trade-off**: A aplicação passa a manter o tema e o código dos componentes do shadcn/ui. A troca exige conferir teclado, foco, contraste e envio dos filtros.
- **Scope**: feature 05-opcionais, RF16 AC 7–9
- **Date**: 2026-12-23
- **Status**: active

### AD-018
- **Decision**: Priorizar no primeiro minuto a comparação Densa × Lexical com a mesma consulta e a justificativa do bge-m3. Incluir as cinco correções da crítica na revisão do RF16, preservando T10–T12 como migração.
- **Reason**: O usuário priorizou avaliadores técnicos do portfólio, com o auditor como referência de qualidade. A interface deve distinguir configuração editada de execução concluída e evidenciar referências inválidas.
- **Trade-off**: A comparação proposta reaproveita a densa e acrescenta uma consulta lexical explícita. O estado em memória se perde ao recarregar e evita histórico persistente.
- **Scope**: feature 05-opcionais, RF16 AC 10–15, T13–T17.
- **Date**: 2026-12-23
- **Status**: active

### AD-019
- **Decision**: `web/demo/juristcu.json` entra no git com texto do JurisTCU, notas do gabarito e respostas do RAG. É a única exceção ao AD-007. `scripts/checar_artefatos.py` libera só esse caminho exato na busca por texto do corpus e exige nele a licença `CC BY 4.0` em `metadados.atribuicao`; chave de API continua barrada. O arquivo sai de `exportar-demo` em `data/resultados/`, já conferido com `results/`, e a cópia para `web/demo/` é manual, como toda publicação.
- **Reason**: Pedido do usuário (2026-12-24): uma demonstração pública, sem backend, que a Vercel constrói a partir do repositório. A CC BY 4.0 permite redistribuir com atribuição e indicação das mudanças.
- **Trade-off**: Cada regeneração soma o arquivo inteiro ao histórico do git. As 60 respostas publicadas passam a ser públicas, com os erros que a revisão manual achou (7 de 30 não são totalmente fiéis). As notas da revisão manual continuam fora do git.
- **Scope**: feature 06-demo-estatica
- **Date**: 2026-12-24
- **Status**: active

### AD-020
- **Decision**: O excerto exportado para a demonstração tem no máximo as 300 primeiras palavras (`fatiamento.PALAVRAS_EXCERTO`), e a página avisa quando houve corte.
- **Reason**: É o mesmo corte que o LLM recebeu, então a pessoa lê o que sustentou a resposta. Nos 1.651 documentos julgados, o corte reduz os textos de 8,8 MB para 3,8 MB.
- **Trade-off**: A busca usa o excerto inteiro: o trecho que aproximou um acórdão da consulta pode não estar à vista.
- **Scope**: feature 06-demo-estatica
- **Date**: 2026-12-24
- **Status**: active

### AD-021
- **Decision**: As consultas sugeridas saem de uma regra do exportador. Em cada grupo, entram a vitória e a derrota medianas da densa sobre o BM25, pela diferença de nDCG@10. Entre `n` consultas em ordem crescente de diferença e de id, vale a de índice `(n - 1) // 2`. São 6. Nas perguntas, entram as duas sugeridas do G3 e a primeira fora do domínio que terminou em recusa.
- **Reason**: O usuário pediu uma regra fixa, com uma vitória, uma derrota e os três grupos. O caso mediano mostra o comportamento comum; o extremo pode ser uma consulta que o HNSW perdeu inteira (AD-015).
- **Trade-off**: Três vitórias e três derrotas sugerem um empate que não existe, então a página mostra ao lado a contagem nas 150 consultas. Uma reconstrução do índice pode trocar as sugeridas.
- **Scope**: feature 06-demo-estatica
- **Date**: 2026-12-24
- **Status**: active

### AD-022
- **Decision**: A demonstração é outro build do mesmo `web/`, escolhido por `NEXT_PUBLIC_MODO=demo`: `output: "export"` e só as rotas `*.demo.tsx`, por `pageExtensions`. Sem a variável, o build continua `standalone`, com as rotas de antes. A Vercel publica `web/out` como arquivos estáticos, sem o preset do Next.js.
- **Reason**: O modo ao vivo não pode mudar. Separar por extensão deixa as páginas de um modo fora do pacote do outro (os componentes comuns levam poucas linhas da demonstração), e a Vercel serve os mesmos arquivos que os testes abrem.
- **Trade-off**: Os dois builds usam `web/.next` e não podem rodar ao mesmo tempo na mesma pasta. As páginas da demonstração são arquivos próprios: uma mudança de layout pode precisar ser feita nos dois modos.
- **Scope**: feature 06-demo-estatica
- **Date**: 2026-12-24
- **Status**: active

## Handoff

### 06-demo-estatica

- **Feature**: [demonstração estática](features/06-demo-estatica/spec.md), sem backend, para a Vercel (AD-019 a AD-022). T1–T6 implementadas em 2026-12-24, com [Verifier PASS na rodada 2](features/06-demo-estatica/validation.md). A rodada 1 reprovou por cinco testes fracos e pelo menu, que marcava "Busca" na página 404; corrigidos em `7bd3d70`.
- **Validação**: 1.382 testes Python; 105 execuções Playwright na demonstração e 468 no modo ao vivo, nos três navegadores. A primeira execução do CI achou um defeito que o Windows não mostrava: com a fonte mais larga do Linux, a tabela da primeira tela rolava em 320 px sem acesso pelo teclado. Os testes de 320 px agora rodam também com Verdana.
- **Dados**: `web/demo/juristcu.json`, 4.325.519 bytes, exportado no commit `995c1ee`. O nDCG@10 recalculado do JSON é igual ao de `results/` no BM25 e na densa do G1; na densa, difere +1,3 no G2 e −1,7 no G3.
- **O que quem continuar precisa saber**:
  - **Regenerar.** `exportar-demo` precisa do banco com o bge-m3, de `data/raw/doc.csv` e de `data/revisoes/rag/rag_respostas.jsonl`, que não está no git. Rode com a árvore limpa: o commit entra nos metadados, com `-dirty` se houver mudança. Depois, copie o arquivo para `web/demo/`.
  - **Dois builds, uma pasta.** Demonstração e modo ao vivo usam `web/.next`: não construa nem teste os dois ao mesmo tempo. Testes da demonstração: `npx playwright test -c playwright.demo.config.ts`, porta 3101, depois do build com `NEXT_PUBLIC_MODO=demo`.
  - **Pré-carga de links.** Todo `Link` da demonstração leva `prefetch={false}`. Sem isso, o build feito no Windows abre páginas em branco depois do clique ([design](features/06-demo-estatica/design.md)). Os testes reprovam qualquer 404.
- **Publicação**: em `main` pelo [PR #9](https://github.com/m-marqx/busca-juridica-ia/pull/9), por rebase; os ids curtos de commit da 06 são encontrados por ele. O usuário publicou o site em `juristcu.vercel.app` em 2026-12-24. No site no ar, 103 das 105 execuções Playwright passaram. As outras 2, do teste que abre 210 páginas em sequência, pararam no limite de 30 s; as 210 páginas foram conferidas à parte, em paralelo.
- **Nome**: em 2026-12-24, o usuário trocou o nome público do projeto para `busca-juridica-ia`, que diz a um avaliador leigo o que ele faz. O repositório se chamava `projeto-b-juristcu`; o GitHub redireciona os links antigos enquanto ninguém criar outro com esse nome. O endereço <https://busca-juridica-ia.vercel.app> depende de o usuário cadastrá-lo na Vercel. "JurisTCU" continua só como nome do dataset. O pacote `projeto_b`, a interface ligada à API e a pasta local não mudaram de nome.
- **Não verificado**: celular real, Safari e leitor de tela.

### 05-opcionais

- **Feature**: [05-opcionais](features/05-opcionais/spec.md), migração do RF16 para shadcn/ui e experiência do avaliador (AD-017 e AD-018).
- **Phase / Task**: [T10–T17](features/05-opcionais/tasks.md) implementadas em 2026-12-24, com [Verifier PASS na rodada 3](features/05-opcionais/validation-rf16.md). As tarefas T1–T9 têm a [validação própria](features/05-opcionais/validation.md).
- **Diagnóstico anterior à migração**: [ambiente e resultados](features/05-opcionais/context.md#diagnóstico-do-front-end).
- **Completed**: de `ad33099` (specs alinhadas ao AD-011) ao commit que fechou a feature, em `main` pelo [PR #6](https://github.com/m-marqx/busca-juridica-ia/pull/6). Decisão nova: AD-016. Depois, em `feat/05-pendencias-a0d250`, os quatro problemas que a feature deixou abertos: CI de `web/`, erro num teste de integração, tempos sem arquivo e interface só no Chromium. O resultado de cada um está em "Depois da validação", no `validation.md`.
- **Resultados**:
  - **Rerank com e5-base** (`results/comparacao.md`): nDCG@10 da híbrida sobe 18,6 pontos no G1, 21,3 no G2 e 24,0 no G3. O p95 sobe 3,5 s, 3,2 s e 2,9 s na CPU. A densa com bge-m3, que é o padrão, continua melhor nos três grupos.
  - **Densa com filtros** (`results/latencia_filtros.csv`): p95 de 76,6 ms com 153 documentos elegíveis e de 324,26 ms com 15.838.
- **Validação da revisão do RF16**: 154 testes Playwright em cada navegador (462 execuções), no `npm start` e no contêiner `web`, sempre com a API simulada. O Verifier reprovou as rodadas 1 e 2 por testes que faltavam e por defeitos pequenos de foco, largura e texto, corrigidos em `e6c6ccf` e `eb9f9c4`.
- **Validação da entrega original**: 1.333 testes Python (717 unitários, 616 de integração) passam, e os 88 testes Playwright passam no Chromium, no Firefox e no WebKit (264 execuções, no Windows e num contêiner Linux); build da API e da interface sem erro. O Verifier reprovou as rodadas 1 e 2 por três lacunas pequenas na interface: um defeito no valor dos filtros e dois testes que faltavam. Foram corrigidas em `e4598e8` e `c761159`. Seis mutantes ficaram vivos na rodada 3, sem bloquear; depois do PASS, `8b21962` acrescentou um teste que mata dois deles.
- **O que quem continuar precisa saber**:
  - **Interface.** O job `web` do CI roda lint, build e os testes nos três navegadores, e o job `docker` constrói e sobe a imagem `web`. Para repetir, rode `npm run lint && npm run build && npx playwright test` em `web/`, depois de `npx playwright install`. Os testes usam a porta 3100 e uma API simulada. Com `E2E_URL=http://localhost:3000`, testam o contêiner `web` no lugar do `npm start`. No Windows, sem memória virtual, o processo do WebKit cai no meio dos testes ("Page crashed"): não rode os testes junto com a pilha de GPU ou com `avaliar`.
  - **Estado da Busca.** `components/SessaoBusca.tsx` guarda em memória o rascunho, a última busca e a comparação. O rascunho da Pergunta não é guardado. Ao sair de uma página, o cancelamento fica em `useLayoutEffect`: com `useEffect`, o WebKit deixava uma resposta tardia entrar na busca guardada.
  - **Componentes do shadcn/ui.** Os arquivos de `components/ui/` foram editados: o foco vem do contorno global, então saíram `outline-none` e os anéis. Repita isso ao adicionar um componente.
  - **Erro de fixture.** `erros-pytest.log`, na raiz e fora do git, guarda a mensagem completa de todo erro ao montar ou desmontar uma fixture, mesmo quando só se lê a última linha do pytest. No CI, o log do job já a mostra. No Windows, muitas suítes ao mesmo tempo podem dar `Address already in use (10048)` ao montar uma fixture: as portas locais se repetem. É a causa provável do erro de `test_busca_filtros.py`, não provada com a suíte.
  - **Endereço da API na interface.** Fica gravado na imagem: mudar `API_PORT` ou `NEXT_PUBLIC_API_URL` exige `docker compose --profile ui build web`. Abra por `localhost`, porque `CORS_ORIGINS` só libera essa origem.
  - **Rerank.** Pedidos com rerank rodam um por vez, e cada um segura uma conexão do pool (limite de 15) por cerca de 3 s, mais a espera na fila. O cross-encoder corta cada par em 512 tokens, então o fim de um excerto longo não conta. Com o modelo em cache e o Hugging Face inacessível, a primeira carga depende de como a rede falha: foi de segundos a mais de 4 min nos testes. Os relatórios não registram um `RERANK_MODEL` diferente do padrão.
  - **`latencia_por_grupo.csv`.** `avaliar` sem `--rerank` não apaga o arquivo de uma rodada anterior em `data/resultados/`.
  - **Cache frio.** `avaliar` não controla o cache de arquivos do sistema, e o p95 da densa pode mudar de uma rodada para outra (`docs/avaliacao.md`). Nenhum arquivo versionado mede esse efeito.
  - **API.** `api.py` só chama `busca` e `rag` (AD-004). Cada busca usa uma transação REPEATABLE READ, e `/perguntar` devolve a conexão ao pool antes de chamar o LLM. Muitos pedidos durante a primeira carga de um modelo podem atrasar o `/saude`.
  - **Troca de modelo com a API no ar.** Se `ingerir --substituir-modelo` confirmar enquanto uma consulta é codificada, essa busca pode voltar vazia. Conclusão da leitura do código, não testada.
  - **Contrato HTTP.** O NUL em `pergunta` e em `q` dá 422, mas a regra não aparece no OpenAPI. O exemplo de 422 de `/perguntar` no OpenAPI traz uma mensagem diferente da real, desde a feature 04. Um corpo que não é UTF-8 dá 400.
  - **Compose.** `POSTGRES_PASSWORD` não pode ter caracteres reservados de URL. No Linux, arquivos que a API cria em `data/` pertencem ao uid 1000; isso não foi testado em um host Linux com outro uid.
  - **Regra de artefatos.** O CI roda `scripts/checar_artefatos.py` sem o corpus. Antes de um push, rode-o com `--commits origin/main..HEAD --corpus data/raw`. Na árvore, quatro frases de `tests/fixtures/mini/doc.csv` são iguais a consultas reais (4, 11, 46 e 100). Elas já estavam em `main` e ficaram: o texto entra nos ids de revisão fixados em `tests/integration/test_revisao.py`.
  - **avisos.txt.** `avaliar` reescreve o arquivo inteiro; rode `avaliar-rag` depois dele.
  - **Chamadas à Jina.** `avaliar` sem `--modelos` chama a API paga quando `JINA_API_KEY` e `JINA_MODEL` estão no ambiente. Use `--modelos e5-base,bge-m3`.
  - **Publicação.** Todo arquivo novo em `results/` precisa entrar na lista do `.gitignore`.
  - **Banco.** O volume do projeto `01-fundacao-impl-7e5f77`, com os três modelos, não existe mais. Em 2026-12-24, o usuário autorizou uma carga nova: projeto Compose `projeto-b`, volume `projeto-b_pgdata`, porta 5433, só com o bge-m3, a partir do parquet já pronto. `conferir` passa (maior diferença: 2 pontos), e o id da revisão da busca lexical continua `r4e3a9dde117b29bd`. A densa usa um índice novo: não rode `avaliar-rag` nesse banco, porque documentos diferentes mudariam `execucao_id` e chamariam o LLM. `data/revisoes/` não acompanha um worktree novo; os originais estão nos worktrees `02-comparacao-modelos-855555` e `03-rag-d78456`, com uma cópia das respostas do RAG em `data/` na raiz.
- **Não verificado**: a interface migrada contra uma API real com dados (só com o banco vazio); o job `web` do CI e a imagem `web` no job `docker`, até o primeiro push; a interface no Safari de um Mac ou iPhone e com leitor de tela real; `web` em um host Linux nativo (só em contêiner, no Docker Desktop); uma resposta do LLM pedida a partir do WebKit; a causa do erro de `test_busca_filtros.py`, que é só provável; a API real da Jina pela rota HTTP; instalação em um host Linux fora do CI.
- **In-progress** (file:line): none
- **Next step**: o aceite manual do primeiro minuto, com o roteiro em [design.md](features/05-opcionais/design.md).
- **Pendente do usuário**: o aceite manual do primeiro minuto, que precisa de uma pessoa, e a regravação de `docs/demo.gif`, que mostra a interface anterior.
- **Blockers**: nenhum. Ambiente local: a porta 5432 é de um PostgreSQL 17 nativo; o Compose usa `POSTGRES_PORT=5433` no `.env` local, e `DATABASE_URL` precisa ser exportada (nada carrega o `.env` fora do Compose). Os testes de integração compartilham `projeto_b_test`: nunca rodar dois ao mesmo tempo nesse banco.
- **Branch**: `feat/05-rf16-shadcn` entrou em `main` pelo [PR #8](https://github.com/m-marqx/busca-juridica-ia/pull/8), onde os ids curtos dos commits dela são encontrados. As cinco features estão em `main`, por rebase: os ids curtos de commit da 05 citados nos documentos são os do branch `feat/05-opcionais-35acdb` e são encontrados pelo [PR #6](https://github.com/m-marqx/busca-juridica-ia/pull/6); os da 04, pelo [PR #4](https://github.com/m-marqx/busca-juridica-ia/pull/4); os 69 das features 01, 02 e 03, pelo [PR #2](https://github.com/m-marqx/busca-juridica-ia/pull/2).
