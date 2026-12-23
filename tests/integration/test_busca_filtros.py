import itertools

import numpy as np
import pytest
from sqlalchemy import event, text

from projeto_b import avaliacao, busca
from projeto_b.busca import Filtros

pytestmark = pytest.mark.integration

MODOS = ["lexical", "densa", "hibrida"]
CONSULTA = "edital contrato licitação contribuições servidor"
# Ordem da lexical sem filtro: ts_rank_cd não depende dos outros documentos, então a filtrada é
# esta lista sem os inelegíveis.
LEXICAL = """10027 10026 10003 10001 10005 10007 10011 10017 10029 10006 10008 10009 10010 10014
             10015 10018 10022 10030""".split()
TODOS = [str(id_) for id_ in range(10001, 10031)]


def _buscar(conn, modo, consulta=CONSULTA, **kw):
    if modo == "lexical":
        return busca.lexical(conn, consulta, **kw)
    return getattr(busca, modo)(conn, consulta, "e5-base", **kw)


def _ids(resultados):
    return [r.documento_id for r in resultados]


def _vetores(db, corpus, dim=768):
    """Vetor de cada trecho do mini-corpus, recalculado fora do banco."""
    with db.connect() as conn:
        trechos = conn.execute(text("SELECT id, texto FROM trecho")).all()
    return {id_: corpus.vetor(t, dim) for id_, t in trechos}


def _ranking(vetores, qv, elegiveis):
    """Referência da densa filtrada, em numpy: [(documento_id, melhor cosseno)] dos elegíveis."""
    melhor = {}
    for trecho_id, v in vetores.items():
        doc = trecho_id.split(":")[0]
        if doc in elegiveis:
            cosseno = float(v.astype(np.float64) @ qv.astype(np.float64))
            melhor[doc] = max(melhor.get(doc, -2.0), cosseno)
    ordem = sorted(melhor.items(), key=lambda d: (-d[1], d[0]))
    for (_, a), (_, b) in itertools.pairwise(ordem):
        assert a == b or a - b > 1e-6  # a ordem não depende do arredondamento
    return ordem


def _conferir(resultados, esperado):
    assert _ids(resultados) == [id_ for id_, _ in esperado]
    assert [r.score for r in resultados] == pytest.approx([s for _, s in esperado], abs=1e-6)
    assert [r.posicao for r in resultados] == list(range(1, len(esperado) + 1))


def _conferir_modos(db, corpus, filtros, elegiveis):
    """Os três modos devolvem exatamente os `elegiveis`, na ordem certa, inteiros e cortados."""
    lexical = [id_ for id_ in LEXICAL if id_ in elegiveis]
    densa = _ranking(_vetores(db, corpus), corpus.vetor(CONSULTA), elegiveis)
    assert {id_ for id_, _ in densa} == set(elegiveis)
    hibrida = busca.rrf([lexical, [id_ for id_, _ in densa]])
    with db.connect() as conn:
        for k in (2, 30):
            assert _ids(_buscar(conn, "lexical", k=k, filtros=filtros)) == lexical[:k]
            _conferir(_buscar(conn, "densa", k=k, filtros=filtros), densa[:k])
            _conferir(_buscar(conn, "hibrida", k=k, filtros=filtros), hibrida[:k])


CONTRATO = "Contrato Administrativo"


@pytest.mark.parametrize(
    ("filtros", "elegiveis"),
    [
        (
            Filtros(area=CONTRATO),
            "10003 10008 10017 10018 10019 10020 10021 10026 10027",
        ),
        (Filtros(tema="Dispensa"), "10004 10005"),  # duas áreas
        (Filtros(ano_de=2023), "10015 10016 10017 10018 10019 10020 10021"),
        (Filtros(ano_ate=2019), "10001 10002 10009 10010 10011 10022 10023"),
        (Filtros(area="Licitação", tema="Dispensa"), "10005"),
        (Filtros(area=CONTRATO, ano_de=2021, ano_ate=2023), "10008 10017 10026 10027"),
        (Filtros(area=CONTRATO, tema="Execução", ano_de=2020, ano_ate=2023), "10003"),
        (Filtros(area=CONTRATO, tema="Execução", ano_de=2021, ano_ate=2024), "10019"),
    ],
)
def test_cada_filtro_sozinho_e_combinado_nos_tres_modos(corpus_mini, db, filtros, elegiveis):
    _conferir_modos(db, corpus_mini, filtros, elegiveis.split())


