-- Run with psql -X -w -v ON_ERROR_STOP=1 -f on a direct connection.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '2s';
SET LOCAL TIME ZONE 'UTC';
SELECT current_user, inet_server_addr(), inet_server_port(), pg_conf_load_time();
-- Chapter 085 read-only production change baseline; run per database/node.
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS inspected_at;
SELECT extname,extversion FROM pg_extension ORDER BY extname;
SELECT name,setting,unit,source,context,pending_restart
FROM pg_settings WHERE name IN
 ('log_min_duration_statement','shared_buffers','max_connections',
 'work_mem','shared_preload_libraries','wal_level','ssl')
ORDER BY name;
-- Privileged file inspection is separate. Never export unrestricted file settings.
SELECT name FROM pg_settings WHERE pending_restart ORDER BY name;
SELECT pid, pg_blocking_pids(pid) AS blocking_pids, wait_event
FROM pg_stat_activity WHERE wait_event_type = 'Lock' AND datname = current_database();
SELECT datname,age(datfrozenxid) AS xid_age
FROM pg_database ORDER BY xid_age DESC;
SELECT schemaname,relname,n_live_tup,n_dead_tup,last_autovacuum,last_autoanalyze
FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 20;
SELECT application_name,state,sync_state,sent_lsn,replay_lsn
FROM pg_stat_replication;
SELECT slot_name,slot_type,active,restart_lsn FROM pg_replication_slots;
SELECT archived_count,last_archived_time,failed_count,last_failed_time
FROM pg_stat_archiver;
SELECT pid,usename,state,wait_event_type,wait_event,
 now()-xact_start AS transaction_age
FROM pg_stat_activity WHERE xact_start IS NOT NULL ORDER BY xact_start LIMIT 20;
COMMIT;
