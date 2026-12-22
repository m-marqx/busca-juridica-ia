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

## Handoff

- **Feature**: `.specs/features/02-comparacao-modelos`: T1–T16 implementadas. Falta só confirmar a revisão humana das notas da T14, que foram atribuídas por um LLM.
- **Phase / Task**: Execute concluído; Verifier PASS na terceira passada, em `e5bf811..67001a7` (`.specs/features/02-comparacao-modelos/validation.md`): 37 de 37 critérios e 141 de 141 mutantes mortos.
- **Completed**: um commit por task, de `8e75da1` (T1) a `8ec1b48` (rodada da T13 com a Jina), mais quatro correções (`72c0a3f`, tolerância da norma da Jina; `c492ffc`, aquecimento do `--hnsw`; `1357a36` e `67001a7`, testes pedidos pelo Verifier) e `cc8cfb8` (Jina na conclusão do notebook). Decisões novas: AD-010 e AD-011.
- **Resultados** (`results/`, 24 linhas, nDCG@10 em G1 / G2 / G3): densa bge-m3 43,3 / 60,1 / 63,7; densa jina 28,7 / 46,8 / 54,3; densa e5-base 28,6 / 46,5 / 51,3; BM25 de referência 28,2 / 56,1 / 53,0; lexical 8,4 / 15,1 / 11,7. As híbridas ficam abaixo da densa do mesmo modelo. Meta mínima atingida (27,5 no G1). O recall do HNSW não chega a 95% em nenhum modelo; todos usam `ef_search` 400, com aviso publicado.
- **Revisão do gabarito (T14)**: `r4e3a9dde117b29bd`, busca lexical, 20 consultas, 184 de 184 itens com nota, 40,2% positivas. Notas atribuídas por LLM (Claude Opus 5.6), a pedido do autor; revisão humana não confirmada. Não confundir com as notas do JurisTCU, geradas pelo GPT-4 e revisadas por especialista, as únicas usadas nas métricas.
- **Validation**: build gate verde com 486 testes (307 unitários, 179 de integração). O CI não rodou, porque o branch não está no remoto.
- **O que a feature 03 precisa saber**:
  - **Busca padrão (AD-011).** `busca.densa(conn, consulta, "bge-m3", k)`. As specs de 03, 04 e 05 ainda não refletem o AD-011; cada feature alinha a sua.
  - **GPU nas consultas.** `embeddings.codificar_consulta` só usa a CPU. A feature 03 precisa acrescentar a GPU, com volta para a CPU. Teste na RTX 3070 em 2026-12-21: mediana de 9,6 ms por consulta na GPU contra 67,5 ms na CPU, com cosseno mínimo de 0,9999999 entre as duas. Um contêiner enxerga a GPU com `docker run --gpus all`.
  - **Ambiente CUDA.** Não há um pronto no repositório. Recriar com os comandos do README, seção "GPU NVIDIA (opcional)": `.venv-cuda`, `torch==2.16.0` do índice `cu132`, driver 580 ou mais novo, `--no-sync` em todo `uv run`.
  - **Caches.** `data/` fica fora do git e não acompanha um worktree novo. Copiar `data/cache/emb/*.parquet` deste worktree em vez de regenerar: e5-base levou 3 h 45 min na CPU, bge-m3 cerca de 35 min na GPU, e a Jina gastou 32,2 milhões de tokens em cerca de 6 h.
  - **Banco.** Os três modelos estão carregados no banco do Compose do projeto `01-fundacao-impl-7e5f77`, porta 5433. Um modelo sem carga completa levanta `db.ModeloIndisponivel`.
  - **Chamadas à Jina.** `avaliar` sem `--modelos` avalia todos os modelos carregados e, com `JINA_API_KEY` e `JINA_MODEL` no ambiente, chama a API a cada consulta. Para uma rodada local, usar `--modelos e5-base,bge-m3`.
  - **Lexical fraca.** A lexical do PostgreSQL puxa a híbrida para baixo. Em análise, BM25 com densa bge-m3 deu 39,3 / 63,2 / 63,8: ganha da densa no G2, empata no G3 e perde no G1. Não é um modo do projeto.
  - **Publicação.** `.gitignore` ignora `results/*` e libera uma lista explícita. Todo arquivo novo em `results/` precisa entrar nela.
- **In-progress** (file:line): none
- **Next step**: feature 03-rag, a partir deste branch, começando por alinhar a spec dela ao AD-011.
- **Pendente do usuário**: dizer se revisou pessoalmente as notas de `data/revisoes/julgados/r4e3a9dde117b29bd/revisao_julgados.csv`. Se sim, registrar a revisão do autor ao lado da origem por LLM e marcar a caixa aberta da T14. Se não, registrar que a revisão foi só por LLM. Se alguma nota mudar, rodar `avaliar --modelos e5-base,bge-m3,jina --hnsw --revisao`, copiar `avisos.txt` para `results/` e repor a última linha, com a origem das notas, que é escrita à mão.
- **Blockers**: nenhum. Ambiente local: a porta 5432 é de um PostgreSQL 17 nativo; o Compose usa `POSTGRES_PORT=5433` no `.env` local, e `DATABASE_URL` precisa ser exportada (nada carrega o `.env`). Os testes de integração compartilham `projeto_b_test`: nunca rodar dois ao mesmo tempo.
- **Uncommitted files**: none
- **Branch**: `claude/02-comparacao-modelos-855555`, só local.
