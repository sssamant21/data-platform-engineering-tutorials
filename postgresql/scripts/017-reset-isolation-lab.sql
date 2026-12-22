-- Run only through 017-isolation-lab.py reset; actors must be outside transactions.
\set ON_ERROR_STOP on
BEGIN;
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='1s';
LOCK TABLE c017_iso.counter, c017_iso.roster IN ACCESS EXCLUSIVE MODE;
SELECT 1 / CASE WHEN
  current_database()='ops_lab' AND current_user='lab_admin'
  AND session_user='lab_admin' AND NOT pg_is_in_recovery()
  AND current_setting('server_version_num')::integer/10000=18
  AND EXISTS (SELECT 1 FROM pg_namespace n WHERE n.nspname='c017_iso'
    AND pg_get_userbyid(n.nspowner)='lab_admin'
    AND obj_description(n.oid,'pg_namespace')=:'lab_token'
    AND (SELECT count(*) FROM pg_class c WHERE c.relnamespace=n.oid
      AND c.relname IN ('counter','roster') AND c.relkind='r'
      AND pg_get_userbyid(c.relowner)='lab_admin'
      AND obj_description(c.oid,'pg_class')=:'lab_token')=2)
  AND NOT EXISTS (SELECT 1 FROM pg_stat_activity
    WHERE datname=current_database() AND application_name IN (:'lab_token' || '-a', :'lab_token' || '-b')
    AND (xact_start IS NOT NULL OR state IS DISTINCT FROM 'idle'))
  AND (SELECT count(*) FROM c017_iso.counter)=1
  AND EXISTS (SELECT 1 FROM c017_iso.counter WHERE id=1)
  AND (SELECT count(*) FROM c017_iso.roster)=2
  AND (SELECT count(*) FROM c017_iso.roster WHERE id IN (1,2))=2
  THEN 1 ELSE 0 END AS owned_idle_fixture;
UPDATE c017_iso.counter SET units=100 WHERE id=1;
UPDATE c017_iso.roster SET on_call=true WHERE id IN (1,2);
COMMIT;
