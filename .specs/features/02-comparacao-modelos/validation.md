# Validação da feature 02-comparacao-modelos (T1–T16)

**Data**: 2026-12-21 (rodada 1) e 2026-12-22 (rodadas 2 e 3)
**Spec**: `.specs/features/02-comparacao-modelos/spec.md` (com `context.md`, `design.md`, `tasks.md` e AD-007, AD-008, AD-010 e AD-011 de `.specs/STATE.md`)
**Intervalo**: `e5bf811..67001a7` (24 commits). `README.md`, `.specs/STATE.md`, `spec.md` e `design.md` foram lidos com as edições ainda não commitadas do orquestrador.
**Verificador**: subagente independente (autor ≠ verificador), com a regra "evidência ou zero"
**Rodadas**:
- Rodada 1, em `736e706`: ❌ FAIL. 12 mutantes sobreviveram, em 9 lacunas de teste. A execução com a Jina estava pendente.
- Rodada 2, em `cc8cfb8`: ❌ FAIL. Cobriu `1357a36` (testes), `2ce2721` (T12), `8ec1b48` (T13) e `cc8cfb8` (notebook). Um mutante novo sobreviveu, o N7.
- Rodada 3, em `67001a7`: ✅ PASS. Cobriu o teste que faltava e as correções nos documentos.

**Atualização depois do veredito (2026-12-22)**, feita pelo orquestrador, sem nova passada do verificador e sem mudança de código: as 184 notas da T14 foram preenchidas, e o percentual está em `results/avisos.txt` (40,2% positivas). Elas foram atribuídas por um LLM (Claude Opus 5.6) em 2026-12-22, a pedido do autor, e depois revisadas pelo autor, que mudou algumas. O autor confirmou essa revisão no mesmo dia, o que fecha os itens da T14 marcados abaixo como pendentes. `avaliar --modelos e5-base,bge-m3,jina --hnsw --revisao` foi repetido: mesmo `revisao_id` (`r4e3a9dde117b29bd`) e CSV sem mudança de bytes. Dos arquivos dessa repetição, só `avisos.txt` foi publicado, com uma linha escrita à mão sobre a origem das notas. Fora os itens pendentes, atualizados aqui, o relatório descreve o estado em `67001a7`.

## Veredito: ✅ PASS

Nenhum defeito foi encontrado no código nem nos dados publicados. As lacunas de teste das rodadas 1 e 2 estão fechadas, e nenhum mutante válido continua vivo. Falta o passo humano da T14.

| Parte | Resultado |
| ----- | --------- |
| Critérios de aceite | 37 de 37 com evidência no código e nos testes. As notas humanas da T14 estão pendentes |
| Casos de borda | 4 de 4 |
| Gate de build em `67001a7` | exit 0: 486 testes passam (307 unitários e 179 de integração), 0 pulados, `ruff check` e `ruff format --check` sem erros. A feature 01 terminou com 115 testes, então são 371 a mais |
| Sensor, somando as três rodadas | 141 mutantes válidos, 141 mortos |
| Dados publicados | Linhas locais recalculadas: iguais. Linhas da Jina recalculadas com novos vetores de consulta: compatíveis |

**Pendente, sem contar como falha:**

- **T14, passo humano:** confirmar a revisão humana das 184 notas, atribuídas por LLM (Claude Opus 5.6). No veredito, os itens ainda estavam sem nota.
- **CI:** o branch não está no remoto, então não há execução do CI para este código.

---

## Tarefas

