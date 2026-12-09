-- Schemat RAG (docs/rag-architecture.md, sekcja 6).
-- Wykonywany przez obraz Postgresa tylko na pustym wolumenie.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE TABLE IF NOT EXISTS documents (
  id          uuid PRIMARY KEY DEFAULT gen_random_uuid(),
  source_path text UNIQUE NOT NULL,          -- ścieżka względem katalogu PDF, z "/"
  filename    text NOT NULL,
  category    text,                          -- pierwszy podfolder, NULL dla plików w katalogu głównym
  title       text,                          -- z metadanych PDF
  sha256      text NOT NULL,
  page_count  int,
  metadata    jsonb NOT NULL DEFAULT '{}',   -- np. {"warnings": ["no_text"]}
  indexed_at  timestamptz NOT NULL DEFAULT now()
);

-- Wymiar musi być równy EMBED_DIM (bge-m3 = 1024).
CREATE TABLE IF NOT EXISTS chunks (
  id          bigserial PRIMARY KEY,
  document_id uuid NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
  chunk_index int  NOT NULL,
  page        int  NOT NULL,                 -- numeracja od 1
  content     text NOT NULL,
  embedding   vector(1024) NOT NULL,
  metadata    jsonb NOT NULL DEFAULT '{}',   -- kopia source/filename/category/title do filtrów
  UNIQUE (document_id, chunk_index)
);

CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_content_trgm   ON chunks USING gin (content gin_trgm_ops);
CREATE INDEX IF NOT EXISTS chunks_metadata_gin   ON chunks USING gin (metadata jsonb_path_ops);
CREATE INDEX IF NOT EXISTS chunks_document_id    ON chunks (document_id);

-- Metadane listy wątków czatu; treść rozmów trzyma checkpointer LangGraph (etap 4).
CREATE TABLE IF NOT EXISTS threads (
  id         uuid PRIMARY KEY,
  title      text,
  archived   boolean NOT NULL DEFAULT false,
  created_at timestamptz NOT NULL DEFAULT now(),
  updated_at timestamptz NOT NULL DEFAULT now()
);
