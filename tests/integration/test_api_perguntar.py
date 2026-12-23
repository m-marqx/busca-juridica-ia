import httpx2
import openai
import pytest
from sqlalchemy import exc, text

from projeto_b import api, embeddings, llm, rag
from projeto_b import db as db_mod

pytestmark = pytest.mark.integration

PERGUNTA = "licitação"
CHAVE = "openrouter_chave_falsa"  # a do fixture mini
PRINCIPAL, RESERVA = "teste/principal:free", "teste/reserva:free"
BANCO_FORA = (503, {"detail": "banco indisponível"})
SEM_DADOS = (503, {"detail": "dados ainda não ingeridos"})
SEM_RECUPERACAO = (503, {"detail": "modelo de recuperação indisponível"})


def _post(cliente, corpo) -> tuple[int, dict]:
    r = cliente.post("/perguntar", json=corpo)
    return r.status_code, r.json()


def _perguntar(cliente, pergunta=PERGUNTA) -> tuple[int, dict]:
    return _post(cliente, {"pergunta": pergunta})


def _buscar(cliente, modo) -> int:
    return cliente.get("/buscar", params={"q": PERGUNTA, "modo": modo}).status_code


def _executar(eng, sql: str) -> None:
    with eng.begin() as conn:
        conn.exec_driver_sql(sql)


# Resposta


def test_resposta_traz_todos_os_campos_com_as_citacoes(
    corpus_bge, cliente_api, cliente_falso, db, monkeypatch
):
    pedidos = cliente_falso("Primeira [1]. Segunda [3][9].")
    dispositivos, codificar = [], embeddings.codificar_consulta

    def espiar(*args):
        dispositivos.append(args)
        return codificar(*args)

    monkeypatch.setattr(embeddings, "codificar_consulta", espiar)

    status, corpo = _perguntar(cliente_api, "  licitação\n")

    busca = cliente_api.get("/buscar", params={"q": PERGUNTA, "k": 5}).json()["resultados"]
    with db.connect() as conn:
        linhas = conn.execute(
            text("SELECT id, numacordao, anoacordao, area, tema, enunciado, excerto FROM documento")
        ).mappings()
        por_id = {linha["id"]: dict(linha) for linha in linhas}
    docs = [por_id[r["documento_id"]] for r in busca]
    assert len(docs) == 5
    sistema, usuario = rag.montar_prompt(PERGUNTA, [rag.Documento(**d) for d in docs])
    parametros = llm.parametros_do_modelo(PRINCIPAL)
    assert (status, corpo) == (
        200,
        {
            "pergunta": PERGUNTA,
            "resposta": "Primeira [1]. Segunda [3][9].",
            "citacoes": [
                {
                    "n": n,
                    "documento_id": docs[n - 1]["id"],
                    "numacordao": docs[n - 1]["numacordao"],
                    "anoacordao": docs[n - 1]["anoacordao"],
                }
                for n in (1, 3)
            ],
            "documentos": docs,
            "recusou": False,
            "sem_citacao": False,
            "citacoes_invalidas": 1,
            "modelo_llm": PRINCIPAL,
            "uso": {
                "tokens_entrada": 11,
                "tokens_saida": 7,
                "do_cache": False,
                "geracao_id": llm.identidade_geracao(PRINCIPAL, sistema, usuario, parametros),
            },
        },
    )
    assert [p["messages"][1]["content"] for p in pedidos] == [usuario]
    assert dispositivos[0] == ("bge-m3", PERGUNTA, "cuda")


def test_busca_sem_documentos_e_recusa_com_200_sem_llm(
    corpus_bge, cliente_api, cliente_falso, db, monkeypatch
):
    pedidos = cliente_falso()
    monkeypatch.delenv("OPENROUTER_API_KEY")
    _executar(db, "DELETE FROM emb_bge_m3")

    assert _perguntar(cliente_api) == (
        200,
        {
            "pergunta": PERGUNTA,
            "resposta": rag.RECUSA,
            "citacoes": [],
            "documentos": [],
            "recusou": True,
            "sem_citacao": False,
            "citacoes_invalidas": 0,
            "modelo_llm": None,
            "uso": {"tokens_entrada": 0, "tokens_saida": 0, "do_cache": False},
        },
    )
    assert pedidos == []


def test_conexao_volta_ao_pool_antes_do_llm(corpus_bge, cliente_api, cliente_falso, monkeypatch):
    cliente_falso("Afirmação [1].")
    pool, em_uso = api.app.state.engine.pool, []
    recuperar, chamar = rag.recuperar_documentos, llm._chamar

    def recuperar_espiado(conn, *args, **kwargs):
        em_uso.append((pool.checkedout(), conn.get_isolation_level()))
        return recuperar(conn, *args, **kwargs)

    def chamar_espiado(*args):
        em_uso.append(pool.checkedout())
        return chamar(*args)

    monkeypatch.setattr(rag, "recuperar_documentos", recuperar_espiado)
    monkeypatch.setattr(llm, "_chamar", chamar_espiado)

    assert _perguntar(cliente_api)[0] == 200
    assert em_uso == [(1, "REPEATABLE READ"), 0]


