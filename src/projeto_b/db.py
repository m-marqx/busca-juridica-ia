"""Conexão com o PostgreSQL, criação do esquema e estado dos modelos publicados."""

import json
from pathlib import Path
from typing import NamedTuple

from pgvector.psycopg import register_vector
from psycopg.types import TypeInfo
from sqlalchemy import Connection, Engine, create_engine, event, text

from projeto_b import config, embeddings, modelos

ESQUEMA = Path(__file__).resolve().parents[2] / "sql" / "schema.sql"
DIM_MAXIMA = 2000  # limite do índice HNSW do pgvector para o tipo vector


class ModeloIndisponivel(Exception):
    """O modelo publicado no banco não serve para a configuração atual."""


class Publicacao(NamedTuple):
    tabela: bool  # emb_<slug> existe
    identidade: dict | None  # None sem linha em modelo_emb
    disponivel: bool


def engine() -> Engine:
    eng = create_engine(config.database_url())

    # No checkout, e não no connect: outro processo pode criar a extensão depois que a conexão já
    # está no pool. `info` dura o mesmo que a conexão do driver, então o registro ocorre uma vez.
    @event.listens_for(eng, "checkout")
    def _registrar_vector(dbapi_conn, registro, _proxy):
        if "vector" not in registro.info and TypeInfo.fetch(dbapi_conn, "vector") is not None:
            register_vector(dbapi_conn)
            registro.info["vector"] = True

    return eng


def criar_esquema(conn: Connection) -> None:
    # exec_driver_sql sem parâmetros: o SQLAlchemy não interpreta ":"/"$" e o psycopg
    # aceita vários comandos (inclusive o bloco DO $$) numa só chamada.
    conn.exec_driver_sql(ESQUEMA.read_text(encoding="utf-8"))
    register_vector(conn.connection.driver_connection)


def validar_dim(dim: int) -> None:
    if not isinstance(dim, int) or not 0 < dim <= DIM_MAXIMA:
        raise ValueError(
            f"dimensão inválida: {dim!r}; use um modelo ou dimensão de até {DIM_MAXIMA}, "
            "o limite do índice HNSW"
        )


def criar_tabela_emb(conn: Connection, slug: str, dim: int) -> None:
    tabela = modelos.tabela(slug)  # valida o slug antes de interpolar (AD-003)
    validar_dim(dim)
    conn.exec_driver_sql(
        f"CREATE TABLE IF NOT EXISTS {tabela} ("
        "trecho_id text PRIMARY KEY REFERENCES trecho(id) ON DELETE CASCADE, "
        f"vetor vector({dim}) NOT NULL)"
    )
    conn.exec_driver_sql(
        f"CREATE INDEX IF NOT EXISTS {tabela}_hnsw ON {tabela} "
        "USING hnsw (vetor vector_cosine_ops) WITH (m = 16, ef_construction = 64)"
    )


def _publicacao(conn: Connection, slug: str) -> Publicacao:
    registro, tabela = conn.execute(
        text("SELECT to_regclass('modelo_emb') IS NOT NULL, to_regclass(:tabela) IS NOT NULL"),
        {"tabela": modelos.tabela(slug)},
    ).one()
    # Banco de antes de modelo_emb: consultar a tabela ausente abortaria a transação de quem chama.
    linha = (
        registro
        and conn.execute(
            text("SELECT identidade, disponivel FROM modelo_emb WHERE slug = :slug"), {"slug": slug}
        ).one_or_none()
    )
    return Publicacao(tabela, *(linha or (None, False)))


def tem_corpus(conn: Connection) -> bool:
    # Em duas consultas: ler a tabela ausente abortaria a transação de quem chama.
    return conn.scalar(text("SELECT to_regclass('documento') IS NOT NULL")) and conn.scalar(
        text("SELECT EXISTS (SELECT 1 FROM documento)")
    )


def tem_carga_ativa(conn: Connection, slug: str) -> bool:
    """Tabela presente e linha ativa, sem conferir a identidade como `motivo_indisponivel`."""
    publicada = _publicacao(conn, slug)
    return publicada.tabela and publicada.disponivel


