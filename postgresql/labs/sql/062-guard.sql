-- Called by the runner in a private transaction with a verified inventory ID.
\set ON_ERROR_STOP on
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '8s';
SET LOCAL lock_timeout = '2s';
SET LOCAL idle_in_transaction_session_timeout = '15s';
SELECT 1 / CASE WHEN current_database()=:'expected_db'
 AND current_database() IN ('ch062_source','ch062_custom','ch062_directory')
 AND system_identifier::text=:'expected_id'
 AND current_setting('server_version_num')::int / 10000=18 AND NOT pg_is_in_recovery()
 AND current_user='ch062_owner' AND session_user=current_user
 AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
 AND has_database_privilege(current_database(),'CREATE')
 AND (SELECT count(*) FROM pg_roles WHERE rolname IN ('ch062_owner','ch062_reader')
   AND NOT (rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole OR rolreplication))=2
 AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member='ch062_reader'::regrole)
 AND NOT has_database_privilege('ch062_reader',current_database(),'CREATE')
 THEN 1 ELSE 0 END AS guarded FROM pg_control_system() \gset
