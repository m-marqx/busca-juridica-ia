import json
import time

import httpx
import pandas as pd
import pytest
from sqlalchemy import event, exc, text

from projeto_b import api, busca, embeddings, ingestao, jina
from projeto_b import db as db_mod

pytestmark = pytest.mark.integration

CHAVE = "jina_chave_falsa"  # a do fixture mini
SEM_DADOS = (503, {"detail": "dados ainda não ingeridos"})
CONFIGURACAO = (
    503,
    {"detail": "modelo indisponível: configuração ausente ou diferente da carga publicada"},
)
VETORIAIS = pytest.mark.parametrize("modo", ["densa", "hibrida"])


def _sem_carga(disponiveis: str) -> tuple[int, dict]:
    detalhe = f"modelo desconhecido ou sem carga ativa; disponíveis: {disponiveis}"
    return 422, {"detail": detalhe}


def _get(cliente, **params) -> tuple[int, dict]:
    r = cliente.get("/buscar", params={"q": "licitação"} | params)
    return r.status_code, r.json()


def _resultados(eng, achados) -> list[dict]:
    """O JSON esperado de cada achado de `busca`, com os campos lidos do banco."""
    campos = "numacordao, anoacordao, area, tema, subtema, enunciado"
    with eng.connect() as conn:
        linhas = conn.execute(text(f"SELECT id, {campos} FROM documento")).mappings()
        docs = {linha["id"]: linha for linha in linhas}
    return [
        {"posicao": r.posicao, "documento_id": r.documento_id, "score": r.score}
        | {c: docs[r.documento_id][c] for c in campos.split(", ")}
        for r in achados
    ]


def _executar(eng, sql: str) -> None:
    with eng.begin() as conn:
        conn.exec_driver_sql(sql)


@pytest.fixture
def pedidos_jina(corpus_bge, db, monkeypatch) -> list[dict]:
    """Jina publicada como jina-a, com chave e JINA_MODEL certos e API falsa; devolve os pedidos."""
    pedidos = []

    def responder(pedido: httpx.Request) -> httpx.Response:
        pedidos.append(json.loads(pedido.content))
        item = {"index": 0, "embedding": corpus_bge.vetor("consulta", 1024).tolist()}
        return httpx.Response(200, json={"data": [item], "usage": {"total_tokens": 1}})

    cliente = httpx.Client(transport=httpx.MockTransport(responder))
    monkeypatch.setattr(jina, "_cliente", lambda: cliente)
    monkeypatch.setenv("JINA_MODEL", "jina-a")
    with db.begin() as conn:
        db_mod.preparar_modelo(conn, "jina", substituir=False)
        conn.exec_driver_sql("INSERT INTO emb_jina SELECT * FROM emb_bge_m3")
        db_mod.atualizar_disponibilidade(conn)
    return pedidos


# Resposta


def test_sem_parametros_usa_a_densa_com_bge_m3_e_nenhuma_chave(
    corpus_bge, cliente_api, db, monkeypatch
):
    for chave in ("JINA_API_KEY", "JINA_MODEL", "OPENROUTER_API_KEY", "OPENROUTER_MODEL"):
        monkeypatch.delenv(chave, raising=False)

    status, corpo = _get(cliente_api, q="  licitação\n")

    assert status == 200
    assert corpus_bge.codificadores["bge-m3"].textos[-1] == "licitação"
    with db.connect() as conn:
        achados = busca.densa(conn, "licitação", "bge-m3", 10)
    assert len(achados) == 10
    assert corpo.pop("latencia_ms") > 0
    assert corpo == {
        "consulta": "licitação",
        "modo": "densa",
        "modelo": "bge-m3",
        "rerank": False,
        "k": 10,
        "resultados": _resultados(db, achados),
    }


