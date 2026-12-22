"""Ingestão: prepara dados e vetores e publica a carga inteira numa transação (RF01, RF03)."""

import re
import time
from collections.abc import Iterable, Sequence

import pandas as pd
from sqlalchemy import Connection, text

from projeto_b import config, dados, db, embeddings
from projeto_b import modelos as registro
from projeto_b.fatiamento import Trecho, fatiar

# Recebem a carga atual por COPY e somem no fim da transação (inclusive no rollback).
PREPARO = """
CREATE TEMP TABLE s_documento (id text, numacordao text, anoacordao int, area text, tema text,
  subtema text, enunciado text, excerto text) ON COMMIT DROP;
CREATE TEMP TABLE s_consulta (id text, grupo text, texto text) ON COMMIT DROP;
CREATE TEMP TABLE s_qrel (consulta_id text, documento_id text, nota smallint) ON COMMIT DROP;
CREATE TEMP TABLE s_trecho (id text, documento_id text, ordem int, texto text, n_palavras int)
  ON COMMIT DROP;
"""

# qrels saem antes de documentos/consultas (FK sem cascata); trechos ausentes levam seus vetores
# em todas as emb_* (ON DELETE CASCADE).
REMOCOES = """
DELETE FROM qrel q WHERE NOT EXISTS (SELECT 1 FROM s_qrel s
  WHERE s.consulta_id = q.consulta_id AND s.documento_id = q.documento_id);
DELETE FROM trecho t WHERE NOT EXISTS (SELECT 1 FROM s_trecho s WHERE s.id = t.id);
DELETE FROM documento d WHERE NOT EXISTS (SELECT 1 FROM s_documento s WHERE s.id = d.id);
DELETE FROM consulta c WHERE NOT EXISTS (SELECT 1 FROM s_consulta s WHERE s.id = c.id);
"""

# IS DISTINCT FROM: linha igual não é reescrita (tsvector e índices intactos na reingestão).
UPSERTS = """
INSERT INTO documento (id, numacordao, anoacordao, area, tema, subtema, enunciado, excerto)
SELECT id, numacordao, anoacordao, area, tema, subtema, enunciado, excerto FROM s_documento
ON CONFLICT (id) DO UPDATE SET numacordao = EXCLUDED.numacordao,
  anoacordao = EXCLUDED.anoacordao, area = EXCLUDED.area, tema = EXCLUDED.tema,
  subtema = EXCLUDED.subtema, enunciado = EXCLUDED.enunciado, excerto = EXCLUDED.excerto
WHERE (documento.numacordao, documento.anoacordao, documento.area, documento.tema,
  documento.subtema, documento.enunciado, documento.excerto)
  IS DISTINCT FROM (EXCLUDED.numacordao, EXCLUDED.anoacordao, EXCLUDED.area, EXCLUDED.tema,
  EXCLUDED.subtema, EXCLUDED.enunciado, EXCLUDED.excerto);
INSERT INTO consulta (id, grupo, texto) SELECT id, grupo, texto FROM s_consulta
ON CONFLICT (id) DO UPDATE SET grupo = EXCLUDED.grupo, texto = EXCLUDED.texto;
INSERT INTO trecho (id, documento_id, ordem, texto, n_palavras)
SELECT id, documento_id, ordem, texto, n_palavras FROM s_trecho
ON CONFLICT (id) DO UPDATE SET documento_id = EXCLUDED.documento_id, ordem = EXCLUDED.ordem,
  texto = EXCLUDED.texto, n_palavras = EXCLUDED.n_palavras
WHERE (trecho.documento_id, trecho.ordem, trecho.texto, trecho.n_palavras)
  IS DISTINCT FROM (EXCLUDED.documento_id, EXCLUDED.ordem, EXCLUDED.texto, EXCLUDED.n_palavras);
INSERT INTO qrel (consulta_id, documento_id, nota)
SELECT consulta_id, documento_id, nota FROM s_qrel
ON CONFLICT (consulta_id, documento_id) DO UPDATE SET nota = EXCLUDED.nota;
"""


def ingerir(
    modelos: Sequence[str] = ("e5-base",),
    dispositivo: str = "auto",
    substituir_modelo: bool = False,
) -> None:
    """Carrega o corpus e os vetores dos `modelos` numa única transação.

    Vetor ausente do cache é gerado aqui nos modelos locais, em `dispositivo`; o cache da Jina tem
    de estar completo. `substituir_modelo` autoriza trocar a tabela dos modelos pedidos cuja
    identidade publicada difere da atual ou é desconhecida.
    """
    inicio = time.perf_counter()
    tabelas = {slug: registro.tabela(slug) for slug in modelos}  # slug desconhecido: KeyError

    # Tudo o que é externo ou caro termina antes da transação (RF01.7).
    raw = config.DATA_DIR / "raw"
    dados.baixar(raw)
    corpus = dados.ler(raw)
    dados.validar(corpus)
    _log(
        inicio,
        f"{len(corpus.docs)} documentos, {len(corpus.consultas)} consultas e "
        f"{len(corpus.qrels)} qrels validados",
    )
    trechos = [
        t
        for d in corpus.docs.itertuples()
        for t in fatiar(d.id, d.enunciado, None if pd.isna(d.excerto) else d.excerto)
    ]
    _log(inicio, f"{len(trechos)} trechos")
    vetores = _preparar_vetores(tabelas, trechos, dispositivo)
    _log(inicio, "vetores prontos: " + ", ".join(f"{s} {len(v)}" for s, v in vetores.items()))

    eng = db.engine()
    try:
        with eng.begin() as conn:
            db.criar_esquema(conn)
            for slug in tabelas:
                db.preparar_modelo(conn, slug, substituir_modelo)
            _sincronizar(conn, corpus, trechos)
            _log(inicio, "documentos, consultas, qrels e trechos sincronizados")
            for slug, df in vetores.items():
                _carregar_vetores(conn, slug, df)
                _log(inicio, f"{len(df)} vetores em {tabelas[slug]}")
            db.atualizar_disponibilidade(conn)
            estados = conn.execute(text("SELECT slug, disponivel FROM modelo_emb ORDER BY slug"))
            resumo = ", ".join(f"{s} {'disponível' if d else 'incompleto'}" for s, d in estados)
            _log(inicio, f"modelos: {resumo}")
        with eng.begin() as conn:
            conn.exec_driver_sql("ANALYZE")
        _log(inicio, "carga publicada")
    finally:
        eng.dispose()


