\set ON_ERROR_STOP on
BEGIN;
LOCK TABLE ch036.events IN ACCESS EXCLUSIVE MODE NOWAIT;
SELECT 1 / CASE WHEN ok AND (SELECT cardinality(reloptions)=2 AND reloptions @> ARRAY['fillfactor=80','autovacuum_vacuum_scale_factor=0.1'] FROM pg_class WHERE oid=:tbl)
 AND (SELECT count(*) FROM pg_class WHERE relnamespace=:ns)=3
 AND (SELECT count(*) FROM ch036.events)=95000
 THEN 1 ELSE 0 END AS cleanup_ok FROM pg_temp.lab_guard \gset
DROP VIEW pg_temp.lab_sample;
DROP TABLE ch036.events RESTRICT;
DROP SCHEMA ch036 RESTRICT;
COMMIT;
\echo cleanup
SELECT to_regnamespace('ch036') IS NULL;
