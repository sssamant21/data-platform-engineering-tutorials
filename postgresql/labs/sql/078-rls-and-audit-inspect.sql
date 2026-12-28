-- Chapter 078 read-only RLS and audit inspection.
\set ON_ERROR_STOP on
SET TIME ZONE 'UTC';
SELECT clock_timestamp() AS inspected_at, current_database(), session_user, current_user;
SELECT schemaname,tablename,policyname,permissive,roles,cmd,qual,with_check
FROM pg_policies WHERE schemaname='app' ORDER BY tablename,policyname;
SELECT c.relname,c.relowner::regrole AS owner,c.relrowsecurity,c.relforcerowsecurity
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE n.nspname='app' AND c.relkind IN ('r','p');
SELECT rolname,rolcanlogin,rolsuper,rolbypassrls
FROM pg_roles WHERE starts_with(rolname::text,'ch078_') ORDER BY rolname;
SELECT name,setting FROM pg_settings
WHERE name IN ('log_connections','log_disconnections','log_statement','log_line_prefix',
 'log_min_error_statement','log_parameter_max_length','log_parameter_max_length_on_error',
 'shared_preload_libraries','pgaudit.log','pgaudit.log_parameter','pgaudit.log_relation')
ORDER BY name;
SELECT extname,extversion FROM pg_extension WHERE extname='pgaudit';
SELECT rolname, pg_has_role(oid,'ch078_owner','MEMBER') AS owner_member,
 has_table_privilege(oid,'app.tenant_orders','TRUNCATE,REFERENCES,TRIGGER,MAINTAIN,DELETE WITH GRANT OPTION') AS broad_rights,
 has_any_column_privilege(oid,'app.tenant_orders','REFERENCES') AS can_reference,
 has_column_privilege(oid,'app.tenant_orders','secret_note','SELECT,INSERT,UPDATE') AS secret_access,
 has_column_privilege(oid,'app.tenant_orders','order_ref','SELECT') AS permitted_read
FROM pg_roles WHERE rolname IN ('ch078_tenant_a','ch078_tenant_b') ORDER BY rolname;
SELECT tenant_role, count(id) AS seed_rows FROM app.tenant_orders GROUP BY tenant_role ORDER BY tenant_role;
