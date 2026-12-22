import csv
import json

import pandas as pd
import pyarrow.parquet as pq
import pytest
from sqlalchemy import text

from projeto_b import config, dados, embeddings
from projeto_b.__main__ import main

pytestmark = pytest.mark.integration


def _cache():
    return config.DATA_DIR / "cache" / "emb" / "e5-base.parquet"


def _identidade(cache) -> dict:
    return json.loads(pq.read_schema(cache).metadata[embeddings.CHAVE])


def test_ingerir_carrega_o_mini_corpus(mini, db):
    assert main(["ingerir"]) == 0

    c = dados.ler(mini.raw)
    with db.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM documento")) == len(c.docs)
        assert conn.scalar(text("SELECT count(*) FROM consulta")) == len(c.consultas)
        assert conn.scalar(text("SELECT count(*) FROM qrel")) == len(c.qrels)
        assert conn.scalar(text("SELECT count(*) FROM trecho")) == conn.scalar(
            text("SELECT count(*) FROM emb_e5_base")
        )


def test_embeddar_grava_o_cache_no_caminho_convencional(mini):
    assert not _cache().exists()
    assert main(["embeddar", "--modelo", "e5-base", "--batch-size", "8"]) == 0
    assert set(mini.codificador.batch_sizes) == {8}
    assert _cache() == mini.raw.parent / "cache" / "emb" / "e5-base.parquet"
    assert pq.read_table(_cache()).num_rows > 0


def test_avaliar_grava_doze_linhas(corpus_mini):
    assert main(["avaliar"]) == 0
    with open(config.DATA_DIR / "resultados" / "metricas.csv", encoding="utf-8", newline="") as f:
        linhas = list(csv.DictReader(f))
    assert [(r["modo"], r["modelo"], r["grupo"]) for r in linhas] == [
        (modo, modelo, g)
        for modo, modelo in (
            ("lexical", "-"),
            ("bm25", "-"),
            ("densa", "e5-base"),
            ("hibrida", "e5-base"),
        )
        for g in ("G1", "G2", "G3")
    ]


def test_embeddar_sem_database_url(mini, monkeypatch):
    monkeypatch.delenv("DATABASE_URL")
    assert main(["embeddar"]) == 0
    assert _cache().exists()


def test_cache_incompativel_rejeitado_e_regenerar_reconstroi(mini, capsys):
    assert main(["embeddar"]) == 0
    atual = _identidade(_cache())
    tabela = pq.read_table(_cache())
    adulterada = {**atual, "modelo_id": "outro/modelo"}
    pq.write_table(
        tabela.replace_schema_metadata({embeddings.CHAVE: json.dumps(adulterada)}), _cache()
    )
    mini.codificador.textos.clear()
    capsys.readouterr()

    assert main(["embeddar"]) == 1
    assert "embeddar --modelo e5-base --regenerar" in capsys.readouterr().err
    assert mini.codificador.textos == []
    assert _identidade(_cache()) == adulterada  # cache incompatível intocado

    assert main(["embeddar", "--regenerar"]) == 0
    assert _identidade(_cache()) == atual
    assert pq.read_table(_cache()).num_rows == tabela.num_rows
    # Tudo recodificado: um texto por sha1 distinto, sem vetor reaproveitado do cache antigo.
    assert len(mini.codificador.textos) == len(set(tabela.column("sha1").to_pylist()))

    mini.codificador.textos.clear()
    assert main(["embeddar"]) == 0
    assert mini.codificador.textos == []  # cache regenerado é reutilizado


def test_qrel_adulterado_sai_com_erro_e_contagem(mini, db, capsys):
    caminho = mini.raw / "qrel.csv"
    df = pd.read_csv(caminho, dtype=str, keep_default_na=False)
    linha = {"QUERY_ID": "1", "DOC_ID": "99999", "SCORE": "1", "ENGINE": "x", "RANK": "9"}
    df = pd.concat([df, pd.DataFrame([linha])], ignore_index=True)
    df.to_csv(caminho, index=False, lineterminator="\n")

    assert main(["ingerir"]) == 1
    assert capsys.readouterr().err == (
        "1 documento_id de qrel.csv ausentes em doc.csv; exemplos: 99999\n"
    )
    with db.connect() as conn:
        assert conn.scalar(text("SELECT count(*) FROM documento")) == 0
    assert mini.codificador.textos == []


def test_ingerir_sem_database_url(mini, monkeypatch, capsys):
    monkeypatch.delenv("DATABASE_URL")
    assert main(["ingerir"]) == 1
    assert capsys.readouterr().err == "DATABASE_URL não definida\n"
    assert mini.codificador.textos == []
    assert not _cache().exists()


def test_modelo_desconhecido(mini, capsys):
    assert main(["embeddar", "--modelo", "nao-existe"]) == 1
    assert (
        capsys.readouterr().err
        == "modelo desconhecido: 'nao-existe'; válidos: bge-m3, e5-base, jina\n"
    )
