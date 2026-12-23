"""Funções de busca compartilhadas por avaliação e API (AD-004)."""

from collections.abc import Sequence
from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

import numpy as np
from sqlalchemy import Connection, Row, text

from projeto_b import db, embeddings, modelos
from projeto_b.rerank import N_DOCUMENTOS, reordenar

SQL_LEXICAL = Path(__file__).resolve().parents[2] / "sql" / "busca_lexical.sql"
SQL_DENSA = Path(__file__).resolve().parents[2] / "sql" / "busca_densa.sql"
SQL_DENSA_FILTRADA = Path(__file__).resolve().parents[2] / "sql" / "busca_densa_filtrada.sql"
N_TRECHOS = 300  # trechos que a densa agrega por documento; o recall do HNSW usa o mesmo corte
# Referência exata: sem o índice só resta ler a tabela. O HNSW não tem bitmap scan nem index-only
# scan, e seqscan=on impede que os dois caminhos empatem se a sessão tiver desligado o seq scan.
SO_EXATA = (
    "SELECT set_config('enable_indexscan', 'off', true), set_config('enable_seqscan', 'on', true)"
)


class Resultado(NamedTuple):
    documento_id: str
    score: float
    posicao: int  # começa em 1


class Filtros(NamedTuple):
    """Igualdade exata em área e tema; anos inclusivos. Valor nulo no documento não satisfaz."""

    area: str | None = None
    tema: str | None = None
    ano_de: int | None = None
    ano_ate: int | None = None


def lexical(
    conn: Connection, consulta: str, k: int = 10, filtros: Filtros | None = None
) -> list[Resultado]:
    if not consulta.strip():
        return []
    parametros = {"consulta": consulta, "k": k, **(filtros or Filtros())._asdict()}
    linhas = conn.execute(text(SQL_LEXICAL.read_text(encoding="utf-8")), parametros)
    return [Resultado(id_, score, i) for i, (id_, score) in enumerate(linhas, start=1)]


def _sql_densa(modelo: str) -> tuple[str, str, str]:
    """As três partes de busca_densa.sql: ajustes, vizinhos e busca por documento."""
    tabela = modelos.tabela(modelo)  # valida o slug antes de interpolar (AD-003)
    ajustes, vizinhos, documentos = SQL_DENSA.read_text(encoding="utf-8").split(";\n\n")
    vizinhos = vizinhos.format(tabela=tabela)
    return ajustes, vizinhos, documentos.format(vizinhos=vizinhos)


def _ajustar(conn: Connection, ajustes: str, modelo: str, ef_search: int | None) -> None:
    # set_config(..., true) só vale na transação atual: o ajuste e a busca rodam na mesma
    # (conexão em AUTOCOMMIT perderia o ajuste).
    ef = modelos.EF_SEARCH[modelo] if ef_search is None else ef_search
    conn.execute(text(ajustes), {"ef_search": str(ef)})


def densa(
    conn: Connection,
    consulta: str,
    modelo: str,
    k: int = 10,
    n_trechos: int = N_TRECHOS,
    ef_search: int | None = None,
    dispositivo: str = "cpu",
    filtros: Filtros | None = None,
) -> list[Resultado]:
    """Documentos pelo melhor dos `n_trechos` mais próximos; sem `ef_search`, o do modelo.

    Com algum filtro, a busca é exata em todos os trechos elegíveis, sem esses dois limites.
    """
    if not consulta.strip():
        return []
    ajustes, _, sql = _sql_densa(modelo)
    parametros = {"n_trechos": n_trechos, "k": k}
    if filtros not in (None, Filtros()):
        sql = SQL_DENSA_FILTRADA.read_text(encoding="utf-8").format(tabela=modelos.tabela(modelo))
        parametros = {"k": k, **filtros._asdict()}
    if motivo := db.motivo_indisponivel(conn, modelo):
        raise db.ModeloIndisponivel(motivo)
    qv = embeddings.codificar_consulta(modelo, consulta, dispositivo)
    _ajustar(conn, ajustes, modelo, ef_search)  # na transação do autobegin
    linhas = conn.execute(text(sql), {"qv": qv, **parametros})
    return [Resultado(id_, score, i) for i, (id_, score) in enumerate(linhas, start=1)]


