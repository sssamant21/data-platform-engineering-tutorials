-- Included within the disposable transaction only.
\set ON_ERROR_STOP on
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '8s';
SET LOCAL lock_timeout = '1s';
SET LOCAL idle_in_transaction_session_timeout = '25s';
SELECT 1 / CASE WHEN current_database()='ch058_lab' AND session_user='ch058_app'
 AND current_user=session_user AND NOT pg_is_in_recovery()
 AND current_setting('server_version_num')::int / 10000=18
 AND EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND NOT
 (rolsuper OR rolbypassrls OR rolreplication OR rolcreaterole OR rolcreatedb))
 AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
 THEN 1 ELSE 0 END AS expected_target \gset
SELECT clock_timestamp(),pid,backend_start,session_user,current_database()
 FROM pg_stat_activity WHERE pid=pg_backend_pid();
