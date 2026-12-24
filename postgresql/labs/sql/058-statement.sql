\set ON_ERROR_STOP on
\set VERBOSITY verbose
BEGIN;
\ir 058-guard.sql
SET LOCAL statement_timeout = '500ms';
\timing on
\set ON_ERROR_STOP off
SELECT pg_sleep(2);
\set observed :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK;
\timing off
SELECT 1 / (:'observed'='57014')::int AS expected_cancel_state;
SELECT 'statement-probe-recovered',clock_timestamp(),pg_backend_pid();