def _divergencia(slug: str, publicada: Publicacao, atual: dict) -> str | None:
    """Por que só uma substituição explícita serve; None na primeira carga ou identidade igual."""
    if publicada.identidade == atual or publicada == (False, None, False):
        return None
    if publicada.identidade is None:
        motivo = f"a tabela {modelos.tabela(slug)} existe sem identidade registrada em modelo_emb"
    else:
        motivo = (
            "a identidade publicada em modelo_emb difere da configuração atual "
            f"(publicada: {publicada.identidade}; atual: {atual})"
        )
    return (
        f"modelo {slug!r}: {motivo}; para reconstruir a tabela a partir do cache, rode "
        f"`python -m projeto_b ingerir --modelos {slug} --substituir-modelo`"
    )


def motivo_indisponivel(conn: Connection, slug: str) -> str | None:
    """None se a busca pode usar o modelo agora; senão, o motivo, pronto para mostrar.

    Exige linha ativa em `modelo_emb`, tabela e identidade igual à da configuração atual. Lê só o
    catálogo e uma linha pela chave: serve para ser chamada a cada requisição.
    """
    try:
        atual = embeddings.identidade_atual(slug)
    except RuntimeError as e:  # Jina carregada, mas sem JINA_MODEL no ambiente
        return f"modelo {slug!r}: {e}"
    publicada = _publicacao(conn, slug)
    if motivo := _divergencia(slug, publicada, atual):
        return motivo
    if not (publicada.tabela and publicada.disponivel):
        return (
            f"modelo {slug!r} sem vetores para todos os trechos do banco; "
            f"rode `python -m projeto_b ingerir --modelos {slug}`"
        )
    return None


def preparar_modelo(conn: Connection, slug: str, substituir: bool) -> None:
    """Deixa tabela e registro do modelo com a identidade atual.

    Só `atualizar_disponibilidade`, no fim da mesma transação, diz se ele pode ser usado.

    Trocar uma identidade publicada, ou uma tabela de origem desconhecida, apaga a tabela inteira
    e exige `substituir`; sem ele, ModeloIndisponivel.
    """
    atual, dim = embeddings.identidade_atual(slug), modelos.MODELOS[slug].dim
    publicada = _publicacao(conn, slug)
    motivo = _divergencia(slug, publicada, atual)
    if motivo and not substituir:
        raise ModeloIndisponivel(motivo)
    if publicada.identidade != atual:
        conn.exec_driver_sql(f"DROP TABLE IF EXISTS {modelos.tabela(slug)}")
        conn.execute(
            text(
                "INSERT INTO modelo_emb (slug, modelo_id, dim, identidade, gerado_em) "
                "VALUES (:slug, :modelo_id, :dim, CAST(:identidade AS jsonb), now()) "
                "ON CONFLICT (slug) DO UPDATE SET modelo_id = EXCLUDED.modelo_id, "
                "dim = EXCLUDED.dim, identidade = EXCLUDED.identidade, "
                "gerado_em = EXCLUDED.gerado_em"
            ),
            {
                "slug": slug,
                "modelo_id": atual["modelo_id"],
                "dim": dim,
                "identidade": json.dumps(atual),
            },
        )
    criar_tabela_emb(conn, slug, dim)


def atualizar_disponibilidade(conn: Connection) -> None:
    """Marca como disponíveis só os modelos com vetor para todos os trechos atuais.

    Vale para todos, não só os da ingestão: trecho novo ou alterado deixa os outros incompletos.
    """
    conn.exec_driver_sql("UPDATE modelo_emb SET disponivel = false")
    for slug in modelos.MODELOS:
        if _publicacao(conn, slug).tabela:
            conn.execute(
                text(
                    "UPDATE modelo_emb SET disponivel = true WHERE slug = :slug AND NOT EXISTS ("
                    "SELECT 1 FROM trecho t WHERE NOT EXISTS (SELECT 1 FROM "
                    f"{modelos.tabela(slug)} e WHERE e.trecho_id = t.id))"
                ),
                {"slug": slug},
            )
