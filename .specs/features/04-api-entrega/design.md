# 04 — API, Docker e entrega — Design

**Spec**: `.specs/features/04-api-entrega/spec.md`
**Status**: Approved

Decisões ativas respeitadas: AD-001 (busca sem chave), AD-002, AD-004 (API só chama `busca`/`rag`), AD-006, AD-007, AD-008, AD-011 (densa com bge-m3), AD-013 (GPU pedida por quem chama), AD-014 (modelos do RAG).

---

## Architecture Overview

```mermaid
graph LR
    U[cliente HTTP / Swagger / web] --> API[FastAPI<br/>src/projeto_b/api.py]
    API -->|GET /buscar| B[busca.lexical / densa / hibrida]
    API -->|POST /perguntar| R[rag.responder]
    API -->|GET /saude| DB
    B --> DB[(db: pgvector/pgvector, tag fixada)]
    R --> B
    R --> OR[OpenRouter]
    B -. modelo=jina .-> JN[API Jina]
    subgraph docker compose
      API
      DB
    end
    VOL1[(pgdata)] --- DB
    VOL2[(./data gravável)] --- API
    REF[(./results somente leitura)] --- API
    VOL3[(hf_cache)] --- API
```

---

## Code Reuse Analysis

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| `busca.*` | `src/projeto_b/busca.py` | Chamado direto pelos endpoints |
| `rag.responder`, `LLMIndisponivel` | `src/projeto_b/rag.py`, `llm.py` | `/perguntar` e tradução para 503 |
| `modelos.MODELOS`, `modelo_emb` | `modelos.py`, banco | Filtrar pelo estado ativo. A identidade permanece registrada durante a invalidação |
| `embeddings.codificar_consulta` | `embeddings.py` | Pré-carregar o modelo padrão no startup |
| Serviço `db` do Compose | `docker-compose.yml` (feature 01) | Acrescentar `api` |
| CI | `.github/workflows/ci.yml` (feature 01) | Acrescentar build e checagem de `.env` |
| `latencia` de `avaliacao` | `avaliacao.py` (feature 02) | Mesmo cálculo de p50/p95 em `medir-api` |

---

## Components

### api

- **Purpose**: Expor busca e RAG por HTTP.
- **Location**: `src/projeto_b/api.py`
- **Interfaces**:
  - `GET /buscar(q: str = Query(min_length=1, max_length=500), modo: Modo = "densa", modelo: str = "bge-m3", k: int = Query(10, ge=1, le=50)) -> RespostaBusca`
  - `POST /perguntar(body: Pergunta) -> RespostaRAG` — `Pergunta.pergunta: constr(strip_whitespace=True, min_length=1, max_length=500)`
  - `GET /saude -> {"status": "ok"}`
- **Notas**:
  - `lifespan` cria o engine e carrega o bge-m3 em segundo plano, com `dispositivo="cuda"` e volta para a CPU; não lê tabelas da aplicação nem exige ingestão anterior. Uma falha nessa carga (por exemplo, sem rede para baixar os pesos) vai para o log e não derruba a API: a próxima busca vetorial tenta de novo. `_modelo` ganha uma trava, para que uma requisição durante a pré-carga não carregue o modelo duas vezes. O esquema continua sendo criado pelo comando ingerir.
  - /saude executa SELECT 1, sem consultar modelo_emb ou documento; permite healthcheck positivo num banco vazio. /buscar e /perguntar verificam existência do esquema/corpus antes da lógica de busca; ausência retorna 503 dados ainda não ingeridos.
  - Depois da validação de entrada e da checagem do corpus, despachar a lexical sem inspecionar `modelo`. Para densa/híbrida, exigir slug registrado, tabela presente e registro ativo (422). Só então verificar configuração, identidade e credenciais do provedor (503). Listar apenas opções utilizáveis nos erros. Ler a disponibilidade por requisição.
  - Após ingerir publicar a transação, a próxima requisição enxerga os novos dados e modelos. Reingestão que invalida um modelo também é percebida sem reinício; consultas lexical não dependem de um modelo vetorial disponível.
  - O adaptador do tipo `vector` é registrado por conexão. Uma conexão do pool aberta antes da primeira ingestão (o healthcheck sempre abre uma) ainda não tem a extensão: `db.engine` registra no `checkout` da conexão, até conseguir, e não só no `connect`.
  - Checagens, busca e leitura dos campos dos documentos rodam na mesma transação `REPEATABLE READ`, para uma ingestão no meio não misturar duas cargas.
  - `/perguntar` recupera os documentos com `rag.recuperar_documentos`, devolve a conexão ao pool e só então chama `rag.responder` com eles, para a espera do LLM não esgotar o pool. Verifica o bge-m3 interno, com erro 503 se ausente, inativo ou incompatível, sem tentar LLM. Usar `permitir_fallback=true` no RAG e proibir campos extras, inclusive `documentos_preparados`. Diferenciar indisponibilidade de recuperação de busca válida com zero documentos, que retorna recusa HTTP 200.
  - Handlers: `OperationalError` → 503 "banco indisponível", `LLMIndisponivel` → 503 com mensagem fixa e status do provedor quando houver. Documentar no OpenAPI `detail` de 503 como texto e, para 422, texto de domínio ou lista de objetos de validação com `loc` e `msg`. Usar fixtures sem valores sensíveis na interface.
  - `CORSMiddleware` com `CORS_ORIGINS`.
  - Normalizar espaços das bordas antes de validar o tamanho, inclusive para o parâmetro de consulta. Rejeitar texto vazio após normalização.
