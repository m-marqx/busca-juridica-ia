# Projeto B — busca semântica em jurisprudência do TCU

## O que é

Buscador da jurisprudência selecionada do Tribunal de Contas da União (TCU). Ele aceita perguntas em linguagem natural, devolve os acórdãos mais próximos e pode responder citando os acórdãos usados.

- **Dados:** 16.045 documentos do [JurisTCU](https://huggingface.co/datasets/LeandroRibeiro/JurisTCU), divididos em 64.855 trechos.
- **Busca:** lexical (PostgreSQL), densa (embeddings e pgvector) e híbrida (fusão das duas). O padrão é a densa com o modelo aberto bge-m3, que roda na própria máquina e não exige chave de API.
- **Avaliação:** as 150 consultas do gabarito público, com os resultados ao lado dos publicados no [artigo do dataset](https://arxiv.org/abs/2503.08379).
- **Entrega:** API HTTP com FastAPI e Docker Compose.

Filtros, reranqueamento e interface web em Next.js são [opcionais](.specs/features/05-opcionais/) e não estão implementados.

## Demonstração

![Swagger da API: GET /buscar devolve três acórdãos para "pagamento adiantado ao fornecedor", e POST /perguntar responde "Posso pagar o fornecedor antes da entrega?" citando um acórdão](docs/demo.gif)

*Dados sintéticos: o GIF usa os 30 documentos fictícios dos testes, não acórdãos reais. A resposta foi gerada pelo LLM principal, pelo OpenRouter.*

## Resultados

nDCG@10 × 100 por grupo de consultas. Vai de 0 a 100, e maior é melhor. Cada grupo tem 50 consultas: G1 vem do log de busca, G2 são expressões tiradas de perguntas escritas por um LLM e G3 são perguntas escritas por um LLM.

| Origem | Busca | Modelo | G1 | G2 | G3 |
| ------ | ----- | ------ | ---: | ---: | ---: |
| Projeto | Lexical (PostgreSQL) | - | 8,4 | 15,1 | 11,7 |
| Projeto | BM25 de referência | - | 28,2 | 56,1 | 53,0 |
| Projeto | Densa | e5-base | 28,6 | 46,5 | 51,3 |
| Projeto | Híbrida | e5-base | 20,4 | 36,6 | 36,8 |
| **Projeto** | **Densa (padrão)** | **bge-m3** | **43,3** | **60,1** | **63,7** |
| Projeto | Híbrida | bge-m3 | 25,7 | 39,8 | 40,8 |
| Projeto | Densa | Jina v4, 1.024 dimensões | 28,7 | 46,8 | 54,3 |
| Projeto | Híbrida | Jina v4, 1.024 dimensões | 19,3 | 37,3 | 36,4 |
| Artigo | BM25 (baseline) | - | 27,5 | 51,1 | 53,3 |
| Artigo | OpenAI.small | - | 44,5 | 58,8 | 60,9 |
| Artigo | OpenAI.large | - | 47,3 | 61,8 | 60,8 |

![Barras de nDCG@10 no G1: densa com bge-m3 43,3; densa com Jina v4 28,7; densa com e5-base 28,6; BM25 de referência 28,2; híbrida com bge-m3 25,7; híbrida com e5-base 20,4; híbrida com Jina v4 19,3; lexical 8,4. Referências do artigo: BM25 27,5 e OpenAI.large 47,3](results/ndcg10.png)

- **A densa com bge-m3 passa o BM25 do artigo nos três grupos.** Fica abaixo do OpenAI.large no G1 e no G2 e acima no G3.
- **A híbrida perde para a densa.** A fusão dá o mesmo peso à busca lexical do PostgreSQL, que é fraca nesse corpus. O notebook [`analise_erros.ipynb`](notebooks/analise_erros.ipynb) detalha.
- **O modelo comercial fica atrás do bge-m3.** O `jina-embeddings-v4` foi medido só com vetores reduzidos a 1.024 dimensões.
- **Diferenças pequenas para o artigo podem vir da fórmula.** O artigo não informa o ganho do nDCG; aqui ele é linear, igual à nota.

Tabelas completas: [métricas](results/metricas.csv) e [comparação com todos os métodos do artigo](results/comparacao.md).

## Como rodar

Você precisa do Docker com Compose. Não precisa de GPU nem de chave de API para buscar.

```bash
git clone https://github.com/m-marqx/projeto-b-juristcu.git
cd projeto-b-juristcu
cp .env.example .env
```

A cópia do `.env` é opcional: o Compose funciona sem ela. Use o arquivo para trocar `POSTGRES_PORT`, se a porta 5432 estiver ocupada, ou `API_PORT`, se for a 8000.

Os três comandos:

```bash
docker compose up -d
docker compose exec api python -m projeto_b ingerir --modelos bge-m3
docker compose exec api python -m projeto_b avaliar
```

O primeiro sobe o banco e a API. O segundo baixa o corpus, **gera os embeddings** e carrega o banco. O terceiro calcula as métricas em `data/resultados/`. A API fica em <http://localhost:8000/docs> e não precisa ser reiniciada depois da carga.

> **Uma instalação nova precisa gerar os embeddings do bge-m3:** cerca de 35 min em uma RTX 3070 (modo GPU) e cerca de 8 h na CPU, por estimativa. Se for interrompido, o comando continua de onde parou. Um parquet já pronto em `data/cache/emb/bge-m3.parquet` é reaproveitado, e [um notebook gera esse arquivo no Colab](notebooks/gerar_embeddings_colab.ipynb).

Depois da avaliação:

```bash
docker compose exec api python -m projeto_b conferir    # compara com results/metricas.csv
docker compose exec api python -m projeto_b grafico     # desenha data/resultados/ndcg10.png
docker compose exec api python -m projeto_b medir-api   # mede p50 e p95 de GET /buscar
```

`conferir` compara as 12 linhas de lexical, BM25, densa e híbrida com bge-m3. Aceita até 0,5 ponto de diferença na lexical e no BM25 e até 4 na densa e na híbrida. O índice HNSW do pgvector sai diferente a cada construção e pode perder consultas inteiras; uma em 50 vale até 2 pontos. Em 10 reconstruções com os mesmos vetores, só 2 ficaram em 0,5, e a maior diferença foi 4,0 ([AD-015](.specs/STATE.md#ad-015)).

### Modo GPU (opcional)

```bash
docker compose -f docker-compose.yml -f docker-compose.gpu.yml up -d --build
docker compose -f docker-compose.yml -f docker-compose.gpu.yml exec api python -m projeto_b ingerir --modelos bge-m3
```

Use os mesmos `-f` em todo comando. Exige driver NVIDIA 580 ou mais novo e, no Linux, o NVIDIA Container Toolkit. A imagem tem 10,1 GB; deixe cerca de 25 GB livres no disco para construí-la com folga. Nesse modo, codificar uma consulta levou 9,3 ms (p50).

Para gerar embeddings sem Docker ou usar a Jina, veja [docs/embeddings.md](docs/embeddings.md).

### O que foi reproduzido

Em 2026-12-22, o roteiro rodou em um clone limpo, com volumes novos, imagem de CPU e nenhuma chave de API. A maior diferença em `conferir` foi de 2,0 pontos.

**Os vetores do corpus inteiro não foram gerados nessa instalação.** Eles foram importados de parquets gerados antes. A geração do zero no contêiner foi comprovada só em um corpus sintético de 30 documentos (33 trechos). A geração completa na CPU nunca foi executada: as 8 h são uma estimativa.

| Item | Medido uma vez, valor aproximado |
| ---- | ------ |
| `ingerir`, com o parquet pronto | 107 s |
| `avaliar` | 88 s |
| Imagem da API (CPU) | 2,3 GB |
| Pesos do bge-m3 | 2,3 GB |
| Banco, com bge-m3 e e5-base | cerca de 2,8 GB |
| `data/`, com bge-m3 e e5-base | cerca de 580 MB |

### Usar a API

```bash
curl -G http://localhost:8000/buscar --data-urlencode "q=pagamento adiantado ao fornecedor" -d k=3

curl http://localhost:8000/perguntar -H "Content-Type: application/json" \
  -d '{"pergunta": "Posso pagar o fornecedor antes da entrega?"}'
```

Os exemplos são para bash. No Windows, a página `/docs` faz as mesmas chamadas pelo navegador.

| Endpoint | Parâmetro | Valores |
| -------- | --------- | ------- |
| `GET /buscar` | `q` | Obrigatório, de 1 a 500 caracteres |
| | `modo` | `densa` (padrão), `hibrida` ou `lexical` |
| | `modelo` | `bge-m3` (padrão), `e5-base` ou `jina`, se já ingerido; a lexical ignora |
| | `k` | De 1 a 50 (padrão: 10) |
| `POST /perguntar` | `pergunta` | Obrigatório, de 1 a 500 caracteres, em JSON; outro campo no corpo é erro |
| `GET /saude` | - | Verifica só a conexão com o banco |

| Erro | Quando |
| ---- | ------ |
| 422 | Parâmetro inválido, ou modelo desconhecido ou sem carga no banco |
| 503 | Banco fora do ar, dados ainda não ingeridos, modelo indisponível, falha da Jina ou LLM indisponível |

`/perguntar` exige `OPENROUTER_API_KEY` e `OPENROUTER_MODEL` no `.env`; `OPENROUTER_MODEL_FALLBACK`, o reserva, é opcional. Depois de defini-las, rode `docker compose up -d` de novo.

### Observações práticas

- **Primeira busca:** depois de iniciar, a primeira busca vetorial espera o modelo carregar (7,9 s medidos). A primeira com e5-base também baixa cerca de 1 GB.
- **Memória:** `ingerir` dentro do contêiner da API chegou ao limite de 6 GB usado no teste. Reserve memória suficiente para o Docker.
- **Linux:** os arquivos que a API cria em `data/` pertencem ao uid 1000.
- **Rede:** a porta da API é publicada só em `127.0.0.1`, porque não há autenticação.

## Arquitetura

```mermaid
flowchart LR
    cliente[Cliente HTTP] --> api[API FastAPI<br/>busca, RAG e bge-m3]
    cli[CLI<br/>ingerir e avaliar] --> db
    api --> db[(PostgreSQL 16<br/>texto e pgvector)]
    api -. "só em /perguntar" .-> llm[OpenRouter<br/>LLM]
    api -. "só com modelo=jina" .-> jina[API da Jina]
```

- **Um banco só.** Documentos, texto indexado, vetores e gabarito ficam no PostgreSQL, com uma tabela e um índice HNSW por modelo ([AD-003](.specs/STATE.md#ad-003)).
- **A avaliação mede o que a API usa.** `avaliar` e a API chamam as mesmas funções de busca ([AD-004](.specs/STATE.md#ad-004)).
- **Densa com bge-m3 por padrão.** Teve o melhor nDCG@10 e latência menor que a da híbrida ([AD-011](.specs/STATE.md#ad-011)).
- **GPU se houver.** A API pede a GPU para codificar a consulta e volta para a CPU sem ela ([AD-013](.specs/STATE.md#ad-013)).
- **LLM gratuito com reserva.** Os dois modelos vêm do OpenRouter ([AD-002](.specs/STATE.md#ad-002), [AD-014](.specs/STATE.md#ad-014)).

O projeto foi feito a partir de specs: [requisitos e tarefas por feature](.specs/features/) e [todas as decisões](.specs/STATE.md).

## Avaliação

Comandos, opções, arquivos gerados e a configuração do BM25 estão em [docs/avaliacao.md](docs/avaliacao.md).

### Métricas e Julgados@10

`avaliar` calcula P@10, R@10, MRR@10, nDCG@10 e Judged@10 (Julgados@10) por modo, modelo e grupo. Julgados@10 é a parte dos 10 primeiros resultados que tem nota no gabarito. Um documento sem nota conta como irrelevante.

| Busca | Julgados@10 no G1 | G2 | G3 |
| ----- | ---: | ---: | ---: |
| Densa, bge-m3 | 39,0% | 48,4% | 50,0% |
| BM25 de referência | 25,8% | 41,4% | 39,6% |
| Lexical | 7,0% | 12,4% | 9,6% |

Para saber quanto isso pesa, receberam nota os 184 resultados sem julgamento de 20 consultas sorteadas na busca lexical, a de menor Judged@10. Entre eles, 74 das 184 notas são positivas (40,2%), e o número vale só para essa busca ([resumo](results/avisos.txt)).

**Essas notas foram atribuídas por um LLM (Claude Opus 5.6) em 2026-12-22, a pedido do autor, e depois revisadas pelo autor, que mudou algumas.** Elas são separadas das notas do JurisTCU, que o artigo descreve como geradas pelo GPT-4 e revisadas por um especialista. As métricas deste projeto usam só as notas do JurisTCU.

### Recall do HNSW

O índice aproximado é comparado com a busca exata. Com `ef_search` 400, o maior valor testado e o usado na busca, o [recall médio](results/hnsw_recall.csv) fica abaixo da meta de 95% nos três modelos:

| Modelo | Recall médio | p95 com índice | p95 exata |
| ------ | ---: | ---: | ---: |
| bge-m3 | 94,8% | 12 ms | 164 ms |
| Jina v4, 1.024 dimensões | 94,4% | 13 ms | 166 ms |
| e5-base | 89,9% | 12 ms | 132 ms |

### Latência

São duas medições diferentes, ambas com a consulta codificada na CPU.

**HTTP, em `GET /buscar`** ([latencia_api.csv](results/latencia_api.csv)). A meta é p95 abaixo de 500 ms, e os dois modelos locais cumprem:

| Modelo | p50 | p95 | p95 nas 3 rodadas |
| ------ | ---: | ---: | ---: |
| bge-m3 | 88,83 ms | 100,90 ms | 94 a 109 ms |
| e5-base | 43,68 ms | 53,20 ms | 49 a 297 ms |

- **Protocolo:** busca densa, `k=10`, sem filtros, 150 consultas em sequência depois de 10 de aquecimento, na imagem de CPU, com a medição feita dentro do contêiner da API. A tabela traz a rodada mediana de três, pelo p95.
- **Máquina:** Intel Core i9-14900K, com a API limitada a 6 GB de memória e o banco a 3 GB.
- **Cache frio:** é a causa dos 297 ms do e5-base. Uma rodada extra do bge-m3, logo depois de reiniciar, teve p95 de 439 ms.
- **Fora da meta:** a Jina, porque depende da rede.

**Interna, só a função de busca** ([latencia.csv](results/latencia.csv)):

| Busca | Modelo | p50 | p95 |
| ----- | ------ | ---: | ---: |
| Lexical | - | 76 ms | 392 ms |
| BM25 de referência | - | 0,4 ms | 0,8 ms |
| Densa | e5-base | 37 ms | 41 ms |
| Híbrida | e5-base | 126 ms | 306 ms |
| Densa | bge-m3 | 77 ms | 85 ms |
| Híbrida | bge-m3 | 170 ms | 339 ms |
| Densa | Jina v4, 1.024 dimensões | 660 ms | 9.166 ms |
| Híbrida | Jina v4, 1.024 dimensões | 606 ms | 1.092 ms |

O tempo de gerar os embeddings dos trechos, na CPU e na GPU, é uma terceira medição e está em [docs/embeddings.md](docs/embeddings.md#escolha-do-dispositivo).

### RAG

`/perguntar` recupera cinco documentos com a densa e o bge-m3 e pede a resposta ao LLM. A resposta traz citações `[n]` ligadas aos acórdãos. Se os documentos não sustentam uma resposta, ela é uma recusa fixa. A avaliação usou as 50 consultas do G3 e [10 perguntas fora do domínio](tests/fixtures/fora_dominio.json):

| Modelo | Precisão das citações | Citações não julgadas | Respostas sem citação | Recusas no G3 | Recusas fora do domínio |
| ------ | ---: | ---: | ---: | ---: | ---: |
| `nvidia/nemotron-3.5-super-vl:free` (principal) | 77,8% | 21,0% | 0,0% | 0,0% | 10/10 |
| `nvidia/nemotron-3-ultra-550b-a55b:free` (reserva) | 81,1% | 18,9% | 0,0% | 0,0% | 10/10 |

A precisão das citações diz se o documento citado tem nota 2 ou 3 no gabarito, não se ele sustenta a frase. Isso foi conferido à mão em 30 respostas do modelo principal:

- **Fiéis:** 23 de 30 (76,7%). Tudo o que a resposta afirma está nos documentos recebidos.
- **Citações corretas:** 20 de 30 (66,7%). Cada citação da resposta sustenta a afirmação que acompanha.

As notas são do autor deste projeto. Depois, a pedido do autor, um LLM (Claude) releu a revisão e corrigiu o texto de 9 observações, sem mudar nenhuma nota. As respostas do modelo reserva não foram revisadas, por isso os dois percentuais dele estão vazios em [`rag_metricas.csv`](results/rag_metricas.csv).

## Limitações

- **Gabarito incompleto.** Documento não julgado conta como irrelevante, então as métricas tendem a subestimar a busca.
- **Notas do gabarito.** Foram geradas pelo GPT-4 e revisadas por um especialista, segundo o artigo.
- **Só jurisprudência selecionada.** A base tem enunciados e excertos, não o texto integral dos acórdãos.
- **Não é aconselhamento jurídico** e não substitui a pesquisa oficial de jurisprudência do TCU.
- **As respostas podem errar.** Na revisão manual, 7 das 30 não eram totalmente fiéis aos documentos.
- **`/perguntar` envia dados para fora.** A pergunta e os trechos recuperados vão para o provedor do modelo no OpenRouter, que pode registrar o conteúdo nas variantes gratuitas. Não envie dados pessoais nem sigilosos.
- **A Jina recebe a consulta só quando é escolhida**, com `modelo=jina` na densa ou na híbrida.
- **O HNSW varia entre reconstruções.** Duas instalações com os mesmos vetores podem diferir em alguns pontos na densa e na híbrida.
- **O recall do HNSW está abaixo da meta de 95%** nos três modelos.
- **A híbrida é pior que a densa** com os três modelos.

## Licença e atribuição

Os dados vêm do [JurisTCU](https://huggingface.co/datasets/LeandroRibeiro/JurisTCU) (Fernandes et al., [arXiv:2503.08379](https://arxiv.org/abs/2503.08379)), publicado sob [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). O projeto remove o HTML dos textos e os divide em trechos. Os arquivos não são versionados neste repositório; `ingerir` os baixa. Decisões e atos oficiais não têm proteção de direito autoral (Lei 9.610/1998, art. 8º, IV).

O código deste repositório está sob a [licença MIT](LICENSE). Ela não cobre os dados do JurisTCU, que seguem a licença acima.
