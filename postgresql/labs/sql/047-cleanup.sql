\set ON_ERROR_STOP on
-- Observe from a fresh connection. Never drop objects by name.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SELECT current_setting('data_directory')=:'root'||'/data'
 AND CASE :'loopback'
       WHEN '0' THEN inet_server_addr() IS NULL AND current_setting('listen_addresses')=''
                     AND current_setting('unix_socket_directories')=:'root'
       WHEN '1' THEN inet_server_addr()=inet '127.0.0.1' AND inet_client_addr()=inet '127.0.0.1'
                     AND inet_server_port()=55447 AND current_setting('listen_addresses')='127.0.0.1'
                     AND current_setting('unix_socket_directories')=''
       ELSE false END
 AND NOT pg_is_in_recovery() AND current_database()='postgres'
 AND NOT EXISTS (SELECT FROM pg_replication_slots)
 AND to_regnamespace('ch047') IS NULL AS clean;
COMMIT;