# Entrada


@pytest.mark.parametrize(
    ("corpo", "loc"),
    [
        ({"pergunta": ""}, ["body", "pergunta"]),
        ({"pergunta": " \t\n\u00a0"}, ["body", "pergunta"]),
        ({"pergunta": "é" * 501}, ["body", "pergunta"]),
        ({"pergunta": " " + "a" * 501 + " "}, ["body", "pergunta"]),
        ({"pergunta": "lici\0tação"}, ["body", "pergunta"]),
        ({"pergunta": 5}, ["body", "pergunta"]),
        ({"pergunta": None}, ["body", "pergunta"]),
        ({}, ["body", "pergunta"]),
        ({"pergunta": PERGUNTA, "documentos_preparados": []}, ["body", "documentos_preparados"]),
        ({"pergunta": PERGUNTA, "modelo_llm": "x/y:free"}, ["body", "modelo_llm"]),
    ],
)
def test_corpo_invalido_da_422_antes_de_abrir_conexao(
    cliente_api, cliente_falso, monkeypatch, corpo, loc
):
    pedidos = cliente_falso()

    def connect():
        raise exc.OperationalError("SELECT 1", {}, Exception("banco fora"))

    monkeypatch.setattr(api.app.state.engine, "connect", connect)

    status, resposta = _post(cliente_api, corpo)

    assert status == 422
    assert [erro["loc"] for erro in resposta["detail"]] == [loc]
    assert all(erro["msg"] for erro in resposta["detail"])
    assert _perguntar(cliente_api) == BANCO_FORA
    assert pedidos == []


@pytest.mark.parametrize(
    ("bruto", "loc"),
    [
        (r'{"pergunta": "\ud800"}', ["body", "pergunta"]),
        ('{"pergunta": NaN}', ["body", "pergunta"]),
        (r'{"pergunta": "a", "\ud800": 1}', ["body"]),
    ],
)
def test_valor_que_nao_cabe_na_resposta_tambem_da_422(cliente_api, cliente_falso, bruto, loc):
    pedidos = cliente_falso()

    r = cliente_api.post("/perguntar", content=bruto, headers={"Content-Type": "application/json"})

    assert r.status_code == 422
    assert [(set(erro), erro["loc"]) for erro in r.json()["detail"]] == [({"loc", "msg"}, loc)]
    assert pedidos == []


@pytest.mark.parametrize("pergunta", [" x ", "é" * 500, "  " + "é" * 500 + "\n"])
def test_pergunta_de_1_e_de_500_caracteres_depois_do_strip(
    corpus_bge, cliente_api, cliente_falso, pergunta
):
    cliente_falso("Afirmação [1].")

    status, corpo = _perguntar(cliente_api, pergunta)

    assert (status, corpo["pergunta"]) == (200, pergunta.strip())
    assert corpo["resposta"] == "Afirmação [1]."


# Corpus e modelo de recuperação


def test_corpus_ausente_da_503_sem_llm(sem_esquema, cliente_api, cliente_falso, db):
    pedidos = cliente_falso()

    assert _perguntar(cliente_api) == SEM_DADOS
    with db.begin() as conn:
        db_mod.criar_esquema(conn)
    assert _perguntar(cliente_api) == SEM_DADOS  # tabelas vazias
    assert pedidos == []


def test_bge_m3_inativo_da_503_e_volta_sem_reiniciar(corpus_bge, cliente_api, cliente_falso, db):
    pedidos = cliente_falso("Afirmação [1].")
    _executar(db, "UPDATE modelo_emb SET disponivel = false WHERE slug = 'bge-m3'")

    assert _perguntar(cliente_api) == SEM_RECUPERACAO
    assert _buscar(cliente_api, "lexical") == 200
    assert pedidos == []

    _executar(db, "UPDATE modelo_emb SET disponivel = true WHERE slug = 'bge-m3'")
    status, corpo = _perguntar(cliente_api)
    assert (status, corpo["resposta"], len(pedidos)) == (200, "Afirmação [1].", 1)


@pytest.mark.parametrize(
    "sql",
    [
        "DROP TABLE emb_bge_m3; DELETE FROM modelo_emb WHERE slug = 'bge-m3'",
        "UPDATE modelo_emb SET identidade = jsonb_set(identidade, '{revisao}', '\"outra\"') "
        "WHERE slug = 'bge-m3'",
    ],
    ids=["ausente", "incompativel"],
)
def test_bge_m3_ausente_ou_incompativel_da_503_sem_codificar_nem_llm(
    corpus_bge, cliente_api, cliente_falso, db, sql
):
    pedidos = cliente_falso()
    _executar(db, sql)

    assert _perguntar(cliente_api) == SEM_RECUPERACAO
    assert corpus_bge.codificadores["bge-m3"].textos[-1] == "pré-carga"
    assert pedidos == []


