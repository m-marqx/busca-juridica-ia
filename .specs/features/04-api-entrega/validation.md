# Validação da feature 04-api-entrega (T1–T12)

**Data**: 2026-12-22 (rodadas 1 e 2 de no máximo 3)
**Spec**: `.specs/features/04-api-entrega/spec.md` (com `design.md`, `tasks.md` e AD-004, 007, 008, 011, 013, 014 e 015 de `.specs/STATE.md`)
**Intervalo**: `e8119b0..2cf1374`, 19 commits (rodada 1 até `257d0ac`; rodada 2 em `257d0ac..2cf1374`)
**Verificador**: subagente independente (autor ≠ verificador), com a regra "evidência ou zero"

**Rodadas**:
- Rodada 1, em `257d0ac`: ❌ FAIL por um teste que faltava. Apagar do gráfico as linhas de referência 27,5 e 47,3 (P1 README 2) não derrubava nenhum teste. Nenhum defeito no código nem nos números.
- Rodada 2, em `2cf1374`: ✅ PASS. O teste existe e mata o mutante.

## Veredito: ✅ PASS

| Parte | Resultado |
| ----- | --------- |
| Critérios de aceite | 35 de 36 com evidência completa; em Docker 7, o uso da GPU no contêiner não tem prova independente |
| Casos de borda | 3 de 3 |
| Gate em `2cf1374` | 1.077 testes passam (688 unitários e 389 de integração), 0 pulados; `ruff check` e `ruff format --check` sem erros. O build da imagem de CPU foi feito pelo coordenador |
| Sensor | Rodada 1: 38 mutantes, 35 mortos. Rodada 2: 17 mutantes (2 repetidos), 12 mortos. Vivos que restam: U16 e 5 formatos de arquivo; nenhum bloqueia |
| Documentos | 79 números iguais aos de `results/`, 36 links relativos válidos |
| Lacunas de precisão da spec | 5 |

---

## Rodada 2

**Mudanças:** `b9d7c03` (teste da figura) e `2cf1374` (mais formatos em `checar_artefatos.py`). Só os critérios README 2 e Segurança 3 e 4 foram conferidos de novo.

| Critério | Evidência | Situação |
| -------- | --------- | -------- |
| README 2 | `U/test_grafico.py:43-49`: linhas em 27,5 e 47,3, rótulos das duas e valor das quatro barras. `grafico.py` não mudou, então a comparação com o PNG publicado continua valendo | ✅ |
| Segurança 3 | `U/test_checar_artefatos.py`: `prod.env` barrado, `.env.example` aceito | ✅ |
| Segurança 4 | Casos novos para `.tsv`, `.npy`, `.sqlite`, `.csv.gz` e `manifesto.json`; os arquivos rastreados passam | ✅ |

**Gate em `2cf1374`:** `ruff check` e `ruff format --check` com exit 0; 688 testes unitários (36 s) e 389 de integração (178 s), 0 pulados. `checar_artefatos.py`: 124 arquivos, 0 violações; com `--commits origin/main..HEAD --corpus data/raw`: 85 arquivos, 0 violações.

**Sensor, em um clone descartável já removido:**

| # | Mutação | Resultado |
| - | ------- | --------- |
| U10 | Gráfico sem as linhas de referência | Morto por `test_figura_mostra_as_referencias_e_os_valores` |
| U19 | Barras sem o valor escrito | Morto pelo mesmo teste |
| R1 | Linha desenhada em `valor + 1` | Morto pelo mesmo teste |
| R2 | Rótulo da referência sem o número | Morto pelo mesmo teste |
| R3 | `prod.env` passa | Morto por `test_arquivo_proibido_e_barrado` |
| R4 | `.tsv` passa | Morto pelo mesmo teste |
| R5 | Binário em `tests/fixtures/` passa | Morto pelo mesmo teste |
| R6 | `manifesto.json` passa | Morto pelo mesmo teste |
| R7 | Um formato de `BINARIOS` retirado por vez (9 mutantes) | Mortos: `.parquet`, `.npy`, `.sqlite` e `.gz`. **Vivos: `.npz`, `.pkl`, `.sqlite3`, `.db` e `.zip`** |

Os cinco vivos de R7 não bloqueiam: a spec não cita formatos, e o código barra todos. Para fechar, basta um caso por formato em `test_arquivo_proibido_e_barrado`.