@pytest.mark.parametrize("k", [1, 3, 50])
@pytest.mark.parametrize(
    ("modo", "modelo", "buscar"),
    [
        ("lexical", None, lambda conn, k: busca.lexical(conn, "licitação", k)),
        ("densa", "e5-base", lambda conn, k: busca.densa(conn, "licitação", "e5-base", k)),
        ("hibrida", "bge-m3", lambda conn, k: busca.hibrida(conn, "licitação", "bge-m3", k)),
    ],
)
def test_cada_modo_devolve_o_que_a_busca_devolve(
    corpus_bge, cliente_api, db, modo, modelo, buscar, k
):
    parametros = {"modelo": modelo} if modelo else {}

    status, corpo = _get(cliente_api, modo=modo, k=k, **parametros)

    assert status == 200
    with db.connect() as conn:
        achados = buscar(conn, k)
    assert len(achados) == k or k == 50
    assert (corpo["modo"], corpo["modelo"], corpo["k"]) == (modo, modelo, k)
    assert corpo["resultados"] == _resultados(db, achados)


def test_campos_ausentes_no_corpus_voltam_nulos(corpus_bge, cliente_api, db):
    _executar(
        db,
        "UPDATE documento SET numacordao = NULL, anoacordao = NULL, area = NULL, tema = NULL, "
        "subtema = NULL",
    )

    _, corpo = _get(cliente_api, k=1)

    nulos = ("numacordao", "anoacordao", "area", "tema", "subtema")
    assert [corpo["resultados"][0][c] for c in nulos] == [None] * 5


def test_latencia_e_o_tempo_da_busca_em_milissegundos(corpus_bge, cliente_api, monkeypatch):
    codificar = embeddings.codificar_consulta

    def lenta(*args):
        time.sleep(0.1)
        return codificar(*args)

    monkeypatch.setattr(embeddings, "codificar_consulta", lenta)
    inicio = time.perf_counter()
    _, corpo = _get(cliente_api)

    assert 95 <= corpo["latencia_ms"] <= (time.perf_counter() - inicio) * 1000


@VETORIAIS
def test_consulta_vetorial_pede_a_gpu(corpus_bge, cliente_api, monkeypatch, modo):
    pedidos, codificar = [], embeddings.codificar_consulta

    def espiar(*args):
        pedidos.append(args)
        return codificar(*args)

    monkeypatch.setattr(embeddings, "codificar_consulta", espiar)

    assert _get(cliente_api, modo=modo)[0] == 200
    assert pedidos == [("bge-m3", "licitação", "cuda")]


# Entrada


@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("q", ""),
        ("q", " \t\n\u00a0"),
        ("q", "a" * 501),
        ("q", " " + "é" * 501 + " "),
        ("q", "lici\0tação"),
        ("modo", "x"),
        ("k", 0),
        ("k", 51),
        ("k", "dez"),
    ],
)
def test_parametro_invalido_da_422_antes_de_abrir_conexao(cliente_api, monkeypatch, campo, valor):
    def connect():
        raise exc.OperationalError("SELECT 1", {}, Exception("banco fora"))

    monkeypatch.setattr(api.app.state.engine, "connect", connect)

    status, corpo = _get(cliente_api, **{campo: valor})

    assert status == 422
    assert [erro["loc"] for erro in corpo["detail"]] == [["query", campo]]
    assert all(erro["msg"] for erro in corpo["detail"])
    assert _get(cliente_api) == (503, {"detail": "banco indisponível"})


def test_sem_q_da_422(cliente_api):
    r = cliente_api.get("/buscar")

    assert r.status_code == 422
    assert [erro["loc"] for erro in r.json()["detail"]] == [["query", "q"]]


@pytest.mark.parametrize("q", [" x ", "é" * 500, "  " + "é" * 500 + "\n"])
def test_consulta_de_1_e_de_500_caracteres_depois_do_strip(corpus_bge, cliente_api, q):
    status, corpo = _get(cliente_api, q=q)

    assert (status, corpo["consulta"]) == (200, q.strip())
    assert len(corpo["resultados"]) == 10


