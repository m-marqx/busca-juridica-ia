"""BM25 de referência em memória, com índice em disco (RF10).

Confirmado no artigo do JurisTCU (arXiv:2503.08379v1, seções 4.1.1 e 4.1.3): k1 = 1,2, b = 0,75 e
índice sobre os campos ENUNCIADO e EXCERTO.

O artigo não informa o motor de busca, a variante do BM25 nem o preparo do texto. São escolhas
deste projeto, então o resultado não é uma reprodução exata do BM25 publicado:

- Variante `lucene` do bm25s: idf = ln(1 + (N - df + 0,5) / (df + 0,5)), sem o fator (k1 + 1).
- Texto sem HTML (AD-009), ENUNCIADO e EXCERTO juntos num campo só.
- Tokenização: forma Unicode NFC, minúsculas, sequências de letras, dígitos e "_" (`\\w+`, inclusive
  de um caractere) e remoção das 207 stopwords em português do bm25s, que incluem "não".
- Acentos preservados ("licitacao" não encontra "licitação") e nenhum stemming.

Consulta e documentos passam pela mesma tokenização.
"""

import hashlib
import json
import unicodedata
from pathlib import Path
from typing import NamedTuple

import bm25s
import numpy as np
import pandas as pd
from bm25s.stopwords import STOPWORDS_PORTUGUESE

from projeto_b.busca import Resultado

# Tudo que muda o índice fica explícito aqui e entra na identidade do cache.
PONTUACAO = {"k1": 1.2, "b": 0.75, "method": "lucene"}
TOKENIZACAO = {
    "lower": True,
    "token_pattern": r"\w+",
    "stopwords": list(STOPWORDS_PORTUGUESE),
    "stemmer": None,
}
FORMA_UNICODE = "NFC"  # 28 documentos têm acentos decompostos, que `\w+` partiria em dois termos


def _tokenizar(textos: list[str], return_ids: bool):
    textos = [unicodedata.normalize(FORMA_UNICODE, t) for t in textos]
    return bm25s.tokenize(textos, return_ids=return_ids, show_progress=False, **TOKENIZACAO)


class BM25Ref(NamedTuple):
    ids: list[str]  # documento_id de cada linha do índice, em ordem crescente
    indice: bm25s.BM25

    def buscar(self, consulta: str, k: int = 10) -> list[Resultado]:
        termos = _tokenizar([consulta], return_ids=False)[0]
        if not termos:
            return []
        # Sem BM25.retrieve: ele corta empates em ordem arbitrária, completa o top k com
        # documentos de score 0 e falha quando k passa do tamanho do corpus.
        scores = self.indice.get_scores(termos)
        achados = np.flatnonzero(scores)  # na variante lucene, todo termo presente soma > 0
        ordem = achados[np.argsort(-scores[achados], kind="stable")][:k]
        return [Resultado(self.ids[i], float(scores[i]), p) for p, i in enumerate(ordem, start=1)]


def _identidade(ids: list[str], textos: list[str]) -> dict:
    corpus = hashlib.sha256()
    for par in zip(ids, textos, strict=True):
        corpus.update(json.dumps(par).encode())
    return {
        "bm25s": bm25s.__version__,
        "corpus": corpus.hexdigest(),
        "pontuacao": PONTUACAO,
        "tokenizacao": {"forma_unicode": FORMA_UNICODE, **TOKENIZACAO},
    }


def _manifesto(identidade: dict, cache: Path) -> bytes:
    # O hash dos arquivos presentes invalida índice ausente, danificado ou interrompido no meio
    # da gravação, mesmo por cima de um índice anterior.
    arquivos = {
        p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(cache.glob("*.index.*"))
    }
    conteudo = {"identidade": identidade, "arquivos": arquivos}
    return json.dumps(conteudo, ensure_ascii=False, indent=2).encode()


def construir(docs: pd.DataFrame, cache: Path) -> BM25Ref:
    """Índice BM25 de `docs` (colunas id, enunciado e excerto), reaproveitado do diretório `cache`.

    O cache só é lido com a mesma identidade: corpus (ids e textos, em qualquer ordem de linhas),
    tokenização, parâmetros de pontuação e versão do bm25s. Caso contrário, o índice é refeito.
    """
    # Em ordem de id, a posição no índice já desempata por documento_id crescente.
    docs = docs.sort_values("id")
    ids = docs.id.tolist()
    textos = (docs.enunciado.fillna("") + "\n" + docs.excerto.fillna("")).tolist()
    identidade = _identidade(ids, textos)
    manifesto = cache / "identidade.json"
    if manifesto.exists() and manifesto.read_bytes() == _manifesto(identidade, cache):
        return BM25Ref(ids, bm25s.BM25.load(cache))

    indice = bm25s.BM25(**PONTUACAO)
    indice.index(_tokenizar(textos, return_ids=True), show_progress=False)
    indice.save(cache, show_progress=False)
    manifesto.write_bytes(_manifesto(identidade, cache))
    return BM25Ref(ids, indice)
