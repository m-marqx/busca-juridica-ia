import csv
import io
import json

import pytest
from sqlalchemy import text

from projeto_b import avaliacao, busca, config, embeddings, ingestao, modelos, rerank
from projeto_b.__main__ import main

pytestmark = pytest.mark.integration

COLUNAS = [
    "revisao_id",
    "consulta_id",
    "grupo",
    "posicao",
    "documento_id",
    "enunciado",
    "nota_manual",
]
DOCS = [str(10001 + i) for i in range(30)]
# Sorteio com semente 42 entre os ids 1–10, 51–60 e 101–110, ordenados como texto.
AMOSTRA = {
    "G1": ["10", "1", "4", "9", "6", "5", "8"],
    "G2": ["59", "52", "57", "51", "58", "56", "60"],
    "G3": ["104", "109", "101", "105", "102", "107"],
}
BUSCADOR = avaliacao._buscador
VAZIA = "1"  # sorteada, sem nenhum resultado
JULGADA = "51"  # sorteada, com o top 10 inteiro no gabarito


@pytest.fixture
def revisao(corpus_mini, db, monkeypatch):
    """Dez consultas por grupo e rankings fixos por par; o par escolhido é (densa, e5-base).

    Devolve os rankings, mutáveis: (modo, modelo) -> texto da consulta -> documentos.
    """
    ingestao.ingerir(["bge-m3"])
    with db.begin() as conn:
        conn.execute(text("DELETE FROM qrel"))
        conn.execute(text("DELETE FROM consulta"))
        ids = [
            (g, str(i0 + i)) for g, i0 in (("G1", 1), ("G2", 51), ("G3", 101)) for i in range(10)
        ]
        for grupo, id_ in ids:
            conn.execute(
                text("INSERT INTO consulta VALUES (:i, :g, :t)"),
                {"i": id_, "g": grupo, "t": f"pergunta {id_}"},
            )
            # Julgados: 10001 a 10008; na consulta JULGADA, também 10009 e 10010.
            # O 10008 tem nota 0, que também é um julgamento: nunca vai para o CSV.
            for doc in DOCS[: 10 if id_ == JULGADA else 8]:
                conn.execute(
                    text("INSERT INTO qrel VALUES (:c, :d, :n)"),
                    {"c": id_, "d": doc, "n": 0 if doc == "10008" else 1},
                )
    textos = [f"pergunta {id_}" for _, id_ in ids]
    rankings = {
        ("lexical", "-"): {t: DOCS[:8] for t in textos},
        ("bm25", "-"): {t: DOCS[:8] for t in textos},
        # Dois não julgados por consulta, nas posições 9 e 10.
        ("densa", "e5-base"): {t: DOCS[:10] for t in textos} | {f"pergunta {VAZIA}": []},
        ("hibrida", "e5-base"): {t: DOCS[:9] for t in textos},
        ("densa", "bge-m3"): {t: DOCS[:8] for t in textos},
        ("hibrida", "bge-m3"): {t: DOCS[:8] for t in textos},
    }

    def buscador(conn, modo, modelo):
        return lambda texto: [
            busca.Resultado(d, 1.0, i) for i, d in enumerate(rankings[modo, modelo][texto], 1)
        ]

    monkeypatch.setattr(avaliacao, "_buscador", buscador)
    return rankings


def _pastas():
    raiz = config.DATA_DIR / "revisoes" / "julgados"
    return {p.name: p for p in raiz.iterdir()} if raiz.exists() else {}


def _rodar(*args):
    """Roda a CLI e devolve a pasta da revisão citada em avisos.txt."""
    assert main(["avaliar", "--revisao", *(args or ["--modelos", "e5-base"])]) == 0
    return _pastas()[_aviso().split()[1]]


def _aviso():
    avisos = (config.DATA_DIR / "resultados" / "avisos.txt").read_text(encoding="utf-8")
    (linha,) = [a for a in avisos.splitlines() if a.startswith("revisao ")]
    return linha


def _manifesto(pasta):
    return json.loads((pasta / "manifesto.json").read_text(encoding="utf-8"))


def _linhas(pasta):
    conteudo = (pasta / "revisao_julgados.csv").read_text(encoding="utf-8-sig")
    return list(csv.DictReader(io.StringIO(conteudo), delimiter=";"))