- **Dependencies**: `fastapi`, `uvicorn[standard]`

### medir_api

- **Purpose**: Medir p50/p95 por HTTP.
- **Location**: `src/projeto_b/medir_api.py` (comando `medir-api`)
  - `medir(url, modelo="bge-m3")` usa a configuração do RNF02 (`modo=densa`, `k=10`) em CPU. A API não informa o dispositivo: a série publicada sai da imagem padrão, que só tem PyTorch de CPU. Cronometrar cada ida e volta HTTP, incluindo o corpo. Validar status, formato e correspondência com o pedido fora da região cronometrada. Descartar os dez aquecimentos válidos e calcular p50 e p95 com interpolação linear só para n=150.
  - Em falha, reportar modelo e índice da requisição, sem texto da consulta. Sair com erro e preservar o último CSV. Em sucesso, atualizar atomicamente apenas a configuração medida em `data/resultados/latencia_api.csv`. Não misturar o arquivo com a latência interna de `avaliar`.
- **Dependencies**: `httpx`

### conferir

- **Purpose**: Comparar a reprodução local com as referências publicadas.
- **Location**: `src/projeto_b/conferencia.py` (comando `conferir`)
- **Notas**: lê `data/resultados/metricas.csv` e `results/metricas.csv` e exige na saída local as 12 chaves da grade base (lexical, bm25, densa e híbrida bge-m3 × G1, G2, G3). Chave ausente ou duplicada em qualquer lado, `n_consultas` diferente ou diferença absoluta acima do limite em qualquer métrica (0,5 ponto na lexical e no BM25, 4 na densa e na híbrida, AD-015) é erro (código 1), com a lista do que falhou. Linhas extras são ignoradas dos dois lados, então serve para referências de 18 e de 24 linhas.
- **Dependencies**: `pandas`

### grafico

- **Purpose**: Gerar `data/resultados/ndcg10.png` a partir das métricas locais, preservando as referências de publicação.
- **Location**: `src/projeto_b/grafico.py` (comando `grafico`)
- **Notas**: barras horizontais de nDCG@10 no G1 por (modo, modelo), linhas verticais em 27,5 e 47,3 com rótulo; usar a skill de visualização de dados na execução.
- **Dependencies**: `matplotlib`

### Infra

- `Dockerfile` com `python:3.12-slim`, `uv sync --frozen --no-dev` e ambiente virtual no PATH para `python` e `uvicorn`. Usar usuário `app` sem privilégios, iniciar `uvicorn projeto_b.api:app --host 0.0.0.0 --port 8000` e verificar `/saude`.
- `docker-compose.yml` com `api` dependente do banco saudável, porta `${API_PORT:-8000}` publicada só em 127.0.0.1, `DATABASE_URL` montada com o host `db` (a do `.env` aponta para `localhost`), chaves repassadas do ambiente ou do `.env` pelo nome, sem valor no arquivo, e volumes `./data:/app/data`, `./results:/app/results:ro` e `hf_cache:/home/app/.cache/huggingface`. Preparar permissões de escrita em `data/` e no cache para o usuário da aplicação, inclusive em instalação Linux limpa. Resultados gerados e revisões permanecem em `data/`.
- `docker-compose.gpu.yml` é um override: argumento de build que troca o PyTorch pela versão CUDA e reserva da GPU NVIDIA para a `api`. O `sql/` é achado a partir do código-fonte, então o projeto fica instalado em modo editável na imagem.
- CI: construir com `docker compose build`. Verificar a lista de arquivos rastreados pelo Git, inclusive arquivos adicionados à força. Bloquear `.env`, dados reais, caches e os nomes antigos de revisões e respostas. Permitir em `results/` só referências, métricas e relatórios agregados revisados. Verificar outputs dos notebooks e testar a publicação com texto sentinela. Preservar fixtures sintéticas.

