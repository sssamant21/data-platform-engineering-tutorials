\set ON_ERROR_STOP on
BEGIN;
\ir 057-guard.sql
SELECT 1 / CASE WHEN pg_backend_pid()<>:first_pid
 AND EXISTS (SELECT FROM pg_stat_activity WHERE pid=:first_pid
   AND extract(epoch FROM backend_start)::text=:'first_start'
   AND datname=current_database() AND usename=session_user AND state='idle in transaction')
 AND NOT pg_try_advisory_xact_lock(57,5701)
 THEN 1 ELSE 0 END AS moved_ok \gset
SELECT 'reassigned',:first_pid AS original_pid,pg_backend_pid() AS new_pid;
ROLLBACK;
