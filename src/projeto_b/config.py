"""Configuração lida do ambiente num só lugar."""

import os
from pathlib import Path

DATA_DIR = Path("data")
RESULTS_DIR = Path("results")


def database_url() -> str:
    url = os.environ.get("DATABASE_URL")
    if url is None:
        raise RuntimeError("DATABASE_URL não definida")
    return url
