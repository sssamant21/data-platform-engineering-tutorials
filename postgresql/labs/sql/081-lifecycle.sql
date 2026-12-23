-- Run in a new direct psql session on the dedicated lab writer only.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL lock_timeout = '3s';
SET LOCAL statement_timeout = '30s';
SELECT coalesce(current_database()='ch081_lab'
 AND current_setting('server_version_num')::int / 10000 = 18
 AND NOT pg_is_in_recovery() AND session_user=current_user
 AND system_identifier=:'cluster_id'::bigint
 AND inet_server_addr()=:'server_ip'::inet AND inet_server_port()=:'port'::int
 AND :'confirm'='isolated081' AND :'action' IN ('install','update')
 AND EXISTS (SELECT FROM pg_available_extension_versions
             WHERE name='pg_trgm' AND version=:'expected_version'),false) AS ready,
 :'action'='install' AS installing
FROM pg_control_system() \gset
\if :ready
\if :installing
CREATE SCHEMA ext081;
CREATE SCHEMA app081;
REVOKE CREATE ON SCHEMA ext081,app081 FROM PUBLIC;
CREATE EXTENSION pg_trgm WITH SCHEMA ext081 VERSION :'expected_version';
CREATE TABLE app081.documents (id integer PRIMARY KEY,body text NOT NULL);
INSERT INTO app081.documents VALUES (1,'postgres'),(2,'xyz');
CREATE INDEX documents_trgm ON app081.documents USING gin(body ext081.gin_trgm_ops);
\else
SELECT EXISTS (
 SELECT FROM pg_extension e
 JOIN pg_extension_update_paths('pg_trgm') u ON u.source=e.extversion
 WHERE e.extname='pg_trgm' AND e.extnamespace='ext081'::regnamespace
 AND e.extowner=current_user::regrole AND e.extversion=:'source_version'
 AND u.target=:'expected_version' AND u.source<>u.target
 AND u.path IS NOT NULL AND u.path=:'approved_path') AS path_ok \gset
\if :path_ok
ALTER EXTENSION pg_trgm UPDATE TO :'expected_version';
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'No approved path from the installed version'; END $$;
\endif
\endif
\ir 081-verify.sql
COMMIT;
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'Lab identity, version or availability check failed'; END $$;
\endif