def _gravar(pasta, linhas, separador=";", encoding="utf-8-sig"):
    saida = io.StringIO()
    escritor = csv.DictWriter(saida, COLUNAS, delimiter=separador, lineterminator="\r\n")
    escritor.writeheader()
    escritor.writerows(linhas)
    (pasta / "revisao_julgados.csv").write_bytes(saida.getvalue().encode(encoding))


def _anotar(pasta, *notas, **kw):
    linhas = _linhas(pasta)
    for linha, nota in zip(linhas, notas, strict=False):
        linha["nota_manual"] = nota
    _gravar(pasta, linhas, **kw)
    return (pasta / "revisao_julgados.csv").read_bytes()


def test_manifesto_com_20_consultas_e_csv_so_com_nao_julgados(revisao, db):
    pasta = _rodar()

    m = _manifesto(pasta)
    assert m["revisao_id"] == pasta.name
    assert (m["modo"], m["modelo"], m["semente"]) == ("densa", "e5-base", 42)
    assert m["identidade_modelo"]["modelo_id"] == "intfloat/multilingual-e5-base"
    assert {k: m["parametros"][k] for k in ("k", "n_trechos", "ef_search")} == {
        "k": 10,
        "n_trechos": 300,
        "ef_search": modelos.EF_SEARCH["e5-base"],
    }
    assert m["corpus"] and m["qrels"]
    sorteadas = {g: [a["consulta_id"] for a in m["amostra"] if a["grupo"] == g] for g in AMOSTRA}
    assert sorteadas == AMOSTRA
    assert [len(ids) for ids in sorteadas.values()] == [7, 7, 6]
    assert all(a["texto"] == f"pergunta {a['consulta_id']}" for a in m["amostra"])
    rankings = {a["consulta_id"]: a["ranking"] for a in m["amostra"]}
    assert rankings == {c: [] if c == VAZIA else DOCS[:10] for c in rankings}

    # Nas outras 18 consultas, só as posições 9 e 10 não têm julgamento.
    with db.connect() as conn:
        enunciados = dict(conn.execute(text("SELECT id, enunciado FROM documento")).all())
    esperado = [
        dict(zip(COLUNAS, [pasta.name, c, g, p, d, enunciados[d], ""], strict=True))
        for g, ids in AMOSTRA.items()
        for c in ids
        if c not in (VAZIA, JULGADA)
        for p, d in (("9", "10009"), ("10", "10010"))
    ]
    assert _linhas(pasta) == esperado
    # BOM e ";": o Excel em português abre em colunas e com acentos.
    inicio = (pasta / "revisao_julgados.csv").read_bytes()
    assert inicio.startswith(b"\xef\xbb\xbf" + ";".join(COLUNAS).encode() + b"\n")


def test_empate_do_pior_par_pela_ordem_alfabetica(revisao):
    # Médias iguais, mas em float a híbrida somaria 0,1 + 0,2 = 0,30000000000000004 contra 0,3.
    sem = {t: DOCS[20:] for t in revisao["lexical", "-"]}
    um, dois, tres = ([*DOCS[:n], *DOCS[20 : 30 - n]] for n in (1, 2, 3))
    revisao["lexical", "-"] = sem | {"pergunta 1": tres}
    revisao["hibrida", "e5-base"] = sem | {"pergunta 1": um, "pergunta 2": dois}

    m = _manifesto(_rodar())

    assert (m["modo"], m["modelo"]) == ("hibrida", "e5-base")
    assert {k: m["parametros"][k] for k in ("n_lex", "n_densa", "k_rrf")} == {
        "n_lex": 100,
        "n_densa": 100,
        "k_rrf": 60,
    }


def test_lista_menor_que_10_divide_pelos_documentos_devolvidos(revisao):
    # Um só resultado, julgado: Judged@10 = 1, e não 1/10 nem 0, que fariam da lexical o pior par.
    revisao["lexical", "-"] = {t: DOCS[:1] for t in revisao["lexical", "-"]}

    m = _manifesto(_rodar())

    assert (m["modo"], m["modelo"]) == ("densa", "e5-base")


