-- PG18: read-only settings and this authenticated session's TLS evidence.
-- pg_stat_ssl does not expose the server leaf fingerprint or client's verify mode.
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
       inet_client_addr(),inet_server_addr(),inet_server_port(),pg_is_in_recovery(),
       pg_backend_pid(),pg_postmaster_start_time(),pg_conf_load_time();
SELECT name,setting,source,context,pending_restart
FROM pg_catalog.pg_settings
WHERE name IN ('ssl','ssl_cert_file','ssl_key_file','ssl_ca_file',
               'ssl_min_protocol_version','ssl_max_protocol_version',
               'ssl_passphrase_command_supports_reload')
ORDER BY name;
SELECT ssl,version,cipher,bits,client_dn,issuer_dn
FROM pg_catalog.pg_stat_ssl WHERE pid=pg_backend_pid();
SELECT gss_authenticated,encrypted FROM pg_catalog.pg_stat_gssapi WHERE pid=pg_backend_pid();
COMMIT;
