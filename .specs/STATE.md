# STATE

## Decisions

### AD-001
- **Decision**: A busca padrão roda 100% com modelos abertos e locais (multilingual-e5-base). Os modelos da Jina AI entram apenas como terceiro modelo de comparação (RF04), via `JINA_API_KEY` e `JINA_MODEL`, e substituem o Qwen3-Embedding-0.6B do PRD.
- **Reason**: Decisão do usuário na sessão de especificação (2026-12-20). Mantém o RNF03 do PRD ("nenhuma chave de API exigida para buscar") e acrescenta um modelo comercial de referência.
- **Trade-off**: O Qwen3-Embedding-0.6B sai da comparação. A busca com o modelo Jina depende de rede e do saldo de tokens da conta paga, então fica fora da meta de latência (RNF02).
- **Scope**: features 02-comparacao-modelos, 04-api-entrega
- **Date**: 2026-12-20
- **Status**: active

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
- **Decision**: A avaliação offline (`avaliar`, `avaliar-rag`) chama exatamente as mesmas funções de `src/projeto_b/busca.py` e `src/projeto_b/rag.py` que a API usa.
- **Reason**: O número publicado precisa ser o do sistema que roda (PRD, seção de arquitetura).
- **Trade-off**: A API não pode ter atalhos próprios de busca.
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
- **Decision**: O repositório é público desde o primeiro commit. Nenhum dado do JurisTCU, cache de embeddings, cache do LLM ou segredo entra no git. Só `.env.example` é versionado, e a revisão do dataset no Hugging Face fica fixada no código.
- **Reason**: Decisão do usuário (repositório público já) e restrições de dados do PRD.
- **Trade-off**: Quem clonar precisa baixar os dados e gerar ou baixar os embeddings.
- **Scope**: todas as features
- **Date**: 2026-12-20
- **Status**: active

## Handoff

- **Feature**: `.specs/features/01-fundacao` (primeira a executar)
- **Phase / Task**: Especificação concluída (spec, design e tasks em Draft) para as features 01 a 05; nenhuma task executada
- **Completed**: none
- **In-progress** (file:line): none
- **Next step**: O usuário revisa e aprova as specs (itens com Confirmed? = n nas tabelas de premissas); depois, executar `01-fundacao/tasks.md` a partir da T1 com a skill tlc-spec-driven.
- **Blockers**: Script inicial `projeto_b_juristcu.py`, citado no PRD, não foi encontrado na máquina; slugs do OpenRouter a confirmar.
- **Uncommitted files**: none
- **Branch**: main