| Tarefa | Commit | Situação |
| ------ | ------ | -------- |
| T1 RRF | `8e75da1` | ✅ |
| T2 registro de modelos | `ce45202` | ✅ |
| T3 cliente Jina | `09fdde3` (+ `72c0a3f`) | ✅ |
| T4 Judged@10 | `6cbce6e` | ✅ |
| T5 BM25 de referência | `49a30bb` | ✅ |
| T16 comparação CPU/GPU | `f6ebc0a` | ✅ |
| T6 provedores e `modelo_emb` | `bb53dc8` | ✅ |
| T7 híbrida | `bfe8d42` | ✅ |
| T8 avaliação e latência | `98969b4` | ✅ |
| T9 recall do HNSW | `5101a90` (+ `c492ffc`) | ✅ |
| T10 comparação com o artigo | `112dd04` | ✅ |
| T11 notebook e geração local | `4ebd20f` | ✅ |
| T12 geração Jina | `2ce2721` | ✅ |
| T13 rodada publicada | `ff37ae0` (18 linhas) e `8ec1b48` (24 linhas) | ✅ |
| T14 revisão do gabarito | `aaea681` | ✅ no código. ⏳ Revisão humana pendente |
| T15 análise de erros | `736e706` (+ `cc8cfb8`) | ✅ |
| Testes pedidos na rodada 1 | `1357a36` | ✅ |

**Caixas marcadas.** Nenhuma está errada. A única desmarcada é a da revisão humana, na T14. Duas têm evidência fora do repositório:

- T11, "0 recodificações (log)": o log mostra "64855 trechos, 0 textos a codificar" para os dois modelos.
- T12, "estimativa mostrada ao usuário": o registro da sessão mostra a saída do comando (32.411.611 tokens) e a mensagem ao usuário logo antes de a geração começar, no mesmo turno. O comando seguiu sem nova pergunta, com base na autorização condicional que o usuário já tinha dado: estimativa abaixo do saldo.

**Commits.** Há um commit por tarefa, e cada assunto é igual ao de `tasks.md`, com exceção da segunda rodada da T13 (`8ec1b48`), que tem assunto próprio. Os demais são duas correções de código (`72c0a3f` e `c492ffc`), os testes pedidos nas rodadas 1 e 2 (`1357a36` e `67001a7`), dois registros de decisão (`872bb60` e `fd873c9`) e o complemento do notebook (`cc8cfb8`). Os números das mensagens de `2ce2721` e `8ec1b48` conferem.

---

## Critérios de aceite

Nas tabelas, `I/` é `tests/integration/` e `U/` é `tests/unit/`.

### P1 bge-m3 e escolha de dispositivo (RF03)

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | Parquet com `trecho_id`, `sha1` e vetor normalizado de 1.024 dimensões | `U/test_embeddings.py:105-128`, `:197-215`, `:587-610` (revisão, 8.192 tokens, float32) | ✅ |
| 2 | Parquet compatível carrega sem recodificar | `I/test_ingestao_modelos.py:177-205`: `bge.textos == []`, `tipo == "vector(1024)"`, e nenhuma medição | ✅ |
| 3 | `sha1` diferente recodifica só o trecho e registra a quantidade | `I/test_ingestao_modelos.py:208-217`: codifica só `10001:0`; a saída traz "1 textos a codificar" | ✅ |
| 4 | Notebook só com clonar, instalar, `embeddar` e baixar | `notebooks/gerar_embeddings_colab.ipynb`: 4 células de código, sem outputs | ✅ |
| 5 | `auto` por padrão; nada de calibrar com cache completo; Jina e consultas fora | `U/test_embeddings.py:432-449`, `:577-583`; `I/test_ingestao_modelos.py:340-362` | ✅ |
| 6 | Mesma amostra, ordem e parâmetros, CPU primeiro, sem tocar no cache | `U/test_dispositivos.py:200-231`, `:263-273` | ✅ |
| 7 | Um aquecimento descartado, três rodadas, **medianas**, vazão, razão e motivo; medidas da GPU nulas em falha | `U/test_dispositivos.py:279-289`: `mediana_ms == {"cpu": 100, "cuda": 50}`, `aceleracao == 2`; `:292-299`: com GPU em [50, 500, 50] ms, a mediana é 50 e vence `cuda`; `:393-406`: `cuda: None`; relatório em `:475-519` | ✅ |
| 8 | GPU só com mediana estritamente menor; nova checagem antes de gerar; CPU em falha, sem perder lotes | `U/test_dispositivos.py:307-314`: empate dá `preferencia == "cpu"`; `:542-552`; `U/test_embeddings.py:452-538` | ✅ |
| 9 | Decisão persistida por modelo, configuração e ambiente; GPU que volta é considerada; `--comparar-dispositivos` só mede | `U/test_dispositivos.py:251-260`, `:586-716`; `I/test_ingestao_modelos.py:258-283` | ✅ |
| 10 | Modo manual não altera a preferência; CUDA indisponível leva à CPU; outros erros são propagados | `U/test_embeddings.py:541-574`; `U/test_dispositivos.py:430-466`; `I/test_ingestao_modelos.py:240-255` | ✅ |

