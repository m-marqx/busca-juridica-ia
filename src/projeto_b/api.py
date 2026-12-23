"""API HTTP da busca e do RAG (RF13). Só traduz HTTP: a lógica fica em `busca` e `rag` (AD-004)."""

import logging
import os
import threading
import time
from collections.abc import Iterator
from contextlib import asynccontextmanager, contextmanager
from typing import Annotated, Literal

from fastapi import FastAPI, HTTPException, Query, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from pydantic import BaseModel, BeforeValidator, ConfigDict, Field
from sqlalchemy import Connection, text
from sqlalchemy.exc import InterfaceError, OperationalError, TimeoutError

from projeto_b import busca, config, db, embeddings, jina, llm, rag, rerank
from projeto_b.modelos import MODELOS

log = logging.getLogger(__name__)

EXEMPLO_BUSCA = {
    "consulta": "dispensa de licitação por valor",
    "modo": "densa",
    "modelo": "bge-m3",
    "rerank": False,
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

# Sem strip nem tamanho mínimo: o valor é comparado como veio, e um desconhecido não acha nada.
TextoFiltro = Annotated[str, Field(max_length=500, pattern=r"^[^\x00]*$")]
Ano = Annotated[int, Field(ge=1, le=9999)]  # inteiro grande demais seria erro 500 no banco
FiltroArea = Annotated[
    TextoFiltro | None, Field(description="Só esta área, igual a um dos valores de `GET /filtros`.")
]
FiltroTema = Annotated[
    TextoFiltro | None, Field(description="Só este tema, igual a um dos valores de `GET /filtros`.")
]
FiltroAnoDe = Annotated[
    Ano | None,
    Field(description="Primeiro ano do acórdão, inclusivo. Deixa fora os documentos sem ano."),
]
FiltroAnoAte = Annotated[
    Ano | None,
    Field(description="Último ano do acórdão, inclusivo. Deixa fora os documentos sem ano."),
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
    rerank: bool  # True: ordem e score são os do cross-encoder
    k: int
    latencia_ms: float
    resultados: list[ResultadoBusca]


class Pergunta(BaseModel):
    model_config = ConfigDict(
        extra="forbid",
        json_schema_extra={
            "examples": [
                {"pergunta": EXEMPLO_RESPOSTA["pergunta"]},
                {
                    "pergunta": EXEMPLO_RESPOSTA["pergunta"],
                    "area": "Licitação",
                    "tema": "Dispensa",
                    "ano_de": 2019,
                    "ano_ate": 2024,
                },
            ]
        },
    )

    pergunta: TextoConsulta = Field(
        description="Texto da pergunta. O tamanho é contado sem os espaços das bordas."
    )
    area: FiltroArea = None
    tema: FiltroTema = None
    ano_de: FiltroAnoDe = None
    ano_ate: FiltroAnoAte = None


class ValoresFiltros(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "areas": ["Contrato Administrativo", "Licitação"],
                    "temas": ["Dispensa", "Execução"],
                    "ano_min": 2019,
                    "ano_max": 2024,
                }
            ]
        }
    )

    areas: list[str]
    temas: list[str]
    ano_min: int | None  # None só se nenhum documento tem ano
    ano_max: int | None


class ModeloRegistrado(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [{"slug": "bge-m3", "exige_chave": False, "disponivel": True}]
        }
    )

    slug: str
    exige_chave: bool
    disponivel: bool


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


@app.exception_handler(rerank.RerankIndisponivel)
def _rerank_indisponivel(_request: Request, erro: rerank.RerankIndisponivel) -> JSONResponse:
    log.warning("%s", erro)
    return JSONResponse({"detail": "modelo de rerank indisponível"}, status_code=503)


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


def _disponivel(conn: Connection, slug: str) -> bool:
    return not _falta_chave(slug) and not db.motivo_indisponivel(conn, slug)


def _exigir_modelo(conn: Connection, modelo: str) -> None:
    """422 sem carga ativa, 503 sem a chave do provedor. A identidade quem confere é `busca`."""
    if modelo not in MODELOS or not db.tem_carga_ativa(conn, modelo):
        lista = ", ".join(s for s in MODELOS if _disponivel(conn, s)) or "nenhum"
        raise HTTPException(422, f"modelo desconhecido ou sem carga ativa; disponíveis: {lista}")
    if falta := _falta_chave(modelo):
        raise HTTPException(503, f"modelo {modelo} indisponível: {falta}")


def _filtros(
    origem: Literal["query", "body"],
    area: str | None,
    tema: str | None,
    ano_de: int | None,
    ano_ate: int | None,
) -> busca.Filtros:
    if ano_de is not None and ano_ate is not None and ano_de > ano_ate:
        msg = "ano_de deve ser menor ou igual a ano_ate"
        raise RequestValidationError([{"loc": [origem, "ano_de"], "msg": msg}])
    return busca.Filtros(area, tema, ano_de, ano_ate)


