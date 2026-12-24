-- Chapter 079: read-only PostgreSQL 18 security posture inspection.
\set ON_ERROR_STOP on
SET TIME ZONE 'UTC';
SET statement_timeout = '15s';
SELECT current_database() AS database_name, pg_is_in_recovery() AS standby,
 inet_server_addr() AS server_ip, inet_server_port() AS port,
 current_setting('server_version') AS version,clock_timestamp() AS inspected_at;
SELECT name,setting,source,pending_restart
FROM pg_settings
WHERE name IN ('ssl','ssl_min_protocol_version','ssl_max_protocol_version',
 'ssl_ciphers','password_encryption','log_connections','log_disconnections',
 'log_parameter_max_length','log_parameter_max_length_on_error',
 'log_statement','log_line_prefix','shared_preload_libraries','listen_addresses')
ORDER BY name;
SELECT rolname,rolcanlogin,rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls
FROM pg_roles ORDER BY rolname;
SELECT extname,extversion FROM pg_extension ORDER BY extname;
SELECT a.pid,a.backend_type,a.backend_start,a.datname,a.usename,a.client_addr,s.ssl,s.version,s.cipher
FROM pg_stat_activity a LEFT JOIN pg_stat_ssl s USING(pid)
WHERE a.backend_type IN ('client backend','walsender')
ORDER BY a.pid;
SELECT nspname,nspowner::regrole AS owner,nspacl
FROM pg_namespace WHERE nspname='public';
-- Cluster-wide role paths. Review special attributes separately.
SELECT u.rolname AS login, r.rolname AS sensitive_role,
 pg_has_role(u.oid,r.oid,'USAGE') AS inherited_now,
 pg_has_role(u.oid,r.oid,'SET') AS can_switch
FROM pg_roles u CROSS JOIN pg_roles r
WHERE u.rolcanlogin AND r.rolname IN
 ('pg_read_server_files','pg_write_server_files','pg_execute_server_program',
  'pg_read_all_data','pg_write_all_data','pg_monitor','pg_signal_backend')
 AND pg_has_role(u.oid,r.oid,'MEMBER')
ORDER BY 1,2;
-- Effective CREATE and PUBLIC ACL are different questions.
SELECT u.rolname,has_schema_privilege(u.oid,n.oid,'CREATE') AS can_create
FROM pg_roles u CROSS JOIN pg_namespace n
WHERE u.rolcanlogin AND n.nspname='public' ORDER BY 1;
SELECT n.nspname, EXISTS (
 SELECT FROM aclexplode(coalesce(n.nspacl,acldefault('n',n.nspowner))) a
 WHERE a.grantee=0 AND a.privilege_type='CREATE') AS public_create
FROM pg_namespace n WHERE n.nspname='public';
-- Show only the search path setting. Do not print function source or unrelated settings.
SELECT n.nspname,p.proname,p.oid,p.proowner::regrole AS owner,
 (SELECT opt FROM unnest(p.proconfig) AS cfg(opt) WHERE starts_with(opt,'search_path=') LIMIT 1)
 AS routine_search_path,
 EXISTS (SELECT FROM aclexplode(coalesce(p.proacl,acldefault('f',p.proowner))) a
         WHERE a.grantee=0 AND a.privilege_type='EXECUTE') AS public_execute
FROM pg_proc p JOIN pg_namespace n ON n.oid=p.pronamespace
WHERE p.prosecdef ORDER BY 1,2,3;
SELECT spcname,spcowner::regrole AS owner FROM pg_tablespace ORDER BY spcname;
