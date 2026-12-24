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
 AND extract(epoch FROM pg_postmaster_start_time())::text=:'primary_start'
 AND system_identifier::text=:'system_id' AND :'confirmation'='reserved-ch045'
 AND current_setting('archive_mode') IN ('on','always')
 AND (current_setting('archive_command') NOT IN ('','(disabled)') OR current_setting('archive_library')<>'')
 AND to_regnamespace('ch045') IS NULL AS ready
FROM pg_control_system() \gset
\if :ready
\else
  \echo Source guard failed
  SELECT 1/0;
\endif
SELECT 'ch045_' || gen_random_uuid()::text AS point \gset
BEGIN;
CREATE SCHEMA ch045;
CREATE TABLE ch045.orders (
 order_id integer PRIMARY KEY,
 status text NOT NULL,
 amount numeric(12,2) NOT NULL
);
INSERT INTO ch045.orders
SELECT g,'valid',(g%1000)::numeric/100 FROM generate_series(1,1000) g;
CREATE TABLE ch045.recovery_markers (phase text PRIMARY KEY, point_name text NOT NULL);
CREATE TEMP TABLE drill_045 (point_name text PRIMARY KEY) ON COMMIT PRESERVE ROWS;
INSERT INTO pg_temp.drill_045 VALUES (:'point');
COMMIT;
\ir 045-good-marker.sql
\ir 045-incident.sql
