from fractions import Fraction

import pytest

from projeto_b.avaliacao import RecallInvalido, conferir_plano, escolher_ef_search, recall
from projeto_b.modelos import EF_SEARCH, MODELOS


def _tabela(*medias):
    return dict(zip((40, 100, 200, 400), medias, strict=True))


@pytest.mark.parametrize(
    ("medias", "esperado"),
    [
        ((0.93, 0.96, 0.99, 1.0), (100, True)),
        ((0.96, 0.97, 0.99, 1.0), (40, True)),
        ((0.80, 0.85, 0.90, 0.95), (400, True)),
        ((0.80, 0.95, 0.99, 1.0), (100, True)),  # 0,95 exato atinge a meta
        ((0.80, 0.949978, 0.96, 1.0), (200, True)),  # um acerto a menos em 45.000 não atinge
        ((0.96, 0.94, 0.99, 1.0), (40, True)),  # o menor vale mesmo se um maior cair
        ((0.80, 0.85, 0.90, 0.94), (400, False)),
    ],
)
def test_menor_ef_search_que_atinge_a_meta_ou_400(medias, esperado):
    assert escolher_ef_search(_tabela(*medias)) == esperado


@pytest.mark.parametrize("falta", [40, 100, 200, 400])
def test_grade_incompleta_nao_escolhe_mesmo_com_recall_1(falta):
    medias = _tabela(1.0, 1.0, 1.0, 1.0)
    del medias[falta]

    with pytest.raises(RecallInvalido, match=rf"grade incompleta.*\[{falta}\]"):
        escolher_ef_search(medias)


@pytest.mark.parametrize(
    ("aprox", "exata", "esperado"),
    [
        (["a", "b", "c"], ["a", "b", "c"], 1),
        (["c", "a", "b"], ["a", "b", "c"], 1),  # a ordem não conta
        (["a", "b", "x"], ["a", "b", "c"], Fraction(2, 3)),
        (["a"], ["a", "b", "c", "d"], Fraction(1, 4)),  # faltar trecho é perder
        ([], ["a", "b"], 0),
    ],
)
def test_recall_e_a_intersecao_sobre_o_top_exato(aprox, exata, esperado):
    assert recall(aprox, exata) == esperado


def _no(tipo, tabela=None, indice=None, filhos=()):
    no = {"Node Type": tipo}
    if tabela:
        no["Relation Name"] = tabela
    if indice:
        no["Index Name"] = indice
    if filhos:
        no["Plans"] = list(filhos)
    return no


HNSW = _no("Index Scan", "emb_bge_m3", "emb_bge_m3_hnsw")
SEQ = _no("Seq Scan", "emb_bge_m3")
# Exata paralela, como o PostgreSQL a planeja numa tabela grande.
SEQ_PARALELA = _no("Gather Merge", filhos=[_no("Sort", filhos=[SEQ])])


def test_planos_esperados_sao_aceitos():
    conferir_plano(_no("Limit", filhos=[HNSW]), "bge-m3", 100)
    conferir_plano(_no("Limit", filhos=[_no("Sort", filhos=[SEQ])]), "bge-m3", None)
    conferir_plano(_no("Limit", filhos=[SEQ_PARALELA]), "bge-m3", None)


@pytest.mark.parametrize(
    ("filhos", "ef_search"),
    [
        ([SEQ], 100),
        ([SEQ_PARALELA], 100),
        ([_no("Index Scan", "emb_bge_m3", "outro_hnsw")], 100),
        ([_no("Index Scan", "emb_bge_m3", "emb_bge_m3_pkey")], 100),
        ([_no("Index Scan", "emb_e5_base", "emb_e5_base_hnsw")], 100),  # tabela de outro modelo
        ([HNSW, SEQ], 100),  # outro acesso à tabela, em qualquer ramo
        ([], 100),
        ([HNSW], None),
        ([_no("Sort", filhos=[SEQ]), HNSW], None),
        ([_no("Index Scan", "emb_bge_m3", "outro_hnsw")], None),
        ([_no("Seq Scan", "emb_e5_base")], None),
    ],
)
def test_plano_inesperado_e_rejeitado(filhos, ef_search):
    busca = "busca exata" if ef_search is None else "ef_search=100"
    with pytest.raises(RecallInvalido, match=rf"plano inesperado em emb_bge_m3 \({busca}\)"):
        conferir_plano(_no("Limit", filhos=filhos), "bge-m3", ef_search)


def test_todo_modelo_registrado_tem_ef_search_padrao():
    assert EF_SEARCH.keys() == MODELOS.keys()
