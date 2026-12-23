import pandas as pd
import pytest

from projeto_b import config, grafico
from projeto_b.__main__ import main

METRICAS = config.DATA_DIR / "resultados" / "metricas.csv"
PNG = METRICAS.with_name("ndcg10.png")


@pytest.fixture(autouse=True)
def tabela(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)  # o comando não usa banco
    g1 = [("lexical", "-", 8.4), ("densa", "bge-m3", 43.3), ("bm25", "-", 28.2)]
    g1 += [("hibrida", "jina", 19.3)]
    linhas = [(*par, g, v + i) for *par, v in g1 for i, g in enumerate(("G1", "G2", "G3"))]
    tabela = pd.DataFrame(linhas, columns=["modo", "modelo", "grupo", "nDCG@10"])
    METRICAS.parent.mkdir(parents=True)
    tabela.to_csv(METRICAS, index=False)
    return tabela


def test_grava_o_png():
    assert main(["grafico"]) == 0

    assert PNG.read_bytes().startswith(b"\x89PNG\r\n\x1a\n")
    assert sorted(p.name for p in METRICAS.parent.iterdir()) == ["metricas.csv", "ndcg10.png"]
    assert not config.RESULTS_DIR.exists()


def test_dados_so_do_g1_ordenados_e_com_as_referencias():
    barras, referencias = grafico.dados_g1(METRICAS)

    assert barras == [
        ("Lexical (PostgreSQL)", 8.4),
        ("Híbrida, Jina v4 (1.024 dimensões)", 19.3),
        ("BM25 de referência", 28.2),
        ("Densa, bge-m3", 43.3),
    ]
    assert referencias == {"BM25 do artigo": 27.5, "OpenAI.large do artigo": 47.3}


def test_hibrida_com_rerank_tem_nome_legivel(tabela):
    tabela.loc[tabela.modo == "hibrida", ["modo", "modelo"]] = ["hibrida+rerank", "e5-base"]
    tabela.to_csv(METRICAS, index=False)

    assert ("Híbrida com rerank, e5-base", 19.3) in grafico.dados_g1(METRICAS)[0]


def test_figura_mostra_as_referencias_e_os_valores():
    eixo = grafico._desenhar(*grafico.dados_g1(METRICAS)).axes[0]

    assert [linha.get_xdata()[0] for linha in eixo.lines] == [27.5, 47.3]
    textos = {t.get_text() for t in eixo.texts}
    assert {"BM25 do artigo\n27,5", "OpenAI.large do artigo\n47,3"} <= textos
    assert {"8,4", "19,3", "28,2", "43,3"} <= textos


def _falha(capsys):
    assert main(["grafico"]) == 1
    assert not PNG.exists()
    return capsys.readouterr().err


def test_arquivo_ausente(capsys):
    METRICAS.unlink()
    assert "metricas.csv" in _falha(capsys)


def test_coluna_ausente(tabela, capsys):
    tabela.drop(columns="nDCG@10").to_csv(METRICAS, index=False)
    assert "nDCG@10" in _falha(capsys)


def test_sem_linhas_do_g1(tabela, capsys):
    tabela[tabela.grupo != "G1"].to_csv(METRICAS, index=False)
    assert "G1" in _falha(capsys)


def test_valor_vazio_no_g1(tabela, capsys):
    tabela.loc[0, "nDCG@10"] = None
    tabela.to_csv(METRICAS, index=False)
    assert "nDCG@10" in _falha(capsys)
