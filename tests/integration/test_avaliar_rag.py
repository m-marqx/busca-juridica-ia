import csv
import dataclasses
import inspect
import json
import os
import re
import shutil
import time

import httpx2
import openai
import pytest
from sqlalchemy import text

from projeto_b import avaliacao_rag, config, dispositivos, embeddings, llm, modelos, rag
from projeto_b.__main__ import main

pytestmark = pytest.mark.integration

PRINCIPAL, RESERVA = "teste/principal:free", "teste/reserva:free"  # as variáveis do conftest
FORA = [f"fora-{i:02d}" for i in range(1, 11)]
IDS = ["101", "102", *FORA]  # o mini-corpus tem duas consultas G3
TEXTO = "Afirmação [1]."
MSG_LIMITE = "limite do LLM atingido; rode avaliar-rag de novo para continuar"
MSG_INDISPONIVEL = "LLM indisponível; rode avaliar-rag de novo para continuar"
CABECALHO = (
    "execucao_id,modelo_llm,n_g3,precisao_citacoes,pct_citacoes_nao_julgadas,pct_sem_citacao,"
    "pct_recusa_g3,recusas_fora_dominio,tokens_entrada,tokens_saida,custo_usd,pct_fiel,"
    "pct_citacoes_corretas"
)
AVISO_102 = "rag: consulta 102 (G3) sem documento com nota >= 2 no gabarito"


def _jsonl():
    return config.DATA_DIR / "revisoes" / "rag" / "rag_respostas.jsonl"


def _csv():
    return config.DATA_DIR / "resultados" / "rag_metricas.csv"


def _avisos():
    return config.DATA_DIR / "resultados" / "avisos.txt"


def _respostas() -> list[dict]:
    return [json.loads(linha) for linha in _jsonl().read_bytes().decode().split("\n")[:-1]]


