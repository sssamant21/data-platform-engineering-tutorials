\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '5s';
SELECT clock_timestamp() AS sampled_at, pg_backend_pid() AS observer_pid,
 current_database(),current_user,inet_server_addr(),inet_server_port(),pg_is_in_recovery(),
 current_setting('server_version') AS version,
 current_setting('max_connections')::int AS max_connections,
 current_setting('superuser_reserved_connections')::int AS superuser_reserved_connections,
 current_setting('reserved_connections')::int AS reserved_connections;
SELECT backend_type,count(*) AS processes FROM pg_stat_activity GROUP BY 1 ORDER BY 1;
SELECT datname,usename,application_name,state,count(*) AS client_backends
FROM pg_stat_activity WHERE backend_type='client backend'
GROUP BY 1,2,3,4 ORDER BY client_backends DESC,1,2,3,4;
SELECT pid,datname,usename,application_name,state,wait_event_type,wait_event,
 clock_timestamp()-xact_start AS transaction_age
FROM pg_stat_activity WHERE backend_type='client backend'
 AND pid<>pg_backend_pid() AND xact_start IS NOT NULL
ORDER BY xact_start LIMIT 20;
ROLLBACK;
