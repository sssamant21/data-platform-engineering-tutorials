\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SELECT 1 / CASE WHEN system_identifier::text=:'expected_system_id'
 AND current_database()='ch060_lab' AND current_user='ch060_owner' AND session_user=current_user
 AND current_setting('server_version_num')::int / 10000=18 AND NOT pg_is_in_recovery()
 AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
 AND :'run_id' ~ '^[A-Za-z0-9_-]{1,64}$'
 THEN 1 ELSE 0 END AS guarded FROM pg_control_system() \gset
COPY (SELECT run_id,request_id,payload FROM ch060.requests
 WHERE run_id=:'run_id' ORDER BY request_id) TO STDOUT WITH (FORMAT csv,HEADER true);
ROLLBACK;
