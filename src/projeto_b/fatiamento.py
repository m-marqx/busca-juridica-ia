from typing import NamedTuple


class Trecho(NamedTuple):
    id: str
    documento_id: str
    ordem: int
    texto: str
    n_palavras: int


def janelas(palavras: list[str], tamanho=220, sobreposicao=40) -> list[list[str]]:
    # Para antes de uma janela que só repetiria a sobreposição: a última termina na última palavra.
    inicios = range(0, max(len(palavras) - sobreposicao, 1), tamanho - sobreposicao)
    return [palavras[i : i + tamanho] for i in inicios] if palavras else []


def fatiar(doc_id: str, enunciado: str, excerto: str | None) -> list[Trecho]:
    js = janelas((excerto or "").split())
    if not js:
        # Sem excerto não há janela: o trecho é só o enunciado, com n_palavras = 0.
        return [Trecho(f"{doc_id}:0", doc_id, 0, enunciado, 0)]
    return [
        Trecho(f"{doc_id}:{ordem}", doc_id, ordem, enunciado + "\n\n" + " ".join(j), len(j))
        for ordem, j in enumerate(js)
    ]