def _executar_trechos(
    conn: Connection,
    vetor: np.ndarray,
    modelo: str,
    n: int,
    exata: bool,
    ef_search: int | None,
    prefixo: str = "",
) -> Sequence[Row]:
    ajustes, vizinhos, _ = _sql_densa(modelo)
    with conn.begin():  # recusa conexão com transação aberta, sem encerrar a de quem chama
        _ajustar(conn, ajustes, modelo, ef_search)
        if exata:
            conn.exec_driver_sql(SO_EXATA)
        return conn.execute(text(prefixo + vizinhos), {"qv": vetor, "n_trechos": n}).all()


def densa_trechos(
    conn: Connection,
    vetor: np.ndarray,
    modelo: str,
    n: int,
    exata: bool,
    ef_search: int | None = None,
) -> list[str]:
    """IDs dos `n` trechos mais próximos de `vetor`, em ordem: pelo HNSW, como em `densa`, ou exata.

    Cada chamada abre e encerra a própria transação, e nada dela passa para a seguinte. `conn` não
    pode ter transação aberta, nem a do autobegin de uma leitura: nesse caso o SQLAlchemy levanta
    InvalidRequestError e a transação de quem chamou fica como estava.

    A aproximada não força o planner; `plano_trechos` diz o caminho que ele usa. Com ef_search < n,
    o HNSW continua em lotes (iterative scan) e o strict_order descarta o que chega fora de ordem.
    Pode devolver menos de `n` ids se o grafo ou os limites do iterative scan
    (`hnsw.max_scan_tuples`, `work_mem`) acabarem antes. Na exata, `ef_search` não tem efeito.
    """
    return [
        linha.trecho_id for linha in _executar_trechos(conn, vetor, modelo, n, exata, ef_search)
    ]


def plano_trechos(
    conn: Connection,
    vetor: np.ndarray,
    modelo: str,
    n: int,
    exata: bool,
    ef_search: int | None = None,
) -> dict:
    """Nó raiz do plano de `densa_trechos` com os mesmos argumentos, na mesma forma de transação."""
    argumentos = (conn, vetor, modelo, n, exata, ef_search)
    return _executar_trechos(*argumentos, prefixo="EXPLAIN (FORMAT JSON) ")[0][0][0]["Plan"]


def rrf(listas: list[list[str]], k: int = 60) -> list[tuple[str, float]]:
    """Reciprocal Rank Fusion: score = soma de 1/(k + posição), com posição a partir de 1."""
    # Fraction: em float, somas iguais podem diferir no último bit e furar o desempate por id.
    scores: dict[str, Fraction] = {}
    for lista in listas:
        for posicao, id_ in enumerate(lista, start=1):
            scores[id_] = scores.get(id_, 0) + Fraction(1, k + posicao)
    ordenados = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return [(id_, float(score)) for id_, score in ordenados]


def hibrida(
    conn: Connection,
    consulta: str,
    modelo: str,
    k: int = 10,
    n_lex: int = 100,
    n_densa: int = 100,
    k_rrf: int = 60,
    dispositivo: str = "cpu",
    filtros: Filtros | None = None,
    rerank: bool = False,
) -> list[Resultado]:
    """Funde os `n_lex` primeiros da lexical e os `n_densa` primeiros da densa por RRF (AD-005).

    Com `rerank`, um cross-encoder, sempre na CPU, reordena os 50 primeiros da fusão antes do corte
    em `k`: o score passa a ser o dele, e os documentos seguintes não são devolvidos.
    """
    if not 0 <= k <= min(n_lex, n_densa):  # k negativo cortaria o fim da lista em silêncio
        raise ValueError(f"k={k} deve estar entre 0 e min(n_lex={n_lex}, n_densa={n_densa})")
    listas = [
        lexical(conn, consulta, n_lex, filtros=filtros),
        densa(conn, consulta, modelo, n_densa, dispositivo=dispositivo, filtros=filtros),
    ]
    fundida = rrf([[r.documento_id for r in lista] for lista in listas], k_rrf)
    if rerank and fundida:
        ids = [id_ for id_, _ in fundida[:N_DOCUMENTOS]]
        sql = "SELECT id, enunciado, excerto FROM documento WHERE id = ANY(:ids)"
        docs = {doc.id: doc for doc in conn.execute(text(sql), {"ids": ids})}
        fundida = reordenar(consulta, [docs[id_] for id_ in ids], k)
    return [Resultado(id_, score, i) for i, (id_, score) in enumerate(fundida[:k], start=1)]
