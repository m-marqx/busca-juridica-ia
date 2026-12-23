import csv
import time

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import exc, text

from projeto_b import api, avaliacao, busca, config, ingestao, rerank
from projeto_b.__main__ import main
from projeto_b.busca import Filtros, Resultado

pytestmark = pytest.mark.integration

CONSULTA = "licitação contrato"


class CrossEncoderFalso:
    """Score conhecido por enunciado (0 nos demais); guarda os pares de cada chamada."""

    def __init__(self, scores=None):
        self.scores = scores or {}
        self.chamadas = []

    def predict(self, pares):
        self.chamadas.append(pares)
        return np.array(
            [self.scores.get(texto.split("\n\n")[0], 0.0) for _, texto in pares], dtype=np.float32
        )


@pytest.fixture
def usar(monkeypatch):
    """Põe um cross-encoder falso no lugar do real; sem ele, a fixture mini proíbe a carga."""

    def usar(scores=None):
        falso = CrossEncoderFalso(scores)
        monkeypatch.setattr(rerank, "_modelo", lambda: falso)
        return falso

    return usar


@pytest.fixture
def sem_modelo(monkeypatch):
    """Cross-encoder que não carrega; devolve as tentativas."""
    tentativas = []

    def falhar():
        tentativas.append(1)
        raise rerank.RerankIndisponivel("não foi possível carregar 'modelo-ficticio': sem rede")

    monkeypatch.setattr(rerank, "_modelo", falhar)
    return tentativas


def _documentos(db) -> dict:
    with db.connect() as conn:
        linhas = conn.execute(text("SELECT id, enunciado, excerto FROM documento")).all()
    return {doc.id: doc for doc in linhas}


def _texto(doc) -> str:
    return f"{doc.enunciado}\n\n{doc.excerto}"


def _hibrida(db, consulta=CONSULTA, **kw):
    with db.connect() as conn:
        return busca.hibrida(conn, consulta, "e5-base", **kw)


def _ids(resultados):
    return [r.documento_id for r in resultados]


# Busca


ELEGIVEIS = Filtros(area="Transporte Fictício", ano_de=2001)


@pytest.fixture
def elegiveis_51(corpus_mini, db):
    """51 documentos que satisfazem ELEGIVEIS; um terço deles também está na lista lexical."""
    ids = [str(20001 + i) for i in range(51)]
    with db.begin() as conn:
        for i, id_ in enumerate(ids):
            enunciado = f"Item fictício {id_}" + (" de licitação" if i % 3 == 0 else "")
            conn.execute(
                text(
                    "INSERT INTO documento (id, area, anoacordao, enunciado, excerto) "
                    "VALUES (:id, :area, 2001, :enunciado, :excerto)"
                ),
                {
                    "id": id_,
                    "area": ELEGIVEIS.area,
                    "enunciado": enunciado,
                    "excerto": f"Trecho {i}",
                },
            )
            conn.execute(
                text("INSERT INTO trecho VALUES (:t, :id, 0, :enunciado, 1)"),
                {"t": f"{id_}:0", "id": id_, "enunciado": enunciado},
            )
            conn.execute(
                text("INSERT INTO emb_e5_base VALUES (:t, :vetor)"),
                {"t": f"{id_}:0", "vetor": corpus_mini.vetor(enunciado)},
            )
        # Elegível pela área, mas de um ano antes: só o filtro de ano o deixa de fora.
        conn.execute(
            text(
                "INSERT INTO documento (id, area, anoacordao, enunciado) "
                "VALUES ('19999', :area, 2000, 'licitação contrato')"
            ),
            {"area": ELEGIVEIS.area},
        )
    return ids


def test_k_1_com_filtros_reordena_os_50_primeiros_do_rrf_e_deixa_o_51_fora(elegiveis_51, db, usar):
    fusao = _ids(_hibrida(db, k=100, filtros=ELEGIVEIS))
    assert sorted(fusao) == elegiveis_51 != fusao
    docs = _documentos(db)
    falso = usar({docs[fusao[49]].enunciado: 9.0, docs[fusao[50]].enunciado: 99.0})

    um = _hibrida(db, k=1, filtros=ELEGIVEIS, rerank=True)
    todos = _hibrida(db, k=100, filtros=ELEGIVEIS, rerank=True)

    assert um == [Resultado(fusao[49], 9.0, 1)]
    assert falso.chamadas == [[(CONSULTA, _texto(docs[id_])) for id_ in fusao[:50]]] * 2
    # Os 49 com score 0 seguem o id; o 51º não volta nem quando sobra lugar.
    assert todos == um + [Resultado(id_, 0.0, i) for i, id_ in enumerate(sorted(fusao[:49]), 2)]


