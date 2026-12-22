import json
import logging
import threading
import time
import traceback
from types import SimpleNamespace

import httpx2
import pytest

from projeto_b import config, llm
from projeto_b.llm import Geracao, LLMIndisponivel, gerar, identidade_geracao, parametros_do_modelo

CHAVE = "chave-falsa-do-openrouter-123"
PRINCIPAL = "autor/principal:free"
RESERVA = "autor/reserva:free"
GLM = "z-ai/glm-5.3:free"
PADRAO = {"temperature": 0, "max_tokens": 600, "reasoning": {"enabled": False}}
PADRAO_GLM = {"temperature": 0, "max_tokens": 4000, "reasoning": {"effort": "low"}}
# O conftest troca llm._cliente em todo teste: guarda o de produção para exercitar a configuração.
CLIENTE_REAL = llm._cliente


class Relogio:
    """Relógio falso: só `sleep` e os testes avançam o tempo."""

    def __init__(self):
        self.agora = 1000.0
        self.esperas = []

    def monotonic(self):
        return self.agora

    def sleep(self, segundos):
        self.esperas.append(segundos)
        self.agora += segundos


@pytest.fixture(autouse=True)
def relogio(monkeypatch, tmp_path) -> Relogio:
    """Variáveis falsas (as reais podem estar no ambiente), cache isolado e tempo falso."""
    monkeypatch.setenv("OPENROUTER_API_KEY", CHAVE)
    monkeypatch.setenv("OPENROUTER_MODEL", PRINCIPAL)
    monkeypatch.setenv("OPENROUTER_MODEL_FALLBACK", RESERVA)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path)
    monkeypatch.setattr(llm, "_inicio_anterior", None)
    falso = Relogio()
    monkeypatch.setattr(llm, "time", falso)
    return falso


def _corpo(pedido: httpx2.Request) -> dict:
    return json.loads(pedido.content)


def _ok(texto="Resposta [1].", motivo="stop", uso=(11, 7)):
    corpo = {
        "id": "gen-1",
        "object": "chat.completion",
        "created": 1,
        "model": "nome-canonico-do-provedor",
        "choices": [
            {
                "index": 0,
                "finish_reason": motivo,
                "message": {"role": "assistant", "content": texto},
            }
        ],
    }
    if uso:
        corpo["usage"] = {"prompt_tokens": uso[0], "completion_tokens": uso[1], "total_tokens": 18}
    return corpo


def _api(monkeypatch, *respostas) -> list[httpx2.Request]:
    """Responde em ordem (status, corpo JSON do 200, exceção ou função) e devolve os pedidos."""
    pedidos: list[httpx2.Request] = []
    fila = iter(respostas)

    def responder(pedido: httpx2.Request) -> httpx2.Response:
        pedidos.append(pedido)
        r = next(fila, None)
        assert r is not None, "requisição inesperada à API"
        if isinstance(r, Exception):
            raise r
        if isinstance(r, int):
            erro = {"message": f"motivo {r}", "code": r}
            return httpx2.Response(r, json={"error": erro})
        return httpx2.Response(200, json=r) if isinstance(r, dict) else r(pedido)

    transporte = httpx2.Client(transport=httpx2.MockTransport(responder))
    # A configuração de produção com outro transporte: um retry do SDK apareceria nos pedidos.
    monkeypatch.setattr(
        llm, "_cliente", lambda: CLIENTE_REAL().with_options(http_client=transporte)
    )
    return pedidos


def _modelos(pedidos) -> list[str]:
    return [_corpo(p)["model"] for p in pedidos]


def _arquivos(pasta) -> list:
    return [p for p in pasta.rglob("*") if p.is_file()]


def _id(modelo=PRINCIPAL, sistema="regras", usuario="pergunta", parametros=PADRAO) -> str:
    return identidade_geracao(modelo, sistema, usuario, parametros)


# Requisição e resposta


