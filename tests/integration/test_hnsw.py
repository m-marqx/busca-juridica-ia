import csv
import itertools

import numpy as np
import pytest
from sqlalchemy import event, make_url, text
from sqlalchemy.exc import InvalidRequestError

from projeto_b import avaliacao, busca, config, embeddings, ingestao, modelos
from projeto_b import db as db_mod
from projeto_b.__main__ import main

pytestmark = pytest.mark.integration

COLUNAS = ["modelo", "ef_search", "recall_medio", "recall_min", "p95_ms_indice", "p95_ms_exata"]
GRADE = [40, 100, 200, 400]
RELATORIOS = ["metricas.csv", "latencia.csv", "avisos.txt", "hnsw_recall.csv"]


@pytest.fixture
def sem_seqscan(db, url_teste, monkeypatch):
    """Conexões novas nascem com enable_seqscan=off, inclusive as do avaliar.

    As tabelas dos testes são pequenas demais para o planner escolher o HNSW por custo; o código
    não pode forçá-lo. Devolve um engine com esse ajuste.
    """
    url = make_url(url_teste).update_query_dict({"options": "-c enable_seqscan=off"})
    monkeypatch.setenv("DATABASE_URL", url.render_as_string(hide_password=False))
    eng = db_mod.engine()
    yield eng
    eng.dispose()


N = 1200  # três vezes o maior ef_search: o HNSW não visita o grafo inteiro


def _publicar(db, corpus, vetor):
    """Troca os trechos do mini-corpus por N trechos com vetores de `vetor(texto)`.

    As consultas passam a ser codificadas pela mesma função. Devolve ids e matriz dos vetores.
    """
    ids = [f"{10001 + i % 30}:{i}" for i in range(N)]
    matriz = np.stack([vetor(f"trecho {i}") for i in range(N)])
    corpus.codificador.encode = lambda textos, **kw: np.stack(
        [vetor(t.removeprefix("query: ")) for t in textos]
    )
    with db.begin() as conn:
        conn.exec_driver_sql("DROP INDEX emb_e5_base_hnsw")  # recriado de uma vez, no fim
        conn.exec_driver_sql("DELETE FROM trecho")
        conn.execute(
            text("INSERT INTO trecho VALUES (:id, :doc, :i, :texto, 2)"),
            [
                {"id": id_, "doc": id_.split(":")[0], "i": i, "texto": f"trecho {i}"}
                for i, id_ in enumerate(ids)
            ],
        )
        conn.execute(
            text("INSERT INTO emb_e5_base VALUES (:id, :vetor)"),
            [{"id": id_, "vetor": v} for id_, v in zip(ids, matriz, strict=True)],
        )
        db_mod.criar_tabela_emb(conn, "e5-base", 768)
        conn.exec_driver_sql("ANALYZE")
    return ids, matriz


@pytest.fixture
def vizinhos(corpus_mini, db):
    """N trechos em 6 dimensões embutidas em 768, onde o HNSW acha todos os vizinhos.

    Devolve (vetor da consulta, ids dos n mais próximos): estes saem do numpy, fora do banco.
    """
    base = np.random.default_rng(7).normal(size=(6, 768))

    def vetor(texto):
        v = corpus_mini.vetor(texto, 6) @ base
        return (v / np.linalg.norm(v)).astype(np.float32)

    ids, matriz = _publicar(db, corpus_mini, vetor)

    def mais_proximos(consulta, n):
        qv = vetor(consulta)
        cossenos = matriz.astype(np.float64) @ qv.astype(np.float64)
        ordem = np.argsort(-cossenos)
        assert cossenos[ordem[n - 1]] - cossenos[ordem[n]] > 1e-5  # fronteira sem empate
        return qv, [ids[i] for i in ordem[:n]]

    return mais_proximos


@pytest.fixture
def vetores_dispersos(corpus_mini, db):
    """N trechos com vetores aleatórios em 768 dimensões: o HNSW perde vizinhos com ef_search 40."""
    return _publicar(db, corpus_mini, corpus_mini.vetor)


def _consultas(db):
    with db.connect() as conn:
        return conn.scalars(text("SELECT texto FROM consulta ORDER BY grupo, id")).all()


def _mostrar(conn, nome):
    return conn.exec_driver_sql(f"SHOW {nome}").scalar()


def _usos_do_hnsw(conn):
    """Vezes que o índice foi de fato usado: contador do PostgreSQL, não o EXPLAIN."""
    with conn.begin():
        conn.exec_driver_sql("SELECT pg_stat_force_next_flush()")
    with conn.begin():
        return conn.scalar(text("SELECT pg_stat_get_numscans('emb_e5_base_hnsw'::regclass)"))


