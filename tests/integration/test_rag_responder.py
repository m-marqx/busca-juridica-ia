import inspect
from types import SimpleNamespace

import httpx2
import numpy as np
import openai
import pytest
from sqlalchemy import text

from projeto_b import busca, config, dispositivos, embeddings, ingestao, llm, rag
from projeto_b.rag import RECUSA, Citacao, Documento, RespostaRAG, montar_prompt, responder

pytestmark = pytest.mark.integration

PERGUNTA = "licitação"
SO_STOPWORDS = "de a o que"  # a lexical não acha nada: a híbrida segue a ordem da densa
PRINCIPAL, RESERVA = "teste/principal:free", "teste/reserva:free"  # as variáveis do conftest


class _ConexaoProibida:
    def __getattr__(self, nome):
        raise AssertionError(f"conexão usada: {nome}")


@pytest.fixture
def corpus_bge(corpus_mini):
    """Mini-corpus também com o bge-m3, o modelo padrão do RAG."""
    ingestao.ingerir(["bge-m3"])
    return corpus_mini


def _ids(itens) -> list[str]:
    return [getattr(i, "documento_id", None) or i.id for i in itens]


def _documento(conn, id_: str) -> Documento:
    linha = conn.execute(text("SELECT * FROM documento WHERE id = :id"), {"id": id_}).one()
    return Documento(
        id=linha.id,
        numacordao=linha.numacordao,
        anoacordao=linha.anoacordao,
        area=linha.area,
        tema=linha.tema,
        enunciado=linha.enunciado,
        excerto=linha.excerto,
    )


def _preparados(n: int) -> list[Documento]:
    return [
        Documento(f"doc-{i}", f"{100 + i}", 2010 + i, f"área {i}", f"tema {i}", f"enun {i}", None)
        for i in range(1, n + 1)
    ]


def _gerar_falso(monkeypatch, texto: str) -> list[dict]:
    """Troca llm.gerar e devolve os argumentos que cada chamada recebeu."""
    chamadas = []

    def gerar(sistema, usuario, modelo=None, permitir_fallback=True, parametros=None):
        chamadas.append(
            {
                "sistema": sistema,
                "usuario": usuario,
                "modelo": modelo,
                "permitir_fallback": permitir_fallback,
                "parametros": parametros,
            }
        )
        return llm.Geracao(texto, "teste/efetivo:free", 11, 7, False, "id-da-geracao")

    monkeypatch.setattr(llm, "gerar", gerar)
    return chamadas


def _cliente_falso(monkeypatch, *respostas) -> list[dict]:
    """Troca só o cliente do OpenRouter: responde em ordem com o texto ou o status de erro."""
    pedidos, fila = [], iter(respostas)

    def create(**pedido):
        pedidos.append(pedido)
        r = next(fila)
        if isinstance(r, int):
            http = httpx2.Response(r, request=httpx2.Request("POST", llm.URL))
            raise openai.APIStatusError(f"motivo {r}", response=http, body=None)
        escolha = SimpleNamespace(message=SimpleNamespace(content=r), finish_reason="stop")
        uso = SimpleNamespace(prompt_tokens=11, completion_tokens=7)
        return SimpleNamespace(choices=[escolha], usage=uso)

    cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
    monkeypatch.setattr(llm, "_cliente", lambda: cliente)
    return pedidos


def _sem_llm(monkeypatch):
    def gerar(*args, **kwargs):
        raise AssertionError("LLM chamado sem documentos")

    monkeypatch.setattr(llm, "gerar", gerar)


def _recusa_sem_llm(pergunta: str) -> RespostaRAG:
    return RespostaRAG(
        pergunta=pergunta,
        resposta=RECUSA,
        citacoes=[],
        documentos=[],
        recusou=True,
        sem_citacao=False,
        citacoes_invalidas=0,
        modelo_llm=None,
        uso={"tokens_entrada": 0, "tokens_saida": 0, "do_cache": False},
    )


