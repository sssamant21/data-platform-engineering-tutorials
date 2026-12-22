-- PostgreSQL 18 fixed metadata-only capture, invoked after the Chapter 026
-- same-connection psql identity gate. No application relation is accessed.
\set ON_ERROR_STOP on
\set QUIET on
BEGIN READ ONLY;
SET LOCAL search_path=pg_catalog;
SET LOCAL statement_timeout='3s';
SET LOCAL lock_timeout='500ms';
SET LOCAL transaction_timeout='6s';
SET LOCAL TIME ZONE 'UTC';
SET LOCAL stats_fetch_consistency='snapshot';
WITH candidates AS MATERIALIZED (
 SELECT pid, backend_start, usename, application_name, state, xact_start,
        query_start, state_change, wait_event_type, wait_event, query_id::text AS query_id,
        backend_xid::text AS backend_xid, backend_xmin::text AS backend_xmin
 FROM pg_stat_activity
 WHERE datname=current_database() AND backend_type='client backend'
   AND pid<>pg_backend_pid()
 ORDER BY COALESCE(state='active' AND wait_event_type='Lock',false) DESC,
          xact_start NULLS LAST, pid
 LIMIT 51
), selected AS MATERIALIZED (
 SELECT * FROM candidates
 ORDER BY COALESCE(state='active' AND wait_event_type='Lock',false) DESC,
          xact_start NULLS LAST, pid LIMIT 50
), capture_clock AS MATERIALIZED (
 SELECT clock_timestamp() AS observed_at, count(*)::integer AS selected_count
 FROM selected
), lock_targets AS MATERIALIZED (
 SELECT pid FROM selected
 WHERE state='active' AND wait_event_type='Lock'
 ORDER BY query_start NULLS LAST, pid LIMIT 10
), observed AS MATERIALIZED (
 SELECT s.*,
        CASE WHEN s.xact_start<=c.observed_at
             THEN round(extract(epoch FROM (c.observed_at-s.xact_start))*1000,3) END AS transaction_age_ms,
        CASE WHEN s.state='active' AND s.query_start<=c.observed_at
             THEN round(extract(epoch FROM (c.observed_at-s.query_start))*1000,3) END AS active_age_ms,
        CASE WHEN s.state LIKE 'idle%' AND s.state_change<=c.observed_at
             THEN round(extract(epoch FROM (c.observed_at-s.state_change))*1000,3) END AS idle_age_ms,
        CASE WHEN EXISTS (SELECT 1 FROM lock_targets t WHERE t.pid=s.pid)
             THEN pg_blocking_pids(s.pid) END AS all_blockers
 FROM selected s CROSS JOIN capture_clock c
), sessions AS MATERIALIZED (
 SELECT o.pid, o.backend_start, o.usename, o.application_name, o.state,
        o.xact_start, o.query_start, o.state_change, o.wait_event_type, o.wait_event,
        o.query_id, o.backend_xid, o.backend_xmin, o.transaction_age_ms, o.active_age_ms, o.idle_age_ms,
        CASE WHEN o.all_blockers IS NOT NULL
             THEN ARRAY(SELECT DISTINCT b FROM unnest(o.all_blockers) AS u(b) ORDER BY b LIMIT 20)
             END AS blocker_pids,
        CASE WHEN o.all_blockers IS NOT NULL
             THEN (SELECT count(DISTINCT b)::integer FROM unnest(o.all_blockers) AS u(b))
             END AS distinct_blocker_count,
        CASE WHEN o.all_blockers IS NOT NULL
             THEN (SELECT count(DISTINCT b)>20 FROM unnest(o.all_blockers) AS u(b))
             END AS blocker_ids_clipped,
        CASE WHEN o.all_blockers IS NULL AND o.state='active' AND o.wait_event_type='Lock'
             THEN 'SKIPPED_BUDGET'
             WHEN o.all_blockers IS NULL THEN 'NOT_OBSERVED_LOCK_WAIT'
             WHEN cardinality(o.all_blockers)=0 THEN 'LOOKUP_EMPTY_OR_CHANGED'
             ELSE 'LOOKUP_NONEMPTY' END AS blocker_status
 FROM observed o
), db AS MATERIALIZED (
 SELECT datid::bigint AS datid, datname, stats_reset, numbackends,
        xact_commit::text AS xact_commit, xact_rollback::text AS xact_rollback,
        blks_read::text AS blks_read, blks_hit::text AS blks_hit,
        temp_files::text AS temp_files, temp_bytes::text AS temp_bytes, deadlocks::text AS deadlocks
 FROM pg_stat_database WHERE datname=current_database()
)
SELECT jsonb_build_object(
 'schema_version',2,'source_id','chapter004-primary-55432',
 'activity_observed_at',c.observed_at,'sampled_at',clock_timestamp(),
 'statistics_snapshot_at',pg_stat_get_snapshot_timestamp(),
 'server_addr',host(inet_server_addr()),'server_port',inet_server_port(),
 'server_version_num',current_setting('server_version_num')::integer,
 'postmaster_start',pg_postmaster_start_time(),
 'postmaster_epoch',extract(epoch FROM pg_postmaster_start_time())::text,
 'in_recovery',pg_is_in_recovery(),'role',current_user,'session_role',session_user,
 'database',to_jsonb(db),
 'observer_settings',(SELECT jsonb_object_agg(name,jsonb_build_object('setting',setting,'unit',unit))
  FROM pg_settings WHERE name IN ('track_counts','track_activities','track_io_timing',
    'track_wal_io_timing','max_connections','shared_buffers','work_mem')),
 'session_cohort_clipped',(SELECT count(*)>50 FROM candidates),
 'selected_session_count',c.selected_count,
 'blocker_lookup_count',(SELECT count(*)::integer FROM lock_targets),
 'blocker_lookup_budget',10,'blocker_id_budget',20,
 'sessions',COALESCE((SELECT jsonb_agg(to_jsonb(s) ORDER BY s.pid) FROM sessions s),'[]'::jsonb),
 'prepared_transactions_in_database',(SELECT count(*)::integer FROM pg_prepared_xacts WHERE database=current_database())
) FROM db CROSS JOIN capture_clock c;
COMMIT;
