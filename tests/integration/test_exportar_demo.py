import json
import shutil
import subprocess
from datetime import datetime

import pandas as pd
import pytest
from sqlalchemy import text

from projeto_b import avaliacao, config, dados, demo, rag
from projeto_b.__main__ import main

pytestmark = pytest.mark.integration

COMMIT = "a" * 40
QRELS = "SELECT consulta_id, documento_id, nota FROM qrel"
FORA = [f"fora-{n:02d}" for n in range(1, 11)]


def _arquivo():
    return config.DATA_DIR / "resultados" / "juristcu.json"


def _jsonl():
    return config.DATA_DIR / "revisoes" / "rag" / "rag_respostas.jsonl"


def _mudar_respostas(mudar):
    respostas = [json.loads(linha) for linha in _jsonl().read_text("utf-8").splitlines()]
    mudar(respostas)
    linhas = [json.dumps(r, ensure_ascii=False) + "\n" for r in respostas]
    _jsonl().write_text("".join(linhas), encoding="utf-8")


def _buscar(db, modo, modelo):
    with db.connect() as conn:
        consultas = conn.execute(text("SELECT id, texto FROM consulta")).all()
        buscar = avaliacao._buscador(conn, modo, modelo)
        return {c.id: buscar(c.texto) for c in consultas}


def _palavras(n):
    return " ".join(f"p{i}" for i in range(n))


@pytest.fixture
def publicado(corpus_bge, db, cliente_falso, monkeypatch):
    """Mini-corpus com métricas e respostas "publicadas" em results/, e a densa e o BM25 vencendo
    uma consulta de cada grupo. Depois disso, o LLM fica sem respostas: outra chamada falha.

    Devolve os ids de três acórdãos com excerto de 301 palavras, de 300 e nulo."""
    densa = _buscar(db, "densa", "bge-m3")
    ids = [r.documento_id for r in densa["1"][:3]]
    excertos = dict(zip(ids, (_palavras(301), _palavras(300), None), strict=True))
    with db.begin() as conn:
        for id_, excerto in excertos.items():
            sql = text("UPDATE documento SET excerto = :e WHERE id = :id")
            conn.execute(sql, {"e": excerto, "id": id_})
    bm25 = _buscar(db, "bm25", "-")
    with db.begin() as conn:
        for a, b in (("1", "2"), ("51", "52"), ("101", "102")):
            conn.execute(text("DELETE FROM qrel WHERE consulta_id IN (:a, :b)"), {"a": a, "b": b})
            for consulta, vence, perde in ((a, densa, bm25), (b, bm25, densa)):
                no_outro = {r.documento_id: r.posicao for r in perde[consulta]}
                certo = next(
                    r.documento_id
                    for r in vence[consulta]
                    if no_outro.get(r.documento_id, 99) > r.posicao
                )
                zero = next(r.documento_id for r in densa[consulta] if r.documento_id != certo)
                for id_, nota in ((certo, 3), (zero, 0)):
                    conn.execute(
                        text("INSERT INTO qrel VALUES (:c, :d, :n)"),
                        {"c": consulta, "d": id_, "n": nota},
                    )
    cliente_falso("Uma [1]. Outra [3].", "Só [2].", *[rag.RECUSA] * 10)
    monkeypatch.setattr(demo, "MODELO_LLM", "teste/principal:free")
    monkeypatch.setattr(demo, "_commit", lambda: COMMIT)
    assert main(["avaliar", "--modelos", "bge-m3"]) == 0
    assert main(["avaliar-rag"]) == 0
    for nome in ("metricas.csv", "rag_metricas.csv"):
        shutil.copy(config.DATA_DIR / "resultados" / nome, config.RESULTS_DIR)
    # O comando não pode depender da chave nem do cache do LLM.
    monkeypatch.delenv("OPENROUTER_API_KEY")
    monkeypatch.delenv("OPENROUTER_MODEL")
    shutil.rmtree(config.DATA_DIR / "cache" / "llm")
    return list(excertos)


def _exportar():
    assert main(["exportar-demo"]) == 0
    return json.loads(_arquivo().read_text(encoding="utf-8"))


def test_exporta_as_buscas_com_as_notas_do_gabarito(publicado, db):
    exportado = _exportar()

    with db.connect() as conn:
        consultas = conn.execute(text("SELECT id, grupo, texto FROM consulta")).all()
        notas = {(q.consulta_id, q.documento_id): q.nota for q in conn.execute(text(QRELS))}
        qrels = pd.read_sql(text(QRELS), conn)
    assert [c["id"] for c in exportado["consultas"]] == ["1", "2", "51", "52", "101", "102"]
    assert {(c["id"], c["grupo"], c["texto"]) for c in exportado["consultas"]} == {
        tuple(c) for c in consultas
    }
    vistas = set()
    for nome, par in (("densa", ("densa", "bge-m3")), ("bm25", ("bm25", "-"))):
        rankings = _buscar(db, *par)
        for c in exportado["consultas"]:
            esperados = [
                {
                    "documento_id": r.documento_id,
                    "posicao": n,
                    "score": round(r.score, 4),
                    "nota": notas.get((c["id"], r.documento_id)),
                }
                for n, r in enumerate(rankings[c["id"]], 1)
            ]
            assert c[nome]["resultados"] == esperados
            ndcg = avaliacao.metricas({c["id"]: rankings[c["id"]]}, qrels)["nDCG@10"]
            assert c[nome]["ndcg10"] == round(ndcg, 1)
            vistas |= {r["nota"] for r in esperados}
    assert vistas == {3, 0, None}  # nota 0 não vira "não julgado"
    assert {(c["id"], d): n for c in exportado["consultas"] for d, n in c["gabarito"].items()} == (
        notas
    )