**Evidência nova:**

- **`results/` na T9:** os 11 hashes de `t9/results_antes.txt` são iguais aos blobs de `53c929d`, com os finais de linha CRLF do checkout no Windows. `latencia_api.csv` e `ndcg10.png` entraram depois. Os hashes tirados do clone depois da execução não foram guardados.
- **Build:** o coordenador construiu a imagem de CPU em `2cf1374` (`torch 2.16.0+cpu`). Não repeti.

**Ainda sem verificação:** CI em `2cf1374`, porque a branch remota está em `d550baf`, e CUDA dentro do contêiner.

As mudanças não commitadas em `spec.md`, `tasks.md`, `STATE.md` e `README.md` são do coordenador e ficaram fora desta rodada.

---

> As seções abaixo são da rodada 1, em `257d0ac`.

## Tarefas

Todas têm commit e entrega presente: T1 `2b98022`, T2 `704ea53`, T3 `fff99ea` (+ `bdaaf1d`), T4 `3bb9b7e` (+ `b29eedb`), T5 `b97c825`, T6 `68b6a5b`, T7 `bd0adfa`, T8 `d550baf`, T9 `53c929d`, T10 `257d0ac`, T11 `f11916a`, T12 `ae873d4` (+ `bbad63b`).

Caixas ainda abertas em `tasks.md`:

- "Gate check passes: build" em T4, T5, T8, T9, T10 e T11 (linhas 165, 187, 249, 292, 316 e 337).
- T5, linha 186 (API antes da ingestão, sem reinício). Há evidência na T9 e em `test_primeira_ingestao_libera_a_densa_na_mesma_conexao_do_pool`; falta só marcar.

---

## Critérios de aceite

`I/` é `tests/integration/` e `U/` é `tests/unit/`.

### P1 Busca por HTTP

| AC | Resultado exigido | Evidência | Situação |
| -- | ----------------- | --------- | -------- |
| 1 | 200 com todos os campos, pelas funções de `busca` | `I/test_api_buscar.py:88-94` compara o corpo inteiro com `busca.densa`; `:113-118` faz o mesmo nos três modos | ✅ |
| 2 | Padrões `densa`, `bge-m3` e 10; `k` de 1 a 50; lexical ignora `modelo` e devolve `null` | `:88-93`, `:97`, `:351-353` (`nao-existe` e `jina`, sem codificar), `:439-444` | ✅ |
| 3 | 422 para vazio, só espaços e mais de 500 caracteres | `:168-171`, `:187-188` | ✅ |
| 4 | Ordem: entrada, conexão, corpus, modelo, provedor; 422 com os valores aceitos | `:185-190` (422 antes de abrir conexão), `:243-246`, `:298-309`, `:402-406` (sem carga dá 422 mesmo sem a chave) | ✅ |
| 5 | Mensagens exatas da Jina; 503 para configuração e pesos | `:368-399` (e nenhum pedido enviado), `:414-415`, `:467-469`. Na API real: 503 `modelo jina indisponível: JINA_API_KEY ausente` | ✅, com lacuna de precisão 1 |
| 6 | 503 sem a string de conexão | `I/test_api_saude.py:34,52` e `I/test_api_buscar.py:190`: corpo igual a `{"detail": "banco indisponível"}` | ✅ |
| 7 | Nenhuma chave na busca padrão | `I/test_api_buscar.py:77-82`; API real sem chaves: 200 | ✅ |
| 8 | 503 `dados ainda não ingeridos`; `/saude` e `/docs` no ar; sem reinício depois | `:243-248`, `:260-267` (mesma conexão do pool); etapa do CI `/buscar responde 503 antes da ingestão` | ✅ |
| 9 | Disponibilidade por requisição | `:314-325`, `:289` | ✅ |
| 10 | `dispositivo="cuda"` com volta para a CPU | `:159` (densa e híbrida) e `I/test_api_perguntar.py:92`; volta para a CPU coberta na feature 03 e vista na API real, com PyTorch de CPU | ✅ |

### P1 Pergunta por HTTP

