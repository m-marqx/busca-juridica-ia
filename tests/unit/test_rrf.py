import pytest

from projeto_b.busca import rrf


def test_caso_conhecido_soma_so_as_listas_em_que_o_documento_aparece():
    fundida = rrf([["A", "B", "C"], ["C", "A", "D"]], k=60)

    assert [id_ for id_, _ in fundida] == ["A", "C", "B", "D"]
    assert [score for _, score in fundida] == pytest.approx(
        [1 / 61 + 1 / 62, 1 / 63 + 1 / 61, 1 / 62, 1 / 63], abs=1e-12
    )


def test_k_padrao_e_60_e_k_informado_muda_o_score():
    assert rrf([["A"]]) == [("A", pytest.approx(1 / 61, abs=1e-12))]
    assert rrf([["A"]], k=1) == [("A", pytest.approx(1 / 2, abs=1e-12))]


def test_empate_e_desempatado_por_id_crescente():
    fundida = rrf([["b", "a"], ["a", "b"]])

    assert [id_ for id_, _ in fundida] == ["a", "b"]
    assert fundida[0][1] == fundida[1][1]


# 1/63 + 1/140 == 1/84 + 1/90 == 29/1260, mas as somas em float diferem no último bit.
@pytest.mark.parametrize(("nas_pontas", "no_meio"), [("a", "b"), ("b", "a")])
def test_empate_exato_nao_e_desfeito_pelo_arredondamento(nas_pontas, no_meio):
    lista_1 = [f"x{i:03}" for i in range(1, 101)]
    lista_2 = [f"y{i:03}" for i in range(1, 101)]
    lista_1[3 - 1] = lista_2[80 - 1] = nas_pontas
    lista_1[24 - 1] = lista_2[30 - 1] = no_meio

    fundida = rrf([lista_1, lista_2])

    assert [id_ for id_, _ in fundida if id_ in ("a", "b")] == ["a", "b"]


def test_uma_lista_so_mantem_a_ordem_e_lista_vazia_nao_contribui():
    assert [id_ for id_, _ in rrf([["C", "A", "B"]])] == ["C", "A", "B"]
    assert rrf([[], ["C", "A", "B"]]) == rrf([["C", "A", "B"]])


@pytest.mark.parametrize("listas", [[], [[]], [[], []]])
def test_sem_documentos_retorna_vazio(listas):
    assert rrf(listas) == []
