"""Métricas de RI sobre os rankings da busca (RF09)."""

import math
from collections.abc import Iterable

import ir_measures
import pandas as pd
from ir_measures import RR, P, R, nDCG

# Relevante = nota ≥ 1 (spec: nota > 0); nDCG com ganho linear igual à nota (trec_eval).
MEDIDAS = {
    "P@10": P(rel=1) @ 10,
    "R@10": R(rel=1) @ 10,
    "MRR@10": RR(rel=1) @ 10,
    "nDCG@10": nDCG @ 10,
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
