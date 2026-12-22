"""Escolha entre CPU e GPU para a geração local de embeddings, por medição (RF03.5-10).

`comparar` mede a mesma amostra na CPU e depois na GPU e grava a decisão em
`data/cache/dispositivos/`. `escolher` reaproveita a decisão compatível ou manda medir, e confere a
GPU antes de cada geração. O módulo não lê nem altera o parquet de vetores.
"""

import gc
import hashlib
import json
import os
import platform
import random
import re
import statistics
import subprocess
import time
from collections.abc import Callable, Iterable
from contextlib import suppress
from importlib import metadata
from pathlib import Path
from typing import Any, NamedTuple

import numpy as np

from projeto_b import config

VERSAO_PROTOCOLO = 1  # muda quando amostra, rodadas ou regra mudarem: invalida as decisões gravadas
AMOSTRA = 32
SEMENTE = 42
RODADAS = 3
PRECISAO = "float32"  # dtype com que `carregar` deve abrir o modelo nos dois dispositivos
TOLERANCIA_NORMA = 1e-3

# Textos fixos do PyTorch para falhas de driver, runtime e kernels. A caixa importa: "cuda:0"
# aparece também em erros de dados ou de modelo, que não são falha da GPU.
_MENSAGEM_CUDA = re.compile("CUDA|cuDNN|NVIDIA")


class VetoresInvalidos(Exception):
    pass


class Escolha(NamedTuple):
    dispositivo: str  # o que usar agora: "cpu" ou "cuda"
    preferencia: str  # o que a medição decidiu
    motivo: str | None  # por que a GPU ficou de fora, quando não foi por ser mais lenta


def _torch():
    # Ponto de injeção dos testes: import pesado, só ao medir ou conferir a GPU.
    import torch

    return torch


def _driver() -> str | None:
    # Ponto de injeção dos testes. O PyTorch não expõe a versão do driver; o nvidia-smi vem com ele.
    comando = ["nvidia-smi", "--query-gpu=driver_version", "--format=csv,noheader"]
    try:
        saida = subprocess.run(comando, capture_output=True, text=True, timeout=10, check=True)
    except (OSError, subprocess.SubprocessError):
        return None
    return saida.stdout.split("\n")[0].strip() or None  # uma linha por GPU, mesmo driver


def _cpu() -> str:
    # Ponto de injeção dos testes. No Linux, platform.processor() não traz o modelo da CPU.
    with suppress(OSError):
        texto = Path("/proc/cpuinfo").read_text(encoding="utf-8")
        if nome := re.search(r"^model name\s*:\s*(.+)$", texto, re.MULTILINE):
            return nome[1]
    return platform.processor()


def _motivo(erro: Exception) -> str:
    # Só a primeira linha: as mensagens do PyTorch anexam pilhas e orientações longas.
    return f"{type(erro).__name__}: {str(erro).partition('\n')[0]}"


def falha_cuda(erro: Exception) -> bool:
    """True se o erro é próprio da GPU (ausente, incompatível, sem memória) e a CPU pode assumir.

    Erros de dados ou de modelo devolvem False e devem ser propagados.
    """
    cuda = _torch().cuda
    proprios = (cuda.OutOfMemoryError, cuda.AcceleratorError, cuda.DeferredCudaCallError)
    return isinstance(erro, proprios) or (
        isinstance(erro, RuntimeError | AssertionError)
        and _MENSAGEM_CUDA.search(str(erro)) is not None
    )


def verificar_cuda() -> str | None:
    """None se a GPU é utilizável agora; senão, o motivo. Chamar antes de cada geração na GPU."""
    torch = _torch()
    if not torch.cuda.is_available():
        return "CUDA indisponível no PyTorch instalado"
    try:
        # is_available só conta dispositivos: driver ou arquitetura incompatível e falta de memória
        # aparecem ao alocar e executar. O .item() espera o resultado.
        x = torch.ones((256, 256), device="cuda")
        (x @ x)[0, 0].item()
    except Exception as e:  # sem modelo nem dados aqui: qualquer falha é da GPU
        return _motivo(e)
    return None


def liberar_cuda() -> None:
    """Devolve a memória da GPU. Chamar fora do `except` e sem referências ao modelo."""
    gc.collect()
    with suppress(RuntimeError):  # contexto CUDA já quebrado não pode impedir a volta à CPU
        _torch().cuda.empty_cache()


