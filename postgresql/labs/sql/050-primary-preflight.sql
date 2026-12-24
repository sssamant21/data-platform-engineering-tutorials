\set ON_ERROR_STOP on
-- Reuse Chapter 049's PostgreSQL 18 role, system ID, timeline and sender checks.
\ir 049-primary.sql
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SELECT 1 / CASE WHEN NOT pg_is_in_recovery() THEN 1 ELSE 0 END AS still_primary \gset
SELECT name,setting,unit,pending_restart FROM pg_settings
WHERE name IN ('archive_timeout','max_slot_wal_keep_size','max_wal_senders',
               'max_replication_slots','idle_replication_slot_timeout') ORDER BY name;
SELECT slot_name,active_pid,restart_lsn,wal_status,safe_wal_size,inactive_since,
       invalidation_reason FROM pg_replication_slots ORDER BY slot_name;
SELECT clock_timestamp() AS finished_at,pg_current_wal_flush_lsn() AS final_sample_lsn;
COMMIT;
