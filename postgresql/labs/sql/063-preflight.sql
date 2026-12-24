\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '8s';
SET LOCAL lock_timeout = '2s';
SELECT clock_timestamp() AS sampled_at,system_identifier,pg_postmaster_start_time(),
 current_database(),session_user,inet_server_addr(),inet_server_port(),
 current_setting('server_version') AS server_version,
 pg_is_in_recovery() AS is_standby,current_setting('data_checksums') AS data_checksums
FROM pg_control_system();
SELECT name,setting,unit,context,pending_restart FROM pg_settings
WHERE name IN ('wal_level','max_wal_senders','max_replication_slots','max_slot_wal_keep_size',
 'archive_mode','archive_timeout','full_page_writes','wal_keep_size') ORDER BY name;
SELECT spcname,pg_tablespace_location(oid) AS location FROM pg_tablespace ORDER BY spcname;
SELECT archived_count,last_archived_wal,last_archived_time,
 failed_count,last_failed_wal,last_failed_time,stats_reset FROM pg_stat_archiver;
SELECT current_setting('max_wal_senders')::int - (SELECT count(*) FROM pg_stat_replication)
 AS estimated_free_senders,
 current_setting('max_replication_slots')::int - (SELECT count(*) FROM pg_replication_slots)
 AS estimated_free_slots;
-- Fixed disposable profile. The estimates do not reserve capacity.
SELECT coalesce(system_identifier::text=:'expected_id'
 AND current_setting('server_version_num')::int / 10000=18 AND NOT pg_is_in_recovery()
 AND current_setting('wal_level') IN ('replica','logical')
 AND current_setting('full_page_writes')='on'
 AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
 AND EXISTS (SELECT FROM pg_roles WHERE rolname='ch063_repl' AND rolcanlogin AND rolreplication
             AND NOT (rolsuper OR rolbypassrls OR rolcreatedb OR rolcreaterole))
 AND NOT EXISTS (SELECT FROM pg_tablespace WHERE spcname NOT IN ('pg_default','pg_global'))
 AND current_setting('max_wal_senders')::int >= (SELECT count(*)+2 FROM pg_stat_replication)
 AND current_setting('max_replication_slots')::int > (SELECT count(*) FROM pg_replication_slots)
 ,false) AS eligible FROM pg_control_system() \gset
\if :eligible
\else
DO $$ BEGIN RAISE EXCEPTION 'Chapter 063 preflight failed. Check source identity, TLS, replication role, tablespaces and capacity.'; END $$;
\endif
ROLLBACK;
SELECT 'preflight-ok';
