import pytest
from sqlalchemy import create_engine, make_url, text

from projeto_b import config
from projeto_b import db as db_mod

BANCO_TESTE = "projeto_b_test"


@pytest.fixture(scope="session")
def url_teste() -> str:
    # Sem DATABASE_URL, config.database_url() falha com a mensagem de configuração (sem skip).
    url_dev = config.database_url()
    url = make_url(url_dev).set(database=BANCO_TESTE)
    admin = create_engine(url_dev, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        existe = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": BANCO_TESTE}
        )
        if not existe:
            conn.exec_driver_sql(f'CREATE DATABASE "{BANCO_TESTE}"')
    admin.dispose()

    url_str = url.render_as_string(hide_password=False)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", url_str)
        eng = db_mod.engine()
        assert eng.url.database == BANCO_TESTE  # nunca apagar o esquema do banco de dev
        with eng.begin() as conn:
            conn.exec_driver_sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public")
            db_mod.criar_esquema(conn)
        eng.dispose()
    return url_str


@pytest.fixture
def db(url_teste, monkeypatch):
    """Engine do banco de teste, vazio; DATABASE_URL aponta para ele durante o teste."""
    monkeypatch.setenv("DATABASE_URL", url_teste)
    eng = db_mod.engine()
    with eng.begin() as conn:
        # Tabelas emb_* são apagadas (não truncadas): cada teste cria as suas com a dimensão certa.
        emb = conn.scalars(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename LIKE 'emb\\_%'"
            )
        ).all()
        for tabela in emb:
            conn.exec_driver_sql(f'DROP TABLE "{tabela}"')
        conn.exec_driver_sql("TRUNCATE documento, consulta, qrel, trecho")
    yield eng
    eng.dispose()
