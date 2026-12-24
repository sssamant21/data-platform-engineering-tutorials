-- Internal metadata-only bounded lock observation; no fixture access/lock by name.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout='3s';
SET LOCAL lock_timeout='500ms';
SET LOCAL timezone='UTC';
WITH waiters AS MATERIALIZED (
 SELECT pid,backend_start,application_name FROM pg_stat_activity
 WHERE datname=current_database() AND usename='lab_app'
 AND left(application_name,length(:'tag'||'-probe-incident-'))=:'tag'||'-probe-incident-'
 AND state='active' AND wait_event_type='Lock' AND wait_event='relation'
 ORDER BY pid LIMIT 2
), holders AS MATERIALIZED (
 SELECT pid,backend_start FROM pg_stat_activity
 WHERE datname=current_database() AND usename='lab_admin'
 AND application_name=:'tag'||'-holder' ORDER BY pid LIMIT 2
)
SELECT coalesce(jsonb_agg(jsonb_build_object(
 'observed_at',clock_timestamp(),'relation_oid',:'relation_oid'::bigint,
 'waiter_pid',w.pid,'waiter_start',w.backend_start,'waiter_application',w.application_name,
 'holder_pid',h.pid,'holder_start',h.backend_start)),'[]'::jsonb)
FROM waiters w CROSS JOIN holders h
WHERE h.pid=ANY(pg_blocking_pids(w.pid))
AND EXISTS(SELECT 1 FROM pg_locks l WHERE l.pid=w.pid AND l.locktype='relation'
 AND l.database=(SELECT oid FROM pg_database WHERE datname=current_database())
 AND l.relation=:'relation_oid'::oid AND l.mode='AccessShareLock' AND NOT l.granted)
AND EXISTS(SELECT 1 FROM pg_locks l WHERE l.pid=h.pid AND l.locktype='relation'
 AND l.database=(SELECT oid FROM pg_database WHERE datname=current_database())
 AND l.relation=:'relation_oid'::oid AND l.mode='AccessExclusiveLock' AND l.granted);
COMMIT;
