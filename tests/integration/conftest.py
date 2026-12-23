import hashlib
import shutil
from pathlib import Path
from types import SimpleNamespace

import httpx2
import numpy as np
import openai
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import Connection, create_engine, event, make_url, text

from projeto_b import api, config, dados, dispositivos, embeddings, ingestao, jina, llm, rerank
from projeto_b import db as db_mod
from projeto_b.modelos import MODELOS

BANCO_TESTE = "projeto_b_test"
MINI = Path(__file__).parents[1] / "fixtures" / "mini"
ARTIGO = Path(__file__).parents[2] / "results" / "artigo.csv"


def _apagar_esquema(conn: Connection) -> None:
    assert conn.engine.url.database == BANCO_TESTE  # nunca apagar o esquema do banco de dev
    conn.exec_driver_sql("DROP SCHEMA public CASCADE; CREATE SCHEMA public")


@pytest.fixture(scope="session")
def url_teste() -> str:
    # Sem DATABASE_URL, config.database_url() falha com a mensagem de configuração (sem skip).
    url_dev = config.database_url()
    url = make_url(url_dev).set(database=BANCO_TESTE)
    admin = create_engine(url_dev, isolation_level="AUTOCOMMIT")
    with admin.connect() as conn:
        existe = conn.scalar(
            text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": BANCO_TESTE}
        )
        if not existe:
            conn.exec_driver_sql(f'CREATE DATABASE "{BANCO_TESTE}"')
    admin.dispose()

    url_str = url.render_as_string(hide_password=False)
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", url_str)
        eng = db_mod.engine()
        with eng.begin() as conn:
            _apagar_esquema(conn)
            db_mod.criar_esquema(conn)
        eng.dispose()
    return url_str


@pytest.fixture(scope="session")
def engine_teste(url_teste):
    """Uma só para a sessão. Com uma conexão nova por teste e várias suítes de uma vez, o Windows
    reusa uma porta local cedo demais, e a fixture falha com "Address already in use" (10048)."""
    with pytest.MonkeyPatch.context() as mp:
        mp.setenv("DATABASE_URL", url_teste)
        eng = db_mod.engine()

    @event.listens_for(eng, "checkout")
    def _sem_ajustes(conexao, _registro, _proxy):
        conexao.execute("RESET ALL")  # um SET confirmado num teste não passa para o seguinte
        conexao.commit()

    yield eng
    eng.dispose()


@pytest.fixture
def db(engine_teste, url_teste, monkeypatch):
    """Engine do banco de teste, vazio; DATABASE_URL aponta para ele durante o teste."""
    monkeypatch.setenv("DATABASE_URL", url_teste)
    with engine_teste.begin() as conn:
        # Tabelas emb_* são apagadas (não truncadas): cada teste cria as suas com a dimensão certa.
        emb = conn.scalars(
            text(
                "SELECT tablename FROM pg_tables "
                "WHERE schemaname = 'public' AND tablename LIKE 'emb\\_%'"
            )
        ).all()
        for tabela in emb:
            conn.exec_driver_sql(f'DROP TABLE "{tabela}"')
        conn.exec_driver_sql("TRUNCATE documento, consulta, qrel, trecho")
        # Recriada, e não truncada: um teste a deixa com o layout anterior.
        conn.exec_driver_sql("DROP TABLE IF EXISTS modelo_emb")
        db_mod.criar_esquema(conn)
    return engine_teste


@pytest.fixture
def sem_esquema(db):
    """Banco de teste sem tabelas nem extensões, como antes da primeira ingestão."""
    with db.begin() as conn:
        _apagar_esquema(conn)
    yield
    with db.begin() as conn:
        _apagar_esquema(conn)
        db_mod.criar_esquema(conn)
    db.dispose()  # as conexões guardadas conhecem o tipo vector da extensão apagada


def vetor_falso(texto: str, dim: int = 768) -> np.ndarray:
    """Vetor unitário determinístico do texto sem o prefixo do e5 ("query: " / "passage: ").

    Sem o prefixo, a consulta igual ao texto de um trecho recebe o mesmo vetor (cosseno 1).
    """
    puro = texto.removeprefix("query: ").removeprefix("passage: ")
    rng = np.random.default_rng(list(hashlib.sha256(puro.encode("utf-8")).digest()))
    v = rng.normal(size=dim).astype(np.float32)
    return v / np.linalg.norm(v)


class CodificadorFalso:
    """Imita SentenceTransformer.encode com vetor_falso e registra os textos e lotes recebidos."""

    def __init__(self, dim: int = 768):
        self.dim = dim
        self.textos: list[str] = []
        self.batch_sizes: list[int] = []

    def encode(self, textos, batch_size=32, normalize_embeddings=True):
        self.textos.extend(textos)
        self.batch_sizes.append(batch_size)
        return np.stack([vetor_falso(t, self.dim) for t in textos])


