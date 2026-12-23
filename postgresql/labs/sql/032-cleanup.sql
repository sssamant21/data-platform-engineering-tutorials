\set ON_ERROR_STOP on
DROP TABLE pg_temp.ch032_orders;
\echo cleanup
SELECT to_regclass('pg_temp.ch032_orders') IS NULL;