def test_exata_aproximada_exata_na_mesma_conexao(vizinhos, db, sem_seqscan):
    # 15 buscas por trecho: depois de 5 o psycopg prepara a consulta, e depois de mais 5 o
    # PostgreSQL poderia reutilizar o plano feito com os ajustes do caminho anterior.
    qvs = [vizinhos(f"consulta {i}", 300)[0] for i in range(15)]
    with sem_seqscan.connect() as conn:
        for exata, ef, usos in [
            (True, 400, 0),
            (False, 400, 15),
            (True, 400, 0),
            (False, 40, 15),
            (True, 40, 0),
        ]:
            antes = _usos_do_hnsw(conn)
            for i, qv in enumerate(qvs):
                esperado = vizinhos(f"consulta {i}", 300)[1]
                achados = busca.densa_trechos(conn, qv, "e5-base", 300, exata, ef)
                if exata or ef == 400:
                    assert achados == esperado
                plano = busca.plano_trechos(conn, qv, "e5-base", 300, exata, ef)
                avaliacao.conferir_plano(plano, "e5-base", None if exata else ef)
            assert _usos_do_hnsw(conn) - antes == usos

        # Nada fica para a transação seguinte.
        assert not conn.in_transaction()
        assert _mostrar(conn, "enable_indexscan") == "on"
        assert _mostrar(conn, "enable_seqscan") == "off"  # o da conexão, de sem_seqscan
        assert _mostrar(conn, "hnsw.ef_search") == "40"  # padrão do pgvector
        assert _mostrar(conn, "plan_cache_mode") == "auto"


@pytest.mark.parametrize("exata", [True, False])
def test_transacao_aberta_e_recusada_sem_ser_encerrada(corpus_mini, db, exata):
    qv = corpus_mini.vetor("consulta")
    with db.connect() as conn:
        conn.execute(text("DELETE FROM qrel"))  # transação de quem chama, pelo autobegin
        with pytest.raises(InvalidRequestError):
            busca.densa_trechos(conn, qv, "e5-base", 300, exata, 40)
        assert conn.scalar(text("SELECT count(*) FROM qrel")) == 0  # continua a mesma
        conn.rollback()
        assert conn.scalar(text("SELECT count(*) FROM qrel")) > 0


def test_modelo_desconhecido_levanta_keyerror(db):
    with db.connect() as conn, pytest.raises(KeyError):
        busca.densa_trechos(conn, np.zeros(768), "emb_e5_base; DROP TABLE trecho", 1, True, 40)


def _ouvir(conn):
    """Consultas de vizinhos executadas em `conn`, com os ajustes vigentes no servidor em cada."""
    ouvidas = []

    def ouvir(conn, cursor, statement, parameters, context, executemany):
        if "<=>" in statement:
            ajustes = [
                cursor.connection.execute(f"SHOW {nome}").fetchone()[0]
                for nome in ("hnsw.ef_search", "hnsw.iterative_scan", "enable_seqscan")
            ]
            ouvidas.append((statement, *ajustes))

    event.listen(conn, "after_cursor_execute", ouvir)
    return ouvidas


def test_medicao_e_busca_real_executam_a_mesma_consulta_com_os_mesmos_ajustes(
    corpus_mini, db, monkeypatch
):
    monkeypatch.setitem(modelos.EF_SEARCH, "e5-base", 77)
    monkeypatch.setitem(modelos.EF_SEARCH, "bge-m3", 88)
    qv = corpus_mini.vetor("consulta")
    with db.connect() as conn:
        ouvidas = _ouvir(conn)
        for ef in GRADE:
            busca.densa_trechos(conn, qv, "e5-base", 300, False, ef)
            busca.plano_trechos(conn, qv, "e5-base", 300, False, ef)
        busca.densa(conn, "consulta", "e5-base", ef_search=55)
        busca.densa(conn, "consulta", "e5-base")  # sem ef_search: o padrão do modelo
        busca.hibrida(conn, "consulta", "e5-base")

    trechos = ouvidas[0][0]
    efs = [ef for ef in GRADE for _ in range(2)] + [55, 77, 77]
    assert [o[1:] for o in ouvidas] == [(str(ef), "strict_order", "on") for ef in efs]
    assert "ORDER BY vetor <=> " in trechos
    for statement, *_ in ouvidas:
        # Os binds têm o mesmo nome nas duas: o texto medido está inteiro dentro da busca real.
        assert trechos in statement