@pytest.mark.parametrize("modo", ["lexical", "densa", "hibrida"])
def test_operadores_de_tsquery_sao_texto_comum(corpus_bge, cliente_api, modo):
    q = "licitação & | ! : :* <-> ( ' \\ dispensa"

    status, corpo = _get(cliente_api, q=q, modo=modo)

    assert (status, corpo["consulta"]) == (200, q)
    ids = [r["documento_id"] for r in corpo["resultados"]]
    if modo == "lexical":
        limpa = _get(cliente_api, q="licitação dispensa", modo=modo)[1]["resultados"]
        assert ids == [r["documento_id"] for r in limpa] and ids
    else:
        assert len(ids) == 10


@pytest.mark.parametrize("modo", ["lexical", "densa", "hibrida"])
def test_bytes_que_nao_sao_utf8_viram_o_caractere_de_substituicao(corpus_bge, cliente_api, modo):
    r = cliente_api.get(f"/buscar?q=licita%ED%A0%80%FF&modo={modo}")

    assert r.status_code == 200
    assert r.json()["consulta"].strip("\ufffd") == "licita"


def test_lexical_so_com_stopwords_devolve_lista_vazia(corpus_mini, cliente_api):
    status, corpo = _get(cliente_api, q="de a o que", modo="lexical")

    assert status == 200
    assert corpo["resultados"] == []


# Banco e corpus


@pytest.mark.parametrize("modo", ["lexical", "densa", "hibrida"])
def test_corpus_ausente_da_503_antes_de_olhar_o_modelo(sem_esquema, cliente_api, db, modo):
    assert _get(cliente_api, modo=modo, modelo="nao-existe") == SEM_DADOS
    with db.begin() as conn:
        db_mod.criar_esquema(conn)
    assert _get(cliente_api, modo=modo, modelo="nao-existe") == SEM_DADOS  # tabelas vazias
    assert cliente_api.get("/saude").status_code == 200
    assert cliente_api.get("/docs").status_code == 200


def test_primeira_ingestao_libera_a_densa_na_mesma_conexao_do_pool(sem_esquema, cliente_api, mini):
    conexoes, pids = [], []

    def ao_executar(conn, cursor, *args):
        conexoes.append(cursor.connection.info.backend_pid)

    event.listen(api.app.state.engine, "before_cursor_execute", ao_executar)
    with api.app.state.engine.connect() as conn:
        pids.append(conn.scalar(text("SELECT pg_backend_pid()")))
    assert _get(cliente_api) == SEM_DADOS

    ingestao.ingerir(["bge-m3"])

    status, corpo = _get(cliente_api)
    assert status == 200
    assert len(corpo["resultados"]) == 10
    assert set(conexoes) == set(pids)


def test_ingestao_no_meio_da_requisicao_nao_mistura_cargas(
    corpus_bge, cliente_api, db, monkeypatch
):
    esperado = _get(cliente_api)[1]["resultados"]
    codificar = embeddings.codificar_consulta

    def codificar_durante_a_ingestao(*args):
        _executar(
            db,
            "UPDATE documento SET enunciado = 'novo'; DELETE FROM emb_bge_m3; "
            "UPDATE modelo_emb SET disponivel = false WHERE slug = 'bge-m3'",
        )
        return codificar(*args)

    monkeypatch.setattr(embeddings, "codificar_consulta", codificar_durante_a_ingestao)

    status, corpo = _get(cliente_api)

    assert (status, corpo["resultados"]) == (200, esperado)
    assert _get(cliente_api) == _sem_carga("e5-base")
    assert _get(cliente_api, modo="lexical")[1]["resultados"][0]["enunciado"] == "novo"


# Modelo


