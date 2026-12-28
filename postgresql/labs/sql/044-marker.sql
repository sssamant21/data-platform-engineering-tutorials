\set ON_ERROR_STOP on
\set AUTOCOMMIT on
-- Run only through the reserved primary procedure after the base backup.
SET search_path = pg_catalog;
SET lock_timeout = '2s';
SET statement_timeout = '30s';
SET synchronous_commit = local;
SELECT current_database()='ops_lab' AND current_user='lab_admin' AND session_user='lab_admin'
 AND current_setting('server_version_num')::int / 10000=18 AND NOT pg_is_in_recovery()
 AND current_setting('data_directory')=:'lab_root'||'/primary'
 AND :'lab_root' ~ '^/tmp/postgresql-dbre-lab[.][A-Za-z0-9]+$'
 AND host(inet_server_addr())='127.0.0.1' AND inet_server_port()=55432
 AND system_identifier::text=:'system_id' AND :'confirmation'='reserved-ch044'
 AND current_setting('archive_mode') IN ('on','always')
 AND (current_setting('archive_command') NOT IN ('','(disabled)') OR current_setting('archive_library')<>'')
 AND to_regnamespace('ch044') IS NULL AS ready
FROM pg_control_system() \gset
\if :ready
\else
  \echo Source guard failed
  SELECT 1/0;
\endif
SELECT 'ch044_' || gen_random_uuid()::text AS point \gset
BEGIN;
CREATE SCHEMA ch044;
CREATE TABLE ch044.recovery_markers (
  phase text PRIMARY KEY, point_name text NOT NULL
);
INSERT INTO ch044.recovery_markers VALUES ('before', :'point');
COMMIT;
SELECT pg_create_restore_point(:'point') AS target_lsn \gset
INSERT INTO ch044.recovery_markers VALUES ('after', :'point');
SELECT pg_switch_wal() AS switch_lsn \gset
SELECT json_build_object('system_id',system_identifier::text,'point',:'point',
  'target_lsn',:'target_lsn','segment',pg_walfile_name(:'target_lsn'::pg_lsn - 1::numeric),
  'segment_bytes',pg_size_bytes(current_setting('wal_segment_size')),
  'switch_lsn',:'switch_lsn',
  'markers',(SELECT json_object_agg(phase,point_name) FROM ch044.recovery_markers))
FROM pg_control_system();
