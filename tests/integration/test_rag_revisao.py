import csv
import io
import json
import os
import re

import pytest
from sqlalchemy import text

from projeto_b import config, llm, rag
from projeto_b.__main__ import main

pytestmark = pytest.mark.integration

PRINCIPAL, RESERVA = "teste/principal:free", "teste/reserva:free"  # as variáveis do conftest
TEXTO = "Afirmação fundada [1]."
CABECALHO = (
    "execucao_id;modelo_alvo;consulta_id;pergunta;resposta;citacoes;fiel;citacoes_corretas;"
    "observacao"
)
COLUNAS = CABECALHO.split(";")
# Sorteio com semente 42 entre os ids 90 a 124, ordenados como texto ("100" vem antes de "90").
SORTEADAS = (
    "107 101 117 115 99 104 123 103 121 93 97 102 118 113 98 "
    "100 90 106 95 119 108 92 111 110 114 124 91 116 94 122"
).split()


def _pasta():
    return config.DATA_DIR / "revisoes" / "rag"


def _csv():
    return _pasta() / "rag_revisao.csv"


def _metricas():
    return config.DATA_DIR / "resultados" / "rag_metricas.csv"


def _linhas() -> list[dict]:
    conteudo = _csv().read_bytes().decode("utf-8-sig")
    return list(csv.DictReader(io.StringIO(conteudo, newline=""), delimiter=";"))


def _gravar(linhas, separador=";", encoding="utf-8-sig") -> bytes:
    """Regrava o CSV como o Excel: outro separador, outra codificação e CRLF."""
    saida = io.StringIO()
    escritor = csv.DictWriter(saida, COLUNAS, delimiter=separador, lineterminator="\r\n")
    escritor.writeheader()
    escritor.writerows(linhas)
    _csv().write_bytes(saida.getvalue().encode(encoding))
    return _csv().read_bytes()


def _anotar(notas: dict[str, tuple], **kw) -> bytes:
    """notas: consulta_id -> (fiel, citacoes_corretas, observacao), na última execução do CSV."""
    linhas = _linhas()
    ultima = linhas[-1]["execucao_id"]
    for linha in linhas:
        if linha["execucao_id"] == ultima and linha["consulta_id"] in notas:
            linha.update(zip(COLUNAS[6:], notas[linha["consulta_id"]], strict=True))
    return _gravar(linhas, **kw)


def _percentuais() -> list[tuple]:
    with open(_metricas(), encoding="utf-8", newline="") as f:
        return [
            (m["modelo_llm"], m["pct_fiel"], m["pct_citacoes_corretas"]) for m in csv.DictReader(f)
        ]


def _notas(linhas) -> list[tuple]:
    return [tuple(linha[c] for c in ("consulta_id", *COLUNAS[6:])) for linha in linhas]


def _revisar(*args) -> int:
    return main(["avaliar-rag", "--revisao", *args])


@pytest.fixture
def g3_com_35(corpus_bge, db):
    """Ids 90 a 124 no G3; 101 e 102 são do mini-corpus."""
    with db.begin() as conn:
        for i in set(range(90, 125)) - {101, 102}:
            conn.execute(
                text("INSERT INTO consulta VALUES (:i, 'G3', :t)"),
                {"i": str(i), "t": f"questão inventada {i}"},
            )


def test_sorteia_30_do_g3_e_comeca_com_as_notas_vazias(g3_com_35, cliente_falso, capsys):
    publicados = {p: p.read_bytes() for p in config.RESULTS_DIR.iterdir()}
    cliente_falso(*[TEXTO] * 45)

    assert _revisar() == 0

    assert _csv().read_bytes().startswith(f"\ufeff{CABECALHO}\n".encode())
    linhas = _linhas()
    assert len(linhas) == 30
    assert _notas(linhas) == [(c, "", "", "") for c in SORTEADAS]
    respostas = (_pasta() / "rag_respostas.jsonl").read_text(encoding="utf-8").splitlines()
    execucao_id = json.loads(respostas[0])["execucao_id"]
    assert {(li["execucao_id"], li["modelo_alvo"]) for li in linhas} == {(execucao_id, PRINCIPAL)}
    assert linhas[0]["pergunta"] == "questão inventada 107"
    assert {li["resposta"] for li in linhas} == {TEXTO}
    assert _percentuais() == [(PRINCIPAL, "", "")]
    documentos = _pasta() / f"rag_revisao_{execucao_id}.md"
    md = documentos.read_text(encoding="utf-8")
    assert re.findall(r"(?m)^## Consulta (.*)$", md) == SORTEADAS
    saida = capsys.readouterr().out
    assert saida.splitlines()[-4:] == [
        f"avaliar-rag: revisão em {_csv().resolve()}",
        f"avaliar-rag: documentos em {documentos.resolve()}",
        "avaliar-rag: fiel: 0 preenchidas, 30 pendentes",
        "avaliar-rag: citacoes_corretas: 0 preenchidas, 30 pendentes",
    ]
    assert "Afirmação" not in saida and "questão" not in saida
    assert {p: p.read_bytes() for p in config.RESULTS_DIR.iterdir()} == publicados


