\set ON_ERROR_STOP on
BEGIN ISOLATION LEVEL REPEATABLE READ READ ONLY;
SET LOCAL search_path = pg_catalog;
SET LOCAL statement_timeout = '10s';
SET LOCAL lock_timeout = '2s';
SELECT system_identifier, current_database(),session_user,current_user,
       inet_server_addr(),inet_server_port(),pg_postmaster_start_time(),clock_timestamp()
FROM pg_control_system();
SELECT name,setting,source,context,pending_restart FROM pg_settings
WHERE name IN ('server_version','listen_addresses','ssl','password_encryption','hba_file',
 'log_destination','logging_collector','log_statement','log_connections','log_disconnections',
 'log_min_messages','log_min_error_statement','shared_preload_libraries') OR name LIKE 'pgaudit.%'
ORDER BY name;
SELECT datname,pg_get_userbyid(datdba),datacl FROM pg_database ORDER BY datname;
SELECT datname,usename,backend_type,state,count(*) FROM pg_stat_activity GROUP BY 1,2,3,4;
SELECT rolname,rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls
FROM pg_roles ORDER BY rolname;
SELECT r.rolname AS member,g.rolname AS granted_role,m.admin_option,m.inherit_option,m.set_option
FROM pg_auth_members m JOIN pg_roles r ON r.oid=m.member
JOIN pg_roles g ON g.oid=m.roleid ORDER BY 1,2;
SELECT rule_number,file_name,line_number,type,database,user_name,address,netmask,auth_method,error
FROM pg_hba_file_rules ORDER BY rule_number NULLS LAST,file_name,line_number;
SELECT ssl,version,cipher,bits FROM pg_stat_ssl WHERE pid=pg_backend_pid();
SELECT nspname,pg_get_userbyid(nspowner),nspacl FROM pg_namespace WHERE nspname IN ('public','ch055');
SELECT n.nspname,c.relname,c.relkind,pg_get_userbyid(c.relowner),c.relacl,
       c.relrowsecurity,c.relforcerowsecurity FROM pg_class c
JOIN pg_namespace n ON n.oid=c.relnamespace WHERE n.nspname='ch055' ORDER BY 2;
SELECT pg_get_userbyid(defaclrole),defaclnamespace,defaclobjtype,defaclacl FROM pg_default_acl;
SELECT schemaname,tablename,policyname,permissive,roles,cmd,qual,with_check
FROM pg_policies WHERE schemaname='ch055' ORDER BY tablename,policyname;
SELECT extname,extversion FROM pg_extension WHERE extname='pgaudit';
ROLLBACK;
