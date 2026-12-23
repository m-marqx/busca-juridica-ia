import pandas as pd
import pytest
from sqlalchemy import exc, text

from projeto_b import api, busca, ingestao, rag
from projeto_b import db as db_mod
from projeto_b.busca import Filtros

pytestmark = pytest.mark.integration

MODOS = pytest.mark.parametrize("modo", ["lexical", "densa", "hibrida"])
ROTAS = pytest.mark.parametrize("rota", ["/buscar", "/perguntar"])
CONSULTA = "edital contrato licitação contribuições servidor"
CONTRATO = "Contrato Administrativo"
BANCO_FORA = (503, {"detail": "banco indisponível"})
SEM_DADOS = (503, {"detail": "dados ainda não ingeridos"})
# Em ordem alfabética do português: por código de caractere, "Débito" viria depois de "Dispensa".
AREAS = [
    "Competência",
    "Contratação Direta",
    "Contrato Administrativo",
    "Convênio",
    "Finanças Públicas",
    "Gestão Administrativa",
    "Licitação",
    "Pessoal",
    "Responsabilidade",
    "Tecnologia da Informação",
]
TEMAS = [
    "Acumulação de cargos",
    "Alteração",
    "Aposentadoria",
    "Assistência médica",
    "Contratação",
    "Débito",
    "Dispensa",
    "Edital",
    "Execução",
    "Fiscalização",
    "Garantia",
    "Habilitação",
    "Inexigibilidade",
    "Julgamento",
    "Jurisdição",
    "Modalidade",
    "Multa",
    "Orçamento",
    "Pagamento",
    "Patrimônio",
    "Pensão",
    "Preço",
    "Prestação de contas",
    "Registro de preços",
    "Teto remuneratório",
]


def _get(cliente, rota, **params) -> tuple[int, dict | list]:
    r = cliente.get(rota, params=params)
    return r.status_code, r.json()


def _pedir(cliente, rota, **filtros) -> tuple[int, dict]:
    """A mesma consulta com os mesmos filtros em /buscar (na query) ou em /perguntar (no corpo)."""
    if rota == "/buscar":
        return _get(cliente, rota, q=CONSULTA, k=50, **filtros)
    r = cliente.post(rota, json={"pergunta": CONSULTA} | filtros)
    return r.status_code, r.json()


def _origem(rota) -> str:
    return {"/buscar": "query", "/perguntar": "body"}[rota]


def _ids(corpo) -> list[str]:
    """Documentos devolvidos por qualquer uma das duas rotas."""
    if "resultados" in corpo:
        return [r["documento_id"] for r in corpo["resultados"]]
    return [d["id"] for d in corpo["documentos"]]


def _disponiveis(cliente) -> dict[str, bool]:
    status, corpo = _get(cliente, "/modelos")
    assert status == 200
    return {m["slug"]: m["disponivel"] for m in corpo}


def _executar(eng, sql: str) -> None:
    with eng.begin() as conn:
        conn.exec_driver_sql(sql)


@pytest.fixture
def banco_fora(cliente_api, monkeypatch):
    """Qualquer conexão falha: um 422 prova que a entrada foi recusada antes do banco."""

    def connect():
        raise exc.OperationalError("SELECT 1", {}, Exception("banco fora"))

    monkeypatch.setattr(api.app.state.engine, "connect", connect)


@pytest.fixture
def jina_publicada(corpus_bge, db, monkeypatch):
    """Os três modelos publicados, com chave e JINA_MODEL certos."""
    monkeypatch.setenv("JINA_MODEL", "jina-a")
    with db.begin() as conn:
        db_mod.preparar_modelo(conn, "jina", substituir=False)
        conn.exec_driver_sql("INSERT INTO emb_jina SELECT * FROM emb_bge_m3")
        db_mod.atualizar_disponibilidade(conn)


# Filtros em /buscar