def test_percentuais_sobre_as_linhas_preenchidas_de_cada_coluna(g3_com_35, cliente_falso, capsys):
    cliente_falso(*[TEXTO] * 45)
    assert _revisar() == 0
    fiel = ["s", " S ", "s", "S", "s", "n", "N"]  # 5/7
    corretas = ["s", "N", " n "]  # 1/3
    notas = {
        c: (f, corretas[i] if i < 3 else "", "")
        for i, (c, f) in enumerate(zip(SORTEADAS, fiel, strict=False))
    }
    anotado = _anotar(notas)
    capsys.readouterr()
    pedidos = cliente_falso()

    assert _revisar() == 0

    assert pedidos == []
    assert _percentuais() == [(PRINCIPAL, "71.4", "33.3")]
    assert _csv().read_bytes() == anotado
    assert capsys.readouterr().out.splitlines()[-2:] == [
        "avaliar-rag: fiel: 7 preenchidas, 23 pendentes",
        "avaliar-rag: citacoes_corretas: 3 preenchidas, 27 pendentes",
    ]

    assert main(["avaliar-rag"]) == 0  # sem a opção, as notas ficam
    assert _percentuais() == [(PRINCIPAL, "71.4", "33.3")]

    _anotar(dict.fromkeys(SORTEADAS, ("", "", "")))
    assert _revisar() == 0
    assert _percentuais() == [(PRINCIPAL, "", "")]


def test_md_traz_pergunta_resposta_e_documentos_do_prompt(corpus_bge, db, cliente_falso):
    with db.begin() as conn:
        palavras = " ".join(f"p{i}" for i in range(1, 302))
        conn.execute(text("UPDATE documento SET excerto = :e, tema = 'Pensão'"), {"e": palavras})
        conn.exec_driver_sql(
            "UPDATE documento SET enunciado = 'Tese [3] ' || id, numacordao = '7', "
            "anoacordao = 2021, area = 'Pessoal'"
        )
        perguntas = dict(conn.execute(text("SELECT id, texto FROM consulta")).all())
    with db.connect() as conn:
        docs = {c: rag.recuperar_documentos(conn, perguntas[c]) for c in ("101", "102")}
    cliente_falso("Uma [1].\nOutra [2].", "Só isto [5].", *[TEXTO] * 10)

    assert _revisar() == 0

    (arquivo,) = _pasta().glob("rag_revisao_*.md")
    md = arquivo.read_text(encoding="utf-8")
    cabecalho, *secoes = re.split(r"(?m)^(?=## Consulta )", md)
    assert "`fiel`: `s` quando tudo o que a resposta da linha afirma está nos documentos" in (
        cabecalho
    )
    assert "`citacoes_corretas`: `s` quando cada citação" in cabecalho
    assert "Recusa: `fiel` é `s` se os documentos realmente não respondem" in cabecalho
    respostas = {"101": "Uma [1].\nOutra [2].", "102": "Só isto [5]."}
    excerto = " ".join(f"p{i}" for i in range(1, 301))  # 300 palavras, como no prompt
    for secao, id_ in zip(secoes, ("101", "102"), strict=True):
        blocos = [
            f"**[{n}]**\n\n- Acórdão: 7/2021\n- Área: Pessoal\n- Tema: Pensão\n"
            f"- Enunciado: Tese (3) {d.id}\n- Excerto: {excerto}\n"
            for n, d in enumerate(docs[id_], 1)
        ]
        assert len(blocos) == 5
        assert (
            secao.strip()
            == "\n".join(
                [
                    f"## Consulta {id_}\n",
                    f"**Pergunta:** {perguntas[id_]}\n",
                    f"**Resposta:** {respostas[id_]}\n",
                    *blocos,
                ]
            ).strip()
        )


