"""API HTTP da busca e do RAG (RF13). Só traduz HTTP: a lógica fica em `busca` e `rag` (AD-004)."""

import logging
import os
import threading
import time
from contextlib import asynccontextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from sqlalchemy import Connection, text
from sqlalchemy.exc import InterfaceError, OperationalError, TimeoutError

from projeto_b import busca, config, db, embeddings, jina, llm, rag
from projeto_b.modelos import MODELOS

log = logging.getLogger(__name__)

EXEMPLO_BUSCA = {
    "consulta": "dispensa de licitação por valor",
    "modo": "densa",
    "modelo": "bge-m3",
    "k": 1,
    "latencia_ms": 87.4,
    "resultados": [
        {
            "posicao": 1,
            "documento_id": "10005",
            "numacordao": "105",
            "anoacordao": 2020,
            "area": "Licitação",
            "tema": "Dispensa",
            "subtema": "Valor",
            "enunciado": "Enunciado fictício sobre dispensa de licitação em razão do valor.",
            "score": 0.71,
        }
    ],
}

EXEMPLO_RESPOSTA = {
    "pergunta": "Quando a licitação pode ser dispensada pelo valor?",
    "resposta": "A dispensa é possível quando o valor fica abaixo do limite legal [1].",
    "citacoes": [{"n": 1, "documento_id": "10005", "numacordao": "105", "anoacordao": 2020}],
    "documentos": [
        {
            "id": "10005",
            "numacordao": "105",
            "anoacordao": 2020,
            "area": "Licitação",
            "tema": "Dispensa",
            "enunciado": "Enunciado fictício sobre dispensa de licitação em razão do valor.",
            "excerto": "Excerto fictício do voto.",
        }
    ],
    "recusou": False,
    "sem_citacao": False,
    "citacoes_invalidas": 0,
    "modelo_llm": "provedor/modelo:free",
    "uso": {
        "tokens_entrada": 850,
        "tokens_saida": 40,
        "do_cache": False,
        "geracao_id": "identificador-da-geracao",
    },
}

TextoConsulta = Annotated[
    str,
    # Num corpo JSON pode vir outro tipo: segue sem strip, para o Pydantic responder 422.
    BeforeValidator(lambda valor: valor.strip() if isinstance(valor, str) else valor),
    Field(
        min_length=1,
        max_length=500,
        pattern=r"^[^\x00]*$",  # o PostgreSQL não aceita NUL em text
    ),
]


class ResultadoBusca(BaseModel):
    posicao: int
    documento_id: str
    numacordao: str | None
    anoacordao: int | None
    area: str | None
    tema: str | None
    subtema: str | None
    enunciado: str
    score: float


class RespostaBusca(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [EXEMPLO_BUSCA]})

    consulta: str
    modo: Literal["lexical", "densa", "hibrida"]
    modelo: str | None  # None na lexical
    k: int
    latencia_ms: float
    resultados: list[ResultadoBusca]


class Pergunta(BaseModel):
    model_config = ConfigDict(
        extra="forbid", json_schema_extra={"examples": [{"pergunta": EXEMPLO_RESPOSTA["pergunta"]}]}
    )

    pergunta: TextoConsulta = Field(
        description="Texto da pergunta. O tamanho é contado sem os espaços das bordas."
    )


class ErroCampo(BaseModel):
    loc: list[str | int]
    msg: str


class ErroEntrada(BaseModel):
    detail: str | list[ErroCampo]


class ErroIndisponivel(BaseModel):
    detail: str


def _pre_carregar() -> None:
    try:
        embeddings.codificar_consulta("bge-m3", "pré-carga", "cuda")
    except Exception:  # sem rede para os pesos, por exemplo: a API segue no ar
        log.warning(
            "pré-carga do bge-m3 falhou; a próxima busca vetorial tenta de novo", exc_info=True
        )


@asynccontextmanager
async def lifespan(app: FastAPI):
    # Nenhuma leitura do banco aqui: a API sobe antes da primeira ingestão.
    app.state.engine = db.engine()
    app.state.pre_carga = threading.Thread(target=_pre_carregar, daemon=True)
    app.state.pre_carga.start()
    yield
    app.state.engine.dispose()


app = FastAPI(title="projeto-b", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware, allow_origins=config.cors_origins(), allow_methods=["GET", "POST"]
)


