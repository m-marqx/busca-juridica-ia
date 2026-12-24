import pandas as pd
import pytest

from projeto_b import config, demo

GRUPOS = ("G1", "G2", "G3")


def _consulta(id_, densa, bm25, grupo="G1"):
    return {
        "id": str(id_),
        "grupo": grupo,
        "densa": {"ndcg10": densa},
        "bm25": {"ndcg10": bm25},
    }


def _com_outros_grupos(consultas):
    outros = [
        _consulta(base + n, *valores, grupo)
        for base, grupo in ((60, "G2"), (110, "G3"))
        for n, valores in enumerate([(9.0, 1.0), (1.0, 9.0)])
    ]
    return [*outros, *consultas]


def _do_g1(consultas):
    sugeridas = demo.sugerir(_com_outros_grupos(consultas))
    assert [s["consulta_id"] for s in sugeridas[2:]] == ["60", "61", "110", "111"]
    assert [s["vence"] for s in sugeridas] == ["densa", "bm25"] * 3
    return [s["consulta_id"] for s in sugeridas[:2]]


def test_sugere_a_mediana_e_nao_o_extremo_nem_a_media():
    # Vitórias: 1, 2 e 90 (média 31, perto de nenhuma); derrotas: -80, -3 e -2.
    vitorias = [_consulta(1, 91.0, 1.0), _consulta(2, 3.0, 1.0), _consulta(3, 2.0, 1.0)]
    derrotas = [_consulta(4, 1.0, 81.0), _consulta(5, 1.0, 4.0), _consulta(6, 1.0, 3.0)]

    assert _do_g1(vitorias + derrotas) == ["2", "5"]


def test_com_numero_par_fica_a_de_menor_diferenca_das_duas_do_meio():
    vitorias = [_consulta(n, 10.0 * n, 0.0) for n in (4, 3, 2, 1)]
    derrotas = [_consulta(10 + n, 0.0, 10.0 * n) for n in (1, 2, 3, 4)]

    assert _do_g1(vitorias + derrotas) == ["2", "13"]


def test_empate_de_diferenca_vai_para_o_menor_id_numerico():
    # 0,3 - 0,1 e 0,2 - 0,0 diferem em float; "10" viria antes de "9" como texto.
    vitorias = [_consulta(10, 0.3, 0.1), _consulta(9, 0.2, 0.0)]

    assert _do_g1([*vitorias, _consulta(20, 0.0, 1.0)]) == ["9", "20"]


def test_empate_entre_os_metodos_nao_e_vitoria_nem_derrota():
    consultas = [_consulta(1, 5.0, 5.0), _consulta(2, 6.0, 5.0), _consulta(3, 5.0, 6.0)]

    assert _do_g1(consultas) == ["2", "3"]


@pytest.mark.parametrize(
    ("consultas", "vence"),
    [([_consulta(1, 1.0, 2.0)], "densa"), ([_consulta(1, 2.0, 1.0)], "bm25")],
)
def test_grupo_sem_vitoria_ou_sem_derrota_e_erro(consultas, vence):
    with pytest.raises(demo.ExportacaoInvalida, match=f"G1: nenhuma consulta em que {vence} vence"):
        demo.sugerir(_com_outros_grupos(consultas))


def _exportado():
    """Uma consulta por grupo, com um acerto na posição 1: nDCG@10 de 100 nos dois métodos."""
    resultados = [
        {"documento_id": "d1", "posicao": 1, "score": 0.9, "nota": 3},
        {"documento_id": "d2", "posicao": 2, "score": 0.8, "nota": None},
    ]
    consultas = [
        {
            "id": str(n),
            "grupo": grupo,
            "gabarito": {"d1": 3, "d3": 0},
            "densa": {"ndcg10": 100.0, "resultados": resultados},
            "bm25": {"ndcg10": 100.0, "resultados": resultados},
        }
        for n, grupo in enumerate(GRUPOS)
    ]
    comum = {"sem_citacao": False, "citacoes_invalidas": 0}
    citacoes = [{"n": 1, "documento_id": "d1"}, {"n": 2, "documento_id": "d2"}]
    respostas = [
        {"id": "2", "grupo": "G3", "citacoes": citacoes, "recusou": False} | comum,
        {"id": "fora-01", "grupo": "fora", "citacoes": [], "recusou": True} | comum,
    ]
    return {"consultas": consultas, "respostas": respostas}


