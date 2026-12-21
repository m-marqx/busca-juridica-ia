import pytest

from projeto_b import embeddings


def _tokenizar(textos, **kwargs):
    # Tokenizer falso: um token por palavra do texto recebido (prefixo incluído).
    return {"input_ids": [t.split() for t in textos]}


@pytest.fixture(autouse=True)
def _isolar_relatorio_truncamento(monkeypatch, tmp_path_factory):
    # gerar grava results/ relativo ao cwd e carrega o tokenizer real: isola os dois em todo teste.
    monkeypatch.chdir(tmp_path_factory.mktemp("cwd"))
    monkeypatch.setattr(embeddings, "_tokenizador", lambda slug: _tokenizar)
