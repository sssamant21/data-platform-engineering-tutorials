\set ON_ERROR_STOP on
BEGIN;
\ir 057-guard.sql
SELECT pg_backend_pid() AS first_pid,extract(epoch FROM backend_start)::text AS first_start
FROM pg_stat_activity WHERE pid=pg_backend_pid() \gset
SET LOCAL ch057.marker = 'first';
CREATE TEMP TABLE ch057_tmp(x integer) ON COMMIT DROP;
INSERT INTO pg_temp.ch057_tmp VALUES (57);
SELECT 1 / CASE WHEN current_setting('ch057.marker')='first'
 AND (SELECT x FROM pg_temp.ch057_tmp)=57 AND pg_try_advisory_xact_lock(57,5701)
 THEN 1 ELSE 0 END AS first_ok \gset
COMMIT;
\echo first-committed :first_pid :first_start
