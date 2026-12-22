# 03 — RAG — Design

**Spec**: `.specs/features/03-rag/spec.md`
**Context**: `.specs/features/03-rag/context.md`
**Status**: Implementada e verificada (2026-12-22). Pendente: notas da T10 (passo do usuário) e a rodada do modelo reserva, parada em 3 de 60 por limite do provedor

Decisões ativas respeitadas: AD-002 (OpenRouter gratuito), AD-004 (avaliação usa `rag.responder`), AD-007 (cache, documentos e respostas individuais fora do Git), AD-011 (busca densa com bge-m3 e consulta na GPU).

---

## Architecture Overview

```mermaid
graph LR
    P[pergunta] --> H[busca.densa bge-m3 k=5<br/>consulta na GPU ou CPU]
    H -->|vazio| R0[recusa sem LLM]
    H --> PR[rag.montar_prompt]
    PR --> C{cache llm<br/>modelo + prompts + parâmetros}
    C -->|hit| PA
    C -->|miss| L1[OpenRouter<br/>OPENROUTER_MODEL]
    L1 -->|429/5xx/timeout e permitir_fallback| L2[OPENROUTER_MODEL_FALLBACK]
    L1 & L2 --> GR[grava cache]
    GR --> PA[rag.analisar_resposta<br/>citações, recusa]
    PA --> OUT[RespostaRAG]
    OUT --> AV[avaliacao_rag → rag_respostas.jsonl, rag_metricas.csv, rag_revisao.csv]
```

---

## Code Reuse Analysis

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| `busca.densa` | `src/projeto_b/busca.py` | Recuperação de até 5 documentos com bge-m3 (AD-011); `busca.hibrida` como escolha explícita |
| `verificar_cuda`, `falha_cuda`, `liberar_cuda` | `src/projeto_b/dispositivos.py` | GPU nas consultas, com volta para a CPU |
| `_parametros`, `_hash_json`, `_hash_tabela` | `src/projeto_b/avaliacao.py` | Configuração de recuperação e hash do gabarito no `execucao_id` |
| Gabarito no banco (`qrel`) | `sql/schema.sql` | Nota das citações |
| Regra de sorteio com semente 42 | `avaliacao.py` (feature 02, revisão de Julgados) | Mesmo padrão para as 30 respostas |
| SDK `openai` | biblioteca | `OpenAI(base_url=..., api_key=...).chat.completions.create(...)` — conferir via Context7 |

---

## Components

### embeddings e busca (modificados)

- **Purpose**: Codificar a consulta na GPU quando quem chama pede.
- **Interfaces**:
  - `embeddings.codificar_consulta(slug, texto, dispositivo="cpu")`: `"cuda"` tenta a GPU e volta para a CPU, com o mesmo sentido de `embeddar --dispositivo cuda`, sem consultar a medição gravada
  - `busca.densa(..., dispositivo="cpu")` e `busca.hibrida(..., dispositivo="cpu")`: só repassam
- **Padrão na CPU**: `avaliar` e a medição do HNSW não mudam. O RAG passa `dispositivo="cuda"`.
- **Estado**: uma instância da GPU por modelo, mantida no processo. Depois de uma falha própria da GPU, o modelo fica na CPU até o processo terminar.
- **Identidade da feature 02**: `avaliacao._parametros` lê os padrões das assinaturas de busca e os grava no manifesto da revisão. `dispositivo` fica fora dali: entrar mudaria o `revisao_id` e soltaria as notas do usuário.

### llm