def _ler_csv(nome="hnsw_recall.csv"):
    with open(config.pasta_resultados() / nome, encoding="utf-8", newline="") as f:
        return list(csv.reader(f))


def _avisos():
    return (config.pasta_resultados() / "avisos.txt").read_text(encoding="utf-8").splitlines()


def test_avaliar_hnsw_grava_a_grade_e_imprime_a_escolha(vizinhos, sem_seqscan, capsys):
    padrao = dict(modelos.EF_SEARCH)

    assert main(["avaliar", "--modelos", "e5-base", "--hnsw"]) == 0

    cabecalho, *linhas = _ler_csv()
    assert cabecalho == COLUNAS
    assert [(r[0], int(r[1])) for r in linhas] == [("e5-base", ef) for ef in GRADE]
    assert linhas[-1][2:4] == ["1.0", "1.0"]  # ef_search 400 acha os 300 vizinhos conhecidos
    for r in linhas:
        assert 0 <= float(r[3]) <= float(r[2]) <= 1
        assert float(r[4]) > 0 and float(r[5]) > 0
    escolhido = next(int(r[1]) for r in linhas if float(r[2]) >= 0.95)
    assert f"avaliar: ef_search escolhido para e5-base: {escolhido} " in capsys.readouterr().out
    assert modelos.EF_SEARCH == padrao  # o comando não altera o padrão
    # A grade base sai junto.
    assert [r[:2] for r in _ler_csv("latencia.csv")[1:]] == [
        ["lexical", "-"],
        ["bm25", "-"],
        ["densa", "e5-base"],
        ["hibrida", "e5-base"],
    ]
    assert len(_ler_csv("metricas.csv")) == 1 + 4 * 3
    assert _avisos() == ["102\tG3"]


def test_vizinhos_perdidos_pelo_hnsw_baixam_o_recall(vetores_dispersos, db, sem_seqscan):
    ids, matriz = vetores_dispersos
    avaliacao.avaliar(modelos=["e5-base"], hnsw=True)

    perdas = {int(r[1]): (float(r[2]), float(r[3])) for r in _ler_csv()[1:]}
    # Recalculado fora do avaliador, com a referência do numpy.
    recalls = []
    with sem_seqscan.connect() as conn:
        for consulta in _consultas(db):
            qv = embeddings.codificar_consulta("e5-base", consulta)
            exatos = {ids[i] for i in np.argsort(-(matriz @ qv))[:300]}
            achados = busca.densa_trechos(conn, qv, "e5-base", 300, False, 40)
            recalls.append(len(exatos & set(achados)) / 300)
    assert perdas[40] == pytest.approx((sum(recalls) / len(recalls), min(recalls)), abs=1e-6)
    # Em 25 reconstruções do índice: 0,941 a 0,948 com ef_search 40 e sempre 1,0 com 400.
    assert perdas[40][0] < 0.97 < perdas[400][0]


def test_corpus_menor_que_300_divide_pelo_top_exato(corpus_mini, sem_seqscan):
    # O mini-corpus tem 33 trechos: dividido por 300, o recall seria 0,11.
    avaliacao.avaliar(modelos=["e5-base"], hnsw=True)

    assert [r[2:4] for r in _ler_csv()[1:]] == [["1.0", "1.0"]] * 4


def _resultados():
    return {p.name: p.read_bytes() for p in config.pasta_resultados().iterdir()}


def _gravar_anteriores():
    """Relatórios de uma rodada anterior, que uma rodada inválida não pode mudar."""
    for nome in RELATORIOS:
        (config.pasta_resultados() / nome).write_bytes(f"anterior {nome}".encode())
    return _resultados()


def _falha_sem_escolher(capsys, motivo):
    capsys.readouterr()
    assert main(["avaliar", "--modelos", "e5-base", "--hnsw"]) == 1
    saida = capsys.readouterr()
    assert motivo in saida.err
    assert "ef_search escolhido" not in saida.out
    assert "avaliar: lexical" not in saida.out  # falhou antes da grade base
    return saida.out


def test_dois_planos_exatos_invalidam_a_rodada(corpus_mini, capsys):
    # Sem forçar o HNSW, o planner lê a tabela pequena nos dois caminhos: recall 1,0 sem índice.
    antes = _gravar_anteriores()
    saida = _falha_sem_escolher(capsys, "plano inesperado em emb_e5_base (ef_search=40)")
    assert "avaliar: hnsw" not in saida  # nem começou a medir
    assert _resultados() == antes


