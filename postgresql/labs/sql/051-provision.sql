\set ON_ERROR_STOP on
-- One dedicated psql connection. Disconnect on error also aborts the transaction.
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '15s';
SET LOCAL idle_in_transaction_session_timeout = '30s';
SELECT 1 / CASE WHEN current_setting('server_version_num')::int / 10000=18
 AND current_database()='ops_lab' AND session_user='lab_admin' AND current_user=session_user
 AND NOT pg_is_in_recovery() AND host(inet_server_addr())='127.0.0.1' AND inet_server_port()=55432
 AND :'root' ~ '^/tmp/postgresql-dbre-lab[.][A-Za-z0-9]+$'
 AND current_setting('data_directory')=:'root'||'/primary'
 AND extract(epoch FROM pg_postmaster_start_time())::text=:'started'
 AND to_regnamespace('ch051') IS NULL
 AND NOT EXISTS (SELECT FROM pg_roles WHERE left(rolname,6)='ch051_')
 THEN 1 ELSE 0 END AS source_guard \gset

CREATE ROLE ch051_owner NOLOGIN;
CREATE ROLE ch051_reader_group NOLOGIN;
CREATE ROLE ch051_writer_group NOLOGIN;
CREATE ROLE ch051_reader LOGIN NOINHERIT;
CREATE ROLE ch051_writer LOGIN NOINHERIT;
GRANT ch051_reader_group TO ch051_reader WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
GRANT ch051_writer_group TO ch051_writer WITH INHERIT TRUE, SET FALSE, ADMIN FALSE;
CREATE SCHEMA ch051 AUTHORIZATION ch051_owner;
SET LOCAL ROLE ch051_owner;
REVOKE ALL ON SCHEMA ch051 FROM PUBLIC;
GRANT USAGE ON SCHEMA ch051 TO ch051_reader_group,ch051_writer_group;
CREATE TABLE ch051.events(id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY, payload text NOT NULL);
INSERT INTO ch051.events(payload) VALUES ('seed');
GRANT SELECT ON ch051.events TO ch051_reader_group;
GRANT SELECT,INSERT,UPDATE,DELETE ON ch051.events TO ch051_writer_group;

ALTER DEFAULT PRIVILEGES IN SCHEMA ch051 GRANT SELECT ON TABLES TO ch051_reader_group;
ALTER DEFAULT PRIVILEGES IN SCHEMA ch051 GRANT SELECT,INSERT,UPDATE,DELETE ON TABLES TO ch051_writer_group;
CREATE TABLE ch051.after_default_grants(id bigint PRIMARY KEY,payload text NOT NULL);
INSERT INTO ch051.after_default_grants VALUES (1,'seed');
RESET ROLE;
\ir 051-verify.sql
ROLLBACK;
SELECT 'rollback-ok' WHERE to_regnamespace('ch051') IS NULL
 AND NOT EXISTS (SELECT FROM pg_roles WHERE left(rolname,6)='ch051_');