def test_requisicao_tem_endpoint_chave_timeout_mensagens_e_parametros(monkeypatch):
    pedidos = _api(monkeypatch, _ok())

    geracao = gerar("regras", "pergunta")

    (pedido,) = pedidos
    assert (pedido.method, str(pedido.url)) == (
        "POST",
        "https://openrouter.ai/api/v1/chat/completions",
    )
    assert pedido.headers["Authorization"] == f"Bearer {CHAVE}"
    assert set(pedido.extensions["timeout"].values()) == {60}
    assert _corpo(pedido) == {
        "model": PRINCIPAL,
        "messages": [
            {"role": "system", "content": "regras"},
            {"role": "user", "content": "pergunta"},
        ],
        "temperature": 0,
        "max_tokens": 600,
        "reasoning": {"enabled": False},
    }
    assert geracao == Geracao("Resposta [1].", PRINCIPAL, 11, 7, False, _id())


@pytest.mark.parametrize("motivo", ["stop", "length"])
@pytest.mark.parametrize("conteudo", [None, ""])
def test_conteudo_vazio_e_resposta_valida_e_vai_para_o_cache(monkeypatch, motivo, conteudo):
    pedidos = _api(monkeypatch, _ok(conteudo, motivo))

    assert gerar("regras", "pergunta").texto == ""
    assert gerar("regras", "pergunta").do_cache is True
    assert len(pedidos) == 1


def test_sem_usage_conta_zero_tokens(monkeypatch):
    _api(monkeypatch, _ok(uso=None))

    geracao = gerar("regras", "pergunta")

    assert (geracao.tokens_entrada, geracao.tokens_saida) == (0, 0)


# Variáveis e modelos gratuitos (ACs 1 e 8)


@pytest.mark.parametrize("valor", [None, "", "  "])
@pytest.mark.parametrize("variavel", ["OPENROUTER_API_KEY", "OPENROUTER_MODEL"])
def test_variavel_ausente_e_nomeada_mesmo_com_a_resposta_no_cache(monkeypatch, variavel, valor):
    pedidos = _api(monkeypatch, _ok())
    gerar("regras", "pergunta")
    if valor is None:
        monkeypatch.delenv(variavel)
    else:
        monkeypatch.setenv(variavel, valor)

    with pytest.raises(LLMIndisponivel, match=f"{variavel} não definida") as info:
        gerar("regras", "pergunta")

    assert info.value.status is None
    assert len(pedidos) == 1


def test_modelo_explicito_nao_exige_as_variaveis_dos_modelos(monkeypatch):
    monkeypatch.delenv("OPENROUTER_MODEL")
    monkeypatch.delenv("OPENROUTER_MODEL_FALLBACK")
    pedidos = _api(monkeypatch, _ok())

    assert gerar("regras", "pergunta", modelo=RESERVA).modelo == RESERVA
    assert _modelos(pedidos) == [RESERVA]


INVALIDOS = [
    "autor/modelo",
    "autor/modelo:FREE",
    "autor/modelo:free2",
    "autor/modelo:free:online",
    "autor/modelo:online:free",
    "autor/mod elo:free",
    ":free",
    "autor/:free",
    "openrouter/free",
]


@pytest.mark.parametrize("slug", INVALIDOS)
def test_principal_invalido_falha_sem_consultar_cache_nem_api(monkeypatch, slug):
    pedidos = _api(monkeypatch)
    monkeypatch.setenv("OPENROUTER_MODEL", slug)
    monkeypatch.setattr(llm, "_ler_cache", lambda *a: pytest.fail("consultou o cache"))

    with pytest.raises(LLMIndisponivel, match="OPENROUTER_MODEL inválido.*:free") as info:
        gerar("regras", "pergunta")

    assert info.value.status is None
    assert pedidos == []


@pytest.mark.parametrize("slug", [*INVALIDOS, "", " "])
def test_alvo_explicito_invalido_falha_sem_consultar_cache_nem_api(monkeypatch, slug):
    pedidos = _api(monkeypatch)
    monkeypatch.setattr(llm, "_ler_cache", lambda *a: pytest.fail("consultou o cache"))

    with pytest.raises(LLMIndisponivel, match="modelo inválido.*:free") as info:
        gerar("regras", "pergunta", modelo=slug)

    assert info.value.status is None
    assert pedidos == []


