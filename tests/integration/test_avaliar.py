import csv
import re

import pandas as pd
import pytest
from sqlalchemy import text

from projeto_b import avaliacao, busca, config

pytestmark = pytest.mark.integration

METRICAS = ["P@10", "R@10", "MRR@10", "nDCG@10", "Judged@10"]
COLUNAS = ["modo", "modelo", "grupo", "n_consultas", *METRICAS]
GRUPOS = {"G1": ["1", "2"], "G2": ["51", "52"], "G3": ["101", "102"]}


def _ler_csv():
    with open(config.RESULTS_DIR / "metricas.csv", encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def _avisos():
    return (config.RESULTS_DIR / "avisos.txt").read_text(encoding="utf-8").splitlines()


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
    assert sorted(chamadas["lexical"]) == sorted((t, 10) for t in textos)
    assert sorted(chamadas["densa"]) == sorted((t, "e5-base", 10) for t in textos)


def test_media_nan_vira_celula_vazia_no_csv(corpus_mini, db):
    # G3 sem nenhum relevante julgado: R@10 não tem consulta elegível (média NaN).
    with db.begin() as conn:
        conn.execute(text("UPDATE qrel SET nota = 0 WHERE consulta_id IN ('101', '102')"))

    avaliacao.avaliar([("lexical", "-")])

    linhas = (config.RESULTS_DIR / "metricas.csv").read_text(encoding="utf-8").splitlines()
    g3 = [linha for linha in linhas if linha.startswith("lexical,-,G3,")]
    # Judged@10: 101 tem 2 julgados em 10 resultados e 102 tem 1 em 5 (nota 0 conta).
    assert g3 == ["lexical,-,G3,2,0.0,,0.0,0.0,20.0"]
    for linha in linhas[1:]:
        if linha not in g3:
            assert all(re.fullmatch(r"\d+\.\d", v) for v in linha.split(",")[4:]), linha
