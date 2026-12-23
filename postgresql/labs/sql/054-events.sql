\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL idle_in_transaction_session_timeout = '20s';
SELECT 1 / CASE WHEN current_database()='ops_lab' AND session_user='lab_admin'
 AND current_user=session_user AND NOT pg_is_in_recovery()
 AND current_setting('server_version_num')::int / 10000=18
 AND host(inet_server_addr())='127.0.0.1' AND inet_server_port()=55432
 AND host(inet_client_addr())='127.0.0.1'
 AND :'root' ~ '^/tmp/postgresql-dbre-lab[.][A-Za-z0-9]+$'
 AND current_setting('data_directory')=:'root'||'/primary'
 AND current_setting('hba_file')=:'root'||'/primary/pg_hba.conf'
 AND extract(epoch FROM pg_postmaster_start_time())::text=:'started'
 AND to_regnamespace('ch054') IS NULL
 AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname='ch054_auditor')
 THEN 1 ELSE 0 END AS source_guard \gset
\ir 054-inspect.sql
-- Preserve broader statement logging if already enabled.
SELECT current_setting('log_statement')='none' AS enable_ddl \gset
\if :enable_ddl
SET LOCAL log_statement = 'ddl';
\endif
CREATE ROLE ch054_auditor NOLOGIN;
CREATE SCHEMA ch054;
CREATE TABLE ch054.audit_fixture(id integer PRIMARY KEY);
ALTER TABLE ch054.audit_fixture ADD COLUMN created_at timestamptz DEFAULT now();
GRANT USAGE ON SCHEMA ch054 TO ch054_auditor;
GRANT SELECT ON ch054.audit_fixture TO ch054_auditor;
SELECT 'grant-ok' WHERE has_table_privilege('ch054_auditor','ch054.audit_fixture','SELECT');
REVOKE SELECT ON ch054.audit_fixture FROM ch054_auditor;
SELECT 'revoke-ok' WHERE NOT has_table_privilege('ch054_auditor','ch054.audit_fixture','SELECT');
ROLLBACK;
SELECT 'rollback-ok' WHERE to_regnamespace('ch054') IS NULL
 AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname='ch054_auditor');
