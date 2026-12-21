# 04 — API, Docker e entrega — Design

**Spec**: `.specs/features/04-api-entrega/spec.md`
**Status**: Draft

Decisões ativas respeitadas: AD-001 (busca sem chave), AD-002, AD-004 (API só chama `busca`/`rag`), AD-006, AD-007.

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
    VOL2[(./data)] --- API
    VOL3[(hf_cache)] --- API
```

---

## Code Reuse Analysis

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| `busca.*` | `src/projeto_b/busca.py` | Chamado direto pelos endpoints |
| `rag.responder`, `LLMIndisponivel` | `src/projeto_b/rag.py`, `llm.py` | `/perguntar` e tradução para 503 |
| `modelos.MODELOS`, `modelo_emb` | `modelos.py`, banco | Disponibilidade atual por requisição; identidade publicada somente após uma carga completa |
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
  - `GET /buscar(q: str = Query(min_length=1, max_length=500), modo: Modo = "hibrida", modelo: str = "e5-base", k: int = Query(10, ge=1, le=50)) -> RespostaBusca`
  - `POST /perguntar(body: Pergunta) -> RespostaRAG` — `Pergunta.pergunta: constr(strip_whitespace=True, min_length=1, max_length=500)`
  - `GET /saude -> {"status": "ok"}`
- **Notas**:
  - `lifespan` cria o engine e carrega o e5-base; não lê tabelas da aplicação nem exige ingestão anterior. O esquema continua sendo criado pelo comando ingerir.
  - /saude executa SELECT 1, sem consultar modelo_emb ou documento; permite healthcheck positivo num banco vazio. /buscar e /perguntar verificam existência do esquema/corpus antes da lógica de busca; ausência retorna 503 dados ainda não ingeridos.
  - Modelos válidos = slugs registrados com linha atual em modelo_emb, lidos por requisição depois da verificação do corpus. Não armazenar essa lista no startup. Sem a tabela de metadados, tratar como carga ainda não inicializada; com corpus inicializado, modelo incompleto/ausente recebe 422. Conferir identidade do modelo selecionado antes de codificar a consulta.
  - Após ingerir publicar a transação, a próxima requisição enxerga os novos dados e modelos. Reingestão que invalida um modelo também é percebida sem reinício; consultas lexical não dependem de um modelo vetorial disponível.
  - /perguntar usa permitir_fallback=true no caminho compartilhado do RAG. Documentos preparados são argumento interno exclusivo da avaliação; não fazem parte do modelo de entrada HTTP. O modelo de entrada proíbe campos extras: enviar documentos_preparados retorna 422.
  - Handlers: `OperationalError` → 503 "banco indisponível"; `LLMIndisponivel` → 503; validação → 422.
  - `CORSMiddleware` com `CORS_ORIGINS`.
  - `strip()` feito antes da checagem de tamanho para que "   " dê 422.
- **Dependencies**: `fastapi`, `uvicorn[standard]`

### medir_api

- **Purpose**: Medir p50/p95 por HTTP.
- **Location**: `src/projeto_b/medir_api.py` (comando `medir-api`)
- **Interfaces**: `medir(url: str, modo="hibrida", modelo="e5-base") -> dict` — grava `results/latencia_api.csv`
- **Dependencies**: `httpx`

### grafico

- **Purpose**: Gerar `results/ndcg10.png`.
- **Location**: `src/projeto_b/grafico.py` (comando `grafico`)
- **Notas**: barras horizontais de nDCG@10 no G1 por (modo, modelo), linhas verticais em 27,5 e 47,3 com rótulo; usar a skill de visualização de dados na execução.
- **Dependencies**: `matplotlib`

### Infra

- `Dockerfile`: `python:3.12-slim`, `uv sync --frozen --no-dev`, usuário `app`, `CMD uvicorn projeto_b.api:app --host 0.0.0.0 --port 8000`, `HEALTHCHECK` em `/saude`.
- `docker-compose.yml`: serviço `api` com `depends_on: db: condition: service_healthy`, `env_file: .env`, volumes `./data:/app/data`, `./results:/app/results`, `hf_cache:/home/app/.cache/huggingface`.
- CI: job `build` (`docker compose build`) e passo que falha se `git ls-files | grep -E '(^|/)\.env$'` encontrar algo.

### README

- `README.md` reescrito com as seções da spec; tabela gerada por `python -m projeto_b avaliar` em `results/comparacao.md` e colada (ou incluída) no README; `docs/demo.gif`.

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
| `modo`/`k`/`modelo` inválido | 422 com valores aceitos | 422 |
| `modelo=jina` sem chave | Checagem antes de codificar | 503 com mensagem fixa |
| Banco fora | Handler de `OperationalError` | 503 "banco indisponível" |
| Esquema/corpus ainda ausente | Checagem de existência antes de buscar, sem impedir startup | 503 "dados ainda não ingeridos" em /buscar e /perguntar; /saude continua 200 se há conexão |
| LLM fora | Handler de `LLMIndisponivel` | 503 "LLM indisponível" (+ status) |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| ------- | -------- | ------ | ---------- |
| bge-m3 carregado junto com e5-base pode estourar memória de máquina pequena | `api` lifespan | OOM | Só o padrão é pré-carregado; os outros sob demanda na 1ª requisição |
| Caracteres especiais quebram `to_tsquery` | `busca.lexical` | 500 | `plainto_tsquery` ignora operadores; teste de edge case na API |
| Primeira execução baixa ~1–2 GB de pesos | `hf_cache` | `ingerir` lento na 1ª vez | Documentar no README; volume persistente |
| API iniciada antes da primeira ingestão | startup e validação de modelos | Dependência circular ou lista vazia permanente | Startup sem leitura de tabelas; disponibilidade consultada por requisição; teste com esquema inicialmente ausente |
| Latência da 1ª requisição inclui carga do modelo | medição | p95 inflado | Aquecimento de 10 requisições no protocolo |

---

## Tech Decisions

| Decision | Choice | Rationale |
| -------- | ------ | --------- |
| Servidor | uvicorn, 1 worker | Modelo em memória uma vez; demo local |
| Pré-carga | Só o modelo padrão | Memória |
| Gráfico | matplotlib, gerado por comando | Reproduzível a partir de `results/` |
