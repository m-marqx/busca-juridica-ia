import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration

conexoes = set()


@pytest.mark.parametrize("vez", [1, 2])
def test_dois_testes_usam_a_mesma_conexao_sem_herdar_ajustes(db, vez):
    with db.connect() as conn:
        conexoes.add(conn.scalar(text("SELECT pg_backend_pid()")))
        assert conn.scalar(text("SHOW enable_seqscan")) == "on"
        conn.execute(text("SET enable_seqscan = off"))
        conn.commit()
    assert len(conexoes) == 1
