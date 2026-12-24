-- Include only inside a fresh transaction on the isolated test alias.
\set ON_ERROR_STOP on
SET LOCAL search_path = pg_catalog;
SET LOCAL lock_timeout = '1s';
SET LOCAL statement_timeout = '4s';
SET LOCAL idle_in_transaction_session_timeout = '20s';
SELECT 1 / CASE WHEN current_database()='ch057_lab' AND session_user='ch057_app'
 AND current_user=session_user AND NOT pg_is_in_recovery()
 AND current_setting('server_version_num')::int / 10000=18
 AND EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND NOT
    (rolsuper OR rolbypassrls OR rolreplication OR rolcreaterole OR rolcreatedb))
 AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
 AND NULLIF(current_setting('ch057.marker',true),'') IS NULL
 AND to_regclass('pg_temp.ch057_tmp') IS NULL
 THEN 1 ELSE 0 END AS clean_target \gset
