import re

import pytest

from projeto_b import modelos
from projeto_b.modelos import MODELOS, modelo_id, tabela


@pytest.mark.parametrize(
    ("slug", "esperada"),
    [("e5-base", "emb_e5_base"), ("bge-m3", "emb_bge_m3"), ("jina", "emb_jina")],
)
def test_tabela_dos_modelos_registrados(slug, esperada):
    assert tabela(slug) == esperada


def test_slug_desconhecido_levanta_keyerror_com_slugs_validos():
    with pytest.raises(KeyError) as erro:
        tabela("nao-existe")

    assert "válidos: bge-m3, e5-base, jina" in str(erro.value)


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


def test_entrada_bge_m3_segue_o_design():
    m = MODELOS["bge-m3"]

    assert m.slug == "bge-m3"
    assert m.provedor == MODELOS["e5-base"].provedor
    assert m.hf_id == "BAAI/bge-m3"
    assert re.fullmatch(r"[0-9a-f]{40}", m.revisao)
    assert m.prefixo_consulta == ""
    assert m.prefixo_trecho == ""
    assert m.dim == 1024
    assert m.max_tokens == 8192


def test_entrada_jina_segue_o_design():
    m = MODELOS["jina"]

    assert m.slug == "jina"
    assert m.provedor == "jina"
    assert (m.hf_id, m.revisao, m.dim, m.max_tokens) == (None, None, 1024, None)


def test_modelo_id_da_jina_e_lido_do_ambiente_a_cada_chamada(monkeypatch):
    for nome in ("modelo-a", "modelo-b"):
        monkeypatch.setenv("JINA_MODEL", nome)
        assert modelo_id("jina") == nome


@pytest.mark.parametrize("valor", [None, ""])
def test_modelo_id_da_jina_sem_jina_model_nomeia_a_variavel(monkeypatch, valor):
    if valor is None:
        monkeypatch.delenv("JINA_MODEL", raising=False)
    else:
        monkeypatch.setenv("JINA_MODEL", valor)

    with pytest.raises(RuntimeError) as erro:
        modelo_id("jina")

    assert str(erro.value) == "JINA_MODEL não definida"


@pytest.mark.parametrize(
    ("slug", "esperado"),
    [("e5-base", "intfloat/multilingual-e5-base"), ("bge-m3", "BAAI/bge-m3")],
)
def test_modelo_id_local_e_o_hf_id_sem_ler_jina_model(monkeypatch, slug, esperado):
    monkeypatch.setenv("JINA_MODEL", "modelo-a")

    assert modelo_id(slug) == esperado
