"""Funções de busca compartilhadas por avaliação e API (AD-004)."""

from pathlib import Path
from typing import NamedTuple

from sqlalchemy import Connection, text

SQL_LEXICAL = Path(__file__).resolve().parents[2] / "sql" / "busca_lexical.sql"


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
