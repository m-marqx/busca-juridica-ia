# 03 — RAG — Design

**Spec**: `.specs/features/03-rag/spec.md`
**Context**: `.specs/features/03-rag/context.md`
**Status**: Draft

Decisões ativas respeitadas: AD-002 (OpenRouter gratuito), AD-004 (avaliação usa `rag.responder`), AD-007 (cache fora do git).

---

## Architecture Overview

```mermaid
graph LR
    P[pergunta] --> H[busca.hibrida k=5]
    H -->|vazio| R0[recusa sem LLM]
    H --> PR[rag.montar_prompt]
    PR --> C{cache llm<br/>sha256}
    C -->|hit| PA
    C -->|miss| L1[OpenRouter<br/>OPENROUTER_MODEL]
    L1 -->|429/5xx/timeout| L2[OPENROUTER_MODEL_FALLBACK]
    L1 & L2 --> GR[grava cache]
    GR --> PA[rag.analisar_resposta<br/>citações, recusa]
    PA --> OUT[RespostaRAG]
    OUT --> AV[avaliacao_rag → rag_respostas.jsonl, rag_metricas.csv, rag_revisao.csv]
```

---

## Code Reuse Analysis

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| `busca.hibrida` | `src/projeto_b/busca.py` (feature 02) | Recuperação dos 5 documentos |
| Gabarito no banco (`qrel`) | `sql/schema.sql` | Nota das citações |
| Regra de sorteio com semente 42 | `avaliacao.py` (feature 02, revisão de Julgados) | Mesmo padrão para as 30 respostas |
| SDK `openai` | biblioteca | `OpenAI(base_url=..., api_key=...).chat.completions.create(...)` — conferir via Context7 |

---

## Components

### llm

- **Purpose**: Chamar o OpenRouter com cache e fallback.
- **Location**: `src/projeto_b/llm.py`
- **Interfaces**:
  - `gerar(sistema: str, usuario: str, modelo: str | None = None) -> Geracao` — `Geracao(texto, modelo, tokens_entrada, tokens_saida, do_cache: bool)`
  - `class LLMIndisponivel(Exception)` — com `status: int | None`
- **Notas**: `temperature=0`, `max_tokens=600`, `timeout=60`; cache em `data/cache/llm/<sha256(modelo\nsistema\nusuario)>.json` escrito em arquivo temporário + `os.replace`; sem retry além do fallback único (o limite por minuto é tratado pelo chamador).
- **Dependencies**: `openai`

### rag

- **Purpose**: Montar prompt, chamar o LLM e analisar a resposta.
- **Location**: `src/projeto_b/rag.py`
- **Interfaces**:
  - `RECUSA: str` — frase fixa
  - `montar_prompt(pergunta: str, docs: list[Documento]) -> tuple[str, str]`
  - `analisar_resposta(texto: str, docs: list[Documento]) -> Analise` — `citacoes`, `citacoes_invalidas`, `recusou`, `sem_citacao`
  - `responder(conn, pergunta: str, modelo_emb="e5-base", modelo_llm: str | None = None) -> RespostaRAG`
- **Regex de citação**: `\[(\d+(?:\s*,\s*\d+)*)\]`
- **Prompt de sistema (rascunho)**:
  > Você é um assistente de pesquisa de jurisprudência do TCU. Responda em português, em no máximo 5 frases, usando apenas os documentos numerados fornecidos. Depois de cada afirmação, cite o documento entre colchetes, por exemplo [2]. Não use conhecimento externo. Se os documentos não sustentarem uma resposta, responda exatamente: "Não encontrei base na jurisprudência recuperada para responder a esta pergunta."

### avaliacao_rag

- **Purpose**: `avaliar-rag` e `avaliar-rag --revisao`.
- **Location**: `src/projeto_b/avaliacao_rag.py`
- **Interfaces**:
  - `avaliar_rag(modelo_llm: Literal["principal", "fallback"] = "principal", revisao: bool = False) -> int` — retorna código de saída (0, ou 2 na cota)
  - `precisao_citacoes(respostas, qrels) -> dict`