| AC | Resultado exigido | Evidência (`I/test_api_perguntar.py`) | Situação |
| -- | ----------------- | ------------------------------------- | -------- |
| 1 | 200 com `RespostaRAG` | `:64-90`, corpo inteiro | ✅ |
| 2 | 422 | `:145-148`, `:169-170` | ✅ |
| 3 | 503 com e sem status, sem a chave | `:287-290`, `:298-301`, `:312` | ✅ |
| 4 | `/buscar` segue em 200 | `:302` | ✅ |
| 5 | Com fallback; campo extra 422; corpus ausente 503 sem LLM | `:274-276`, `:153-154`, `:212-216`; API real: 422 para `documentos_preparados` | ✅ |
| 6 | 503 `modelo de recuperação indisponível`, sem LLM; volta sozinho | `:223-229`, `:247-249`, `:262-263` | ✅ |

### P1 Saúde e documentação

| AC | Resultado exigido | Evidência | Situação |
| -- | ----------------- | --------- | -------- |
| 1 | 200 `{"status": "ok"}` antes das tabelas; 503 com o banco fora | `I/test_api_saude.py:20`, `:34`, `:82-83` | ✅ |
| 2 | Três endpoints com parâmetros, limites e exemplos | `I/test_api_buscar.py:433-454`, `I/test_api_perguntar.py:322-351` | ✅ |

### P1 Docker Compose

A matriz de testes prevê verificação manual para esta camada.

| AC | Evidência | Situação |
| -- | --------- | -------- |
| 1 | `docker-compose.yml` (`api`: `depends_on` com `service_healthy`, `127.0.0.1:8000`) e `Dockerfile:47-48`, conferidos com `docker compose config`. Job `docker` do CI: `up -d --wait` e `/saude` 200 | ✅ |
| 2 | `conferir` em HEAD sobre as métricas da instalação limpa: código 0, maior diferença 2,0 (híbrida bge-m3, G3, MRR@10). Regras em `U/test_conferencia.py:63-160`, com valor no limite e logo acima por modo e métrica | ✅, com lacuna 2 |
| 3 | Bind `./data` e volumes `pgdata` e `hf_cache`. Registros antes e depois do reinício (`a.txt`, `b.txt`): mesmas contagens e mesmos hashes | ✅ |
| 4 | `Dockerfile:28,35` (`--frozen`) e `:44` (`USER app`); o CI testa `id -un` = `app` | ✅ |
| 5 | `t9/mini_up.log` e `t9/mini_ing.log` (volumes novos, 33 trechos gerados na CPU, carga publicada) e `t9/ing.log`; `I/test_api_buscar.py:251-267` | ✅ |
| 6 | `./results` montado somente para leitura; o CI falha se a api conseguir escrever em `results/`; `U/test_grafico.py:28` | ✅ |
| 7 | Sem GPU: CI. Com GPU: `docker compose config` mostra a reserva NVIDIA e `TORCH_CUDA=cu132`, e `gpu.log` mostra `torch==2.16.0+cu132`. **O uso de CUDA no contêiner não foi verificado**: só há o texto do commit `f11916a` | ✅ sem GPU; ⏳ GPU em execução não verificada |

### P1 Latência

| AC | Evidência | Situação |
| -- | --------- | -------- |
| 1 | `U/test_medir_api.py:100-107` (160 pedidos exatos e CSV byte a byte), `:113-117` (padrões) | ✅ |
| 2 | `results/latencia_api.csv` igual a `t9/lat_bge-m3_1.csv` e à linha e5-base de `t9/lat_e5-base_2.csv`: p95 de 100,90 e 53,20 ms, meta atingida. `:227-234` testa 499,99 e 500 | ✅, com lacuna 3 |
| 3 | `:177-201`: 12 falhas, no aquecimento e na medição, com código 1 e CSV anterior intacto; `:204-208` | ✅ |

### P1 README

| AC | Evidência | Situação |
| -- | --------- | -------- |
| 1 | Seções na ordem da spec; tabela inteira igual a `results/metricas.csv` e `results/artigo.csv`; três comandos nas linhas 62-64 | ✅ |
| 2 | Valores: `U/test_grafico.py:34-40`. PNG: refeito de `results/metricas.csv` em pasta temporária e idêntico, pixel a pixel, a `results/ndcg10.png`, com as duas linhas visíveis. Nenhum teste conferia as linhas na figura (mutante U10) | ⚠️ na rodada 1; ✅ na rodada 2 |
| 3 | README linhas 235-246, com todos os itens; tempos de geração na linha 69 | ✅ |
| 4 | README linha 250: CC BY 4.0, dataset e artigo | ✅ |

