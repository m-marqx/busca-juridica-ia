import functools
import sys
import threading
from types import SimpleNamespace

import numpy as np
import pytest

from projeto_b import rerank
from projeto_b.rerank import RerankIndisponivel, reordenar

PADRAO = "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1"
REVISAO = "1427fd652930e4ba29e8149678df786c240d8825"


def _doc(id_: str, enunciado: str | None = None, excerto: str | None = None) -> SimpleNamespace:
    return SimpleNamespace(id=id_, enunciado=enunciado or f"enunciado {id_}", excerto=excerto)


class CrossEncoderFalso:
    """Score conhecido por enunciado (0 nos demais), em float32 como o predict real."""

    def __init__(self, scores: dict[str, float] | None = None):
        self.scores = scores or {}
        self.chamadas = []

    def predict(self, pares):
        self.chamadas.append(pares)
        return np.array(
            [self.scores.get(texto.split("\n\n")[0], 0.0) for _, texto in pares], dtype=np.float32
        )


@pytest.fixture
def usar(monkeypatch):
    def usar(scores=None):
        falso = CrossEncoderFalso(scores)
        monkeypatch.setattr(rerank, "_modelo", lambda: falso)
        return falso

    return usar


@pytest.fixture
def construtor(monkeypatch):
    """Função que troca o CrossEncoder da biblioteca, com o cache do modelo vazio."""
    monkeypatch.delenv("RERANK_MODEL", raising=False)
    monkeypatch.setattr(rerank, "_modelo", functools.cache(rerank._modelo.__wrapped__))

    def trocar(cross_encoder):
        falso = SimpleNamespace(CrossEncoder=cross_encoder)
        monkeypatch.setitem(sys.modules, "sentence_transformers", falso)

    return trocar


@pytest.mark.parametrize(("total", "pontuados"), [(49, 49), (50, 50), (51, 50)])
def test_pontua_no_maximo_os_50_primeiros(usar, total, pontuados):
    docs = [_doc(f"d{i:02}") for i in range(1, total + 1)]
    falso = usar({"enunciado d51": 9.0})  # venceria, se participasse

    resultado = reordenar("consulta", docs, k=100)

    ids = [f"d{i:02}" for i in range(1, pontuados + 1)]
    assert falso.chamadas == [[("consulta", f"enunciado {id_}") for id_ in ids]]
    assert resultado == [(id_, 0.0) for id_ in ids]


def test_corte_em_k_vem_depois_da_pontuacao(usar):
    usar({"enunciado d50": 0.5, "enunciado d51": 9.0})

    assert reordenar("consulta", [_doc(f"d{i:02}") for i in range(1, 52)], k=1) == [("d50", 0.5)]


def test_empate_usa_id_crescente_tambem_no_corte(usar):
    usar({"enunciado c": 0.5, "enunciado a": 0.5, "enunciado b": 0.5, "enunciado d": 2.0})

    resultado = reordenar("consulta", [_doc(id_) for id_ in "zcbad"], k=3)

    assert resultado == [("d", 2.0), ("a", 0.5), ("b", 0.5)]


def test_lista_com_7_reordena_os_7_com_scores_float(usar):
    usar({f"enunciado {id_}": i - 3.5 for i, id_ in enumerate("abcdefg")})

    resultado = reordenar("consulta", [_doc(id_) for id_ in "abcdefg"], k=10)

    assert resultado == [
        ("g", 2.5), ("f", 1.5), ("e", 0.5), ("d", -0.5), ("c", -1.5), ("b", -2.5), ("a", -3.5)
    ]  # fmt: skip
    assert {type(score) for _, score in resultado} == {float}


def test_lista_vazia_nao_carrega_o_modelo(monkeypatch):
    def proibido():
        raise AssertionError("o modelo não deveria ser carregado")

    monkeypatch.setattr(rerank, "_modelo", proibido)

    assert reordenar("consulta", [], k=10) == []