def test_reserva_paga_falha_depois_do_429_sem_ser_chamada(monkeypatch):
    pedidos = _api(monkeypatch, 429)
    monkeypatch.setenv("OPENROUTER_MODEL_FALLBACK", "autor/pago")

    with pytest.raises(LLMIndisponivel, match="OPENROUTER_MODEL_FALLBACK inválido") as info:
        gerar("regras", "pergunta")

    assert info.value.status is None
    assert _modelos(pedidos) == [PRINCIPAL]


def test_reserva_paga_nao_atrapalha_o_principal_que_responde(monkeypatch):
    _api(monkeypatch, _ok())
    monkeypatch.setenv("OPENROUTER_MODEL_FALLBACK", "autor/pago")

    assert gerar("regras", "pergunta").modelo == PRINCIPAL


@pytest.mark.parametrize(
    ("papel", "variavel"),
    [("principal", "OPENROUTER_MODEL"), ("fallback", "OPENROUTER_MODEL_FALLBACK")],
)
def test_resolver_modelo_le_a_variavel_do_papel_sem_espacos_externos(monkeypatch, papel, variavel):
    monkeypatch.setenv(variavel, " autor/outro:free ")
    assert llm.resolver_modelo(papel) == "autor/outro:free"

    monkeypatch.setenv(variavel, "autor/pago")
    with pytest.raises(LLMIndisponivel, match=f"{variavel} inválido"):
        llm.resolver_modelo(papel)

    monkeypatch.delenv(variavel)
    with pytest.raises(LLMIndisponivel, match=f"{variavel} não definida"):
        llm.resolver_modelo(papel)


def test_espacos_externos_do_alvo_saem_da_requisicao(monkeypatch):
    pedidos = _api(monkeypatch, _ok())

    assert gerar("regras", "pergunta", modelo=f" {RESERVA}\n").modelo == RESERVA
    assert _modelos(pedidos) == [RESERVA]


# Cache e identidade (ACs 2 e 6)


def test_segunda_chamada_igual_vem_do_cache_com_o_mesmo_conteudo(monkeypatch):
    pedidos = _api(monkeypatch, _ok())

    primeira = gerar("regras", "pergunta")
    segunda = gerar("regras", "pergunta")

    assert primeira.do_cache is False
    assert segunda == Geracao("Resposta [1].", PRINCIPAL, 11, 7, True, primeira.geracao_id)
    assert len(pedidos) == 1


def test_arquivo_de_cache_tem_a_identidade_completa(monkeypatch, tmp_path):
    _api(monkeypatch, _ok("Licitação [1]."))

    geracao = gerar("regras", "pergunta")

    (arquivo,) = _arquivos(tmp_path)
    assert arquivo == tmp_path / "cache" / "llm" / f"{geracao.geracao_id}.json"
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    assert dados.pop("criado_em")
    assert dados == {
        "versao_formato": 1,
        "modelo": PRINCIPAL,
        "sistema": "regras",
        "usuario": "pergunta",
        "parametros": PADRAO,
        "texto": "Licitação [1].",
        "tokens_entrada": 11,
        "tokens_saida": 7,
    }


@pytest.mark.parametrize(
    "mudanca",
    [
        {"modelo": RESERVA},
        {"sistema": "outras regras"},
        {"usuario": "outra pergunta"},
        {"parametros": {"temperature": 0.5}},
        {"parametros": {"max_tokens": 601}},
        {"parametros": {"reasoning": {"effort": "low"}}},
        {"parametros": {"top_p": 0.9}},
    ],
    ids=["modelo", "sistema", "usuario", "temperature", "max_tokens", "reasoning", "opcao-nova"],
)
def test_mudar_um_campo_muda_a_identidade_e_chama_a_api(monkeypatch, mudanca):
    pedidos = _api(monkeypatch, _ok("antiga"), _ok("nova"))
    base = {"sistema": "regras", "usuario": "pergunta", "modelo": PRINCIPAL}
    antiga = gerar(**base)

    nova = gerar(**{**base, **mudanca})

    assert nova.geracao_id != antiga.geracao_id
    assert (nova.texto, nova.do_cache) == ("nova", False)
    enviado = _corpo(pedidos[1])
    assert {k: enviado[k] for k in mudanca.get("parametros", {})} == mudanca.get("parametros", {})