@MODOS
@pytest.mark.parametrize(
    ("filtros", "elegiveis"),
    [
        ({"area": CONTRATO}, "10003 10008 10017 10018 10019 10020 10021 10026 10027"),
        ({"tema": "Dispensa"}, "10004 10005"),
        ({"ano_de": 2023}, "10015 10016 10017 10018 10019 10020 10021"),
        ({"ano_ate": 2019}, "10001 10002 10009 10010 10011 10022 10023"),
        ({"area": CONTRATO, "tema": "Execução", "ano_de": 2020, "ano_ate": 2023}, "10003"),
        ({"ano_de": 2019, "ano_ate": 2019}, "10001 10002 10022 10023"),
    ],
)
def test_cada_filtro_chega_a_busca_nos_tres_modos(
    corpus_bge, cliente_api, db, modo, filtros, elegiveis
):
    status, corpo = _pedir(cliente_api, "/buscar", modo=modo, **filtros)

    assert status == 200
    modelo = () if modo == "lexical" else ("bge-m3",)
    with db.connect() as conn:
        achados = getattr(busca, modo)(conn, CONSULTA, *modelo, k=50, filtros=Filtros(**filtros))
    devolvidos = [(r["documento_id"], r["score"], r["posicao"]) for r in corpo["resultados"]]
    assert devolvidos == achados != []
    if modo == "lexical":  # só os que têm alguma palavra da consulta
        assert set(_ids(corpo)) <= set(elegiveis.split())
    else:
        assert sorted(_ids(corpo)) == elegiveis.split()


@MODOS
@pytest.mark.parametrize("campo", ["area", "tema"])
@pytest.mark.parametrize("valor", ["Não existe", "", " Licitação", "licitação", "é" * 500])
def test_area_ou_tema_desconhecido_da_200_vazio(corpus_bge, cliente_api, modo, campo, valor):
    status, corpo = _pedir(cliente_api, "/buscar", modo=modo, **{campo: valor})

    assert (status, corpo["resultados"]) == (200, [])


# Limites, nas duas rotas


@ROTAS
@pytest.mark.parametrize(
    ("campo", "valor"),
    [
        ("ano_de", 0),
        ("ano_de", 10000),
        ("ano_de", 2**31),
        ("ano_de", "dois mil"),
        ("ano_de", 2020.5),
        ("ano_ate", 0),
        ("ano_ate", 10000),
        ("ano_ate", 2**31),
        ("area", "é" * 501),
        ("area", "Lici\0tação"),
        ("tema", "é" * 501),
        ("tema", "Dis\0pensa"),
    ],
)
def test_filtro_fora_do_limite_da_422_antes_do_banco(
    banco_fora, cliente_api, cliente_falso, rota, campo, valor
):
    pedidos = cliente_falso()

    status, corpo = _pedir(cliente_api, rota, **{campo: valor})

    assert status == 422
    assert [erro["loc"] for erro in corpo["detail"]] == [[_origem(rota), campo]]
    assert corpo["detail"][0]["msg"]
    assert _pedir(cliente_api, rota) == BANCO_FORA
    assert pedidos == []


@pytest.mark.parametrize(
    ("campo", "bruto"), [("area", r'"\ud800"'), ("tema", r'"\ud800"'), ("ano_de", "NaN")]
)
def test_filtro_que_nao_cabe_na_resposta_tambem_da_422(banco_fora, cliente_api, campo, bruto):
    corpo = f'{{"pergunta": "a", "{campo}": {bruto}}}'
    r = cliente_api.post("/perguntar", content=corpo, headers={"Content-Type": "application/json"})

    assert r.status_code == 422
    assert [erro["loc"] for erro in r.json()["detail"]] == [["body", campo]]


@ROTAS
@pytest.mark.parametrize(
    ("filtros", "acha"),
    [
        ({"ano_de": 1}, True),
        ({"ano_de": 9999}, False),
        ({"ano_ate": 1}, False),
        ({"ano_ate": 9999}, True),
        ({"ano_de": 1, "ano_ate": 9999}, True),
        ({"area": "é" * 500}, False),
        ({"tema": "é" * 500}, False),
        ({"area": ""}, False),
        ({"tema": ""}, False),
    ],
)
def test_filtro_no_limite_e_aceito(corpus_bge, cliente_api, cliente_falso, rota, filtros, acha):
    cliente_falso("Afirmação [1].")

    status, corpo = _pedir(cliente_api, rota, **filtros)

    assert status == 200
    assert bool(_ids(corpo)) is acha
    assert "10030" not in _ids(corpo)  # sem ano e de outra área
    if acha and rota == "/buscar":
        assert len(_ids(corpo)) == 29


@ROTAS
@pytest.mark.parametrize(("ano_de", "ano_ate"), [(2020, 2019), (9999, 1)])
def test_intervalo_invertido_da_422_antes_do_banco(
    banco_fora, cliente_api, cliente_falso, rota, ano_de, ano_ate
):
    pedidos = cliente_falso()
    msg = "ano_de deve ser menor ou igual a ano_ate"

    assert _pedir(cliente_api, rota, ano_de=ano_de, ano_ate=ano_ate) == (
        422,
        {"detail": [{"loc": [_origem(rota), "ano_de"], "msg": msg}]},
    )
    assert _pedir(cliente_api, rota, ano_de=ano_ate, ano_ate=ano_de) == BANCO_FORA
    assert pedidos == []


