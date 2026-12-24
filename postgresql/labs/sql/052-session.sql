\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '5s';
SELECT json_build_object(
 'major',current_setting('server_version_num')::int / 10000,
 'database',current_database(),'login',session_user,'effective',current_user,
 'auth',split_part(system_user,':',1),
 'address',host(inet_server_addr()),'port',inet_server_port(),
 'tls',ssl,'protocol',version,'cipher',cipher,'bits',bits,
 'read_only',current_setting('transaction_read_only')::boolean)
FROM pg_stat_ssl WHERE pid=pg_backend_pid();
COMMIT;