@pytest.mark.parametrize(
    ("filtros", "elegiveis"),
    [
        # O corpus tem 10018 a 10021 em 2024, o último ano, e 10009 a 10011 em 2018, o primeiro.
        (Filtros(ano_de=2024), "10018 10019 10020 10021"),
        (Filtros(ano_de=2025), ""),
        (Filtros(ano_ate=2018), "10009 10010 10011"),
        (Filtros(ano_ate=2017), ""),
        (Filtros(ano_de=2019, ano_ate=2019), "10001 10002 10022 10023"),
        (
            Filtros(ano_de=2019, ano_ate=2020),
            "10001 10002 10003 10004 10005 10022 10023 10024 10025",
        ),
    ],
)
def test_limites_de_ano_sao_inclusivos(corpus_mini, db, filtros, elegiveis):
    _conferir_modos(db, corpus_mini, filtros, elegiveis.split())


@pytest.mark.parametrize("filtros", [Filtros(ano_de=1), Filtros(ano_ate=9999)])
def test_documento_sem_ano_fica_fora_de_qualquer_filtro_de_ano(corpus_mini, db, filtros):
    _conferir_modos(db, corpus_mini, filtros, [id_ for id_ in TODOS if id_ != "10030"])


def test_documento_sem_ano_so_sai_quando_ha_filtro_de_ano(corpus_mini, db):
    _conferir_modos(db, corpus_mini, Filtros(area="Competência"), ["10030"])
    _conferir_modos(db, corpus_mini, Filtros(area="Competência", ano_ate=9999), [])


def test_area_ou_tema_nulo_nao_satisfaz_o_filtro(corpus_mini, db):
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE documento SET area = NULL WHERE id = '10001'")
        conn.exec_driver_sql("UPDATE documento SET tema = NULL WHERE id = '10005'")

    licitacao = ["10002", "10005", "10006", "10007", "10014", "10015"]
    _conferir_modos(db, corpus_mini, Filtros(area="Licitação"), licitacao)
    _conferir_modos(db, corpus_mini, Filtros(tema="Dispensa"), ["10004"])


@pytest.mark.parametrize("modo", MODOS)
@pytest.mark.parametrize(
    "filtros",
    [
        Filtros(area="Área que não existe"),
        Filtros(tema="Tema que não existe"),
        Filtros(area=""),  # vazio é um valor desconhecido, e não a falta de filtro
        Filtros(tema=""),
        Filtros(area="licitação"),  # igualdade exata: caixa e espaços contam
        Filtros(area="Licitação "),
        Filtros(area="Licitação", tema="Pensão"),  # existem, mas em documentos diferentes
    ],
)
def test_valor_sem_documento_devolve_lista_vazia(corpus_mini, db, modo, filtros):
    with db.connect() as conn:
        assert _buscar(conn, modo, filtros=filtros) == []


def test_hibrida_filtra_as_duas_listas_antes_dos_cortes_e_da_fusao(corpus_mini, db):
    # Sem filtro, 10005 é o 5º da lexical e fica fora dos cortes de tamanho 1.
    filtros = Filtros(area="Licitação", tema="Dispensa")
    with db.connect() as conn:
        res = _buscar(conn, "hibrida", k=1, n_lex=1, n_densa=1, filtros=filtros)

    _conferir(res, [("10005", 1 / 61 + 1 / 61)])


def test_empate_na_densa_filtrada_segue_documento_id(corpus_mini, db):
    # 10020 e 10021 têm o mesmo texto, logo o mesmo vetor; 10021 vem antes no arquivo.
    with db.connect() as conn:
        consulta = conn.scalar(text("SELECT texto FROM trecho WHERE id = '10020:0'"))
        dois = _buscar(conn, "densa", consulta, k=2, filtros=Filtros(ano_de=2024))
        um = _buscar(conn, "densa", consulta, k=1, filtros=Filtros(ano_de=2024))

    _conferir(dois, [("10020", 1.0), ("10021", 1.0)])
    assert dois[0].score == dois[1].score
    assert um == dois[:1]


def test_densa_filtrada_le_a_tabela_do_modelo_pedido(corpus_bge, db):
    filtros, elegiveis = Filtros(tema="Dispensa"), ["10004", "10005"]
    with db.connect() as conn:
        res = busca.densa(conn, CONSULTA, "bge-m3", filtros=filtros)

    vetores = _vetores(db, corpus_bge, 1024)
    _conferir(res, _ranking(vetores, corpus_bge.vetor(CONSULTA, 1024), elegiveis))


