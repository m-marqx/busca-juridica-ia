import json
from pathlib import Path

import pandas as pd

from projeto_b.avaliacao_rag import precisao_citacoes, sem_nota_minima


def _qrels(*linhas: tuple[str, str, int]) -> pd.DataFrame:
    return pd.DataFrame(linhas, columns=["consulta_id", "documento_id", "nota"])


def _resposta(consulta_id, *documentos, grupo="G3", invalidas=0, recusou=False, uso=(0, 0)):
    return {
        "consulta_id": consulta_id,
        "grupo": grupo,
        "citacoes": [
            {"n": n, "documento_id": d, "numacordao": n, "anoacordao": 2020}
            for n, d in enumerate(documentos, 1)
        ],
        "citacoes_invalidas": invalidas,
        "recusou": recusou,
        "sem_citacao": not documentos and not recusou,
        "uso": {"tokens_entrada": uso[0], "tokens_saida": uso[1], "do_cache": False},
    }


def _fora(recusas: int, respondidas: int) -> list[dict]:
    return [
        _resposta(f"f{i}", grupo="fora", recusou=i < recusas) for i in range(recusas + respondidas)
    ]


def test_caso_conhecido_exclui_indices_invalidos_do_denominador():
    qrels = _qrels(("q1", "a", 3), ("q1", "b", 2), ("q1", "c", 1))
    m = precisao_citacoes([_resposta("q1", "a", "b", "c", "x", invalidas=4)], qrels)

    assert m["precisao_citacoes"] == 50.0
    assert m["pct_citacoes_nao_julgadas"] == 25.0


def test_nota_zero_e_julgada_e_irrelevante():
    m = precisao_citacoes([_resposta("q1", "a", "z")], _qrels(("q1", "a", 2), ("q1", "z", 0)))

    assert m["precisao_citacoes"] == 50.0
    assert m["pct_citacoes_nao_julgadas"] == 0.0


def test_nota_vem_do_gabarito_da_propria_consulta():
    # "a" é relevante só para q2; em q1 tem nota 1 e em q3 não foi julgado.
    qrels = _qrels(("q1", "a", 1), ("q2", "a", 3))
    m = precisao_citacoes([_resposta("q1", "a"), _resposta("q3", "a")], qrels)

    assert m["precisao_citacoes"] == 0.0
    assert m["pct_citacoes_nao_julgadas"] == 50.0


def test_consulta_sem_nota_minima_entra_no_total_de_citacoes():
    qrels = _qrels(("q1", "a", 2), ("q2", "b", 1), ("q2", "c", 1), ("q2", "d", 0))
    m = precisao_citacoes([_resposta("q1", "a"), _resposta("q2", "b", "c", "d")], qrels)

    assert m["precisao_citacoes"] == 25.0  # a média por consulta daria 50.0
    assert sem_nota_minima(qrels, ["q9", "q2", "q1"]) == ["q9", "q2"]


def test_sem_citacao_valida_a_precisao_e_nula():
    m = precisao_citacoes([_resposta("q1", invalidas=2)], _qrels(("q1", "a", 3)))

    assert m["precisao_citacoes"] is None
    assert m["pct_citacoes_nao_julgadas"] is None
    assert m["pct_sem_citacao"] == 100.0


def test_colunas_separam_g3_e_fora_do_dominio_e_somam_todos_os_tokens():
    respostas = [
        _resposta("q1", "a", "b", "x", uso=(1000, 100)),
        _resposta("q2", recusou=True, uso=(200, 20)),
        _resposta("q3", recusou=True, uso=(30, 3)),
        _resposta("q4", invalidas=1, uso=(4, 1)),
        _resposta("q5", "c", "d", "e"),
        _resposta("q6", "f"),
        *_fora(recusas=9, respondidas=0),
        # Frase de recusa seguida de afirmação com fonte: não é recusa.
        _resposta("f9", "a", grupo="fora", uso=(50000, 5000)),
    ]
    respostas[1]["uso"]["do_cache"] = True  # o cache também soma
    respostas[2]["uso"] = {"do_cache": False}  # recusa sem LLM, sem as chaves de tokens
    qrels = _qrels(("q1", "a", 3), ("q1", "b", 2), ("q5", "c", 1), ("q5", "d", 1), ("f9", "a", 3))
    m = precisao_citacoes(respostas, qrels)

    assert m == {
        "n_g3": 6,
        "precisao_citacoes": 28.6,  # 2 de 7
        "pct_citacoes_nao_julgadas": 42.9,  # 3 de 7
        "pct_sem_citacao": 16.7,  # 1 de 6
        "pct_recusa_g3": 33.3,  # 2 de 6
        "recusas_fora_dominio": "9/10",
        "tokens_entrada": 51204,
        "tokens_saida": 5121,
        "custo_usd": 0,
    }
    assert list(m) == [  # ordem das colunas do CSV na spec
        "n_g3",
        "precisao_citacoes",
        "pct_citacoes_nao_julgadas",
        "pct_sem_citacao",
        "pct_recusa_g3",
        "recusas_fora_dominio",
        "tokens_entrada",
        "tokens_saida",
        "custo_usd",
    ]


def test_denominadores_vem_das_respostas_e_zero_da_nulo():
    so_fora = precisao_citacoes(_fora(recusas=1, respondidas=2), _qrels())
    assert so_fora["recusas_fora_dominio"] == "1/3"
    assert so_fora["n_g3"] == 0
    assert so_fora["pct_sem_citacao"] is None
    assert so_fora["pct_recusa_g3"] is None

    so_g3 = precisao_citacoes([_resposta("q1", recusou=True)], _qrels())
    assert so_g3["recusas_fora_dominio"] is None


def test_fixture_tem_dez_perguntas_distintas():
    caminho = Path(__file__).parents[1] / "fixtures" / "fora_dominio.json"
    perguntas = json.loads(caminho.read_text(encoding="utf-8"))

    assert len(perguntas) == len(set(perguntas)) == 10
    assert all(isinstance(p, str) and p.strip() for p in perguntas)