@app.exception_handler(RequestValidationError)
def _entrada_invalida(_request: Request, erro: RequestValidationError) -> JSONResponse:
    # O padrão do FastAPI devolve também o valor recebido, e NaN ou "\ud800" viram HTTP 500.
    detalhe = [{"loc": e["loc"], "msg": e["msg"]} for e in erro.errors()]
    return JSONResponse({"detail": detalhe}, status_code=422)


@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
@app.exception_handler(TimeoutError)  # pool esgotado
def _banco_indisponivel(_request: Request, erro: Exception) -> JSONResponse:
    # Só o erro do driver: o do SQLAlchemy traz também o SQL e os parâmetros (a consulta).
    log.warning("banco indisponível: %s", getattr(erro, "orig", None) or erro)
    return JSONResponse({"detail": "banco indisponível"}, status_code=503)


@app.exception_handler(OSError)  # sem rede para baixar os pesos ou sem espaço para eles
def _pesos_indisponiveis(_request: Request, erro: OSError) -> JSONResponse:
    log.warning("%s", erro)
    detalhe = "modelo indisponível: não foi possível carregar os pesos"
    return JSONResponse({"detail": detalhe}, status_code=503)


@app.exception_handler(jina.ErroJina)
def _jina_falhou(_request: Request, erro: jina.ErroJina) -> JSONResponse:
    log.warning("%s", erro)
    detalhe = "modelo jina indisponível: falha na API da Jina"
    return JSONResponse({"detail": detalhe}, status_code=503)


@app.exception_handler(db.ModeloIndisponivel)
def _modelo_indisponivel(_request: Request, erro: db.ModeloIndisponivel) -> JSONResponse:
    log.warning("%s", erro)  # o motivo traz as identidades inteiras: fica só no log
    detalhe = "modelo indisponível: configuração ausente ou diferente da carga publicada"
    return JSONResponse({"detail": detalhe}, status_code=503)


@app.exception_handler(llm.LLMIndisponivel)
def _llm_indisponivel(_request: Request, erro: llm.LLMIndisponivel) -> JSONResponse:
    log.warning("%s", erro)
    status = "" if erro.status is None else f" (HTTP {erro.status})"
    return JSONResponse({"detail": f"LLM indisponível{status}"}, status_code=503)


@app.get(
    "/saude",
    summary="Verifica a conexão com o banco",
    responses={
        200: {"content": {"application/json": {"example": {"status": "ok"}}}},
        503: {
            "model": ErroIndisponivel,
            "description": "Banco fora do ar",
            "content": {"application/json": {"example": {"detail": "banco indisponível"}}},
        },
    },
)
def saude(request: Request) -> dict[str, str]:
    """Não diz se já há dados para buscar."""
    with request.app.state.engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}


def _falta_chave(slug: str) -> str | None:
    if MODELOS[slug].provedor != "jina":
        return None
    try:
        jina._chave()
    except RuntimeError:
        return "JINA_API_KEY inválida" if os.environ.get("JINA_API_KEY") else "JINA_API_KEY ausente"
    return None


def _exigir_modelo(conn: Connection, modelo: str) -> None:
    """422 sem carga ativa, 503 sem a chave do provedor. A identidade quem confere é `busca`."""
    if modelo not in MODELOS or not db.tem_carga_ativa(conn, modelo):
        utilizaveis = [
            s for s in MODELOS if not _falta_chave(s) and not db.motivo_indisponivel(conn, s)
        ]
        lista = ", ".join(utilizaveis) or "nenhum"
        raise HTTPException(422, f"modelo desconhecido ou sem carga ativa; disponíveis: {lista}")
    if falta := _falta_chave(modelo):
        raise HTTPException(503, f"modelo {modelo} indisponível: {falta}")