### P1 Segurança e CI

| AC | Evidência | Situação |
| -- | --------- | -------- |
| 1 | `ci.yml`: lint, `pytest -q` com PostgreSQL e `docker compose build`. Execução [51194093282](https://github.com/m-marqx/projeto-b-juristcu/actions/runs/51194093282): três jobs verdes, 1.040 testes, em `d550baf` | ✅ em `d550baf` |
| 2 | `I/test_api_buscar.py:170-171`, `I/test_api_perguntar.py:147-148` | ✅ |
| 3 | `U/test_checar_artefatos.py:37-39,143-147`; etapa do job `lint` | ✅ |
| 4 | `:34-88`, `:150-197` (sentinela sintética) | ✅, com lacuna 4 |

### Casos de borda

- [x] Só stopwords na lexical: `I/test_api_buscar.py:231-235`; API real: 200 e lista vazia.
- [x] Caracteres de tsquery: `:208-220`, nos três modos; API real: 200.
- [x] 500 caracteres exatos: `:200-205`.

---

## Gate

| Comando | Resultado |
| ------- | --------- |
| `uv run ruff check .` | exit 0 |
| `uv run ruff format --check .` | exit 0, 69 arquivos |
| `uv run pytest -m "not integration" -q` | 681 passam |
| `uv run pytest -m integration -q` | 389 passam (185 s) |
| `checar_artefatos.py` (como no CI) | 124 arquivos, 0 violações |
| `checar_artefatos.py --commits origin/main..HEAD --corpus data/raw` | 82 arquivos, 0 violações |
| `checar_artefatos.py --corpus data/raw` | 4 achados em `tests/fixtures/mini/doc.csv`, conhecidos e aceitos |

- **Testes antes da feature:** 820 (`STATE.md`). Agora são 1.070, 250 a mais, e nenhum pulado.
- **Asserções enfraquecidas:** só o limite do `conferir`, que segue o AD-015.
- **Sem execução do CI em HEAD:** a branch remota está em `d550baf`. Faltam `53c929d`, `bbad63b` e `257d0ac`, que mudam `conferencia.py`, o teste dela, `results/` e os documentos.

---

## Sensor

Rodou em um clone descartável no scratchpad, já removido. Antes dos mutantes, o caminho de importação foi conferido e os testes sem mutação passaram.

| # | Mutação | Resultado | Teste que matou |
| - | ------- | --------- | --------------- |
| U1 | `conferencia.py:25`: 4,0 vira 4,1 | Morto | `test_diferenca_no_limite_passa_e_acima_dele_falha` |
| U2 | `conferencia.py:63`: NaN passa | Morto | `test_valor_ausente` |
| U3 | `conferencia.py:62`: contagem tolera 1 | Morto | `test_contagem_diferente` |
| U4 | `conferencia.py:21`: BM25 com 4,0 | Morto | `test_diferenca_no_limite_passa_e_acima_dele_falha` |
| U5 | `medir_api.py:117`: aquecimento entra nos percentis | Morto | `test_descarta_o_aquecimento_e_mede_as_150_consultas` |
| U6 | `medir_api.py:123`: `<` vira `<=` | Morto | `test_meta_de_p95` |
| U7 | `medir_api.py:100`: apaga a linha do outro modelo | Morto | `test_segunda_configuracao_entra_em_ordem_estavel` |
| U8 | `avaliacao.py:108`: p95 vira p90 | Morto | `test_percentis_com_interpolacao_linear` |
| U9 | `medir_api.py:66`: aceita resposta de outra consulta | Morto | `test_resposta_invalida_encerra_sem_publicar` |
| **U10** | `grafico.py:57`: gráfico sem as linhas de referência | **Vivo, bloqueia** | — |
| U11 | `grafico.py:41`: usa o G2 | Morto | `test_dados_so_do_g1_ordenados_e_com_as_referencias` |
| U12 | `grafico.py:13`: 47,3 vira 44,5 | Morto | o mesmo |
| U13 | `embeddings.py:167`: sem trava na CPU | Morto | `test_consultas_simultaneas_carregam_o_modelo_da_cpu_uma_vez` |
| U14 | `checar_artefatos.py:28`: janela de 13 palavras | Morto | `test_doze_palavras_seguidas_do_corpus_falham_e_onze_passam` |
| U15 | `checar_artefatos.py:47`: `.env` passa | Morto | `test_arquivo_adicionado_a_forca_e_barrado` |
| **U16** | `checar_artefatos.py:140`: sem `-m`, ignora merges | **Vivo, não bloqueia** | — |
| U17 | `checar_artefatos.py:53`: sem a regra das revisões | Morto | `test_arquivo_proibido_e_barrado` |
| U18 | `checar_artefatos.py:65`: notebook com saída passa | Morto | `test_notebook_so_passa_sem_saida_de_celula` |
| **U19** | `grafico.py:73`: barras sem o valor escrito | **Vivo, não bloqueia** | — |
| U20 | `.gitignore`: sem `latencia_api.csv` | Morto | `test_arquivos_rastreados_do_repositorio_passam` |
| I1 | `api.py:295-298`: modelo antes do corpus | Morto | `test_corpus_ausente_da_503_antes_de_olhar_o_modelo` |
| I2 | `api.py:297`: lexical valida o modelo | Morto | `test_lexical_ignora_o_modelo_e_nao_codifica` |
| I3 | `api.py:303`: densa na CPU | Morto | `test_consulta_vetorial_pede_a_gpu` |
| I4 | `api.py:77`: limite de 501 | Morto | `test_parametro_invalido_da_422_antes_de_abrir_conexao` |
| I5 | `api.py:289`: `k` até 51 | Morto | o mesmo |
| I6 | `api.py:236`: falta de chave dá 422 | Morto | `test_jina_mal_configurada_da_503_sem_chamar_a_api` |
| I7 | `api.py:294`: sem `REPEATABLE READ` | Morto | `test_ingestao_no_meio_da_requisicao_nao_mistura_cargas` |
| I8 | `api.py:381`: LLM com a conexão presa | Morto | `test_conexao_volta_ao_pool_antes_do_llm` |
| I9 | `api.py:381`: sem fallback | Morto | `test_principal_com_429_passa_para_a_reserva` |
| I10 | `api.py:108`: aceita campos extras | Morto | `test_corpo_invalido_da_422_antes_de_abrir_conexao` |
| I11 | `api.py:194`: 503 sem o status do provedor | Morto | `test_llm_fora_da_503_com_o_ultimo_status_e_a_busca_continua` |
| I12 | `api.py:143`: pré-carga bloqueia a partida | Morto | `test_pre_carga_pede_o_bge_m3_na_gpu_sem_atrasar_a_api` |
| I13 | `db.py:32`: registro do `vector` no `connect` | Morto | `test_conexao_aberta_antes_da_extensao_aceita_vetores_depois` |
| I14 | `db.py:95`: `tem_carga_ativa` ignora `disponivel` | Morto | `test_modelo_sem_carga_ativa_da_422_com_os_utilizaveis` |
| I15 | `db.py:85`: `tem_corpus` só olha a tabela | Morto | `test_corpus_ausente_da_503_antes_de_olhar_o_modelo` |
| I16 | `config.py:19`: CORS aberto | Morto | `test_cors_aceita_so_as_origens_configuradas` |
| I17 | `api.py:161`: banco fora dá 500 | Morto | `test_banco_fora_do_ar_da_503_sem_a_string_de_conexao` |
| I18 | `api.py:170`: pesos ausentes dão 500 | Morto | `test_pesos_que_nao_carregam_dao_503_e_a_lexical_segue_no_ar` |

**Compose e Dockerfile, só por análise.** Nada foi executado, porque não se podia construir imagens. O job `docker` do CI pegaria: `USER app` removido, `results/` com escrita, serviço `permissoes` removido, `/saude` quebrado e API que depende do corpus para subir. Nada no CI pegaria: porta publicada fora de `127.0.0.1`, override de GPU quebrado e volume `hf_cache` removido. A matriz da feature aceita isso.

---

## Correções da rodada 1

- **U10 (bloqueava) e U19:** fechados por `b9d7c03`.
- **U16:** aberto, não bloqueia. Falta um teste com um merge que traga conteúdo ausente dos dois pais; a spec não pede a varredura de commits.

---

## Documentos

- **Números:** 79 valores do README conferidos por script contra `results/*.csv`, sem divergência.
- **Origem das notas:** o parágrafo das 184 notas é idêntico ao de `origin/main`. O das 30 respostas muda só pelo link em `rag_metricas.csv`.
- **O que não foi reproduzido:** dito com clareza no README, linhas 94-96. Nenhum documento afirma uma geração completa na CPU; as 8 h aparecem como estimativa.
- **AD-015:** `t9/diag10.log` confirma 2 de 10 reconstruções dentro de 0,5 e diferença máxima de 4,0.
- **GIF:** 9 quadros. Os documentos visíveis (10018 e 10028) são os de `tests/fixtures/mini/doc.csv`, e as duas perguntas não estão no `query.csv` real. Nenhuma chave nem dado pessoal aparece.

**Números do README sem artefato que os prove:**

| Número | O que existe |
| ------ | ------------ |
| `ingerir` em 107 s | `t9/ing.log` termina em 95,6 s, sem contar a partida do processo |
| Rodada de 49 ms do e5-base e p95 de 439 ms do bge-m3 | Só o texto do commit `53c929d` |
| GPU: 9,3 ms no contêiner e imagem de 10,1 GB | Só o texto do commit `f11916a` |
| `avaliar` em 88 s, primeira busca em 7,9 s, 2,8 GB, 580 MB, 25 GB e limite de 6 GB atingido | Nada |

---

## Lacunas de precisão da spec

1. **Busca 5:** a spec não dá o texto do 503 para configuração incompatível nem para pesos que não carregam. Os testes fixam os textos escolhidos na implementação.
2. **Docker 2 e AD-015:** o limite de 4 pontos é igual à maior diferença vista, então uma instalação correta ainda pode falhar. As 10 reconstruções mediram só a densa; a híbrida tem uma medição, de 2,0. É um registro de risco: o limite foi escolhido pelo usuário, está implementado como pedido e não pede correção.
3. **Latência 1 e 2:** a spec não diz de onde medir (dentro ou fora do contêiner), quantas rodadas fazer nem qual publicar. O README declara a escolha: dentro do contêiner, mediana de três.
4. **Segurança 4:** "arquivos de dados e caches reais" não lista formatos. Fora de `data/`, o verificador deixava passar `.npy`, `.npz`, `.sqlite`, `.tsv`, `.csv.gz`, `prod.env` e o `manifesto.json` da revisão, que contém consultas (barrados desde `2cf1374`). O CI também não procura texto do corpus, porque não tem o corpus.
5. **Busca 6:** o texto "banco indisponível" está só no design.

---

## Qualidade do código

| Princípio | Situação |
| --------- | -------- |
| Mínimo de código, sem opções além do pedido | ✅ |
| A API não tem lógica de busca própria (AD-004) | ✅ |
| Mudanças fora da feature (`dados.ler_consultas`, trava na CPU, `checkout`) usadas por ela | ✅ |
| Testes ligados a critérios | ✅ |
| Guias seguidos | AD-006 e a matriz de `tasks.md` |

---

## Execução real

Em HEAD, com o corpus real, conexão somente leitura, PyTorch de CPU e sem chaves:

- 200 nos três modos. A primeira busca vetorial levou 14,3 s, com a carga do modelo, e a segunda, 0,12 s.
- 422 para 501 caracteres, `k=51`, modelo desconhecido e campo extra.
- 503 para a Jina sem chave.

O servidor foi encerrado.

---

## O que não foi verificado

- Instalação limpa, build de imagens e modo GPU: usei os registros do autor no scratchpad e a execução do CI em `d550baf`.
- `results/` do clone depois da T9: sem registro dos hashes. A garantia é a montagem somente para leitura e a comparação da rodada 2.
- `/perguntar` com o LLM real, fora o que o GIF mostra.
- CI em HEAD.

---

## Rastreabilidade

Situação depois da rodada 2:

| Requisito | Situação sugerida |
| --------- | ----------------- |
| RF13 (`/buscar`, `/perguntar`, `/saude` e OpenAPI) | Verificado |
| RF14, RNF01 | Verificado, menos a GPU em execução |
| RNF02, RNF03 | Verificado |
| RNF04, RNF05 | Verificado; falta o CI em HEAD |
| RNF06 e entregáveis | Verificado |