SELETIVO = Filtros(area="Transporte Fictício")
ELEGIVEIS = ["20001", "20002", "20003", "20004", "20005"]
N_ELEGIVEIS = 350 + 4 * 2  # trechos


@pytest.fixture
def seletivo(corpus_mini, db):
    """Cinco documentos elegíveis para SELETIVO, todos fora dos 300 trechos mais próximos.

    400 trechos de 10001, inelegível, são os mais próximos da consulta. Depois vêm os 350 de 20001,
    que sozinhos ocupariam outros 300, e só então os dois trechos de cada um dos demais elegíveis.
    Devolve os vetores de todos os trechos do banco.
    """
    qv = corpus_mini.vetor(CONSULTA)

    def vetor(trecho_id, peso):
        v = peso * qv + corpus_mini.vetor(f"trecho {trecho_id}")
        return (v / np.linalg.norm(v)).astype(np.float32)

    novos = {f"10001:{i}": vetor(f"10001:{i}", 3) for i in range(1000, 1400)}
    novos |= {f"20001:{i}": vetor(f"20001:{i}", 1) for i in range(350)}
    novos |= {f"{doc}:{i}": vetor(f"{doc}:{i}", 0) for doc in ELEGIVEIS[1:] for i in range(2)}
    with db.begin() as conn:
        conn.execute(
            text("INSERT INTO documento (id, area, enunciado) VALUES (:id, :area, 'fictício')"),
            [{"id": id_, "area": SELETIVO.area} for id_ in ELEGIVEIS],
        )
        conn.execute(
            text("INSERT INTO trecho VALUES (:id, split_part(:id, ':', 1), :ordem, 'fictício', 1)"),
            [{"id": id_, "ordem": int(id_.split(":")[1])} for id_ in novos],
        )
        conn.execute(
            text("INSERT INTO emb_e5_base VALUES (:id, :vetor)"),
            [{"id": id_, "vetor": v} for id_, v in novos.items()],
        )
        conn.exec_driver_sql("ANALYZE")
    return _vetores(db, corpus_mini) | novos


def test_densa_filtrada_acha_os_elegiveis_fora_do_top_n_global(seletivo, corpus_mini, db):
    esperado = _ranking(seletivo, corpus_mini.vetor(CONSULTA), ELEGIVEIS)
    assert esperado[0][0] == "20001" and len(esperado) == 5

    with db.connect() as conn:
        conn.exec_driver_sql("SET LOCAL enable_indexscan = off")  # top-300 global exato
        assert _ids(_buscar(conn, "densa", k=10)) == ["10001"]

    with db.connect() as conn:
        # Os 350 trechos de 20001 contam como um documento: k=3 traz três.
        _conferir(_buscar(conn, "densa", k=3, filtros=SELETIVO), esperado[:3])
        todos = _buscar(conn, "densa", k=10, filtros=SELETIVO)
        _conferir(todos, esperado)  # min(k, elegíveis)
        # n_trechos e ef_search não limitam este caminho.
        assert _buscar(conn, "densa", k=10, n_trechos=1, ef_search=1, filtros=SELETIVO) == todos


def _ouvir(conn):
    ouvidas = []

    def ouvir(conn, cursor, statement, parameters, context, executemany):
        if "<=>" in statement and not statement.startswith("EXPLAIN"):
            ouvidas.append((statement, parameters))

    event.listen(conn, "before_cursor_execute", ouvir)
    return ouvidas


def _nos(plano):
    yield plano
    for filho in plano.get("Plans", []):
        yield from _nos(filho)


def _explicar(conn, statement, parameters):
    sql = "EXPLAIN (ANALYZE, FORMAT JSON) " + statement
    return list(_nos(conn.exec_driver_sql(sql, parameters).scalar()[0]["Plan"]))


