\set ON_ERROR_STOP on
SELECT json_build_object(
 'system_id', (SELECT system_identifier::text FROM pg_control_system()),
 'wal_level', current_setting('wal_level'),
 'full_page_writes', current_setting('full_page_writes'),
 'slots', current_setting('max_replication_slots')::int,
 'free_senders_estimate', current_setting('max_wal_senders')::int -
    (SELECT count(*) FROM pg_stat_replication),
 'role_ready', EXISTS (SELECT FROM pg_roles WHERE rolname='lab_repl'
                       AND rolcanlogin AND rolreplication AND NOT rolsuper),
 'extra_tablespaces', (SELECT count(*) FROM pg_tablespace
                       WHERE spcname NOT IN ('pg_default','pg_global')),
 'archive_mode', current_setting('archive_mode'),
 'active_backups', (SELECT count(*) FROM pg_stat_progress_basebackup),
 'database_bytes', (SELECT sum(pg_database_size(oid)) FROM pg_database)
);
