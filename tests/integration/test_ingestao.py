import json

import numpy as np
import pandas as pd
import pyarrow as pa
import pyarrow.parquet as pq
import pytest
from sqlalchemy import event, text

from projeto_b import dados, embeddings, ingestao, modelos
from projeto_b import db as db_mod
from projeto_b.dados import DadosInvalidos
from projeto_b.embeddings import CacheIncompativel
from projeto_b.fatiamento import fatiar

pytestmark = pytest.mark.integration

ADULTERADO = r"^1 documento_id de qrel.csv ausentes em doc.csv; exemplos: 99999$"
NOVO_ENUNCIADO = "Enunciado alterado do documento 10001."


def _esperado(raw):
    """Corpus e trechos que a fixture (como está em `raw`) produz por ler/fatiar."""
    c = dados.ler(raw)
    trechos = [
        t
        for d in c.docs.itertuples()
        for t in fatiar(d.id, d.enunciado, None if pd.isna(d.excerto) else d.excerto)
    ]
    return c, trechos


def _linhas(df):
    return sorted(tuple(None if pd.isna(v) else v for v in r) for r in df.itertuples(index=False))


def _estado(eng) -> dict[str, list[tuple]]:
    """Conteúdo de todas as tabelas da carga, ordenado pela chave (vetores como texto)."""
    sqls = {
        "documento": "SELECT id, numacordao, anoacordao, area, tema, subtema, enunciado, excerto "
        "FROM documento ORDER BY id",
        "consulta": "SELECT id, grupo, texto FROM consulta ORDER BY id",
        "qrel": "SELECT consulta_id, documento_id, nota FROM qrel ORDER BY 1, 2",
        "trecho": "SELECT id, documento_id, ordem, texto, n_palavras FROM trecho ORDER BY id",
    }
    with eng.connect() as conn:
        emb = conn.scalars(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename LIKE 'emb\\_%'"
            )
        ).all()
        for t in emb:
            sqls[t] = f"SELECT trecho_id, vetor::text FROM {t} ORDER BY trecho_id"
        return {nome: [tuple(r) for r in conn.execute(text(sql))] for nome, sql in sqls.items()}


def _vetores(eng, tabela: str) -> dict[str, np.ndarray]:
    with eng.connect() as conn:
        linhas = conn.execute(text(f"SELECT trecho_id, vetor FROM {tabela}"))
        return {tid: v.to_numpy() for tid, v in linhas}


def _editar(caminho, fn) -> None:
    df = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    fn(df).to_csv(caminho, index=False, lineterminator="\n")


def _trocar(chave, valor, coluna):
    def fn(df):
        df.loc[df.KEY == chave, coluna] = valor
        return df

    return fn


def _qrel_desconhecido(df):
    linha = {"QUERY_ID": "1", "DOC_ID": "99999", "SCORE": "1", "ENGINE": "x", "RANK": "9"}
    return pd.concat([df, pd.DataFrame([linha])], ignore_index=True)


def _registrando(eventos: list[str], nome: str, f):
    def g(*args, **kwargs):
        eventos.append(nome)
        return f(*args, **kwargs)

    return g


def test_carga_do_mini_corpus_bate_com_a_fixture(corpus_mini, db):
    c, trechos = _esperado(corpus_mini.raw)
    e = _estado(db)

    contagens = {t: len(linhas) for t, linhas in e.items()}
    assert contagens == {
        "documento": 30,
        "consulta": 6,
        "qrel": 21,
        "trecho": 33,
        "emb_e5_base": 33,
    }
    assert e["documento"] == _linhas(c.docs)  # NA vira NULL (doc 10030 sem acórdão)
    assert e["consulta"] == _linhas(c.consultas)
    assert e["qrel"] == _linhas(c.qrels)
    assert e["trecho"] == sorted(tuple(t) for t in trechos)
    vetores = _vetores(db, "emb_e5_base")
    assert sorted(vetores) == sorted(t.id for t in trechos)
    for t in trechos:
        np.testing.assert_allclose(vetores[t.id], corpus_mini.vetor(t.texto), atol=1e-6)
    # 33 trechos, 32 textos distintos: gerar codifica cada texto uma vez.
    assert sorted(corpus_mini.codificador.textos) == sorted(
        {"passage: " + t.texto for t in trechos}
    )
    with db.connect() as conn:
        indice = conn.scalar(
            text("SELECT indexdef FROM pg_indexes WHERE indexname = 'emb_e5_base_hnsw'")
        )
    assert "USING hnsw (vetor vector_cosine_ops)" in indice  # RF05: HNSW recriado após a carga


def test_segunda_execucao_mantem_contagens_sem_recodificar(corpus_mini, db):
    antes = _estado(db)
    corpus_mini.codificador.textos.clear()

    ingestao.ingerir()

    depois = _estado(db)
    assert {t: len(v) for t, v in depois.items()} == {
        "documento": 30,
        "consulta": 6,
        "qrel": 21,
        "trecho": 33,
        "emb_e5_base": 33,
    }
    assert depois == antes
    assert corpus_mini.codificador.textos == []


