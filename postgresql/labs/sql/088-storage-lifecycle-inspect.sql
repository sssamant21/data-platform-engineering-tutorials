-- Run once per endpoint and database with psql -X -w -v ON_ERROR_STOP=1 -f.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '15s';
SET LOCAL lock_timeout = '2s';
SET LOCAL TIME ZONE 'UTC';
SELECT inet_server_addr(), inet_server_port(), pg_postmaster_start_time(), pg_is_in_recovery();
-- Chapter 088 read-only storage and lifecycle inspection.
SELECT current_database() AS database_name,current_setting('server_version') AS version,
 clock_timestamp() AS inspected_at;
SELECT datname,pg_database_size(oid) AS database_bytes
FROM pg_database WHERE datallowconn AND (has_database_privilege(oid, 'CONNECT') OR pg_has_role(current_user, 'pg_read_all_stats', 'USAGE')) ORDER BY database_bytes DESC;
SELECT st.schemaname,st.relname,st.relid,pg_table_size(relid) AS table_bytes_including_toast,
 pg_indexes_size(relid) AS index_bytes,
 pg_total_relation_size(relid) AS total_bytes,
 CASE WHEN c.reltoastrelid = 0 THEN 0 ELSE pg_total_relation_size(c.reltoastrelid) END AS toast_subset_bytes,
 age(c.relfrozenxid) AS xid_age, n_live_tup,n_dead_tup,last_vacuum,last_autovacuum,last_analyze,last_autoanalyze
FROM pg_stat_user_tables st JOIN pg_class c ON c.oid = st.relid
WHERE c.relkind IN ('r','m') ORDER BY total_bytes DESC LIMIT 25;
SELECT schemaname,relname AS table_name,indexrelname,indexrelid,
 pg_total_relation_size(indexrelid) AS index_bytes
FROM pg_stat_user_indexes ORDER BY index_bytes DESC LIMIT 25;
SELECT datname,temp_files,temp_bytes,stats_reset
FROM pg_stat_database WHERE datname=current_database();
SELECT pid,state,backend_xmin,clock_timestamp()-xact_start AS transaction_age
FROM pg_stat_activity WHERE datname=current_database() AND pid <> pg_backend_pid()
 AND (xact_start IS NOT NULL OR backend_xmin IS NOT NULL)
ORDER BY xact_start LIMIT 20;
SELECT i.inhparent::regclass AS parent,i.inhrelid::regclass AS child,
 pg_get_expr(c.relpartbound,c.oid) AS bounds,i.inhdetachpending
FROM pg_inherits i JOIN pg_class c ON c.oid=i.inhrelid
WHERE c.relispartition AND c.relkind IN ('r','p','f')
ORDER BY i.inhparent,i.inhrelid;
SELECT datname,age(datfrozenxid) AS xid_age FROM pg_database ORDER BY xid_age DESC;
SELECT pid,relid::regclass AS relation,phase,heap_blks_total,heap_blks_scanned
FROM pg_stat_progress_vacuum WHERE datname=current_database();
SELECT clock_timestamp() AS wal_sample_utc,wal_records,wal_bytes,stats_reset FROM pg_stat_wal;
SELECT slot_name,slot_type,active,restart_lsn,wal_status,safe_wal_size
FROM pg_replication_slots;
SELECT archived_count,last_archived_time,failed_count,last_failed_time,stats_reset
FROM pg_stat_archiver;
COMMIT;