- **Purpose**: Chamar o OpenRouter com cache e fallback.
- **Location**: `src/projeto_b/llm.py`
- **Interfaces**:
  - `gerar(sistema: str, usuario: str, modelo: str | None = None, permitir_fallback: bool = True, parametros: dict | None = None) -> Geracao` — `Geracao(texto, modelo, tokens_entrada, tokens_saida, do_cache: bool, geracao_id: str)`
  - `parametros_do_modelo(modelo, parametros=None) -> dict` — padrão do modelo, com os explícitos por cima; usado por `gerar` a cada tentativa e pela avaliação na identidade
  - `resolver_modelo(papel: Literal["principal", "fallback"]) -> str` — slug da variável correspondente, já validado
  - `identidade_geracao(modelo, sistema, usuario, parametros) -> str` — sha256 de JSON canônico com versão do formato e os argumentos; parâmetros resolvidos incluem temperature, max_tokens e qualquer opção de raciocínio enviada
  - `class LLMIndisponivel(Exception)` — com `status: int | None`
- **Notas**: padrões temperature=0, max_tokens=600, `reasoning: {"enabled": false}` e timeout=60; `z-ai/glm-5.3:free` usa max_tokens=4000 e `reasoning: {"effort": "low"}`, porque não aceita desligar o raciocínio. O `reasoning` vai em `extra_body`; cache em `data/cache/llm/<geracao_id>.json`, escrito por temporário + `os.replace`, incluindo identidade completa e modelo efetivo no conteúdo. Validar metadados no cache hit; ignorar formato antigo/incompatível. A mesma função de identidade é usada na avaliação.
- **Fallback e cache**: consultar/gravar a chave de cada modelo efetivamente tentado. Uma resposta do reserva nunca é gravada sob a chave do principal. Com `permitir_fallback=false`, não consultar cache do reserva nem chamá-lo. Com modelo explícito, apenas a variável correspondente a esse modelo e a chave precisam existir; não exigir `OPENROUTER_MODEL` para avaliar exclusivamente o reserva.
- **Custo.** A T1 confere as variantes no catálogo. Na execução, resolver um identificador por tentativa, retirar espaços externos e exigir nome de modelo não vazio e variante final `:free` antes de qualquer cache ou acesso remoto. Usar o valor validado na requisição. Repetir a verificação ao selecionar a reserva e ao resolver o alvo de avaliação. Configuração inválida gera `LLMIndisponivel(status=None)` antes de acessar o modelo. Na CLI, sair com código 1 identificando a variável, sem atribuir a falha à cota.
- **Erro com HTTP 200**: o OpenRouter pode devolver `error` no corpo, com `choices` ausente ou `finish_reason = "error"`. Vira a mesma falha que o status HTTP equivalente e nunca vai para o cache.
- **Limite**: desabilitar retries automáticos do SDK e controlar ≥ 4 s entre inícios de tentativas remotas no cliente, incluindo o fallback, com relógio monotônico e proteção contra concorrência no processo. Cache hit não espera. Isso cobre API e avaliação no mesmo caminho; não coordena processos separados, que devem ser executados sem tráfego concorrente durante o benchmark.
- **Dependencies**: `openai`

### rag

- **Purpose**: Montar prompt, chamar o LLM e analisar a resposta.
- **Location**: `src/projeto_b/rag.py`
- **Interfaces**:
  - `Documento` — `id, numacordao, anoacordao, area, tema, enunciado, excerto`
  - `RECUSA: str` — frase fixa
  - `montar_prompt(pergunta: str, docs: list[Documento]) -> tuple[str, str]`
  - `analisar_resposta(texto: str, docs: list[Documento]) -> Analise` — `citacoes`, `citacoes_invalidas`, `recusou`, `sem_citacao`
  - `recuperar_documentos(conn, pergunta, modelo_emb="bge-m3", modo="densa") -> list[Documento]` — busca densa (ou `modo="hibrida"`), com `dispositivo="cuda"`, e leitura de até cinco documentos, compartilhada por responder e avaliação
  - `responder(conn, pergunta: str, modelo_emb="bge-m3", modo="densa", modelo_llm: str | None = None, permitir_fallback: bool = True, parametros: dict | None = None, documentos_preparados: list[Documento] | None = None) -> RespostaRAG` — None chama recuperar_documentos; lista fornecida é usada diretamente, inclusive lista vazia. O parâmetro é interno, não aceito no corpo HTTP