def test_citacoes_com_acordao_ou_id_e_recusa_nao_pendente(corpus_bge, db, cliente_falso, capsys):
    with db.connect() as conn:
        pergunta = conn.scalar(text("SELECT texto FROM consulta WHERE id = '101'"))
        docs = rag.recuperar_documentos(conn, pergunta)
    with db.begin() as conn:
        sql = "UPDATE documento SET numacordao = :a, anoacordao = 2020, tema = 'x' WHERE id = :i"
        conn.execute(text(sql), {"a": "123", "i": docs[1].id})
        conn.execute(text(sql), {"a": None, "i": docs[3].id})
    cliente_falso("Uma [4]; outra [2].", rag.RECUSA, *[TEXTO] * 10)

    assert _revisar() == 0

    linhas = _linhas()
    assert [(li["consulta_id"], li["resposta"], li["citacoes"]) for li in linhas] == [
        ("101", "Uma [4]; outra [2].", f"[4] {docs[3].id}; [2] Acórdão 123/2020"),
        ("102", rag.RECUSA, ""),
    ]
    assert capsys.readouterr().out.splitlines()[-2:] == [
        "avaliar-rag: fiel: 0 preenchidas, 2 pendentes",
        "avaliar-rag: citacoes_corretas: 0 preenchidas, 1 pendentes",
    ]


@pytest.mark.parametrize(
    ("resposta", "pendentes"), [("Sem fonte.", 1), ("Citação de fora [9].", 2)]
)
def test_so_resposta_sem_nenhuma_citacao_deixa_de_ser_pendente(
    corpus_bge, cliente_falso, capsys, resposta, pendentes
):
    cliente_falso(resposta, *[TEXTO] * 11)

    assert _revisar() == 0

    ultima = capsys.readouterr().out.splitlines()[-1]
    assert ultima == f"avaliar-rag: citacoes_corretas: 0 preenchidas, {pendentes} pendentes"


def test_nota_de_citacao_em_resposta_sem_citacao_nao_conta(corpus_bge, cliente_falso, capsys):
    cliente_falso(rag.RECUSA, *[TEXTO] * 11)
    assert _revisar() == 0
    anotado = _anotar({"101": ("s", "s", ""), "102": ("s", "n", "")})
    capsys.readouterr()

    assert _revisar() == 0

    assert _percentuais() == [(PRINCIPAL, "100.0", "0.0")]
    assert _csv().read_bytes() == anotado
    assert capsys.readouterr().out.splitlines()[-2:] == [
        "avaliar-rag: fiel: 2 preenchidas, 0 pendentes",
        "avaliar-rag: citacoes_corretas: 1 preenchidas, 0 pendentes",
    ]


def test_recusa_sem_documentos(corpus_bge, db, cliente_falso):
    with db.begin() as conn:  # pergunta vazia: a busca não devolve documentos
        conn.exec_driver_sql("UPDATE consulta SET texto = ' ' WHERE id = '101'")
    cliente_falso(*[TEXTO] * 11)

    assert _revisar() == 0

    (arquivo,) = _pasta().glob("rag_revisao_*.md")
    secao = arquivo.read_text(encoding="utf-8").split("## Consulta ")[1]
    assert secao.startswith("101\n")
    assert f"**Resposta:** {rag.RECUSA}\n\nNenhum documento recuperado.\n" in secao


def test_execucao_incompleta_nao_cria_revisao(corpus_bge, cliente_falso):
    cliente_falso(TEXTO, TEXTO, 429)
    assert _revisar() == 2
    cliente_falso(503)
    assert _revisar() == 1
    assert [p.name for p in _pasta().iterdir()] == ["rag_respostas.jsonl"]

    pedidos = cliente_falso(*[TEXTO] * 10)
    assert main(["avaliar-rag"]) == 0  # sem a opção também não
    assert len(pedidos) == 10
    assert [p.name for p in _pasta().iterdir()] == ["rag_respostas.jsonl"]

    assert _revisar() == 0
    assert [li["consulta_id"] for li in _linhas()] == ["101", "102"]


def test_reserva_e_principal_nao_misturam_notas(corpus_bge, cliente_falso):
    cliente_falso(*[TEXTO] * 12)
    assert _revisar() == 0
    # Valor inválido na execução do principal não impede a revisão do reserva.
    _anotar({"101": ("s", "n", "observação antiga"), "102": ("n", "talvez", "")})
    cliente_falso(*["Do reserva [2]."] * 12)

    assert _revisar("--modelo-llm", "fallback") == 0

    linhas = _linhas()
    assert [li["modelo_alvo"] for li in linhas] == [PRINCIPAL] * 2 + [RESERVA] * 2
    assert _notas(linhas) == [
        ("101", "s", "n", "observação antiga"),
        ("102", "n", "talvez", ""),
        ("101", "", "", ""),
        ("102", "", "", ""),
    ]
    assert _percentuais() == [(PRINCIPAL, "", ""), (RESERVA, "", "")]

    linhas[1]["citacoes_corretas"] = "s"
    _gravar(linhas)
    _anotar({"101": ("s", "s", ""), "102": ("s", "", "")})
    assert _revisar() == 0
    assert _percentuais() == [(PRINCIPAL, "50.0", "50.0"), (RESERVA, "", "")]
    assert _revisar("--modelo-llm", "fallback") == 0
    assert _percentuais() == [(PRINCIPAL, "50.0", "50.0"), (RESERVA, "100.0", "100.0")]
    assert len(list(_pasta().glob("rag_revisao_*.md"))) == 2


