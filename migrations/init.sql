-- =============================================================
-- NeuralSearch — PostgreSQL + pgvector schema
-- Run once on a fresh database. Idempotent (IF NOT EXISTS).
-- =============================================================

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";

-- -------------------------------------------------------------
-- Workspaces
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS workspaces (
  id          UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
  path        TEXT        NOT NULL UNIQUE,
  name        TEXT        NOT NULL,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  indexed_at  TIMESTAMPTZ,
  file_count  INT         NOT NULL DEFAULT 0,
  chunk_count INT         NOT NULL DEFAULT 0
);

-- -------------------------------------------------------------
-- File hashes — for incremental indexing
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS file_hashes (
  id           UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
  workspace_id UUID        NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  file_path    TEXT        NOT NULL,
  sha256       CHAR(64)    NOT NULL,
  indexed_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  chunk_count  INT         NOT NULL DEFAULT 0,
  UNIQUE (workspace_id, file_path)
);

CREATE INDEX IF NOT EXISTS idx_file_hashes_workspace
  ON file_hashes(workspace_id);

-- -------------------------------------------------------------
-- Code chunks — pgvector embeddings for hybrid search
-- embedding(768) = CodeBERT output dimension
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS code_chunks (
  id             UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
  workspace_id   UUID        NOT NULL REFERENCES workspaces(id) ON DELETE CASCADE,
  file_path      TEXT        NOT NULL,
  language       TEXT        NOT NULL,
  function_name  TEXT        NOT NULL,
  signature      TEXT,
  docstring      TEXT,
  snippet        TEXT        NOT NULL,
  start_line     INT         NOT NULL,
  end_line       INT         NOT NULL,
  token_count    INT         NOT NULL DEFAULT 0,
  embedding      vector(768),
  created_at     TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at     TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- HNSW index for fast approximate nearest-neighbour (cosine)
CREATE INDEX IF NOT EXISTS idx_code_chunks_embedding
  ON code_chunks
  USING hnsw (embedding vector_cosine_ops)
  WITH (m = 16, ef_construction = 64);

CREATE INDEX IF NOT EXISTS idx_code_chunks_workspace
  ON code_chunks(workspace_id);

CREATE INDEX IF NOT EXISTS idx_code_chunks_language
  ON code_chunks(language);

-- Full-text search index for BM25 hybrid
ALTER TABLE code_chunks
  ADD COLUMN IF NOT EXISTS fts tsvector
    GENERATED ALWAYS AS (
      to_tsvector('english',
        coalesce(function_name, '') || ' ' ||
        coalesce(signature, '') || ' ' ||
        coalesce(docstring, '') || ' ' ||
        coalesce(snippet, '')
      )
    ) STORED;

CREATE INDEX IF NOT EXISTS idx_code_chunks_fts
  ON code_chunks USING gin(fts);

-- -------------------------------------------------------------
-- API keys (optional local auth)
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS api_keys (
  id         UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
  key_hash   CHAR(64)    NOT NULL UNIQUE,  -- SHA-256 of the raw key
  name       TEXT        NOT NULL,
  created_at TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  last_used  TIMESTAMPTZ,
  revoked    BOOLEAN     NOT NULL DEFAULT FALSE
);

-- -------------------------------------------------------------
-- Index jobs — audit log
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS index_jobs (
  id           TEXT        PRIMARY KEY,   -- job_<unix_nano>
  workspace_id UUID        REFERENCES workspaces(id) ON DELETE SET NULL,
  status       TEXT        NOT NULL DEFAULT 'queued',
                                          -- queued|running|done|error
  started_at   TIMESTAMPTZ,
  finished_at  TIMESTAMPTZ,
  files_total  INT         NOT NULL DEFAULT 0,
  files_done   INT         NOT NULL DEFAULT 0,
  error_msg    TEXT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

-- -------------------------------------------------------------
-- Search analytics (optional, for dashboard stats)
-- -------------------------------------------------------------
CREATE TABLE IF NOT EXISTS search_queries (
  id           UUID        PRIMARY KEY DEFAULT uuid_generate_v4(),
  workspace_id UUID        REFERENCES workspaces(id) ON DELETE SET NULL,
  query        TEXT        NOT NULL,
  language     TEXT,
  result_count INT         NOT NULL DEFAULT 0,
  latency_ms   INT,
  created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE INDEX IF NOT EXISTS idx_search_queries_created
  ON search_queries(created_at DESC);

-- -------------------------------------------------------------
-- update helper
-- -------------------------------------------------------------
CREATE OR REPLACE FUNCTION update_updated_at()
RETURNS TRIGGER LANGUAGE plpgsql AS $$
BEGIN
  NEW.updated_at = NOW();
  RETURN NEW;
END;
$$;

DROP TRIGGER IF EXISTS trg_code_chunks_updated_at ON code_chunks;
CREATE TRIGGER trg_code_chunks_updated_at
  BEFORE UPDATE ON code_chunks
  FOR EACH ROW EXECUTE FUNCTION update_updated_at();
