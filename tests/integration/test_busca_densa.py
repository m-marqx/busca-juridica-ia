from types import SimpleNamespace

import numpy as np
import pytest
from sqlalchemy import event, text

from projeto_b import busca, dispositivos, embeddings, modelos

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


def _show(conn, nome):
    return conn.exec_driver_sql(f"SHOW {nome}").scalar()


def test_ajustes_do_hnsw_valem_so_na_transacao_da_busca(corpus_mini, db, monkeypatch):
    monkeypatch.setitem(modelos.EF_SEARCH, "e5-base", 100)  # o padrão muda com a medição (RF09.4)
    # Valores próprios da sessão: o padrão do pgvector 1.0 já é strict_order e esconderia a troca.
    sessao = {"hnsw.ef_search": "50", "hnsw.iterative_scan": "off", "plan_cache_mode": "auto"}
    with db.connect() as conn:
        for nome, valor in sessao.items():
            conn.exec_driver_sql(f"SET {nome} = {valor}")
        conn.commit()
        busca.densa(conn, _texto(db, "10027:1"), "e5-base")
        # densa deixa aberta a transação do autobegin: os ajustes valem até ela acabar.
        assert {nome: _show(conn, nome) for nome in sessao} == {
            "hnsw.ef_search": "100",
            "hnsw.iterative_scan": "strict_order",
            "plan_cache_mode": "force_custom_plan",
        }
        conn.commit()  # rollback desfaria também um ajuste feito para a sessão
        assert {nome: _show(conn, nome) for nome in sessao} == sessao


def test_n_trechos_maior_que_ef_search_agrega_os_n_trechos_exatos(corpus_mini, db, monkeypatch):
    consulta = _texto(db, "10027:1")
    with db.connect() as conn:
        trechos = conn.execute(text("SELECT id, documento_id, texto FROM trecho")).all()
    # Resposta exata calculada fora do banco: cosseno dos vetores falsos (unitários).
    qv = corpus_mini.vetor(consulta).astype(np.float64)
    sims = sorted(
        (
            (float(qv @ corpus_mini.vetor(t).astype(np.float64)), id_, doc)
            for id_, doc, t in trechos
        ),
        key=lambda s: (-s[0], s[1]),
    )
    assert sims[19][0] - sims[20][0] > 1e-4  # fronteira do top-20 sem empate
    melhor = {}
    for sim, _, doc in sims[:20]:
        melhor[doc] = max(melhor.get(doc, -2.0), sim)
    esperado = sorted(melhor.items(), key=lambda d: (-d[1], d[0]))

    monkeypatch.setitem(modelos.EF_SEARCH, "e5-base", 5)
    with db.connect() as conn:
        # Força o HNSW: com ef_search=5 e sem iterative scan ele devolveria só 5 trechos.
        conn.exec_driver_sql("SET LOCAL enable_seqscan = off")
        res = busca.densa(conn, consulta, "e5-base", k=30, n_trechos=20)

    assert [r.documento_id for r in res] == [d for d, _ in esperado]
    assert [r.score for r in res] == pytest.approx([s for _, s in esperado], abs=1e-5)


def test_dispositivo_cuda_busca_com_o_vetor_da_gpu_e_o_padrao_com_o_da_cpu(
    corpus_mini, db, monkeypatch
):
    # A GPU falsa devolve sempre o vetor do trecho 10027:1; a CPU, o do texto recebido.
    alvo, consulta = _texto(db, "10027:1"), _texto(db, "10020:0")
    recebidos = []

    def encode(textos, **kwargs):
        recebidos.extend(textos)
        return np.stack([corpus_mini.vetor(alvo)])

    monkeypatch.setattr(embeddings, "_gpu_consultas", {})
    monkeypatch.setattr(dispositivos, "verificar_cuda", lambda: None)
    monkeypatch.setattr(embeddings, "_carregar", lambda *args: SimpleNamespace(encode=encode))

    padrao = _buscar(db, consulta, k=1)
    assert recebidos == []
    gpu = _buscar(db, consulta, k=1, dispositivo="cuda")

    assert [r.documento_id for r in padrao] == ["10020"]
    assert [r.documento_id for r in gpu] == ["10027"]
    assert gpu[0].score == pytest.approx(1.0, abs=1e-5)
    assert recebidos == ["query: " + consulta]