@pytest.mark.parametrize("separador", [";", ","])
@pytest.mark.parametrize("encoding", ["utf-8-sig", "utf-8", "cp1252"])
def test_nova_configuracao_preserva_notas_salvas_pelo_excel(
    corpus_bge, cliente_falso, monkeypatch, separador, encoding
):
    cliente_falso('Citação "à risca"; é nula,\nou não [1].', *[TEXTO] * 11)
    assert _revisar() == 0
    notas = {"101": ("s", "n", 'não há órgão; só ação, "né"\nfim'), "102": ("n", "", "")}
    anotado = _anotar(notas, separador=separador, encoding=encoding)
    assert _revisar() == 0
    assert _csv().read_bytes() == anotado  # nem a codificação do Excel é trocada
    antigas = [
        dict(li)
        for li in csv.DictReader(
            io.StringIO(anotado.decode(encoding), newline=""), delimiter=separador
        )
    ]
    monkeypatch.setitem(llm.PARAMETROS, "max_tokens", 601)
    cliente_falso(*["Nova [2]."] * 12)

    assert _revisar() == 0

    assert _csv().read_bytes().startswith(f"\ufeff{CABECALHO}\n".encode())
    linhas = _linhas()
    assert linhas[:2] == antigas
    assert linhas[0]["resposta"] == 'Citação "à risca"; é nula,\nou não [1].'
    assert _notas(linhas) == [
        ("101", "s", "n", 'não há órgão; só ação, "né"\nfim'),
        ("102", "n", "", ""),
        ("101", "", "", ""),
        ("102", "", "", ""),
    ]
    assert linhas[2]["execucao_id"] != linhas[0]["execucao_id"]
    assert _percentuais() == [(PRINCIPAL, "50.0", "0.0"), (PRINCIPAL, "", "")]


def test_linha_sem_os_separadores_finais_e_pendente(corpus_bge, cliente_falso):
    # O Excel omite os separadores finais das linhas em que as últimas colunas estão vazias.
    cliente_falso(*[TEXTO] * 12)
    assert _revisar() == 0
    cabecalho, primeira, segunda = _csv().read_bytes().splitlines()
    assert primeira.endswith(b";;;")
    curto = b"\r\n".join(
        [cabecalho, primeira[:-3], segunda[:-3] + b";s", b";" * 8, b"", b";" * 8, b""]
    )
    _csv().write_bytes(curto)

    assert _revisar() == 0

    assert _csv().read_bytes() == curto
    assert _percentuais() == [(PRINCIPAL, "100.0", "")]


def test_recusa_sem_os_separadores_finais_e_pendente(corpus_bge, cliente_falso):
    # Numa recusa, a coluna citacoes também está vazia: sobram cinco campos.
    cliente_falso(TEXTO, rag.RECUSA, *[TEXTO] * 10)
    assert _revisar() == 0
    completo = _anotar({"101": ("s", "s", "")})
    assert completo.endswith(b";;;;\r\n")
    curto = completo[:-6] + b"\r\n"
    _csv().write_bytes(curto)

    assert _revisar() == 0

    assert _csv().read_bytes() == curto
    assert _percentuais() == [(PRINCIPAL, "100.0", "100.0")]


def _nota(coluna, valor):
    def editar(linhas):
        linhas[1][coluna] = valor

    return editar


def _mudar_consulta(linhas):
    linhas[1]["consulta_id"] = "999"


INICIO = "{csv}, linha 4 (consulta 102): "  # a primeira resposta ocupa as linhas 2 e 3