def test_cita_os_documentos_1_e_3_da_busca(corpus_bge, db, monkeypatch):
    chamadas = _gerar_falso(monkeypatch, "Primeira afirmação [1]. Segunda afirmação [3].")
    with db.connect() as conn:
        ids = _ids(busca.densa(conn, PERGUNTA, "bge-m3", k=5))
        docs = [_documento(conn, id_) for id_ in ids]
        # Nem a ordem física nem a dos ids: devolver a ordem do SQL trocaria as fontes.
        do_sql = conn.scalars(text("SELECT id FROM documento WHERE id = ANY(:i)"), {"i": ids})
        assert len(ids) == 5 and ids != list(do_sql) and ids != sorted(ids)

    with db.connect() as conn:
        resposta = responder(conn, PERGUNTA)

    assert resposta == RespostaRAG(
        pergunta=PERGUNTA,
        resposta="Primeira afirmação [1]. Segunda afirmação [3].",
        citacoes=[
            Citacao(1, ids[0], docs[0].numacordao, docs[0].anoacordao),
            Citacao(3, ids[2], docs[2].numacordao, docs[2].anoacordao),
        ],
        documentos=docs,
        recusou=False,
        sem_citacao=False,
        citacoes_invalidas=0,
        modelo_llm="teste/efetivo:free",
        uso={
            "tokens_entrada": 11,
            "tokens_saida": 7,
            "do_cache": False,
            "geracao_id": "id-da-geracao",
        },
    )
    sistema, usuario = montar_prompt(PERGUNTA, docs)
    assert chamadas == [
        {
            "sistema": sistema,
            "usuario": usuario,
            "modelo": None,
            "permitir_fallback": True,
            "parametros": None,
        }
    ]


def test_dois_documentos_preparados_dispensam_a_busca(monkeypatch):
    chamadas = _gerar_falso(monkeypatch, "Afirmação [1, 3][2].")
    docs = _preparados(2)[::-1]

    resposta = responder(_ConexaoProibida(), "Pode?", documentos_preparados=docs)

    assert resposta.citacoes == [
        Citacao(1, "doc-2", "102", 2012),
        Citacao(2, "doc-1", "101", 2011),
    ]
    assert resposta.citacoes_invalidas == 1
    assert resposta.documentos == docs
    usuario = chamadas[0]["usuario"]
    assert usuario == montar_prompt("Pode?", docs)[1]
    assert "[1]\n" in usuario and "[2]\n" in usuario and "[3]" not in usuario


@pytest.mark.parametrize(
    ("texto", "recusou", "sem_citacao"),
    [(RECUSA, True, False), ("Afirmação sem fonte.", False, True), ("", False, True)],
)
def test_recusa_do_llm_e_resposta_sem_citacao(monkeypatch, texto, recusou, sem_citacao):
    _gerar_falso(monkeypatch, texto)
    docs = _preparados(2)

    resposta = responder(_ConexaoProibida(), "Pode?", documentos_preparados=docs)

    assert resposta.resposta == texto
    assert (resposta.recusou, resposta.sem_citacao) == (recusou, sem_citacao)
    assert (resposta.citacoes, resposta.citacoes_invalidas) == ([], 0)
    assert resposta.documentos == docs
    assert resposta.modelo_llm == "teste/efetivo:free"
    assert resposta.uso["geracao_id"] == "id-da-geracao"


@pytest.mark.parametrize("pergunta", ["", "  \t\n"])
def test_pergunta_vazia_e_recusada_sem_llm(corpus_bge, db, monkeypatch, pergunta):
    _sem_llm(monkeypatch)

    with db.connect() as conn:
        assert responder(conn, pergunta) == _recusa_sem_llm(pergunta)


def test_busca_sem_documentos_e_recusada_sem_llm(corpus_bge, db, monkeypatch):
    _sem_llm(monkeypatch)
    with db.begin() as conn:
        conn.exec_driver_sql("DELETE FROM emb_bge_m3")

    with db.connect() as conn:
        assert responder(conn, PERGUNTA) == _recusa_sem_llm(PERGUNTA)