@app.get(
    "/buscar",
    summary="Busca acórdãos",
    responses={
        422: {
            "model": ErroEntrada,
            "description": "Parâmetro inválido (lista) ou modelo sem carga ativa (texto)",
            "content": {
                "application/json": {
                    "examples": {
                        "parametro": {
                            "value": {
                                "detail": [
                                    {
                                        "loc": ["query", "k"],
                                        "msg": "Input should be less than or equal to 50",
                                    }
                                ]
                            }
                        },
                        "modelo": {
                            "value": {
                                "detail": "modelo desconhecido ou sem carga ativa; "
                                "disponíveis: bge-m3"
                            }
                        },
                    }
                }
            },
        },
        503: {
            "model": ErroIndisponivel,
            "description": "Banco fora do ar, corpus ainda não ingerido ou modelo indisponível",
            "content": {"application/json": {"example": {"detail": "dados ainda não ingeridos"}}},
        },
    },
)
def buscar(
    request: Request,
    q: Annotated[
        TextoConsulta,
        Query(description="Texto da consulta. O tamanho é contado sem os espaços das bordas."),
    ],
    modo: Annotated[
        Literal["lexical", "densa", "hibrida"],
        Query(description="A lexical usa só o texto e ignora `modelo`."),
    ] = "densa",
    modelo: Annotated[
        str, Query(description=f"Modelo de embedding já ingerido: {', '.join(MODELOS)}.")
    ] = "bge-m3",
    k: Annotated[int, Query(ge=1, le=50, description="Número máximo de resultados.")] = 10,
) -> RespostaBusca:
    """Busca nos enunciados e excertos, do mais relevante para o menos relevante."""
    with request.app.state.engine.connect() as conn:
        # Um só retrato do banco para checagens, busca e campos, mesmo com uma ingestão no meio.
        conn.execution_options(isolation_level="REPEATABLE READ")
        if not db.tem_corpus(conn):
            raise HTTPException(503, "dados ainda não ingeridos")
        if modo != "lexical":
            _exigir_modelo(conn, modelo)
        inicio = time.perf_counter()
        if modo == "lexical":
            achados = busca.lexical(conn, q, k)
        elif modo == "densa":
            achados = busca.densa(conn, q, modelo, k, dispositivo="cuda")
        else:
            achados = busca.hibrida(conn, q, modelo, k, dispositivo="cuda")
        latencia_ms = (time.perf_counter() - inicio) * 1000
        campos = conn.execute(
            text(
                "SELECT id AS documento_id, numacordao, anoacordao, area, tema, subtema, enunciado "
                "FROM documento WHERE id = ANY(:ids)"
            ),
            {"ids": [r.documento_id for r in achados]},
        ).mappings()
        documentos = {c["documento_id"]: c for c in campos}
    return RespostaBusca(
        consulta=q,
        modo=modo,
        modelo=None if modo == "lexical" else modelo,
        k=k,
        latencia_ms=latencia_ms,
        resultados=[
            ResultadoBusca(**documentos[r.documento_id], posicao=r.posicao, score=r.score)
            for r in achados
        ],
    )


@app.post(
    "/perguntar",
    summary="Responde citando acórdãos",
    responses={
        200: {"content": {"application/json": {"example": EXEMPLO_RESPOSTA}}},
        422: {
            "model": ErroEntrada,
            "description": "Pergunta inválida ou campo desconhecido no corpo",
            "content": {
                "application/json": {
                    "example": {
                        "detail": [
                            {
                                "loc": ["body", "pergunta"],
                                "msg": "String should have at most 500 characters",
                            }
                        ]
                    }
                }
            },
        },
        503: {
            "model": ErroIndisponivel,
            "description": "Banco fora do ar, corpus ainda não ingerido, modelo de recuperação "
            "ou LLM indisponível",
            "content": {
                "application/json": {
                    "examples": {
                        "corpus": {"value": {"detail": "dados ainda não ingeridos"}},
                        "recuperacao": {"value": {"detail": "modelo de recuperação indisponível"}},
                        "llm": {"value": {"detail": "LLM indisponível (HTTP 429)"}},
                    }
                }
            },
        },
    },
)
def perguntar(request: Request, corpo: Pergunta) -> rag.RespostaRAG:
    """Resposta baseada só nos acórdãos recuperados, com citações `[n]`, ou uma recusa.

    A pergunta e os trechos recuperados são enviados a um provedor externo de LLM (OpenRouter).
    """
    with request.app.state.engine.connect() as conn:
        conn.execution_options(isolation_level="REPEATABLE READ")
        if not db.tem_corpus(conn):
            raise HTTPException(503, "dados ainda não ingeridos")
        try:
            docs = rag.recuperar_documentos(conn, corpo.pergunta)
        except (db.ModeloIndisponivel, OSError) as erro:  # OSError: pesos que não baixaram
            log.warning("%s", erro)
            raise HTTPException(503, "modelo de recuperação indisponível") from erro
    # Fora do with: a espera pelo LLM não prende uma conexão do pool. Com os documentos prontos,
    # `responder` não usa `conn`, já devolvida.
    return rag.responder(conn, corpo.pergunta, documentos_preparados=docs, permitir_fallback=True)