@pytest.mark.parametrize(
    ("editar", "erro"),
    [
        (_nota("fiel", "x"), INICIO + "fiel inválido; use s, n ou deixe vazio"),
        (_nota("fiel", "sim"), INICIO + "fiel inválido; use s, n ou deixe vazio"),
        (
            _nota("citacoes_corretas", "1"),
            INICIO + "citacoes_corretas inválido; use s, n ou deixe vazio",
        ),
        (
            lambda linhas: linhas.append(linhas[1]),
            "{csv}, linha 5 (consulta 102): linha duplicada",
        ),
        (
            _mudar_consulta,
            "{csv}, linha 4 (consulta 999): consulta fora da amostra desta execução",
        ),
        (lambda linhas: linhas.pop(), "{csv}: faltam linhas da execução {id}: consultas 102"),
    ],
    ids=["x", "sim", "citacoes", "duplicada", "desconhecida", "faltando"],
)
def test_revisao_invalida_sai_com_1_sem_gravar_nada(
    corpus_bge, cliente_falso, capsys, editar, erro
):
    cliente_falso("Primeira\nlinha [1].", *[TEXTO] * 11)
    assert _revisar() == 0
    _anotar({"101": ("s", "s", "")})
    linhas = _linhas()
    editar(linhas)
    _conferir_recusa(_gravar(linhas), erro, capsys)


def _conferir_recusa(conteudo: bytes, erro: str, capsys):
    """Sem os derivados no disco, qualquer gravação antes da conferência apareceria."""
    (md,) = _pasta().glob("rag_revisao_*.md")
    execucao_id = md.stem.removeprefix("rag_revisao_")
    md.unlink()
    for arquivo in _metricas().parent.iterdir():
        arquivo.unlink()
    capsys.readouterr()

    assert _revisar() == 1

    assert capsys.readouterr().err == erro.format(csv=_csv().resolve(), id=execucao_id) + "\n"
    assert _csv().read_bytes() == conteudo
    assert sorted(p.name for p in _pasta().iterdir()) == ["rag_respostas.jsonl", "rag_revisao.csv"]
    assert list(_metricas().parent.iterdir()) == []


CABECALHO_ERRADO = (
    "{csv}, linha 1: cabeçalho diferente de " + ", ".join(COLUNAS) + "; salve como CSV UTF-8, "
    "sem mudar as colunas"
)


@pytest.mark.parametrize(
    ("estragar", "erro"),
    [
        (lambda b: b.replace(b"observacao", b"obs"), CABECALHO_ERRADO),
        (lambda b: b"", CABECALHO_ERRADO),
        (lambda b: b[:-1] + b";\n", "{csv}, linha 3: 10 campos, esperados 9"),
        (lambda b: b[: b.rindex(b";Sem")] + b"\n", "{csv}, linha 3: 4 campos, esperados 9"),
        (
            lambda b: b[:-1] + b'"aberta\n',
            "{csv}, linha 3: CSV inválido (unexpected end of data)",
        ),
        (lambda b: b[:-1] + b"\x81\n", "{csv}: salve como CSV UTF-8"),
    ],
    ids=["cabecalho", "vazio", "10_campos", "4_campos", "aspas", "codificacao"],
)
def test_csv_malformado_sai_com_1_sem_gravar_nada(
    corpus_bge, cliente_falso, capsys, estragar, erro
):
    # A segunda resposta não tem citação: a linha dela termina em quatro campos vazios.
    cliente_falso(TEXTO, "Sem fonte.", *[TEXTO] * 10)
    assert _revisar() == 0
    conteudo = estragar(_csv().read_bytes())
    _csv().write_bytes(conteudo)
    _conferir_recusa(conteudo, erro, capsys)


@pytest.mark.parametrize("operacao", ["ler", "gravar"])
def test_arquivo_aberto_no_excel(corpus_bge, cliente_falso, monkeypatch, capsys, operacao):
    cliente_falso(*[TEXTO] * 12)
    assert _revisar() == 0
    antes = _anotar({"101": ("s", "", "")})
    monkeypatch.setitem(llm.PARAMETROS, "max_tokens", 601)  # outra execução: precisa gravar
    cliente_falso(*[TEXTO] * 12)
    metricas = _metricas().read_bytes()
    alvo = _csv().resolve()
    ler, trocar = type(alvo).read_bytes, os.replace

    def read_bytes(caminho):
        if caminho == alvo:
            raise PermissionError
        return ler(caminho)

    def replace(origem, destino):
        if destino == alvo:
            raise PermissionError
        trocar(origem, destino)

    capsys.readouterr()
    with monkeypatch.context() as mp:
        if operacao == "ler":
            mp.setattr(type(alvo), "read_bytes", read_bytes)
        else:
            mp.setattr(os, "replace", replace)
        assert _revisar() == 1

    assert capsys.readouterr().err == f"{alvo}: sem acesso; feche o arquivo no Excel\n"
    assert _csv().read_bytes() == antes
    assert _metricas().read_bytes() == metricas
    assert list(_pasta().glob("*.part")) == []
    assert len(list(_pasta().glob("rag_revisao_*.md"))) == 1