- **Parser.** Comparar texto e frase após normalizar caixa e espaços, preservando pontuação. Qualquer conteúdo adicional segue o parser normal. Reconhecer os grupos com `\[([0-9]+(?:\s*,\s*[0-9]+)*)\]`. Para cada n, validar `1 ≤ n ≤ len(docs)` antes de acessar `docs[n-1]`. Contar cada inválido, deduplicar os válidos por posição na ordem da primeira ocorrência e preservar o número original. Se a lista válida ficar vazia e não houver recusa, sinalizar `sem_citacao`.
- **Prompt de sistema (rascunho)**:
  > Você é um assistente de pesquisa de jurisprudência do TCU. Responda em português, em no máximo 5 frases, usando apenas os documentos numerados fornecidos. Depois de cada afirmação, cite o documento entre colchetes, por exemplo [2]. Não use conhecimento externo. Se os documentos não sustentarem uma resposta, responda exatamente: "Não encontrei base na jurisprudência recuperada para responder a esta pergunta."

### avaliacao_rag

- **Purpose**: `avaliar-rag` e `avaliar-rag --revisao`.
- **Location**: `src/projeto_b/avaliacao_rag.py`
- **Interfaces**:
  - `avaliar_rag(modelo_llm: Literal["principal", "fallback"] = "principal", revisao: bool = False) -> int` — retorna 0 em sucesso, 2 em 429 e 1 em outras falhas
  - `precisao_citacoes(respostas, qrels) -> dict`
- **Modelo fixo**: resolver principal/reserva para um slug concreto uma vez por rodada e chamar `rag.responder` com esse slug e `permitir_fallback=false`. Exigir modelo efetivo igual ao alvo em toda geração; recusa sem LLM pode ter modelo efetivo null. A API continua usando o padrão `permitir_fallback=true` da mesma função (AD-004).
- **Identidade e retomada**: antes de gerar respostas, calcular `execucao_id` por JSON canônico do slug alvo, parâmetros resolvidos, configuração de recuperação, hash do gabarito e lista ordenada de `(consulta_id, geracao_id, ids_ordenados_dos_documentos)` dos prompts/contextos atuais. Para isso, reutilizar `rag.recuperar_documentos` e `rag.montar_prompt`; `rag.responder` deve receber/reutilizar essa mesma recuperação preparada, sem buscar novamente durante a rodada. Guardar a identidade mesmo nas recusas sem LLM. Não alterar corpus/índice durante a avaliação.
- `rag_respostas.jsonl` tem uma linha por `(execucao_id, consulta_id)` e guarda `geracao_id`, `modelo_alvo` e modelo efetivo. Retomar somente essa execução; mudança de max_tokens, raciocínio, prompts, documentos recuperados ou gabarito produz outra identidade. Escrita interrompida não pode invalidar linhas já concluídas: detectar e descartar somente a última linha incompleta antes de retomar.
- `rag_metricas.csv` recebe upsert por execucao_id somente após as 60 respostas completas (ou conjunto reduzido da fixture). `rag_revisao.csv` usa `(execucao_id, consulta_id)` e preserva outras execuções/notas. Revisão padrão seleciona a execução completa da configuração/modelo escolhido; nunca mistura principal e reserva nem configurações antigas. O cliente LLM controla o intervalo, sem segundo sleep no avaliador.
- Respostas e notas permanecem em `data/revisoes/rag/`, inclusive após a publicação. Copiar para `results/` somente a tabela de métricas agregadas revisada. A retomada lê os artefatos locais, sem depender de arquivos publicados.

### CLI (modificado)

- `python -m projeto_b avaliar-rag [--modelo-llm principal|fallback] [--revisao]`

---

## Data Models

