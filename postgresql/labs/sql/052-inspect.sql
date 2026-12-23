\set ON_ERROR_STOP on
-- Administrator-only inspection. Keep file paths and network rules private.
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SELECT 1 / CASE WHEN current_setting('server_version_num')::int / 10000=18
 THEN 1 ELSE 0 END AS supported \gset
SELECT current_setting('server_version') AS version, current_setting('hba_file') AS hba_file,
 current_setting('ssl') AS ssl, current_setting('ssl_min_protocol_version') AS ssl_min_protocol_version,
 current_setting('password_encryption') AS password_encryption, pg_conf_load_time() AS last_load;
SELECT rule_number,file_name,line_number,type,database,user_name,address,netmask,
 auth_method,error IS NOT NULL AS parse_error
FROM pg_hba_file_rules ORDER BY rule_number NULLS LAST,file_name,line_number;
SELECT ssl,version,cipher,bits FROM pg_stat_ssl WHERE pid=pg_backend_pid();
SELECT rolname,rolcanlogin,rolvaliduntil,rolsuper,rolbypassrls FROM pg_roles
WHERE rolname='ch052_app';
-- A nonzero exit blocks the review. No reload or file change is performed.
SELECT 1 / CASE WHEN EXISTS (SELECT FROM pg_hba_file_rules WHERE error IS NOT NULL)
 THEN 0 ELSE 1 END AS parsed_without_errors;
COMMIT;