@ROTAS
def test_anos_iguais_sao_aceitos(corpus_bge, cliente_api, cliente_falso, rota):
    cliente_falso("Afirmação [1].")

    status, corpo = _pedir(cliente_api, rota, ano_de=2019, ano_ate=2019)

    assert status == 200
    assert sorted(_ids(corpo)) == ["10001", "10002", "10022", "10023"]


# Filtros em /perguntar


def _ordem_exata(db, corpus, ids) -> list[str]:
    """Referência fora de `busca`: cosseno do melhor trecho, com empate por id."""
    with db.connect() as conn:
        trechos = conn.execute(
            text("SELECT documento_id, texto FROM trecho WHERE documento_id = ANY(:ids)"),
            {"ids": ids},
        ).all()
    qv, melhor = corpus.vetor(CONSULTA, 1024), {}
    for id_, texto in trechos:
        melhor[id_] = max(melhor.get(id_, -2.0), float(corpus.vetor(texto, 1024) @ qv))
    return sorted(melhor, key=lambda id_: (-melhor[id_], id_))


def test_perguntar_usa_so_os_filtrados_na_ordem_do_prompt(
    corpus_bge, cliente_api, cliente_falso, db
):
    pedidos = cliente_falso("Uma [1, 3][2].")
    ordem = _ordem_exata(db, corpus_bge, ["10026", "10027"])
    assert ordem == ["10027", "10026"]  # não é a ordem dos ids

    status, corpo = _pedir(cliente_api, "/perguntar", tema="Fiscalização")

    assert (status, _ids(corpo)) == (200, ordem)
    _, usuario = rag.montar_prompt(CONSULTA, [rag.Documento(**d) for d in corpo["documentos"]])
    assert [p["messages"][1]["content"] for p in pedidos] == [usuario]
    assert [(c["n"], c["documento_id"]) for c in corpo["citacoes"]] == [
        (1, ordem[0]),
        (2, ordem[1]),
    ]
    assert (corpo["citacoes_invalidas"], corpo["sem_citacao"], corpo["recusou"]) == (
        1,
        False,
        False,
    )


@pytest.mark.parametrize(
    ("filtros", "esperados"),
    [
        ({"area": "Contratação Direta"}, ["10004", "10016"]),
        ({"tema": "Preço"}, ["10020", "10021"]),
        ({"area": CONTRATO, "ano_de": 2021, "ano_ate": 2023}, ["10008", "10017", "10026", "10027"]),
        ({"area": CONTRATO, "ano_ate": 2020}, ["10003"]),
        ({"area": "Licitação", "ano_de": 2023}, ["10015"]),
        ({"area": None, "tema": "Preço", "ano_de": None, "ano_ate": None}, ["10020", "10021"]),
    ],
)
def test_perguntar_aplica_cada_filtro(
    corpus_bge, cliente_api, cliente_falso, db, filtros, esperados
):
    cliente_falso("Afirmação [1].")

    status, corpo = _pedir(cliente_api, "/perguntar", **filtros)

    assert (status, _ids(corpo)) == (200, _ordem_exata(db, corpus_bge, esperados))


@pytest.mark.parametrize("modo", ["densa", "hibrida"])
def test_responder_repassa_os_filtros_a_busca(corpus_bge, cliente_falso, db, modo):
    cliente_falso("Afirmação [1].")

    with db.connect() as conn:
        resposta = rag.responder(conn, CONSULTA, modo=modo, filtros=Filtros(tema="Dispensa"))

    assert sorted(d.id for d in resposta.documentos) == ["10004", "10005"]