def test_menos_de_50_reordena_so_os_que_existem(corpus_mini, db, usar):
    fusao = _ids(_hibrida(db, k=100))
    assert len(fusao) == 30
    docs = _documentos(db)
    falso = usar({docs[id_].enunciado: i for i, id_ in enumerate(fusao)})
    # 10020 e 10021 têm o mesmo enunciado, logo o mesmo score: o empate segue o id.
    esperado = sorted(fusao, key=lambda id_: (-falso.scores[docs[id_].enunciado], id_))

    res = _hibrida(db, k=100, rerank=True)

    assert res == [
        Resultado(id_, falso.scores[docs[id_].enunciado], i) for i, id_ in enumerate(esperado, 1)
    ]
    (pares,) = falso.chamadas
    enunciados = [texto.split("\n\n")[0] for _, texto in pares]
    assert enunciados == [docs[id_].enunciado for id_ in fusao]


def test_lista_vazia_nao_carrega_o_modelo(corpus_mini, db, sem_modelo):
    assert _hibrida(db, filtros=Filtros(area="Área que não existe"), rerank=True) == []
    assert busca.hibrida(None, "  ", "e5-base", rerank=True) == []  # nem usa a conexão
    assert sem_modelo == []


# API


ERRO_MODO = (
    422,
    {"detail": [{"loc": ["query", "rerank"], "msg": "rerank=true exige modo=hibrida"}]},
)


def _get(cliente, **params) -> tuple[int, dict]:
    r = cliente.get("/buscar", params={"q": CONSULTA, "modelo": "e5-base"} | params)
    return r.status_code, r.json()


def test_api_hibrida_com_rerank_devolve_a_ordem_e_o_score_do_cross_encoder(
    elegiveis_51, cliente_api, db, usar
):
    fusao = _ids(_hibrida(db, k=100, filtros=ELEGIVEIS))
    docs = _documentos(db)
    falso = usar({docs[fusao[49]].enunciado: -0.5, docs[fusao[50]].enunciado: 99.0})
    falso.scores |= {docs[id_].enunciado: -2.0 for id_ in fusao[:49]}
    filtros = {"area": ELEGIVEIS.area, "ano_de": ELEGIVEIS.ano_de}

    status, corpo = _get(cliente_api, modo="hibrida", rerank="true", k=1, **filtros)

    assert status == 200
    assert (corpo["modo"], corpo["modelo"], corpo["rerank"]) == ("hibrida", "e5-base", True)
    (unico,) = corpo["resultados"]
    assert (unico["documento_id"], unico["score"], unico["posicao"]) == (fusao[49], -0.5, 1)
    assert [len(pares) for pares in falso.chamadas] == [50]


@pytest.mark.parametrize("parametros", [{}, {"rerank": "false"}])
@pytest.mark.parametrize("modo", ["lexical", "densa", "hibrida"])
def test_api_sem_rerank_nao_reordena_nem_carrega_o_modelo(
    corpus_mini, cliente_api, db, sem_modelo, modo, parametros
):
    status, corpo = _get(cliente_api, modo=modo, **parametros)

    assert (status, corpo["modo"], corpo["rerank"]) == (200, modo, False)
    modelo = () if modo == "lexical" else ("e5-base",)
    with db.connect() as conn:
        achados = getattr(busca, modo)(conn, CONSULTA, *modelo)
    devolvidos = [(r["documento_id"], r["score"], r["posicao"]) for r in corpo["resultados"]]
    assert devolvidos == achados != []
    assert sem_modelo == []


@pytest.fixture
def banco_fora(cliente_api, monkeypatch):
    """Qualquer conexão falha: um 422 prova que o pedido foi recusado antes do banco."""

    def connect():
        raise exc.OperationalError("SELECT 1", {}, Exception("banco fora"))

    monkeypatch.setattr(api.app.state.engine, "connect", connect)


