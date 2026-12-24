\set ON_ERROR_STOP on
BEGIN;
\ir 057-guard.sql
SELECT 1 / pg_try_advisory_xact_lock(57,5701)::int AS reacquired \gset
ROLLBACK;
\echo lock-released
