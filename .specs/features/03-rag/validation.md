# Validação da feature 03-rag (T1–T9, T11)

**Data**: 2026-12-22 (rodadas 1, 2 e 3, e conferência de dados do modelo reserva)
**Spec**: `.specs/features/03-rag/spec.md` (com `design.md`, `tasks.md` e AD-002, AD-004, AD-007, AD-008 e AD-011 de `.specs/STATE.md`)
**Intervalo**: `7042a45..8f802dd` (rodada 1 até `5d7e557`; rodada 2 em `5d7e557..db9c153`; rodada 3 em `db9c153..923358b`; conferência de dados em `923358b..8f802dd`) em `src/`, `tests/`, `results/`, `README.md`, `.env.example`, `.gitignore`, `pyproject.toml` e `uv.lock`. O merge `b579d07` traz o commit `7683582` da feature 02, que está fora do escopo.
**Verificador**: subagente independente (autor ≠ verificador), com a regra "evidência ou zero"

**Rodadas**:
- Rodada 1, em `5d7e557`: ✅ PASS, com três observações e sete lacunas de precisão da spec.
- Rodada 2, em `db9c153`: ❌ FAIL por um teste que falta. As observações foram tratadas. A spec passou a citar o HTTP 408, que o código trata certo, mas nenhum teste usa esse status, e o mutante correspondente sobreviveu.
- Rodada 3, em `923358b`: ✅ PASS. O commit só acrescenta 408 à lista de status de um teste, e o mutante que sobreviveu na rodada 2 agora morre.
- Conferência de dados, em `8f802dd`: ✅ Sem mudança em código nem testes. O usuário trocou o modelo reserva (AD-014), e a linha nova confere com as respostas. Duas frases do `STATE.md` precisam de ajuste; ver "Modelo reserva". O gate e o sensor não foram repetidos: o gate dos 820 testes neste commit é do orquestrador.

**Atualização depois do veredito (2026-12-22)**, feita pelo orquestrador, sem nova passada do verificador e sem mudança de código: o autor preencheu as 30 notas da T10, o que fecha os itens marcados abaixo como pendentes. Resultado em `results/rag_metricas.csv`: 76,7% fiéis e 66,7% com citações corretas. A origem das notas está na T10 de `tasks.md`.

## Veredito: ✅ PASS

Nenhum defeito foi encontrado no código nem nos dados publicados. A única lacuna de teste, da rodada 2, está fechada, e nenhum mutante válido continua vivo.

| Parte | Resultado |
| ----- | --------- |
| Critérios de aceite | 33 de 33 com evidência no código e nos testes |
| Casos de borda | 5 de 5 |
| Gate de build em `923358b` | exit 0: 820 testes passam (537 unitários e 283 de integração), 0 pulados, `ruff check` e `ruff format --check` sem erros. A feature 02 terminou com 486, então são 334 a mais |
| Sensor, somando as três rodadas | 178 mutantes válidos, 178 mortos |
| Dados publicados | Linhas `ea164064d6cb0218f` e `e34771321071ba68a` recalculadas com código próprio: iguais |

**Pendente, sem contar como falha:**

- **T10, passo humano:** as notas das 30 respostas. A planilha existe, com 30 linhas e notas vazias.

---

## Tarefas

| Tarefa | Commit | Situação |
| ------ | ------ | -------- |
| T1 variáveis do OpenRouter | `5a75147` | ✅ |
| T2 cliente LLM | `2e91c82` | ✅ |
| T3 prompt | `61dcd0a` (+ `4ad7a5e`, que troca os marcadores do texto original) | ✅ |
| T4 análise da resposta | `84e9719` | ✅ |
| T5 métrica das citações | `18d2d39` | ✅ |
| T11 consulta na GPU | `1d02944` | ✅ |
| T6 `rag.responder` | `4ad7a5e` | ✅ |
| T7 `avaliar-rag` | `f1798d9` (+ `07b43b6`) | ✅ |
| T8 revisão manual | `33c7788` (+ `957c7a0` e `e82ffa7`) | ✅ |
| T9 avaliação real | `5d7e557` (principal) e `8f802dd` (reserva) | ✅ |
| T10 revisão humana | — | ⏳ Passo do usuário |
| Respostas à rodada 1 | `e82ffa7`, `eb342c4` e `db9c153` | ✅ |
| Teste pedido na rodada 2 | `923358b` | ✅ |

