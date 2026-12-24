-- Use psql -X -w -v ON_ERROR_STOP=1 -f in a fresh connection per sample.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '15s';
SELECT inet_server_addr(),inet_server_port(),pg_postmaster_start_time();
-- Chapter 089 read-only PostgreSQL capacity and FinOps preflight.
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 pg_is_in_recovery() AS is_standby,clock_timestamp() AS sampled_at;
SELECT datname,pg_database_size(oid) AS database_bytes
FROM pg_database WHERE datallowconn AND (has_database_privilege(oid, 'CONNECT') OR pg_has_role(current_user, 'pg_read_all_stats', 'USAGE')) ORDER BY database_bytes DESC;
SELECT datname,numbackends,xact_commit,xact_rollback,blks_read,blks_hit,
 temp_bytes,deadlocks,stats_reset FROM pg_stat_database ORDER BY datname;
SELECT schemaname,relname,pg_total_relation_size(relid) AS total_bytes,
 pg_indexes_size(relid) AS index_bytes,n_live_tup,n_dead_tup
FROM pg_stat_user_tables ORDER BY total_bytes DESC LIMIT 25;
SELECT datname,state,count(*) AS client_sessions FROM pg_stat_activity
WHERE backend_type='client backend' AND pid <> pg_backend_pid()
GROUP BY datname,state ORDER BY datname,state;
SELECT clock_timestamp() AS wal_sample_utc,wal_bytes,wal_records,stats_reset FROM pg_stat_wal;
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size
FROM pg_replication_slots;
SELECT application_name,state,sync_state,sent_lsn,replay_lsn
FROM pg_stat_replication;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
COMMIT;