def test_indice_incorreto_invalida_a_rodada(corpus_mini, db, sem_seqscan, capsys):
    with db.begin() as conn:
        conn.exec_driver_sql("ALTER INDEX emb_e5_base_hnsw RENAME TO outro_hnsw")
    antes = _gravar_anteriores()
    saida = _falha_sem_escolher(capsys, "outro_hnsw")
    assert "avaliar: hnsw" not in saida
    assert _resultados() == antes


def test_indice_que_muda_durante_a_medicao_invalida_a_rodada(
    corpus_mini, db, sem_seqscan, capsys, monkeypatch
):
    densa_trechos = busca.densa_trechos

    def trocar_indice_na_segunda_configuracao(conn, vetor, modelo, n, exata, ef_search):
        if ef_search == 100:
            with db.begin() as outra:
                outra.exec_driver_sql("ALTER INDEX IF EXISTS emb_e5_base_hnsw RENAME TO outro_hnsw")
        return densa_trechos(conn, vetor, modelo, n, exata, ef_search)

    monkeypatch.setattr(busca, "densa_trechos", trocar_indice_na_segunda_configuracao)
    antes = _gravar_anteriores()
    saida = _falha_sem_escolher(capsys, "(ef_search=100)")
    assert "avaliar: hnsw e5-base ef_search=100" in saida
    assert _resultados() == antes


def test_grade_incompleta_invalida_a_rodada(corpus_mini, sem_seqscan, capsys, monkeypatch):
    medir = avaliacao._medir_hnsw
    linhas = []

    def sem_a_ultima(*args):
        linhas.extend(medir(*args)[:-1])
        return linhas

    monkeypatch.setattr(avaliacao, "_medir_hnsw", sem_a_ultima)
    antes = _gravar_anteriores()
    _falha_sem_escolher(capsys, "grade incompleta: faltam os ef_search [400]")
    assert [r["recall_medio"] for r in linhas] == [1.0, 1.0, 1.0]
    assert _resultados() == antes


def test_sem_modelo_disponivel_nao_ha_o_que_medir(corpus_mini, capsys):
    antes = _gravar_anteriores()
    assert main(["avaliar", "--modelos", "bge-m3", "--hnsw"]) == 1
    assert "nenhum modelo disponível" in capsys.readouterr().err
    assert _resultados() == antes


def test_hnsw_so_dos_modelos_pedidos_sem_tocar_na_jina(
    corpus_mini, db, sem_seqscan, monkeypatch, capsys
):
    # Jina publicada e com chave: qualquer codificação de consulta dela falharia (fixture mini).
    ingestao.ingerir(["bge-m3"])
    monkeypatch.setenv("JINA_MODEL", "jina-a")
    with db.begin() as conn:
        db_mod.preparar_modelo(conn, "jina", substituir=False)
        conn.exec_driver_sql("INSERT INTO emb_jina SELECT * FROM emb_bge_m3")
        db_mod.atualizar_disponibilidade(conn)
        assert db_mod.motivo_indisponivel(conn, "jina") is None
    capsys.readouterr()

    assert main(["avaliar", "--modelos", "e5-base,bge-m3", "--hnsw"]) == 0

    esperado = [[m, str(ef)] for m in ("e5-base", "bge-m3") for ef in GRADE]
    assert [r[:2] for r in _ler_csv()[1:]] == esperado
    saida = capsys.readouterr().out
    assert "ef_search escolhido para e5-base: 40 " in saida
    assert "ef_search escolhido para bge-m3: 40 " in saida
    assert "jina" not in saida


@pytest.fixture
def medicao_falsa(corpus_mini, monkeypatch):
    """densa_trechos e plano_trechos falsos: recall por ef_search e relógio sob controle.

    A exata acha 20 trechos; a aproximada, os `acertos[ef][i]` primeiros deles na i-ésima consulta.
    Devolve (relogio, chamadas) a partir de `acertos` e do tempo em segundos de cada busca.
    """

    def preparar(consultas, acertos, tempo=lambda ef, i: 0):
        agora, chamadas = 0, []

        def gastar(segundos):
            nonlocal agora
            agora += segundos

        encode = corpus_mini.codificador.encode
        ordem = {}

        def encode_de_1000_s(textos, **kw):
            gastar(1000)
            vetores = encode(textos, **kw)
            for t, v in zip(textos, vetores, strict=True):
                ordem[v.tobytes()] = consultas.index(t.removeprefix("query: "))
            return vetores

        def densa_trechos(conn, vetor, modelo, n, exata, ef_search):
            assert (modelo, n) == ("e5-base", 300)
            ef, i = None if exata else ef_search, ordem[vetor.tobytes()]
            chamadas.append((ef, i))
            gastar(tempo(ef, i) if [e for e, _ in chamadas].count(ef) > 10 else 5000)
            quantos = 20 if exata else acertos[ef][i % len(acertos[ef])]
            return [f"t{j}" for j in range(quantos)]

        def plano_trechos(conn, vetor, modelo, n, exata, ef_search):
            gastar(7000)
            no = {"Node Type": "Seq Scan", "Relation Name": "emb_e5_base"}
            if not exata:
                no |= {"Node Type": "Index Scan", "Index Name": "emb_e5_base_hnsw"}
            return {"Node Type": "Limit", "Plans": [no]}

        monkeypatch.setattr(corpus_mini.codificador, "encode", encode_de_1000_s)
        monkeypatch.setattr(busca, "densa_trechos", densa_trechos)
        monkeypatch.setattr(busca, "plano_trechos", plano_trechos)
        return (lambda: agora), chamadas

    return preparar


