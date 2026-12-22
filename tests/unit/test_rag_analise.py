import pytest

from projeto_b.rag import RECUSA, Analise, Citacao, Documento, analisar_resposta

RECUSADA = Analise(citacoes=[], citacoes_invalidas=0, recusou=True, sem_citacao=False)


def _docs(n: int) -> list[Documento]:
    return [
        Documento(f"id-{i}", f"{100 + i}", 2010 + i, None, None, f"enunciado {i}", None)
        for i in range(1, n + 1)
    ]


def _analise(numeros: list[int], invalidas: int = 0) -> Analise:
    """Análise esperada de uma resposta que não é recusa."""
    return Analise(
        citacoes=[Citacao(n, f"id-{n}", f"{100 + n}", 2010 + n) for n in numeros],
        citacoes_invalidas=invalidas,
        recusou=False,
        sem_citacao=not numeros,
    )


@pytest.mark.parametrize(
    ("texto", "n_docs", "numeros", "invalidas"),
    [
        ("Pode [1].", 5, [1], 0),
        ("Pode [1, 2].", 5, [1, 2], 0),
        ("Pode [1,2 , 3].", 5, [1, 2, 3], 0),
        ("Pode [1,\u00a02].", 5, [1, 2], 0),
        ("Pode [1][2].", 5, [1, 2], 0),
        ("Pode [01].", 5, [1], 0),
        ("Pode [1] e [7].", 5, [1], 1),
        ("Pode [1, 3][2].", 2, [1, 2], 1),
        ("Pode [3].", 1, [], 1),
        ("Pode [1].", 0, [], 1),
    ],
)
def test_reconhece_os_formatos_e_valida_cada_numero(texto, n_docs, numeros, invalidas):
    assert analisar_resposta(texto, _docs(n_docs)) == _analise(numeros, invalidas)


@pytest.mark.parametrize("n", [1, 2, 5, 10])
def test_limites_da_numeracao(n):
    docs = _docs(n)

    assert analisar_resposta("Pode [0].", docs) == _analise([], 1)
    assert analisar_resposta("Pode [1].", docs) == _analise([1])
    assert analisar_resposta(f"Pode [{n}].", docs) == _analise([n])
    assert analisar_resposta(f"Pode [{n + 1}].", docs) == _analise([], 1)


def test_repetidas_uma_vez_na_ordem_da_primeira_aparicao():
    assert analisar_resposta("A [4, 2]. B [2]. C [1][4].", _docs(5)) == _analise([4, 2, 1])


def test_cada_ocorrencia_invalida_conta():
    assert analisar_resposta("A [7, 7]. B [2]. C [0][7].", _docs(5)) == _analise([2], 4)


def test_deduplica_por_posicao_e_nao_por_documento():
    doc = _docs(1)[0]

    citacoes = analisar_resposta("Pode [1][2].", [doc, doc]).citacoes

    assert citacoes == [Citacao(1, "id-1", "101", 2011), Citacao(2, "id-1", "101", 2011)]


def test_acordao_ausente_fica_none():
    doc = Documento("id-1", None, None, None, None, "enunciado", None)

    assert analisar_resposta("Pode [1].", [doc]).citacoes == [Citacao(1, "id-1", None, None)]


def test_numero_enorme_e_invalido_sem_perder_o_vizinho():
    assert analisar_resposta(f"Pode [1, {'9' * 5000}].", _docs(5)) == _analise([1], 1)


def test_digito_fora_do_ascii_nao_e_citacao():
    assert analisar_resposta("Pode [\uff11] e [\u0662].", _docs(5)) == _analise([])


@pytest.mark.parametrize(
    "texto",
    [
        RECUSA,
        RECUSA.upper(),
        RECUSA.lower(),
        f" \n{RECUSA}\t\n",
        RECUSA.replace(" ", " \n "),
    ],
)
def test_frase_inteira_e_recusa(texto):
    assert analisar_resposta(texto, _docs(5)) == RECUSADA


@pytest.mark.parametrize(
    ("texto", "numeros", "invalidas"),
    [
        (f"{RECUSA} [1]", [1], 0),
        (f"{RECUSA} [7]", [], 1),
        (f"{RECUSA} Porém, o procedimento é permitido [1]", [1], 0),
        (f"{RECUSA} Porém, o procedimento é permitido.", [], 0),
        (f"Resposta: {RECUSA}", [], 0),
        (RECUSA.removesuffix("."), [], 0),
        (RECUSA.replace(" ", ""), [], 0),
    ],
)
def test_frase_alterada_segue_a_analise_normal(texto, numeros, invalidas):
    assert analisar_resposta(texto, _docs(5)) == _analise(numeros, invalidas)


@pytest.mark.parametrize("texto", ["", " \n", "O procedimento é permitido.", "Pode [] [a] 1 (1)."])
def test_sem_citacao_e_sem_recusa(texto):
    assert analisar_resposta(texto, _docs(5)) == _analise([])