### P1 Busca híbrida (RF08)

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | Score Σ 1/(k + posição), posição a partir de 1 | `U/test_rrf.py:6-12`: scores `[1/61 + 1/62, 1/63 + 1/61, 1/62, 1/63]` | ✅ |
| 2 | Empate por `documento_id` crescente | `U/test_rrf.py:20-37` | ✅ |
| 3 | Funde `n_lex` e `n_densa` e devolve `k` | `I/test_busca_hibrida.py:29-45`, `:83-84`, `:137-143` | ✅ |
| 4 | Lexical vazia: ordem da densa | `I/test_busca_hibrida.py:87-95` | ✅ |
| 5 | [A, B, C] + [C, A, D] com k = 60 dá [A, C, B, D] | `U/test_rrf.py:9`: `== ["A", "C", "B", "D"]` | ✅ |

### P1 Métricas, latência e recall (RF09)

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | Grade base com `Judged@10`; `results/` preservada; seleção local sem Jina | `I/test_avaliar.py:157-190`: `(2 + 2 * 2) * 3` linhas; `:265-284`, `:406-423`; `U/test_metricas.py:120-126`: `Judged@10 == 60.0` com uma nota 0 | ✅ |
| 2 | `latencia.csv` com `modo, modelo, n, p50_ms, p95_ms` | `I/test_avaliar.py:186-190`, `:347-390` | ✅ |
| 3 | `hnsw_recall.csv` na grade completa, com planos conferidos fora do cronômetro e transações separadas | `I/test_hnsw.py:113-140`, `:176-257`, `:443-469`; `U/test_recall_hnsw.py:69-94`; `I/test_busca_densa.py:94-110`: os ajustes voltam aos da sessão depois de um `commit` | ✅ |
| 4 | Menor `ef_search` com recall ≥ 0,95; senão 400 e aviso; plano errado invalida a rodada | `U/test_recall_hnsw.py:13-35`: (0,93; 0,96; 0,99; 1,0) dá `(100, True)` e, sem atingir a meta, `(400, False)`; `I/test_hnsw.py:281-335`, `:409-440` | ✅ |
| 5 | `comparacao.md` com as nossas linhas e as do artigo | `I/test_comparacao.py:36-73`, `:89-103` | ✅ |

### P2 Jina (RF04)

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | Variável ausente: exit ≠ 0 e nome da variável | `I/test_ingestao_modelos.py:328-337` | ✅ |
| 2 | Corpo com `task`, `dimensions`, `normalized` e `truncate`; rejeição de outra dimensão ou de norma fora de **0,01** | `U/test_jina.py:69-85`; recusa 0,989 e 1,011 em `:261-269`; aceita 0,991, 0,998 e 1,009 em `:272-280`; consulta em `I/test_ingestao_modelos.py:762-777` | ✅ |
| 3 | 200 trechos com semente 42 e extrapolação, sem gerar o resto | `U/test_jina.py:292-332` | ✅ |
| 4 | Sem `--confirmar`, só a estimativa | `I/test_ingestao_modelos.py:310-323` | ✅ |
| 5 | 429 ou 5xx: 5 novas tentativas (1, 2, 4, 8 e 16 s); lotes mantidos | `U/test_jina.py:122-131`: `len(pedidos) == 6`, `esperas == [1, 2, 4, 8, 16]`; `I/test_ingestao_modelos.py:340-362`: `len(feitos) == 2 * LOTE` | ✅ |
| 6 | Retomada só do que falta | `I/test_ingestao_modelos.py:364-378`: `len(api.textos) == TEXTOS - 2 * LOTE` | ✅ |
| 7 | Identidade divergente ou ausente é rejeitada, mesmo sem banco | `I/test_ingestao_modelos.py:460-481` | ✅ |
| 8 | Troca só com `--substituir-modelo`, atômica, inclusive com outra dimensão | `I/test_ingestao_modelos.py:499-576`, `:381-413`; registro de outra identidade sem tabela em `:525-542` | ✅ |
| 9 | `ingerir` só importa o cache completo, sem chamar a API | `I/test_ingestao_modelos.py:419-455` | ✅ |

