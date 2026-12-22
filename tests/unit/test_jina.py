import json
import logging
import random
import traceback

import httpx
import numpy as np
import pytest

from projeto_b import jina
from projeto_b.fatiamento import Trecho
from projeto_b.jina import ErroJina, codificar, estimar

CHAVE = "jina_chave_falsa_123"
MODELO = "jina-modelo-de-teste"


@pytest.fixture(autouse=True)
def esperas(monkeypatch) -> list[float]:
    """Chave falsa (a real pode estar no ambiente), rede proibida e sleep que só registra."""
    monkeypatch.setenv("JINA_API_KEY", CHAVE)
    monkeypatch.setenv("JINA_MODEL", MODELO)
    _api(monkeypatch, [])
    registradas = []
    monkeypatch.setattr(jina.time, "sleep", registradas.append)
    return registradas


def _vetor(texto: str) -> list[float]:
    v = np.random.default_rng(list(texto.encode("utf-8"))).normal(size=1024)
    return (v / np.linalg.norm(v)).tolist()


def _ok(pedido: httpx.Request, tokens_por_texto: int = 3) -> httpx.Response:
    # Itens fora de ordem: só o campo index liga cada vetor ao seu texto.
    entrada = json.loads(pedido.content)["input"]
    itens = [{"index": i, "embedding": _vetor(t)} for i, t in enumerate(entrada)]
    uso = {"total_tokens": tokens_por_texto * len(entrada)}
    return httpx.Response(200, json={"data": itens[::-1], "usage": uso})


