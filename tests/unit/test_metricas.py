import copy
import json
import math
from pathlib import Path
from typing import NamedTuple

import pandas as pd
import pytest

from projeto_b.avaliacao import metricas, sem_relevantes

CASO = json.loads(
    (Path(__file__).parents[1] / "fixtures" / "metricas_caso.json").read_text(encoding="utf-8")
)
QRELS = pd.DataFrame(CASO["qrels"])


class Resultado(NamedTuple):
    # Mesmos campos de busca.Resultado (T13); metricas só usa documento_id e a ordem da lista.
    documento_id: str
    score: float
    posicao: int


def _lista(ids: list[str]) -> list[Resultado]:
    return [Resultado(d, 1.0 / i, i) for i, d in enumerate(ids, 1)]


def _rankings(*consultas: str) -> dict[str, list[Resultado]]:
    return {c: _lista(CASO["rankings"][c]) for c in consultas}


def _qrels(*linhas: tuple[str, str, int]) -> pd.DataFrame:
    return pd.DataFrame(linhas, columns=["consulta_id", "documento_id", "nota"])


def test_caso_conhecido_bate_com_o_calculo_a_mao():
    assert metricas(_rankings(*CASO["rankings"]), QRELS) == pytest.approx(
        CASO["esperado"], abs=1e-6
    )


def test_nao_julgado_conta_como_irrelevante_e_nota_zero_nao_e_relevante():
    nao_julgado = metricas({"q": _lista(["x", "r"])}, _qrels(("q", "r", 2)))
    assert nao_julgado == pytest.approx(
        {
            "P@10": 10.0,
            "R@10": 100.0,
            "MRR@10": 50.0,
            "nDCG@10": 100 / math.log2(3),
            "Judged@10": 50.0,
        },
        abs=1e-6,
    )

    nota_zero = metricas({"q": _lista(["z", "r"])}, _qrels(("q", "z", 0), ("q", "r", 2)))
    assert nota_zero == pytest.approx(
        {
            "P@10": 10.0,
            "R@10": 100.0,
            "MRR@10": 50.0,
            "nDCG@10": 100 / math.log2(3),
            "Judged@10": 100.0,
        },
        abs=1e-6,
    )

    so_irrelevantes = metricas({"q": _lista(["x", "z"])}, _qrels(("q", "z", 0), ("q", "r", 1)))
    assert so_irrelevantes == pytest.approx(
        {"P@10": 0.0, "R@10": 0.0, "MRR@10": 0.0, "nDCG@10": 0.0, "Judged@10": 50.0}, abs=1e-6
    )


def test_consulta_sem_relevante_julgado_fica_fora_da_media_de_r10():
    sem_q3 = metricas(_rankings("q1", "q2", "q4", "q5"), QRELS)
    com_q3 = metricas(_rankings("q1", "q2", "q3", "q4", "q5"), QRELS)

    assert sem_q3["R@10"] == pytest.approx(25.0, abs=1e-6)
    assert com_q3["R@10"] == pytest.approx(25.0, abs=1e-6)  # contando q3 como 0 daria 20.0
    assert sem_relevantes(QRELS, ["q1", "q2", "q3", "q4", "q5", "fora"]) == ["q3", "fora"]
    assert math.isnan(metricas(_rankings("q3"), QRELS)["R@10"])

    # Consulta sem nenhuma linha no gabarito: fora de R@10 e 0 nas demais (o pytrec_eval a omite).
    fora = metricas({**_rankings("q1"), "fora": _lista(["101"])}, QRELS)
    n1 = CASO["por_consulta"]["q1"]["nDCG@10"]
    assert fora == pytest.approx(
        {"P@10": 10.0, "R@10": 50.0, "MRR@10": 25.0, "nDCG@10": 50 * n1, "Judged@10": 15.0},
        abs=1e-6,
    )


def test_lista_vazia_conta_zero_nas_medias():
    sem_q4 = metricas(_rankings("q1", "q2"), QRELS)
    com_q4 = metricas(_rankings("q1", "q2", "q4"), QRELS)

    n1 = CASO["por_consulta"]["q1"]["nDCG@10"]
    n2 = CASO["por_consulta"]["q2"]["nDCG@10"]
    assert sem_q4 == pytest.approx(
        {
            "P@10": 15.0,
            "R@10": 50.0,
            "MRR@10": 100 * (1 / 2 + 1 / 3) / 2,
            "nDCG@10": 50 * (n1 + n2),
            "Judged@10": 100 * (3 / 10 + 2 / 3) / 2,
        },
        abs=1e-6,
    )
    assert com_q4 == pytest.approx(
        {
            "P@10": 10.0,
            "R@10": 100 / 3,
            "MRR@10": 100 * (1 / 2 + 1 / 3) / 3,
            "nDCG@10": 100 * (n1 + n2) / 3,
            "Judged@10": 100 * (3 / 10 + 2 / 3) / 3,
        },
        abs=1e-6,
    )


def test_judged_conta_qualquer_nota_no_top_10():
    # Top 10 com 6 julgados, um deles com nota 0 (j6); j11 é julgado, mas está na posição 11.
    lista = _lista(["j1", "x1", "j2", "j3", "x2", "j4", "x3", "j5", "x4", "j6", "j11"])
    notas = {"j1": 3, "j2": 1, "j3": 2, "j4": 1, "j5": 3, "j6": 0, "j11": 3, "fora": 2}
    qrels = _qrels(*(("q", d, n) for d, n in notas.items()))

    assert metricas({"q": lista}, qrels)["Judged@10"] == pytest.approx(60.0, abs=1e-6)


def test_judged_com_menos_de_10_resultados_divide_pelos_retornados():
    # Convenção do ir_measures (a spec não define o caso); P@10 continua dividindo por 10.
    m = metricas({"q": _lista(["a", "x", "b"])}, _qrels(("q", "a", 1), ("q", "b", 0)))

    assert m["Judged@10"] == pytest.approx(200 / 3, abs=1e-6)
    assert m["P@10"] == pytest.approx(10.0, abs=1e-6)


def test_so_listas_vazias_dao_zero_em_todas_as_medidas():
    # Sozinho, o Judged do ir_measures divide por zero numa lista vazia.
    assert metricas(_rankings("q4"), QRELS) == {
        "P@10": 0.0,
        "R@10": 0.0,
        "MRR@10": 0.0,
        "nDCG@10": 0.0,
        "Judged@10": 0.0,
    }


# O trec_eval desempata por docno decrescente e o provedor msmarco do ir_measures (RR@10) por
# doc_id crescente: cada par inverte a ordem da busca num dos dois se o score original for usado.
@pytest.mark.parametrize(("primeiro", "segundo"), [("1", "2"), ("2", "1")])
def test_empate_mantem_a_ordem_da_busca_sem_alterar_os_scores(primeiro, segundo):
    rankings = {"t": [Resultado(primeiro, 0.5, 1), Resultado(segundo, 0.5, 2)]}
    antes = copy.deepcopy(rankings)

    m = metricas(rankings, _qrels(("t", primeiro, 1)))

    assert m["MRR@10"] == pytest.approx(100.0, abs=1e-6)
    assert m["nDCG@10"] == pytest.approx(100.0, abs=1e-6)
    assert rankings == antes
