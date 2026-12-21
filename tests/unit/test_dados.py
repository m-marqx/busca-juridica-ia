import re
import shutil
from pathlib import Path

import pandas as pd
import pytest

from projeto_b.dados import DadosInvalidos, ler, validar

MINI = Path(__file__).parents[1] / "fixtures" / "mini"


def _copia(tmp_path: Path) -> Path:
    raw = tmp_path / "raw"
    shutil.copytree(MINI, raw)
    return raw


def _anexar_qrels(raw: Path, linhas: list[str]) -> None:
    with open(raw / "qrel.csv", "a", encoding="utf-8", newline="") as f:
        f.write("".join(linha + "\n" for linha in linhas))


def _exemplos(msg: str) -> list[str]:
    return re.search(r"exemplos: (.*)", msg).group(1).split(", ")


def test_ler_mini_corpus_renomeia_colunas_e_conta_linhas():
    c = ler(MINI)

    assert list(c.docs.columns) == [
        "id",
        "numacordao",
        "anoacordao",
        "area",
        "tema",
        "subtema",
        "enunciado",
        "excerto",
    ]
    assert list(c.consultas.columns) == ["id", "grupo", "texto"]
    assert list(c.qrels.columns) == ["consulta_id", "documento_id", "nota"]
    assert (len(c.docs), len(c.consultas), len(c.qrels)) == (30, 6, 21)
    for serie in (c.docs.id, c.consultas.id, c.qrels.consulta_id, c.qrels.documento_id):
        assert serie.map(type).eq(str).all()
    assert c.consultas.set_index("id").grupo.to_dict() == {
        "1": "G1",
        "2": "G1",
        "51": "G2",
        "52": "G2",
        "101": "G3",
        "102": "G3",
    }
    assert set(c.qrels.nota) == {0, 1, 2, 3}


def test_ler_normaliza_acordao_e_excerto_vazio():
    docs = ler(MINI).docs.set_index("id")

    assert docs.loc["10001", "numacordao"] == "101"
    assert docs.loc["10001", "anoacordao"] == 2019
    assert pd.isna(docs.loc["10030", "numacordao"])
    assert pd.isna(docs.loc["10030", "anoacordao"])
    assert pd.isna(docs.loc["10025", "excerto"])
    assert docs.loc["10003", "enunciado"].startswith("É irregular a sub-rogação")


def test_fixture_tem_os_casos_usados_pelas_tasks_seguintes():
    c = ler(MINI)
    docs = c.docs.set_index("id")
    n = docs.excerto.fillna("").str.split().str.len()

    assert n["10026"] == 400
    assert 401 <= n["10027"] <= 580
    assert pd.isna(docs.loc["10025", "excerto"])
    texto = docs.enunciado + " " + docs.excerto.fillna("")
    assert "dispensa" in texto["10004"] and "licit" not in texto["10004"].lower()
    assert texto["10020"] == texto["10021"]
    assert "sub-rogação" in texto["10003"]
    notas = c.qrels.groupby("consulta_id").nota.max()
    assert notas["102"] == 0
    assert (notas.drop("102") > 0).all()
    assert not set(docs.index) <= set(c.qrels.documento_id)


def test_validar_mini_corpus_passa():
    assert validar(ler(MINI)) is None


def test_documento_id_faltante_levanta_com_contagem(tmp_path):
    raw = _copia(tmp_path)
    _anexar_qrels(raw, ["1,99901,2,BM25+LLM,9", "2,99902,1,BM25+LLM,9"])

    with pytest.raises(DadosInvalidos) as erro:
        validar(ler(raw))

    msg = str(erro.value)
    assert "2 documento_id" in msg
    assert sorted(_exemplos(msg)) == ["99901", "99902"]


def test_consulta_id_faltante_levanta_com_contagem(tmp_path):
    raw = _copia(tmp_path)
    _anexar_qrels(raw, ["777,10001,2,BM25+LLM,1"])

    with pytest.raises(DadosInvalidos) as erro:
        validar(ler(raw))

    msg = str(erro.value)
    assert "1 consulta_id" in msg
    assert _exemplos(msg) == ["777"]


