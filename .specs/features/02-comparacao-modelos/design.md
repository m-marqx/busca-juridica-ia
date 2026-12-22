# 02 — Comparação de modelos — Design

**Spec**: `.specs/features/02-comparacao-modelos/spec.md`
**Context**: `.specs/features/02-comparacao-modelos/context.md`
**Status**: Implementado e verificado (2026-12-22, `validation.md`). Notas da T14 atribuídas por LLM (Claude Opus 5.6) e revisadas pelo autor

Decisões ativas respeitadas: AD-001 (Jina só como comparação), AD-003 (tabela por modelo), AD-004 (mesmo caminho de busca), AD-005 (RRF em Python), AD-006, AD-007, AD-010 (Jina v4 em 1.024 dimensões).

---

## Architecture Overview

```mermaid
graph TD
    subgraph Geração de embeddings
      CO[Colab/Kaggle ou máquina local<br/>embeddar --modelo bge-m3] --> PQ1[bge-m3.parquet]
      JN[API Jina<br/>embeddar --modelo jina --confirmar] --> PQ2[jina.parquet]
      LO[embeddar --modelo e5-base] --> PQ0[e5-base.parquet]
      AUTO[Comparação CPU e GPU local] --> CO & LO
    end
    PQ0 & PQ1 & PQ2 -->|ingerir --modelos| PG[(emb_e5_base / emb_bge_m3 / emb_jina<br/>+ modelo_emb)]
    PG --> LX[busca.lexical]
    PG --> DN[busca.densa]
    LX & DN --> RRF[busca.rrf → busca.hibrida]
    BM[bm25.BM25Ref<br/>bm25s] --> AV
    LX & DN & RRF --> AV[avaliacao.avaliar]
    AV --> M[metricas.csv]
    AV --> L[latencia.csv]
    AV --> H[hnsw_recall.csv]
    AV --> C[comparacao.md]
    ART[artigo.csv<br/>transcrito do artigo] --> C
```

---

## Code Reuse Analysis

| Component | Location | How to Use |
| --------- | -------- | ---------- |
| Registro de modelos | `src/projeto_b/modelos.py` (feature 01) | Acrescentar `bge-m3` e `jina` |
| Cache parquet com identidade e sha1 do texto | `src/projeto_b/embeddings.py` (feature 01) | Reusar validação de metadados antes dos vetores; Jina entra como outro codificador |
| `busca.lexical` / `busca.densa` | `src/projeto_b/busca.py` | Base da híbrida; `densa` ganha parâmetro `ef_search` por modelo |
| `avaliacao.metricas` | `src/projeto_b/avaliacao.py` | Acrescentar `Judged@10` do `ir_measures` |
| `db.criar_tabela_emb` | `src/projeto_b/db.py` | Criar `emb_bge_m3`, `emb_jina` |

---

## Components

### modelos (modificado)

- Novas entradas:
  - `bge-m3`: `provedor="local"`, `hf_id="BAAI/bge-m3"`, revisão fixada `5617a9f61b028005a4858fdac845db406aefb181`, sem prefixos, `dim=1024`, `max_tokens=8192`.
  - `jina`: `provedor="jina"`, `hf_id=None`, `modelo_id` lido de `JINA_MODEL` em tempo de execução, `dim=1024` (enviada em `dimensions`, AD-010), `max_tokens=None` (relatório de truncamento usa o campo `usage` e marca "n/d").
- `EF_SEARCH: dict[str, int]` — padrão por modelo, gravado à mão a partir da medição da T13. O comando `avaliar --hnsw` imprime o valor escolhido e não altera o código.
- `modelo_id(slug)` devolve o `hf_id` dos locais e o `JINA_MODEL` do momento da chamada na Jina.

### jina (novo)

- **Purpose**: Cliente mínimo do endpoint de embeddings.
- **Location**: `src/projeto_b/jina.py`
- **Interfaces**:
  - `codificar(textos: list[str], task: str) -> tuple[np.ndarray, int]` — retorna vetores e tokens usados
  - `estimar(trechos: list[Trecho], amostra=200, semente=42) -> int`
