from pathlib import Path

import pytest

from projeto_b.dados import ler
from projeto_b.fatiamento import Trecho, fatiar, janelas

MINI = Path(__file__).parents[1] / "fixtures" / "mini"
ENUNCIADO = "Enunciado do acórdão."


def _palavras(n: int) -> list[str]:
    return [f"w{i}" for i in range(n)]


def _excerto(n: int) -> str:
    return " ".join(_palavras(n))


@pytest.mark.parametrize("excerto", [None, "", "   \n\t "])
def test_excerto_vazio_ou_nulo_gera_um_trecho_so_com_enunciado(excerto):
    assert fatiar("10", ENUNCIADO, excerto) == [
        Trecho(id="10:0", documento_id="10", ordem=0, texto=ENUNCIADO, n_palavras=0)
    ]


def test_excerto_de_220_palavras_gera_uma_janela():
    p = _palavras(220)

    assert janelas(p) == [p]
    assert fatiar("10", ENUNCIADO, _excerto(220)) == [
        Trecho("10:0", "10", 0, ENUNCIADO + "\n\n" + " ".join(p), 220)
    ]


def test_excerto_curto_gera_uma_janela_com_todas_as_palavras():
    p = _palavras(5)

    assert janelas(p) == [p]


def test_excerto_de_221_palavras_gera_janelas_0_220_e_180_221():
    p = _palavras(221)

    assert janelas(p) == [p[0:220], p[180:221]]


def test_excerto_de_400_palavras_gera_janelas_0_220_e_180_400():
    p = _palavras(400)

    assert janelas(p) == [p[0:220], p[180:400]]


def test_trechos_tem_texto_enunciado_mais_janela_ids_a_partir_de_0_e_n_palavras():
    p = _palavras(400)

    assert fatiar("10003", ENUNCIADO, _excerto(400)) == [
        Trecho("10003:0", "10003", 0, ENUNCIADO + "\n\n" + " ".join(p[0:220]), 220),
        Trecho("10003:1", "10003", 1, ENUNCIADO + "\n\n" + " ".join(p[180:400]), 220),
    ]


def test_palavras_sao_separadas_por_qualquer_espaco_em_branco():
    trechos = fatiar("10", ENUNCIADO, "  a\tb\n\nc  ")

    assert trechos == [Trecho("10:0", "10", 0, ENUNCIADO + "\n\na b c", 3)]


def test_fatiamento_e_deterministico():
    excerto = _excerto(1000)

    assert fatiar("10", ENUNCIADO, excerto) == fatiar("10", ENUNCIADO, excerto)


def test_documento_de_401_a_580_palavras_do_mini_corpus_gera_3_trechos():
    doc = ler(MINI).docs.set_index("id").loc["10027"]
    p = doc.excerto.split()

    trechos = fatiar("10027", doc.enunciado, doc.excerto)

    assert [t.id for t in trechos] == ["10027:0", "10027:1", "10027:2"]
    assert trechos[0].texto == doc.enunciado + "\n\n" + " ".join(p[0:220])
    assert trechos[1].texto == doc.enunciado + "\n\n" + " ".join(p[180:400])
    assert trechos[2].texto == doc.enunciado + "\n\n" + " ".join(p[360:])
    assert trechos[2].n_palavras == len(p) - 360
