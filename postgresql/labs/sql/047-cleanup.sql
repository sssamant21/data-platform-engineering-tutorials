\set ON_ERROR_STOP on
-- Observe from a fresh connection. Never drop objects by name.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SELECT current_setting('data_directory')=:'root'||'/data'
 AND current_setting('unix_socket_directories')=:'root'
 AND NOT pg_is_in_recovery() AND current_database()='postgres'
 AND NOT EXISTS (SELECT FROM pg_replication_slots)
 AND to_regnamespace('ch047') IS NULL AS clean;
COMMIT;