def test_api_rerank_com_o_modo_omitido_da_422(cliente_api, banco_fora, sem_modelo):
    assert _get(cliente_api, rerank="true") == ERRO_MODO
    assert sem_modelo == []


@pytest.mark.parametrize("modo", ["densa", "lexical"])
def test_api_rerank_fora_da_hibrida_da_422(cliente_api, banco_fora, sem_modelo, modo):
    assert _get(cliente_api, rerank="true", modo=modo) == ERRO_MODO
    assert sem_modelo == []


def test_api_latencia_inclui_o_rerank(corpus_mini, cliente_api, usar, monkeypatch):
    falso = usar()
    predict = falso.predict

    def lento(pares):
        time.sleep(0.1)
        return predict(pares)

    monkeypatch.setattr(falso, "predict", lento)

    _, corpo = _get(cliente_api, modo="hibrida", rerank="true")

    assert corpo["latencia_ms"] >= 95


def test_api_cross_encoder_indisponivel_da_503_so_com_rerank(corpus_mini, cliente_api, sem_modelo):
    esperado = (503, {"detail": "modelo de rerank indisponível"})
    assert _get(cliente_api, modo="hibrida", rerank="true") == esperado
    assert sem_modelo == [1]

    for modo in ("hibrida", "densa", "lexical"):
        status, corpo = _get(cliente_api, modo=modo)
        assert (status, corpo["rerank"], corpo["resultados"] != []) == (200, False, True)
    assert sem_modelo == [1]


def test_openapi_descreve_o_rerank(cliente_api):
    operacao = cliente_api.get("/openapi.json").json()["paths"]["/buscar"]["get"]
    (parametro,) = [p for p in operacao["parameters"] if p["name"] == "rerank"]

    assert (parametro["schema"]["type"], parametro["schema"]["default"]) == ("boolean", False)
    assert "modo=hibrida" in parametro["description"]
    assert "rerank=true" in operacao["responses"]["422"]["description"]
    assert "modelo de rerank indisponível" in operacao["responses"]["503"]["description"]


# Avaliação


GRUPOS = {"G1": ["1", "2"], "G2": ["51", "52"], "G3": ["101", "102"]}
ARQUIVOS = ["avisos.txt", "comparacao.md", "latencia.csv", "metricas.csv"]
COM_RERANK = ["hibrida+rerank", "e5-base"]


def _pasta():
    return config.DATA_DIR / "resultados"


def _ler(nome) -> str:
    return (_pasta() / nome).read_bytes().decode("utf-8")


def _linhas(nome) -> list[list[str]]:
    return list(csv.reader(_ler(nome).splitlines()))


def _secao() -> list[str]:
    """Linhas de comparacao.md a partir do título da seção do rerank."""
    linhas = _ler("comparacao.md").splitlines()
    return linhas[linhas.index("## Efeito do rerank por grupo") :]


# Consulta -> documentos da híbrida (sem, com rerank). "x" não tem julgamento.
RANKINGS = {
    "1": (["10005", "10004", "10001"], ["10005", "10004", "10001"]),
    "2": ([], ["10003", "10008"]),
    "51": (["10020", "10021", "10023"], ["10020", "10021", "10023"]),
    "52": (["10026", "10027", "10018"], []),
    "101": (["10005", "x1", "x2", "10004"], ["x1", "10005", "10004"]),
    "102": ([], []),
}
# Consulta -> tempo da híbrida em ms (sem, com rerank).
TEMPOS = {
    "1": (10, 300),
    "2": (20, 100),
    "51": (40, 30),
    "52": (60, 50),
    "101": (7.004, 9.006),
    "102": (7.004, 9.006),
}


