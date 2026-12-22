"""Funções de busca compartilhadas por avaliação e API (AD-004)."""

from fractions import Fraction
from pathlib import Path
from typing import NamedTuple

from sqlalchemy import Connection, text

from projeto_b import db, embeddings, modelos

SQL_LEXICAL = Path(__file__).resolve().parents[2] / "sql" / "busca_lexical.sql"
SQL_DENSA = Path(__file__).resolve().parents[2] / "sql" / "busca_densa.sql"
EF_SEARCH = 100  # ajustado na feature 02 pelo recall


class Resultado(NamedTuple):
    documento_id: str
    score: float
    posicao: int  # começa em 1


def lexical(conn: Connection, consulta: str, k: int = 10) -> list[Resultado]:
    if not consulta.strip():
        return []
    linhas = conn.execute(
        text(SQL_LEXICAL.read_text(encoding="utf-8")), {"consulta": consulta, "k": k}
    )
    return [Resultado(id_, score, i) for i, (id_, score) in enumerate(linhas, start=1)]


def densa(
    conn: Connection, consulta: str, modelo: str, k: int = 10, n_trechos: int = 300
) -> list[Resultado]:
    if not consulta.strip():
        return []
    tabela = modelos.tabela(modelo)  # valida o slug antes de interpolar (AD-003)
    if motivo := db.motivo_indisponivel(conn, modelo):
        raise db.ModeloIndisponivel(motivo)
    qv = embeddings.codificar_consulta(modelo, consulta)
    ajuste, sql = SQL_DENSA.read_text(encoding="utf-8").format(tabela=tabela).split(";\n\n")
    # set_config(..., true) só vale na transação atual: os dois comandos rodam na mesma,
    # aberta pelo autobegin do SQLAlchemy (conexão em AUTOCOMMIT perderia o ajuste).
    conn.execute(text(ajuste), {"ef_search": str(EF_SEARCH)})
    linhas = conn.execute(text(sql), {"qv": qv, "n_trechos": n_trechos, "k": k})
    return [Resultado(id_, score, i) for i, (id_, score) in enumerate(linhas, start=1)]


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
) -> list[Resultado]:
    """Funde os `n_lex` primeiros da lexical e os `n_densa` primeiros da densa por RRF (AD-005)."""
    if not 0 <= k <= min(n_lex, n_densa):  # k negativo cortaria o fim da lista em silêncio
        raise ValueError(f"k={k} deve estar entre 0 e min(n_lex={n_lex}, n_densa={n_densa})")
    listas = [lexical(conn, consulta, n_lex), densa(conn, consulta, modelo, n_densa)]
    fundida = rrf([[r.documento_id for r in lista] for lista in listas], k_rrf)
    return [Resultado(id_, score, i) for i, (id_, score) in enumerate(fundida[:k], start=1)]