@pytest.mark.parametrize("seqscan", ["on", "off"])
@pytest.mark.parametrize(
    ("filtros", "documentos", "trechos"),
    [
        (SELETIVO, 5, N_ELEGIVEIS),
        (Filtros(ano_de=1), 29, 32 + 400),  # quase tudo: só 10030 e os cinco novos não têm ano
    ],
)
def test_plano_filtrado_pontua_todos_os_elegiveis_e_agrupa_antes_do_corte(
    seletivo, db, seqscan, filtros, documentos, trechos
):
    with db.connect() as conn:
        conn.exec_driver_sql(f"SET LOCAL enable_seqscan = {seqscan}")
        ouvidas = _ouvir(conn)
        assert len(_buscar(conn, "densa", k=3, filtros=filtros)) == 3
        nos = _explicar(conn, *ouvidas[0])

    assert [no for no in nos if no.get("Index Name") == "emb_e5_base_hnsw"] == []
    tipos = [no["Node Type"] for no in nos]
    assert tipos[0] == "Limit" and tipos.count("Limit") == 1  # nenhum corte abaixo do final
    assert tipos.count("Aggregate") == 1
    agregacao = nos[tipos.index("Aggregate")]
    assert agregacao["Group Key"] == ["t.documento_id"]
    assert agregacao["Actual Rows"] == documentos
    assert agregacao["Plans"][0]["Actual Rows"] == trechos


@pytest.mark.parametrize("modo", MODOS)
def test_filtros_sem_valor_equivalem_a_none(corpus_mini, db, modo):
    with db.connect() as conn:
        ouvidas = _ouvir(conn)
        sem = _buscar(conn, modo)
        assert len(sem) == 10
        assert _buscar(conn, modo, filtros=None) == sem
        assert _buscar(conn, modo, filtros=Filtros()) == sem
    assert len({statement for statement, _ in ouvidas}) == (0 if modo == "lexical" else 1)


@pytest.mark.parametrize("filtros", [None, Filtros()])
def test_densa_sem_filtro_continua_no_hnsw_com_n_trechos(corpus_mini, db, filtros):
    with db.connect() as conn:
        conn.exec_driver_sql("SET LOCAL enable_seqscan = off")  # tabela pequena demais por custo
        ouvidas = _ouvir(conn)
        res = _buscar(conn, "densa", n_trechos=1, filtros=filtros)
        nos = _explicar(conn, *ouvidas[0])

    assert len(res) == 1
    assert "emb_e5_base_hnsw" in [no.get("Index Name") for no in nos]


def _usos_do_hnsw(conn):
    """Vezes que o índice foi de fato usado: contador do PostgreSQL, não o EXPLAIN."""
    with conn.begin():
        conn.exec_driver_sql("SELECT pg_stat_force_next_flush()")
    with conn.begin():
        return conn.scalar(text("SELECT pg_stat_get_numscans('emb_e5_base_hnsw'::regclass)"))


def test_buscas_repetidas_na_mesma_conexao_alternando_os_filtros(corpus_mini, db):
    # 12 rodadas: depois de 5 o psycopg prepara a consulta, e depois de mais 5 o PostgreSQL pode
    # usar um plano genérico. Nulo e texto têm o mesmo tipo no driver: dividem a mesma preparada.
    casos = {
        None: TODOS,
        Filtros(area=CONTRATO): "10003 10008 10017 10018 10019 10020 10021 10026 10027".split(),
        Filtros(tema="Dispensa"): ["10004", "10005"],
        Filtros(ano_de=2024): ["10018", "10019", "10020", "10021"],
        Filtros(area="Licitação", ano_ate=2019): ["10001", "10002"],
        Filtros(area="Licitação", tema="Edital", ano_de=2021, ano_ate=2021): ["10007"],
        Filtros(ano_de=40_000): [],  # passa de smallint: outro tipo no driver
    }
    with db.connect() as conn:
        conn.exec_driver_sql("SET enable_seqscan = off")  # o HNSW só fica de fora se não servir
        conn.commit()
        antes = _usos_do_hnsw(conn)
        for _ in range(12):
            for filtros, elegiveis in casos.items():
                lexical = _buscar(conn, "lexical", k=30, filtros=filtros)
                assert _ids(lexical) == [id_ for id_ in LEXICAL if id_ in elegiveis]
                densa = _buscar(conn, "densa", k=30, filtros=filtros)
                assert sorted(_ids(densa)) == elegiveis
                conn.commit()
        assert conn.scalar(text("SELECT count(*) FROM pg_prepared_statements")) > 0
        conn.commit()
        assert _usos_do_hnsw(conn) - antes == 12  # só as buscas sem filtro


def test_filtros_nao_entram_na_identidade_da_revisao(corpus_mini, db):
    # Os ids da densa e da híbrida estão fixados em test_revisao.py; faltava a lexical.
    with db.connect() as conn:
        assert avaliacao._parametros(conn, "lexical", "-") == {"k": 10}
