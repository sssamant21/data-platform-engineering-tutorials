\set ON_ERROR_STOP on
BEGIN;
\ir 058-guard.sql
SELECT 1 / pg_try_advisory_xact_lock(58,5801)::int AS reacquired \gset
ROLLBACK;
SELECT 'fresh-request-ok',clock_timestamp(),pg_backend_pid();