def test_qrel_adulterado_apos_carga_valida_nao_grava_nada(corpus_mini, db):
    antes = _estado(db)
    _editar(corpus_mini.raw / "doc.csv", _trocar("10001", NOVO_ENUNCIADO, "ENUNCIADO"))
    _editar(corpus_mini.raw / "qrel.csv", _qrel_desconhecido)
    corpus_mini.codificador.textos.clear()

    with pytest.raises(DadosInvalidos, match=ADULTERADO):
        ingestao.ingerir()

    assert _estado(db) == antes  # o enunciado alterado da carga ruim não entrou
    assert corpus_mini.codificador.textos == []


def test_qrel_adulterado_em_banco_vazio_nao_grava_nada(mini, db):
    _editar(mini.raw / "qrel.csv", _qrel_desconhecido)

    with pytest.raises(DadosInvalidos, match=ADULTERADO):
        ingestao.ingerir()

    with db.connect() as conn:
        for tabela in ("documento", "consulta", "qrel", "trecho"):
            assert conn.scalar(text(f"SELECT count(*) FROM {tabela}")) == 0
        assert conn.scalar(text("SELECT to_regclass('emb_e5_base')")) is None
    assert mini.codificador.textos == []


def test_slug_desconhecido_falha_antes_de_preparar(mini, db):
    with pytest.raises(KeyError, match="válidos: bge-m3, e5-base, jina"):
        ingestao.ingerir(["nao-existe"])

    with db.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM documento")) == 0
    assert mini.codificador.textos == []


def test_documento_e_consulta_alterados_ou_removidos_nao_deixam_orfaos(corpus_mini, db):
    antigos = _vetores(db, "emb_e5_base")
    assert {"10027:1", "10027:2", "10026:0", "10026:1"} <= set(antigos)
    curto = "Excerto curto que substitui o texto longo do documento."
    _editar(corpus_mini.raw / "doc.csv", _trocar("10027", curto, "EXCERTO"))
    _editar(corpus_mini.raw / "doc.csv", lambda df: df[df.KEY != "10026"])
    # Também sai a consulta 102 (com seus qrels) e muda o texto da consulta 2.
    _editar(
        corpus_mini.raw / "qrel.csv", lambda df: df[(df.DOC_ID != "10026") & (df.QUERY_ID != "102")]
    )
    _editar(corpus_mini.raw / "query.csv", lambda df: df[df.ID != "102"])

    def consulta_2(df):
        df.loc[df.ID == "2", "TEXT"] = "sub-rogação contratual"
        return df

    _editar(corpus_mini.raw / "query.csv", consulta_2)

    ingestao.ingerir()

    c, trechos = _esperado(corpus_mini.raw)
    e = _estado(db)
    vetores = _vetores(db, "emb_e5_base")
    enunciado = c.docs.set_index("id").enunciado["10027"]
    assert [(r[0], r[3]) for r in e["trecho"] if r[1] == "10027"] == [
        ("10027:0", enunciado + "\n\n" + curto)
    ]
    assert "10027:1" not in vetores and "10027:2" not in vetores
    np.testing.assert_allclose(
        vetores["10027:0"], corpus_mini.vetor(enunciado + "\n\n" + curto), atol=1e-6
    )
    assert not np.allclose(vetores["10027:0"], antigos["10027:0"])

    assert "10026" not in [r[0] for r in e["documento"]]
    assert [r for r in e["qrel"] if r[1] == "10026"] == []
    assert [r for r in e["trecho"] if r[1] == "10026"] == []
    assert [t for t in vetores if t.startswith("10026:")] == []
    assert e["trecho"] == sorted(tuple(t) for t in trechos)
    assert sorted(vetores) == sorted(t.id for t in trechos)
    assert e["documento"] == _linhas(c.docs)
    assert e["consulta"] == _linhas(c.consultas)
    assert ("2", "G1", "sub-rogação contratual") in e["consulta"]
    assert "102" not in [r[0] for r in e["consulta"]]
    assert e["qrel"] == _linhas(c.qrels)
    assert [r for r in e["qrel"] if r[0] == "102"] == []


def test_texto_alterado_invalida_vetores_em_todas_as_tabelas(corpus_mini, db, monkeypatch):
    monkeypatch.setitem(
        modelos.MODELOS, "teste", modelos.MODELOS["e5-base"]._replace(slug="teste", dim=4)
    )
    with db.begin() as conn:
        db_mod.criar_tabela_emb(conn, "teste", 4)
        conn.execute(text("INSERT INTO emb_teste SELECT id, '[1,2,3,4]' FROM trecho"))
    antigos = _vetores(db, "emb_e5_base")
    _, trechos = _esperado(corpus_mini.raw)
    assert [t.id for t in trechos if t.documento_id == "10001"] == ["10001:0"]
    _editar(corpus_mini.raw / "doc.csv", _trocar("10001", NOVO_ENUNCIADO, "ENUNCIADO"))
    corpus_mini.codificador.textos.clear()

    ingestao.ingerir()  # só e5-base

    with db.connect() as conn:
        novo = conn.scalar(text("SELECT texto FROM trecho WHERE id = '10001:0'"))
    assert novo.startswith(NOVO_ENUNCIADO + "\n\n")
    assert sorted(_vetores(db, "emb_teste")) == sorted(t.id for t in trechos if t.id != "10001:0")
    vetores = _vetores(db, "emb_e5_base")
    np.testing.assert_allclose(vetores["10001:0"], corpus_mini.vetor(novo), atol=1e-6)
    assert not np.allclose(vetores["10001:0"], antigos["10001:0"])
    for tid, v in antigos.items():
        if tid != "10001:0":
            np.testing.assert_array_equal(vetores[tid], v)
    assert corpus_mini.codificador.textos == ["passage: " + novo]


