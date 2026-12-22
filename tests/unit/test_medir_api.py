import functools
import json

import httpx
import pandas as pd
import pytest

from projeto_b import avaliacao, config, medir_api
from projeto_b.__main__ import main

SEGREDO = "consulta sigilosa"
CONSULTAS = [f"{SEGREDO} {i} & ação" for i in range(1, 151)]
CSV = config.DATA_DIR / "resultados" / "latencia_api.csv"
CABECALHO = "modo,modelo,n,p50_ms,p95_ms\n"
ANTERIOR = CABECALHO + "densa,bge-m3,150,1.10,2.20\ndensa,e5-base,150,3.30,4.40\n"


def _gravar_consultas(textos):
    raw = config.DATA_DIR / "raw"
    raw.mkdir(parents=True, exist_ok=True)
    linhas = [(str(i), "LLM", texto) for i, texto in enumerate(textos, 1)]
    pd.DataFrame(linhas, columns=["ID", "SOURCE", "TEXT"]).to_csv(raw / "query.csv", index=False)


@pytest.fixture(autouse=True)
def _arquivos(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)  # o comando não usa banco
    _gravar_consultas([f"  {CONSULTAS[0]} ", *CONSULTAS[1:]])
    CSV.parent.mkdir(parents=True)
    CSV.write_text(ANTERIOR, encoding="utf-8", newline="\n")


def _corpo(requisicao):
    p = requisicao.url.params
    resultado = {
        "documento_id": "7",
        "numacordao": None,
        "anoacordao": 2020,
        "area": "Licitação",
        "tema": None,
        "subtema": None,
        "enunciado": "texto",
        "score": 1,
    }
    return {
        "consulta": p["q"],
        "modo": p["modo"],
        "modelo": p["modelo"],
        "k": int(p["k"]),
        "latencia_ms": 0.5,
        "resultados": [{"posicao": i, **resultado} for i in (1, 2)],
    }


class _Api:
    """API falsa que adianta o relógio: metade do atraso antes da resposta e metade no corpo."""

    def __init__(self):
        self.agora = 0.0
        self.requisicoes = []
        self.atraso_ms = lambda n: 1
        self.falhas = {}  # número da requisição (de 1 a 160) → função que responde no lugar

    def responder(self, requisicao):
        self.requisicoes.append(requisicao)
        n = len(self.requisicoes)
        if n in self.falhas:
            return self.falhas[n](requisicao)
        metade = self.atraso_ms(n) / 2000
        self.agora += metade

        def corpo():
            self.agora += metade
            yield json.dumps(_corpo(requisicao)).encode()

        return httpx.Response(200, content=corpo())


@pytest.fixture
def api(monkeypatch):
    falsa = _Api()
    transporte = httpx.MockTransport(falsa.responder)
    monkeypatch.setattr(httpx, "Client", functools.partial(httpx.Client, transport=transporte))
    monkeypatch.setattr(medir_api, "perf_counter", lambda: falsa.agora)
    return falsa


@pytest.mark.parametrize(
    ("modelo", "linhas"),
    [
        ("bge-m3", "densa,bge-m3,150,75.50,142.55\ndensa,e5-base,150,3.30,4.40\n"),
        ("e5-base", "densa,bge-m3,150,1.10,2.20\ndensa,e5-base,150,75.50,142.55\n"),
    ],
)
def test_descarta_o_aquecimento_e_mede_as_150_consultas(modelo, linhas, api, capsys):
    api.atraso_ms = lambda n: 90_000 if n <= 10 else n - 10

    assert main(["medir-api", "--url", "http://api.test:9000", "--modelo", modelo]) == 0

    assert [dict(r.url.params) for r in api.requisicoes] == [
        {"q": q, "modo": "densa", "modelo": modelo, "k": "10"} for q in CONSULTAS[:10] + CONSULTAS
    ]
    assert {(r.method, str(r.url.copy_with(query=None))) for r in api.requisicoes} == {
        ("GET", "http://api.test:9000/buscar")
    }
    assert CSV.read_bytes() == (CABECALHO + linhas).encode()
    assert [p.name for p in CSV.parent.iterdir()] == [CSV.name]
    saida = capsys.readouterr()
    assert "p50 75.50 ms, p95 142.55 ms" in saida.out
    assert saida.err == ""


def test_padroes_e_primeira_medicao_sem_csv(api):
    CSV.unlink()
    assert main(["medir-api"]) == 0
    assert api.requisicoes[0].url.copy_with(query=None) == "http://localhost:8000/buscar"
    assert CSV.read_bytes() == (CABECALHO + "densa,bge-m3,150,1.00,1.00\n").encode()