- **Notas**: `httpx` com timeout de 60 s; lote de 64 textos; retry em 429/5xx com espera 1, 2, 4, 8, 16 s; `Authorization: Bearer $JINA_API_KEY`; nunca loga a chave. Toda requisição envia `dimensions=1024` (AD-010), e os vetores devolvidos são conferidos em quantidade, dimensão, finitude e norma. Cada lote concluído é persistido por substituição atômica do parquet, com a identidade de codificação, antes de iniciar o seguinte.
- **Tolerância da norma**: 0,01 na Jina. Os modelos locais usam 0,001.
- **Vetores não determinísticos**: a API devolve vetores ligeiramente diferentes para o mesmo texto (cosseno de 0,9999 entre duas chamadas, em 64 trechos). Entre execuções, a Jina variou até 0,2 ponto no nDCG@10 e 1,1 no MRR@10. As métricas dos modelos locais são idênticas.
- **Limite de tokens por minuto**: a chave usada na T12 aceita 100.000 tokens por minuto, e cada lote tem cerca de 32 mil. Depois de uma pausa, três lotes seguidos enchem o minuto, e a espera necessária pode passar dos 31 s das cinco tentativas. O comando então sai com erro, com os lotes gravados, e precisa ser repetido. A geração da T12 rodou por um script fora do repositório que chama este mesmo código e espaça os lotes a 97 mil tokens por minuto. Incluir esse ritmo no cliente fica como melhoria.
- **Dependencies**: `httpx`

### embeddings (modificado)

- `importar(slug, trechos, cache)` lê só o cache e recusa o incompleto. É o caminho da Jina na ingestão.
- `gerar(slug, trechos, cache, dispositivo="auto", regenerar=False, batch_size=32)` valida a identidade, resolve os textos pendentes e só então seleciona o dispositivo dos modelos locais. Jina segue o cliente remoto, fora da comparação.
- A instância local é identificada pelo modelo e dispositivo. O dispositivo escolhido não muda a identidade dos vetores, desde que a configuração numérica seja a mesma. A consulta permanece em CPU. Os relatórios de truncamento vão para `data/resultados/`.
- Jina grava `modelo_id=JINA_MODEL`, `revisao=null` (provedor remoto sem revisão dos pesos exposta), dimensão pedida (1.024) e tasks/normalização/truncamento nos metadados do próprio parquet. O total de tokens gastos fica no metadado `projeto_b.tokens` do parquet, que é a fonte. `data/resultados/jina_uso.json` (`modelo`, `dim`, `trechos`, `tokens`) é uma cópia legível, e os tokens da estimativa não entram. Validar dimensão de todos os vetores; a checagem de origem funciona sem PostgreSQL. `--regenerar --confirmar` inicia um cache da nova identidade; após interrupção, retomar sem `--regenerar` para preservar os lotes novos.

### Escolha de dispositivo para geração local (RF03)

