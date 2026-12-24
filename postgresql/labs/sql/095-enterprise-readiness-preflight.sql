-- Run with psql -X -w -v ON_ERROR_STOP=1 -f in a fresh connection per endpoint.
-- Keep identifiers private. No statement text, passwords or command strings.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL statement_timeout = '15s';
SET LOCAL lock_timeout = '2s';
SELECT inet_server_addr(),inet_server_port(),pg_postmaster_start_time(),current_user;
-- Chapter 095 read-only PostgreSQL 18 ORR preflight.
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS sampled_at;
SELECT name,setting,unit,context,pending_restart
FROM pg_settings WHERE name IN
 ('max_connections','shared_buffers','work_mem','maintenance_work_mem',
  'autovacuum','archive_mode','wal_level','max_wal_senders',
  'max_replication_slots','max_slot_wal_keep_size','ssl')
ORDER BY name;
SELECT datname,numbackends,xact_commit,xact_rollback,deadlocks,temp_bytes,
 blks_read,blks_hit,stats_reset FROM pg_stat_database
WHERE datname=current_database();
SELECT state,wait_event_type,wait_event,count(*) AS sessions
FROM pg_stat_activity WHERE datname=current_database()
 AND backend_type='client backend' AND pid <> pg_backend_pid()
GROUP BY state,wait_event_type,wait_event ORDER BY sessions DESC;
-- Age of connection and transaction are different. List oldest transactions first.
SELECT pid,state,clock_timestamp()-backend_start AS session_age,
 clock_timestamp()-xact_start AS transaction_age,
 CASE WHEN state='active' THEN clock_timestamp()-query_start END AS active_query_age,
 wait_event_type,wait_event
FROM pg_stat_activity
WHERE datname=current_database() AND backend_type='client backend'
 AND pid <> pg_backend_pid()
ORDER BY xact_start NULLS LAST,backend_start LIMIT 20;
-- TCP client sessions only. Missing SSL rows remain unknown.
SELECT t.ssl AS tls_used,t.version AS tls_version,count(*) AS sessions
FROM pg_stat_activity a LEFT JOIN pg_stat_ssl t ON t.pid=a.pid
WHERE a.datname=current_database() AND a.backend_type='client backend'
 AND a.pid <> pg_backend_pid() AND a.client_addr IS NOT NULL
GROUP BY t.ssl,t.version;
SELECT schemaname,relname,n_live_tup,n_dead_tup,last_autovacuum,
 last_autoanalyze,pg_total_relation_size(relid) AS total_bytes
FROM pg_stat_user_tables ORDER BY total_bytes DESC LIMIT 25;
SELECT application_name,state,sync_state,sent_lsn,flush_lsn,replay_lsn
FROM pg_stat_replication;
SELECT status,received_tli,flushed_lsn,last_msg_receipt_time,latest_end_lsn,latest_end_time
FROM pg_stat_wal_receiver;
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size
FROM pg_replication_slots;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
SELECT clock_timestamp() AS wal_sample_utc,wal_bytes,stats_reset FROM pg_stat_wal;
SELECT datname,age(datfrozenxid) AS xid_age
FROM pg_database ORDER BY xid_age DESC;
COMMIT;