Só as caixas da T10 estão desmarcadas, o que confere com o estado real.

---

## Critérios de aceite

Nas tabelas, `I/` é `tests/integration/` e `U/` é `tests/unit/`.

### P1 Resposta citada ou recusa (RF11)

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | Até 5 documentos por `densa` com bge-m3, k = 5 e GPU; híbrida e e5-base explícitas; numeração de 1 a N na ordem da busca; excerto de até 300 palavras; `[3]` do texto vira `(3)` | `I/test_rag_responder.py:213-236`: `campos == {"consulta", "modelo", "k": 5, "dispositivo": "cuda"}` nas 4 combinações; `:88-128`: ordem diferente da do SQL e da dos ids; `U/test_rag_prompt.py:21-34` (bloco inteiro), `:37-43` (299, 300 e 301), `:54-75` (metadado ausente), `:78-101` (marcadores) | ✅ |
| 2 | Prompt de sistema: só os documentos, citar `[n]`, recusar com a frase exata | `U/test_rag_prompt.py:110-121`: frase literal da spec e as três instruções | ✅ |
| 3 | Todos os campos de `RespostaRAG` | `I/test_rag_responder.py:100-118`: igualdade do objeto inteiro, com `Citacao` completa, `documentos`, `modelo_llm` e `uso` | ✅ |
| 4 | `[1]`, `[01]`, `[1, 2]` e `[1][2]`; valida `1..N`; conta cada ocorrência inválida | `U/test_rag_analise.py:25-51`, `:58-59`: `[7, 7]`, `[0]` e `[7]` dão 4 inválidas; `:76-81` | ✅ |
| 5 | Só a igualdade integral normalizada é recusa | `U/test_rag_analise.py:84-111`: 5 variações aceitas e 7 alterações recusadas, entre elas a frase com `[1]` no fim | ✅ |
| 6 | Sem citação válida e sem recusa: `sem_citacao = true` | `U/test_rag_analise.py:114-116`, `:36`; `I/test_rag_responder.py:148-163` | ✅ |
| 7 | Busca vazia: recusa sem chamar o LLM | `I/test_rag_responder.py:166-188`: `== _recusa_sem_llm(...)`, com `modelo_llm = None` e o LLM proibido | ✅ |

### P1 Consulta codificada na GPU (RF11, AD-011)

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | CUDA utilizável: GPU, com o mesmo modelo, revisão, precisão e prefixo | `U/test_embeddings.py:638-649`: `textos_gpu == [["query: um"], ...]` e CPU sem uso; `U/test_embeddings.py:587-610` (revisão e precisão iguais nos dois dispositivos, teste anterior); `I/test_rag_responder.py:244-271` | ✅ |
| 2 | CUDA ausente ou reprovada: CPU, sem erro | `U/test_embeddings.py:663-673` | ✅ |
| 3 | Falha da GPU: mesma consulta na CPU, memória liberada, CPU até o fim; outro erro é propagado | `U/test_embeddings.py:676-692` (carga), `:695-716` (2ª consulta, `vivas_ao_liberar == [0]`), `:719-740` (propagação) | ✅ |
| 4 | Uma verificação e uma carga por modelo; dispositivo e motivo impressos nesse momento | `U/test_embeddings.py:638-649`: `verificacoes == 1`, `len(gpus) == 1` e a linha exata; `:743-760` (por modelo), `:763-785` (threads) | ✅ |
| 5 | Sem pedido, CPU; `revisao_id` da feature 02 não muda | `U/test_embeddings.py:788-795`; `I/test_busca_densa.py:144-166`; `I/test_busca_hibrida.py:163-184`; `I/test_revisao.py:421-446`: `re9ccee000d1588a6` e `r24220b5cf5708cb7` fixos | ✅ |
| 6 | Na Jina, a opção não tem efeito | `U/test_embeddings.py:798-812`: 0 verificações e nada impresso | ✅ |