def test_lista_preparada_vazia_e_recusada_sem_buscar(monkeypatch):
    _sem_llm(monkeypatch)

    resposta = responder(_ConexaoProibida(), PERGUNTA, documentos_preparados=[])

    assert resposta == _recusa_sem_llm(PERGUNTA)


def _espiar_buscas(monkeypatch) -> list[tuple[str, dict]]:
    """Registra modelo, k e dispositivo de cada busca pedida, sem trocar o resultado."""
    pedidas = []

    def espiar(nome):
        original = getattr(busca, nome)
        assinatura = inspect.signature(original)

        def busca_espiada(*args, **kwargs):
            a = assinatura.bind(*args, **kwargs)
            a.apply_defaults()
            campos = {c: a.arguments[c] for c in ("consulta", "modelo", "k", "dispositivo")}
            pedidas.append((nome, campos))
            return original(*args, **kwargs)

        monkeypatch.setattr(busca, nome, busca_espiada)

    espiar("densa")
    espiar("hibrida")
    return pedidas


@pytest.mark.parametrize(
    ("escolha", "modo", "modelo"),
    [
        ({}, "densa", "bge-m3"),
        ({"modelo_emb": "e5-base"}, "densa", "e5-base"),
        ({"modo": "hibrida"}, "hibrida", "bge-m3"),
        ({"modelo_emb": "e5-base", "modo": "hibrida"}, "hibrida", "e5-base"),
    ],
)
def test_busca_pedida_e_a_que_responde(corpus_bge, db, monkeypatch, escolha, modo, modelo):
    _gerar_falso(monkeypatch, "Afirmação [1].")
    with db.connect() as conn:
        esperados = _ids(getattr(busca, modo)(conn, PERGUNTA, modelo, k=5))
        outro = {"densa": "hibrida", "hibrida": "densa"}[modo]
        assert esperados != _ids(getattr(busca, outro)(conn, PERGUNTA, modelo, k=5))
    pedidas = _espiar_buscas(monkeypatch)

    with db.connect() as conn:
        resposta = responder(conn, PERGUNTA, **escolha)

    assert rag.K_DOCUMENTOS == 5
    campos = {"consulta": PERGUNTA, "modelo": modelo, "k": 5, "dispositivo": "cuda"}
    assert pedidas[0] == (modo, campos)
    assert _ids(resposta.documentos) == esperados


def test_modo_desconhecido_e_rejeitado_antes_de_buscar():
    with pytest.raises(ValueError, match="lexical"):
        responder(_ConexaoProibida(), PERGUNTA, modo="lexical")


@pytest.mark.parametrize("modo", ["densa", "hibrida"])
def test_consulta_codificada_na_gpu_quando_utilizavel(corpus_bge, db, monkeypatch, modo):
    # A GPU falsa devolve o vetor de outro texto: os documentos mostram qual vetor foi usado.
    with db.connect() as conn:
        alvo = conn.scalar(text("SELECT texto FROM trecho WHERE id = '10027:1'"))
        da_cpu = _ids(busca.densa(conn, SO_STOPWORDS, "bge-m3", k=5))
        da_gpu = _ids(busca.densa(conn, alvo, "bge-m3", k=5))
    assert da_gpu != da_cpu
    cargas, recebidos = [], []

    def encode(textos, **kwargs):
        recebidos.extend(textos)
        return np.stack([corpus_bge.vetor(alvo, 1024)])

    def carregar(*args):
        cargas.append(args)
        return SimpleNamespace(encode=encode)

    monkeypatch.setattr(dispositivos, "verificar_cuda", lambda: None)
    monkeypatch.setattr(embeddings, "_carregar", carregar)
    _gerar_falso(monkeypatch, "Afirmação [1].")

    with db.connect() as conn:
        resposta = responder(conn, SO_STOPWORDS, modo=modo)

    assert cargas == [("bge-m3", "cuda")]
    assert recebidos == [SO_STOPWORDS]
    assert _ids(resposta.documentos) == da_gpu


