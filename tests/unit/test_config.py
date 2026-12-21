from pathlib import Path

import pytest

from projeto_b import config


def test_database_url_ausente_levanta_erro_com_mensagem_exata(monkeypatch):
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(RuntimeError) as erro:
        config.database_url()
    assert str(erro.value) == "DATABASE_URL não definida"


def test_database_url_definida_retorna_valor(monkeypatch):
    url = "postgresql+psycopg://u:s@localhost:5433/projeto_b"
    monkeypatch.setenv("DATABASE_URL", url)
    assert config.database_url() == url


def test_diretorios_padrao():
    assert config.DATA_DIR == Path("data")
    assert config.RESULTS_DIR == Path("results")
