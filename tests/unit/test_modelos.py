import re

import pytest

from projeto_b import modelos
from projeto_b.modelos import MODELOS, tabela


def test_tabela_do_e5_base():
    assert tabela("e5-base") == "emb_e5_base"


def test_slug_desconhecido_levanta_keyerror_com_slugs_validos():
    with pytest.raises(KeyError) as erro:
        tabela("bge-m3")

    assert "e5-base" in str(erro.value)


@pytest.mark.parametrize(
    "slug", ["e5-base; DROP TABLE x", "E5-BASE", "e5_base", "e5-base\n", "e5 base", ""]
)
def test_slug_com_caractere_proibido_levanta_keyerror_mesmo_registrado(monkeypatch, slug):
    # Registrar o slug prova que a checagem de caracteres não depende só de MODELOS.
    monkeypatch.setitem(modelos.MODELOS, slug, MODELOS["e5-base"])

    with pytest.raises(KeyError):
        tabela(slug)


def test_entrada_e5_base_segue_o_design():
    m = MODELOS["e5-base"]

    assert m.slug == "e5-base"
    assert m.hf_id == "intfloat/multilingual-e5-base"
    assert re.fullmatch(r"[0-9a-f]{40}", m.revisao)
    assert m.prefixo_consulta == "query: "
    assert m.prefixo_trecho == "passage: "
    assert m.dim == 768
    assert m.max_tokens == 512