def test_guarda_cada_acordao_usado_uma_vez_so_com_os_campos_do_cartao(publicado, db, mini):
    exportado = _exportar()

    documentos = exportado["documentos"]
    usados = {
        r["documento_id"]
        for c in exportado["consultas"]
        for busca in ("densa", "bm25")
        for r in c[busca]["resultados"]
    } | {d for r in exportado["respostas"] for d in r["documentos"]}
    assert documentos.keys() == usados
    colegiados = pd.read_csv(mini.raw / "doc.csv", dtype=str, keep_default_na=False)
    colegiados = dict(zip(colegiados.KEY, colegiados.COLEGIADO, strict=True))
    with db.connect() as conn:
        linhas = conn.execute(text(rag.SQL_DOCUMENTOS), {"ids": list(usados)}).all()
    for d in linhas:
        palavras = (d.excerto or "").split()
        assert documentos[d.id] == {
            "numacordao": d.numacordao,
            "anoacordao": d.anoacordao,
            "colegiado": colegiados[d.id] or None,
            "area": d.area,
            "tema": d.tema,
            "enunciado": d.enunciado,
            "excerto": " ".join(palavras[:300]) or None,
            "excerto_cortado": len(palavras) > 300,
        }
    cortado, exato, nulo = (documentos[id_] for id_ in publicado)
    assert (cortado["excerto"], cortado["excerto_cortado"]) == (_palavras(300), True)
    assert (exato["excerto"], exato["excerto_cortado"]) == (_palavras(300), False)
    assert (nulo["excerto"], nulo["excerto_cortado"]) == (None, False)


def test_leva_as_respostas_publicadas_sem_chamar_o_llm(publicado):
    # Uma execução de outro modelo no mesmo arquivo não entra.
    gravadas = [json.loads(linha) for linha in _jsonl().read_text("utf-8").splitlines()]
    outras = [r | {"execucao_id": "e0", "resposta": "De outra execução."} for r in gravadas]
    _mudar_respostas(lambda respostas: respostas.extend(outras))

    respostas = _exportar()["respostas"]

    assert [(r["id"], r["grupo"]) for r in respostas] == [
        ("101", "G3"),
        ("102", "G3"),
        *((id_, "fora") for id_ in FORA),
    ]
    assert [r["resposta"] for r in respostas] == [
        "Uma [1]. Outra [3].",
        "Só [2].",
        *[rag.RECUSA] * 10,
    ]
    for r, gravada in zip(respostas, gravadas, strict=True):
        assert r["pergunta"] == gravada["pergunta"]
        assert r["documentos"] == [d["id"] for d in gravada["documentos"]]
        assert r["recusou"] is (r["grupo"] == "fora")
        assert (r["citacoes_invalidas"], r["sem_citacao"]) == (0, False)
    primeira = respostas[0]
    assert primeira["citacoes"] == [
        {"n": n, "documento_id": primeira["documentos"][n - 1]} for n in (1, 3)
    ]


def test_metadados_sugeridas_e_saida(publicado, capsys):
    exportado = _exportar()

    metadados = exportado["metadados"]
    assert datetime.fromisoformat(metadados.pop("gerado_em")).tzinfo is not None
    execucao = pd.read_csv(config.RESULTS_DIR / "rag_metricas.csv").execucao_id[0]
    assert metadados == {
        "commit": COMMIT,
        "modelo": "BAAI/bge-m3",
        "modelo_revisao": "5617a9f61b028005a4858fdac845db406aefb181",
        "dataset_revisao": dados.REVISAO,
        "execucao_id": execucao,
        "modelo_llm": "teste/principal:free",
        "palavras_excerto": 300,
        "atribuicao": demo.ATRIBUICAO,
    }
    assert demo.ATRIBUICAO["obra"] == "JurisTCU"
    assert demo.ATRIBUICAO["licenca"] == "CC BY 4.0"
    assert "300 palavras" in demo.ATRIBUICAO["mudancas"]
    assert exportado["sugeridas"] == [
        {"consulta_id": id_, "vence": vence}
        for a, b in (("1", "2"), ("51", "52"), ("101", "102"))
        for id_, vence in ((a, "densa"), (b, "bm25"))
    ]
    assert exportado["perguntas_sugeridas"] == ["101", "102", "fora-01"]
    saida = capsys.readouterr().out
    assert f"{_arquivo().stat().st_size} bytes" in saida
    assert "copie para web/demo/juristcu.json" in saida
    assert not _arquivo().with_suffix(".part").exists()