def test_falha_na_escrita_dos_vetores_reverte_a_carga(corpus_mini, db, monkeypatch):
    antes = _estado(db)
    _editar(corpus_mini.raw / "doc.csv", _trocar("10001", NOVO_ENUNCIADO, "ENUNCIADO"))
    _editar(corpus_mini.raw / "doc.csv", lambda df: df[df.KEY != "10026"])

    def qrels(df):
        df = df[df.DOC_ID != "10026"].copy()
        df.loc[(df.QUERY_ID == "1") & (df.DOC_ID == "10005"), "SCORE"] = "1"
        return df

    _editar(corpus_mini.raw / "qrel.csv", qrels)
    original = ingestao._carregar_vetores

    def falhar(conn, slug, vetores):
        # A nova carga já está visível na transação: o rollback tem o que desfazer.
        visto = conn.execute(
            text(
                "SELECT (SELECT enunciado FROM documento WHERE id = '10001'),"
                " (SELECT count(*) FROM trecho WHERE documento_id = '10026'),"
                " (SELECT nota FROM qrel WHERE consulta_id = '1' AND documento_id = '10005')"
            )
        ).one()
        assert tuple(visto) == (NOVO_ENUNCIADO, 0, 1)
        original(conn, slug, vetores)
        raise RuntimeError("falha injetada na escrita dos vetores")

    monkeypatch.setattr(ingestao, "_carregar_vetores", falhar)

    with pytest.raises(RuntimeError, match="falha injetada"):
        ingestao.ingerir()

    assert _estado(db) == antes


def test_sem_chamada_externa_durante_a_transacao(mini, db, monkeypatch):
    eventos: list[str] = []
    criar_engine = db_mod.engine

    def engine():
        eng = criar_engine()
        event.listen(eng, "begin", lambda conn: eventos.append("begin"))
        event.listen(eng, "commit", lambda conn: eventos.append("commit"))
        return eng

    monkeypatch.setattr(db_mod, "engine", engine)
    monkeypatch.setattr(dados, "baixar", _registrando(eventos, "baixar", dados.baixar))
    monkeypatch.setattr(
        embeddings, "_tokenizador", _registrando(eventos, "tokenizador", embeddings._tokenizador)
    )
    codificador = mini.codificador
    monkeypatch.setattr(codificador, "encode", _registrando(eventos, "encode", codificador.encode))

    ingestao.ingerir()

    externos = {"baixar", "tokenizador", "encode"}
    assert externos <= set(eventos)
    inicio = eventos.index("begin")
    assert all(e not in externos for e in eventos[inicio:])
    assert "commit" in eventos[inicio:]


def test_cache_incompativel_falha_antes_de_gravar(corpus_mini, db):
    antes = _estado(db)
    cache = corpus_mini.raw.parent / "cache" / "emb" / "e5-base.parquet"
    tabela = pq.read_table(cache)
    identidade = json.loads(tabela.schema.metadata[embeddings.CHAVE])
    identidade["modelo_id"] = "outro/modelo"  # mesmo texto e dimensão, outra identidade
    pq.write_table(
        tabela.replace_schema_metadata({embeddings.CHAVE: json.dumps(identidade)}), cache
    )
    _editar(corpus_mini.raw / "doc.csv", _trocar("10001", NOVO_ENUNCIADO, "ENUNCIADO"))
    corpus_mini.codificador.textos.clear()

    with pytest.raises(CacheIncompativel, match="embeddar --modelo e5-base --regenerar"):
        ingestao.ingerir()

    assert _estado(db) == antes
    assert corpus_mini.codificador.textos == []


def test_banco_espelha_o_cache_validado(corpus_mini, db):
    # Mesmo texto (mesmo sha1) com outro vetor no cache: o banco recebe o vetor do cache.
    cache = corpus_mini.raw.parent / "cache" / "emb" / "e5-base.parquet"
    df = pq.read_table(cache).to_pandas()
    i = df.index[df.trecho_id == "10001:0"][0]
    outro = corpus_mini.vetor("outro vetor para o mesmo texto")
    df.at[i, "vetor"] = outro
    metadados = pq.read_schema(cache).metadata
    pq.write_table(
        pa.Table.from_pandas(df, schema=embeddings.ESQUEMA.with_metadata(metadados)), cache
    )
    corpus_mini.codificador.textos.clear()

    ingestao.ingerir()

    np.testing.assert_allclose(_vetores(db, "emb_e5_base")["10001:0"], outro, atol=1e-6)
    assert corpus_mini.codificador.textos == []
