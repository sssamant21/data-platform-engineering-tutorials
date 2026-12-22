-- Execute only through 018-lock-lab.py reset, between completed phases.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
LOCK TABLE c018_locks.probe IN ACCESS EXCLUSIVE MODE;
SELECT 1 / CASE WHEN
  current_database()='ops_lab' AND current_user='lab_admin' AND session_user='lab_admin'
  AND NOT pg_is_in_recovery() AND current_setting('server_version_num')::integer/10000=18
  AND EXISTS (SELECT 1 FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid
    WHERE n.nspname='c018_locks' AND c.relname='probe' AND c.relkind='r'
      AND pg_get_userbyid(n.nspowner)='lab_admin' AND pg_get_userbyid(c.relowner)='lab_admin'
      AND obj_description(n.oid,'pg_namespace')=:'lab_token'
      AND obj_description(c.oid,'pg_class')=:'lab_token')
  AND NOT EXISTS (SELECT 1 FROM pg_stat_activity
    WHERE datname=current_database() AND application_name IN
      (:'lab_token' || '-a', :'lab_token' || '-b', :'lab_token' || '-c')
    AND (xact_start IS NOT NULL OR state IS DISTINCT FROM 'idle'))
  AND (SELECT count(*) FROM c018_locks.probe)=2
  AND (SELECT count(*) FROM c018_locks.probe WHERE id IN (1,2))=2
  THEN 1 ELSE 0 END AS owned_idle_fixture;
UPDATE c018_locks.probe SET quantity=CASE id WHEN 1 THEN 100 ELSE 200 END WHERE id IN (1,2);
COMMIT;