def test_mudar_a_versao_do_formato_muda_a_identidade(monkeypatch):
    antes = _id()
    monkeypatch.setattr(llm, "VERSAO_FORMATO", 2)
    assert _id() != antes


def test_ordem_das_chaves_dos_parametros_nao_muda_a_identidade():
    assert _id(parametros=dict(reversed(PADRAO.items()))) == _id()


CAMPOS = ["versao_formato", "modelo", "sistema", "usuario", "parametros", "texto"]


@pytest.mark.parametrize("valor", ["ausente", "outro"])
@pytest.mark.parametrize("campo", [*CAMPOS, "tokens_entrada", "tokens_saida"])
def test_cache_com_metadado_ausente_ou_diferente_e_ignorado(monkeypatch, tmp_path, campo, valor):
    _api(monkeypatch, _ok("antiga"), _ok("nova"))
    gerar("regras", "pergunta")
    (arquivo,) = _arquivos(tmp_path)
    dados = json.loads(arquivo.read_text(encoding="utf-8"))
    if valor == "ausente":
        del dados[campo]
    else:
        dados[campo] = 5 if campo == "texto" else "outro"
    arquivo.write_text(json.dumps(dados), encoding="utf-8")

    geracao = gerar("regras", "pergunta")

    assert (geracao.texto, geracao.do_cache) == ("nova", False)
    assert gerar("regras", "pergunta").do_cache is True  # o arquivo ruim foi substituído


@pytest.mark.parametrize("conteudo", [b"", b'{"texto": "cort', b"[]", b"\xff\xfe"])
def test_cache_ilegivel_e_ignorado(monkeypatch, tmp_path, conteudo):
    _api(monkeypatch, _ok("antiga"), _ok("nova"))
    gerar("regras", "pergunta")
    (arquivo,) = _arquivos(tmp_path)
    arquivo.write_bytes(conteudo)

    assert gerar("regras", "pergunta").texto == "nova"


def test_falha_na_troca_do_arquivo_preserva_o_anterior_sem_deixar_sobra(monkeypatch, tmp_path):
    _api(monkeypatch, _ok("antiga"), _ok("nova"))
    gerar("regras", "pergunta")
    (arquivo,) = _arquivos(tmp_path)
    arquivo.write_text("{}", encoding="utf-8")
    trocas = []

    def falhar(origem, destino):
        trocas.append((json.loads(origem.read_text(encoding="utf-8"))["texto"], destino))
        raise OSError("disco cheio")

    monkeypatch.setattr(llm.os, "replace", falhar)
    with pytest.raises(OSError, match="disco cheio"):
        gerar("regras", "pergunta")

    assert trocas == [("nova", arquivo)]  # o conteúdo já estava completo antes da troca
    assert _arquivos(tmp_path) == [arquivo]
    assert arquivo.read_text(encoding="utf-8") == "{}"


def test_resposta_da_reserva_fica_so_na_identidade_da_reserva(monkeypatch, tmp_path):
    pedidos = _api(monkeypatch, 429, _ok("da reserva"), 429, 429)

    geracao = gerar("regras", "pergunta")

    assert geracao == Geracao("da reserva", RESERVA, 11, 7, False, _id(RESERVA))
    (arquivo,) = _arquivos(tmp_path)
    assert arquivo.stem == _id(RESERVA)
    assert json.loads(arquivo.read_text(encoding="utf-8"))["modelo"] == RESERVA

    with pytest.raises(LLMIndisponivel) as info:
        gerar("regras", "pergunta", permitir_fallback=False)
    assert info.value.status == 429
    # Com fallback, o principal é tentado de novo antes de a reserva responder pelo cache.
    assert gerar("regras", "pergunta") == Geracao("da reserva", RESERVA, 11, 7, True, _id(RESERVA))
    assert _modelos(pedidos) == [PRINCIPAL, RESERVA, PRINCIPAL, PRINCIPAL]