### P1 Cliente LLM (RF11, AD-002)

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | `LLMIndisponivel` com o nome da variável; o reserva sozinho não exige a do principal | `U/test_llm.py:160-183`; `I/test_avaliar_rag.py:465-481`, `:517-543` | ✅ |
| 2 | Mesma combinação sai do cache; qualquer campo muda a chave; cache sem metadados é ignorado | `U/test_llm.py:269-298` (arquivo inteiro), `:301-334` (7 campos e a versão), `:340-366` (8 campos, ausentes ou diferentes) | ✅ |
| 3 | 429, 5xx, timeout ou conexão: uma tentativa no reserva, se permitido | `U/test_llm.py:469-491`: 18 falhas, com e sem permissão; `:505-517`; `:520-531`: outros 4xx não trocam de modelo | ✅ |
| 4 | Falha dupla: status da última tentativa, `None` em timeout | `U/test_llm.py:534-544`: `(503, 503), (401, 401), (timeout, None)` depois de um 429 | ✅ |
| 5 | Chave fora de logs, erros e cache | `U/test_llm.py:565-614`: mensagem, traceback encadeado, logs em DEBUG, stdout, stderr e arquivo | ✅ |
| 6 | Resposta do reserva só na identidade dele | `U/test_llm.py:389-404` | ✅ |
| 7 | ≥ 4 s entre tentativas, com o reserva; cache não espera; SDK sem retries | `U/test_llm.py:620-664`: `inicios == [1000, 1004, 1008]`; `:667-687` (threads); os pedidos passam pelo SDK real, então um retry apareceria | ✅ |
| 8 | Só `:free`, conferido antes do cache e da API | `U/test_llm.py:186-256`: 9 identificadores inválidos, sem cache consultado e sem pedidos; reserva paga em `:224-232` | ✅ |
| 9 | Parâmetros de cada modelo tentado; explícitos têm prioridade | `U/test_llm.py:410-431`: reserva GLM com 4.000 tokens e `effort: low` | ✅ |
| 10 | HTTP 200 com `error`, sem `choices` ou com `finish_reason = "error"` é falha, sem cache | `U/test_llm.py:442-491`: status 429, 502, 503 ou `None`, e `_arquivos(tmp_path) == []`; outros 4xx em `:520-531`: 400, 401, 404, 408, 428, 430 e 499, por status HTTP e no corpo | ✅ |

### P1 Avaliação (RF12)

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | Slug fixo, 50 + 10 perguntas, sem fallback, gravação à medida que chega | `I/test_avaliar_rag.py:73-133` (objeto JSONL inteiro), `:136-151` (`gravadas == [IDS[:n] ...]`), `:484-494` (outro modelo é rejeitado), `:497-514` (`modelo_llm = None` na recusa sem LLM) | ✅ |
| 2 | Precisão = relevantes ÷ válidas × 100, só no G3; `null` sem citações | `U/test_rag_metricas.py:34-71`: 50,0 e `None`; `I/test_avaliar_rag.py:195-202`: célula vazia | ✅ |
| 3 | Colunas da spec, `x/10`, custo 0, linha só no fim e sem duplicar | `I/test_avaliar_rag.py:176-192`: bytes exatos do CSV; `:215`; `:295-308` | ✅ |
| 4 | 429: exit 2 e mensagem; timeout ou 5xx: exit 1 e outra mensagem; progresso mantido | `I/test_avaliar_rag.py:205-248`: as duas mensagens literais e 2 linhas gravadas; o 404 cobre os outros erros da API, com a causa na linha anterior | ✅ |
| 5 | `execucao_id` depende de cada parte da identidade; retomada sem duplicar | `I/test_avaliar_rag.py:375-412`: 11 mudanças, cada uma com execução nova; `:218-226`, `:261-273`; dispositivo fora em `:415-432` | ✅ |
| 6 | Intervalo no cliente, sem limitar o cache | `U/test_llm.py:620-664`; `I/test_avaliar_rag.py:298`: o avaliador não dorme | ✅ |

### P1 Revisão manual (RF12)

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | 30 do G3 com semente 42, colunas da spec, UTF-8 com BOM e `;`; `.md` com os documentos; notas e outras execuções preservadas | `I/test_rag_revisao.py:92-119` (ids fixos e cabeçalho em bytes), `:153-195` (`.md` inteiro), `:280-342` | ✅ |
| 2 | Percentuais sobre as linhas preenchidas da mesma execução; nota de citação em resposta sem citação fora do percentual; valor inválido para sem alterar arquivos | `I/test_rag_revisao.py:122-150`: 5/7 = 71,4 e 1/3 = 33,3; `:235-248`: recusa com nota `s` e outra com `n` dão 0,0, e não 50,0; `:391-437`: 6 erros, com CSV igual e nenhum derivado; `:446-469` | ✅ |
| 3 | Conteúdo só em `data/`; `results/` com agregados | `I/test_rag_revisao.py:119`; `I/test_avaliar_rag.py:129-133`; `.gitignore:7`, `:14-24`; busca de vazamento em "Dados publicados" | ✅ |