def test_opcoes_da_geracao_chegam_ao_cliente_sem_mudanca(monkeypatch):
    chamadas = _gerar_falso(monkeypatch, "Afirmação [1].")
    parametros = {"max_tokens": 50}

    resposta = responder(
        _ConexaoProibida(),
        "Pode?",
        modelo_llm="teste/alvo:free",
        permitir_fallback=False,
        parametros=parametros,
        documentos_preparados=_preparados(1),
    )

    assert chamadas[0]["modelo"] == "teste/alvo:free"
    assert chamadas[0]["permitir_fallback"] is False
    assert chamadas[0]["parametros"] == {"max_tokens": 50}
    assert resposta.modelo_llm == "teste/efetivo:free"  # quem respondeu, não quem foi pedido


def test_prompt_enviado_e_segunda_resposta_do_cache(corpus_bge, db, monkeypatch):
    pedidos = _cliente_falso(monkeypatch, "Afirmação [2].")
    with db.connect() as conn:
        docs = rag.recuperar_documentos(conn, PERGUNTA)
        primeira = responder(conn, PERGUNTA)
        segunda = responder(conn, PERGUNTA)

    sistema, usuario = montar_prompt(PERGUNTA, docs)
    assert len(pedidos) == 1
    assert pedidos[0]["model"] == PRINCIPAL
    assert pedidos[0]["messages"] == [
        {"role": "system", "content": sistema},
        {"role": "user", "content": usuario},
    ]
    # A avaliação calcula este id antes de gerar, a partir dos documentos preparados.
    parametros = llm.parametros_do_modelo(PRINCIPAL)
    geracao_id = llm.identidade_geracao(PRINCIPAL, sistema, usuario, parametros)
    uso = {"tokens_entrada": 11, "tokens_saida": 7, "geracao_id": geracao_id}
    assert primeira.uso == uso | {"do_cache": False}
    assert segunda.uso == uso | {"do_cache": True}
    assert [p.name for p in (config.DATA_DIR / "cache" / "llm").iterdir()] == [f"{geracao_id}.json"]
    for resposta in (primeira, segunda):
        assert resposta.resposta == "Afirmação [2]."
        assert _ids(resposta.citacoes) == [docs[1].id]
        assert resposta.modelo_llm == PRINCIPAL


def test_por_padrao_o_reserva_responde_e_e_registrado(mini, monkeypatch):
    pedidos = _cliente_falso(monkeypatch, 429, "Afirmação [1].")

    resposta = responder(_ConexaoProibida(), "Pode?", documentos_preparados=_preparados(1))

    assert [p["model"] for p in pedidos] == [PRINCIPAL, RESERVA]
    assert resposta.modelo_llm == RESERVA


def test_sem_fallback_a_falha_e_propagada(mini, monkeypatch):
    pedidos = _cliente_falso(monkeypatch, 429, "Afirmação [1].")

    with pytest.raises(llm.LLMIndisponivel) as erro:
        responder(
            _ConexaoProibida(),
            "Pode?",
            permitir_fallback=False,
            documentos_preparados=_preparados(1),
        )

    assert erro.value.status == 429
    assert [p["model"] for p in pedidos] == [PRINCIPAL]


@pytest.mark.parametrize("de_quem_chama", [False, True])
def test_so_a_transacao_de_quem_chama_fica_aberta_no_llm(
    corpus_bge, db, monkeypatch, de_quem_chama
):
    abertas = []

    def gerar(*args, **kwargs):
        abertas.append(conn.in_transaction())
        return llm.Geracao("Afirmação [1].", PRINCIPAL, 11, 7, False, "id")

    monkeypatch.setattr(llm, "gerar", gerar)
    with db.connect() as conn:
        if de_quem_chama:
            conn.exec_driver_sql("UPDATE documento SET tema = 'provisório'")
        resposta = responder(conn, PERGUNTA)
        conn.rollback()
        provisorios = conn.scalar(text("SELECT count(*) FROM documento WHERE tema = 'provisório'"))

    assert abertas == [de_quem_chama]
    assert (resposta.documentos[0].tema == "provisório") is de_quem_chama
    assert provisorios == 0  # nada de quem chama foi confirmado
