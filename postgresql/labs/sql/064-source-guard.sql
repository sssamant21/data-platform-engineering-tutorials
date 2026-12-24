-- Include inside a fresh transaction on the reserved primary only.
\set ON_ERROR_STOP on
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '2s';
SET LOCAL synchronous_commit = on;
SELECT 1 / CASE WHEN system_identifier::text=:'expected_id'
 AND current_database()='ch064_lab' AND session_user='ch064_operator' AND current_user=session_user
 AND NOT pg_is_in_recovery() AND current_setting('server_version_num')::int / 10000=18
 AND current_setting('archive_mode')='on' AND current_setting('wal_level') IN ('replica','logical')
 AND current_setting('full_page_writes')='on'
 AND current_setting('archive_command') NOT IN ('','(disabled)')
 AND current_setting('archive_library')=''
 AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
 AND NOT EXISTS (SELECT FROM pg_tablespace WHERE spcname NOT IN ('pg_default','pg_global'))
 AND :'run_id' ~ '^[A-Za-z0-9_-]{1,48}$'
 THEN 1 ELSE 0 END AS guarded FROM pg_control_system() \gset