def test_revisao_parcial_completa_e_sem_notas(revisao):
    pasta = _rodar()
    prefixo = (
        f"revisao {pasta.name} (densa e5-base): consultas sorteadas: 20; consultas com itens: 18; "
        "consultas avaliadas (sem item pendente): "
    )
    assert _aviso() == (
        prefixo + "0; itens pendentes: 36; itens avaliados: 0; notas positivas: indefinido"
    )

    # Só a primeira consulta fica completa; a segunda tem um dos dois itens.
    anotado = _anotar(pasta, "0", "2", "3")
    assert _rodar() == pasta
    assert _aviso() == (
        prefixo + "1; itens pendentes: 33; itens avaliados: 3; notas positivas: 66.7%"
    )
    assert (pasta / "revisao_julgados.csv").read_bytes() == anotado

    _anotar(pasta, *["0", "1", "2", "3"] * 9)
    _rodar()
    assert _aviso() == (
        prefixo + "18; itens pendentes: 0; itens avaliados: 36; notas positivas: 75.0%"
    )


def test_outro_modelo_na_rodada_preserva_as_notas(revisao):
    pasta = _rodar("--modelos", "e5-base")
    anotado = _anotar(pasta, "1", "0")

    assert _rodar("--modelos", "bge-m3,e5-base") == pasta

    assert list(_pastas()) == [pasta.name]
    assert (pasta / "revisao_julgados.csv").read_bytes() == anotado
    assert "itens avaliados: 2" in _aviso()
    metricas = (config.DATA_DIR / "resultados" / "metricas.csv").read_text(encoding="utf-8")
    assert "densa,bge-m3" in metricas


def _executar(sql):
    def mudar(rankings, db, monkeypatch):
        with db.begin() as conn:
            conn.exec_driver_sql(sql)

    return mudar


def _mudar_ranking(rankings, db, monkeypatch):
    # Mesmos documentos, só a ordem muda.
    lista = rankings["densa", "e5-base"]
    lista[f"pergunta {AMOSTRA['G1'][0]}"] = [DOCS[1], DOCS[0], *DOCS[2:10]]


def _mudar_par(rankings, db, monkeypatch):
    rankings["lexical", "-"] = {t: DOCS[20:] for t in rankings["lexical", "-"]}


def _mudar_configuracao(rankings, db, monkeypatch):
    monkeypatch.setitem(modelos.EF_SEARCH, "e5-base", 123)


def _mudar_revisao_do_modelo(rankings, db, monkeypatch):
    novo = modelos.MODELOS["e5-base"]._replace(revisao="b" * 40)
    monkeypatch.setitem(modelos.MODELOS, "e5-base", novo)
    with db.begin() as conn:  # publicado com a mesma identidade; senão avaliar pularia o modelo
        conn.execute(
            text("UPDATE modelo_emb SET identidade = CAST(:i AS jsonb) WHERE slug = 'e5-base'"),
            {"i": json.dumps(embeddings.identidade_atual("e5-base"))},
        )


def _mudar_consulta_nao_sorteada(rankings, db, monkeypatch):
    assert "2" not in AMOSTRA["G1"]
    for lista in rankings.values():
        lista["outra pergunta"] = lista["pergunta 2"]
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE consulta SET texto = 'outra pergunta' WHERE id = '2'")


def _mudar_grupo_fora_da_amostra(rankings, db, monkeypatch):
    # Troca de grupo que mantém tamanhos e posições: a amostra sorteada continua a mesma.
    assert "2" not in AMOSTRA["G1"] and "110" not in AMOSTRA["G3"]
    with db.begin() as conn:
        conn.exec_driver_sql(
            "UPDATE consulta SET grupo = CASE id WHEN '2' THEN 'G3' ELSE 'G1' END "
            "WHERE id IN ('2', '110')"
        )


