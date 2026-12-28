-- Chapter 077: read-only connection security inspection.
\set ON_ERROR_STOP on
SET TIME ZONE 'UTC';
SET statement_timeout = '10s';
SELECT inet_server_addr() AS server_ip, inet_server_port() AS port,
 current_setting('listen_addresses') AS listen_addresses,
 current_setting('log_connections') AS log_connections,
 current_setting('ssl_min_protocol_version') AS tls_minimum,
 current_setting('server_version') AS version,
 current_setting('ssl') AS ssl_enabled,
 current_setting('password_encryption') AS password_encryption,
 current_setting('hba_file') AS hba_file,
 clock_timestamp() AS inspected_at;
SELECT rule_number,file_name,line_number,type,database,user_name,address,netmask,auth_method,error IS NOT NULL AS parse_error
FROM pg_hba_file_rules ORDER BY rule_number NULLS LAST,file_name,line_number;
SELECT a.pid,a.usename,a.datname,a.client_addr,s.ssl,s.version,s.cipher
FROM pg_stat_activity a JOIN pg_stat_ssl s USING(pid)
WHERE a.datname=current_database()
ORDER BY a.pid;
SELECT rolname,rolcanlogin,rolvaliduntil
FROM pg_roles WHERE starts_with(rolname::text,'ch077_') ORDER BY rolname;