1. **Entrada.** Em `auto`, ignorar a calibração se nada falta. Para medir sob demanda, `embeddar --modelo <slug> --comparar-dispositivos` usa o corpus até com cache completo, sem ingerir, chamar a Jina ou alterar o parquet. Recusar a combinação com modo manual ou regeneração. Sem amostra, encerrar sem gravar decisão.
2. **Amostra.** Ordenar os textos distintos por hash, sortear sem reposição até 32 com semente 42 e preparar uma lista imutável. Usar a mesma lista em ambos os dispositivos, com a revisão e os parâmetros da geração real. Não recuperar vetores pré-calculados. O comparativo começa pela CPU.
3. **Medição.** Carregar um dispositivo por vez fora do cronômetro. Descartar um aquecimento, cronometrar três codificações da lista inteira com relógio monotônico e retornar os vetores à memória da CPU. Sincronizar CUDA nas fronteiras. Conferir quantidade, dimensão, finitude e normalização. Uma execução CPU inválida interrompe a comparação. Testar suporte do runtime e operação real de CUDA antes das rodadas GPU. Descartar medições GPU incompletas ou inválidas.
4. **Regra.** Calcular mediana dos tempos, vazão = N / mediana em segundos e aceleração = mediana CPU / mediana GPU. Preferir GPU só com mediana válida estritamente menor. Empate favorece CPU. Sem GPU utilizável, executar em CPU, registrar o motivo e deixar métricas GPU e aceleração nulas.
5. **Persistência.** Salvar atomicamente em `data/cache/dispositivos/` a versão do protocolo, identidade de codificação, lote, precisão, CPU, GPU, driver, versões do runtime, hash da amostra, quantidade, tempos, medianas, vazões, razão e preferência. Reutilizar decisão apenas para a mesma configuração e hardware. Mudança de modelo, lote, hardware ou runtime exige nova comparação. Falha transitória não substitui uma decisão válida nem impede testar de novo quando CUDA voltar.
6. **Geração.** Respeitar a preferência CPU sem nova tentativa CUDA no lote. Se a preferência for GPU, conferir suporte e memória com uma operação real antes de gerar. Em falha específica de CUDA, liberar o modelo GPU, refazer o bloco não concluído em CPU e continuar em CPU. Preservar checkpoints e registrar preferência, dispositivo efetivo e motivo da troca. Propagar outros erros. O modo manual afeta uma única execução.

**Limites conhecidos.** Uma GPU que passa na verificação e falha na medição é testada de novo a cada geração em `auto` com textos pendentes. Não há limite mínimo de memória: a falta de memória aparece como falha de CUDA e leva à CPU.

O ambiente padrão de instalação e CI continua aceitando CPU apenas. Documentar a instalação opcional de uma distribuição PyTorch com CUDA compatível. Uma GPU detectada pelo sistema operacional pode não ser utilizável pelo runtime.

### db / ingestao (modificados)

- `modelo_emb` registra permanentemente a identidade da tabela e tem um sinalizador `disponivel` independente. A identidade reproduz os metadados validados do parquet.
- `ingerir --modelos a,b,c` valida cache → configuração atual → identidade já publicada no banco, nessa ordem. Para modelos locais, calcula faltantes antes da transação; para Jina, exige parquet completo e não chama a API.
- `ingerir(..., substituir_modelo=False)`: divergência com a identidade já publicada falha por padrão. A flag `--substituir-modelo` autoriza substituir tabela/índice e metadados dos modelos solicitados cuja identidade mudou, após validar os caches completos; todas as mudanças usam a transação única da feature 01. Uma falha preserva a tabela e metadados anteriores, inclusive quando a dimensão muda.
- Publicar `disponivel=true` só após validar todos os trechos. Invalidação na sincronização altera a linha para `false` sem apagar a origem. Para a mesma identidade, completar e reativar na transação. Com identidade diferente ou tabela existente sem origem comprovada, bloquear a ingestão comum e reconstruir integralmente com `--substituir-modelo`. Um erro restaura tabela, índice, identidade e disponibilidade anteriores. Só a ausência simultânea de tabela e registro caracteriza primeira carga.
- API e avaliação consultam por requisição o registro ativo, tabela e compatibilidade da configuração, com `db.motivo_indisponivel(conn, slug)` (duas consultas pequenas). `busca.densa` levanta `db.ModeloIndisponivel` com esse motivo, e a híbrida o propaga. Se a base já tiver `modelo_emb`, migrar o esquema sem descartar identidades e só habilitar registros com cobertura verificada.

### busca (modificado)

