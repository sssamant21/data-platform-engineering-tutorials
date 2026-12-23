\set ON_ERROR_STOP on
BEGIN;
\ir 057-guard.sql
SELECT 1 / pg_try_advisory_xact_lock(57,5701)::int AS acquired \gset
SET LOCAL ch057.marker = 'holder';
SELECT 'holding',pid,extract(epoch FROM backend_start) FROM pg_stat_activity
 WHERE pid=pg_backend_pid();
-- Keep open only until A finishes the move probe. Then ROLLBACK in B.