- **Notas**: `time.sleep` para manter ≥ 4 s entre chamadas não cacheadas; `rag_respostas.jsonl` com uma linha por (modelo_llm, consulta_id), lido na retomada.

### CLI (modificado)

- `python -m projeto_b avaliar-rag [--modelo-llm principal|fallback] [--revisao]`

---

## Data Models

```python
@dataclass
class Citacao:
    n: int
    documento_id: str
    numacordao: str
    anoacordao: int

@dataclass
class RespostaRAG:
    pergunta: str
    resposta: str
    citacoes: list[Citacao]
    documentos: list[Documento]   # os 5 recuperados, na ordem do prompt
    recusou: bool
    sem_citacao: bool
    citacoes_invalidas: int
    modelo_llm: str | None         # None quando recusou sem chamar o LLM
    uso: dict                      # tokens_entrada, tokens_saida, do_cache
```

```text
data/cache/llm/<sha256>.json      {modelo, texto, tokens_entrada, tokens_saida, criado_em}
results/rag_respostas.jsonl       uma RespostaRAG por linha + consulta_id, grupo, modelo_alvo
results/rag_metricas.csv          ver spec RF12.3 (+ pct_fiel, pct_citacoes_corretas)
results/rag_revisao.csv           consulta_id, pergunta, resposta, citacoes, fiel, citacoes_corretas, observacao
tests/fixtures/fora_dominio.json  ["...", x10]
```

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| -------------- | -------- | ----------- |
| Variáveis do OpenRouter ausentes | `LLMIndisponivel` com nome da variável | Avaliação sai ≠ 0; API → 503 (feature 04) |
| 429/5xx/timeout no principal | Uma tentativa no fallback | Transparente; `modelo_llm` mostra quem respondeu |
| Falha dupla | `LLMIndisponivel(status)` | Avaliação: código 2 + progresso salvo |
| Resposta vazia | `sem_citacao = true` | Contada como falha na métrica |
| Busca sem documentos | Recusa sem LLM | Recusa padrão |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| ------- | -------- | ------ | ---------- |
| Limite de 20 req/min e cota de 1.000 req/dia (10 créditos comprados, confirmado em 2026-12-21) | `avaliacao_rag` | Sem impacto esperado: 2 modelos × 60 chamadas cabem num dia | Intervalo de 4 s entre chamadas; cache + retomada para falhas do provedor |
| Modelos gratuitos mudam ou saem do catálogo | `OPENROUTER_MODEL` | Resposta diferente ou 404 | Slug por variável; cache preserva a avaliação feita; registrar o slug em `rag_metricas.csv` |
| Modelo de raciocínio pode gastar `max_tokens` pensando e devolver conteúdo vazio | `llm.gerar` | Respostas vazias | Detectado como `sem_citacao`; se acontecer, subir `max_tokens` ou desativar raciocínio via parâmetro do OpenRouter (verificar na documentação na T1) |
| Prompt injection dentro do excerto | `montar_prompt` | Resposta desviada | Baixo (fonte é jurisprudência oficial); documentos ficam no prompt do usuário, delimitados, e as regras no prompt de sistema |
| Precisão das citações depende de gabarito incompleto | métrica | Subestima a qualidade | Reportar `pct_citacoes_nao_julgadas` e a revisão manual |

---

## Tech Decisions

| Decision | Choice | Rationale |
| -------- | ------ | --------- |
| Recusa | Frase fixa detectada por prefixo | Testável; sem segundo LLM como juiz |
| Fallback | Uma tentativa, sem backoff | Mantém a API rápida; cota diária não melhora com espera |
| Cache | Arquivo por hash | Simples, sem tabela nova; atômico por `os.replace` |
