"""Reordenação dos primeiros documentos da busca por cross-encoder (RF15)."""

import functools
import os
import threading
from collections.abc import Sequence

from projeto_b.fatiamento import cortar_excerto

MODELO_PADRAO = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
REVISAO_PADRAO = "1427fd652930e4ba29e8149678df786c240d8825"
N_DOCUMENTOS = 50  # os que vêm depois não são pontuados nem devolvidos
# Pelos mesmos motivos de embeddings._trava_cpu: uma carga só e um predict por vez.
_trava = threading.Lock()


class RerankIndisponivel(Exception):
    pass


@functools.cache
def _modelo():
    # Ponto de injeção dos testes: objeto com .predict(pares). Uma carga que falha não fica no
    # cache, então a próxima chamada tenta de novo.
    from sentence_transformers import CrossEncoder  # import pesado (torch) só ao reordenar

    nome = os.environ.get("RERANK_MODEL", "").strip() or MODELO_PADRAO
    revisao = REVISAO_PADRAO if nome == MODELO_PADRAO else None
    try:
        return CrossEncoder(nome, revision=revisao, device="cpu")
    # OSError: repositório inexistente, nome inválido, sem rede ou download incompleto. ValueError:
    # revisão inexistente ou pasta sem a configuração de um modelo.
    except (OSError, ValueError) as e:
        raise RerankIndisponivel(f"não foi possível carregar {nome!r}: {e}") from e


def _texto(doc) -> str:
    excerto = cortar_excerto(doc.excerto)
    return f"{doc.enunciado}\n\n{excerto}" if excerto else doc.enunciado


def reordenar(consulta: str, docs: Sequence, k: int) -> list[tuple[str, float]]:
    """Os `k` melhores (id, score) entre os primeiros N_DOCUMENTOS de `docs`; empate por id.

    Cada item de `docs` tem `.id`, `.enunciado` e `.excerto`. RerankIndisponivel se o modelo não
    carregar.
    """
    candidatos = docs[:N_DOCUMENTOS]
    if not candidatos:
        return []
    pares = [(consulta, _texto(doc)) for doc in candidatos]
    with _trava:
        scores = _modelo().predict(pares)
    pontuados = [(doc.id, float(score)) for doc, score in zip(candidatos, scores, strict=True)]
    return sorted(pontuados, key=lambda item: (-item[1], item[0]))[:k]