@VETORIAIS
def test_modelo_sem_carga_ativa_da_422_com_os_utilizaveis(corpus_bge, cliente_api, db, modo):
    ambos = _sem_carga("e5-base, bge-m3")
    assert _get(cliente_api, modo=modo, modelo="nao-existe") == ambos
    assert _get(cliente_api, modo=modo, modelo="") == ambos
    assert _get(cliente_api, modo=modo, modelo="jina") == ambos  # registrado, mas sem tabela

    _executar(db, "UPDATE modelo_emb SET disponivel = false WHERE slug = 'bge-m3'")
    assert _get(cliente_api, modo=modo) == _sem_carga("e5-base")
    _executar(db, "UPDATE modelo_emb SET disponivel = true; DROP TABLE emb_bge_m3")
    assert _get(cliente_api, modo=modo) == _sem_carga("e5-base")

    _executar(db, "UPDATE modelo_emb SET disponivel = false")
    assert _get(cliente_api, modo=modo) == _sem_carga("nenhum")
    assert corpus_bge.codificadores["bge-m3"].textos[-1] == "pré-carga"


def test_modelo_ingerido_ou_invalidado_aparece_na_requisicao_seguinte(corpus_mini, cliente_api):
    assert _get(cliente_api) == _sem_carga("e5-base")

    ingestao.ingerir(["bge-m3"])
    assert _get(cliente_api)[0] == 200

    caminho = corpus_mini.raw / "doc.csv"
    docs = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    docs.loc[docs.KEY == "10001", "ENUNCIADO"] = "Enunciado alterado."
    docs.to_csv(caminho, index=False)
    ingestao.ingerir(["e5-base"])  # o bge-m3 fica sem o vetor do trecho alterado
    assert _get(cliente_api) == _sem_carga("e5-base")
    assert _get(cliente_api, modelo="e5-base")[0] == 200


@VETORIAIS
def test_modelo_local_com_outra_identidade_da_503_sem_codificar(corpus_bge, cliente_api, db, modo):
    _executar(
        db,
        "UPDATE modelo_emb SET identidade = jsonb_set(identidade, '{revisao}', '\"outra\"') "
        "WHERE slug = 'bge-m3'",
    )

    assert _get(cliente_api, modo=modo) == CONFIGURACAO
    assert corpus_bge.codificadores["bge-m3"].textos[-1] == "pré-carga"
    assert _get(cliente_api, modelo="nao-existe") == _sem_carga("e5-base")


@pytest.mark.parametrize("modelo", ["nao-existe", "jina"])
def test_lexical_ignora_o_modelo_e_nao_codifica(
    pedidos_jina, corpus_bge, cliente_api, monkeypatch, modelo
):
    monkeypatch.delenv("JINA_API_KEY")
    monkeypatch.delenv("JINA_MODEL")
    monkeypatch.setattr(embeddings, "codificar_consulta", lambda *a: pytest.fail("codificou"))

    status, corpo = _get(cliente_api, modo="lexical", modelo=modelo)

    assert (status, corpo["modelo"]) == (200, None)
    assert corpo["resultados"] == _get(cliente_api, modo="lexical")[1]["resultados"] != []
    assert pedidos_jina == []


# Jina


@VETORIAIS
def test_jina_carregada_e_configurada_responde(pedidos_jina, cliente_api, modo):
    status, corpo = _get(cliente_api, modo=modo, modelo="jina")

    assert (status, corpo["modelo"], len(corpo["resultados"])) == (200, "jina", 10)
    assert [p["input"] for p in pedidos_jina] == [["licitação"]]
    assert _get(cliente_api, modelo="nao-existe") == _sem_carga("e5-base, bge-m3, jina")


@VETORIAIS
@pytest.mark.parametrize(
    ("variaveis", "esperado"),
    [
        (
            {"JINA_API_KEY": None},
            (503, {"detail": "modelo jina indisponível: JINA_API_KEY ausente"}),
        ),
        (
            {"JINA_API_KEY": None, "JINA_MODEL": None},
            (503, {"detail": "modelo jina indisponível: JINA_API_KEY ausente"}),
        ),
        (
            {"JINA_API_KEY": CHAVE + " com espaço"},
            (503, {"detail": "modelo jina indisponível: JINA_API_KEY inválida"}),
        ),
        ({"JINA_MODEL": None}, CONFIGURACAO),
        ({"JINA_MODEL": "jina-b"}, CONFIGURACAO),
    ],
)
def test_jina_mal_configurada_da_503_sem_chamar_a_api(
    pedidos_jina, cliente_api, monkeypatch, modo, variaveis, esperado
):
    for nome, valor in variaveis.items():
        if valor is None:
            monkeypatch.delenv(nome)
        else:
            monkeypatch.setenv(nome, valor)

    assert _get(cliente_api, modo=modo, modelo="jina") == esperado
    assert _get(cliente_api, modelo="nao-existe") == _sem_carga("e5-base, bge-m3")
    assert pedidos_jina == []