def _metricas() -> list[dict]:
    with open(_csv(), encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def _arquivos(pasta) -> dict:
    return {p: p.read_bytes() for p in pasta.rglob("*") if p.is_file()}


def _sem_cache():
    """Sem o cache do LLM, só o rag_respostas.jsonl evita uma chamada repetida."""
    shutil.rmtree(config.DATA_DIR / "cache" / "llm")


def _docs(db, consulta_id: str) -> list[rag.Documento]:
    with db.connect() as conn:
        pergunta = conn.scalar(
            text("SELECT texto FROM consulta WHERE id = :id"), {"id": consulta_id}
        )
        conn.rollback()
        return rag.recuperar_documentos(conn, pergunta)


def test_grava_cada_resposta_com_os_campos_da_spec(corpus_bge, db, cliente_falso, capsys):
    publicados = _arquivos(config.RESULTS_DIR)
    pedidos = cliente_falso("Uma [1]. Outra [3].", *[TEXTO] * 11)

    assert main(["avaliar-rag"]) == 0
    assert main(["avaliar-rag"]) == 0

    docs = _docs(db, "101")
    with db.connect() as conn:
        linhas = conn.execute(text("SELECT id, texto FROM consulta WHERE grupo = 'G3'")).all()
    fora = json.loads(avaliacao_rag.FORA_DOMINIO.read_text(encoding="utf-8"))
    perguntas = dict(linhas) | dict(zip(FORA, fora, strict=True))
    respostas = _respostas()
    assert [r["consulta_id"] for r in respostas] == IDS
    assert [r["grupo"] for r in respostas] == ["G3"] * 2 + ["fora"] * 10
    assert [r["pergunta"] for r in respostas] == [perguntas[i] for i in IDS]
    assert [p["model"] for p in pedidos] == [PRINCIPAL] * 12
    sistema, usuario = rag.montar_prompt(perguntas["101"], docs)
    parametros = llm.parametros_do_modelo(PRINCIPAL)
    geracao_id = llm.identidade_geracao(PRINCIPAL, sistema, usuario, parametros)
    assert pedidos[0]["messages"][1]["content"] == usuario
    execucao_id = respostas[0]["execucao_id"]
    assert respostas[0] == {
        "pergunta": perguntas["101"],
        "resposta": "Uma [1]. Outra [3].",
        "citacoes": [
            {
                "n": n,
                "documento_id": docs[n - 1].id,
                "numacordao": docs[n - 1].numacordao,
                "anoacordao": docs[n - 1].anoacordao,
            }
            for n in (1, 3)
        ],
        "documentos": [dataclasses.asdict(d) for d in docs],
        "recusou": False,
        "sem_citacao": False,
        "citacoes_invalidas": 0,
        "modelo_llm": PRINCIPAL,
        "uso": {
            "tokens_entrada": 11,
            "tokens_saida": 7,
            "do_cache": False,
            "geracao_id": geracao_id,
        },
        "execucao_id": execucao_id,
        "geracao_id": geracao_id,
        "consulta_id": "101",
        "grupo": "G3",
        "modelo_alvo": PRINCIPAL,
    }
    # Começa por letra: um id só de dígitos, ou como 12e45, viraria número no Excel.
    assert re.fullmatch(r"[a-z][0-9a-f]{16}", execucao_id)
    assert {r["execucao_id"] for r in respostas} == {execucao_id}
    assert {r["modelo_alvo"] for r in respostas} == {PRINCIPAL}
    assert all(r["geracao_id"] == r["uso"]["geracao_id"] for r in respostas)
    assert _arquivos(config.RESULTS_DIR) == publicados  # AD-007: nada é publicado pela CLI
    saida = capsys.readouterr().out
    assert "1/12" in saida and "12/12" in saida
    assert not any(p in saida for p in perguntas.values())
    assert "Afirmação" not in saida


def test_cada_resposta_esta_no_disco_antes_da_pergunta_seguinte(
    corpus_bge, cliente_falso, monkeypatch
):
    cliente_falso(*[TEXTO] * 12)
    completions = llm._cliente().chat.completions
    create, gravadas = completions.create, []

    def espiado(**pedido):
        gravadas.append([r["consulta_id"] for r in _respostas()])
        return create(**pedido)

    monkeypatch.setattr(completions, "create", espiado)

    assert main(["avaliar-rag"]) == 0

    assert gravadas == [IDS[:n] for n in range(12)]


def test_metricas_e_avisos_trocados_de_forma_atomica(corpus_bge, cliente_falso, monkeypatch):
    # Uma falha durante a escrita não pode apagar as notas da revisão nem os avisos de `avaliar`.
    antigos = {_csv(): f"{CABECALHO}\n", _avisos(): "7\tG1\n"}
    _csv().parent.mkdir(parents=True, exist_ok=True)
    for caminho, conteudo in antigos.items():
        caminho.write_text(conteudo, encoding="utf-8", newline="\n")
    trocas, trocar = {}, os.replace

    def espiado(origem, destino):
        if destino in antigos:
            trocas[destino] = destino.read_bytes().decode(), origem.read_bytes()
        trocar(origem, destino)

    monkeypatch.setattr(os, "replace", espiado)
    cliente_falso(*[TEXTO] * 12)

    assert main(["avaliar-rag"]) == 0

    assert trocas == {c: (antigo, c.read_bytes()) for c, antigo in antigos.items()}
    assert all(c.read_bytes().decode() != antigo for c, antigo in antigos.items())


def test_linha_exata_das_metricas(corpus_bge, db, cliente_falso):
    docs = _docs(db, "101")
    with db.begin() as conn:
        conn.exec_driver_sql("DELETE FROM qrel WHERE consulta_id = '101'")
        for doc, nota in ((docs[0], 2), (docs[1], 1), (docs[3], 3)):  # docs[2] não é julgado
            conn.execute(
                text("INSERT INTO qrel VALUES ('101', :doc, :nota)"), {"doc": doc.id, "nota": nota}
            )
    fora = [rag.RECUSA] * 9 + [f"{rag.RECUSA} Porém, é permitido [1]."]
    cliente_falso("Uma [1][2]. Outra [3, 4] [9].", "Sem fonte.", *fora)

    assert main(["avaliar-rag"]) == 0

    execucao_id = _respostas()[0]["execucao_id"]
    linha = f"{execucao_id},{PRINCIPAL},2,50.0,25.0,50.0,0.0,9/10,132,84,0,,"
    assert _csv().read_bytes().decode() == f"{CABECALHO}\n{linha}\n"
    assert [p.name for p in _csv().parent.glob("rag_*")] == ["rag_metricas.csv"]  # sem temporário


def test_precisao_sem_citacao_valida_e_celula_vazia(corpus_bge, cliente_falso):
    cliente_falso(*["Sem fonte."] * 12)

    assert main(["avaliar-rag"]) == 0

    (linha,) = _metricas()
    assert (linha["precisao_citacoes"], linha["pct_citacoes_nao_julgadas"]) == ("", "")
    assert linha["pct_sem_citacao"] == "100.0"


def test_limite_na_terceira_pergunta_e_retomada(corpus_bge, cliente_falso, capsys):
    pedidos = cliente_falso(TEXTO, "Outra [2].", 429)

    assert main(["avaliar-rag"]) == 2

    erros = capsys.readouterr().err.splitlines()
    assert erros[0].startswith(f"{PRINCIPAL} falhou (HTTP 429): motivo 429")
    assert erros[1:] == [MSG_LIMITE]
    assert [p["model"] for p in pedidos] == [PRINCIPAL] * 3  # OPENROUTER_MODEL_FALLBACK existe
    assert [r["consulta_id"] for r in _respostas()] == IDS[:2]
    assert not _csv().exists()
    primeiras = _jsonl().read_bytes()

    _sem_cache()
    pedidos = cliente_falso(*[TEXTO] * 10)
    assert main(["avaliar-rag"]) == 0

    assert len(pedidos) == 10
    assert _jsonl().read_bytes().startswith(primeiras)
    assert [r["consulta_id"] for r in _respostas()] == IDS
    (linha,) = _metricas()
    assert (linha["tokens_entrada"], linha["tokens_saida"]) == ("132", "84")  # as 12, não só 10


@pytest.mark.parametrize(
    ("falha", "causa"),
    [
        (openai.APITimeoutError(request=httpx2.Request("POST", llm.URL)), "tempo esgotado"),
        (503, "HTTP 503"),
        (404, "HTTP 404"),
    ],
    ids=["timeout", "503", "404"],
)
def test_outra_falha_sai_com_1_sem_falar_em_limite(corpus_bge, cliente_falso, capsys, falha, causa):
    pedidos = cliente_falso(TEXTO, TEXTO, falha)

    assert main(["avaliar-rag"]) == 1

    erros = capsys.readouterr().err.splitlines()
    assert causa in erros[0]
    assert erros[1:] == [MSG_INDISPONIVEL]
    assert [p["model"] for p in pedidos] == [PRINCIPAL] * 3
    assert [r["consulta_id"] for r in _respostas()] == IDS[:2]
    assert not _csv().exists()


@pytest.mark.parametrize(
    "estragar",
    [
        lambda linha: linha[:40],
        lambda linha: linha[: linha.index("ç".encode()) + 1],  # no meio de um caractere
        lambda linha: linha[:-1],  # completa, mas sem o fim de linha
        lambda linha: linha[:40] + b"\n",
    ],
    ids=["cortada", "utf8_cortado", "sem_fim_de_linha", "invalida"],
)
def test_ultima_linha_interrompida_e_refeita(corpus_bge, cliente_falso, estragar):
    cliente_falso(TEXTO, TEXTO, "Afirmação [1].", 429)
    assert main(["avaliar-rag"]) == 2
    *completas, terceira = _jsonl().read_bytes().splitlines(keepends=True)
    _jsonl().write_bytes(b"".join(completas) + estragar(terceira))
    _sem_cache()
    pedidos = cliente_falso(*[TEXTO] * 10)

    assert main(["avaliar-rag"]) == 0

    assert len(pedidos) == 10
    assert _jsonl().read_bytes().startswith(b"".join(completas))
    assert [r["consulta_id"] for r in _respostas()] == IDS


@pytest.mark.parametrize("fim", [b"", b'{"execucao_id": "e'], ids=["completo", "interrompido"])
@pytest.mark.parametrize("ruim", [b'{"execucao_id": ', b"[]", b"{}", b""])
def test_linha_invalida_no_meio_e_erro(corpus_bge, cliente_falso, capsys, ruim, fim):
    cliente_falso(TEXTO, TEXTO, 429)
    assert main(["avaliar-rag"]) == 2
    primeira, segunda = _jsonl().read_bytes().splitlines(keepends=True)
    # Com um resto depois dela, a linha inválida não é a última, mesmo sendo a última completa.
    conteudo = primeira + ruim + b"\n" + (fim or segunda)
    _jsonl().write_bytes(conteudo)
    capsys.readouterr()
    pedidos = cliente_falso()

    assert main(["avaliar-rag"]) == 1

    assert capsys.readouterr().err == f"{_jsonl()}, linha 2: resposta ilegível\n"
    assert _jsonl().read_bytes() == conteudo
    assert pedidos == []


def test_execucao_completa_repetida_nao_muda_nada(corpus_bge, cliente_falso, monkeypatch):
    # O separador U+2028 fica cru no JSON e não pode ser lido como fim de linha.
    cliente_falso("Uma\u2028frase [1].", *[TEXTO] * 11)
    monkeypatch.setattr(time, "sleep", lambda s: pytest.fail("a espera é do cliente"))
    assert main(["avaliar-rag"]) == 0
    _sem_cache()
    antes = _arquivos(config.DATA_DIR)
    pedidos = cliente_falso()

    assert main(["avaliar-rag"]) == 0

    assert pedidos == []
    assert _arquivos(config.DATA_DIR) == antes
    assert len(_metricas()) == 1


def _trocar_documentos(monkeypatch, trocar):
    original = rag.recuperar_documentos
    monkeypatch.setattr(rag, "recuperar_documentos", lambda *a, **k: trocar(original(*a, **k)))


def _max_tokens(monkeypatch, db):
    monkeypatch.setitem(llm.PARAMETROS, "max_tokens", 601)


def _raciocinio(monkeypatch, db):
    monkeypatch.setitem(llm.PARAMETROS, "reasoning", {"effort": "low"})


def _slug(monkeypatch, db):
    monkeypatch.setenv("OPENROUTER_MODEL", "teste/outro:free")


def _prompt(monkeypatch, db):
    monkeypatch.setattr(rag, "SISTEMA", rag.SISTEMA + " Seja breve.")


def _conteudo(monkeypatch, db):
    with db.begin() as conn:
        conn.exec_driver_sql("UPDATE documento SET tema = 'tema trocado'")


def _ordem(monkeypatch, db):
    _trocar_documentos(monkeypatch, lambda docs: docs[::-1])


def _ids_dos_documentos(monkeypatch, db):
    # O id não aparece no prompt: só a lista de documentos muda.
    _trocar_documentos(
        monkeypatch, lambda docs: [dataclasses.replace(d, id=f"x{d.id}") for d in docs]
    )


def _ef_search(monkeypatch, db):
    monkeypatch.setitem(modelos.EF_SEARCH, "bge-m3", 399)


def _k(monkeypatch, db):
    monkeypatch.setattr(rag, "K_DOCUMENTOS", 6)
    _trocar_documentos(monkeypatch, lambda docs: docs[:5])


def _identidade_do_modelo(monkeypatch, db):
    monkeypatch.setattr(embeddings, "VERSAO_FORMATO", embeddings.VERSAO_FORMATO + 1)
    identidade = json.dumps(embeddings.identidade_atual("bge-m3"))
    with db.begin() as conn:
        conn.execute(
            text("UPDATE modelo_emb SET identidade = CAST(:i AS jsonb) WHERE slug = 'bge-m3'"),
            {"i": identidade},
        )


def _nota(monkeypatch, db):
    with db.begin() as conn:
        conn.exec_driver_sql(
            "UPDATE qrel SET nota = 1 WHERE (consulta_id, documento_id) = "
            "(SELECT consulta_id, documento_id FROM qrel WHERE consulta_id = '102' LIMIT 1)"
        )


@pytest.mark.parametrize(
    ("mudar", "chamadas"),
    [
        (_max_tokens, 12),
        (_raciocinio, 12),
        (_slug, 12),
        (_prompt, 12),
        (_conteudo, 12),
        (_ordem, 12),
        # A geração é a mesma: a execução nova regrava as respostas a partir do cache.
        (_ids_dos_documentos, 0),
        (_ef_search, 0),
        (_k, 0),
        (_identidade_do_modelo, 0),
        (_nota, 0),
    ],
)
def test_cada_parte_da_identidade_cria_outra_execucao(
    corpus_bge, db, cliente_falso, monkeypatch, mudar, chamadas
):
    cliente_falso(*["Antiga [2]."] * 12)
    assert main(["avaliar-rag"]) == 0
    antes, metricas_antes = _jsonl().read_bytes(), _csv().read_text(encoding="utf-8")
    mudar(monkeypatch, db)
    pedidos = cliente_falso(*["Nova [1]."] * chamadas)

    assert main(["avaliar-rag"]) == 0

    assert len(pedidos) == chamadas
    assert _jsonl().read_bytes().startswith(antes)
    antigas, novas = _respostas()[:12], _respostas()[12:]
    assert [r["consulta_id"] for r in novas] == IDS
    assert {r["resposta"] for r in novas} == {"Nova [1]." if chamadas else "Antiga [2]."}
    assert {r["uso"]["do_cache"] for r in novas} == {not chamadas}
    (nova,) = {r["execucao_id"] for r in novas}
    assert nova != antigas[0]["execucao_id"]
    assert _csv().read_text(encoding="utf-8").startswith(metricas_antes)
    assert [m["execucao_id"] for m in _metricas()] == [antigas[0]["execucao_id"], nova]


def test_dispositivo_da_consulta_nao_muda_a_execucao(corpus_bge, cliente_falso, monkeypatch):
    cliente_falso(*[TEXTO] * 12)
    assert main(["avaliar-rag"]) == 0
    antes = _arquivos(config.DATA_DIR)
    cargas = []

    def carregar(slug, dispositivo):
        cargas.append((slug, dispositivo))
        return corpus_bge.codificadores[slug]

    monkeypatch.setattr(dispositivos, "verificar_cuda", lambda: None)
    monkeypatch.setattr(embeddings, "_carregar", carregar)
    monkeypatch.setattr(embeddings, "_gpu_consultas", {})

    assert main(["avaliar-rag"]) == 0

    assert cargas == [("bge-m3", "cuda")]
    assert _arquivos(config.DATA_DIR) == antes


def test_outras_execucoes_e_notas_da_revisao_sao_preservadas(corpus_bge, cliente_falso):
    # Espaços e formatos que uma regravação normalizaria.
    outra = b'{"execucao_id":  "eoutra", "consulta_id": "101", "x": 1.50}\n'
    _jsonl().parent.mkdir(parents=True)
    _jsonl().write_bytes(outra)
    linha_outra = "eoutra,teste/x:free,050,7.50,1e2,,0,x/10,1,1,0.00,99.90,\n"
    _csv().parent.mkdir(parents=True, exist_ok=True)
    _csv().write_text(f"{CABECALHO}\n{linha_outra}", encoding="utf-8", newline="\n")
    cliente_falso(*[TEXTO] * 12)

    assert main(["avaliar-rag"]) == 0

    assert _jsonl().read_bytes().startswith(outra)
    assert len(_respostas()) == 13
    completo = _csv().read_text(encoding="utf-8")
    assert completo.startswith(f"{CABECALHO}\n{linha_outra}")

    # Uma linha defasada da mesma execução: só as duas colunas da revisão são mantidas.
    propria = completo.splitlines()[2]
    assert propria.endswith(",0,,")
    defasada = propria.replace(",132,84,0,,", ",1,1,0,93.3,80.0")
    assert defasada != propria
    _csv().write_text(f"{CABECALHO}\n{defasada}\n{linha_outra}", encoding="utf-8", newline="\n")

    assert main(["avaliar-rag"]) == 0

    refeita = propria.removesuffix(",,") + ",93.3,80.0"
    assert _csv().read_bytes().decode() == f"{CABECALHO}\n{refeita}\n{linha_outra}"


def test_reserva_avaliado_sozinho(corpus_bge, cliente_falso, monkeypatch):
    cliente_falso(*[TEXTO] * 12)
    assert main(["avaliar-rag"]) == 0
    monkeypatch.delenv("OPENROUTER_MODEL")
    pedidos = cliente_falso(*[TEXTO] * 12)

    assert main(["avaliar-rag", "--modelo-llm", "fallback"]) == 0

    assert [p["model"] for p in pedidos] == [RESERVA] * 12
    respostas = _respostas()
    assert {(r["modelo_alvo"], r["modelo_llm"]) for r in respostas[12:]} == {(RESERVA, RESERVA)}
    linhas = _metricas()
    assert [m["modelo_llm"] for m in linhas] == [PRINCIPAL, RESERVA]
    assert [m["execucao_id"] for m in linhas] == [
        respostas[0]["execucao_id"],
        respostas[12]["execucao_id"],
    ]


def test_modelo_efetivo_diferente_do_alvo_e_rejeitado(corpus_bge, monkeypatch, capsys):
    geracao = llm.Geracao(TEXTO, RESERVA, 11, 7, False, "id")
    monkeypatch.setattr(llm, "gerar", lambda *a, **k: geracao)

    assert main(["avaliar-rag"]) == 1

    assert capsys.readouterr().err == (
        f"consulta 101 respondida por {RESERVA}, e não pelo modelo avaliado, {PRINCIPAL}\n"
    )
    assert _jsonl().read_bytes() == b""
    assert not _csv().exists()


def test_recusa_sem_llm_entra_na_execucao_do_alvo(corpus_bge, db, cliente_falso):
    with db.begin() as conn:  # pergunta vazia: a busca não devolve documentos
        conn.exec_driver_sql("UPDATE consulta SET texto = ' ' WHERE id = '101'")
    pedidos = cliente_falso(*[TEXTO] * 11)

    assert main(["avaliar-rag"]) == 0

    assert len(pedidos) == 11
    recusa, *outras = _respostas()
    assert (recusa["consulta_id"], recusa["resposta"]) == ("101", rag.RECUSA)
    assert (recusa["modelo_llm"], recusa["modelo_alvo"]) == (None, PRINCIPAL)
    parametros = llm.parametros_do_modelo(PRINCIPAL)
    prompts = rag.montar_prompt(" ", [])
    assert recusa["geracao_id"] == llm.identidade_geracao(PRINCIPAL, *prompts, parametros)
    assert {r["execucao_id"] for r in outras} == {recusa["execucao_id"]}
    (linha,) = _metricas()
    assert (linha["execucao_id"], linha["pct_recusa_g3"]) == (recusa["execucao_id"], "50.0")
    assert linha["tokens_entrada"] == "121"


@pytest.mark.parametrize(
    ("papel", "variavel", "valor", "mensagem"),
    [
        ("principal", "DATABASE_URL", None, "DATABASE_URL não definida"),
        ("principal", "OPENROUTER_API_KEY", None, "OPENROUTER_API_KEY não definida"),
        ("principal", "OPENROUTER_MODEL", None, "OPENROUTER_MODEL não definida"),
        ("principal", "OPENROUTER_MODEL", "teste/pago", "OPENROUTER_MODEL inválido"),
        ("fallback", "OPENROUTER_MODEL_FALLBACK", None, "OPENROUTER_MODEL_FALLBACK não definida"),
    ],
)
def test_configuracao_conferida_antes_da_busca(
    corpus_bge, cliente_falso, monkeypatch, capsys, papel, variavel, valor, mensagem
):
    pedidos = cliente_falso()
    corpus_bge.codificadores["bge-m3"].textos.clear()
    if valor is None:
        monkeypatch.delenv(variavel)
    else:
        monkeypatch.setenv(variavel, valor)
    capsys.readouterr()

    assert main(["avaliar-rag", "--modelo-llm", papel]) == 1

    (erro,) = capsys.readouterr().err.splitlines()  # nada de limite ou de rodar de novo
    assert erro.startswith(mensagem)
    assert corpus_bge.codificadores["bge-m3"].textos == []
    assert pedidos == []


def test_recupera_uma_vez_e_responde_sem_transacao_aberta(corpus_bge, cliente_falso, monkeypatch):
    cliente_falso(*[TEXTO] * 12)
    recuperadas, abertas = [], []
    recuperar, responder = rag.recuperar_documentos, rag.responder

    def recuperar_espiado(conn, pergunta, *args, **kwargs):
        recuperadas.append(pergunta)
        return recuperar(conn, pergunta, *args, **kwargs)

    def responder_espiado(conn, *args, **kwargs):
        abertas.append(conn.in_transaction())
        return responder(conn, *args, **kwargs)

    monkeypatch.setattr(rag, "recuperar_documentos", recuperar_espiado)
    monkeypatch.setattr(rag, "responder", responder_espiado)

    assert main(["avaliar-rag"]) == 0

    assert recuperadas == [r["pergunta"] for r in _respostas()]
    assert abertas == [False] * 12


def test_avalia_a_mesma_busca_do_atendimento():
    # AD-004: trocar o padrão de responder sem trocar o da avaliação mediria outro sistema.
    padroes = inspect.signature(rag.responder).parameters
    atendimento = padroes["modo"].default, padroes["modelo_emb"].default
    assert (avaliacao_rag.MODO, avaliacao_rag.MODELO_EMB) == atendimento == ("densa", "bge-m3")


def test_avisos_trocam_so_as_linhas_do_rag(corpus_bge, db, cliente_falso):
    with db.begin() as conn:  # só o G3 conta: a consulta 1 é do G1
        conn.exec_driver_sql("UPDATE qrel SET nota = 1 WHERE consulta_id = '1'")
    outras = "7\tG1\r\n\npulado: rag: nada\n"
    _avisos().parent.mkdir(parents=True, exist_ok=True)
    antigo = f"rag: antigo\n{outras}rag: consulta 9\nfim sem quebra"
    _avisos().write_text(antigo, encoding="utf-8", newline="")
    cliente_falso(TEXTO, 429)
    assert main(["avaliar-rag"]) == 2
    assert _avisos().read_bytes().decode() == antigo
    cliente_falso(*[TEXTO] * 11)

    assert main(["avaliar-rag"]) == 0

    esperado = f"{outras}fim sem quebra\n{AVISO_102}\n"
    assert _avisos().read_bytes().decode() == esperado

    with db.begin() as conn:  # nota 2 já basta: a linha anterior sai
        conn.exec_driver_sql("UPDATE qrel SET nota = 2 WHERE consulta_id = '102'")
    assert main(["avaliar-rag"]) == 0
    assert _avisos().read_bytes().decode() == f"{outras}fim sem quebra\n"
