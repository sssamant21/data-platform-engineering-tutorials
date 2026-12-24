\set ON_ERROR_STOP on
BEGIN;
LOCK TABLE ch034.events IN ACCESS EXCLUSIVE MODE NOWAIT;
SELECT 1 / CASE WHEN ok AND EXISTS (SELECT FROM pg_temp.lab_candidate
 WHERE oid=:replacement AND oid<>:original)
 AND (SELECT count(*) FROM pg_class WHERE relnamespace=:ns)=5
 AND (SELECT count(*) FROM pg_index WHERE indrelid=:tbl)=4
 AND (SELECT count(*) FROM ch034.events)=90000 THEN 1 ELSE 0 END AS cleanup_ok
FROM pg_temp.lab_guard \gset
DROP VIEW pg_temp.lab_sample;
DROP TABLE ch034.events RESTRICT;
DROP SCHEMA ch034 RESTRICT;
COMMIT;
\echo cleanup
SELECT to_regnamespace('ch034') IS NULL;
