-- Run with psql -X -w -v ON_ERROR_STOP=1 -f against a known endpoint.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '15s';
SET LOCAL lock_timeout = '2s';
SET LOCAL TIME ZONE 'UTC';
SELECT inet_server_addr(), inet_server_port(), pg_postmaster_start_time();
-- Chapter 086 read-only PostgreSQL 18 capacity inspection.
-- Sample twice with UTC timestamps; handle statistics resets and role changes.
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS sample_time;
SELECT datname,pg_database_size(oid) AS database_bytes
FROM pg_database WHERE datallowconn AND (has_database_privilege(oid, 'CONNECT') OR pg_has_role(current_user, 'pg_read_all_stats', 'USAGE')) ORDER BY database_bytes DESC;
SELECT datname,numbackends,xact_commit,xact_rollback,blks_read,blks_hit,
 temp_files,temp_bytes,deadlocks,stats_reset
FROM pg_stat_database ORDER BY datname;
SELECT schemaname,relname,pg_total_relation_size(relid) AS total_bytes,
 pg_table_size(relid) AS table_including_toast_bytes,pg_indexes_size(relid) AS index_bytes,n_live_tup,n_dead_tup
FROM pg_stat_user_tables ORDER BY total_bytes DESC LIMIT 25;
SELECT name,setting,unit FROM pg_settings WHERE name IN
 ('shared_buffers','work_mem','maintenance_work_mem','max_connections',
  'autovacuum_max_workers','wal_keep_size','max_slot_wal_keep_size')
ORDER BY name;
SELECT datname,state,count(*) AS client_connections FROM pg_stat_activity
WHERE backend_type = 'client backend' GROUP BY datname,state ORDER BY datname,state;
SELECT clock_timestamp() AS wal_sample_utc, pg_is_in_recovery() AS standby,
 CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_lsn() END AS primary_lsn,
 pg_last_wal_receive_lsn() AS receive_lsn, pg_last_wal_replay_lsn() AS replay_lsn,
 wal_records,wal_fpi,wal_bytes,stats_reset FROM pg_stat_wal;
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size,
 CASE WHEN NOT pg_is_in_recovery() AND restart_lsn IS NOT NULL
 THEN pg_wal_lsn_diff(pg_current_wal_lsn(), restart_lsn) END AS restart_distance_bytes
FROM pg_replication_slots;
SELECT application_name,state,sync_state,sent_lsn,replay_lsn
FROM pg_stat_replication;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
COMMIT;
