-- Chapter 082 read-only PostgreSQL upgrade preflight.
-- Run separately in every database; capture source/target versions.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL statement_timeout = '20s';
SELECT current_setting('server_version_num')::int / 10000 IN (17,18) AS supported \gset
\if :supported
SELECT inet_server_addr(),inet_server_port(),pg_is_in_recovery(),
 current_setting('data_checksums') AS checksums, current_database() AS database_name, current_setting('server_version') AS version,
 current_setting('server_version_num') AS version_num,clock_timestamp() AS inspected_at;
SELECT datname,pg_encoding_to_char(encoding) AS encoding,datcollate,datctype,
 datlocprovider,datlocale,datcollversion,pg_database_collation_actual_version(oid) AS actual_version FROM pg_database WHERE datallowconn ORDER BY datname;
SELECT extname,extversion FROM pg_extension ORDER BY extname;
SELECT name,setting,pending_restart FROM pg_settings
WHERE name IN ('shared_preload_libraries','wal_level','archive_mode','max_worker_processes',
 'max_replication_slots','max_wal_senders','ssl','password_encryption')
ORDER BY name;
SELECT slot_name,slot_type,database,plugin,active,restart_lsn,confirmed_flush_lsn,wal_status,invalidation_reason
FROM pg_replication_slots ORDER BY slot_name;
SELECT application_name,state,sync_state,sent_lsn,replay_lsn
FROM pg_stat_replication;
SELECT stats_reset,archived_count,last_archived_time,failed_count,last_failed_time
FROM pg_stat_archiver;
SELECT schemaname,tablename,policyname,cmd FROM pg_policies
ORDER BY schemaname,tablename,policyname;
SELECT oid::regcollation AS collation_name,collversion,pg_collation_actual_version(oid) AS actual_version
FROM pg_collation WHERE collversion IS NOT NULL
 AND collversion IS DISTINCT FROM pg_collation_actual_version(oid);
SELECT spcname,spcowner::regrole AS owner FROM pg_tablespace;
SELECT database,owner,prepared FROM pg_prepared_xacts;
SELECT pubname,puballtables FROM pg_publication;
SELECT subname,subenabled,subslotname FROM pg_subscription
WHERE subdbid=(SELECT oid FROM pg_database WHERE datname=current_database());
SELECT n.nspname,c.relname,i.indisvalid,i.indisready
FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
JOIN pg_namespace n ON n.oid=c.relnamespace WHERE NOT i.indisvalid OR NOT i.indisready;
COMMIT;
\else
ROLLBACK;
DO $$ BEGIN RAISE EXCEPTION 'This inventory targets PostgreSQL 17 and 18'; END $$;
\endif