def test_a_pergunta_sugerida_fora_do_dominio_e_a_primeira_que_terminou_em_recusa(publicado):
    def responder(respostas):
        respostas[2]["recusou"] = False

    _mudar_respostas(responder)
    # A métrica publicada passa a ser a destas respostas.
    caminho = config.RESULTS_DIR / "rag_metricas.csv"
    pd.read_csv(caminho).assign(recusas_fora_dominio="9/10").to_csv(caminho, index=False)

    assert _exportar()["perguntas_sugeridas"] == ["101", "102", "fora-02"]


def _sem_recusa(respostas):
    for r in respostas:
        r["recusou"] = False


def _documento_desconhecido(respostas):
    respostas[2]["documentos"] = [respostas[0]["documentos"][0] | {"id": "999999"}]


def _trocar_pergunta(respostas):
    respostas[0]["pergunta"] = "outra"


def _trocar_documento(respostas):
    respostas[0]["documentos"][0]["enunciado"] = "outro"
    respostas[1]["documentos"] = []
    respostas[1]["citacoes"] = []


def _trocar_citacao(respostas):
    respostas[0]["citacoes"][0]["n"] = 2


def _citar_fora_da_lista(respostas):
    respostas[0]["citacoes"][0]["n"] = 0


def _dois_textos(respostas):
    respostas[2]["documentos"] = [respostas[0]["documentos"][0] | {"tema": "outro"}]


@pytest.mark.parametrize(
    ("mudar", "motivo"),
    [
        (lambda respostas: respostas.pop(1), "faltam respostas da execução"),
        (lambda respostas: respostas.pop(), "fora-10"),
        (_trocar_pergunta, "resposta 101: a pergunta gravada não é a da consulta"),
        (_trocar_documento, "o texto da resposta não é o do corpus"),
        (_trocar_citacao, "resposta 101: citação sem o documento correspondente"),
        (_citar_fora_da_lista, "resposta 101: citação sem o documento correspondente"),
        (_dois_textos, "com dois textos"),
        (_documento_desconhecido, "documentos fora do banco: 999999"),
        (_sem_recusa, "nenhuma pergunta fora do domínio terminou em recusa"),
    ],
)
def test_resposta_que_nao_bate_e_erro_e_nao_troca_o_arquivo(publicado, capsys, mudar, motivo):
    _arquivo().write_text("anterior", encoding="utf-8")
    _mudar_respostas(mudar)

    assert main(["exportar-demo"]) == 1

    assert motivo in capsys.readouterr().err
    assert _arquivo().read_text(encoding="utf-8") == "anterior"


@pytest.mark.parametrize(
    ("arquivo", "coluna", "motivo"),
    [
        ("metricas.csv", "nDCG@10", "bm25/G1: nDCG@10 difere"),
        ("rag_metricas.csv", "precisao_citacoes", "respostas: precisao_citacoes: exportado"),
    ],
)
def test_metrica_que_nao_bate_e_erro_e_nao_troca_o_arquivo(
    publicado, capsys, arquivo, coluna, motivo
):
    _arquivo().write_text("anterior", encoding="utf-8")
    caminho = config.RESULTS_DIR / arquivo
    tabela = pd.read_csv(caminho)
    tabela[coluna] += 4.5
    tabela.to_csv(caminho, index=False)

    assert main(["exportar-demo"]) == 1

    assert motivo in capsys.readouterr().err
    assert _arquivo().read_text(encoding="utf-8") == "anterior"
    assert not _arquivo().with_suffix(".part").exists()


def test_execucao_do_modelo_principal_ausente_e_erro(publicado, capsys, monkeypatch):
    monkeypatch.setattr(demo, "MODELO_LLM", "teste/outro:free")

    assert main(["exportar-demo"]) == 1
    assert "esperada uma execução de teste/outro:free" in capsys.readouterr().err


def test_commit_marca_mudanca_em_arquivo_rastreado(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    with pytest.raises(demo.ExportacaoInvalida, match="commit desconhecido"):
        demo._commit()

    def git(*args):
        autor = [
            "-c",
            "user.name=t",
            "-c",
            "user.email=t@exemplo.com",
            "-c",
            "commit.gpgsign=false",
        ]
        return subprocess.run(["git", *autor, *args], check=True, capture_output=True, text=True)

    git("init")
    (tmp_path / "a").write_text("1")
    git("add", "a")
    git("commit", "-m", "x")
    git("tag", "v1")
    sha = git("rev-parse", "HEAD").stdout.strip()
    (tmp_path / "novo").write_text("fora do git")
    assert demo._commit() == sha
    (tmp_path / "a").write_text("2")
    assert demo._commit() == f"{sha}-dirty"
