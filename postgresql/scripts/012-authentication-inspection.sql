-- PostgreSQL 18; run via 012-hba-lab.py admin. Read-only disk inventory,
-- not proof of loaded HBA or the matched rule for any past session.
\set ON_ERROR_STOP on
\pset pager off
BEGIN READ ONLY;
SET LOCAL search_path=pg_catalog,pg_temp;
WITH caps(name,cap_ms) AS (
  VALUES ('statement_timeout',5000),('lock_timeout',1000),
         ('idle_in_transaction_session_timeout',10000),('transaction_timeout',20000))
SELECT set_config(s.name,(CASE WHEN s.setting::bigint=0 THEN caps.cap_ms
  ELSE least(s.setting::bigint,caps.cap_ms) END)::text||'ms',true)
FROM pg_catalog.pg_settings s JOIN caps ON caps.name=s.name;

SELECT clock_timestamp() AS observed_at,current_database(),session_user,current_user,
       inet_server_addr(),inet_server_port(),inet_client_addr(),pg_is_in_recovery(),
       pg_postmaster_start_time(),pg_conf_load_time(),current_setting('server_version');
SELECT name,setting,context,pending_restart
FROM pg_catalog.pg_settings
WHERE name IN ('hba_file','ident_file','listen_addresses','port','ssl','password_encryption','lc_messages')
ORDER BY name;

-- Every parsed row contributes to the count, even if outside the sample.
SELECT count(*) AS all_rows,count(*) FILTER (WHERE error IS NOT NULL) AS parse_errors
FROM pg_catalog.pg_hba_file_rules;
-- Do not export method options; error messages may still contain sensitive
-- details on a real system. Review privately and sanitize before sharing.
SELECT rule_number,file_name,line_number,type,database,user_name,address,netmask,
       auth_method,error
FROM pg_catalog.pg_hba_file_rules
ORDER BY rule_number NULLS LAST,file_name,line_number LIMIT 100;

SELECT rolname,rolcanlogin,rolvaliduntil,rolconnlimit
FROM pg_catalog.pg_roles
WHERE rolname IN ('lab_admin','lab_app','lab_repl','lab_observer')
ORDER BY rolname;

SELECT ssl,version,cipher,bits FROM pg_catalog.pg_stat_ssl WHERE pid=pg_backend_pid();
SELECT gss_authenticated,encrypted FROM pg_catalog.pg_stat_gssapi WHERE pid=pg_backend_pid();

COMMIT;
