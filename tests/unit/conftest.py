import pytest

from projeto_b import dispositivos, embeddings, jina


def _tokenizar(textos, **kwargs):
    # Tokenizer falso: um token por palavra do texto recebido (prefixo incluído).
    return {"input_ids": [t.split() for t in textos]}


@pytest.fixture(autouse=True)
def _isolar_relatorio_truncamento(monkeypatch, tmp_path_factory):
    # gerar grava data/resultados/ relativo ao cwd e carrega o tokenizer real: isola os dois.
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))
    monkeypatch.setattr(embeddings, "_tokenizador", lambda slug: _tokenizar)


def _proibido(*args, **kwargs):
    raise AssertionError("carga de modelo real ou acesso à API da Jina num teste")


@pytest.fixture(autouse=True)
def _isolar_provedores(monkeypatch):
    # A comparação CPU/GPU codificaria textos a mais: por padrão os testes geram na CPU.
    escolha = dispositivos.Escolha("cpu", "cpu", None)
    monkeypatch.setattr(dispositivos, "escolher", lambda *args: escolha)
    monkeypatch.setattr(embeddings, "_carregar", _proibido)
    monkeypatch.setattr(jina, "_cliente", _proibido)
