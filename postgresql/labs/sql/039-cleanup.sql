\set ON_ERROR_STOP on
ROLLBACK;
\echo cleanup
SELECT to_regnamespace('ch039') IS NULL;
