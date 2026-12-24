-- Execute through 020-incident-lab.py observe; metadata only, no application data.
\set ON_ERROR_STOP on
\pset pager off
BEGIN READ ONLY;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
SET LOCAL TIME ZONE 'UTC';
WITH actors AS MATERIALIZED (
  SELECT pid,backend_start,datname,usename,application_name,state,xact_start,
         query_start,state_change,wait_event_type,wait_event,backend_xid,backend_xmin
  FROM pg_stat_activity
  WHERE datname=current_database() AND backend_type='client backend' AND usename='lab_app'
    AND application_name IN (:'lab_token'||'-a',:'lab_token'||'-b',:'lab_token'||'-c')
  ORDER BY pid LIMIT 20
), graph AS MATERIALIZED (
  SELECT a.*,ARRAY(SELECT DISTINCT p FROM unnest(pg_blocking_pids(a.pid)) AS u(p)
                   ORDER BY p) AS direct_blockers
  FROM actors a
)
SELECT clock_timestamp() AS sampled_at,g.*,
       clock_timestamp()-g.xact_start AS transaction_age,
       (SELECT count(*) FROM actors x WHERE x.application_name=g.application_name) AS matching_labels
FROM graph g ORDER BY pid;
WITH actors AS MATERIALIZED (
  SELECT pid FROM pg_stat_activity
  WHERE datname=current_database() AND backend_type='client backend' AND usename='lab_app'
    AND application_name IN (:'lab_token'||'-a',:'lab_token'||'-b',:'lab_token'||'-c')
  ORDER BY pid LIMIT 20
), edges AS MATERIALIZED (
  SELECT DISTINCT a.pid AS waiter_pid,b.blocker_pid
  FROM actors a CROSS JOIN LATERAL unnest(pg_blocking_pids(a.pid)) AS b(blocker_pid)
)
SELECT e.*,s.backend_start AS blocker_start,s.datname AS blocker_database,
       s.usename AS blocker_role,s.application_name AS blocker_application,
       s.backend_type AS blocker_type,s.state AS blocker_state,
       CASE WHEN e.blocker_pid=0 THEN 'prepared transaction: investigate coordinator'
            WHEN e.waiter_pid=e.blocker_pid THEN 'parallel self-edge or cycle: investigate'
            WHEN a.pid IS NULL THEN 'outside actor set: investigate separately'
            ELSE 'lab actor: review owner and impact' END AS review_boundary
FROM edges e LEFT JOIN pg_stat_activity s ON s.pid=e.blocker_pid
LEFT JOIN actors a ON a.pid=e.blocker_pid ORDER BY waiter_pid,blocker_pid;
SELECT l.pid,l.mode,l.granted,l.waitstart,l.transactionid,l.relation AS relation_oid
FROM pg_locks l
WHERE l.pid IN (SELECT pid FROM pg_stat_activity WHERE datname=current_database()
    AND usename='lab_app' AND application_name IN (:'lab_token'||'-a',:'lab_token'||'-b',:'lab_token'||'-c'))
ORDER BY l.pid,l.granted,l.mode;
COMMIT;
