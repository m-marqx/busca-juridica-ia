import pandas as pd
import pytest

from projeto_b import config
from projeto_b.__main__ import main

COLUNAS = ["modo", "modelo", "grupo", "n_consultas", "P@10", "R@10", "MRR@10", "nDCG@10"]
COLUNAS += ["Judged@10"]
METRICAS = COLUNAS[4:]
LOCAL = config.DATA_DIR / "resultados" / "metricas.csv"
REFERENCIA = config.RESULTS_DIR / "metricas.csv"
BAIXO, ALTO = 31.7, 32.2
LADOS = pytest.mark.parametrize("lado", [LOCAL, REFERENCIA], ids=["local", "referencia"])


def _grade(*modelos):
    """Lexical, BM25 e, para cada modelo, densa e híbrida: 6 linhas mais 6 por modelo."""
    pares = [("lexical", "-"), ("bm25", "-")]
    pares += [(modo, m) for m in modelos for modo in ("densa", "hibrida")]
    linhas = [
        (*par, g, 50, 39.0, 31.7, 67.1, 28.2, 39.0) for par in pares for g in ("G1", "G2", "G3")
    ]
    return pd.DataFrame(linhas, columns=COLUNAS)


def _linha(tabela, modo="densa", modelo="bge-m3", grupo="G2"):
    return (tabela.modo == modo) & (tabela.modelo == modelo) & (tabela.grupo == grupo)


def _gravar(caminho, tabela):
    caminho.parent.mkdir(parents=True, exist_ok=True)
    tabela.to_csv(caminho, index=False)


@pytest.fixture(autouse=True)
def _arquivos(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)  # o comando não usa banco
    _gravar(LOCAL, _grade("bge-m3"))
    _gravar(REFERENCIA, _grade("e5-base", "bge-m3"))


def _alterar(caminho, coluna, valor, **chave):
    tabela = pd.read_csv(caminho)
    tabela[coluna] = tabela[coluna].astype(object)
    tabela.loc[_linha(tabela, **chave), coluna] = valor
    _gravar(caminho, tabela)


def _falhas(capsys):
    assert main(["conferir"]) == 1
    saida = capsys.readouterr()
    assert saida.out == ""
    return saida.err.splitlines()


@pytest.mark.parametrize(
    ("modelos", "linhas"), [(["e5-base", "bge-m3"], 18), (["e5-base", "bge-m3", "jina"], 24)]
)
def test_passa_com_referencias_de_18_e_24_linhas(modelos, linhas, capsys):
    referencia = _grade(*modelos)
    assert len(referencia) == linhas
    _gravar(REFERENCIA, referencia)
    _alterar(LOCAL, "MRR@10", 67.4)

    assert main(["conferir"]) == 0

    saida = capsys.readouterr()
    assert saida.err == ""
    assert len(saida.out.splitlines()) == 1
    assert "0.3 ponto (densa/bge-m3/G2, MRR@10)" in saida.out


def test_linhas_extras_sao_ignoradas_dos_dois_lados():
    extras = _grade("e5-base", "bge-m3")
    extras.loc[extras.modelo == "e5-base", METRICAS] = 99.0
    _gravar(LOCAL, pd.concat([extras, extras[extras.modelo == "e5-base"]]))
    assert main(["conferir"]) == 0

    _gravar(LOCAL, _grade("bge-m3"))
    _gravar(REFERENCIA, pd.concat([extras, extras[extras.modelo == "e5-base"]]))
    assert main(["conferir"]) == 0


@LADOS
def test_chave_ausente(lado, capsys):
    tabela = pd.read_csv(lado)
    _gravar(lado, tabela[~_linha(tabela)])
    assert _falhas(capsys) == [f"{lado}: densa/bge-m3/G2: chave ausente"]


@LADOS
def test_chave_duplicada(lado, capsys):
    tabela = pd.read_csv(lado)
    _gravar(lado, pd.concat([tabela, tabela[_linha(tabela)]]))
    assert _falhas(capsys) == [f"{lado}: densa/bge-m3/G2: chave duplicada (2 linhas)"]


def test_contagem_diferente(capsys):
    _alterar(LOCAL, "n_consultas", 49)
    [falha] = _falhas(capsys)
    assert falha.startswith("densa/bge-m3/G2: n_consultas: local 49, referência 50")


@pytest.mark.parametrize("metrica", METRICAS)
@pytest.mark.parametrize("sinal", [1, -1])
@pytest.mark.parametrize(
    ("modo", "modelo", "limite"),
    [("lexical", "-", 0.5), ("bm25", "-", 0.5), ("densa", "bge-m3", 4), ("hibrida", "bge-m3", 4)],
)
def test_diferenca_no_limite_passa_e_acima_dele_falha(metrica, sinal, modo, modelo, limite, capsys):
    valor = _grade()[metrica][0]
    _alterar(LOCAL, metrica, round(valor + sinal * limite, 1), modo=modo, modelo=modelo)
    assert main(["conferir"]) == 0
    capsys.readouterr()

    _alterar(LOCAL, metrica, round(valor + sinal * (limite + 0.1), 1), modo=modo, modelo=modelo)
    [falha] = _falhas(capsys)
    assert falha.startswith(f"{modo}/{modelo}/G2: {metrica}: ")
    assert falha.endswith(f"(diferença máxima {limite})")


@pytest.mark.parametrize(("local", "referencia"), [(BAIXO, ALTO), (ALTO, BAIXO)])
def test_erro_de_ponto_flutuante_no_limite_nao_reprova(local, referencia):
    assert ALTO - BAIXO > 0.5
    _alterar(LOCAL, "nDCG@10", local, modo="bm25", modelo="-")
    _alterar(REFERENCIA, "nDCG@10", referencia, modo="bm25", modelo="-")
    assert main(["conferir"]) == 0


@LADOS
@pytest.mark.parametrize("coluna", ["n_consultas", "R@10"])
def test_valor_ausente(lado, coluna, capsys):
    _alterar(lado, coluna, None)
    [falha] = _falhas(capsys)
    assert falha.startswith(f"densa/bge-m3/G2: {coluna}: ")


def test_lista_todas_as_falhas(capsys):
    _alterar(LOCAL, "P@10", 50.0)
    _alterar(LOCAL, "R@10", 50.0, modo="lexical", modelo="-", grupo="G1")
    falhas = _falhas(capsys)
    assert [f.split(": ")[:2] for f in falhas] == [
        ["lexical/-/G1", "R@10"],
        ["densa/bge-m3/G2", "P@10"],
    ]


@LADOS
def test_arquivo_ausente(lado, capsys):
    lado.unlink()
    lado.parent.rmdir()
    [falha] = _falhas(capsys)
    assert falha.startswith(f"{lado}: não foi possível ler")
    assert not lado.parent.exists()  # conferir só lê


@LADOS
def test_coluna_ausente(lado, capsys):
    _gravar(lado, pd.read_csv(lado).drop(columns="Judged@10"))
    assert _falhas(capsys) == [f"{lado}: faltam as colunas Judged@10"]