A execução real está em "Dados publicados".

### P2 BM25 de referência (RF10)

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | Modo `bm25` com `modelo = "-"` | `I/test_avaliar.py:157-164`; `I/test_cli.py:44-57` | ✅ |
| 2 | Cache reaproveitado só com a mesma identidade | `U/test_bm25.py:87-229` | ✅ |
| 3 | Escolhas descritas no README e na docstring, separadas do que o artigo confirma | README, seção "BM25 de referência"; `src/projeto_b/bm25.py:1-17`; `U/test_bm25.py:256-280`. O artigo confirma `k1`, `b` e os dois campos | ✅ |
| 4 | `k1=1.2`, `b=0.75` e `method="lucene"` explícitos; qualquer mudança invalida o índice | `U/test_bm25.py:71-84`: `{"k1": 1.2, "b": 0.75, "method": "lucene"}`; scores à mão em `:63-68`; invalidação em `:145-167` | ✅ |

### P2 Análise de erros e revisão do gabarito

| # | Resultado exigido pela spec | Evidência | Resultado |
| - | --------------------------- | --------- | --------- |
| 1 | Manifesto com 20 consultas; CSV só com itens **não julgados** | `I/test_revisao.py:121-171`: 7, 7 e 6 consultas; CSV só com as posições 9 e 10, com um julgado de nota 0 na posição 8; `:174-180`: lista com um resultado | ✅ |
| 2 | Notas preservadas; mudança de par, **configuração**, **corpus**, gabarito ou ranking cria outra revisão; contagens e percentual | `I/test_revisao.py:183-218`: 3 notas dão 66,7% e 36 dão 75,0%; `:271-309`: nove mudanças, cada uma com revisão nova; `:357-393` | ✅ |
| 3 | Notebook com as perdas do G1 por mais de 0,2 e o top 3 de cada modo | `notebooks/analise_erros.ipynb`, seção 3. O código foi executado pelo verificador | ✅ |
| 4 | Só agregados publicados | `I/test_revisao.py:396-407`; `.gitignore:14-24` | ✅ |

---

## Casos de borda

- [x] Modelo sem tabela é pulado com aviso: `I/test_avaliar.py:196-235`.
- [x] Reingestão incompleta desativa o modelo e preserva a identidade; tabela órfã exige reconstrução: `I/test_ingestao_modelos.py:617-739`.
- [x] Densa com menos de `n_densa` documentos: `I/test_busca_hibrida.py:98-119`.
- [x] Sem `artigo.csv`: `I/test_comparacao.py:76-86`.

---

## Dados publicados

O verificador só fez leituras no banco real. Para a Jina, codificou as 150 consultas uma vez pela API e recalculou as linhas com esses vetores.

### T12

| Dado | Conferência | Resultado |
| ---- | ----------- | --------- |
| `emb_jina` | 64.855 vetores para 64.855 trechos, nenhum trecho sem vetor, índice HNSW presente | ✅ |
| `modelo_emb` | `jina-embeddings-v4`, 1.024 dimensões, `disponivel = true`, mesma identidade do parquet | ✅ |
| `jina.parquet` | 64.855 ids distintos, 1.024 dimensões, valores finitos, normas de 0,9965 a 1,0032, e o `sha1` de cada linha igual ao do texto atual | ✅ Dentro de 0,01 |
| Banco e parquet | 500 vetores sorteados | ✅ Idênticos |
| `jina_uso.json` | 32.201.595 tokens, igual ao metadado do parquet | ✅ |
| `truncamento_jina.csv` | "n/d", como define o `design.md` | ✅ |

### T13

