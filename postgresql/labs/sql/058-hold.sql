\set ON_ERROR_STOP on
BEGIN;
\ir 058-guard.sql
SELECT 1 / pg_try_advisory_xact_lock(58,5801)::int AS acquired \gset
\echo holder-ready
-- Roll back manually in A within 15 seconds, even if sampling fails.