### P2 Modelo reserva

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | `--modelo-llm fallback` usa só o reserva e publica a linha dele | `I/test_avaliar_rag.py:465-481`: `[RESERVA] * 12` e duas linhas com ids distintos. Execução real `e34771321071ba68a`: 60 respostas, todas do reserva | ✅ |

### Premissas que definem comportamento

| Premissa | Evidência | Resultado |
| -------- | --------- | --------- |
| `base_url` e SDK `openai` | `U/test_llm.py:114-136`: URL, cabeçalho e corpo inteiro | ✅ |
| Slugs por variável, validados | `U/test_llm.py:242-256`; `.env.example:17-24` | ✅ |
| Temperatura 0, 600 tokens, raciocínio desligado; exceção do GLM | `U/test_llm.py:18-19`, `:410-431` | ✅ |
| Timeout de 60 s por leitura | `U/test_llm.py:125` (valor); servidor local lento na rodada 1 (por leitura) | ✅ |
| Contexto: enunciado completo e 300 palavras do excerto | `U/test_rag_prompt.py:37-51` | ✅ |
| Dispositivo fora do `execucao_id` | `I/test_avaliar_rag.py:415-432` | ✅ |
| Denominadores, uma casa, célula vazia, tokens com cache | `U/test_rag_metricas.py:74-123`: 28,6, 42,9, 16,7 e 33,3; as respostas do cache somam | ✅ |
| Citação não julgada conta como não relevante | `U/test_rag_metricas.py:34-55` | ✅ |
| 10 perguntas fora do domínio | `U/test_rag_metricas.py:126-131`; conteúdo lido pelo verificador: nenhuma trata de controle externo | ✅ |
| A avaliação mede a busca do atendimento (AD-004) | `I/test_avaliar_rag.py:568-572` | ✅ |
| Aviso de privacidade | `README.md:139`; `.env.example:18-21` | ✅ |

### Campos gravados

| Saída | Onde o valor de cada campo é conferido |
| ----- | -------------------------------------- |
| `RespostaRAG` e `Citacao` | `I/test_rag_responder.py:100-118` |
| Linha do JSONL | `I/test_avaliar_rag.py:95-123` |
| `rag_metricas.csv` | `I/test_avaliar_rag.py:189-191`; percentuais da revisão em `I/test_rag_revisao.py:138` |
| `rag_revisao.csv` | `I/test_rag_revisao.py:98-106`, `:210-214` |
| Arquivo de cache | `U/test_llm.py:285-298`. `criado_em` só é conferido como não vazio, e a spec não pede mais |

---

## Casos de borda

- [x] Conteúdo vazio: `U/test_llm.py:139-146`; `I/test_rag_responder.py:150`.
- [x] Citação repetida uma vez, na ordem: `U/test_rag_analise.py:54-55`.
- [x] `[1, 3][2]` com dois documentos e `[3]` com um: `U/test_rag_analise.py:35-36`.
- [x] Recusa seguida de afirmação com `[1]`: `U/test_rag_analise.py:103`; no total, 9/10 em `I/test_avaliar_rag.py:184-190`.
- [x] Consulta sem nota ≥ 2 conta e vai para `avisos.txt`: `U/test_rag_metricas.py:58-63`; `I/test_avaliar_rag.py:575-595`. `avaliar` apaga essas linhas; a spec agora manda rodar `avaliar-rag` depois.

---

## Dados publicados

O verificador só leu os dados locais e o banco, este com transação em modo de leitura. Não houve chamada ao OpenRouter.