@pytest.fixture
def sintetica(corpus_bge, db, monkeypatch):
    """Híbrida do e5-base com rankings e tempos tabelados; devolve `rodar(rerank)` e as chamadas.

    Só as buscas da híbrida avançam o relógio, e as do aquecimento custam 1000 s cada uma.
    """
    with db.connect() as conn:
        id_de = {t: i for i, t in conn.execute(text("SELECT id, texto FROM consulta"))}
    agora, chamadas = 0.0, []

    # Sem **kwargs: pedir filtros ou outro dispositivo na medição seria um erro.
    def hibrida(conn, consulta, modelo, k, rerank=False):
        nonlocal agora
        assert k == 10
        id_ = id_de[consulta]
        aquecendo = (modelo, rerank, id_) not in chamadas
        chamadas.append((modelo, rerank, id_))
        ms = TEMPOS[id_][rerank] if modelo == "e5-base" else 5000
        agora += 1000 if aquecendo else ms / 1000
        docs = RANKINGS[id_][rerank] if modelo == "e5-base" else []
        return [Resultado(d, 1.0, i) for i, d in enumerate(docs, 1)]

    monkeypatch.setattr(busca, "hibrida", hibrida)

    def rodar(com_rerank):
        chamadas.clear()
        avaliacao.avaliar(modelos=["e5-base", "bge-m3"], relogio=lambda: agora, rerank=com_rerank)
        return list(chamadas)

    return rodar


def test_diferencas_por_grupo_com_tempos_e_rankings_conhecidos(sintetica, usar):
    usar()

    chamadas = sintetica(True)

    ids = [id_ for grupo in GRUPOS.values() for id_ in grupo]
    assert chamadas == [
        (modelo, com_rerank, id_)
        for modelo, com_rerank in [("e5-base", False), ("bge-m3", False), ("e5-base", True)]
        for id_ in ids * 2  # aquecimento e medição, na mesma ordem nos dois modos
    ]
    assert _ler("latencia_por_grupo.csv") == (
        "modo,modelo,grupo,n,p50_ms,p95_ms\n"
        "hibrida,e5-base,G1,2,15.0,19.5\n"
        "hibrida,e5-base,G2,2,50.0,59.0\n"
        "hibrida,e5-base,G3,2,7.0,7.0\n"
        "hibrida+rerank,e5-base,G1,2,200.0,290.0\n"
        "hibrida+rerank,e5-base,G2,2,40.0,49.0\n"
        "hibrida+rerank,e5-base,G3,2,9.01,9.01\n"
    )
    ndcg = {(r[0], r[2]): r[7] for r in _linhas("metricas.csv")[1:] if r[1] == "e5-base"}
    assert [ndcg["hibrida", g] for g in GRUPOS] == ["50.0", "100.0", "47.2"]
    assert [ndcg["hibrida+rerank", g] for g in GRUPOS] == ["100.0", "50.0", "33.0"]
    # No G3, as diferenças sem arredondar antes seriam -14.3 e +2.00: não bateriam com os arquivos.
    secao = _secao()
    assert [linha for linha in secao if linha.startswith("|")] == [
        "| grupo | diferença de nDCG@10 | diferença de p95 (ms) |",
        "| --- | ---: | ---: |",
        "| G1 | +50.0 | +270.50 |",
        "| G2 | -50.0 | -10.00 |",
        "| G3 | -14.2 | +2.01 |",
    ]
    texto = " ".join(secao)
    assert "`e5-base`" in texto and "a busca densa com `bge-m3`, sem rerank" in texto


def test_rerank_acrescenta_linhas_no_fim_e_preserva_a_grade_base(sintetica, usar):
    sintetica(False)
    base = {nome: _ler(nome) for nome in ARQUIVOS}
    assert len(_linhas("metricas.csv")) == 1 + 18

    usar()
    sintetica(True)

    metricas, latencias = _linhas("metricas.csv"), _linhas("latencia.csv")
    assert [r[:4] for r in metricas[19:]] == [[*COM_RERANK, g, "2"] for g in GRUPOS]
    assert latencias[7:] == [[*COM_RERANK, "6", "40.0", "250.0"]]
    assert _ler("metricas.csv").startswith(base["metricas.csv"])
    assert _ler("latencia.csv").startswith(base["latencia.csv"])
    assert _ler("avisos.txt") == base["avisos.txt"]
    antes, linha, depois = _ler("comparacao.md").partition(
        "| projeto | hibrida+rerank | e5-base | 100.0 | 50.0 | 33.0 |\n"
    )
    assert linha
    assert antes + depois.partition("\n## ")[0] == base["comparacao.md"]


