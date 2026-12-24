\set ON_ERROR_STOP on
\set VERBOSITY verbose
BEGIN;
\ir 058-guard.sql
SET LOCAL lock_timeout = '5s';
\timing on
\set ON_ERROR_STOP off
SELECT pg_advisory_xact_lock(58,5801);
\set observed :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK;
\timing off
SELECT 1 / (:'observed'='55P03')::int AS expected_lock_state;
SELECT 'lock-probe-recovered',clock_timestamp(),pg_backend_pid();