### README

- A reprodução sempre lê `results/` como referência imutável. Comparar o subconjunto de 12 chaves da grade base com a saída local, incluindo a convenção de modelo `-` para lexical/BM25. Excluir configurações extras somente do lado publicado. Comparar cada valor, sem compensar diferenças com médias.
- O responsável pela publicação seleciona agregados validados de `data/resultados/`, sem copiar o diretório inteiro. Usar a tabela publicada de `results/comparacao.md` e o gráfico correspondente no README. A demonstração `docs/demo.gif` deve usar dados sintéticos.

---

## Data Models

```python
class ResultadoBusca(BaseModel):
    posicao: int
    documento_id: str
    numacordao: str | None
    anoacordao: int | None
    area: str | None
    tema: str | None
    subtema: str | None
    enunciado: str
    score: float

class RespostaBusca(BaseModel):
    consulta: str
    modo: Literal["lexical", "densa", "hibrida"]
    modelo: str | None   # None no lexical
    k: int
    latencia_ms: float
    resultados: list[ResultadoBusca]
```

`RespostaRAG` reaproveita o dataclass da feature 03, exposto como modelo Pydantic.

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| -------------- | -------- | ----------- |
| `q`/`pergunta` vazia ou > 500 | Validação do FastAPI/Pydantic | 422 |
| `modo` ou `k` inválido, ou modelo vetorial sem carga ativa | 422 com valores aceitos. Lexical ignora o modelo | 422 |
| Jina ativa sem chave ou modelo interno do RAG indisponível | Checar antes de qualquer tentativa remota | 503 com mensagem específica |
| Banco fora | Handler de `OperationalError` | 503 "banco indisponível" |
| Esquema/corpus ainda ausente | Checagem de existência antes de buscar, sem impedir startup | 503 "dados ainda não ingeridos" em /buscar e /perguntar; /saude continua 200 se há conexão |
| LLM fora | Handler de `LLMIndisponivel` | 503 "LLM indisponível" (+ status) |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| ------- | -------- | ------ | ---------- |
| e5-base carregado junto com o bge-m3 pode estourar memória de máquina pequena | `api` lifespan | OOM | Só o padrão é pré-carregado; os outros sob demanda na 1ª requisição |
| Caracteres especiais quebram `to_tsquery` | `busca.lexical` | 500 | `plainto_tsquery` ignora operadores; teste de edge case na API |
| Primeira execução baixa ~2,3 GB de pesos | `hf_cache` | Primeira busca vetorial e `ingerir` lentos na 1ª vez | Pré-carga em segundo plano, sem atrasar `/saude`; documentar no README; volume persistente |
| Gerar os vetores do bge-m3 na CPU leva cerca de 8 h | `ingerir` | Instalação nova demorada sem GPU | Modo GPU opcional no Compose; importar parquet pronto; tempo no README (AD-011) |
| API iniciada antes da primeira ingestão | startup e validação de modelos | Dependência circular ou lista vazia permanente | Startup sem leitura de tabelas; disponibilidade consultada por requisição; teste com esquema inicialmente ausente |
| Latência da 1ª requisição inclui carga do modelo | medição | p95 inflado | Aquecimento de 10 requisições no protocolo |

---

## Tech Decisions

| Decision | Choice | Rationale |
| -------- | ------ | --------- |
| Servidor | uvicorn, 1 worker | Modelo em memória uma vez; demo local |
| Pré-carga | Só o modelo padrão | Memória |
| Gráfico | matplotlib, gerado por comando | Reproduzível a partir de `results/` |
