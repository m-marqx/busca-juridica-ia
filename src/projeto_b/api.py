"""API HTTP da busca e do RAG (RF13). Só traduz HTTP: a lógica fica em `busca` e `rag` (AD-004)."""

import logging
import threading
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import InterfaceError, OperationalError, TimeoutError

from projeto_b import config, db, embeddings

log = logging.getLogger(__name__)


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


@app.exception_handler(OperationalError)
@app.exception_handler(InterfaceError)
@app.exception_handler(TimeoutError)  # pool esgotado
def _banco_indisponivel(_request: Request, erro: Exception) -> JSONResponse:
    # Só o erro do driver: o do SQLAlchemy traz também o SQL e os parâmetros (a consulta).
    log.warning("banco indisponível: %s", getattr(erro, "orig", None) or erro)
    return JSONResponse({"detail": "banco indisponível"}, status_code=503)


@app.get("/saude")
def saude(request: Request) -> dict[str, str]:
    with request.app.state.engine.connect() as conn:
        conn.execute(text("SELECT 1"))
    return {"status": "ok"}