def _gpu() -> dict | None:
    """Identidade da GPU que o PyTorch enxerga; None se não dá para ler agora."""
    cuda = _torch().cuda
    if not cuda.is_available():
        return None
    try:
        gpu = cuda.get_device_properties()
    except Exception:  # driver instável: identidade desconhecida, não outra GPU
        return None
    return {"nome": gpu.name, "memoria_total_bytes": gpu.total_memory, "driver": _driver()}


def _configuracao(identidade: dict, batch_size: int) -> dict:
    """Chave da decisão: só campos legíveis mesmo com a CUDA fora do ar."""
    torch = _torch()
    return {
        "versao_protocolo": VERSAO_PROTOCOLO,
        "identidade": identidade,
        "batch_size": batch_size,
        "precisao": PRECISAO,
        "cpu": _cpu(),
        "threads": torch.get_num_threads(),
        "runtime": {
            "torch": str(torch.__version__),
            "cuda": torch.version.cuda,
            "sentence-transformers": metadata.version("sentence-transformers"),
            "transformers": metadata.version("transformers"),
        },
    }


def _arquivo(configuracao: dict) -> Path:
    chave = hashlib.sha256(json.dumps(configuracao, sort_keys=True).encode("utf-8")).hexdigest()
    return config.DATA_DIR / "cache" / "dispositivos" / f"{chave[:16]}.json"


def _ler(configuracao: dict) -> dict | None:
    try:
        return json.loads(_arquivo(configuracao).read_text(encoding="utf-8"))
    except (FileNotFoundError, ValueError):  # ausente ou ilegível: mede de novo
        return None


def _gravar(decisao: dict) -> None:
    # Escreve ao lado e troca com os.replace: uma falha preserva a decisão anterior.
    destino = _arquivo(decisao["configuracao"])
    destino.parent.mkdir(parents=True, exist_ok=True)
    tmp = destino.with_name(destino.name + ".tmp")
    try:
        tmp.write_text(json.dumps(decisao, ensure_ascii=False, indent=2), encoding="utf-8")
        os.replace(tmp, destino)
    finally:
        tmp.unlink(missing_ok=True)


def _mediu_gpu(decisao: dict) -> bool:
    return decisao["mediana_ms"]["cuda"] is not None


def _mesma_gpu(decisao: dict, gpu: dict | None) -> bool:
    # O que não dá para ler agora não prova troca: sem CUDA a geração vai para a CPU de qualquer
    # modo, e o driver some quando o nvidia-smi falha. O que é legível tem de bater.
    if gpu is None:
        return True
    gravada = decisao["gpu"] or {}
    if gpu["driver"] is None or gravada.get("driver") is None:
        gpu, gravada = gpu | {"driver": None}, gravada | {"driver": None}
    return gravada == gpu


def _sha1(texto: str) -> str:
    return hashlib.sha1(texto.encode("utf-8")).hexdigest()


def _amostra(textos: Iterable[str]) -> tuple[str, ...]:
    distintos = sorted(set(textos), key=_sha1)
    return tuple(random.Random(SEMENTE).sample(distintos, min(AMOSTRA, len(distintos))))


def _validar(vetores: np.ndarray, quantidade: int, dim: int) -> None:
    if vetores.shape != (quantidade, dim):
        raise VetoresInvalidos(f"formato {vetores.shape}, esperado {(quantidade, dim)}")
    if not np.isfinite(vetores).all():
        raise VetoresInvalidos("valores não finitos")
    if (np.abs(np.linalg.norm(vetores, axis=1) - 1) > TOLERANCIA_NORMA).any():
        raise VetoresInvalidos("vetores sem norma 1")


def _medir(
    dispositivo: str,
    carregar: Callable[[str], Any],
    amostra: tuple[str, ...],
    dim: int,
    batch_size: int,
    relogio: Callable[[], int],
) -> list[float]:
    """Tempos em ms das rodadas, sem o aquecimento. Carga e validação ficam fora do relógio."""
    modelo = carregar(dispositivo)
    # As operações CUDA são assíncronas: sem sincronizar, o relógio mede só o enfileiramento.
    sincronizar = _torch().cuda.synchronize if dispositivo == "cuda" else lambda: None
    tempos = []
    for _ in range(1 + RODADAS):
        textos = list(amostra)
        sincronizar()
        inicio = relogio()
        vetores = np.asarray(
            modelo.encode(textos, batch_size=batch_size, normalize_embeddings=True)
        )
        sincronizar()
        tempos.append((relogio() - inicio) / 1e6)
        _validar(vetores, len(amostra), dim)
    return tempos[1:]


