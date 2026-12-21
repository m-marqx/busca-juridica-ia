import pytest
from sqlalchemy import event, text

from projeto_b import busca

pytestmark = pytest.mark.integration


def _texto(db, trecho_id):
    with db.connect() as conn:
        return conn.scalar(text("SELECT texto FROM trecho WHERE id = :id"), {"id": trecho_id})


def _buscar(db, consulta, **kw):
    with db.connect() as conn:
        return busca.densa(conn, consulta, "e5-base", **kw)


def test_documento_com_varios_trechos_aparece_uma_vez_com_o_melhor(corpus_mini, db):
    # O vetor falso da consulta igual ao texto de 10027:1 coincide com o desse trecho.
    res = _buscar(db, _texto(db, "10027:1"), k=50)

    ids = [r.documento_id for r in res]
    assert ids[0] == "10027"
    assert res[0].score == pytest.approx(1.0, abs=1e-5)
    assert res[0].posicao == 1
    assert ids.count("10027") == 1
    assert len(ids) == len(set(ids))


def test_no_maximo_k_e_consulta_elegivel_ao_hnsw(corpus_mini, db):
    executadas = []

    def capturar(conn, cursor, statement, parameters, context, executemany):
        executadas.append((statement, parameters))

    with db.connect() as conn:
        # 33 linhas: o planner prefere seq scan; desligá-lo prova que a consulta usa o índice.
        conn.exec_driver_sql("SET LOCAL enable_seqscan = off")
        event.listen(conn, "before_cursor_execute", capturar)
        res = busca.densa(conn, _texto(db, "10027:1"), "e5-base", k=3)
        event.remove(conn, "before_cursor_execute", capturar)
        statement, parameters = executadas[-1]
        plano = "\n".join(conn.exec_driver_sql("EXPLAIN " + statement, parameters).scalars())

    assert len(res) == 3
    assert res[0].documento_id == "10027"
    assert [r.posicao for r in res] == [1, 2, 3]
    assert "emb_e5_base_hnsw" in plano


def test_so_os_n_trechos_mais_proximos_entram_na_agregacao(corpus_mini, db):
    res = _buscar(db, _texto(db, "10027:1"), k=10, n_trechos=1)

    assert [(r.documento_id, r.posicao) for r in res] == [("10027", 1)]
    assert res[0].score == pytest.approx(1.0, abs=1e-5)


class _ConexaoProibida:
    def __getattr__(self, nome):
        raise AssertionError(f"conexão usada: {nome}")


@pytest.mark.parametrize("consulta", ["", "   \t\n"])
def test_consulta_vazia_retorna_vazio_sem_codificar_nem_consultar(corpus_mini, consulta):
    antes = list(corpus_mini.codificador.textos)

    assert busca.densa(_ConexaoProibida(), consulta, "e5-base") == []
    assert corpus_mini.codificador.textos == antes


def test_empate_desempatado_por_documento_id(corpus_mini, db):
    # 10020:0 e 10021:0 têm o mesmo texto, logo o mesmo vetor.
    res = _buscar(db, _texto(db, "10020:0"), k=2)

    assert [r.documento_id for r in res] == ["10020", "10021"]
    assert res[0].score == res[1].score
    assert res[0].score == pytest.approx(1.0, abs=1e-5)


def test_modelo_desconhecido_levanta_keyerror(corpus_mini):
    antes = list(corpus_mini.codificador.textos)

    with pytest.raises(KeyError):
        busca.densa(_ConexaoProibida(), "licitação", "emb_e5_base; DROP TABLE trecho")
    assert corpus_mini.codificador.textos == antes