@contextmanager
def _corpus(request: Request) -> Iterator[Connection]:
    """Conexão para uma requisição que lê o corpus; 503 antes da primeira ingestão."""
    with request.app.state.engine.connect() as conn:
        # Um só retrato do banco para checagens, busca e campos, mesmo com uma ingestão no meio.
        conn.execution_options(isolation_level="REPEATABLE READ")
        if not db.tem_corpus(conn):
            raise HTTPException(503, "dados ainda não ingeridos")
        yield conn


SEM_CORPUS = {
    "model": ErroIndisponivel,
    "description": "Banco fora do ar ou corpus ainda não ingerido",
    "content": {"application/json": {"example": {"detail": "dados ainda não ingeridos"}}},
}


@app.get("/filtros", summary="Lista os valores dos filtros", responses={503: SEM_CORPUS})
def filtros(request: Request) -> ValoresFiltros:
    """Áreas e temas distintos, em ordem alfabética, e o primeiro e o último ano dos documentos."""
    with _corpus(request) as conn:
        linha = conn.execute(
            text(
                "SELECT ARRAY(SELECT DISTINCT area FROM documento WHERE area IS NOT NULL "
                "ORDER BY area) AS areas, "
                "ARRAY(SELECT DISTINCT tema FROM documento WHERE tema IS NOT NULL "
                "ORDER BY tema) AS temas, "
                "min(anoacordao) AS ano_min, max(anoacordao) AS ano_max FROM documento"
            )
        ).one()
    return ValoresFiltros(**linha._mapping)


@app.get("/modelos", summary="Lista os modelos de embedding", responses={503: SEM_CORPUS})
def modelos(request: Request) -> list[ModeloRegistrado]:
    """Todos os modelos registrados. `/buscar` só aceita os que têm `disponivel` verdadeiro."""
    with _corpus(request) as conn:
        return [
            ModeloRegistrado(
                slug=slug,
                exige_chave=modelo.provedor == "jina",
                disponivel=_disponivel(conn, slug),
            )
            for slug, modelo in MODELOS.items()
        ]


@app.get(
    "/buscar",
    summary="Busca acórdãos",
    responses={
        422: {
            "model": ErroEntrada,
            "description": "Parâmetro inválido, intervalo de anos invertido ou `rerank=true` sem "
            "`modo=hibrida` (lista), ou modelo sem carga ativa (texto)",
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
            "description": "Banco fora do ar, corpus ainda não ingerido, modelo indisponível ou, "
            "só com `rerank=true`, modelo de rerank indisponível",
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
    area: FiltroArea = None,
    tema: FiltroTema = None,
    ano_de: FiltroAnoDe = None,
    ano_ate: FiltroAnoAte = None,
    rerank: Annotated[
        bool,
        Query(
            description="Reordena os 50 primeiros da fusão com um cross-encoder, na CPU, e aumenta "
            "a latência. Exige `modo=hibrida` explícito."
        ),
    ] = False,
) -> RespostaBusca:
    """Busca nos enunciados e excertos, do mais relevante para o menos relevante.

    Com filtros, só entram os documentos que satisfazem todos eles. Com `rerank=true`, o score é o
    do cross-encoder, que pode ser negativo.
    """
    escolhidos = _filtros("query", area, tema, ano_de, ano_ate)
    if rerank and modo != "hibrida":
        msg = "rerank=true exige modo=hibrida"
        raise RequestValidationError([{"loc": ["query", "rerank"], "msg": msg}])
    with _corpus(request) as conn:
        if modo != "lexical":
            _exigir_modelo(conn, modelo)
        inicio = time.perf_counter()
        if modo == "lexical":
            achados = busca.lexical(conn, q, k, filtros=escolhidos)
        elif modo == "densa":
            achados = busca.densa(conn, q, modelo, k, dispositivo="cuda", filtros=escolhidos)
        else:
            achados = busca.hibrida(
                conn, q, modelo, k, dispositivo="cuda", filtros=escolhidos, rerank=rerank
            )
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
        rerank=rerank,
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
            "description": "Pergunta ou filtro inválido, intervalo de anos invertido ou campo "
            "desconhecido no corpo",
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

    Com filtros, só são recuperados os documentos que satisfazem todos eles; se não houver nenhum,
    a resposta é uma recusa, sem chamar o LLM.

    A pergunta e os trechos recuperados são enviados a um provedor externo de LLM (OpenRouter).
    """
    escolhidos = _filtros("body", corpo.area, corpo.tema, corpo.ano_de, corpo.ano_ate)
    with _corpus(request) as conn:
        try:
            docs = rag.recuperar_documentos(conn, corpo.pergunta, filtros=escolhidos)
        except (db.ModeloIndisponivel, OSError) as erro:  # OSError: pesos que não baixaram
            log.warning("%s", erro)
            raise HTTPException(503, "modelo de recuperação indisponível") from erro
    # Fora do with: a espera pelo LLM não prende uma conexão do pool. Com os documentos prontos,
    # `responder` não usa `conn`, já devolvida.
    return rag.responder(conn, corpo.pergunta, documentos_preparados=docs, permitir_fallback=True)