def _api(monkeypatch, respostas) -> list[httpx.Request]:
    """Responde com `respostas` em ordem (status, exceção ou função) e devolve os pedidos."""
    pedidos: list[httpx.Request] = []
    fila = iter(respostas)

    def responder(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(pedido)
        r = next(fila, None)
        assert r is not None, "requisição inesperada à API"
        if isinstance(r, Exception):
            raise r
        return httpx.Response(r, text=f"erro {r}") if isinstance(r, int) else r(pedido)

    cliente = httpx.Client(transport=httpx.MockTransport(responder))
    monkeypatch.setattr(jina, "_cliente", lambda: cliente)
    return pedidos


def _corpo(pedido: httpx.Request) -> dict:
    return json.loads(pedido.content)


def _trechos(n: int) -> list[Trecho]:
    return [Trecho(f"{i}:0", str(i), 0, f"Enunciado {i}.", 0) for i in range(n)]


@pytest.mark.parametrize("task", ["retrieval.passage", "retrieval.query"])
def test_requisicao_tem_endpoint_chave_timeout_e_corpo_da_spec(monkeypatch, task):
    pedidos = _api(monkeypatch, [_ok])

    codificar(["licitação", "dispensa"], task)

    (pedido,) = pedidos
    assert (pedido.method, str(pedido.url)) == ("POST", "https://api.jina.ai/v1/embeddings")
    assert pedido.headers["Authorization"] == f"Bearer {CHAVE}"
    assert set(pedido.extensions["timeout"].values()) == {60}
    assert _corpo(pedido) == {
        "model": MODELO,
        "input": ["licitação", "dispensa"],
        "task": task,
        "dimensions": 1024,
        "normalized": True,
        "truncate": True,
    }


def test_vetores_float32_na_ordem_da_entrada_em_lotes_de_64(monkeypatch):
    pedidos = _api(monkeypatch, [_ok] * 3)
    textos = [f"texto {i}" for i in range(130)]

    vetores, tokens = codificar(textos, "retrieval.passage")

    assert [len(_corpo(p)["input"]) for p in pedidos] == [64, 64, 2]
    assert vetores.dtype == np.float32
    np.testing.assert_array_equal(vetores, np.array([_vetor(t) for t in textos], np.float32))
    assert tokens == 3 * 130


def test_429_duas_vezes_e_depois_200_da_certo_com_tres_chamadas(monkeypatch, esperas):
    pedidos = _api(monkeypatch, [429, 429, _ok])

    vetores, tokens = codificar(["a"], "retrieval.passage")

    assert len(pedidos) == 3
    assert esperas == [1, 2]
    np.testing.assert_array_equal(vetores, np.array([_vetor("a")], np.float32))
    assert tokens == 3


@pytest.mark.parametrize(
    ("falha", "motivo"),
    [
        (429, "HTTP 429"),
        (500, "HTTP 500"),
        (503, "HTTP 503"),
        (httpx.ReadTimeout("demorou"), "ReadTimeout"),
        (httpx.ConnectError("recusou"), "ConnectError"),
    ],
    ids=["429", "500", "503", "timeout", "conexao"],
)
def test_falha_persistente_desiste_depois_de_cinco_novas_tentativas(
    monkeypatch, esperas, falha, motivo
):
    pedidos = _api(monkeypatch, [falha] * 6)

    with pytest.raises(ErroJina, match=motivo):
        codificar(["a"], "retrieval.passage")

    assert len(pedidos) == 6
    assert esperas == [1, 2, 4, 8, 16]


@pytest.mark.parametrize("status", [401, 403])
def test_chave_recusada_falha_sem_nova_tentativa(monkeypatch, esperas, status):
    pedidos = _api(monkeypatch, [status])

    with pytest.raises(ErroJina, match="chave Jina inválida"):
        codificar(["a"], "retrieval.passage")

    assert len(pedidos) == 1
    assert esperas == []


def test_outro_4xx_falha_sem_nova_tentativa_com_o_motivo_da_api(monkeypatch, esperas):
    pedidos = _api(monkeypatch, [lambda p: httpx.Response(422, text="campo normalized")])

    with pytest.raises(ErroJina, match="HTTP 422: campo normalized"):
        codificar(["a"], "retrieval.passage")

    assert len(pedidos) == 1
    assert esperas == []


@pytest.mark.parametrize("valor", [None, ""])
@pytest.mark.parametrize("variavel", ["JINA_API_KEY", "JINA_MODEL"])
def test_variavel_ausente_falha_antes_de_qualquer_requisicao(monkeypatch, variavel, valor):
    pedidos = _api(monkeypatch, [_ok])
    if valor is None:
        monkeypatch.delenv(variavel)
    else:
        monkeypatch.setenv(variavel, valor)

    with pytest.raises(RuntimeError, match=variavel):
        codificar(["a"], "retrieval.passage")

    assert pedidos == []


def _eco(status):
    return lambda p: httpx.Response(status, text=f"recebido: {p.headers['Authorization']}")


@pytest.mark.parametrize(
    "respostas",
    [
        [_eco(401)],
        [_eco(400)],
        [_eco(503)] * 6,
        [httpx.LocalProtocolError(f"Illegal header value b'Bearer {CHAVE}'")] * 6,
        [_eco(200)],
    ],
    ids=["401", "400", "503", "transporte", "200-malformado"],
)
def test_chave_nao_aparece_no_erro_nem_nos_logs(monkeypatch, caplog, capsys, respostas):
    caplog.set_level(logging.DEBUG)
    _api(monkeypatch, respostas)

    with pytest.raises(ErroJina) as info:
        codificar(["a"], "retrieval.passage")

    erro = info.value
    assert erro.__cause__ is None
    assert erro.__context__ is None
    saida = capsys.readouterr()
    partes = [str(erro), repr(erro), *traceback.format_exception(erro)]
    vazou = CHAVE in "".join([*partes, caplog.text, saida.out, saida.err])
    assert not vazou


@pytest.mark.parametrize("sufixo", ["\n", "é", " x"])
def test_chave_que_nao_cabe_no_cabecalho_e_recusada_sem_ser_citada(monkeypatch, sufixo):
    # Sem a checagem, h11 e o codec ascii citam o cabeçalho inteiro na exceção.
    monkeypatch.setenv("JINA_API_KEY", CHAVE + sufixo)
    pedidos = _api(monkeypatch, [_ok])

    with pytest.raises(RuntimeError, match="JINA_API_KEY") as info:
        codificar(["a"], "retrieval.passage")

    assert pedidos == []
    assert CHAVE not in "".join(traceback.format_exception(info.value))


def _dados(*itens, uso=None):
    data = [{"index": i, "embedding": v} for i, v in itens]
    return {"data": data, "usage": {"total_tokens": 6} if uso is None else uso}


A, B = _vetor("a"), _vetor("b")


@pytest.mark.parametrize(
    ("conteudo", "motivo"),
    [
        (_dados((0, A)), "1 vetores"),
        (_dados((0, A), (1, B), (2, B)), "3 vetores"),
        (_dados((0, A), (0, B)), "índices errados"),
        (_dados((0, A), (1, B[:3])), "malformada"),
        (_dados((0, A[:512]), (1, B[:512])), "dimensão 512, não 1024"),
        (_dados((0, A * 2), (1, B * 2)), "dimensão 2048, não 1024"),
        (_dados((0, A), (1, [1.02 * x for x in B])), "norma unitária"),
        (_dados((0, A), (1, [0.98 * x for x in B])), "norma unitária"),
        (_dados((0, A), (1, [1.011 * x for x in B])), "norma unitária"),
        (_dados((0, A), (1, [0.989 * x for x in B])), "norma unitária"),
        (_dados((0, A), (1, [None, *B[1:]])), "não finito"),
        (_dados((0, A), (1, B), uso={}), "malformada"),
        (_dados((0, A), (1, B), uso={"total_tokens": None}), "malformada"),
        ({"detail": "sem data"}, "malformada"),
        ([], "malformada"),
        (None, "malformada"),
    ],
    ids=[
        "vetor-a-menos",
        "vetor-a-mais",
        "indice-repetido",
        "dimensoes-diferentes",
        "dimensao-menor",
        "dimensao-padrao-do-v4",
        "norma-acima-de-1",
        "norma-abaixo-de-1",
        "norma-logo-acima-da-tolerancia",
        "norma-logo-abaixo-da-tolerancia",
        "componente-nulo",
        "sem-total-tokens",
        "total-tokens-nulo",
        "sem-data",
        "lista",
        "nao-json",
    ],
)
def test_200_com_resposta_errada_e_falha_definitiva(monkeypatch, esperas, conteudo, motivo):
    texto = "<html>" if conteudo is None else json.dumps(conteudo)
    pedidos = _api(monkeypatch, [lambda p: httpx.Response(200, text=texto)])

    with pytest.raises(ErroJina, match=motivo):
        codificar(["a", "b"], "retrieval.passage")

    assert len(pedidos) == 1
    assert esperas == []


# 0,998 é a norma medida no jina-embeddings-v4 em 1.024 dimensões.
@pytest.mark.parametrize("norma", [0.991, 0.998, 1.009])
def test_norma_dentro_da_tolerancia_e_aceita(monkeypatch, norma):
    quase = [norma * x for x in A]
    _api(monkeypatch, [lambda p: httpx.Response(200, json=_dados((0, quase)))])

    vetores, _ = codificar(["a"], "retrieval.passage")

    np.testing.assert_array_equal(vetores, np.array([quase], np.float32))


def test_codificar_lista_vazia_nao_faz_requisicao(monkeypatch):
    pedidos = _api(monkeypatch, [])

    vetores, tokens = codificar([], "retrieval.passage")

    assert (vetores.shape, vetores.dtype, tokens) == ((0, 1024), np.float32, 0)
    assert pedidos == []


def test_estimar_sorteia_200_trechos_com_semente_42_e_extrapola_os_tokens(monkeypatch):
    trechos = _trechos(1000)
    pedidos = _api(monkeypatch, [_ok] * 8)

    estimativa = estimar(trechos)

    enviados = [t for p in pedidos for t in _corpo(p)["input"]]
    assert len(enviados) == len(set(enviados)) == 200
    assert enviados == [t.texto for t in random.Random(42).sample(trechos, 200)]
    assert {_corpo(p)["task"] for p in pedidos} == {"retrieval.passage"}
    assert {_corpo(p)["dimensions"] for p in pedidos} == {1024}
    assert estimativa == 3000  # 600 tokens em 200 trechos, 1.000 no corpus

    assert estimar(trechos) == 3000
    assert [t for p in pedidos[4:] for t in _corpo(p)["input"]] == enviados


def test_estimar_arredonda_para_cima(monkeypatch):
    def um_token_por_lote(pedido):
        dados = _ok(pedido).json()
        return httpx.Response(200, json={**dados, "usage": {"total_tokens": 1}})

    _api(monkeypatch, [um_token_por_lote] * 4)

    assert estimar(_trechos(201)) == 5  # 4 * 201 / 200 = 4,02


def test_estimar_corpus_menor_que_a_amostra_conta_todos_uma_vez(monkeypatch):
    trechos = _trechos(5)
    pedidos = _api(monkeypatch, [_ok])

    assert estimar(trechos) == 15

    assert sorted(_corpo(pedidos[0])["input"]) == [t.texto for t in trechos]


def test_estimar_sem_trechos_e_zero_sem_requisicao(monkeypatch):
    pedidos = _api(monkeypatch, [])

    assert estimar([]) == 0
    assert pedidos == []
