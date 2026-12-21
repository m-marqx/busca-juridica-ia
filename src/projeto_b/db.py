"""Conexão com o PostgreSQL e criação do esquema."""

from pathlib import Path

from pgvector.psycopg import register_vector
from psycopg.types import TypeInfo
from sqlalchemy import Connection, Engine, create_engine, event

from projeto_b import config, modelos

ESQUEMA = Path(__file__).resolve().parents[2] / "sql" / "schema.sql"


def engine() -> Engine:
    eng = create_engine(config.database_url())

    @event.listens_for(eng, "connect")
    def _registrar_vector(dbapi_conn, _registro):
        # Banco novo ainda sem a extensão: criar_esquema registra depois de criá-la.
        if TypeInfo.fetch(dbapi_conn, "vector") is not None:
            register_vector(dbapi_conn)

    return eng


def criar_esquema(conn: Connection) -> None:
    # exec_driver_sql sem parâmetros: o SQLAlchemy não interpreta ":"/"$" e o psycopg
    # aceita vários comandos (inclusive o bloco DO $$) numa só chamada.
    conn.exec_driver_sql(ESQUEMA.read_text(encoding="utf-8"))
    register_vector(conn.connection.driver_connection)


def criar_tabela_emb(conn: Connection, slug: str, dim: int) -> None:
    tabela = modelos.tabela(slug)  # valida o slug antes de interpolar (AD-003)
    if not isinstance(dim, int) or dim <= 0:
        raise ValueError(f"dimensão inválida: {dim!r}")
    conn.exec_driver_sql(
        f"CREATE TABLE IF NOT EXISTS {tabela} ("
        "trecho_id text PRIMARY KEY REFERENCES trecho(id) ON DELETE CASCADE, "
        f"vetor vector({dim}) NOT NULL)"
    )
    conn.exec_driver_sql(
        f"CREATE INDEX IF NOT EXISTS {tabela}_hnsw ON {tabela} "
        "USING hnsw (vetor vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )
