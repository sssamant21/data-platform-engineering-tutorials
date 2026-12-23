-- Use psql -X -q --csv in the intended direct application session.
\set ON_ERROR_STOP on
SELECT host(inet_server_addr()) || ':' || inet_server_port() AS node,
 current_database() AS database,session_user AS login,name,setting,unit,source,
 pending_restart
FROM pg_catalog.pg_settings
WHERE name IN ('work_mem','statement_timeout','shared_buffers')
 AND current_user=session_user AND current_setting('server_version_num')::int / 10000=18
ORDER BY name;
