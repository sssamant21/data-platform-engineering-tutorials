-- PG18 read-only lifecycle evidence, scoped to five Chapter 014 roles.
-- Never selects password verifiers or session query text.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path=pg_catalog,pg_temp;
WITH caps(name,cap_ms) AS (VALUES ('statement_timeout',5000),('lock_timeout',1000),
  ('idle_in_transaction_session_timeout',10000),('transaction_timeout',20000))
SELECT set_config(s.name,(CASE WHEN s.setting::bigint=0 THEN caps.cap_ms
  ELSE least(s.setting::bigint,caps.cap_ms) END)::text||'ms',true)
FROM pg_settings s JOIN caps ON caps.name=s.name;
SELECT clock_timestamp() AS observed_at,current_database(),session_user,current_user,
       inet_server_addr(),inet_server_port(),pg_is_in_recovery(),pg_postmaster_start_time();
SELECT oid,rolname,rolcanlogin,rolvaliduntil,rolconnlimit,
       rolsuper,rolcreatedb,rolcreaterole,rolreplication,rolbypassrls
FROM pg_roles
WHERE rolname IN ('c014_owner','c014_reader','c014_single','c014_blue','c014_green')
ORDER BY rolname;
SELECT parent.rolname AS granted_role,member.rolname AS member,
       grantor.rolname AS grantor,m.inherit_option,m.set_option,m.admin_option,count(*) OVER () AS matching_edges
FROM pg_auth_members m
JOIN pg_roles parent ON parent.oid=m.roleid
JOIN pg_roles member ON member.oid=m.member
JOIN pg_roles grantor ON grantor.oid=m.grantor
WHERE member.rolname IN ('c014_owner','c014_reader','c014_single','c014_blue','c014_green')
 OR parent.rolname IN ('c014_owner','c014_reader','c014_single','c014_blue','c014_green')
 OR grantor.rolname IN ('c014_owner','c014_reader','c014_single','c014_blue','c014_green')
ORDER BY member,granted_role,grantor LIMIT 50;
SELECT pid,datname,usename,application_name,client_addr,backend_start,
       extract(epoch FROM backend_start)::text AS backend_start_epoch,
       state,xact_start,backend_type,count(*) OVER () AS matching_sessions
FROM pg_stat_activity
WHERE usename IN ('c014_single','c014_blue','c014_green')
ORDER BY usename,backend_start LIMIT 50;
SELECT r.rolname,COALESCE(d.datname,'<shared object>') AS database_scope,
       s.classid::regclass AS catalog,s.objid,s.objsubid,s.deptype,count(*) OVER () AS matching_dependencies
FROM pg_shdepend s JOIN pg_roles r ON r.oid=s.refobjid
LEFT JOIN pg_database d ON d.oid=s.dbid
WHERE s.refclassid='pg_authid'::regclass
  AND r.rolname IN ('c014_owner','c014_reader','c014_single','c014_blue','c014_green')
ORDER BY r.rolname,database_scope,catalog,s.objid LIMIT 100;
SELECT r.rolname,c.relname,
       has_table_privilege(r.oid,c.oid,'SELECT') AS can_select,
       has_table_privilege(r.oid,c.oid,'INSERT') AS can_insert,
       has_table_privilege(r.oid,c.oid,'UPDATE') AS can_update,
       has_table_privilege(r.oid,c.oid,'DELETE') AS can_delete,
       has_table_privilege(r.oid,c.oid,'TRUNCATE') AS can_truncate,
       has_schema_privilege(r.oid,n.oid,'USAGE') AS schema_usage,
       has_schema_privilege(r.oid,n.oid,'CREATE') AS schema_create,
       has_database_privilege(r.oid,current_database(),'CONNECT') AS can_connect,
       has_database_privilege(r.oid,current_database(),'CREATE') AS can_create,
       has_database_privilege(r.oid,current_database(),'TEMP') AS can_temp,
       pg_has_role(r.oid,'c014_reader','USAGE') AS reader_inherited,
       pg_has_role(r.oid,'c014_reader','SET') AS reader_assumable
FROM pg_roles r CROSS JOIN pg_class c
JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE r.rolname IN ('c014_single','c014_blue','c014_green')
  AND n.nspname='c014_data' AND c.relname='probe'
ORDER BY r.rolname;
SELECT oid,datname,pg_get_userbyid(datdba),datacl FROM pg_database WHERE datname=current_database();
COMMIT;
