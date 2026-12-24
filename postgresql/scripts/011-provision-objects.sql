-- PG18; run through 011-role-session.sh db-admin AFTER valid provision receipt.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
SELECT 1 / CASE WHEN session_user='lab_admin' AND current_user='lab_admin'
  AND current_database()='c011_db' AND NOT pg_is_in_recovery()
  AND NOT EXISTS (SELECT FROM pg_catalog.pg_namespace WHERE nspname='c011_data')
  THEN 1 ELSE 0 END AS schema_guard \gset
REVOKE ALL ON SCHEMA public FROM PUBLIC;
SET LOCAL ROLE c011_owner;
CREATE SCHEMA c011_data AUTHORIZATION c011_owner;
REVOKE ALL ON SCHEMA c011_data FROM PUBLIC;
GRANT USAGE ON SCHEMA c011_data TO c011_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE c011_owner IN SCHEMA c011_data
  GRANT SELECT ON TABLES TO c011_reader;
ALTER DEFAULT PRIVILEGES FOR ROLE c011_owner IN SCHEMA c011_data
  GRANT INSERT, UPDATE ON TABLES TO c011_writer;
ALTER DEFAULT PRIVILEGES FOR ROLE c011_owner IN SCHEMA c011_data
  GRANT USAGE ON SEQUENCES TO c011_writer;
CREATE TABLE c011_data.jobs(id bigserial PRIMARY KEY,payload text NOT NULL);
INSERT INTO c011_data.jobs(payload) VALUES ('owner-fixture');
COMMIT;
SELECT session_user,current_user;