| Dado | Conferência | Resultado |
| ---- | ----------- | --------- |
| `metricas.csv` | 24 linhas, com lexical e BM25 uma vez por grupo | ✅ |
| Linhas locais | As 18 são iguais às de `ff37ae0`. As cinco métricas foram recalculadas sem `ir_measures` | ✅ Iguais. No MRR@10 do BM25 no G2, a média exata é 93,65, publicada como 93,7 |
| Linhas da Jina | Recalculadas com outros vetores de consulta | ✅ Compatíveis: 3 das 6 linhas iguais. Nas outras, nDCG@10 difere até 0,2 ponto e MRR@10 até 1,1 |
| `hnsw_recall.csv`, modelos locais | Recall médio e mínimo recalculados | ✅ Iguais nas seis casas |
| `hnsw_recall.csv`, Jina | Médias publicadas: 0,7787, 0,8433, 0,8888 e 0,9438. Recalculadas: 0,7793, 0,8451, 0,8919 e 0,9431. O mínimo varia mais: 0,053 contra 0,120 com 100, e 0,187 contra 0,340 com 200 | ✅ Nos dois casos nada chega a 0,95, e a regra do RF09.4 dá 400 com aviso |
| `EF_SEARCH["jina"]` | 400 em `src/projeto_b/modelos.py:55`. O log da rodada publicada diz "400 (em uso: 400)" | ✅ As métricas foram medidas já com 400 |
| `comparacao.md` | Traz a nota sobre os vetores reduzidos a 1.024 dimensões | ✅ |
| `avisos.txt` | Três linhas do HNSW e uma da revisão, da mesma execução com `--hnsw --revisao` | ✅ Os cinco arquivos publicados são iguais aos dessa execução |
| `latencia.csv` | 8 linhas, n = 150, p50 ≤ p95 | ✅ Coerente. Os tempos não foram medidos de novo |
| `artigo.csv` (168 células) | Comparado na rodada 1 com as Tabelas 5, 6 e 7 do HTML do arXiv (v2) | ✅ Igual, e sem mudança desde então |
| Meta mínima | nDCG@10 no G1: 43,3 na densa com bge-m3, contra 27,5 | ✅ Atingida |

### T15

- Os números da Jina no notebook conferem com a saída de `erros3.log`: 0 perdas e 24 ganhos contra a lexical, 9 perdas e 11 ganhos contra o BM25, 245 relevantes tirados e 92 acrescentados.
- O verificador também executou o código do notebook com os três modelos e os seus próprios vetores de consulta da Jina. Os números locais são iguais. Os da Jina ficam próximos: 0 perdas e 24 ganhos contra a lexical, 9 e 10 contra o BM25, 244 relevantes tirados e 91 acrescentados, e `bm25 + densa` com 31,2 / 56,9 / 58,6.
- O notebook não tem outputs.

**AD-007.** Nenhum enunciado, excerto ou consulta do corpus aparece nos arquivos alterados, nas edições não commitadas ou no histórico do intervalo. A busca comparou o início de cada enunciado e excerto, e as consultas com 25 caracteres ou mais. Não há padrão de chave de API. O git versiona só arquivos da lista permitida em `results/` e os dois notebooks. `git check-ignore` cobre a revisão e o parquet da Jina.

---

## Sensor de discriminação

**Método.** Cada mutante foi aplicado em uma cópia de `git archive` do commit avaliado, fora do repositório, com a importação da cópia confirmada. A substituição exige uma única ocorrência do trecho original. Sem mutação, os testes unitários passam na cópia: 302 na rodada 1 e 307 na rodada 2. Os mutantes de integração rodaram um por vez, só com os arquivos de teste relevantes. Nível: ampliado (P0).

**Rodada 1 (`736e706`).** 135 mutantes executados. Dois não contam: C2 é equivalente, e O4 troca um valor que vem de medição. Dos 133 válidos, 121 morreram e 12 sobreviveram.

**Rodada 2 (`cc8cfb8`).** Os 12 sobreviventes foram reaplicados, e todos morrem. Oito mutantes novos miraram os testes acrescentados: 7 mortos e 1 sobrevivente. As 121 mortes da rodada 1 não foram repetidas. Elas continuam válidas porque a única mudança em `src/` e `sql/` é o valor de `EF_SEARCH["jina"]`, e nenhum teste perdeu asserção.

