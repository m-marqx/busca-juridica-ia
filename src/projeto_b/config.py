"""Configuração lida do ambiente num só lugar."""

import os
from pathlib import Path

DATA_DIR = Path("data")
RESULTS_DIR = Path("results")  # referências publicadas: a CLI só lê (AD-007)


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if url is None:
        raise RuntimeError("DATABASE_URL não definida")
    return url


def cors_origins() -> list[str]:
    origens = os.environ.get("CORS_ORIGINS", "http://localhost:3000")
    return [origem.strip() for origem in origens.split(",")]


def pasta_resultados() -> Path:
    """Destino de tudo que a CLI gera; criado se faltar."""
    pasta = DATA_DIR / "resultados"
    pasta.mkdir(parents=True, exist_ok=True)
    return pasta
