\set ON_ERROR_STOP on
SELECT current_database() = 'datafinder_phase4a_demo' AS is_demo \gset
\if :is_demo
BEGIN;
DO $$
BEGIN
    IF NOT EXISTS (SELECT FROM pg_roles WHERE rolname = 'datafinder_phase4a_reader') THEN
        CREATE ROLE datafinder_phase4a_reader LOGIN NOSUPERUSER NOCREATEDB NOCREATEROLE NOREPLICATION NOBYPASSRLS;
    END IF;
END
$$;
REVOKE ALL ON DATABASE datafinder_phase4a_demo FROM PUBLIC;
REVOKE ALL ON SCHEMA public FROM PUBLIC;
GRANT CONNECT ON DATABASE datafinder_phase4a_demo TO datafinder_phase4a_reader;
GRANT USAGE ON SCHEMA public TO datafinder_phase4a_reader;
GRANT SELECT ON datasets, revisions, field_audits, profile_attempts, profile_grants TO datafinder_phase4a_reader;
GRANT SELECT (revision_id, format) ON revision_files TO datafinder_phase4a_reader;
ALTER ROLE datafinder_phase4a_reader IN DATABASE datafinder_phase4a_demo SET default_transaction_read_only = on;
ALTER ROLE datafinder_phase4a_reader IN DATABASE datafinder_phase4a_demo SET statement_timeout = '3s';
ALTER ROLE datafinder_phase4a_reader IN DATABASE datafinder_phase4a_demo SET idle_in_transaction_session_timeout = '5s';
COMMIT;
\else
DO $$ BEGIN RAISE EXCEPTION 'Connect to the disposable datafinder_phase4a_demo database.'; END $$;
\endif