**Rodada 3 (`67001a7`).** O commit só acrescenta 12 linhas a `tests/integration/test_revisao.py`: o caso `grupo-fora-da-amostra`, em que as consultas 2 e 110 trocam de grupo sem mudar o sorteio. O N7 foi reaplicado e morre nesse caso. V8, V9 e V10, cobertos pelo mesmo teste, foram repetidos e continuam mortos. `src/` e `sql/` são iguais aos de `cc8cfb8`, então as outras mortes continuam válidas.

**Os testes novos.** O verificador leu `1357a36` inteiro. Os valores esperados vêm da spec: mediana, 0,01, 2.000, nota 0 como julgamento e troca só com `--substituir-modelo`. Nenhuma asserção foi removida sem outra mais estrita no lugar. O teste dos ajustes do HNSW agora fixa valores próprios da sessão e termina com `commit`.

### Sobreviventes da rodada 1, agora mortos

| ID | Local | Mutação | Teste que mata |
| -- | ----- | ------- | -------------- |
| D3 | `src/projeto_b/dispositivos.py:262` | `statistics.median` → `statistics.mean` | `test_um_tempo_extremo_nao_muda_o_vencedor` |
| V7 | `src/projeto_b/avaliacao.py:410` | Documento com nota 0 tratado como não julgado | `test_manifesto_com_20_consultas_e_csv_so_com_nao_julgados` |
| J1 | `src/projeto_b/jina.py:22` | Tolerância da norma de 0,01 para 0,019 | `test_200_com_resposta_errada_e_falha_definitiva[norma-logo-acima-da-tolerancia]` |
| J2 | `src/projeto_b/jina.py:22` | Tolerância da norma de 0,01 para 0,003 | `test_norma_dentro_da_tolerancia_e_aceita[0.991]` |
| DB5 | `src/projeto_b/db.py:85` | Registro com outra identidade e sem tabela tratado como primeira carga | `test_registro_de_outra_identidade_sem_tabela_exige_substituicao` |
| DB6 | `src/projeto_b/db.py:47` | Dimensão 2.000 recusada | `test_dimensao_no_limite_e_aceita` |
| M8 | `src/projeto_b/__main__.py:44` | `embeddar` ignora `--batch-size` ao gerar | `test_embeddar_grava_o_cache_no_caminho_convencional` |
| V8 | `src/projeto_b/avaliacao.py:426` | Identidade do modelo reduzida ao `modelo_id` | `test_mudanca_cria_revisao_vazia_sem_apagar_a_anterior[revisao-do-modelo]` |
| V9 | `src/projeto_b/avaliacao.py:430` | Hash das consultas fora do manifesto | o mesmo, `[consulta-nao-sorteada]` |
| V10 | `src/projeto_b/avaliacao.py:351` | Hash dos trechos fora do manifesto | o mesmo, `[trecho]` |
| K4 | `src/projeto_b/avaliacao.py:320` | Lista com um só resultado conta como 0 | `test_lista_menor_que_10_divide_pelos_documentos_devolvidos` |
| S3 | `sql/busca_densa.sql:9` | `ef_search` vale para a sessão | `test_ajustes_do_hnsw_valem_so_na_transacao_da_busca` |

### Mutantes novos da rodada 2

| ID | Local | Mutação | Resultado |
| -- | ----- | ------- | --------- |
| N1 | `sql/busca_densa.sql:11` | `plan_cache_mode` vale para a sessão | ✅ Morto |
| N2 | `sql/busca_densa.sql:10` | `iterative_scan` vale para a sessão | ✅ Morto |
| N4 | `src/projeto_b/avaliacao.py:318` | Judged@10 do pior par sempre dividido por 10 | ✅ Morto |
| N5 | `src/projeto_b/jina.py:87` | Norma acima de 1 sempre aceita | ✅ Morto |
| N6 | `src/projeto_b/__main__.py:44` | Lote fixo em 32 | ✅ Morto |
| N7 | `src/projeto_b/avaliacao.py:430` | Grupo da consulta fora do hash das consultas | ✅ Morto na rodada 3 por `test_mudanca_cria_revisao_vazia_sem_apagar_a_anterior[grupo-fora-da-amostra]`. Sobreviveu na rodada 2 |
| N8 | `src/projeto_b/avaliacao.py:351` | Hash dos trechos só com o id | ✅ Morto |
| N9 | `src/projeto_b/dispositivos.py:262` | Mediana trocada pelo menor tempo | ✅ Morto |

