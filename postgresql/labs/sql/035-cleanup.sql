\set ON_ERROR_STOP on
BEGIN;
LOCK TABLE ch035.events IN ACCESS EXCLUSIVE MODE NOWAIT;
SELECT 1 / CASE WHEN ok AND (SELECT reloptions=ARRAY['fillfactor=80'] FROM pg_class WHERE oid=:tbl)
 AND (SELECT count(*) FROM pg_class WHERE relnamespace=:ns)=4
 AND (SELECT count(*) FROM ch035.events)=90000
 THEN 1 ELSE 0 END AS cleanup_ok FROM pg_temp.lab_guard \gset
DROP VIEW pg_temp.lab_sample;
DROP TABLE ch035.events RESTRICT;
DROP SCHEMA ch035 RESTRICT;
COMMIT;
\echo cleanup
SELECT to_regnamespace('ch035') IS NULL;