ANTES = {
    "avisos.txt": "102\tG3\n",
    "comparacao.md": """# nDCG@10 por grupo: projeto e artigo

Valores de nDCG@10 × 100 (de 0 a 100), média das consultas de cada grupo.

Linhas `artigo`: JurisTCU, [arXiv:2503.08379v2](https://arxiv.org/abs/2503.08379v2), \
Tabelas 5 (G1), 6 (G2) e 7 (G3).

| origem | método | modelo | G1 | G2 | G3 |
| --- | --- | --- | ---: | ---: | ---: |
| projeto | lexical | - | 89.9 | 93.5 | 24.8 |
| projeto | bm25 | - | 91.3 | 100.0 | 41.3 |
| projeto | densa | e5-base | 22.4 | 10.5 | 0.0 |
| projeto | hibrida | e5-base | 87.1 | 66.8 | 0.0 |
| artigo | A | - | 46.0 |  |  |
""",
    "latencia.csv": """modo,modelo,n,p50_ms,p95_ms
lexical,-,6,0.0,0.0
bm25,-,6,0.0,0.0
densa,e5-base,6,0.0,0.0
hibrida,e5-base,6,0.0,0.0
""",
    "metricas.csv": """modo,modelo,grupo,n_consultas,P@10,R@10,MRR@10,nDCG@10,Judged@10
lexical,-,G1,2,20.0,75.0,100.0,89.9,71.4
lexical,-,G2,2,30.0,100.0,100.0,93.5,41.7
lexical,-,G3,2,10.0,100.0,16.7,24.8,20.0
bm25,-,G1,2,20.0,75.0,100.0,91.3,71.4
bm25,-,G2,2,30.0,100.0,100.0,100.0,66.7
bm25,-,G3,2,5.0,50.0,50.0,41.3,18.3
densa,e5-base,G1,2,10.0,41.7,12.1,22.4,15.0
densa,e5-base,G2,2,5.0,16.7,16.7,10.5,10.0
densa,e5-base,G3,2,0.0,0.0,0.0,0.0,10.0
hibrida,e5-base,G1,2,20.0,75.0,100.0,87.1,25.0
hibrida,e5-base,G2,2,30.0,100.0,66.7,66.8,30.0
hibrida,e5-base,G3,2,0.0,0.0,0.0,0.0,10.0
""",
}


def test_sem_a_opcao_os_arquivos_sao_os_de_antes(corpus_mini, sem_modelo):
    # ANTES foi gravado pelo código anterior à opção, com os mesmos dados e o mesmo relógio.
    (config.RESULTS_DIR / "artigo.csv").write_text(
        "metodo,grupo,metrica,valor\nA,G1,nDCG@10,46.0\n", encoding="utf-8"
    )

    avaliacao.avaliar(modelos=["e5-base"], relogio=lambda: 0)

    assert sorted(p.name for p in _pasta().glob("*")) == [*ARQUIVOS, "truncamento_e5-base.csv"]
    assert {nome: _ler(nome) for nome in ARQUIVOS} == ANTES
    assert sem_modelo == []


def test_cli_mede_o_rerank_real_so_com_a_opcao(corpus_mini, db, usar):
    docs = _documentos(db)
    falso = usar({doc.enunciado: i % 7 for i, doc in enumerate(docs.values())})

    assert main(["avaliar", "--modelos", "e5-base"]) == 0
    assert falso.chamadas == []
    assert not (_pasta() / "latencia_por_grupo.csv").exists()

    assert main(["avaliar", "--modelos", "e5-base", "--rerank"]) == 0
    assert len(falso.chamadas) == 12  # 6 consultas, no aquecimento e na medição
    linhas = _linhas("metricas.csv")
    with db.connect() as conn:
        qrels = pd.read_sql(text("SELECT consulta_id, documento_id, nota FROM qrel"), conn)
        textos = dict(conn.execute(text("SELECT id, texto FROM consulta")).all())
        for grupo, linha in zip(GRUPOS, linhas[-3:], strict=True):
            rankings = {
                c: busca.hibrida(conn, textos[c], "e5-base", k=10, rerank=True)
                for c in GRUPOS[grupo]
            }
            esperado = avaliacao.metricas(rankings, qrels)
            assert linha[:4] == [*COM_RERANK, grupo, "2"]
            assert [float(v) for v in linha[4:]] == [round(esperado[m], 1) for m in linhas[0][4:]]