### Fora da conta

- **C2** (`sql/schema.sql:56`): `disponivel` nasce `true`. A ingestão recalcula o campo na mesma transação. Rodou com `test_ingestao_modelos.py` e `test_avaliar.py`.
- **O4** (`src/projeto_b/modelos.py:55`): `EF_SEARCH` dos modelos locais de 400 para 40. O valor é dado de medição. Os três valores atuais foram conferidos com `hnsw_recall.csv`.

### Mortos na rodada 1, por módulo

| Módulo | Mortos | Mutações |
| ------ | ------ | -------- |
| `modelos` | 3 | `JINA_MODEL` vazio aceito; dimensão 2.048; slug a mais em `EF_SEARCH` |
| `jina` | 12 | Sem `dimensions`; `truncate` falso; menos tentativas; 500 e 403 com a regra errada; ordem do `index` ignorada; chave no erro; erro de conexão sem nova tentativa ou com o texto original; tokens não somados; lote de 65; extrapolação errada |
| `dispositivos` | 13 | Empate para a GPU; aquecimento contado; sem sincronizar; GPU não conferida de novo; falha sobrescreve a decisão; lote fora da configuração; amostra sem ordem por hash; erro comum engolido; GPU que volta ignorada; padrão de erro CUDA largo demais; teste real da GPU enfraquecido; tamanho da amostra; número de rodadas |
| `embeddings` | 18 | Cache sem identidade aceito; bloco não salvo; `regenerar` ignorado; erro comum engolido; queda para a CPU que não persiste; CUDA não conferida no modo manual; limite de tokens; GPU recarregada; dimensão não conferida; `max_tokens` fora da identidade; precisão; `task` trocada nos dois sentidos; tokens não acumulados; cache parcial aceito; tamanho do lote remoto; prefixo; nome de `jina_uso.json` |
| `bm25` | 9 | `k1`; empate instável; ordem dos documentos; pontuação, tokenização, ids e arquivos fora da identidade; excerto fora do texto; índice salvo não lido |
| `busca` e `busca_densa.sql` | 14 | RRF em float, posição a partir de 0 e sem desempate; `n_lex`, `k_rrf` e limites; `N_TRECHOS`; referência sem busca exata; `ef_search` ignorado; modelo indisponível aceito; plano genérico; `relaxed_order`; desempate invertido |
| `db` e `schema.sql` | 7 | Troca sem autorização; registro novo não gravado; tabela não apagada; invalidação removida; inativo aceito; cobertura não conferida; migração que ativa o modelo |
| `ingestao` | 6 | Jina gerando na ingestão; ordem dos modelos; vetores antigos mantidos; disponibilidade não recalculada; transação partida; dispositivo ignorado |
| `__main__` | 7 | Sem exigir `--confirmar`; variável da Jina não conferida antes; `--regenerar`, `--substituir-modelo` e `--modelos` ignorados; recall inválido não tratado; dimensão não conferida |
| `avaliacao` e `config` | 32 | Divisor do recall; meta estrita; aviso omitido; plano enfraquecido; nota mínima do R@10; corte do Judged; aquecimento; conferência por consulta; mínimo por máximo; percentil; milissegundos; arredondamento; escrita em `results/`; colunas do artigo; aviso sem `artigo.csv`; nota da Jina; duplicatas, percentual, semente, desempate, gabarito e itens da revisão; CSV anotado sobrescrito |

O verificador leu qual teste matou cada mutante, mas não abriu a mensagem de cada falha.

---

## Lacunas

Nenhuma aberta.