def test_jina_sem_carga_ativa_da_422_mesmo_sem_a_chave(pedidos_jina, cliente_api, db, monkeypatch):
    monkeypatch.delenv("JINA_API_KEY")
    _executar(db, "UPDATE modelo_emb SET disponivel = false WHERE slug = 'jina'")

    assert _get(cliente_api, modelo="jina") == _sem_carga("e5-base, bge-m3")


@VETORIAIS
def test_falha_da_api_da_jina_da_503_sem_a_chave(pedidos_jina, cliente_api, monkeypatch, modo):
    recusar = httpx.MockTransport(lambda pedido: httpx.Response(400, text=f"chave {CHAVE}"))
    monkeypatch.setattr(jina, "_cliente", lambda: httpx.Client(transport=recusar))

    esperado = {"detail": "modelo jina indisponível: falha na API da Jina"}
    assert _get(cliente_api, modo=modo, modelo="jina") == (503, esperado)


# OpenAPI


def test_openapi_descreve_parametros_limites_e_erros(cliente_api):
    esquema = cliente_api.get("/openapi.json").json()
    operacao = esquema["paths"]["/buscar"]["get"]
    parametros = {p["name"]: p for p in operacao["parameters"]}
    respostas = {
        status: r["content"]["application/json"] for status, r in operacao["responses"].items()
    }

    def modelo(status):
        nome = respostas[status]["schema"]["$ref"].rpartition("/")[2]
        return esquema["components"]["schemas"][nome]

    assert {nome: p["required"] for nome, p in parametros.items()} == {
        "q": True,
        "modo": False,
        "modelo": False,
        "k": False,
        "area": False,
        "tema": False,
        "ano_de": False,
        "ano_ate": False,
        "rerank": False,
    }
    q, k = parametros["q"]["schema"], parametros["k"]["schema"]
    assert (q["minLength"], q["maxLength"]) == (1, 500)
    assert (k["minimum"], k["maximum"], k["default"]) == (1, 50, 10)
    modo = parametros["modo"]["schema"]
    assert (modo["enum"], modo["default"]) == (["lexical", "densa", "hibrida"], "densa")
    assert parametros["modelo"]["schema"]["default"] == "bge-m3"

    api.RespostaBusca.model_validate(modelo("200")["examples"][0])
    texto, lista = modelo("422")["properties"]["detail"]["anyOf"]
    assert (texto["type"], lista["type"]) == ("string", "array")
    campo = esquema["components"]["schemas"][lista["items"]["$ref"].rpartition("/")[2]]
    assert set(campo["properties"]) == {"loc", "msg"}
    exemplos = [e["value"]["detail"] for e in respostas["422"]["examples"].values()]
    assert [type(e) for e in exemplos] == [list, str]
    assert modelo("503")["properties"]["detail"]["type"] == "string"
    assert respostas["503"]["example"] == SEM_DADOS[1]


def test_pesos_que_nao_carregam_dao_503_e_a_lexical_segue_no_ar(
    corpus_bge, cliente_api, monkeypatch
):
    def sem_pesos(slug):
        raise OSError("sem rede para baixar os pesos")

    monkeypatch.setattr(embeddings, "_modelo", sem_pesos)

    r = cliente_api.get("/buscar", params={"q": "licitação"})

    detalhe = "modelo indisponível: não foi possível carregar os pesos"
    assert (r.status_code, r.json()) == (503, {"detail": detalhe})
    assert cliente_api.get("/buscar", params={"q": "licitação", "modo": "lexical"}).is_success
