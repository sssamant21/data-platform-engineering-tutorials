\set ON_ERROR_STOP on
BEGIN;
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '5s';
SET LOCAL idle_in_transaction_session_timeout = '20s';
SELECT 1 / CASE WHEN system_identifier::text=:'expected_system_id'
 AND current_database()='ch060_lab' AND current_user='ch060_owner' AND session_user=current_user
 AND current_setting('server_version_num')::int / 10000=18 AND NOT pg_is_in_recovery()
 AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
 AND to_regnamespace('ch060') IS NULL
 AND (SELECT count(*) FROM pg_roles WHERE rolname IN ('ch060_owner','ch060_app')
      AND rolcanlogin AND NOT (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))=2
 AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member='ch060_app'::regrole)
 AND NOT has_database_privilege('ch060_app',current_database(),'CREATE')
 THEN 1 ELSE 0 END AS guarded FROM pg_control_system() \gset
CREATE SCHEMA ch060;
REVOKE ALL ON SCHEMA ch060 FROM PUBLIC;
CREATE TABLE ch060.requests (
 run_id text NOT NULL CHECK (run_id ~ '^[A-Za-z0-9_-]{1,64}$'),
 request_id text NOT NULL CHECK (request_id ~ '^[A-Za-z0-9_-]{1,64}$'),
 payload text NOT NULL CHECK (payload ~ '^[A-Za-z0-9_-]{1,64}$'),
 inserted_at timestamptz NOT NULL DEFAULT clock_timestamp(),
 PRIMARY KEY (run_id,request_id)
);
REVOKE ALL ON ch060.requests FROM PUBLIC;
GRANT USAGE ON SCHEMA ch060 TO ch060_app;
GRANT SELECT ON ch060.requests TO ch060_app;
GRANT INSERT(run_id,request_id,payload) ON ch060.requests TO ch060_app;
DO $check$
BEGIN
 IF has_schema_privilege('ch060_app','ch060','CREATE')
 OR has_table_privilege('ch060_app','ch060.requests','DELETE,TRUNCATE,TRIGGER,MAINTAIN')
 OR has_any_column_privilege('ch060_app','ch060.requests','UPDATE,REFERENCES')
 OR has_schema_privilege('ch060_app','ch060','USAGE WITH GRANT OPTION')
 OR has_any_column_privilege('ch060_app','ch060.requests',
                             'SELECT WITH GRANT OPTION,INSERT WITH GRANT OPTION')
 OR has_column_privilege('ch060_app','ch060.requests','inserted_at','INSERT') THEN
   RAISE EXCEPTION 'Unexpected application privileges';
 END IF;
END
$check$;
COMMIT;