- As 9 lacunas da rodada 1 foram fechadas por `1357a36`.
- A lacuna da rodada 2 (N7, Análise 2) foi fechada por `67001a7`. Nenhum teste trocava só o grupo de uma consulta sem mudar o sorteio. O impacto era baixo: com o sorteio igual, as consultas e os itens a anotar também ficam iguais, e nenhuma nota se perde.

---

## Lacunas de precisão da spec

| Item | O que a spec não diz | O que foi feito |
| ---- | -------------------- | --------------- |
| `Judged@10` com menos de 10 resultados | O divisor | Divide pelos devolvidos; ranking vazio conta 0. Registrado em `design.md` e testado em `U/test_metricas.py:129-145`. Não ocorre nos dados publicados |
| p50 e p95 | O método de interpolação | Linear, registrado em `design.md` e testado |
| "Consultas avaliadas" na revisão | Se inclui as parciais e as sem itens | Só as que têm itens e nenhum pendente. Registrado em `design.md` |
| "Dispositivo usado" no relatório (RF03.7) | Se o relatório é o arquivo ou a saída do comando | A saída da geração mostra (`src/projeto_b/embeddings.py:212`). O JSON e `--comparar-dispositivos` mostram só a preferência |

As três primeiras já estão resolvidas na edição não commitada da `spec.md` (divisor, "consultas avaliadas") ou no `design.md` (percentis). O aquecimento de uma passada inteira no `--hnsw`, apontado na rodada 1, também entrou na spec.

---

## Qualidade do código

| Verificação | Resultado |
| ----------- | --------- |
| Mudanças no escopo, sem recurso extra | ✅ |
| Padrões da feature 01 mantidos (registro de modelos, SQL em arquivo, buscas compartilhadas) | ✅ |
| Integridade dos testes | ✅ Toda asserção removida foi trocada por outra igual ou mais estrita |
| Matriz de cobertura de `tasks.md` | ✅ Todas as camadas têm o tipo de teste pedido. |
| Segredos | ✅ A chave da Jina não aparece em erros nem em logs: `U/test_jina.py:185-211` |

---

## Documentação

Os números de README, `spec.md`, `design.md` e do Handoff conferem com `results/` e com o código. As quatro correções pedidas na rodada 2 estão feitas:

1. **Variação da Jina (README e `design.md`).** Os textos agora separam as métricas: até 0,2 ponto no nDCG@10 e 1,1 no MRR@10.
2. **Duração da geração da Jina (`STATE.md`).** O Handoff agora diz cerca de 6 h, como o log.
3. **Meta mínima (`spec.md`).** O texto cita as quatro configurações acima de 27,5: densa com bge-m3 (43,3), Jina (28,7) e e5-base (28,6), e BM25 de referência (28,2).
4. **AD-011 (`STATE.md`).** O texto traz o p95 da rodada que baseou a decisão (89 e 330 ms) e o da publicada (85 e 306 ms).

A contradição da rodada 1 sobre o `avisos.txt` está resolvida: o arquivo sai de uma única execução com as duas opções. As specs de 03, 04 e 05 ainda citam o e5-base ou a híbrida como padrão, e o Handoff já avisa disso.

---

## Critérios de sucesso

- [x] Comparação local com 18 linhas e rodada com a Jina com 24.
- [x] Preferência de dispositivo medida: a GPU foi 18,8 vezes mais rápida no e5-base e 14,7 vezes no bge-m3.
- [x] Meta mínima atingida.
- [x] Recall abaixo de 95% documentado em `avisos.txt` e no README.

## Rastreabilidade

| Requisito | Situação |
| --------- | -------- |
| RF03 | ✅ Verificado |
| RF08 | ✅ Verificado |
| RF09 | ✅ Verificado |
| RF04 | ✅ Verificado, inclusive a execução real |
| RF10 | ✅ Verificado |
| CA-Julgados | ✅ Código verificado. ⏳ Notas humanas pendentes |

## O que falta

1. A confirmação da revisão humana das notas da T14, atribuídas por LLM (Claude Opus 5.6). O percentual já está em `avisos.txt`.
2. O CI, depois do push.
