"""Gráfico de nDCG@10 no G1 a partir das métricas da execução local."""

import os
from pathlib import Path

import pandas as pd
from matplotlib.figure import Figure

from projeto_b import config
from projeto_b.dados import DadosInvalidos

# nDCG@10 (×100) no G1, Tabela 5 do artigo; os mesmos valores estão em results/artigo.csv.
REFERENCIAS = {"BM25 do artigo": 27.5, "OpenAI.large do artigo": 47.3}
MODOS = {
    "lexical": "Lexical (PostgreSQL)",
    "bm25": "BM25 de referência",
    "densa": "Densa",
    "hibrida": "Híbrida",
    "hibrida+rerank": "Híbrida com rerank",
}
MODELOS = {"jina": "Jina v4 (1.024 dimensões)"}
FUNDO, TINTA, TINTA_SECUNDARIA, AZUL = "#ffffff", "#191919", "#666666", "#257de0"


def _decimal(valor: float) -> str:
    return f"{valor:.1f}".replace(".", ",")


def _nome(modo: str, modelo: str) -> str:
    nome = MODOS.get(modo, modo)
    return nome if modelo == "-" else f"{nome}, {MODELOS.get(modelo, modelo)}"


def dados_g1(caminho: Path) -> tuple[list[tuple[str, float]], dict[str, float]]:
    """Barras (nome, nDCG@10) do G1 em ordem crescente e as referências do artigo."""
    try:
        tabela = pd.read_csv(
            caminho, usecols=["modo", "modelo", "grupo", "nDCG@10"], dtype={"nDCG@10": float}
        )
    except (OSError, ValueError) as e:  # coluna ausente e erros de leitura são ValueError
        raise DadosInvalidos(f"{caminho}: não foi possível ler ({e})") from e
    g1 = tabela[tabela.grupo == "G1"].sort_values("nDCG@10")
    if g1.empty:
        raise DadosInvalidos(f"{caminho}: nenhuma linha do grupo G1")
    if g1["nDCG@10"].isna().any():
        raise DadosInvalidos(f"{caminho}: há linhas do G1 sem valor de nDCG@10")
    nomes = map(_nome, g1.modo, g1.modelo)
    return list(zip(nomes, g1["nDCG@10"].tolist(), strict=True)), REFERENCIAS


def _desenhar(barras: list[tuple[str, float]], referencias: dict[str, float]) -> Figure:
    nomes, valores = zip(*barras, strict=True)
    # Sem pyplot: não há janela nem backend a escolher. Fundo opaco: o GitHub tem tema escuro.
    figura = Figure(figsize=(9, 1.5 + 0.42 * len(barras)), layout="constrained", facecolor=FUNDO)
    eixo = figura.subplots()
    eixo.set_facecolor(FUNDO)
    grupo = eixo.barh(range(len(barras)), valores, height=0.55, color=AZUL)
    for nome, valor in referencias.items():
        eixo.axvline(valor, color=TINTA_SECUNDARIA, linewidth=1.5, linestyle=(0, (4, 2.7)))
        eixo.annotate(
            f"{nome}\n{_decimal(valor)}",
            (valor, 1),
            xytext=(0, 4),
            xycoords=("data", "axes fraction"),
            textcoords="offset points",
            ha="center",
            va="bottom",
            color=TINTA_SECUNDARIA,
            fontsize=9,
        )
    # O fundo do rótulo interrompe a linha de referência que passaria por cima do número.
    eixo.bar_label(
        grupo,
        labels=[_decimal(v) for v in valores],
        padding=4,
        color=TINTA,
        bbox={"facecolor": FUNDO, "edgecolor": "none", "pad": 1},
        zorder=3,
    )
    eixo.set_yticks(range(len(barras)), nomes, color=TINTA, fontsize=10)
    eixo.set_xlim(0, max(*valores, *referencias.values()) * 1.12)
    eixo.set_xticks([])  # toda barra já tem o valor
    eixo.tick_params(length=0)
    eixo.spines[["top", "right", "bottom"]].set_visible(False)
    eixo.spines["left"].set_color("#d9d9d9")
    figura.suptitle("nDCG@10 (×100) no grupo G1 do JurisTCU", color=TINTA, fontsize=13)
    return figura


def gerar() -> None:
    pasta = config.DATA_DIR / "resultados"
    figura = _desenhar(*dados_g1(pasta / "metricas.csv"))
    destino = pasta / "ndcg10.png"
    # Escreve ao lado e troca com os.replace: uma falha preserva o gráfico anterior.
    tmp = destino.with_name(destino.name + ".tmp")
    try:
        figura.savefig(tmp, format="png", dpi=160)
        os.replace(tmp, destino)
    finally:
        tmp.unlink(missing_ok=True)
    print(f"grafico: {destino}")
