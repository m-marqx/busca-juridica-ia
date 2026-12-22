import csv
import re
from types import SimpleNamespace

import numpy as np
import pandas as pd
import pytest
from sqlalchemy import text

from projeto_b import avaliacao, bm25, busca, config, ingestao, jina
from projeto_b import db as db_mod
from projeto_b.__main__ import main

pytestmark = pytest.mark.integration

METRICAS = ["P@10", "R@10", "MRR@10", "nDCG@10", "Judged@10"]
COLUNAS = ["modo", "modelo", "grupo", "n_consultas", *METRICAS]
GRUPOS = {"G1": ["1", "2"], "G2": ["51", "52"], "G3": ["101", "102"]}


def _pasta():
    return config.DATA_DIR / "resultados"


def _ler_csv(nome="metricas.csv"):
    with open(_pasta() / nome, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def _avisos():
    return (_pasta() / "avisos.txt").read_text(encoding="utf-8").splitlines()


def test_tabela_por_modo_e_grupo_igual_as_metricas_da_busca(corpus_mini, db):
    df = avaliacao.avaliar([("lexical", "-"), ("densa", "e5-base")])

    linhas = _ler_csv()
    assert linhas[0] == COLUNAS
    corpo = linhas[1:]
    assert [(r[0], r[1], r[2]) for r in corpo] == [
        ("lexical", "-", "G1"),
        ("lexical", "-", "G2"),
        ("lexical", "-", "G3"),
        ("densa", "e5-base", "G1"),
        ("densa", "e5-base", "G2"),
        ("densa", "e5-base", "G3"),
    ]
    assert [r[3] for r in corpo] == ["2"] * 6
    for r in corpo:
        for valor in r[4:]:
            assert re.fullmatch(r"\d+(\.\d)?", valor), valor

    # Esperado: metricas() sobre os rankings que a própria busca devolve, grupo a grupo.
    with db.connect() as conn:
        qrels = pd.read_sql(text("SELECT consulta_id, documento_id, nota FROM qrel"), conn)
        textos = dict(conn.execute(text("SELECT id, texto FROM consulta")).all())
        for r in corpo:
            modo, modelo, grupo = r[:3]
            rankings = {
                c: busca.lexical(conn, textos[c], k=10)
                if modo == "lexical"
                else busca.densa(conn, textos[c], modelo, k=10)
                for c in GRUPOS[grupo]
            }
            esperado = avaliacao.metricas(rankings, qrels)
            assert [float(v) for v in r[4:]] == [round(esperado[m], 1) for m in COLUNAS[4:]], (
                modo,
                grupo,
            )

    assert list(df.columns) == COLUNAS
    assert df.astype(str).values.tolist() == corpo
    # Consulta 102 (G3) só tem nota 0: fora de R@10 e listada nos avisos.
    assert _avisos() == ["102\tG3"]


def test_empate_da_busca_chega_ao_avaliador_sem_reordenar(corpus_mini, db):
    # G2 passa a ter só a consulta 51 = "superfaturamento": 10020 e 10021 empatam na lexical
    # e só 10020 (primeiro pelo desempate por id da busca) é relevante.
    with db.begin() as conn:
        conn.execute(text("DELETE FROM qrel WHERE consulta_id IN ('51', '52')"))
        conn.execute(text("DELETE FROM consulta WHERE id = '52'"))
        conn.execute(text("UPDATE consulta SET texto = 'superfaturamento' WHERE id = '51'"))
        conn.execute(text("INSERT INTO qrel VALUES ('51', '10020', 3), ('51', '10021', 0)"))
    with db.connect() as conn:
        res = busca.lexical(conn, "superfaturamento", k=10)
    assert [r.documento_id for r in res] == ["10020", "10021"]
    assert res[0].score == res[1].score

    df = avaliacao.avaliar([("lexical", "-")])

    g2 = df[df.grupo == "G2"].iloc[0]
    assert g2.n_consultas == 1
    # Ordem [10020, 10021]: RR = 1 e nDCG = 1. Reordenado por docno decrescente (trec_eval),
    # 10021 viria primeiro e o nDCG@10 cairia para 63.1.
    assert (g2["MRR@10"], g2["nDCG@10"], g2["P@10"], g2["R@10"]) == (100.0, 100.0, 10.0, 100.0)
    linha = next(r for r in _ler_csv() if r[2] == "G2")
    assert linha == ["lexical", "-", "G2", "1", "10.0", "100.0", "100.0", "100.0", "100.0"]


def test_usa_as_funcoes_de_busca_com_k_10(corpus_mini, db, monkeypatch):
    chamadas = {"lexical": [], "densa": []}
    lexical, densa = busca.lexical, busca.densa

    def espia_lexical(conn, consulta, k=None):
        chamadas["lexical"].append((consulta, k))
        return lexical(conn, consulta, k=k)

    def espia_densa(conn, consulta, modelo, k=None, **kw):
        chamadas["densa"].append((consulta, modelo, k))
        return densa(conn, consulta, modelo, k=k, **kw)

    monkeypatch.setattr(busca, "lexical", espia_lexical)
    monkeypatch.setattr(busca, "densa", espia_densa)

    avaliacao.avaliar([("lexical", "-"), ("densa", "e5-base")])

    with db.connect() as conn:
        textos = conn.scalars(text("SELECT texto FROM consulta")).all()
    # Cada consulta roda duas vezes: no aquecimento (até 10 consultas) e na passada medida.
    assert sorted(chamadas["lexical"]) == sorted(2 * [(t, 10) for t in textos])
    assert sorted(chamadas["densa"]) == sorted(2 * [(t, "e5-base", 10) for t in textos])


def test_media_nan_vira_celula_vazia_no_csv(corpus_mini, db):
    # G3 sem nenhum relevante julgado: R@10 não tem consulta elegível (média NaN).
    with db.begin() as conn:
        conn.execute(text("UPDATE qrel SET nota = 0 WHERE consulta_id IN ('101', '102')"))

    avaliacao.avaliar([("lexical", "-")])

    linhas = (_pasta() / "metricas.csv").read_text(encoding="utf-8").splitlines()
    g3 = [linha for linha in linhas if linha.startswith("lexical,-,G3,")]
    # Judged@10: 101 tem 2 julgados em 10 resultados e 102 tem 1 em 5 (nota 0 conta).
    assert g3 == ["lexical,-,G3,2,0.0,,0.0,0.0,20.0"]
    for linha in linhas[1:]:
        if linha not in g3:
            assert all(re.fullmatch(r"\d+\.\d", v) for v in linha.split(",")[4:]), linha


def _grade(*modelos):
    configs = [("lexical", "-"), ("bm25", "-")]
    for m in modelos:
        configs += [("densa", m), ("hibrida", m)]
    return configs


def _configs_publicadas():
    """(modo, modelo) de metricas.csv, conferindo os três grupos de cada um, e de latencia.csv."""
    corpo = [tuple(r[:3]) for r in _ler_csv()[1:]]
    configs = [(modo, modelo) for modo, modelo, _ in corpo[::3]]
    assert corpo == [(*c, g) for c in configs for g in GRUPOS]
    assert [tuple(r[:2]) for r in _ler_csv("latencia.csv")[1:]] == configs
    return configs


def test_grade_completa_com_dois_modelos(corpus_mini, db):
    ingestao.ingerir(["bge-m3"])

    assert main(["avaliar"]) == 0

    assert _ler_csv()[0] == COLUNAS
    assert len(_ler_csv()[1:]) == (2 + 2 * 2) * 3
    assert _configs_publicadas() == _grade("e5-base", "bge-m3")
    with db.connect() as conn:
        qrels = pd.read_sql(text("SELECT consulta_id, documento_id, nota FROM qrel"), conn)
        textos = dict(conn.execute(text("SELECT id, texto FROM consulta")).all())
        docs = pd.read_sql(text("SELECT id, enunciado, excerto FROM documento"), conn)
        indice = bm25.construir(docs, config.DATA_DIR / "outro_bm25")
        buscas = {
            "lexical": lambda texto, _: busca.lexical(conn, texto, 10),
            "bm25": lambda texto, _: indice.buscar(texto, 10),
            "densa": lambda texto, modelo: busca.densa(conn, texto, modelo, 10),
            "hibrida": lambda texto, modelo: busca.hibrida(conn, texto, modelo, 10),
        }
        for modo, modelo, grupo, n, *valores in _ler_csv()[1:]:
            rankings = {c: buscas[modo](textos[c], modelo) for c in GRUPOS[grupo]}
            esperado = avaliacao.metricas(rankings, qrels)
            assert n == "2"
            assert [float(v) for v in valores] == [round(esperado[m], 1) for m in METRICAS], (
                modo,
                modelo,
                grupo,
            )

    linhas = _ler_csv("latencia.csv")
    assert linhas[0] == ["modo", "modelo", "n", "p50_ms", "p95_ms"]
    for _, _, n, p50, p95 in linhas[1:]:
        assert n == "6"
        assert 0 < float(p50) <= float(p95)


SEM_VETORES = "sem vetores para todos os trechos do banco"


@pytest.mark.parametrize(
    ("preparo", "motivo"),
    [
        ("DROP TABLE emb_bge_m3; DELETE FROM modelo_emb WHERE slug = 'bge-m3'", SEM_VETORES),
        ("UPDATE modelo_emb SET disponivel = false WHERE slug = 'bge-m3'", SEM_VETORES),
        (
            "DELETE FROM modelo_emb WHERE slug = 'bge-m3'",
            "a tabela emb_bge_m3 existe sem identidade registrada",
        ),
        (
            "UPDATE modelo_emb SET identidade = '{\"dim\": 1024}' WHERE slug = 'bge-m3'",
            "a identidade publicada em modelo_emb difere",
        ),
    ],
    ids=["sem_tabela", "inativo", "sem_metadados", "incompativel"],
)
def test_modelo_indisponivel_e_pulado_com_aviso(corpus_mini, db, capsys, preparo, motivo):
    ingestao.ingerir(["bge-m3"])
    with db.begin() as conn:
        conn.exec_driver_sql(preparo)
    capsys.readouterr()

    assert main(["avaliar"]) == 0

    assert _configs_publicadas() == _grade("e5-base")
    consulta, aviso, aviso_jina = _avisos()
    assert consulta == "102\tG3"
    assert aviso.startswith("pulado: modelo 'bge-m3'") and motivo in aviso
    assert aviso_jina == "pulado: modelo 'jina': JINA_MODEL não definida"
    saida = capsys.readouterr().out
    assert f"avaliar: {aviso}\n" in saida and f"avaliar: {aviso_jina}\n" in saida


def test_sem_nenhum_modelo_disponivel_roda_lexical_e_bm25(corpus_mini):
    assert main(["avaliar", "--modelos", "bge-m3"]) == 0
    assert _configs_publicadas() == _grade()
    assert [a.split(";")[0] for a in _avisos()] == [
        "102\tG3",
        f"pulado: modelo 'bge-m3' {SEM_VETORES}",
    ]


def test_modelo_desconhecido_falha_sem_avaliar(corpus_mini, capsys):
    assert main(["avaliar", "--modelos", "e5-base,nao-existe"]) == 1
    assert "modelo desconhecido: 'nao-existe'" in capsys.readouterr().err
    assert not (_pasta() / "metricas.csv").exists()


@pytest.fixture
def jina_carregada(corpus_mini, db, monkeypatch):
    """Os três modelos publicados. Depois da carga, a API volta a ser proibida pela fixture mini,
    e JINA_MODEL e JINA_API_KEY ficam fora do ambiente."""

    def codificar(textos, task):  # main confere a chave com uma lista vazia
        vetores = [corpus_mini.vetor(t, 1024) for t in textos]
        return np.array(vetores, np.float32).reshape(-1, 1024), len(textos)

    with monkeypatch.context() as mp:
        mp.setenv("JINA_MODEL", "jina-a")
        mp.setattr(jina, "codificar", codificar)
        assert main(["embeddar", "--modelo", "jina", "--confirmar"]) == 0
        assert main(["ingerir", "--modelos", "bge-m3,jina"]) == 0
    monkeypatch.delenv("JINA_API_KEY")
    with db.connect() as conn:
        publicados = conn.scalars(text("SELECT slug FROM modelo_emb WHERE disponivel")).all()
    assert sorted(publicados) == ["bge-m3", "e5-base", "jina"]
    return codificar


def test_selecao_local_nao_toca_na_jina_carregada(jina_carregada, monkeypatch, capsys):
    consultados = set()
    motivo_indisponivel = db_mod.motivo_indisponivel

    def espia(conn, slug):
        consultados.add(slug)
        return motivo_indisponivel(conn, slug)

    monkeypatch.setattr(db_mod, "motivo_indisponivel", espia)
    capsys.readouterr()

    # Também confere que vale a ordem pedida e que um modelo repetido roda uma vez só.
    assert main(["avaliar", "--modelos", "bge-m3,e5-base,bge-m3"]) == 0

    assert _configs_publicadas() == _grade("bge-m3", "e5-base")
    assert _avisos() == ["102\tG3"]
    assert consultados == {"bge-m3", "e5-base"}
    saida = capsys.readouterr().out
    assert "jina" not in saida
    assert saida.count("avaliar: densa bge-m3") == 1


def test_jina_carregada_entra_na_grade_padrao_so_com_modelo_e_chave(jina_carregada, monkeypatch):
    monkeypatch.setenv("JINA_MODEL", "jina-a")
    assert main(["avaliar"]) == 0
    assert _configs_publicadas() == _grade("e5-base", "bge-m3")
    assert _avisos() == ["102\tG3", "pulado: modelo 'jina': JINA_API_KEY não definida"]

    monkeypatch.setattr(jina, "codificar", jina_carregada)
    assert main(["avaliar"]) == 0
    assert _configs_publicadas() == _grade("e5-base", "bge-m3", "jina")
    assert _avisos() == ["102\tG3"]


def _so_consulta_51(db, texto, relevante, outro):
    """G2 fica só com a consulta 51 = `texto`, com um documento relevante e outro de nota 0."""
    with db.begin() as conn:
        conn.execute(text("DELETE FROM qrel WHERE consulta_id IN ('51', '52')"))
        conn.execute(text("DELETE FROM consulta WHERE id = '52'"))
        conn.execute(text("UPDATE consulta SET texto = :t WHERE id = '51'"), {"t": texto})
        conn.execute(
            text("INSERT INTO qrel VALUES ('51', :r, 3), ('51', :o, 0)"),
            {"r": relevante, "o": outro},
        )


def _conferir_empate_no_topo(res, par):
    """Só o 1º dos dois empatados é relevante: invertê-los baixaria MRR para 50 e nDCG para 63.1."""
    assert res[0].score == res[1].score
    assert res[0].documento_id < res[1].documento_id
    df = avaliacao.avaliar([par])
    g2 = df[df.grupo == "G2"].iloc[0]
    assert (g2["MRR@10"], g2["nDCG@10"]) == (100.0, 100.0)


def test_empate_do_bm25_preserva_a_ordem_da_busca(corpus_mini, db):
    _so_consulta_51(db, "superfaturamento", "10020", "10021")
    with db.begin() as conn:
        conn.execute(
            text(
                "UPDATE documento SET enunciado = 'superfaturamento', excerto = NULL "
                "WHERE id IN ('10020', '10021')"
            )
        )
        docs = pd.read_sql(text("SELECT id, enunciado, excerto FROM documento"), conn)
    res = bm25.construir(docs, config.DATA_DIR / "outro_bm25").buscar("superfaturamento")
    assert [r.documento_id for r in res[:2]] == ["10020", "10021"]
    _conferir_empate_no_topo(res, ("bm25", "-"))


def test_empate_do_rrf_preserva_a_ordem_da_busca(corpus_mini, db):
    _so_consulta_51(db, "licitação", "10001", "10027")
    with db.begin() as conn:
        # Só dois documentos na densa: 10027 e 10001 são o 1º de uma lista cada, e empatam.
        conn.exec_driver_sql(
            "DELETE FROM emb_e5_base WHERE split_part(trecho_id, ':', 1) NOT IN ('10026', '10027')"
        )
        res = busca.hibrida(conn, "licitação", "e5-base")
    assert [r.documento_id for r in res[:2]] == ["10001", "10027"]
    _conferir_empate_no_topo(res, ("hibrida", "e5-base"))


def test_latencia_exata_sem_aquecimento_nem_construcao_do_indice(corpus_mini, db, monkeypatch):
    with db.begin() as conn:  # 12 consultas no total: duas ficam fora do aquecimento
        for i in range(6):
            conn.execute(text("INSERT INTO consulta VALUES (:id, 'G1', 'x')"), {"id": f"x{i}"})
        textos = conn.scalars(text("SELECT texto FROM consulta ORDER BY grupo, id")).all()
    agora, buscados = 0, []

    def gastar(segundos):
        nonlocal agora
        agora += segundos

    def buscar(consulta, k):
        assert k == 10
        # 1000 s em cada uma das 10 primeiras chamadas; depois 1, 2, ..., 12 s.
        buscados.append(consulta)
        gastar(1000 if len(buscados) <= 10 else len(buscados) - 10)
        return []

    def construir(docs, cache):
        assert cache == config.DATA_DIR / "cache" / "bm25"
        gastar(5000)
        buscados.clear()
        return SimpleNamespace(buscar=buscar)

    monkeypatch.setattr(busca, "lexical", lambda conn, consulta, k: buscar(consulta, k))
    monkeypatch.setattr(bm25, "construir", construir)
    encode = corpus_mini.codificador.encode

    def encode_de_2_s(textos, **kw):
        gastar(2)
        return encode(textos, **kw)

    monkeypatch.setattr(corpus_mini.codificador, "encode", encode_de_2_s)

    avaliacao.avaliar(
        [("lexical", "-"), ("bm25", "-"), ("densa", "e5-base")], relogio=lambda: agora
    )

    assert buscados == textos[:10] + textos  # do bm25: o índice zera a lista
    assert _ler_csv("latencia.csv")[1:] == [
        ["lexical", "-", "12", "6500.0", "11450.0"],  # posições 5,5 e 10,45 entre 1 e 12 s
        ["bm25", "-", "12", "6500.0", "11450.0"],
        ["densa", "e5-base", "12", "2000.0", "2000.0"],  # a codificação da consulta conta
    ]


def test_falha_no_meio_preserva_os_resultados_anteriores(corpus_mini, monkeypatch):
    nomes = ["metricas.csv", "latencia.csv", "avisos.txt"]
    for nome in nomes:
        (_pasta() / nome).write_bytes(b"anterior")

    def falhar(*args, **kwargs):
        raise db_mod.ModeloIndisponivel("caiu no meio")

    monkeypatch.setattr(busca, "hibrida", falhar)  # a última configuração da grade
    assert main(["avaliar"]) == 1
    assert [(_pasta() / nome).read_bytes() for nome in nomes] == [b"anterior"] * 3


def test_ingerir_e_avaliar_preservam_as_referencias_publicadas(mini):
    nomes = ["metricas.csv", "avisos.txt", "truncamento_e5-base.csv", "comparacao.md"]
    referencias = {nome: f"referência {nome}\r\n".encode() for nome in nomes}
    referencias["artigo.csv"] = b"metodo,grupo,metrica,valor\r\nBM25,G1,nDCG@10,27.5\r\n"
    for nome, conteudo in referencias.items():
        (config.RESULTS_DIR / nome).write_bytes(conteudo)

    assert main(["ingerir"]) == 0
    assert main(["avaliar"]) == 0

    assert {p.name: p.read_bytes() for p in config.RESULTS_DIR.rglob("*")} == referencias
    assert {p.name for p in _pasta().iterdir()} == {
        "metricas.csv",
        "latencia.csv",
        "comparacao.md",
        "avisos.txt",
        "truncamento_e5-base.csv",
    }