@pytest.mark.parametrize(
    "mudar",
    [
        _mudar_par,
        _mudar_configuracao,
        _mudar_revisao_do_modelo,
        _mudar_ranking,
        _executar("UPDATE documento SET excerto = 'outro' WHERE id = '10030'"),
        _mudar_consulta_nao_sorteada,
        _mudar_grupo_fora_da_amostra,
        _executar("UPDATE trecho SET texto = 'outro' WHERE id = '10030:0'"),
        _executar("UPDATE qrel SET nota = 2 WHERE consulta_id = '1' AND documento_id = '10001'"),
    ],
    ids=[
        "par",
        "configuracao",
        "revisao-do-modelo",
        "ranking",
        "corpus",
        "consulta-nao-sorteada",
        "grupo-fora-da-amostra",
        "trecho",
        "gabarito",
    ],
)
def test_mudanca_cria_revisao_vazia_sem_apagar_a_anterior(revisao, db, monkeypatch, mudar):
    antiga = _rodar()
    anotado = _anotar(antiga, "3", "1")

    mudar(revisao, db, monkeypatch)
    nova = _rodar()

    assert nova != antiga
    m = _manifesto(nova)  # só o caso "par" troca o par; nos outros, a causa é a mudança pedida
    assert ((m["modo"], m["modelo"]) == ("densa", "e5-base")) == (mudar is not _mudar_par)
    assert set(_pastas()) == {antiga.name, nova.name}
    assert (antiga / "revisao_julgados.csv").read_bytes() == anotado
    assert {linha["nota_manual"] for linha in _linhas(nova)} == {""}
    assert "itens avaliados: 0" in _aviso()


@pytest.mark.parametrize(
    ("separador", "encoding"), [(";", "utf-8-sig"), (",", "utf-8"), (";", "cp1252")]
)
def test_aceita_csv_salvo_pelo_excel(revisao, separador, encoding):
    pasta = _rodar()
    anotado = _anotar(pasta, "2,0", "0.0", " 1 ", separador=separador, encoding=encoding)

    assert _rodar() == pasta

    assert (pasta / "revisao_julgados.csv").read_bytes() == anotado
    assert "itens avaliados: 3; notas positivas: 66.7%" in _aviso()


def test_linha_sem_o_separador_final_e_item_pendente(revisao):
    # O Excel pode omitir a última coluna das linhas em que ela está vazia.
    pasta = _rodar()
    caminho = pasta / "revisao_julgados.csv"
    caminho.write_bytes(_anotar(pasta, "2", "0").replace(b";\r\n", b"\r\n"))

    assert _rodar() == pasta

    assert "itens pendentes: 34; itens avaliados: 2; notas positivas: 50.0%" in _aviso()


@pytest.mark.parametrize(
    "par", [("lexical", "-"), ("bm25", "-"), ("densa", "e5-base"), ("hibrida", "e5-base")]
)
def test_repetir_com_a_busca_real_retoma_a_mesma_revisao(revisao, monkeypatch, par):
    monkeypatch.setattr(avaliacao, "_buscador", BUSCADOR)
    avaliacao.avaliar([par], revisao=True)
    (pasta,) = _pastas().values()
    antes = (pasta / "manifesto.json").read_bytes()

    avaliacao.avaliar([par], revisao=True)

    assert list(_pastas()) == [pasta.name]
    assert (pasta / "manifesto.json").read_bytes() == antes
    m = _manifesto(pasta)
    assert (m["modo"], m["modelo"], m["parametros"]["k"]) == (*par, 10)


def _com_nota(nota):
    return lambda linhas: [linhas[0] | {"nota_manual": nota}, *linhas[1:]]


@pytest.mark.parametrize(
    ("editar", "mensagem"),
    [
        (_com_nota("4"), "linha 2: nota '4' inválida"),
        (_com_nota("-1"), "linha 2: nota '-1' inválida"),
        (_com_nota("1,5"), "linha 2: nota '1,5' inválida"),
        (_com_nota("sim"), "linha 2: nota 'sim' inválida"),
        (lambda ls: [*ls, ls[0]], "linha 38: item duplicado"),
        (lambda ls: ls[1:], "faltam 1 itens do manifesto"),
        (lambda ls: [ls[0] | {"documento_id": "10001"}, *ls[1:]], "linha 2: não corresponde"),
        (lambda ls: [ls[0] | {"revisao_id": "outra"}, *ls[1:]], "linha 2: não corresponde"),
    ],
    ids=["4", "negativa", "fracao", "texto", "duplicata", "faltando", "documento", "revisao"],
)
def test_csv_invalido_sai_com_1_sem_mudar_nada(revisao, capsys, editar, mensagem):
    pasta = _rodar()
    _gravar(pasta, editar(_linhas(pasta)))
    pastas = [pasta, config.DATA_DIR / "resultados"]
    antes = {p: p.read_bytes() for d in pastas for p in d.iterdir()}

    assert main(["avaliar", "--modelos", "e5-base", "--revisao"]) == 1

    erro = capsys.readouterr().err
    assert mensagem in erro and "revisao_julgados.csv" in erro
    assert {p: p.read_bytes() for d in pastas for p in d.iterdir()} == antes