# Parâmetros por modelo (AC 9)


@pytest.mark.parametrize(("modelo", "esperado"), [(PRINCIPAL, PADRAO), (GLM, PADRAO_GLM)])
def test_parametros_padrao_e_explicitos_por_modelo(modelo, esperado):
    resolvidos = parametros_do_modelo(modelo)
    assert resolvidos == esperado
    assert parametros_do_modelo(modelo, resolvidos) == esperado
    assert parametros_do_modelo(modelo, {"max_tokens": 9}) == {**esperado, "max_tokens": 9}

    resolvidos["reasoning"]["enabled"] = "alterado por quem chamou"
    assert parametros_do_modelo(modelo) == esperado


@pytest.mark.parametrize("explicitos", [None, {"max_tokens": 50}])
def test_reserva_usa_os_proprios_parametros(monkeypatch, explicitos):
    monkeypatch.setenv("OPENROUTER_MODEL_FALLBACK", GLM)
    pedidos = _api(monkeypatch, 429, _ok())

    geracao = gerar("regras", "pergunta", parametros=explicitos)

    enviados = [{k: _corpo(p)[k] for k in PADRAO} for p in pedidos]
    esperados = [{**PADRAO, **(explicitos or {})}, {**PADRAO_GLM, **(explicitos or {})}]
    assert enviados == esperados
    assert geracao.geracao_id == _id(GLM, parametros=esperados[1])


# Falhas e fallback (ACs 3, 4 e 10)

PASSAGEIRAS = {
    "429": (429, 429),
    "500": (500, 500),
    "503": (503, 503),
    "timeout": (httpx2.ReadTimeout("demorou"), None),
    "conexao": (httpx2.ConnectError("recusou"), None),
    "corpo-429": ({"error": {"code": 429, "message": "cota"}}, 429),
    "corpo-502": ({"error": {"code": 502, "message": "fora"}}, 502),
    "corpo-sem-codigo": ({"error": {"message": "fora"}}, None),
    "corpo-codigo-texto": ({"error": {"code": "invalid", "message": "fora"}}, None),
    "corpo-codigo-booleano": ({"error": {"code": True, "message": "fora"}}, None),
    "erro-com-choices": ({**_ok(), "error": {"code": 503, "message": "fora"}}, 503),
    "sem-choices": ({"id": "gen-1"}, None),
    "choices-vazio": ({**_ok(), "choices": []}, None),
    "choice-sem-mensagem": ({**_ok(), "choices": [{"index": 0}]}, None),
    "finish-error": (_ok("parcial", "error"), None),
    "finish-error-com-codigo": (
        {**_ok(), "choices": [{**_ok("parcial", "error")["choices"][0], "error": {"code": 502}}]},
        502,
    ),
    "nao-json": (lambda p: httpx2.Response(200, text="<html>"), None),
    "json-cortado": (
        lambda p: httpx2.Response(
            200, text='{"choices": [', headers={"content-type": "application/json"}
        ),
        None,
    ),
}
passageiras = pytest.mark.parametrize(
    ("falha", "status"), PASSAGEIRAS.values(), ids=PASSAGEIRAS.keys()
)


@passageiras
def test_falha_passageira_do_principal_passa_para_a_reserva(monkeypatch, tmp_path, falha, status):
    pedidos = _api(monkeypatch, falha, _ok("da reserva"))

    geracao = gerar("regras", "pergunta")

    assert (geracao.texto, geracao.modelo) == ("da reserva", RESERVA)
    assert _modelos(pedidos) == [PRINCIPAL, RESERVA]
    assert [a.stem for a in _arquivos(tmp_path)] == [_id(RESERVA)]


