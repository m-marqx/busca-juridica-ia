"""Comparação da reprodução local com as referências publicadas em results/."""

import sys

import pandas as pd

from projeto_b import config

CHAVE = ["modo", "modelo", "grupo"]
METRICAS = ["P@10", "R@10", "MRR@10", "nDCG@10", "Judged@10"]
GRADE_BASE = [
    (modo, modelo, grupo)
    for modo, modelo in [
        ("lexical", "-"),
        ("bm25", "-"),
        ("densa", "bge-m3"),
        ("hibrida", "bge-m3"),
    ]
    for grupo in ("G1", "G2", "G3")
]
TOLERANCIA = {"lexical": 0.5, "bm25": 0.5}
# O HNSW muda a cada construção e pode perder consultas inteiras. Numa média de 50 consultas, cada
# uma vale até 2 pontos; em 10 reconstruções com os mesmos vetores, a maior diferença foi 4
# (AD-015).
TOLERANCIA |= {"densa": 4.0, "hibrida": 4.0}


def _ler(caminho, falhas: list[str]) -> pd.DataFrame | None:
    """As linhas da grade base; None se o arquivo não puder ser comparado."""
    try:
        tabela = pd.read_csv(caminho)
    except (OSError, ValueError) as e:  # os erros de leitura do pandas são ValueError
        falhas.append(f"{caminho}: não foi possível ler ({e})")
        return None
    colunas = ["n_consultas", *METRICAS]
    if faltam := [c for c in [*CHAVE, *colunas] if c not in tabela]:
        falhas.append(f"{caminho}: faltam as colunas {', '.join(faltam)}")
        return None
    tabela[colunas] = tabela[colunas].apply(pd.to_numeric, errors="coerce")
    linhas = tabela.set_index(CHAVE)[colunas]
    for chave in GRADE_BASE:
        if (n := list(linhas.index).count(chave)) != 1:
            problema = "chave ausente" if n == 0 else f"chave duplicada ({n} linhas)"
            falhas.append(f"{caminho}: {'/'.join(chave)}: {problema}")
    return linhas[~linhas.index.duplicated(keep=False)]


def conferir() -> int:
    """Código de saída: 0 se a grade base reproduz as referências, 1 se alguma regra falhar."""
    falhas: list[str] = []
    local = _ler(config.DATA_DIR / "resultados" / "metricas.csv", falhas)
    referencia = _ler(config.RESULTS_DIR / "metricas.csv", falhas)
    diferencas = []
    if local is not None and referencia is not None:
        for chave in GRADE_BASE:
            if chave not in local.index or chave not in referencia.index:
                continue  # ausente ou duplicada: já está nas falhas
            nome, aqui, la = "/".join(chave), local.loc[chave], referencia.loc[chave]
            for coluna in ["n_consultas", *METRICAS]:
                # Sem arredondar, 0,5 exato entre valores de uma casa pode dar 0,5000000001.
                diferenca = round(abs(aqui[coluna] - la[coluna]), 6)
                limite = 0 if coluna == "n_consultas" else TOLERANCIA[chave[0]]
                if not diferenca <= limite:  # assim NaN também falha
                    falhas.append(
                        f"{nome}: {coluna}: local {aqui[coluna]:g}, referência {la[coluna]:g} "
                        f"(diferença máxima {limite:g})"
                    )
                elif coluna != "n_consultas":
                    diferencas.append((diferenca, f"{nome}, {coluna}"))
    if falhas:
        print("\n".join(falhas), file=sys.stderr)
        return 1
    maior, onde = max(diferencas)
    print(f"Reprodução confere com as referências; maior diferença: {maior:g} ponto ({onde})")
    return 0
