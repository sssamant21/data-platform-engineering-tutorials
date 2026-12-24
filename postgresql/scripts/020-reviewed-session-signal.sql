-- LAB ONLY: use 020-incident-lab.py. No arbitrary PID or production actuation.
-- The helper supplies every variable; absent/invalid input fails before signaling.
-- preview and recheck never call signaling functions. signal is irreversible.
\set ON_ERROR_STOP on
SET statement_timeout='8s';
SET lock_timeout='1s';
SET TIME ZONE 'UTC';
SET search_path=pg_catalog;

WITH cfg AS MATERIALIZED (
  SELECT :'mode' AS mode, :'action' AS action, :'target_actor' AS actor,
         :'lab_token' AS token
  WHERE current_database()='ops_lab'
    AND current_user='lab_admin' AND session_user='lab_admin'
    AND NOT pg_is_in_recovery()
    AND current_setting('server_version_num')::int / 10000=18
    AND host(inet_server_addr())='127.0.0.1'
    AND host(inet_client_addr())='127.0.0.1' AND inet_server_port()=55432
    AND :'lab_root' ~ '^/tmp/postgresql-dbre-lab[.][A-Za-z0-9]+$'
    AND current_setting('data_directory')=:'lab_root' || '/primary'
    AND current_setting('hba_file')=:'lab_root' || '/primary/pg_hba.conf'
    AND extract(epoch FROM pg_postmaster_start_time())::text=:'primary_start'
    AND :'lab_token' ~ '^c020-[0-9a-f]{24}$'
    AND :'mode' IN ('preview','recheck','signal')
    AND (:'mode'<>'signal' OR :'confirm'='yes')
    AND ((:'action'='cancel' AND :'target_actor'='b')
      OR (:'action' IN ('idle-cancel-demo','terminate') AND :'target_actor'='a'))
), fixture AS MATERIALIZED (
  SELECT c.oid FROM cfg q CROSS JOIN pg_namespace n
  JOIN pg_class c ON c.relnamespace=n.oid
  WHERE n.nspname='c020_incident' AND c.relname='balance' AND c.relkind='r'
    AND pg_get_userbyid(n.nspowner)='lab_admin' AND pg_get_userbyid(c.relowner)='lab_admin'
    AND obj_description(n.oid,'pg_namespace')=q.token
    AND obj_description(c.oid,'pg_class')=q.token
), actors AS MATERIALIZED (
  SELECT s.pid,s.application_name,s.state,s.wait_event_type,s.wait_event,
         s.backend_start,s.query_start,s.xact_start,s.state_change,
         coalesce(s.datname='ops_lab' AND s.usename='lab_app' AND NOT r.rolsuper
           AND s.backend_type='client backend' AND s.pid>0 AND s.pid<>pg_backend_pid(),false) AS valid
  FROM cfg q CROSS JOIN pg_stat_activity s
  LEFT JOIN pg_roles r ON r.oid=s.usesysid
  WHERE s.application_name IN (q.token||'-a',q.token||'-b',q.token||'-c')
  ORDER BY s.pid LIMIT 4
), graph AS MATERIALIZED (
  SELECT a.*, ARRAY(SELECT DISTINCT p FROM unnest(pg_blocking_pids(a.pid)) AS u(p)
                    ORDER BY p) AS blockers
  FROM actors a
), graph_receipt AS MATERIALIZED (
  SELECT coalesce(jsonb_agg(to_jsonb(g) ORDER BY g.pid),'[]'::jsonb) AS actor_graph,
         count(*) AS actor_count, coalesce(bool_and(g.valid),false) AS all_valid
  FROM graph g
), holds AS MATERIALIZED (
  SELECT DISTINCT l.pid FROM pg_locks l JOIN fixture f ON f.oid=l.relation
  WHERE l.locktype='relation' AND l.mode='RowExclusiveLock' AND l.granted
    AND l.database=(SELECT oid FROM pg_database WHERE datname=current_database())
), matched AS MATERIALIZED (
  SELECT t.*,q.mode,q.action,gr.actor_graph
  FROM cfg q
  JOIN graph a ON a.application_name=q.token||'-a'
  JOIN graph b ON b.application_name=q.token||'-b'
  JOIN graph c ON c.application_name=q.token||'-c'
  JOIN graph t ON t.application_name=q.token||'-'||q.actor
  JOIN holds ha ON ha.pid=a.pid
  CROSS JOIN graph_receipt gr
  WHERE gr.actor_count=3 AND gr.all_valid
    AND NOT EXISTS (SELECT 1 FROM graph g CROSS JOIN LATERAL unnest(g.blockers) AS u(p)
                    WHERE NOT EXISTS (SELECT 1 FROM actors k WHERE k.pid=u.p))
    AND a.state='idle in transaction' AND a.xact_start IS NOT NULL
    AND a.wait_event_type='Client' AND a.wait_event='ClientRead'
    AND cardinality(a.blockers)=0
    AND (
      (q.action='cancel' AND b.state='active' AND b.wait_event_type='Lock'
       AND b.blockers=ARRAY[a.pid] AND c.state='active' AND c.wait_event_type='Lock'
       AND c.blockers=ARRAY[b.pid] AND EXISTS (SELECT 1 FROM holds WHERE pid=b.pid)
       AND EXISTS (SELECT 1 FROM holds WHERE pid=c.pid))
      OR
      (q.action='terminate' AND b.state='active' AND b.wait_event_type='Lock'
       AND b.blockers=ARRAY[a.pid] AND EXISTS (SELECT 1 FROM holds WHERE pid=b.pid)
       AND c.state='idle' AND c.xact_start IS NULL AND cardinality(c.blockers)=0)
      OR
      (q.action='idle-cancel-demo' AND b.state='idle' AND b.xact_start IS NULL
       AND c.state='idle' AND c.xact_start IS NULL
       AND cardinality(b.blockers)=0 AND cardinality(c.blockers)=0)
    )
    AND (q.mode='preview' OR (
      gr.actor_graph=:'reviewed_graph'::jsonb
      AND t.pid=:'target_pid'::integer
      AND extract(epoch FROM t.backend_start)::text=:'target_start'
      AND extract(epoch FROM t.query_start)::text=:'target_query_start'
      AND extract(epoch FROM t.xact_start)::text=:'target_xact_start'
      AND extract(epoch FROM t.state_change)::text=:'target_state_change'
      AND t.state=:'target_state' AND t.application_name=:'target_app'
      AND t.wait_event_type=:'target_wait_type' AND t.wait_event=:'target_wait_event'
    ))
)
SELECT json_build_object(
  'observed_at',clock_timestamp(),'observed_epoch',extract(epoch FROM clock_timestamp())::text,
  'actor_graph',actor_graph,'pid',pid,'app',application_name,'state',state,
  'start',extract(epoch FROM backend_start)::text,'query',extract(epoch FROM query_start)::text,
  'xact',extract(epoch FROM xact_start)::text,'change',extract(epoch FROM state_change)::text,
  'wait_type',wait_event_type,'wait_event',wait_event,'blockers',blockers,
  'action',action,'mode',mode,
  'signal_result',CASE WHEN mode='signal' THEN
       CASE WHEN action='terminate' THEN pg_terminate_backend(pid,3000)
            WHEN action IN ('cancel','idle-cancel-demo') THEN pg_cancel_backend(pid) END
    ELSE NULL END)
FROM matched
-- Check the server-clock age after the materialized graph/target match.
WHERE mode<>'signal' OR extract(epoch FROM clock_timestamp())
      BETWEEN :'reviewed_epoch'::numeric AND :'reviewed_epoch'::numeric + 30;
-- A zero-row result is refusal, not success. Even this CTE cannot eliminate PID races.
