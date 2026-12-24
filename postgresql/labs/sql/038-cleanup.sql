\set ON_ERROR_STOP on
ROLLBACK;
\echo cleanup
SELECT to_regnamespace('ch038') IS NULL;