@pytest.fixture
def referencias():
    def gravar(rag=None, **ndcg):
        config.RESULTS_DIR.mkdir(exist_ok=True)
        linhas = [
            (modo, modelo, g, 1, 0, 0, 0, ndcg.get(modo, 100.0), 0)
            for modo, modelo in [
                ("lexical", "-"),
                ("bm25", "-"),
                ("densa", "bge-m3"),
                ("hibrida", "bge-m3"),
            ]
            for g in GRUPOS
        ]
        colunas = "modo modelo grupo n_consultas P@10 R@10 MRR@10 nDCG@10 Judged@10".split()
        pd.DataFrame(linhas, columns=colunas).to_csv(
            config.RESULTS_DIR / "metricas.csv", index=False
        )
        linha = {
            "execucao_id": "e1",
            "modelo_llm": demo.MODELO_LLM,
            "n_g3": 1,
            "precisao_citacoes": 50.0,
            "pct_citacoes_nao_julgadas": 50.0,
            "pct_sem_citacao": 0.0,
            "pct_recusa_g3": 0.0,
            "recusas_fora_dominio": "1/1",
        }
        pd.DataFrame([linha | (rag or {})]).to_csv(
            config.RESULTS_DIR / "rag_metricas.csv", index=False
        )

    return gravar


def test_confere_com_as_referencias_e_mostra_as_seis_linhas(referencias, capsys):
    referencias()

    assert demo.conferir(_exportado()) == []

    linhas = [linha.split() for linha in capsys.readouterr().out.splitlines()[1:]]
    assert linhas == [
        [nome, grupo, "100.0", "100.0", "+0.0", limite]
        for nome, limite in (("densa", "4.0"), ("bm25", "0.5"))
        for grupo in GRUPOS
    ]


@pytest.mark.parametrize(
    ("modo", "referencia", "passa"),
    [
        ("densa", 96.0, True),
        ("densa", 95.9, False),
        ("densa", 104.0, True),
        ("densa", 104.1, False),
        ("bm25", 99.5, True),
        ("bm25", 99.4, False),
        ("bm25", 100.5, True),
        ("bm25", 100.6, False),
    ],
)
def test_limite_do_ndcg_por_metodo(referencias, modo, referencia, passa):
    referencias(**{modo: referencia})

    falhas = demo.conferir(_exportado())

    diferenca = f"{100 - referencia:+.1f}"
    esperado = [f"{modo}/{g}: nDCG@10 difere {diferenca}" for g in GRUPOS]
    assert [f.partition(" (")[0] for f in falhas] == ([] if passa else esperado)


def test_ndcg_e_recalculado_da_ordem_e_do_gabarito_e_nao_lido_do_json(referencias, capsys):
    exportado = _exportado()
    # O primeiro lugar passa ao documento sem nota: 1 / log2(3) = 63,1.
    exportado["consultas"][0]["densa"]["resultados"] = [
        {"documento_id": "d1", "posicao": 2, "score": 0.9, "nota": 3},
        {"documento_id": "d2", "posicao": 1, "score": 0.8, "nota": None},
    ]
    # Um relevante que a busca não achou entra no ideal: 3 / (3 + 3 / log2(3)) = 61,3.
    exportado["consultas"][1]["gabarito"]["d9"] = 3
    referencias()

    falhas = demo.conferir(exportado)

    saida = capsys.readouterr().out
    assert "63.1" in saida
    assert saida.count("61.3") == 2
    assert falhas == [
        "densa/G1: nDCG@10 difere -36.9 (limite 4.0)",
        "densa/G2: nDCG@10 difere -38.7 (limite 4.0)",
        "bm25/G2: nDCG@10 difere -38.7 (limite 0.5)",
    ]


def test_consulta_a_menos_e_falha(referencias):
    referencias()
    exportado = _exportado()
    exportado["consultas"].append(exportado["consultas"][0] | {"id": "9"})

    assert demo.conferir(exportado) == [
        "densa/G1: 2 consultas, não as publicadas",
        "bm25/G1: 2 consultas, não as publicadas",
    ]


@pytest.mark.parametrize(
    ("metrica", "publicado", "exportado"),
    [
        ("n_g3", 50, 1),
        ("precisao_citacoes", 50.1, 50.0),
        ("pct_citacoes_nao_julgadas", 49.9, 50.0),
        ("pct_sem_citacao", 1.0, 0.0),
        ("pct_recusa_g3", 1.0, 0.0),
        ("recusas_fora_dominio", "9/10", "1/1"),
    ],
)
def test_metricas_das_respostas_tem_de_ser_iguais(referencias, metrica, publicado, exportado):
    referencias(rag={metrica: publicado})

    assert demo.conferir(_exportado()) == [
        f"respostas: {metrica}: exportado {exportado}, publicado {publicado}"
    ]
