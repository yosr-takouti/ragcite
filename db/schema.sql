-- RagCite : schéma PostgreSQL + pgvector
-- Recherche hybride : vecteurs (pgvector, HNSW) + plein texte français (tsvector, GIN)
-- Multilocataire : chaque ligne porte un tenant_id, toutes les requêtes filtrent dessus.

CREATE EXTENSION IF NOT EXISTS vector;

CREATE TABLE IF NOT EXISTS tenants (
    id   TEXT PRIMARY KEY,
    name TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS documents (
    id         BIGSERIAL PRIMARY KEY,
    tenant_id  TEXT NOT NULL REFERENCES tenants(id),
    title      TEXT NOT NULL,
    source     TEXT NOT NULL,
    created_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (tenant_id, source)
);

CREATE TABLE IF NOT EXISTS chunks (
    id          BIGSERIAL PRIMARY KEY,
    tenant_id   TEXT   NOT NULL REFERENCES tenants(id),
    document_id BIGINT NOT NULL REFERENCES documents(id) ON DELETE CASCADE,
    position    INT    NOT NULL,
    content     TEXT   NOT NULL,
    embedding   vector(384) NOT NULL,
    tsv         tsvector GENERATED ALWAYS AS (to_tsvector('french'::regconfig, content)) STORED
);

CREATE INDEX IF NOT EXISTS chunks_embedding_hnsw ON chunks USING hnsw (embedding vector_cosine_ops);
CREATE INDEX IF NOT EXISTS chunks_tsv_gin        ON chunks USING gin (tsv);
CREATE INDEX IF NOT EXISTS chunks_tenant         ON chunks (tenant_id);

INSERT INTO tenants (id, name) VALUES ('demo', 'Locataire de démonstration')
ON CONFLICT (id) DO NOTHING;
