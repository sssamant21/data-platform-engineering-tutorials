\set ON_ERROR_STOP on
-- Included by 045-fixture.sql in the same reserved session.
BEGIN;
SELECT 1 / count(*) AS ok FROM pg_temp.drill_045 WHERE point_name=:'point' \gset
INSERT INTO ch045.recovery_markers VALUES ('before', :'point');
COMMIT;
SELECT pg_create_restore_point(:'point') AS target_lsn \gset