def test_segunda_configuracao_entra_em_ordem_estavel(api):
    CSV.write_text(CABECALHO + "densa,e5-base,150,3.30,4.40\n", encoding="utf-8")
    assert main(["medir-api"]) == 0
    assert [linha.split(",")[1] for linha in CSV.read_text().splitlines()[1:]] == [
        "bge-m3",
        "e5-base",
    ]


def test_modelo_remoto_nao_e_aceito(api):
    with pytest.raises(SystemExit) as saida:
        main(["medir-api", "--modelo", "jina"])
    assert saida.value.code == 2
    assert api.requisicoes == []


def _falhou(capsys):
    assert main(["medir-api"]) == 1
    saida = capsys.readouterr()
    assert saida.out == ""
    assert SEGREDO not in saida.err
    assert CSV.read_bytes() == ANTERIOR.encode()
    return saida.err


def _status_503(requisicao):
    return httpx.Response(503, json={"detail": requisicao.url.params["q"]})


def _timeout(requisicao):
    raise httpx.ReadTimeout(f"tempo esgotado em {requisicao.url}", request=requisicao)


def _texto(requisicao):
    return httpx.Response(200, text=requisicao.url.params["q"])


def _com(**campos):
    return lambda requisicao: httpx.Response(200, json=_corpo(requisicao) | campos)


def _sem_score(requisicao):
    corpo = _corpo(requisicao)
    del corpo["resultados"][1]["score"]
    return httpx.Response(200, json=corpo)


def _com_resultados(posicoes):
    def responder(requisicao):
        corpo = _corpo(requisicao)
        modelo = corpo["resultados"][0]
        corpo["resultados"] = [modelo | {"posicao": p} for p in posicoes]
        return httpx.Response(200, json=corpo)

    return responder


@pytest.mark.parametrize(
    ("falha", "motivo"),
    [
        (_status_503, "HTTP 503"),
        (_timeout, "ReadTimeout"),
        (_texto, "corpo fora do formato esperado"),
        (_sem_score, "corpo fora do formato esperado"),
        (_com(k="10"), "corpo fora do formato esperado"),
        (_com(consulta=f"{SEGREDO} trocada"), "resposta de outro pedido (q)"),
        (_com(modo="hibrida"), "resposta de outro pedido (modo)"),
        (_com(modelo="e5-base"), "resposta de outro pedido (modelo)"),
        (_com(k=5), "resposta de outro pedido (k)"),
        (_com_resultados([]), "0 resultados, esperados de 1 a 10"),
        (_com_resultados(range(1, 12)), "11 resultados, esperados de 1 a 10"),
        (_com_resultados([1, 3]), "posições fora de sequência"),
    ],
)
@pytest.mark.parametrize(
    ("numero", "onde"),
    [(3, "requisição 3 de 10 (aquecimento)"), (85, "requisição 75 de 150 (medição)")],
)
def test_resposta_invalida_encerra_sem_publicar(numero, onde, falha, motivo, api, capsys):
    api.falhas = {numero: falha}
    assert _falhou(capsys) == f"bge-m3: {onde}: {motivo}\n"
    assert len(api.requisicoes) == numero


@pytest.mark.parametrize("textos", [CONSULTAS[:-1], [*CONSULTAS[:-1], "  "], [*CONSULTAS, "x"]])
def test_exige_150_consultas(textos, api, capsys):
    _gravar_consultas(textos)
    assert "não 150" in _falhou(capsys)
    assert api.requisicoes == []


def test_consultas_ausentes(api, capsys):
    (config.DATA_DIR / "raw" / "query.csv").unlink()
    assert "rode ingerir antes" in _falhou(capsys)


def test_url_invalida(api, capsys):
    assert main(["medir-api", "--url", "http://localhost:porta"]) == 1
    assert "--url inválida" in capsys.readouterr().err
    assert api.requisicoes == []


def test_percentis_com_interpolacao_linear():
    resumo = avaliacao.latencia(range(1, 101))
    assert resumo == {"n": 100, "p50_ms": pytest.approx(50.5), "p95_ms": pytest.approx(95.05)}


@pytest.mark.parametrize(
    ("atraso", "veredito"), [(499.99, "(RNF02) atingida"), (500, "(RNF02) não atingida")]
)
def test_meta_de_p95(atraso, veredito, api, capsys):
    api.atraso_ms = lambda n: atraso
    assert main(["medir-api"]) == 0  # a meta que falha também é publicada
    assert veredito in capsys.readouterr().out
    assert f",{atraso:.2f}\n" in CSV.read_text(encoding="utf-8")