- **Interfaces novas**:
  - `rrf(listas: list[list[str]], k: int = 60) -> list[tuple[str, float]]`
  - `hibrida(conn, consulta, modelo, k=10, n_lex=100, n_densa=100, k_rrf=60) -> list[Resultado]`
    - `ValueError` se `k` for negativo ou maior que `n_lex` ou `n_densa`. A densa agrega no máximo `N_TRECHOS = 300` trechos, então `n_densa` acima de 300 não traz mais documentos
  - `densa(..., ef_search: int | None = None)` — `None` usa `EF_SEARCH[modelo]`
  - `densa_trechos(conn, vetor, modelo, n, exata, ef_search)` retorna os IDs de trechos. Para cada consulta utilizar o mesmo vetor e corpus estável. Abrir transações separadas para a referência (`SET LOCAL enable_indexscan = off`) e o caminho aproximado (índice habilitado, `ef_search` local). Encerrar cada transação antes da próxima tentativa. Recusa uma conexão com transação aberta, sem encerrá-la.
  - `plano_trechos(...)`, com os mesmos argumentos, devolve o plano (`EXPLAIN`) da mesma consulta
- `sql/busca_densa.sql` tem três partes: ajustes da transação, vizinhos mais próximos e busca por documento. A densa embute a segunda, então o recall mede a mesma consulta que a busca usa.
- Os ajustes incluem `plan_cache_mode = force_custom_plan`, local à transação. O psycopg prepara a consulta depois de cinco execuções, e o PostgreSQL pode reutilizar um plano genérico feito com os ajustes de outra transação. Em um teste, o `EXPLAIN` mostrava o HNSW e só 2 de 15 buscas aproximadas o usavam, o que daria um recall falso de 1,0. O custo é um planejamento por busca.

### bm25 (novo)

- **Purpose**: BM25 de referência em memória.
- **Location**: `src/projeto_b/bm25.py`
- **Interfaces**:
  - `construir(docs: DataFrame, cache: Path) -> BM25Ref` — reaproveita índice somente quando corpus, tokenização e parâmetros de pontuação têm a mesma identidade
  - `BM25Ref.buscar(consulta: str, k=10) -> list[Resultado]`