| Dado | Conferência | Resultado |
| ---- | ----------- | --------- |
| `results/rag_metricas.csv` | Citações reanalisadas a partir do texto e notas de `qrel.csv`: 162 citações válidas, 126 com nota ≥ 2 e 34 não julgadas. Dá 77,8 e 21,0; 0,0 sem citação; 0,0 de recusa no G3; 10/10; 217.733 e 8.252 tokens | ✅ Igual em todas as colunas, e igual ao arquivo local |
| Execução `ea164064d6cb0218f` | 60 linhas, 60 consultas distintas, 50 do G3 e 10 de fora; 5 documentos em cada | ✅ |
| Modelo | As 60 gerações são de `nvidia/nemotron-3.5-super-vl:free`, igual ao alvo | ✅ |
| Campos do JSONL | Citações, inválidas, recusa e `sem_citacao` recalculadas do texto | ✅ 0 divergências. Nenhum colchete fora do formato aceito, então nenhuma citação foi perdida pelo parser |
| Cache | Na rodada 1, o nome de cada um dos 65 arquivos era o sha256 da identidade, e as 60 respostas estavam nele | ✅ |
| Prompts | Só `[1]` a `[5]` entre colchetes; nenhum excerto passa de 300 palavras | ✅ |
| Intervalo | 255 s entre a primeira e a última resposta; o mínimo para 60 chamadas é 236 s | ✅ Compatível |
| GPU e CPU | Recuperação refeita nos dois dispositivos, na RTX 3070: mesmos documentos, mesma ordem, mesmos `geracao_id` e mesmo `execucao_id` nas 60 perguntas | ✅ |
| Latência no README (9,3 e 61,6 ms) | Medida de novo com o script do autor: 9,0 e 61,8 ms de p50, cosseno mínimo 1,00000000 | ✅ Compatível |
| Planilha de revisão | 30 linhas, BOM, `;`, notas vazias, amostra igual a um sorteio próprio com semente 42; `.md` com 30 seções e 150 documentos | ✅ |
| G3 sem nota ≥ 2 | Nenhuma consulta, e o `avisos.txt` local está vazio | ✅ |
| Tabela do README | Principal: 77,8%, 21,0%, 0,0%, 0,0% e 10/10. Reserva: 81,1%, 18,9%, 0,0%, 0,0% e 10/10 | ✅ Igual ao CSV |

### Modelo reserva (conferência em `8f802dd`)

`nvidia/nemotron-3-ultra-550b-a55b:free` entrou no lugar de `z-ai/glm-5.3:free`.

| Dado | Conferência | Resultado |
| ---- | ----------- | --------- |
| Linha `e34771321071ba68a` | 164 citações válidas, 133 com nota ≥ 2 e 31 não julgadas. Dá 81,1 e 18,9; 0,0 sem citação; 0,0 de recusa no G3; 10/10; 217.733 e 7.267 tokens | ✅ Igual em todas as colunas, e igual ao arquivo local |
| Execução | 60 perguntas distintas, 50 do G3 e 10 de fora; todas as gerações pelo slug alvo; nenhuma citação inválida, resposta vazia ou colchete fora do formato | ✅ |
| Contra o principal | `execucao_id` diferente; mesmos cinco documentos, na mesma ordem, nas 60 perguntas; linha do principal sem mudança | ✅ |
| Cache | 128 arquivos (65 do principal, 60 do reserva e 3 do GLM); o nome de cada um é o sha256 da identidade; cada resposta está sob o slug que a gerou | ✅ |
| Rodada incompleta do GLM, `eb611e42b32cbd74f` | 3 respostas em `data/`, nenhuma linha publicada. O log tem 12 tentativas: 11 pararam em 429 na primeira chamada, e a das 14:33 respondeu 3 | ✅ Como em `tasks.md` |
| Sondagem do GLM | O log tem 20 chamadas, das 12:45 às 13:15, todas com 429 | ✅ |
| Registro do ambiente na T9 | Os horários conferem com o cache e os logs, e o script da rodada usa a `.venv-cuda` (torch 2.16.0+cu132, conferido na rodada 1). O log do reserva guarda só as últimas linhas, então a frase sobre a GPU nessa rodada se apoia no script | ✅ |
| Planilha da T10 | 30 linhas da execução do principal, ainda sem notas | ✅ |
| Vazamento em `923358b..8f802dd` | Respostas dos três modelos, consultas, perguntas fora do domínio, enunciados, excertos e chave | ✅ Nada encontrado |

**Frases conferidas.** `spec.md`, `context.md`, `tasks.md`, `README.md` e `.env.example` estão certos. No `STATE.md`, duas frases precisam de ajuste, sem efeito no código nem nos números:

1. **AD-012, trade-off.** "Os dois modelos não são comparados com os mesmos parâmetros" valia para o par com o GLM. Com o AD-014, as duas execuções publicadas usam os mesmos parâmetros: temperatura 0, 600 tokens e raciocínio desligado.
2. **Handoff, "Completed".** "Um commit por task e um complementar na T7 e na T8" omite `e82ffa7`, segundo complemento da T8, e `eb342c4` e `923358b`, que respondem ao Verifier.

As duas frases foram corrigidas pelo orquestrador depois desta conferência, no mesmo commit que traz este relatório.

**AD-007.** Nenhuma resposta, enunciado, excerto ou consulta aparece no diff do intervalo. A busca comparou o início de cada texto e as consultas com 25 caracteres ou mais. O valor real da chave não aparece no histórico do git nem em `data/`. `git check-ignore` cobre o cache, o JSONL e a planilha. Fora do intervalo, `tests/fixtures/mini/doc.csv` (`b48e492`, feature 01) contém o texto de três consultas curtas do JurisTCU; não é lacuna desta feature.

---

## Sensor de discriminação

**Método.** Cada mutante foi aplicado em uma cópia fora do repositório, com banco próprio e só com os arquivos de teste relevantes. O trecho original precisa ocorrer uma única vez, e o arquivo mutado precisa compilar. Um mutante sem efeito passou nos testes unitários e outro nos de integração, então a cópia não gera mortes falsas. O verificador leu qual teste matou cada mutante. Nível: ampliado (P0).

**Rodada 1 (`5d7e557`): 163 válidos, 163 mortos.** As mortes continuam válidas: a única mudança em `src/` é o cálculo dos percentuais em `_revisar`, que a rodada 2 mutou de novo.

| Módulo | Mortos | Mutações |
| ------ | ------ | -------- |
| `llm` | 41 | Modelo pago ou variante dupla aceitos; principal ou alvo não validado; fallback sem permissão; 429, 500 e timeout sem fallback; 4xx com fallback; status da primeira falha; cache sem conferir a identidade; modelo, sistema ou parâmetros fora da chave; resposta do reserva na chave do principal; reserva lido do cache antes do principal; chave no erro, no texto e no cache; corte antes de mascarar; erro no corpo, `finish_reason` e `error` com `choices` ignorados; código não inteiro; intervalo de 3,9 s, contado errado, no cache ou sem trava; retries do SDK; timeout; parâmetros do principal no reserva; padrão acima do explícito; limite do GLM; raciocínio ligado; gravação não atômica; chave não exigida; modelo e tokens trocados; temperatura; reserva igual ao alvo |
| `rag` | 31 | Limites da numeração; `[0]` no último; recusa por prefixo, por conter, sem ignorar caixa ou espaços; texto vazio como recusa; inválidas deduplicadas; citações repetidas ou em ordem numérica; `sem_citacao` errado; colchetes do excerto e do enunciado; 301 palavras; numeração a partir de 0; frase alterada; vírgula não aceita; consulta na CPU; k = 6; modo ignorado; ordem do SQL; lista vazia busca de novo; LLM sem documentos; fallback fixo; parâmetros ignorados; modelo pedido no lugar do efetivo; transação aberta; e5-base como padrão; só documentos citados; recusa atribuída ao alvo |
| `avaliacao_rag` | 68 | Nota mínima 1 e estrita; denominadores da precisão, das recusas, de `sem_citacao` e da revisão; 100% sem citação; fora do domínio na precisão; tokens do G3 ou sem o cache; nota de outra consulta; arredondamento; fallback na avaliação; modelo efetivo não conferido; retomada de outra execução; linha cortada; linha inválida ignorada; códigos de saída; gabarito, documentos, geração, k, parâmetros e modelo de embedding fora da identidade; upsert; notas apagadas; sem `flush`; escrita em `results/`; avisos; métrica parcial; semente; tamanho e grupo da amostra; notas de outra execução; valor inválido aceito; BOM e separador; `.md` sem documentos; duplicada e faltante aceitas; colunas trocadas; CSV anotado regravado |
| `embeddings` | 13 | Padrão na GPU; sem prefixo; CUDA não verificada; erro comum engolido; GPU não desligada; memória não liberada; recarga por consulta; sem trava; avisos não impressos; Jina consultando a CUDA; vetor não normalizado; falha de um modelo desliga todos |
| `busca` | 4 | Dispositivo ignorado e padrão na GPU, na densa e na híbrida |
| `avaliacao` | 1 | Dispositivo dentro do `revisao_id` |
| `__main__` | 5 | Código de saída perdido; `--revisao` e `--modelo-llm` ignorados; erro não tratado; padrão `fallback` |

