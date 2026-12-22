"""Cliente do endpoint de embeddings da Jina AI (RF04), usado só na comparação (AD-001)."""

import functools
import math
import os
import random
import re
import time

import httpx
import numpy as np

from projeto_b import modelos
from projeto_b.fatiamento import Trecho

URL = "https://api.jina.ai/v1/embeddings"
LOTE = 64  # textos por requisição
TIMEOUT = 60.0
ESPERAS = (1, 2, 4, 8, 16)  # segundos antes de cada nova tentativa
# O v4 em 1.024 dimensões volta em precisão reduzida, com norma ~0,998; o corte sem renormalizar
# daria ~0,70. A busca usa cosseno, que ignora essa diferença de escala.
TOLERANCIA_NORMA = 1e-2


class ErroJina(Exception):
    """Falha definitiva da API; a mensagem nunca contém a chave."""


@functools.cache
def _cliente() -> httpx.Client:
    # Ponto de injeção dos testes; o cliente único reaproveita a conexão entre os lotes.
    return httpx.Client()


def _chave() -> str:
    chave = os.environ.get("JINA_API_KEY")
    if not chave:
        raise RuntimeError("JINA_API_KEY não definida")
    # Um cabeçalho inválido faria o httpx citar a chave inteira na mensagem da exceção.
    if not re.fullmatch(r"[!-~]+", chave):
        raise RuntimeError("JINA_API_KEY contém espaço, quebra de linha ou caractere não ASCII")
    return chave


def _enviar(chave: str, corpo: dict) -> httpx.Response:
    for espera in (*ESPERAS, None):
        try:
            resposta = _cliente().post(
                URL, json=corpo, headers={"Authorization": f"Bearer {chave}"}, timeout=TIMEOUT
            )
        except httpx.RequestError as e:
            falha = type(e).__name__  # só o tipo: a exceção do httpx guarda a requisição
        else:
            status = resposta.status_code
            if status == 200:
                return resposta
            if status in (401, 403):
                raise ErroJina(f"chave Jina inválida (HTTP {status})")
            falha = f"HTTP {status}: {resposta.text.replace(chave, '***')[:300]}"
            if status != 429 and status < 500:
                raise ErroJina(f"API Jina recusou a requisição: {falha}")
        if espera is not None:
            time.sleep(espera)
    # Fora do except, para a exceção do httpx não ficar encadeada em __context__.
    raise ErroJina(f"API Jina falhou após {len(ESPERAS)} novas tentativas: {falha}")


def _ler(resposta: httpx.Response, n: int, dim: int) -> tuple[np.ndarray, int]:
    falha = None
    try:
        dados = resposta.json()
        itens = sorted(dados["data"], key=lambda item: item["index"])
        indices = [item["index"] for item in itens]
        vetores = np.array([item["embedding"] for item in itens], dtype=np.float32)
        tokens = dados["usage"]["total_tokens"]
    except (KeyError, TypeError, ValueError) as e:
        falha = type(e).__name__
    if falha:  # fora do except: o JSONDecodeError encadeado guardaria o corpo da resposta
        raise ErroJina(f"resposta malformada da API Jina ({falha})")
    if indices != list(range(n)):
        raise ErroJina(f"API Jina devolveu {len(indices)} vetores ou índices errados para {n}")
    if not isinstance(tokens, int):
        raise ErroJina("resposta malformada da API Jina (uso de tokens inválido)")
    if vetores.shape != (n, dim):
        raise ErroJina(f"API Jina devolveu vetores de dimensão {vetores.shape[-1]}, não {dim}")
    # NaN e infinito também reprovam aqui; null no JSON vira NaN no float32 sem erro do numpy.
    if not (np.abs(np.linalg.norm(vetores, axis=1) - 1) <= TOLERANCIA_NORMA).all():
        raise ErroJina("API Jina devolveu vetor sem norma unitária ou com valor não finito")
    return vetores, tokens


def codificar(textos: list[str], task: str) -> tuple[np.ndarray, int]:
    """Vetores float32 na ordem de `textos` e tokens usados.

    `task` é "retrieval.passage" (trechos) ou "retrieval.query" (consultas). Uma falha descarta os
    lotes anteriores da mesma chamada: para gravar cada lote concluído, chame com no máximo `LOTE`
    textos. Variável de ambiente ausente é RuntimeError; falha definitiva da API é ErroJina.
    """
    chave, modelo, dim = _chave(), modelos.modelo_id("jina"), modelos.MODELOS["jina"].dim
    blocos, total = [np.empty((0, dim), np.float32)], 0
    for i in range(0, len(textos), LOTE):
        lote = textos[i : i + LOTE]
        corpo = {
            "model": modelo,
            "input": lote,
            "task": task,
            "dimensions": dim,
            "normalized": True,
            "truncate": True,
        }
        vetores, tokens = _ler(_enviar(chave, corpo), len(lote), dim)
        blocos.append(vetores)
        total += tokens
    return np.concatenate(blocos), total


def estimar(trechos: list[Trecho], amostra: int = 200, semente: int = 42) -> int:
    """Tokens estimados para codificar todos os `trechos`, a partir de uma amostra sorteada.

    Arredonda para cima, para não subestimar o gasto.
    """
    if not trechos:
        return 0
    sorteados = random.Random(semente).sample(trechos, min(amostra, len(trechos)))
    _, tokens = codificar([t.texto for t in sorteados], "retrieval.passage")
    return math.ceil(tokens * len(trechos) / len(sorteados))