@passageiras
def test_sem_permissao_de_fallback_a_falha_do_principal_e_propagada(
    monkeypatch, tmp_path, falha, status
):
    pedidos = _api(monkeypatch, falha)

    with pytest.raises(LLMIndisponivel, match=PRINCIPAL) as info:
        gerar("regras", "pergunta", permitir_fallback=False)

    assert info.value.status == status
    assert _modelos(pedidos) == [PRINCIPAL]
    assert _arquivos(tmp_path) == []


@pytest.mark.parametrize(
    ("falha", "motivo"),
    [("timeout", "tempo esgotado"), ("conexao", "conexão perdida"), ("json-cortado", "ilegível")],
)
def test_falha_sem_status_diz_o_motivo_e_o_que_fazer(monkeypatch, falha, motivo):
    _api(monkeypatch, PASSAGEIRAS[falha][0])

    with pytest.raises(LLMIndisponivel, match=f"{motivo}.*tente de novo"):
        gerar("regras", "pergunta", permitir_fallback=False)


@pytest.mark.parametrize("reserva", [None, "", " ", PRINCIPAL])
def test_sem_outra_reserva_definida_a_falha_do_principal_e_propagada(monkeypatch, reserva):
    if reserva is None:
        monkeypatch.delenv("OPENROUTER_MODEL_FALLBACK")
    else:
        monkeypatch.setenv("OPENROUTER_MODEL_FALLBACK", reserva)
    pedidos = _api(monkeypatch, 429)

    with pytest.raises(LLMIndisponivel, match="motivo 429") as info:
        gerar("regras", "pergunta")

    assert info.value.status == 429
    assert _modelos(pedidos) == [PRINCIPAL]


@pytest.mark.parametrize("no_corpo", [False, True])
@pytest.mark.parametrize("status", [400, 401, 404, 408, 428, 430, 499])
def test_outro_status_falha_sem_fallback(monkeypatch, tmp_path, status, no_corpo):
    falha = {"error": {"code": status, "message": f"motivo {status}"}} if no_corpo else status
    pedidos = _api(monkeypatch, falha)

    with pytest.raises(LLMIndisponivel, match=f"motivo {status}") as info:
        gerar("regras", "pergunta")

    assert info.value.status == status
    assert _modelos(pedidos) == [PRINCIPAL]
    assert _arquivos(tmp_path) == []


@pytest.mark.parametrize(
    ("segunda", "status"), [(503, 503), (401, 401), (httpx2.ReadTimeout("demorou"), None)]
)
def test_falha_dupla_tem_o_status_da_ultima_tentativa(monkeypatch, segunda, status):
    pedidos = _api(monkeypatch, 429, segunda)

    with pytest.raises(LLMIndisponivel, match=RESERVA) as info:
        gerar("regras", "pergunta")

    assert info.value.status == status
    assert _modelos(pedidos) == [PRINCIPAL, RESERVA]


def test_alvo_explicito_tambem_passa_para_a_reserva(monkeypatch):
    pedidos = _api(monkeypatch, 503, _ok())

    assert gerar("regras", "pergunta", modelo="autor/alvo:free").modelo == RESERVA
    assert _modelos(pedidos) == ["autor/alvo:free", RESERVA]


# Sigilo da chave (AC 5)


def _eco(status):
    def responder(pedido):
        eco = f"recebido: {pedido.headers['Authorization']}"
        return httpx2.Response(status, json={"error": {"message": eco, "code": status}})

    return responder


@pytest.mark.parametrize(
    "falha",
    [
        _eco(401),
        _eco(503),
        {"error": {"code": 502, "message": f"recebido: Bearer {CHAVE}"}},
        {"error": {"code": 502, "message": "x" * 290 + CHAVE}},  # cortar antes deixaria um pedaço
        httpx2.LocalProtocolError(f"Illegal header value b'Bearer {CHAVE}'"),
        lambda p: httpx2.Response(200, text=f"<html>{CHAVE}"),
    ],
    ids=["401", "503", "corpo", "corpo-longo", "transporte", "nao-json"],
)
def test_chave_nao_aparece_no_erro_nem_nos_logs(monkeypatch, caplog, capsys, falha):
    caplog.set_level(logging.DEBUG)
    _api(monkeypatch, falha)

    with pytest.raises(LLMIndisponivel) as info:
        gerar("regras", "pergunta", permitir_fallback=False)

    erro = info.value
    assert erro.__cause__ is None
    assert erro.__context__ is None
    saida = capsys.readouterr()
    partes = [str(erro), repr(erro), *traceback.format_exception(erro)]
    vazou = CHAVE[:8] in "".join([*partes, caplog.text, saida.out, saida.err])
    assert not vazou


