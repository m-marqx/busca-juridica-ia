"""Métricas de RI sobre os rankings da busca (RF09)."""

import math
from collections.abc import Iterable, Sequence

import ir_measures
import pandas as pd
from ir_measures import RR, Judged, P, R, nDCG
from sqlalchemy import text

from projeto_b import busca, config, db

# Relevante = nota ≥ 1 (spec: nota > 0); nDCG com ganho linear igual à nota (trec_eval).
MEDIDAS = {
    "P@10": P(rel=1) @ 10,
    "R@10": R(rel=1) @ 10,
    "MRR@10": RR(rel=1) @ 10,
    "nDCG@10": nDCG @ 10,
    # Qualquer nota conta, 0 inclusive; com menos de 10 resultados, divide pelos retornados.
    "Judged@10": Judged @ 10,
}


def sem_relevantes(qrels: pd.DataFrame, consultas: Iterable[str]) -> list[str]:
    # Inclui consultas ausentes do gabarito; a ordem de entrada é preservada.
    com = set(qrels.consulta_id[qrels.nota > 0])
    return [c for c in consultas if c not in com]


def metricas(rankings: dict[str, list], qrels: pd.DataFrame) -> dict[str, float]:
    """rankings: consulta_id -> lista na ordem da busca; cada item tem .documento_id."""
    gabarito: dict[str, dict[str, int]] = {}
    for q in qrels.itertuples():
        gabarito.setdefault(q.consulta_id, {})[q.documento_id] = int(q.nota)
    # Score de avaliação = -posição, com posição = índice + 1 na lista: o avaliador não reordena
    # empates e o score publicado pela busca fica intocado (AD-008.3).
    run = {
        c: {r.documento_id: -float(i) for i, r in enumerate(lista, 1)}
        for c, lista in rankings.items()
        if lista  # Judged divide por zero em lista vazia; sem ela no run, vale 0 na média abaixo
    }
    nomes = {str(m): nome for nome, m in MEDIDAS.items()}
    valores = {
        (nomes[str(m.measure)], m.query_id): m.value
        for m in ir_measures.iter_calc(list(MEDIDAS.values()), gabarito, run)
    }
    # A média é feita aqui, sobre as consultas de rankings: o ir_measures omite as que não estão
    # no gabarito e preenche com 0 as que só estão no gabarito.
    excluidas = set(sem_relevantes(qrels, rankings))
    resultado = {}
    for nome in MEDIDAS:
        # Sem relevante julgado: fora de R@10 (AC4); nas demais vale 0 (spec não define).
        consultas = [c for c in rankings if nome != "R@10" or c not in excluidas]
        soma = sum(valores.get((nome, c), 0.0) for c in consultas)
        resultado[nome] = 100 * soma / len(consultas) if consultas else math.nan
    return resultado


def avaliar(
    configs: Sequence[tuple[str, str]] = (("lexical", "-"), ("densa", "e5-base")),
) -> pd.DataFrame:
    """Roda as consultas do gabarito com k=10 e grava metricas.csv e avisos.txt em RESULTS_DIR.

    Cada config é (modo, modelo); o modo lexical usa modelo "-".
    """
    eng = db.engine()
    try:
        with eng.connect() as conn:
            consultas = conn.execute(
                text("SELECT id, grupo, texto FROM consulta ORDER BY grupo, id")
            ).all()
            qrels = pd.read_sql(text("SELECT consulta_id, documento_id, nota FROM qrel"), conn)
            linhas = []
            for modo, modelo in configs:
                print(f"avaliar: {modo} {modelo} ({len(consultas)} consultas)")
                if modo not in ("lexical", "densa"):
                    raise ValueError(f"modo desconhecido: {modo!r}")
                rankings = {}
                for id_, _, texto in consultas:
                    rankings[id_] = (
                        busca.lexical(conn, texto, k=10)
                        if modo == "lexical"
                        else busca.densa(conn, texto, modelo, k=10)
                    )
                for grupo in sorted({g for _, g, _ in consultas}):
                    ids = [id_ for id_, g, _ in consultas if g == grupo]
                    valores = metricas({c: rankings[c] for c in ids}, qrels)
                    linhas.append(
                        {"modo": modo, "modelo": modelo, "grupo": grupo, "n_consultas": len(ids)}
                        | {m: round(v, 1) for m, v in valores.items()}
                    )
    finally:
        eng.dispose()

    config.RESULTS_DIR.mkdir(parents=True, exist_ok=True)
    tabela = pd.DataFrame(linhas, columns=["modo", "modelo", "grupo", "n_consultas", *MEDIDAS])
    # Média sem consulta elegível (NaN) vira célula vazia; separador decimal ".".
    tabela.to_csv(config.RESULTS_DIR / "metricas.csv", index=False)
    grupo_de = {id_: g for id_, g, _ in consultas}
    avisos = "".join(
        f"{c}\t{grupo_de[c]}\n" for c in sem_relevantes(qrels, [c for c, _, _ in consultas])
    )
    (config.RESULTS_DIR / "avisos.txt").write_text(avisos, encoding="utf-8")
    return tabela
