-- Internal fixed PostgreSQL 18 snapshot, dispatched only by 029-resource-lab.py.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout='3s';
SET LOCAL lock_timeout='500ms';
SET LOCAL stats_fetch_consistency='snapshot';
SET LOCAL timezone='UTC';
-- Force the cumulative snapshot before reading its timestamp.
SELECT xact_commit AS snapshot_probe
FROM pg_stat_database WHERE datname=current_database() \gset
WITH sampled AS MATERIALIZED (
 SELECT pid,backend_start,leader_pid,backend_type,application_name,state,wait_event_type,wait_event,
        CASE WHEN state='active' THEN extract(epoch FROM clock_timestamp()-query_start) END AS active_query_age_seconds,
        extract(epoch FROM clock_timestamp()-xact_start) AS xact_age_seconds,
        extract(epoch FROM clock_timestamp()-state_change) AS state_age_seconds
 FROM pg_stat_activity
 WHERE datname=current_database() AND pid<>pg_backend_pid()
 ORDER BY (left(application_name,length(:'tag')+1)=:'tag'||'-') DESC,pid
 LIMIT 51
), bounded AS MATERIALIZED (
 SELECT * FROM sampled ORDER BY (left(application_name,length(:'tag')+1)=:'tag'||'-') DESC,pid LIMIT 50
), waiters AS MATERIALIZED (
 SELECT pid,backend_start FROM pg_stat_activity
 WHERE datname=current_database() AND application_name=:'tag'||'-waiter'
   AND usename='lab_app' AND wait_event_type='Lock' AND wait_event='relation' LIMIT 2
), holders AS MATERIALIZED (
 SELECT pid,backend_start FROM pg_stat_activity
 WHERE datname=current_database() AND application_name=:'tag'||'-holder'
   AND usename='lab_admin' LIMIT 2
)
SELECT jsonb_build_object(
 'schema_version',2,'captured_at',clock_timestamp(),
 'stats_snapshot_at',pg_stat_get_snapshot_timestamp(),
 'server_version_num',current_setting('server_version_num')::integer,
 'postmaster_start',pg_postmaster_start_time(),
 'postmaster_epoch',extract(epoch FROM pg_postmaster_start_time())::text,
 'database_oid',(SELECT oid::bigint FROM pg_database WHERE datname=current_database()),
 'observer_pid',pg_backend_pid(),
 'observer_settings',jsonb_build_object(
    'track_io_timing',current_setting('track_io_timing'),
    'track_wal_io_timing',current_setting('track_wal_io_timing'),
    'work_mem',current_setting('work_mem'),'hash_mem_multiplier',current_setting('hash_mem_multiplier'),
    'shared_buffers',current_setting('shared_buffers')),
 'activity_capped',(SELECT count(*)>50 FROM sampled),
 'activity',coalesce((SELECT jsonb_agg(to_jsonb(b) ORDER BY b.pid) FROM bounded b),'[]'::jsonb),
 'lock_edges',coalesce((SELECT jsonb_agg(jsonb_build_object(
     'waiter_pid',w.pid,'waiter_start',w.backend_start,'holder_pid',h.pid,'holder_start',h.backend_start))
   FROM waiters w CROSS JOIN holders h
   WHERE h.pid=ANY(pg_blocking_pids(w.pid))
   AND EXISTS(SELECT 1 FROM pg_locks l WHERE l.pid=w.pid AND l.locktype='relation'
        AND l.database=(SELECT oid FROM pg_database WHERE datname=current_database())
        AND l.relation=:'relation_oid'::oid AND l.mode='AccessShareLock' AND NOT l.granted)
   AND EXISTS(SELECT 1 FROM pg_locks l WHERE l.pid=h.pid AND l.locktype='relation'
        AND l.database=(SELECT oid FROM pg_database WHERE datname=current_database())
        AND l.relation=:'relation_oid'::oid AND l.mode='AccessExclusiveLock' AND l.granted)), '[]'::jsonb),
 'database_stats',(SELECT jsonb_build_object(
   'stats_reset',stats_reset,'blks_read',blks_read,'blks_hit',blks_hit,
   'temp_files',temp_files,'temp_bytes',temp_bytes,'blk_read_time',blk_read_time,
   'blk_write_time',blk_write_time,'deadlocks',deadlocks)
   FROM pg_stat_database WHERE datname=current_database()),
 'io',coalesce((SELECT jsonb_agg(to_jsonb(i) ORDER BY backend_type,object,context) FROM pg_stat_io i),'[]'::jsonb),
 'checkpointer',(SELECT to_jsonb(c) FROM pg_stat_checkpointer c),
 'wal',(SELECT to_jsonb(w) FROM pg_stat_wal w)
);
COMMIT;