def test_chave_nao_aparece_no_cache_na_resposta_nem_nos_logs(monkeypatch, tmp_path, caplog):
    caplog.set_level(logging.DEBUG)
    _api(monkeypatch, _ok(f"eco {CHAVE}"))

    assert gerar("regras", "pergunta").texto == "eco ***"

    (arquivo,) = _arquivos(tmp_path)
    vazou = CHAVE in arquivo.read_text(encoding="utf-8") + caplog.text
    assert not vazou


@pytest.mark.parametrize("sufixo", ["\nx", "é", " x"])
def test_chave_que_nao_cabe_no_cabecalho_e_recusada_sem_ser_citada(monkeypatch, sufixo):
    monkeypatch.setenv("OPENROUTER_API_KEY", CHAVE + sufixo)
    pedidos = _api(monkeypatch)

    with pytest.raises(LLMIndisponivel, match="OPENROUTER_API_KEY") as info:
        gerar("regras", "pergunta")

    assert pedidos == []
    vazou = CHAVE in "".join(traceback.format_exception(info.value))
    assert not vazou


# Intervalo entre tentativas (AC 7)


def test_intervalo_de_4_s_entre_tentativas_inclusive_a_reserva(monkeypatch, relogio):
    inicios = []

    def anotar(resposta):
        def responder(pedido):
            inicios.append(relogio.agora)
            relogio.agora += 1  # a requisição demora 1 s: o intervalo conta entre inícios
            return (
                httpx2.Response(429, json={})
                if resposta == 429
                else httpx2.Response(200, json=resposta)
            )

        return responder

    _api(monkeypatch, anotar(429), anotar(_ok()), anotar(_ok()))

    gerar("regras", "pergunta")
    gerar("regras", "outra pergunta")

    assert inicios == [1000, 1004, 1008]
    assert relogio.esperas == [3, 3]


@pytest.mark.parametrize(("decorrido", "esperas"), [(3.75, [0.25]), (4.0, []), (4.25, [])])
def test_espera_so_o_que_falta_para_4_s(monkeypatch, relogio, decorrido, esperas):
    _api(monkeypatch, _ok(), _ok())
    gerar("regras", "pergunta")
    relogio.agora += decorrido

    gerar("regras", "outra pergunta")

    assert relogio.esperas == esperas


def test_cache_hit_nao_espera_nem_adia_a_proxima_tentativa(monkeypatch, relogio):
    _api(monkeypatch, _ok(), _ok())
    gerar("regras", "pergunta")
    relogio.agora += 3

    assert gerar("regras", "pergunta").do_cache is True
    assert relogio.esperas == []

    gerar("regras", "outra pergunta")
    assert relogio.esperas == [1]


def test_tentativas_simultaneas_tambem_respeitam_o_intervalo(monkeypatch, relogio):
    # Cede a vez a cada leitura do relógio e dorme em paralelo, como no tempo real: sem a trava,
    # as três tentativas começariam juntas.
    def dormir(segundos):
        fim = relogio.agora + segundos
        time.sleep(0.02)
        relogio.agora = max(relogio.agora, fim)

    def agora():
        time.sleep(0.02)
        return relogio.agora

    monkeypatch.setattr(llm, "time", SimpleNamespace(monotonic=agora, sleep=dormir))
    _api(monkeypatch, _ok(), _ok(), _ok())
    threads = [threading.Thread(target=gerar, args=("regras", f"p{i}")) for i in range(3)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()

    assert relogio.agora == 1008