@pytest.fixture
def anteriores(corpus_mini):
    """Arquivos de uma rodada anterior; devolve a conferência de que nada foi gravado."""
    nomes = [*ARQUIVOS, "latencia_por_grupo.csv"]
    for nome in nomes:
        (_pasta() / nome).write_bytes(b"anterior")

    def conferir():
        assert [(_pasta() / nome).read_bytes() for nome in nomes] == [b"anterior"] * 5

    return conferir


@pytest.fixture
def medicoes(monkeypatch):
    """Quantas vezes algo foi medido."""
    feitas, medir = [], avaliacao._medir

    def espiar(*args, **kwargs):
        feitas.append(1)
        return medir(*args, **kwargs)

    monkeypatch.setattr(avaliacao, "_medir", espiar)
    return feitas


@pytest.mark.parametrize(("chamada", "modo"), [(4, "hibrida"), (5, "hibrida+rerank")])
@pytest.mark.parametrize(
    "trocar",
    [{"2": None}, {"51": None, "52": None}, {"2": "outra"}],
    ids=["falta_uma", "falta_um_grupo", "outro_id"],
)
def test_consultas_desencontradas_nao_publicam_nada(
    anteriores, usar, monkeypatch, capsys, chamada, modo, trocar
):
    usar()
    medir, feitas = avaliacao._medir, []

    def adulterada(*args, **kwargs):
        rankings, tempos = medir(*args, **kwargs)
        feitas.append(1)
        if len(feitas) != chamada:
            return rankings, tempos
        pares = [
            (trocar.get(c, c), r, t) for (c, r), t in zip(rankings.items(), tempos, strict=True)
        ]
        pares = [par for par in pares if par[0]]
        return {c: r for c, r, _ in pares}, [t for *_, t in pares]

    monkeypatch.setattr(avaliacao, "_medir", adulterada)

    assert main(["avaliar", "--modelos", "e5-base", "--rerank"]) == 1

    assert capsys.readouterr().err == (
        f"--rerank: {modo} e5-base não foi medido nas mesmas consultas da rodada; "
        "nada foi gravado\n"
    )
    anteriores()


@pytest.mark.parametrize("grupo", ["G1", "G2", "G3"])
def test_grupo_ausente_falha_antes_de_medir(anteriores, medicoes, db, usar, capsys, grupo):
    usar()
    with db.begin() as conn:
        conn.execute(text("DELETE FROM qrel WHERE consulta_id = ANY(:ids)"), {"ids": GRUPOS[grupo]})
        conn.execute(text("DELETE FROM consulta WHERE grupo = :g"), {"g": grupo})

    assert main(["avaliar", "--modelos", "e5-base", "--rerank"]) == 1

    assert capsys.readouterr().err == f"--rerank: nenhuma consulta no banco para {grupo}\n"
    assert medicoes == []
    anteriores()


@pytest.mark.parametrize(
    ("escolhidos", "sql"),
    [
        ("bge-m3", "SELECT 1"),
        ("e5-base,bge-m3", "UPDATE modelo_emb SET disponivel = false WHERE slug = 'e5-base'"),
    ],
    ids=["fora_de_modelos", "indisponivel_no_banco"],
)
def test_sem_o_e5_base_falha_antes_de_medir(
    anteriores, medicoes, db, sem_modelo, capsys, escolhidos, sql
):
    ingestao.ingerir(["bge-m3"])
    with db.begin() as conn:
        conn.exec_driver_sql(sql)
    capsys.readouterr()

    assert main(["avaliar", "--modelos", escolhidos, "--rerank", "--hnsw"]) == 1

    assert capsys.readouterr().err == (
        "--rerank exige o modelo e5-base na rodada: inclua-o em --modelos e confira se está "
        "ingerido no banco\n"
    )
    assert medicoes == sem_modelo == []
    anteriores()


def test_cross_encoder_indisponivel_falha_antes_de_medir(anteriores, medicoes, sem_modelo, capsys):
    assert main(["avaliar", "--modelos", "e5-base", "--rerank", "--hnsw"]) == 1

    erro = "não foi possível carregar 'modelo-ficticio': sem rede\n"
    assert capsys.readouterr().err == erro
    assert medicoes == []
    anteriores()
