# Gerar e carregar embeddings

Referência para gerar os vetores fora do Docker. O roteiro com o Compose está no [README](../README.md#como-rodar).

O ambiente padrão roda em CPU e precisa só do [uv](https://docs.astral.sh/uv/):

```
uv sync
uv run python -m projeto_b embeddar --modelo bge-m3
```

`embeddar` baixa o corpus e grava `data/cache/emb/<modelo>.parquet`, sem usar o banco. Se for interrompido, rode de novo: só o que falta é codificado.

## GPU NVIDIA (opcional)

O `uv.lock` fixa o PyTorch de CPU, e um `uv sync` ou `uv run` comum o reinstala. Por isso a versão CUDA fica em um ambiente separado, usado com `--no-sync`. O CUDA 13 exige [driver NVIDIA 580 ou mais novo](https://docs.nvidia.com/deploy/cuda-compatibility/minor-version-compatibility.html).

No PowerShell:

```powershell
$env:UV_PROJECT_ENVIRONMENT = ".venv-cuda"
uv sync --locked --no-install-package torch
uv pip install --python .venv-cuda --index-url https://download.pytorch.org/whl/cu132 "torch==2.16.0"
uv run --no-sync python -m projeto_b embeddar --modelo bge-m3
```

No bash, troque a primeira linha por `export UV_PROJECT_ENVIRONMENT=.venv-cuda`. A variável vale só para o terminal atual. Enquanto ela estiver definida, use `--no-sync` em todo `uv run`, inclusive no `ingerir`. A versão do PyTorch deve ser a mesma do `uv.lock`.

Sem GPU local, o notebook [`gerar_embeddings_colab.ipynb`](../notebooks/gerar_embeddings_colab.ipynb) gera o parquet do bge-m3 no Colab.

## Escolha do dispositivo

Na primeira geração de cada modelo, o comando mede até 32 textos na CPU e na GPU e usa o mais rápido. A decisão fica em `data/cache/dispositivos/` e é refeita quando mudam o hardware, o lote ou as versões. Se a GPU não estiver disponível ou falhar, a geração segue na CPU.

Medianas da geração de embeddings, com os mesmos 32 trechos, no Windows, com uma RTX 3070 de 8 GB. Não é a latência da busca:

| Modelo | Lote | CPU | GPU | CPU/GPU |
| ------ | ---- | --- | --- | ------- |
| e5-base | 32 | 6.331,8 ms | 337,2 ms | 18,78x |
| bge-m3 | 16 | 14.755,8 ms | 1.000,7 ms | 14,75x |

Opções de `embeddar`:

| Opção | Efeito |
| ----- | ------ |
| `--modelo` | `e5-base` (padrão), `bge-m3` ou `jina` (veja [Modelo da Jina](#modelo-da-jina-opcional)) |
| `--dispositivo auto\|cpu\|cuda` | `auto` (padrão) usa a medição; `cpu` e `cuda` valem só para a execução e não mudam a preferência |
| `--batch-size N` | Tamanho do lote (padrão: 32). Em um teste, o bge-m3 usou até 3,2 GB de memória da GPU com lote 16 e 4,1 GB com lote 32 |
| `--comparar-dispositivos` | Só refaz a medição, sem gerar vetores |
| `--regenerar` | Descarta o cache e começa outro |

## Modelo da Jina (opcional)

A busca não precisa de chave de API. O modelo da Jina AI entra só na comparação, com `JINA_API_KEY` e `JINA_MODEL` definidas no ambiente. A rodada publicada usa o `jina-embeddings-v4` com vetores reduzidos a 1.024 dimensões; o padrão dele é 2.048, acima do limite do índice HNSW do pgvector.

```
uv run python -m projeto_b embeddar --modelo jina --estimar
uv run python -m projeto_b embeddar --modelo jina --confirmar
```

O primeiro comando codifica 200 trechos e estima os tokens do corpus inteiro. O segundo gera os vetores e gasta tokens da conta. Sem `--confirmar`, nada é gerado.

Cada lote é gravado ao terminar, e rodar de novo retoma do ponto em que parou. Isso importa em chaves com limite baixo: com 100.000 tokens por minuto, a API recusa parte dos lotes, e o comando pode sair com erro várias vezes antes de terminar o corpus.

## Carregar no banco

Com o PostgreSQL no ar (`docker compose up -d db`) e `DATABASE_URL` definida como em [`.env.example`](../.env.example), `--modelos` recebe a lista separada por vírgula:

```
uv run python -m projeto_b ingerir --modelos e5-base,bge-m3
```

Vetores que já estão no cache não são recodificados. Os que faltam são gerados nesse comando, que também aceita `--dispositivo`. A exceção é a Jina: a ingestão só aceita o cache completo e nunca chama a API.

Se o banco já tem o modelo com outra configuração, ou uma tabela de origem desconhecida, o comando para e mostra o que fazer. `--substituir-modelo` autoriza a troca.