def comparar(
    identidade: dict,
    batch_size: int,
    textos: Iterable[str],
    carregar: Callable[[str], Any],
    relogio: Callable[[], int] = time.perf_counter_ns,
) -> dict | None:
    """Mede a amostra na CPU e depois na GPU, grava e devolve a decisão; None se não há textos.

    `textos` já vêm com o prefixo do modelo, como na geração. `carregar(dispositivo)` devolve um
    codificador novo com `.encode`, em `PRECISAO`, sem guardar referência: só um modelo fica
    carregado por vez. Falha da CPU interrompe a comparação; falha própria da GPU deixa as medidas
    dela nulas e não substitui uma decisão válida já gravada para a mesma GPU.
    """
    amostra = _amostra(textos)
    if not amostra:
        print("dispositivos: sem textos para a amostra; nenhuma preferência definida", flush=True)
        return None
    medir = (carregar, amostra, identidade["dim"], batch_size, relogio)

    tempos: dict[str, list[float] | None] = {"cpu": _medir("cpu", *medir), "cuda": None}
    gc.collect()  # solta o modelo da CPU antes de carregar o da GPU
    motivo = verificar_cuda()
    if motivo is None:
        try:
            tempos["cuda"] = _medir("cuda", *medir)
        except Exception as e:
            if not isinstance(e, VetoresInvalidos) and not falha_cuda(e):
                raise
            motivo = _motivo(e)
        liberar_cuda()  # fora do except: a exceção prende os tensores do quadro que falhou

    mediana = {d: t and statistics.median(t) for d, t in tempos.items()}
    gpu_venceu = mediana["cuda"] is not None and mediana["cuda"] < mediana["cpu"]
    decisao = {
        "configuracao": _configuracao(identidade, batch_size),
        "gpu": _gpu(),
        "amostra": {
            "hash": hashlib.sha256("".join(map(_sha1, amostra)).encode("ascii")).hexdigest(),
            "quantidade": len(amostra),
        },
        "tempos_ms": tempos,
        "mediana_ms": mediana,
        "trechos_s": {d: m and len(amostra) / (m / 1000) for d, m in mediana.items()},
        "aceleracao": mediana["cuda"] and mediana["cpu"] / mediana["cuda"],
        "preferencia": "cuda" if gpu_venceu else "cpu",
        "motivo": motivo,
    }
    _imprimir(decisao)
    anterior = _ler(decisao["configuracao"])
    if (
        motivo is not None
        and anterior is not None
        and _mediu_gpu(anterior)
        and _mesma_gpu(anterior, decisao["gpu"])
    ):
        print("dispositivos: mantida a decisão anterior, que mediu a GPU", flush=True)
    else:
        _gravar(decisao)
    return decisao


def _imprimir(decisao: dict) -> None:
    amostra = decisao["amostra"]
    print(f"dispositivos: amostra {amostra['hash'][:12]}, {amostra['quantidade']} textos")
    for dispositivo, mediana in decisao["mediana_ms"].items():
        if mediana is None:
            print(f"  {dispositivo}: sem medição ({decisao['motivo']})")
        else:
            vazao = decisao["trechos_s"][dispositivo]
            print(f"  {dispositivo}: mediana {mediana:.1f} ms, {vazao:.1f} trechos/s")
    if decisao["aceleracao"] is not None:
        print(f"  tempo CPU/GPU: {decisao['aceleracao']:.2f}x")
    print(f"  preferência: {decisao['preferencia']}", flush=True)


def escolher(
    identidade: dict,
    batch_size: int,
    textos: Iterable[str],
    carregar: Callable[[str], Any],
    relogio: Callable[[], int] = time.perf_counter_ns,
) -> Escolha:
    """Dispositivo do modo `auto`: decisão compatível gravada ou, sem ela, uma nova comparação.

    Chamar só com textos pendentes; os parâmetros são os de `comparar`.
    """
    decisao = _ler(_configuracao(identidade, batch_size))
    motivo = None
    if decisao is None:
        medir = True
    elif _mediu_gpu(decisao):
        medir = not _mesma_gpu(decisao, _gpu())
    else:  # a GPU não foi medida: volta a ser considerada assim que funcionar
        motivo = verificar_cuda()
        medir = motivo is None
    if medir:
        decisao = comparar(identidade, batch_size, textos, carregar, relogio)
        motivo = decisao["motivo"]

    preferencia = decisao["preferencia"]
    if preferencia == "cuda":
        motivo = verificar_cuda()
    escolha = Escolha(
        "cuda" if preferencia == "cuda" and not motivo else "cpu", preferencia, motivo
    )
    print(
        f"dispositivos: usando {escolha.dispositivo} (preferência: {preferencia}"
        + (f"; {motivo})" if motivo else ")"),
        flush=True,
    )
    return escolha
