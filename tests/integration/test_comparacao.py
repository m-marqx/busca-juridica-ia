import csv

import numpy as np
import pytest

from projeto_b import avaliacao, config, jina
from projeto_b.__main__ import main

pytestmark = pytest.mark.integration


def _ler(nome):
    return (config.DATA_DIR / "resultados" / nome).read_text(encoding="utf-8")


def _tabela():
    """Células de cada linha da tabela de comparacao.md, sem a linha de separação."""
    linhas = [linha for linha in _ler("comparacao.md").splitlines() if linha.startswith("|")]
    cabecalho, separador, *corpo = [[c.strip() for c in x[1:-1].split("|")] for x in linhas]
    assert separador == ["---"] * 3 + ["---:"] * 3
    return [cabecalho, *corpo]


def _nossas_linhas():
    """As linhas do projeto esperadas, com o nDCG@10 de metricas.csv."""
    linhas = {}
    for r in csv.DictReader(_ler("metricas.csv").splitlines()):
        chave = ("projeto", r["modo"], r["modelo"])
        linhas.setdefault(chave, {})[r["grupo"]] = r["nDCG@10"]
    return [[*chave, v["G1"], v["G2"], v["G3"]] for chave, v in linhas.items()]


CABECALHO = ["origem", "método", "modelo", "G1", "G2", "G3"]


def test_comparacao_traz_nossas_linhas_e_as_do_artigo(corpus_mini):
    assert main(["avaliar", "--modelos", "e5-base"]) == 0

    cabecalho, *corpo = _tabela()
    assert cabecalho == CABECALHO
    nossas = _nossas_linhas()
    assert [linha[1:3] for linha in nossas] == [
        ["lexical", "-"],
        ["bm25", "-"],
        ["densa", "e5-base"],
        ["hibrida", "e5-base"],
    ]
    assert corpo[:4] == nossas
    artigo = corpo[4:]
    # results/artigo.csv publicado: 14 experimentos, e os valores que a spec e o PRD citam.
    assert len(artigo) == 14 and {linha[0] for linha in artigo} == {"artigo"}
    assert artigo[0] == ["artigo", "BM25 (baseline)", "-", "27.5", "51.1", "53.3"]
    assert artigo[-1][:4] == ["artigo", "OpenAI.large", "-", "47.3"]
    assert "nDCG@10 × 100" in _ler("comparacao.md")
    assert "jina" not in _ler("comparacao.md")
    assert _ler("avisos.txt") == "102\tG3\n"


def test_valor_do_artigo_sai_como_transcrito_e_o_que_falta_fica_vazio(corpus_mini):
    (config.RESULTS_DIR / "artigo.csv").write_text(
        "metodo,grupo,metrica,valor\n"
        "A,G1,nDCG@10,46.0\nA,G1,P@10,99.9\nA,G2,nDCG@10,7\nB,G3,nDCG@10,53.25\nB,G1,nDCG@10,\n"
        "C,G2,MRR@10,88.8\n",  # as outras métricas não entram na tabela
        encoding="utf-8",
    )

    avaliacao.avaliar([("lexical", "-")])

    assert _tabela()[1:] == [
        *_nossas_linhas(),
        ["artigo", "A", "-", "46.0", "7", ""],
        ["artigo", "B", "-", "", "", "53.25"],
    ]


def test_sem_artigo_so_nossas_linhas_e_aviso(corpus_mini, capsys):
    (config.RESULTS_DIR / "artigo.csv").unlink()

    assert main(["avaliar", "--modelos", "e5-base"]) == 0

    assert _tabela() == [CABECALHO, *_nossas_linhas()]
    aviso = "results/artigo.csv não encontrado; comparacao.md só com as linhas do projeto"
    assert _ler("avisos.txt").splitlines() == ["102\tG3", aviso]
    assert f"Aviso: {aviso}." in _ler("comparacao.md").splitlines()
    assert f"avaliar: {aviso}\n" in capsys.readouterr().out
    assert not (config.RESULTS_DIR / "artigo.csv").exists()


def test_linhas_da_jina_dizem_o_modelo_e_a_dimensao(corpus_mini, monkeypatch):
    def codificar(textos, task):
        vetores = [corpus_mini.vetor(t, 1024) for t in textos]
        return np.array(vetores, np.float32).reshape(-1, 1024), len(textos)

    monkeypatch.setenv("JINA_MODEL", "jina-embeddings-v4")
    monkeypatch.setattr(jina, "codificar", codificar)
    assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
    assert main(["ingerir", "--modelos", "jina"]) == 0

    assert main(["avaliar", "--modelos", "jina"]) == 0

    assert _tabela()[3][:3] == ["projeto", "densa", "jina"]
    nota = "Modelo `jina`: vetores do `jina-embeddings-v4` reduzidos a 1024 dimensões."
    assert nota in _ler("comparacao.md").splitlines()
