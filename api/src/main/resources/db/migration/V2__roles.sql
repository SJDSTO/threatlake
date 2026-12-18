-- Rollen mit minimalen Rechten. Passwörter gehören nie in Migrationen:
-- Login-Benutzer legst du je Umgebung an und gibst ihnen eine dieser Rollen, z. B.
--   CREATE ROLE collector  LOGIN PASSWORD '…' IN ROLE tl_write;
--   CREATE ROLE api_reader LOGIN PASSWORD '…' IN ROLE tl_read;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'tl_write') THEN
        CREATE ROLE tl_write NOLOGIN;
    END IF;
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'tl_read') THEN
        CREATE ROLE tl_read NOLOGIN;
    END IF;
END
$$;

GRANT USAGE ON SCHEMA public TO tl_read, tl_write;
GRANT SELECT, INSERT, UPDATE, DELETE ON ALL TABLES IN SCHEMA public TO tl_write;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO tl_write;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO tl_read;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO tl_read;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT, INSERT, UPDATE, DELETE ON TABLES TO tl_write;
ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT USAGE ON SEQUENCES TO tl_write;