**Rodada 2 (`db9c153`): 15 válidos, 14 mortos nessa rodada.**

| ID | Local | Mutação | Resultado |
| -- | ----- | ------- | --------- |
| T1 | `src/projeto_b/avaliacao_rag.py:336-338` | Sem o filtro: nota de resposta sem citação conta | ✅ Morto |
| T2 | `:338` | Resposta só com citação inválida fica fora | ✅ Morto |
| T3 | `:337` | Só respostas com citação inválida contam | ✅ Morto |
| T4 | `:336` | Filtro aplicado também a `fiel` | ✅ Morto |
| T5 | `:336` | Filtro na coluna trocada | ✅ Morto |
| T6 | `:337-338` | Exige citação válida e inválida | ✅ Morto |
| T7 | `:337-338` | Só a recusa sai do percentual | ✅ Morto |
| T8 | `:341` | Denominador inclui as células vazias | ✅ Morto |
| T9 | `:341` | Conta `n` no lugar de `s` | ✅ Morto |
| T10 | `:342` | Pendentes sobre todas as linhas | ✅ Morto |
| T11 | `:342` | Pendentes sem descontar as preenchidas | ✅ Morto |
| T12 | `:334` | `S` não conta como `s` | ✅ Morto |
| T13 | `:334` | Espaços em volta não retirados | ✅ Morto |
| T14 | `:341` | Percentual como era antes de `e82ffa7` | ✅ Morto só pelo teste novo, `test_nota_de_citacao_em_resposta_sem_citacao_nao_conta` |
| P408 | `src/projeto_b/llm.py:164` | 408 passa para o reserva | ✅ Morto na rodada 3 por `test_outro_status_falha_sem_fallback[408-False]`. Sobreviveu na rodada 2 |

**Rodada 3 (`923358b`).** Só o P408 foi reaplicado, e morre. `src/` é igual ao de `db9c153`, então as outras mortes continuam válidas.

**Fora da conta:**

- **S17** (`src/projeto_b/avaliacao_rag.py:300`): `sorted(g3)` trocado por `list(g3)`. Sobreviveu e é equivalente: `_preparar` já lê as consultas com `ORDER BY id` (`:110`), e os 50 ids do G3 têm todos três dígitos, então a ordem é a mesma. O teste, com ids de 90 a 124, também mostra que a ordem do PostgreSQL usado é igual à do Python.
- **E10**: a primeira versão do mutante da Jina também mudava os modelos locais. Foi trocada pela E10b, que morre no teste da Jina.
- **Quatro mutantes sem efeito**, usados como controle: dois na rodada 1 e um em cada rodada seguinte.

---

## Lacunas

Nenhuma aberta.

A lacuna da rodada 2 (Cliente 10) foi fechada por `923358b`. `db9c153` tinha acrescentado à spec "Os outros 4xx, inclusive 408, falham sem passar para o reserva", e nenhum teste usava o 408. O código já estava certo (`src/projeto_b/llm.py:164`).

**Observações da rodada 1:**

| Observação | Situação |
| ---------- | -------- |
| `avaliar` apaga os avisos do RAG | ✅ Documentada na spec, sem mudança de código. A frase confere: `src/projeto_b/avaliacao.py:591` reescreve o arquivo, e `avaliar-rag` preserva as linhas de `avaliar` (`I/test_avaliar_rag.py:575-595`). O README não traz a ordem; é opcional, porque hoje nenhuma consulta está nesse caso |
| Nota em resposta sem citação | ✅ Fechada por `e82ffa7`. A nota sai do percentual e da contagem, e o CSV do usuário não é alterado |
| `httpx2` não declarado | ✅ Fechada por `eb342c4`. O diff de `uv.lock` só tem as duas linhas do `httpx2` no grupo de desenvolvimento, e `uv lock --check` passa |

---

## Lacunas de precisão da spec

As sete da rodada 1 foram resolvidas em `db9c153`. Cada frase nova foi comparada com o código:

| Frase nova | Evidência | Resultado |
| ---------- | --------- | --------- |
| Timeout de 60 s por leitura (spec e README) | Na rodada 1, com timeout de 2 s, um servidor local que envia um byte por segundo teve a resposta aceita depois de 6,2 s | ✅ |
| Outros 4xx, inclusive 408, sem reserva | `src/projeto_b/llm.py:164`; `U/test_llm.py:520-531`, com o 408 desde `923358b` | ✅ |
| 401 e 404 em `avaliar-rag`: código 1, mesma frase, causa na linha anterior | `src/projeto_b/avaliacao_rag.py:409-413`; `I/test_avaliar_rag.py:229-248` com 404, que segue o mesmo ramo do 401 | ✅ |
| Ids ordenados como texto antes do sorteio | `src/projeto_b/avaliacao_rag.py:300`; `I/test_rag_revisao.py:22-26`, `:101` | ✅ |
| Maiúsculas e espaços aceitos nas notas | `I/test_rag_revisao.py:125-138`; T12 e T13 | ✅ |
| Só as linhas da execução atual são conferidas | `src/projeto_b/avaliacao_rag.py:256`; `I/test_rag_revisao.py:280-297` | ✅ |
| Nota de citação em resposta sem citação fora do percentual | `src/projeto_b/avaliacao_rag.py:333-341`; `I/test_rag_revisao.py:235-248` | ✅ |
| `[01]` aceito | `U/test_rag_analise.py:33` | ✅ |
| Pergunta, tema e área entram como estão, sem marcadores nos dados | `U/test_rag_prompt.py:104-107` (pergunta); 0 casos em `AREA`, `TEMA`, nas consultas e nas perguntas fora do domínio | ✅ |
| `avaliar` reescreve `avisos.txt`; nenhuma consulta do G3 está no caso | `src/projeto_b/avaliacao.py:591`; recontagem da rodada 1 em `qrel.csv` | ✅ |

---

## Qualidade do código

| Verificação | Resultado |
| ----------- | --------- |
| Código mínimo, sem recurso extra | ✅ A tolerância ao CSV regravado pelo Excel vai além do texto da spec, mas protege notas humanas |
| Sem abstração de uso único | ✅ |
| Mudanças cirúrgicas nos módulos da feature 02 | ✅ `busca`, `embeddings` e `avaliacao` só recebem o dispositivo |
| Dependências | ✅ `openai`, com `jiter` e `sniffio` por transitividade, e `httpx2` no grupo de desenvolvimento |
| Padrões do projeto | ✅ Buscas compartilhadas (AD-004), SQL em parâmetros, ponto de injeção `_cliente` como na Jina |
| Integridade dos testes | ✅ O diff de `tests/` só remove imports, uma docstring e uma mensagem de erro. Nenhum teste apagado, pulado ou enfraquecido: 318 testes nos sete arquivos novos e 16 nos quatro alterados somam 334, que é 820 − 486 |
| Asserções nos valores da spec | ✅ Mensagens, percentuais e bytes literais |
| Matriz de cobertura de `tasks.md` | ✅ Cada camada tem o tipo de teste pedido |
| Todo teste ligado a um critério, caso de borda ou item do "Done when" | ✅ Nos sete arquivos novos e nos quatro alterados |
| Diretrizes seguidas | PRD RNF04 e AD-006, citados em `tasks.md` |

**Gate:** `gate.sh build`, com 3 partes unitárias (179 cada) e 8 de integração (três de 36 e cinco de 35). A soma, 820, é o número da rodada 1 mais o teste de `e82ffa7` e os dois casos do 408.

---

## Critérios de sucesso

- [x] Precisão das citações reportada para o modelo principal: 77,8%.
- [x] Recusa em 10 de 10 perguntas fora do domínio.
- [ ] 30 respostas revisadas à mão com `pct_fiel` publicado (T10, passo humano).

## Rastreabilidade

| Requisito | Situação |
| --------- | -------- |
| RF11 (prompt, citações, recusa) | ✅ Verificado |
| RF11 (consulta na GPU, AD-011) | ✅ Verificado, inclusive na RTX 3070 |
| RF11 (cliente, cache, fallback) | ✅ Verificado |
| RF12 (precisão, fora do domínio) | ✅ Verificado, inclusive a execução publicada |
| RF12 (revisão de 30) | ✅ Código verificado. ⏳ Notas humanas pendentes |
| RF12 (modelo reserva) | ✅ Verificado, inclusive a execução publicada |

## O que falta

As 30 notas do usuário (T10).
