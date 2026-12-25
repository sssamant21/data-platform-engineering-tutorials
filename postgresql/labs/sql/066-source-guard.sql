\set ON_ERROR_STOP on
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '8s';
SET LOCAL idle_in_transaction_session_timeout = '15s';
SET LOCAL synchronous_commit = on;
SELECT 1 / CASE WHEN current_database()='ch066_lab' AND session_user='ch066_operator'
 AND current_user=session_user AND system_identifier::text=:'expected_id'
 AND :'run_id' ~ '^[A-Za-z0-9_-]{1,48}$'
 AND current_setting('server_version_num')::int / 10000=18 AND NOT pg_is_in_recovery()
 AND current_setting('archive_mode')='on' AND current_setting('wal_level') IN ('replica','logical')
 AND current_setting('archive_command') NOT IN ('','(disabled)') AND current_setting('archive_library')=''
 AND current_setting('full_page_writes')='on'
 AND EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND NOT
              (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
 AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
 AND NOT EXISTS (SELECT FROM pg_tablespace WHERE spcname NOT IN ('pg_default','pg_global'))
 THEN 1 ELSE 0 END AS guarded FROM pg_control_system() \gset