def _preparar_vetores(
    slugs: Iterable[str], trechos: list[Trecho], dispositivo: str
) -> dict[str, pd.DataFrame]:
    vetores = {}
    # A Jina primeiro: um cache incompleto dela falha antes de horas de codificação local.
    for slug in sorted(slugs, key=lambda s: registro.MODELOS[s].provedor != "jina"):
        cache = config.DATA_DIR / "cache" / "emb" / f"{slug}.parquet"
        if registro.MODELOS[slug].provedor == "jina":
            vetores[slug] = embeddings.importar(slug, trechos, cache)
        else:
            vetores[slug] = embeddings.gerar(slug, trechos, cache, dispositivo)
    return vetores


def _log(inicio: float, msg: str) -> None:
    print(f"ingerir: {msg} ({time.perf_counter() - inicio:.1f} s)", flush=True)


def _sem_na(df: pd.DataFrame) -> Iterable[tuple]:
    return df.astype(object).where(df.notna(), None).itertuples(index=False, name=None)


def _copiar(conn: Connection, destino: str, linhas: Iterable, tipos: list[str] | None = None):
    # COPY pelo psycopg da mesma transação; com tipos é binário (exigido para tipar o vetor).
    formato = " WITH (FORMAT BINARY)" if tipos else ""
    cur = conn.connection.driver_connection.cursor()
    with cur, cur.copy(f"COPY {destino} FROM STDIN{formato}") as copia:
        if tipos:
            copia.set_types(tipos)
        for linha in linhas:
            copia.write_row(linha)


def _tabelas_emb(conn: Connection) -> list[str]:
    nomes = conn.scalars(
        text(
            "SELECT tablename FROM pg_tables "
            "WHERE schemaname = 'public' AND tablename LIKE 'emb\\_%'"
        )
    )
    # Os nomes vão interpolados no SQL: só os do formato emb_<slug>, vindos do catálogo.
    return [n for n in nomes if re.fullmatch(r"emb_[a-z0-9_]+", n)]


def _sincronizar(conn: Connection, corpus: dados.Corpus, trechos: list[Trecho]) -> None:
    conn.exec_driver_sql(PREPARO)
    for destino, df in (
        ("s_documento", corpus.docs),
        ("s_consulta", corpus.consultas),
        ("s_qrel", corpus.qrels),
    ):
        _copiar(conn, f"{destino} ({', '.join(df.columns)})", _sem_na(df))
    _copiar(conn, f"s_trecho ({', '.join(Trecho._fields)})", trechos)
    conn.exec_driver_sql("ANALYZE s_documento, s_consulta, s_qrel, s_trecho")
    conn.exec_driver_sql(REMOCOES)
    # Mesmo id com texto novo: o vetor antigo não vale em nenhum modelo, solicitado ou não.
    # Roda antes do upsert de trecho, que apagaria a diferença de texto.
    for tabela in _tabelas_emb(conn):
        conn.exec_driver_sql(
            f"DELETE FROM {tabela} e USING trecho t JOIN s_trecho s ON s.id = t.id "
            "WHERE e.trecho_id = t.id AND s.texto <> t.texto"
        )
    conn.exec_driver_sql(UPSERTS)


def _carregar_vetores(conn: Connection, slug: str, vetores: pd.DataFrame) -> None:
    tabela = registro.tabela(slug)
    # Inserir 65 mil vetores um a um no HNSW leva dezenas de minutos; construir depois, ~1 min.
    # shortcut: só a tabela vazia (1ª carga do modelo) reconstrói o índice em bloco; uma troca
    # em massa de vetores (cache regenerado) vai linha a linha. Medir na T18/feature 02.
    inicial = conn.scalar(text(f"SELECT NOT EXISTS (SELECT 1 FROM {tabela})"))
    if inicial:
        conn.exec_driver_sql(f"DROP INDEX IF EXISTS {tabela}_hnsw")
    conn.exec_driver_sql("CREATE TEMP TABLE s_vetor (trecho_id text, vetor vector) ON COMMIT DROP")
    _copiar(conn, "s_vetor", zip(vetores.trecho_id, vetores.vetor, strict=True), ["text", "vector"])
    # Reescrever um vetor igual reinsere a linha no HNSW: só o vetor diferente é atualizado.
    conn.exec_driver_sql(
        f"INSERT INTO {tabela} (trecho_id, vetor) SELECT trecho_id, vetor FROM s_vetor "
        f"ON CONFLICT (trecho_id) DO UPDATE SET vetor = EXCLUDED.vetor "
        f"WHERE {tabela}.vetor <> EXCLUDED.vetor"
    )
    conn.exec_driver_sql("DROP TABLE s_vetor")
    if inicial:
        # O grafo (~65 mil × 768 floats ≈ 250 MB) precisa caber na memória para construir rápido.
        conn.exec_driver_sql("SET LOCAL maintenance_work_mem = '512MB'")
        db.criar_tabela_emb(conn, slug, registro.MODELOS[slug].dim)  # recria o HNSW