```python
@dataclass
class Citacao:
    n: int
    documento_id: str
    numacordao: str | None
    anoacordao: int | None

@dataclass
class RespostaRAG:
    pergunta: str
    resposta: str
    citacoes: list[Citacao]
    documentos: list[Documento]   # até 5 recuperados, na ordem do prompt
    recusou: bool
    sem_citacao: bool
    citacoes_invalidas: int
    modelo_llm: str | None         # None quando recusou sem chamar o LLM
    uso: dict                      # tokens_entrada, tokens_saida, do_cache; geracao_id quando houve LLM
```

```text
data/cache/llm/<geracao_id>.json  {versao_formato, modelo, sistema, usuario, parametros, texto, tokens_entrada, tokens_saida, criado_em}
data/revisoes/rag/rag_respostas.jsonl       uma RespostaRAG por linha + execucao_id, geracao_id, consulta_id, grupo, modelo_alvo
data/resultados/rag_metricas.csv          ver spec RF12.3; chave execucao_id (+ pct_fiel, pct_citacoes_corretas)
data/revisoes/rag/rag_revisao_<execucao_id>.md  pergunta, resposta e documentos do prompt das 30 linhas
data/revisoes/rag/rag_revisao.csv           execucao_id, modelo_alvo, consulta_id, pergunta, resposta, citacoes, fiel, citacoes_corretas, observacao
tests/fixtures/fora_dominio.json  ["...", x10]
```

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| -------------- | -------- | ----------- |
| Chave ausente ou modelo selecionado sem variante gratuita válida | `LLMIndisponivel` com nome da variável, sem acessar esse modelo | Avaliação sai 1, API → 503 |
| 429/5xx/timeout no principal | Fallback apenas se permitir_fallback=true | Atendimento registra modelo efetivo; avaliação não troca de modelo |
| Tentativas permitidas esgotadas | `LLMIndisponivel(status)` | Avaliação salva progresso; 429 → exit 2, timeout/5xx → exit 1 |
| Resposta vazia | `sem_citacao = true` | Contada como falha na métrica |
| Busca sem documentos | Recusa sem LLM | Recusa padrão |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| ------- | -------- | ------ | ---------- |
| Limite de 20 req/min e cota de 1.000 req/dia (10 créditos comprados, confirmado em 2026-12-21) | `llm` | 2 modelos × 60 chamadas cabem num dia sem outras cargas | ≥ 4 s por tentativa remota no cliente; avaliação sem tráfego concorrente; cache + retomada |
| Modelos gratuitos mudam ou saem do catálogo | `OPENROUTER_MODEL` | Resposta diferente ou 404 | Slug por variável; cache preserva a avaliação feita; registrar o slug em `rag_metricas.csv` |
| Modelo de raciocínio pode gastar `max_tokens` pensando e devolver conteúdo vazio | `llm.gerar` | Respostas vazias | Detectar sem_citacao; raciocínio desligado no Nemotron; esforço `low` e max_tokens=4000 no GLM (T1). A nova configuração muda geracao_id e execucao_id, sem reaproveitar a avaliação/revisão antiga |
| Prompt injection dentro do excerto | `montar_prompt` | Resposta desviada | Baixo (fonte é jurisprudência oficial); documentos ficam no prompt do usuário, delimitados, e as regras no prompt de sistema |
| Precisão das citações depende de gabarito incompleto | métrica | Subestima a qualidade | Reportar `pct_citacoes_nao_julgadas` e a revisão manual |

---

## Tech Decisions

| Decision | Choice | Rationale |
| -------- | ------ | --------- |
| Recusa | Igualdade integral após normalizar caixa e espaços | Texto adicional impede classificar uma resposta como recusa |
| Fallback | Uma tentativa no atendimento, desabilitado na avaliação | Resiliência sem contaminar a comparação entre modelos |
| Cache | Arquivo por hash de modelo efetivo, prompts e parâmetros | Mudar a geração invalida o cache; escrita atômica por os.replace |