def test_recall_medio_e_minimo_e_escolha_na_meta_exata(
    corpus_mini, db, medicao_falsa, monkeypatch, capsys
):
    monkeypatch.setitem(modelos.EF_SEARCH, "e5-base", 77)  # o padrão muda com a medição (RF09.4)
    acertos = {40: [18, 20, 18], 100: [18, 20], 200: [19], 400: [20]}
    medicao_falsa(_consultas(db), acertos)

    assert main(["avaliar", "--modelos", "e5-base", "--hnsw"]) == 0

    assert [r[1:4] for r in _ler_csv()[1:]] == [
        ["40", "0.933333", "0.9"],
        ["100", "0.95", "0.9"],
        ["200", "0.95", "0.95"],
        ["400", "1.0", "1.0"],
    ]
    # Média de exatamente 0,95 atinge a meta.
    assert "ef_search escolhido para e5-base: 100 (em uso: 77)" in capsys.readouterr().out
    assert _avisos() == ["102\tG3"]


def test_nenhum_ef_search_na_meta_usa_400_e_avisa(corpus_mini, db, medicao_falsa, capsys):
    medicao_falsa(_consultas(db), dict.fromkeys(GRADE, [18, 19]))

    assert main(["avaliar", "--modelos", "bge-m3,e5-base", "--hnsw"]) == 0

    assert "ef_search escolhido para e5-base: 400 " in capsys.readouterr().out
    consulta, pulado, hnsw = _avisos()  # o aviso novo não apaga os outros
    assert consulta == "102\tG3"
    assert pulado.startswith("pulado: modelo 'bge-m3'")
    assert hnsw == (
        "hnsw: modelo 'e5-base': nenhum ef_search atingiu recall médio de 0.95; usar 400"
    )


def test_tempos_do_hnsw_sem_codificacao_aquecimento_nem_explain(corpus_mini, db, medicao_falsa):
    with db.begin() as conn:  # 12 consultas no total, mais que as 10 do aquecimento da grade
        for i in range(6):
            conn.execute(
                text("INSERT INTO consulta VALUES (:id, 'G1', :t)"), {"id": f"x{i}", "t": f"x{i}"}
            )
    # Tempos medidos: 1 a 12 s na aproximada, vezes ef/100; 101 a 112 s na exata.
    relogio, chamadas = medicao_falsa(
        _consultas(db),
        dict.fromkeys(GRADE, [20]),
        lambda ef, i: 101 + i if ef is None else (i + 1) * ef / 100,
    )

    avaliacao.avaliar([("densa", "e5-base")], hnsw=True, relogio=relogio)

    # Posição 10,45 entre 1 e 12 s; a exata é medida uma vez e repetida nas quatro linhas.
    assert [r[4:] for r in _ler_csv()[1:]] == [
        ["4580.0", "111450.0"],
        ["11450.0", "111450.0"],
        ["22900.0", "111450.0"],
        ["45800.0", "111450.0"],
    ]
    # Cada configuração: as 12 consultas descartadas e as mesmas 12 medidas, na ordem.
    passada = [*range(12), *range(12)]
    assert chamadas == [(ef, i) for ef, i in itertools.product([None, *GRADE], passada)]
    # Um vetor por consulta para as cinco configurações; os outros 22 são da busca densa.
    assert len(corpus_mini.codificador.textos) - _textos_da_ingestao(db) == 12 + 22


def _textos_da_ingestao(db):
    with db.connect() as conn:
        return conn.scalar(text("SELECT count(DISTINCT texto) FROM trecho"))
