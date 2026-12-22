import numpy as np
import pytest
from pgvector import Vector
from sqlalchemy import text

from projeto_b import db as db_mod

pytestmark = pytest.mark.integration


def test_criar_esquema_roda_duas_vezes(db):
    with db.begin() as conn:
        db_mod.criar_esquema(conn)
        db_mod.criar_esquema(conn)
        tabelas = set(
            conn.scalars(text("SELECT tablename FROM pg_tables WHERE schemaname = 'public'"))
        )
    assert {"documento", "consulta", "qrel", "trecho"} <= tabelas


def test_extensoes_existem_apos_criar_esquema(db):
    with db.begin() as conn:
        db_mod.criar_esquema(conn)
        extensoes = set(conn.scalars(text("SELECT extname FROM pg_extension")))
    assert {"vector", "unaccent"} <= extensoes


def test_pt_unaccent_ignora_acento(db):
    with db.connect() as conn:
        igual = conn.scalar(
            text(
                "SELECT to_tsvector('pt_unaccent', 'licitação')"
                " = to_tsvector('pt_unaccent', 'licitacao')"
            )
        )
        indice = conn.scalar(
            text("SELECT indexdef FROM pg_indexes WHERE indexname = 'documento_tsv_gin'")
        )
    assert igual is True
    assert "USING gin (tsv)" in indice


def test_criar_tabela_emb_cria_tabela_e_hnsw_cosseno(db):
    with db.begin() as conn:
        db_mod.criar_tabela_emb(conn, "e5-base", 768)
        tipo = conn.scalar(
            text(
                "SELECT format_type(atttypid, atttypmod) FROM pg_attribute "
                "WHERE attrelid = 'emb_e5_base'::regclass AND attname = 'vetor'"
            )
        )
        indexdef = conn.scalar(
            text(
                "SELECT indexdef FROM pg_indexes WHERE tablename = 'emb_e5_base'"
                " AND indexname = 'emb_e5_base_hnsw'"
            )
        )
    assert tipo == "vector(768)"
    assert "USING hnsw (vetor vector_cosine_ops)" in indexdef
    assert "m='16'" in indexdef and "ef_construction='64'" in indexdef


def test_vetor_numpy_grava_e_volta_como_vector(db):
    # pgvector 0.5.1: grava ndarray; a leitura devolve pgvector.Vector (to_numpy() converte).
    vetor = np.arange(768, dtype=np.float32) / 768
    with db.begin() as conn:
        db_mod.criar_tabela_emb(conn, "e5-base", 768)
        conn.execute(text("INSERT INTO documento (id, enunciado) VALUES ('d1', 'e');"))
        conn.execute(text("INSERT INTO trecho VALUES ('d1:0', 'd1', 0, 'e', 1)"))
        conn.execute(text("INSERT INTO emb_e5_base VALUES ('d1:0', :v)"), {"v": vetor})
        lido = conn.scalar(text("SELECT vetor FROM emb_e5_base WHERE trecho_id = 'd1:0'"))
    assert isinstance(lido, Vector)
    np.testing.assert_array_equal(lido.to_numpy(), vetor)


def test_conexao_aberta_antes_da_extensao_aceita_vetores_depois(sem_esquema, db, monkeypatch):
    eng = db_mod.engine()
    pid = text("SELECT pg_backend_pid()")
    with eng.connect() as conn:
        antes = conn.scalar(pid)
        assert conn.scalar(text("SELECT to_regtype('vector')")) is None
    with db.begin() as outro_processo:
        db_mod.criar_esquema(outro_processo)

    with eng.connect() as conn:
        assert conn.scalar(pid) == antes
        consulta = text("SELECT vector_dims(CAST(:v AS vector))")
        assert conn.scalar(consulta, {"v": np.ones(3, dtype=np.float32)}) == 3

    with monkeypatch.context() as mp:
        mp.setattr(db_mod.TypeInfo, "fetch", lambda *a: pytest.fail("catálogo lido de novo"))
        with eng.connect() as conn:
            assert conn.scalar(pid) == antes
    eng.dispose()