@pytest.mark.parametrize("nota", [4, -1])
def test_nota_fora_de_0_a_3_levanta(tmp_path, nota):
    raw = _copia(tmp_path)
    _anexar_qrels(raw, [f"1,10002,{nota},BM25+LLM,9"])

    with pytest.raises(DadosInvalidos) as erro:
        validar(ler(raw))

    msg = str(erro.value)
    assert "1 nota" in msg
    assert _exemplos(msg) == [f"1/10002={nota}"]


def test_mais_de_20_ids_faltantes_mostra_contagem_total_e_20_exemplos(tmp_path):
    raw = _copia(tmp_path)
    faltantes = [f"8800{i:02d}" for i in range(25)]
    _anexar_qrels(raw, [f"1,{d},1,BM25+LLM,9" for d in faltantes])

    with pytest.raises(DadosInvalidos) as erro:
        validar(ler(raw))

    msg = str(erro.value)
    assert "25 documento_id" in msg
    exemplos = _exemplos(msg)
    assert len(exemplos) == 20
    assert set(exemplos) <= set(faltantes)


def test_ler_remove_html_de_enunciado_e_excerto(tmp_path):
    # AD-009: o JurisTCU real traz HTML em ENUNCIADO e EXCERTO.
    raw = _copia(tmp_path)
    doc = (raw / "doc.csv").read_text(encoding="utf-8")
    doc = doc.replace(
        "A licitação na modalidade pregão é obrigatória para a aquisição de bens e serviços",
        "<p>A <b>licitação</b> na modalidade pregão é obrigatória para a aquisição de bens"
        " &amp; serviços",
    )
    doc = doc.replace('"Relatório: a unidade', '"<b>Relatório:</b></p><p>a unidade')
    doc = doc.replace(
        'competitividade da licitação."',
        'competitividade da licitação (<acordao_decisao_tcu colegiado=""Plenário"" '
        'numero=""1252"" ano=""2010"" >Acórdão 1.252/2010 Plenário</acordao_decisao_tcu>).<br>"',
    )
    (raw / "doc.csv").write_text(doc, encoding="utf-8")

    d = ler(raw).docs.set_index("id").loc["10001"]

    assert d.enunciado == (
        "A licitação na modalidade pregão é obrigatória para a aquisição de bens & serviços comuns."
    )
    assert d.excerto.startswith("Relatório: a unidade técnica apontou")
    assert d.excerto.endswith("competitividade da licitação ( Acórdão 1.252/2010 Plenário ).")
    assert "<" not in d.excerto and ">" not in d.excerto


def test_url_escapada_vira_texto_literal_e_nao_some_como_tag(tmp_path):
    # AD-009: tags saem antes de decodificar as entidades; "&lt;url&gt;" fica como texto.
    raw = _copia(tmp_path)
    doc = (raw / "doc.csv").read_text(encoding="utf-8")
    doc = doc.replace(
        '"Relatório: a unidade',
        '"<p>Ver &lt;https://exemplo.gov.br/a?b=1&amp;c=2&gt;.</p> Relatório: a unidade',
    )
    (raw / "doc.csv").write_text(doc, encoding="utf-8")

    excerto = ler(raw).docs.set_index("id").loc["10001", "excerto"]

    assert excerto.startswith("Ver <https://exemplo.gov.br/a?b=1&c=2>. Relatório: a unidade")


def test_mesmo_documento_id_faltante_em_duas_linhas_conta_uma_vez(tmp_path):
    raw = _copia(tmp_path)
    _anexar_qrels(raw, ["1,99901,2,BM25+LLM,9", "2,99901,1,BM25+LLM,9"])

    with pytest.raises(DadosInvalidos) as erro:
        validar(ler(raw))

    assert str(erro.value) == "1 documento_id de qrel.csv ausentes em doc.csv; exemplos: 99901"
