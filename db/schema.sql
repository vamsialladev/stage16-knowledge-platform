-- Stage 16 knowledge platform: the one store (ADR 0002). Postgres 17 + pgvector.
-- Access fields are copied onto every chunk so both search legs filter the same row (ADR 0004).
-- Text in this database is redacted (ADR 0007); the raw text is never stored.

CREATE EXTENSION IF NOT EXISTS vector;

-- One row per document version (a catalogue id). Versions of one document share a family.
CREATE TABLE IF NOT EXISTS documents (
    doc_id          text PRIMARY KEY,
    version_id      text NOT NULL,
    tenant          text NOT NULL,
    properties      text[] NOT NULL,
    roles           text[] NOT NULL,
    classification  text NOT NULL,
    family          text NOT NULL,
    effective       date NOT NULL,
    source          text NOT NULL,
    trust           text NOT NULL,
    content_hash    text NOT NULL UNIQUE,
    is_current      boolean NOT NULL DEFAULT false,
    chunker         text NOT NULL,
    redactions      jsonb NOT NULL DEFAULT '{}'::jsonb,
    warnings        text[] NOT NULL DEFAULT '{}',
    ingested_at     timestamptz NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS documents_family ON documents (family);

CREATE TABLE IF NOT EXISTS chunks (
    chunk_id                bigserial PRIMARY KEY,
    doc_id                  text NOT NULL REFERENCES documents (doc_id) ON DELETE CASCADE,
    version_id              text NOT NULL,
    ordinal                 integer NOT NULL,
    text                    text NOT NULL,
    section                 text[] NOT NULL DEFAULT '{}',
    untrusted_instructions  boolean NOT NULL,
    tenant                  text NOT NULL,
    properties              text[] NOT NULL,
    roles                   text[] NOT NULL,
    classification          text NOT NULL,
    is_current              boolean NOT NULL DEFAULT false,
    length                  integer NOT NULL,
    embedding               vector(384),
    UNIQUE (doc_id, ordinal)
);
CREATE INDEX IF NOT EXISTS chunks_access ON chunks (tenant, is_current);
-- Approximate nearest neighbours for cosine distance; queries use iterative scan so the access filter cannot cut
-- the result short (ADR 0004).
CREATE INDEX IF NOT EXISTS chunks_embedding ON chunks USING hnsw (embedding vector_cosine_ops);

-- Keyword statistics for BM25 computed in SQL (k1 = 1.2, b = 0.75).
CREATE TABLE IF NOT EXISTS chunk_terms (
    chunk_id  bigint NOT NULL REFERENCES chunks (chunk_id) ON DELETE CASCADE,
    term      text NOT NULL,
    tf        integer NOT NULL,
    PRIMARY KEY (chunk_id, term)
);
CREATE INDEX IF NOT EXISTS chunk_terms_term ON chunk_terms (term);

-- Documents that failed the quality gate: reason codes only, kept 30 days (ADR 0008, 0009).
CREATE TABLE IF NOT EXISTS quarantine (
    doc_id          text PRIMARY KEY,
    content_hash    text NOT NULL,
    reasons         text[] NOT NULL,
    quarantined_at  timestamptz NOT NULL DEFAULT now(),
    expires_at      timestamptz NOT NULL
);

-- Forgotten content: a hash, an id, a time and a reason; never text (ADR 0008).
CREATE TABLE IF NOT EXISTS tombstones (
    content_hash  text PRIMARY KEY,
    doc_id        text NOT NULL,
    forgotten_at  timestamptz NOT NULL DEFAULT now(),
    reason        text NOT NULL
);

-- OpenLineage-style run events: ids, hashes and counts only (ADR 0016).
CREATE TABLE IF NOT EXISTS lineage_events (
    event_id    bigserial PRIMARY KEY,
    run_id      uuid NOT NULL,
    event_type  text NOT NULL,
    job         text NOT NULL,
    doc_id      text NOT NULL,
    event_time  timestamptz NOT NULL,
    event       jsonb NOT NULL
);
CREATE INDEX IF NOT EXISTS lineage_events_doc ON lineage_events (doc_id);
