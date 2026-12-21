-- Esquema do projeto; idempotente (db.criar_esquema roda a cada ingestão).
CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS unaccent;

DO $$ BEGIN
  IF NOT EXISTS (SELECT 1 FROM pg_ts_config WHERE cfgname = 'pt_unaccent') THEN
    CREATE TEXT SEARCH CONFIGURATION pt_unaccent (COPY = portuguese);
    ALTER TEXT SEARCH CONFIGURATION pt_unaccent
      ALTER MAPPING FOR hword, hword_part, word WITH unaccent, portuguese_stem;
  END IF;
END $$;

CREATE TABLE IF NOT EXISTS documento (
  id          text PRIMARY KEY,
  numacordao  text,
  anoacordao  int,
  area        text,
  tema        text,
  subtema     text,
  enunciado   text NOT NULL,
  excerto     text,
  tsv tsvector GENERATED ALWAYS AS
      (to_tsvector('pt_unaccent', coalesce(enunciado, '') || ' ' || coalesce(excerto, ''))) STORED
);
CREATE INDEX IF NOT EXISTS documento_tsv_gin ON documento USING gin (tsv);

CREATE TABLE IF NOT EXISTS consulta (
  id     text PRIMARY KEY,
  grupo  text NOT NULL CHECK (grupo IN ('G1', 'G2', 'G3')),
  texto  text NOT NULL
);

CREATE TABLE IF NOT EXISTS qrel (
  consulta_id  text REFERENCES consulta(id),
  documento_id text REFERENCES documento(id),
  nota         smallint NOT NULL CHECK (nota BETWEEN 0 AND 3),
  PRIMARY KEY (consulta_id, documento_id)
);

CREATE TABLE IF NOT EXISTS trecho (
  id           text PRIMARY KEY,           -- "<documento_id>:<ordem>"
  documento_id text NOT NULL REFERENCES documento(id) ON DELETE CASCADE,
  ordem        int  NOT NULL,
  texto        text NOT NULL,
  n_palavras   int  NOT NULL
);
CREATE INDEX IF NOT EXISTS trecho_documento ON trecho (documento_id);

-- uma por modelo, criada por db.criar_tabela_emb(slug, dim):
-- CREATE TABLE IF NOT EXISTS emb_<slug> (
--   trecho_id text PRIMARY KEY REFERENCES trecho(id) ON DELETE CASCADE,
--   vetor     vector(<dim>) NOT NULL
-- );
-- CREATE INDEX IF NOT EXISTS emb_<slug>_hnsw ON emb_<slug>
--   USING hnsw (vetor vector_cosine_ops) WITH (m = 16, ef_construction = 64);
