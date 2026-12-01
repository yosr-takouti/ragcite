-- RagCite : isolation multilocataire avec la Row-Level Security (RLS) de PostgreSQL.
-- A executer apres schema.sql, avec le role proprietaire (ragcite).
-- 1. Role applicatif : ni superutilisateur, ni proprietaire des tables.
--    Il est donc soumis a la RLS (le proprietaire et les superutilisateurs la contournent).
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'ragcite_app') THEN
        CREATE ROLE ragcite_app LOGIN PASSWORD 'ragcite_app';
    END IF;
END
$$;

-- 2. Droits minimaux : l'API lit, elle n'ecrit jamais.
GRANT CONNECT ON DATABASE ragcite TO ragcite_app;
GRANT USAGE ON SCHEMA public TO ragcite_app;
GRANT SELECT ON tenants, documents, chunks TO ragcite_app;

-- 3. Activer la RLS sur les tables qui contiennent des donnees de partenaires.
ALTER TABLE documents ENABLE ROW LEVEL SECURITY;
ALTER TABLE chunks    ENABLE ROW LEVEL SECURITY;

-- 4. Politique : une ligne est visible seulement si son tenant_id correspond
--    au partenaire declare pour la transaction en cours (parametre app.tenant_id).
--    Si le parametre n'est pas defini, current_setting(..., true) renvoie NULL
--    et aucune ligne n'est visible : l'erreur ferme l'acces au lieu de l'ouvrir.
DROP POLICY IF EXISTS tenant_isolation ON documents;
CREATE POLICY tenant_isolation ON documents
    USING (tenant_id = current_setting('app.tenant_id', true));

DROP POLICY IF EXISTS tenant_isolation ON chunks;
CREATE POLICY tenant_isolation ON chunks
    USING (tenant_id = current_setting('app.tenant_id', true));