def test_cabecalho_alterado_e_recusado(revisao, capsys):
    pasta = _rodar()
    caminho = pasta / "revisao_julgados.csv"
    caminho.write_bytes(caminho.read_bytes().replace(b"nota_manual", b"nota"))
    antes = caminho.read_bytes()

    assert main(["avaliar", "--modelos", "e5-base", "--revisao"]) == 1

    assert "cabeçalho diferente" in capsys.readouterr().err
    assert caminho.read_bytes() == antes


def test_nada_individual_sai_da_pasta_da_revisao(revisao, db):
    pasta = _rodar()
    _anotar(pasta, "3", "1")
    _rodar()

    assert [p.name for p in config.RESULTS_DIR.iterdir()] == ["artigo.csv"]
    with db.connect() as conn:
        textos = conn.scalars(text("SELECT enunciado FROM documento")).all()
        textos += conn.scalars(text("SELECT texto FROM consulta")).all()
    for relatorio in (config.DATA_DIR / "resultados").iterdir():
        conteudo = relatorio.read_text(encoding="utf-8")
        assert not [t for t in textos if t in conteudo], relatorio.name


def test_sem_a_opcao_nao_cria_revisao(revisao):
    assert main(["avaliar", "--modelos", "e5-base"]) == 0
    assert _pastas() == {}


def test_grupo_menor_que_a_amostra_e_recusado(corpus_mini, capsys):
    assert main(["avaliar", "--modelos", "e5-base", "--revisao"]) == 1
    assert "G1 tem 2 consultas, precisa de 7" in capsys.readouterr().err
    assert _pastas() == {}


@pytest.mark.parametrize(
    ("modo", "proprios", "revisao_id"),
    [
        ("densa", {}, "re9ccee000d1588a6"),
        ("hibrida", {"n_lex": 100, "n_densa": 100, "k_rrf": 60}, "r24220b5cf5708cb7"),
    ],
)
def test_dispositivo_da_consulta_nao_entra_na_identidade_da_revisao(
    revisao, monkeypatch, modo, proprios, revisao_id
):
    # Valores de antes de existir a opção: outro id soltaria as notas já preenchidas (AD-011).
    monkeypatch.setitem(modelos.EF_SEARCH, "e5-base", 400)  # o padrão muda com a medição (RF09.4)
    revisao[modo, "e5-base"] = {t: DOCS[20:] for t in revisao[modo, "e5-base"]}  # o pior par

    pasta = _rodar()

    m = _manifesto(pasta)
    assert (m["modo"], m["modelo"]) == (modo, "e5-base")
    assert m["parametros"] == {
        "k": 10,
        "n_trechos": 300,
        "ef_search": 400,
        "trechos": "8f322d3e497c6f0520b8c955a69fff8df0180de17b5c968b9d75a6c7a102826f",
        **proprios,
    }
    assert pasta.name == revisao_id


def test_rerank_na_rodada_nao_muda_o_par_revisado(revisao, monkeypatch):
    # Com rerank, nenhum documento é julgado: seria o pior par, se participasse da escolha.
    monkeypatch.setattr(rerank, "_modelo", lambda: None)
    revisao["hibrida+rerank", "e5-base"] = {t: DOCS[20:] for t in revisao["densa", "e5-base"]}
    pasta = _rodar()
    antes = _anotar(pasta, "2")

    assert _rodar("--modelos", "e5-base", "--rerank") == pasta

    assert (_manifesto(pasta)["modo"], _manifesto(pasta)["modelo"]) == ("densa", "e5-base")
    assert (pasta / "revisao_julgados.csv").read_bytes() == antes
    assert list(_pastas()) == [pasta.name]
