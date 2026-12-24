\set ON_ERROR_STOP on
BEGIN READ ONLY;
\ir 062-guard.sql
SELECT 1 / (to_regnamespace('ch062') IS NULL)::int AS empty_schema \gset
ROLLBACK;
SELECT 'schema-absent';