- **Notas**: construir com `bm25s.BM25(k1=1.2, b=0.75, method="lucene")`. O [artigo, seção 4.1.3](https://arxiv.org/html/2503.08379v1#S4.SS1.SSS3) fixa k1 e b; o [bm25s](https://github.com/xhluca/bm25s/blob/main/bm25s/__init__.py) usa k1=1.5 por padrão. Tokenização e variante não comprovadas no artigo são documentadas como escolhas do projeto, não como reprodução exata. O cache inclui a configuração de tokenização/pontuação; alterar stopwords, stemming, variante, k1 ou b exige reconstrução.
- **Escolhas de tokenização**: minúsculas, forma Unicode NFC, acentos preservados, termos de um caractere mantidos, sem stemming, e as 207 stopwords do `bm25s` em português, que incluem "não". O README as separa do que o artigo confirma.

### avaliacao (modificado)

- `avaliar(configs=None, modelos=None, hnsw=False, relogio=time.perf_counter, revisao=False)` aceita a seleção de `--modelos`, que se aplica também ao recall, à latência e à revisão. Sem a opção, considerar os modelos disponíveis. A seleção local exclui a Jina antes de qualquer inicialização do provedor.
  - roda (lexical, -), (bm25, -) e, para cada modelo selecionado, disponível e compatível, (densa, m) e (hibrida, m)
  - acrescenta `Judged@10` ao CSV. O divisor é o número de documentos devolvidos quando são menos de 10; ranking vazio e consulta fora do gabarito contam como 0
  - com a Jina carregada e as variáveis ausentes, pula o modelo e avisa
  - calcula percentis com interpolação linear
  - usa a conversão por `-posicao` da feature 01 para todos os rankings, inclusive BM25 e RRF; não duplica lexical/BM25 por modelo (`(2 + 2 × M) × 3` linhas)
  - mede latência (aquecimento de 10 consultas descartado; `time.perf_counter` em volta da função de busca, incluindo codificação da consulta)
  - no `--hnsw`, o aquecimento descartado é a passada inteira de consultas em cada configuração. Com só 10, a primeira configuração de cada modelo pagava a leitura do índice em disco (p95 de 83 ms no e5-base e 226 ms no bge-m3 com `ef_search` 40, contra 12 a 15 ms com o cache quente). Com o cache quente, a latência quase não muda com o `ef_search`: o iterative scan continua até juntar os 300 trechos e lê praticamente as mesmas páginas nos quatro valores
  - `--hnsw` mede a interseção dos IDs dos trechos dividida pelo tamanho do top 300 exato, inclusive quando o corpus é menor. Para cada modelo e `ef_search` em {40, 100, 200, 400}, conferir os planos das consultas efetivas com `EXPLAIN (FORMAT JSON)` fora do cronômetro, na transação e com os parâmetros da respectiva busca. Exigir o índice HNSW da tabela e do modelo corretos no caminho aproximado e ausência de índice vetorial na referência. Não publicar nem escolher `EF_SEARCH` se faltar um plano válido. Na grade completa, usar a regra de RF09.4.
  - `--revisao` escolhe o par pela média não arredondada de Judged@10, ordena IDs antes do sorteio por grupo e grava um manifesto com as 20 consultas, inclusive as que têm zero itens. `revisao_id` é o hash do JSON canônico do par, parâmetros, identidades do corpus e gabarito, semente, amostra e top 10 ordenado por consulta. Usar subdiretório próprio e preservar as notas pela chave da spec. Validar as linhas contra o manifesto antes de calcular as proporções.
    - o `revisao_id` depende só do par escolhido, não dos outros modelos da rodada. O top 10 que entra no hash é o das 20 consultas sorteadas
    - o CSV existente é só lido, nunca regravado. O novo sai com `;` e BOM, para abrir no Excel em português; a leitura aceita também `,`, arquivo sem BOM e notas como `2,0`
    - o CSV não tem o texto da consulta, porque a spec fixa as colunas. O texto está em `manifesto.json`, em `amostra[].texto`
    - "consultas avaliadas" são as que têm itens e nenhum pendente
    - as notas da revisão publicada (`r4e3a9dde117b29bd`, 184 itens, 40,2% positivas) foram atribuídas por um LLM (Claude Opus 5.6) em 2026-12-22, a pedido do autor, e depois revisadas pelo autor, que mudou algumas. São independentes das notas do JurisTCU (GPT-4 com revisão de especialista) e não entram nas métricas
  - grava os relatórios em `data/resultados/`. Lê `results/artigo.csv` para compor `comparacao.md`. A CLI nunca sobrescreve as referências em `results/`. Tudo é gravado no fim: uma falha no meio preserva os relatórios anteriores.
  - cada execução reescreve `avisos.txt`. Os avisos do HNSW e da revisão só aparecem quando a execução usa `--hnsw` e `--revisao`, então a versão publicada sai de uma única execução com as duas opções. A última linha de `results/avisos.txt`, com a origem das notas, é escrita à mão: o código não sabe quem preencheu o CSV, e a linha precisa ser reposta a cada publicação
  - sem `artigo.csv`, o aviso vai para `comparacao.md` e para `avisos.txt`. Um `artigo.csv` sem as colunas esperadas interrompe antes de medir

### Artefatos de análise

- `results/artigo.csv` — `metodo, grupo, metrica, valor`, com as 168 células das Tabelas 5 (G1), 6 (G2) e 7 (G3) do artigo (arXiv:2503.08379v2): 14 experimentos × 4 métricas × 3 grupos. Extraído do HTML do arXiv e conferido com o PDF, sem estimativas. A escala (× 100, uma casa) é a mesma dos nossos relatórios.
- `notebooks/gerar_embeddings_colab.ipynb`, `notebooks/analise_erros.ipynb`.
- Publicar em `results/` apenas cópias revisadas de tabelas agregadas, gráficos, avisos sem conteúdo do corpus e metadados técnicos. Excluir revisões, respostas brutas, exemplos reais, credenciais e outputs de notebooks. O `.gitignore` ignora `results/*` e libera uma lista explícita: todo arquivo novo em `results/` precisa entrar nela. Verificar no CI da feature 04.

---

## Data Models

```sql
CREATE TABLE IF NOT EXISTS modelo_emb (
  slug      text PRIMARY KEY,
  modelo_id text NOT NULL,     -- hf_id ou JINA_MODEL
  dim       int  NOT NULL,
  identidade jsonb NOT NULL,  -- persiste mesmo se a cobertura ficar incompleta
  disponivel boolean NOT NULL DEFAULT false,
  gerado_em timestamptz NOT NULL DEFAULT now()
);
```

```text
data/resultados/metricas.csv     modo, modelo, grupo, n_consultas, P@10, R@10, MRR@10, nDCG@10, Judged@10
data/resultados/latencia.csv     modo, modelo, n, p50_ms, p95_ms
data/resultados/hnsw_recall.csv  modelo, ef_search, recall_medio, recall_min, p95_ms_indice, p95_ms_exata
results/artigo.csv       metodo, grupo, metrica, valor
data/revisoes/julgados/<revisao_id>/manifesto.json
data/revisoes/julgados/<revisao_id>/revisao_julgados.csv  revisao_id, consulta_id, grupo, posicao, documento_id, enunciado, nota_manual
```

---

## Error Handling Strategy

| Error Scenario | Handling | User Impact |
| -------------- | -------- | ----------- |
| `JINA_API_KEY`/`JINA_MODEL` ausente | Erro antes de qualquer chamada | Exit ≠ 0 nomeando a variável |
| Jina 429/5xx | Retry exponencial ×5; depois sai, com os lotes anteriores já gravados | Exit ≠ 0; rodar de novo retoma |
| Jina 401/403 | Sem retry | Exit ≠ 0, "chave Jina inválida" |
| Dimensão devolvida pela Jina ≠ 1.024 ou norma não unitária | Falha definitiva, sem gravar o lote | Exit ≠ 0 com a dimensão recebida |
| Dimensão > 2.000 | Erro antes de criar tabela | Pede modelo/dimensão menor |
| Tabela ausente, inativa ou sem metadados | `avaliar` pula e avisa. Tabela órfã exige reconstrução explícita | Linhas ausentes e aviso |
| Parquet sem identidade ou divergente da configuração | Erro antes de usar vetores, inclusive sem banco | Pede `embeddar --modelo jina --regenerar --confirmar` |
| Identidade validada divergente de `modelo_emb` | Busca/ingestão normal rejeitam; substituição só com flag explícita | Pede `ingerir --modelos jina --substituir-modelo` após regeneração |
| Cache Jina incompleto | Ingestão rejeita, sem chamar API | Pede completar `embeddar --modelo jina --confirmar` |

---

## Risks & Concerns

| Concern | Location | Impact | Mitigation |
| ------- | -------- | ------ | ---------- |
| Corpus pode ter milhões de tokens e consumir boa parte do saldo da conta paga da Jina | `jina.estimar` | Geração incompleta | Estimativa + `--confirmar`; retomada; endpoint batch como ideia adiada |
| Latência da Jina inclui rede | `avaliacao` latência | Comparação injusta com modelos locais | Coluna reportada, mas fora do RNF02 (AD-001) |
| CUDA ausente ou memória insuficiente | geração local | Menor vazão | Continuar em CPU a partir do último bloco confirmado e registrar a ocorrência |
| BM25 do artigo pode usar outra tokenização | `bm25.py` | Diferença atribuída ao método errado | Ler a seção de métodos; documentar a diferença |
| `ir_measures` `Judged` conta documentos julgados com qualquer nota | `avaliacao.metricas` | Interpretação errada | Teste com caso conhecido incluindo nota 0 julgada |

---

## Tech Decisions

| Decision | Choice | Rationale |
| -------- | ------ | --------- |
| Cliente Jina | `httpx` direto, sem SDK | Um endpoint; menos dependências |
| Slug Jina fixo | `jina` + identidade no parquet e em `modelo_emb` | Origem verificável sem banco; troca explícita e atômica |
| Recall do HNSW | Nível de trecho, não de documento | Mede o índice, não a agregação |