def test_perguntar_sem_nenhum_documento_recusa_sem_llm(corpus_bge, cliente_api, cliente_falso):
    pedidos = cliente_falso()

    assert _pedir(cliente_api, "/perguntar", area="Não existe") == (
        200,
        {
            "pergunta": CONSULTA,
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


def test_modelo_de_recuperacao_inativo_prevalece_sobre_o_filtro_vazio(
    corpus_bge, cliente_api, cliente_falso, db
):
    pedidos = cliente_falso()
    _executar(db, "UPDATE modelo_emb SET disponivel = false WHERE slug = 'bge-m3'")

    assert _pedir(cliente_api, "/perguntar", area="Não existe") == (
        503,
        {"detail": "modelo de recuperação indisponível"},
    )
    assert pedidos == []


@pytest.mark.parametrize("campo", ["rerank", "modo", "modelo", "k", "subtema", "filtros"])
def test_perguntar_ainda_recusa_campo_desconhecido(banco_fora, cliente_api, campo):
    status, corpo = _pedir(cliente_api, "/perguntar", area="Licitação", **{campo: None})

    assert status == 422
    assert [erro["loc"] for erro in corpo["detail"]] == [["body", campo]]


# GET /filtros


def test_filtros_traz_valores_distintos_em_ordem_e_os_anos_extremos(corpus_mini, cliente_api):
    assert _get(cliente_api, "/filtros") == (
        200,
        {"areas": AREAS, "temas": TEMAS, "ano_min": 2018, "ano_max": 2024},
    )


def test_filtros_ignora_nulos(corpus_mini, cliente_api, db):
    # Competência e Jurisdição só existem no 10030.
    _executar(
        db,
        "UPDATE documento SET area = NULL, tema = NULL WHERE id = '10030'; "
        "UPDATE documento SET anoacordao = NULL WHERE id <> '10001'",
    )
    status, corpo = _get(cliente_api, "/filtros")
    assert (status, corpo["areas"]) == (200, [a for a in AREAS if a != "Competência"])
    assert corpo["temas"] == [t for t in TEMAS if t != "Jurisdição"]
    assert (corpo["ano_min"], corpo["ano_max"]) == (2019, 2019)

    _executar(db, "UPDATE documento SET area = NULL, tema = NULL, anoacordao = NULL")
    vazio = {"areas": [], "temas": [], "ano_min": None, "ano_max": None}
    assert _get(cliente_api, "/filtros") == (200, vazio)


# GET /modelos


def test_modelos_lista_todos_na_ordem_do_registro(corpus_bge, cliente_api):
    assert _get(cliente_api, "/modelos") == (
        200,
        [
            {"slug": "e5-base", "exige_chave": False, "disponivel": True},
            {"slug": "bge-m3", "exige_chave": False, "disponivel": True},
            {"slug": "jina", "exige_chave": True, "disponivel": False},  # nunca ingerido
        ],
    )


INATIVO = "UPDATE modelo_emb SET disponivel = false WHERE slug = '{}'"
OUTRA_IDENTIDADE = (
    "UPDATE modelo_emb SET identidade = jsonb_set(identidade, '{{modelo_id}}', '\"outro\"') "
    "WHERE slug = '{}'"
)


@pytest.mark.parametrize(
    ("slug", "sql"),
    [
        ("bge-m3", INATIVO),
        ("bge-m3", "DROP TABLE emb_bge_m3"),
        ("bge-m3", "DELETE FROM modelo_emb WHERE slug = '{}'"),
        ("bge-m3", OUTRA_IDENTIDADE),
        ("jina", INATIVO),
        ("jina", "DROP TABLE emb_jina"),
        ("jina", OUTRA_IDENTIDADE),
    ],
)
def test_cada_causa_no_banco_tira_so_o_modelo_atingido(jina_publicada, cliente_api, db, slug, sql):
    todos = {"e5-base": True, "bge-m3": True, "jina": True}
    assert _disponiveis(cliente_api) == todos

    _executar(db, sql.format(slug))

    assert _disponiveis(cliente_api) == todos | {slug: False}


@pytest.mark.parametrize(
    ("variavel", "valor"),
    [
        ("JINA_API_KEY", None),
        ("JINA_API_KEY", "chave com espaço"),
        ("JINA_MODEL", None),
        ("JINA_MODEL", "jina-b"),
    ],
)
def test_cada_causa_no_ambiente_tira_so_a_jina(
    jina_publicada, cliente_api, monkeypatch, variavel, valor
):
    assert _disponiveis(cliente_api)["jina"] is True

    if valor is None:
        monkeypatch.delenv(variavel)
    else:
        monkeypatch.setenv(variavel, valor)

    assert _disponiveis(cliente_api) == {"e5-base": True, "bge-m3": True, "jina": False}


def test_registro_inativo_conserva_a_identidade_e_volta_sem_reiniciar(corpus_bge, cliente_api, db):
    sql = text("SELECT identidade FROM modelo_emb WHERE slug = 'bge-m3'")
    with db.connect() as conn:
        antes = conn.scalar(sql)
    _executar(db, INATIVO.format("bge-m3"))

    assert _disponiveis(cliente_api)["bge-m3"] is False
    with db.connect() as conn:
        assert conn.scalar(sql) == antes is not None

    _executar(db, "UPDATE modelo_emb SET disponivel = true WHERE slug = 'bge-m3'")
    assert _disponiveis(cliente_api)["bge-m3"] is True


def test_lexical_com_filtro_continua_sem_nenhum_modelo(corpus_bge, cliente_api, db):
    _executar(db, "UPDATE modelo_emb SET disponivel = false; DROP TABLE emb_bge_m3")

    assert _disponiveis(cliente_api) == {"e5-base": False, "bge-m3": False, "jina": False}
    status, corpo = _pedir(cliente_api, "/buscar", modo="lexical", tema="Dispensa")
    assert (status, _ids(corpo)) == (200, ["10005"])


# Estado atual do banco, na mesma instância da API


def test_rotas_acompanham_a_ingestao_sem_reiniciar(sem_esquema, mini, cliente_api, db):
    for rota in ("/filtros", "/modelos"):
        assert _get(cliente_api, rota) == SEM_DADOS
    with db.begin() as conn:
        db_mod.criar_esquema(conn)
    for rota in ("/filtros", "/modelos"):  # tabelas vazias
        assert _get(cliente_api, rota) == SEM_DADOS

    ingestao.ingerir()
    assert _get(cliente_api, "/filtros")[1]["areas"] == AREAS
    assert _disponiveis(cliente_api) == {"e5-base": True, "bge-m3": False, "jina": False}

    ingestao.ingerir(["bge-m3"])
    assert _disponiveis(cliente_api) == {"e5-base": True, "bge-m3": True, "jina": False}

    caminho = mini.raw / "doc.csv"
    docs = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    novos = ["Enunciado alterado.", "Água", "Tema novo", "2025.0"]
    docs.loc[docs.KEY == "10001", ["ENUNCIADO", "AREA", "TEMA", "ANOACORDAO"]] = novos
    docs.to_csv(caminho, index=False)
    ingestao.ingerir(["e5-base"])  # o bge-m3 fica sem o vetor do trecho alterado

    assert _get(cliente_api, "/filtros") == (
        200,
        {
            "areas": ["Água", *AREAS],
            "temas": [*TEMAS[:-1], "Tema novo", TEMAS[-1]],
            "ano_min": 2018,
            "ano_max": 2025,
        },
    )
    assert _disponiveis(cliente_api) == {"e5-base": True, "bge-m3": False, "jina": False}


@pytest.mark.parametrize(
    ("rota", "sql"),
    [
        ("/filtros", "UPDATE documento SET area = 'Outra', anoacordao = 1"),
        ("/modelos", "UPDATE modelo_emb SET disponivel = false"),
    ],
)
def test_mudanca_no_meio_da_requisicao_so_aparece_na_seguinte(
    corpus_bge, cliente_api, db, monkeypatch, rota, sql
):
    antes, tem_corpus = _get(cliente_api, rota), db_mod.tem_corpus

    def mudar_depois_da_checagem(conn):
        tem = tem_corpus(conn)
        _executar(db, sql)
        return tem

    monkeypatch.setattr(db_mod, "tem_corpus", mudar_depois_da_checagem)

    assert _get(cliente_api, rota) == antes
    assert _get(cliente_api, rota) != antes


@pytest.mark.parametrize("rota", ["/filtros", "/modelos"])
def test_banco_fora_do_ar_da_503(banco_fora, cliente_api, rota):
    assert _get(cliente_api, rota) == BANCO_FORA


# OpenAPI


def test_openapi_descreve_os_filtros_e_as_rotas_novas(cliente_api):
    esquema = cliente_api.get("/openapi.json").json()
    componentes, caminhos = esquema["components"]["schemas"], esquema["paths"]
    na_busca = {p["name"]: p["schema"] for p in caminhos["/buscar"]["get"]["parameters"]}
    for campos in (na_busca, componentes["Pergunta"]["properties"]):
        for nome in ("area", "tema"):
            valor, nulo = campos[nome]["anyOf"]
            assert (valor["type"], valor["maxLength"], nulo["type"]) == ("string", 500, "null")
            assert "GET /filtros" in campos[nome]["description"]
        for nome in ("ano_de", "ano_ate"):
            valor, nulo = campos[nome]["anyOf"]
            assert (valor["type"], valor["minimum"], valor["maximum"]) == ("integer", 1, 9999)
            assert "inclusivo" in campos[nome]["description"]
    for exemplo in componentes["Pergunta"]["examples"]:
        api.Pergunta.model_validate(exemplo)

    for rota, modelo in (("/filtros", api.ValoresFiltros), ("/modelos", api.ModeloRegistrado)):
        respostas = caminhos[rota]["get"]["responses"]
        assert respostas["503"]["content"]["application/json"]["example"] == SEM_DADOS[1]
        modelo.model_validate(componentes[modelo.__name__]["examples"][0])
