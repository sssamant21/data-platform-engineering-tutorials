\set ON_ERROR_STOP on
SET search_path = pg_catalog;
SET statement_timeout = '15s';
SET lock_timeout = '2s';
SET idle_in_transaction_session_timeout = '20s';
SELECT current_setting('server_version_num')::int / 10000=18
 AND current_database()='postgres' AND current_user=session_user
 AND NOT pg_is_in_recovery()
 AND :'root' ~ '^/tmp/pg047_[a-z0-9_]+$'
 AND current_setting('data_directory')=:'root'||'/data'
 AND CASE :'loopback'
       WHEN '0' THEN inet_server_addr() IS NULL AND current_setting('listen_addresses')=''
                     AND current_setting('unix_socket_directories')=:'root'
       WHEN '1' THEN inet_server_addr()=inet '127.0.0.1' AND inet_client_addr()=inet '127.0.0.1'
                     AND inet_server_port()=55447 AND current_setting('listen_addresses')='127.0.0.1'
                     AND current_setting('unix_socket_directories')=''
       ELSE false END
 AND current_setting('max_replication_slots')='2'
 AND current_setting('wal_level')='replica'
 AND (SELECT setting::bigint FROM pg_settings WHERE name='max_slot_wal_keep_size') > 0
 AND NOT EXISTS (SELECT FROM pg_replication_slots)
 AND to_regnamespace('ch047') IS NULL AS ready \gset
\if :ready
\else
  SELECT 1/0;
\endif
SELECT 'ch047_'||replace(gen_random_uuid()::text,'-','') AS lab_slot \gset
SELECT slot_name AS created FROM pg_create_physical_replication_slot(:'lab_slot',true,true) \gset
SELECT restart_lsn AS initial_restart, pg_current_wal_insert_lsn() AS initial_insert
FROM pg_replication_slots
WHERE slot_name=:'lab_slot' AND temporary AND slot_type='physical'
 AND restart_lsn IS NOT NULL AND invalidation_reason IS NULL \gset
\ir 047-generate-wal.sql