def _tokenizar(textos, **kwargs):
    return {"input_ids": [t.split() for t in textos]}


@pytest.fixture
def mini(db, tmp_path, monkeypatch):
    """Ingestão do mini-corpus isolada: cópia da fixture em tmp/data/raw, cwd e results/ em tmp,
    com a cópia do artigo.csv publicado,
    download, APIs da Jina e do OpenRouter e modelos reais proibidos, codificadores/tokenizer
    falsos, geração na CPU sem comparar dispositivos e consultas na CPU mesmo se pedirem a GPU.
    `ingestao.ingerir()` passa a usá-la."""
    raw = tmp_path / "data" / "raw"
    shutil.copytree(MINI, raw)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(config, "DATA_DIR", tmp_path / "data")
    monkeypatch.setattr(config, "RESULTS_DIR", tmp_path / "results")
    config.RESULTS_DIR.mkdir()
    shutil.copy(ARTIGO, config.RESULTS_DIR)

    def sem_rede(*args, **kwargs):
        raise AssertionError("rede ou modelo real num teste; os dados já estão em data/raw")

    monkeypatch.setattr(dados, "hf_hub_download", sem_rede)
    monkeypatch.setattr(jina, "_cliente", sem_rede)
    monkeypatch.setenv("JINA_API_KEY", "jina_chave_falsa")  # a real pode estar no ambiente
    monkeypatch.delenv("JINA_MODEL", raising=False)
    monkeypatch.setattr(llm, "_cliente", sem_rede)
    monkeypatch.setattr(llm, "INTERVALO", 0)  # a espera real é testada com relógio falso
    monkeypatch.setenv("OPENROUTER_API_KEY", "openrouter_chave_falsa")
    monkeypatch.setenv("OPENROUTER_MODEL", "teste/principal:free")
    monkeypatch.setenv("OPENROUTER_MODEL_FALLBACK", "teste/reserva:free")
    codificadores = {s: CodificadorFalso(m.dim) for s, m in MODELOS.items()}
    monkeypatch.setattr(embeddings, "_modelo", codificadores.__getitem__)
    monkeypatch.setattr(embeddings, "_carregar", sem_rede)
    monkeypatch.setattr(rerank, "_modelo", sem_rede)
    escolha = dispositivos.Escolha("cpu", "cpu", None)
    monkeypatch.setattr(dispositivos, "escolher", lambda *args: escolha)
    monkeypatch.setattr(dispositivos, "verificar_cuda", lambda: "sem GPU nos testes")
    monkeypatch.setattr(embeddings, "_gpu_consultas", {})
    monkeypatch.setattr(embeddings, "_tokenizador", lambda slug: _tokenizar)
    return SimpleNamespace(
        raw=raw,
        codificador=codificadores["e5-base"],
        codificadores=codificadores,
        vetor=vetor_falso,
    )


@pytest.fixture
def cliente_api(mini):
    """Cliente da API no banco de teste, com a pré-carga (no codificador falso) já terminada."""
    with TestClient(api.app) as cliente:
        api.app.state.pre_carga.join()
        yield cliente


@pytest.fixture
def corpus_mini(mini):
    """Banco de teste com o mini-corpus ingerido (e5-base com vetor_falso)."""
    ingestao.ingerir()
    return mini


@pytest.fixture
def corpus_bge(corpus_mini):
    """Mini-corpus também com o bge-m3, o modelo padrão do RAG."""
    ingestao.ingerir(["bge-m3"])
    return corpus_mini


@pytest.fixture
def cliente_falso(mini, monkeypatch):
    """Troca só o cliente do OpenRouter e devolve os pedidos recebidos.

    Responde em ordem com o texto, o status de erro ou a exceção.
    """

    def trocar(*respostas) -> list[dict]:
        pedidos, fila = [], iter(respostas)

        def create(**pedido):
            pedidos.append(pedido)
            r = next(fila)
            if isinstance(r, Exception):
                raise r
            if isinstance(r, int):
                http = httpx2.Response(r, request=httpx2.Request("POST", llm.URL))
                raise openai.APIStatusError(f"motivo {r}", response=http, body=None)
            escolha = SimpleNamespace(message=SimpleNamespace(content=r), finish_reason="stop")
            uso = SimpleNamespace(prompt_tokens=11, completion_tokens=7)
            return SimpleNamespace(choices=[escolha], usage=uso)

        cliente = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        monkeypatch.setattr(llm, "_cliente", lambda: cliente)
        return pedidos

    return trocar