def test_pesos_que_nao_carregam_dao_503_sem_llm(
    corpus_bge, cliente_api, cliente_falso, monkeypatch
):
    pedidos = cliente_falso()

    def sem_pesos(slug):
        raise OSError("sem rede para baixar os pesos")

    monkeypatch.setattr(embeddings, "_modelo", sem_pesos)

    assert _perguntar(cliente_api) == SEM_RECUPERACAO
    assert pedidos == []


# LLM


def test_principal_com_429_passa_para_a_reserva(corpus_bge, cliente_api, cliente_falso):
    pedidos = cliente_falso(429, "Afirmação [1].")

    status, corpo = _perguntar(cliente_api)

    assert (status, corpo["modelo_llm"]) == (200, RESERVA)
    assert corpo["resposta"] == "Afirmação [1]."
    assert [p["model"] for p in pedidos] == [PRINCIPAL, RESERVA]


def _erro(status: int, mensagem: str) -> openai.APIStatusError:
    http = httpx2.Response(status, request=httpx2.Request("POST", llm.URL))
    return openai.APIStatusError(mensagem, response=http, body=None)


@pytest.mark.parametrize(
    ("falhas", "detalhe"),
    [
        ((500, 429), "LLM indisponível (HTTP 429)"),
        ((429, 502), "LLM indisponível (HTTP 502)"),
        ((_erro(401, f"chave {CHAVE} recusada"),), "LLM indisponível (HTTP 401)"),
        ((429, openai.APITimeoutError(httpx2.Request("POST", llm.URL))), "LLM indisponível"),
    ],
)
def test_llm_fora_da_503_com_o_ultimo_status_e_a_busca_continua(
    corpus_bge, cliente_api, cliente_falso, falhas, detalhe, caplog
):
    pedidos = cliente_falso(*falhas)

    assert _perguntar(cliente_api) == (503, {"detail": detalhe})
    assert len(pedidos) == len(falhas)
    assert "teste/" in caplog.text  # o motivo completo fica no log
    assert CHAVE not in caplog.text
    assert _buscar(cliente_api, "densa") == 200


@pytest.mark.parametrize("variavel", ["OPENROUTER_API_KEY", "OPENROUTER_MODEL"])
def test_llm_sem_configuracao_da_503_sem_status(
    corpus_bge, cliente_api, cliente_falso, monkeypatch, variavel
):
    pedidos = cliente_falso()
    monkeypatch.delenv(variavel)

    assert _perguntar(cliente_api) == (503, {"detail": "LLM indisponível"})
    assert pedidos == []


# OpenAPI


def test_openapi_descreve_perguntar_e_saude(cliente_api):
    esquema = cliente_api.get("/openapi.json").json()
    componentes, caminhos = esquema["components"]["schemas"], esquema["paths"]
    assert set(caminhos) == {"/saude", "/buscar", "/perguntar", "/filtros", "/modelos"}

    def conteudo(operacao, status):
        return operacao["responses"][status]["content"]["application/json"]

    def modelo(operacao, status):
        return conteudo(operacao, status)["schema"]["$ref"].rpartition("/")[2]

    perguntar, saude = caminhos["/perguntar"]["post"], caminhos["/saude"]["get"]
    assert "provedor externo de LLM" in perguntar["description"]
    corpo = perguntar["requestBody"]["content"]["application/json"]["schema"]["$ref"]
    entrada = componentes[corpo.rpartition("/")[2]]
    assert (entrada["required"], entrada["additionalProperties"]) == (["pergunta"], False)
    campo = entrada["properties"]["pergunta"]
    assert (campo["type"], campo["minLength"], campo["maxLength"]) == ("string", 1, 500)
    api.Pergunta.model_validate(entrada["examples"][0])

    assert modelo(perguntar, "200") == "RespostaRAG"
    exemplo = conteudo(perguntar, "200")["example"]
    assert set(exemplo) == set(componentes["RespostaRAG"]["properties"])
    assert modelo(perguntar, "422") == "ErroEntrada"
    assert conteudo(perguntar, "422")["example"]["detail"][0]["loc"] == ["body", "pergunta"]
    assert modelo(perguntar, "503") == modelo(saude, "503") == "ErroIndisponivel"
    assert [e["value"] for e in conteudo(perguntar, "503")["examples"].values()] == [
        SEM_DADOS[1],
        SEM_RECUPERACAO[1],
        {"detail": "LLM indisponível (HTTP 429)"},
    ]
    assert conteudo(saude, "200")["example"] == {"status": "ok"}
    assert conteudo(saude, "503")["example"] == BANCO_FORA[1]
