-- Chapter 080 read-only PostgreSQL 18 security incident baseline.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL statement_timeout = '10s';
SET LOCAL search_path = pg_catalog, pg_temp;
SELECT current_database(),session_user,current_user,inet_server_addr(),inet_server_port(),
 pg_postmaster_start_time(),pg_is_in_recovery(),
 current_setting('server_version') AS version,clock_timestamp() AS inspected_at;
SELECT rolname,rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls
FROM pg_roles ORDER BY rolname;
SELECT parent.rolname AS granted_role,member.rolname AS member,
 m.grantor::regrole AS grantor,m.admin_option,m.inherit_option,m.set_option
FROM pg_auth_members m JOIN pg_roles parent ON parent.oid=m.roleid
 JOIN pg_roles member ON member.oid=m.member ORDER BY 1,2;
SELECT name,setting FROM pg_settings
WHERE name IN ('ssl','password_encryption','log_connections',
 'log_parameter_max_length','log_parameter_max_length_on_error','log_disconnections','log_statement','log_line_prefix','shared_preload_libraries')
ORDER BY name;
SELECT rule_number,file_name,line_number,type,database,user_name,address,netmask,auth_method,
 error IS NOT NULL AS parse_error
FROM pg_hba_file_rules ORDER BY rule_number NULLS LAST,file_name,line_number;
SELECT schemaname,tablename,policyname,permissive,roles,cmd,
 qual IS NOT NULL AS has_using,with_check IS NOT NULL AS has_check
FROM pg_policies ORDER BY schemaname,tablename,policyname;
SELECT extname,extversion FROM pg_extension ORDER BY extname;
SELECT a.pid,a.backend_start,a.backend_type,a.datname,a.usename,a.client_addr,s.ssl,s.version,s.cipher
FROM pg_stat_activity a LEFT JOIN pg_stat_ssl s USING(pid)
WHERE a.backend_type IN ('client backend','walsender') ORDER BY a.pid;
SELECT n.nspname,c.relname,c.relowner::regrole AS owner,c.relrowsecurity,c.relforcerowsecurity
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE c.relkind IN ('r','p') AND n.nspname NOT IN ('pg_catalog','information_schema')
ORDER BY 1,2;
-- The drift exercise uses the dedicated Chapter 076 control table.
SELECT current_database()='ch076_lab' AS drift_lab \gset
\if :drift_lab
SELECT has_schema_privilege('ch076_analyst_login','app','USAGE') AS schema_usage,
 has_table_privilege('ch076_analyst_login','app.other_creator','SELECT') AS control_read,
 has_any_column_privilege('ch076_analyst_login','app.other_creator','SELECT') AS control_column_read,
 has_table_privilege('ch076_analyst_login','app.orders','SELECT') AS expected_read;
\endif
COMMIT;