@pytest.mark.parametrize(("total", "mantidas"), [(299, 299), (300, 300), (301, 300)])
def test_par_tem_o_enunciado_completo_e_ate_300_palavras_do_excerto(usar, total, mantidas):
    falso = usar()
    enunciado = " ".join(f"e{i}" for i in range(1, 402))
    palavras = [f"p{i}" for i in range(1, total + 1)]

    reordenar("pode dispensar?", [_doc("a", enunciado, " ".join(palavras))], k=1)

    texto = f"{enunciado}\n\n{' '.join(palavras[:mantidas])}"
    assert falso.chamadas == [[("pode dispensar?", texto)]]


@pytest.mark.parametrize("excerto", [None, "", "  \n"])
def test_sem_excerto_o_texto_e_so_o_enunciado(usar, excerto):
    falso = usar()

    reordenar("consulta", [_doc("a", excerto=excerto)], k=1)

    assert falso.chamadas == [[("consulta", "enunciado a")]]


@pytest.mark.parametrize(
    ("variavel", "nome", "revisao"),
    [
        (None, PADRAO, REVISAO),
        ("", PADRAO, REVISAO),
        (PADRAO, PADRAO, REVISAO),
        ("org-ficticia/outro-modelo", "org-ficticia/outro-modelo", None),
    ],
)
def test_modelo_carregado_na_cpu_com_a_revisao_so_no_padrao(
    construtor, monkeypatch, variavel, nome, revisao
):
    pedidos = []

    def cross_encoder(modelo, **kwargs):
        pedidos.append((modelo, kwargs))
        return CrossEncoderFalso()

    construtor(cross_encoder)
    if variavel is not None:
        monkeypatch.setenv("RERANK_MODEL", variavel)

    for _ in range(2):  # a segunda usa o modelo em memória
        reordenar("consulta", [_doc("a")], k=1)

    assert pedidos == [(nome, {"revision": revisao, "device": "cpu"})]


# O CrossEncoder real levanta OSError sem rede e com nome inválido, e subclasses dela
# (RepositoryNotFoundError, FileNotFoundError) quando o repositório ou o caminho não existe. Com
# uma revisão inexistente ou uma pasta sem a configuração do modelo, levanta ValueError.
@pytest.mark.parametrize(
    "erro",
    [OSError("sem rede"), FileNotFoundError("sem repositório"), ValueError("sem model_type")],
)
def test_falha_ao_carregar_vira_rerank_indisponivel_e_a_proxima_tenta_de_novo(construtor, erro):
    respostas = [erro, CrossEncoderFalso()]

    def cross_encoder(modelo, **kwargs):
        resposta = respostas.pop(0)
        if isinstance(resposta, Exception):
            raise resposta
        return resposta

    construtor(cross_encoder)

    with pytest.raises(RerankIndisponivel) as falha:
        reordenar("consulta", [_doc("a")], k=1)
    assert str(falha.value) == f"não foi possível carregar '{PADRAO}': {erro}"

    assert reordenar("consulta", [_doc("a")], k=1) == [("a", 0.0)]


def test_erro_de_programacao_na_carga_nao_vira_indisponivel(construtor):
    def cross_encoder(modelo, **kwargs):
        raise TypeError("argumento desconhecido")

    construtor(cross_encoder)

    with pytest.raises(TypeError, match="argumento desconhecido"):
        reordenar("consulta", [_doc("a")], k=1)


def test_chamadas_simultaneas_carregam_uma_vez_e_pontuam_uma_de_cada_vez(construtor):
    cargas, em_curso, sobrepostas, segunda = [], [], [], threading.Event()

    class Lento(CrossEncoderFalso):
        def predict(self, pares):
            em_curso.append(pares)
            if len(em_curso) > 1:
                sobrepostas.append(pares)
                segunda.set()
            segunda.wait(0.3)  # dá tempo de a outra thread entrar também, se puder
            em_curso.remove(pares)
            return super().predict(pares)

    falso = Lento()

    def cross_encoder(modelo, **kwargs):
        cargas.append(modelo)
        if len(cargas) > 1:
            segunda.set()
        segunda.wait(0.3)
        return falso

    construtor(cross_encoder)
    threads = [
        threading.Thread(target=reordenar, args=(consulta, [_doc("a")], 1))
        for consulta in ("um", "dois")
    ]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert cargas == [PADRAO]
    assert sobrepostas == []
    assert sorted(falso.chamadas) == [[("dois", "enunciado a")], [("um", "enunciado a")]]
