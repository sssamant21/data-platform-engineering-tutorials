-- Fresh direct ch077_app connection only. Identity verification also needs client evidence.
\set ON_ERROR_STOP on
SELECT pg_backend_pid() AS pid, session_user, current_user, current_database(),
       inet_client_addr() AS observed_source, inet_server_addr() AS server_ip,
       inet_server_port() AS port, clock_timestamp() AT TIME ZONE 'UTC' AS utc,
       ssl,version,cipher FROM pg_stat_ssl WHERE pid=pg_backend_pid();
SELECT coalesce(current_setting('server_version_num')::int / 10000 = 18
 AND current_database()='ch077_lab'
 AND current_user='ch077_app' AND session_user=current_user
 AND inet_server_addr()=:'server_ip'::inet AND inet_server_port()=:'port'::int
 AND inet_client_addr()=:'client_ip'::inet
 AND EXISTS (SELECT FROM pg_stat_ssl WHERE pid=pg_backend_pid() AND ssl)
 AND split_part(system_user,':',1)='scram-sha-256'
 AND NOT EXISTS (SELECT FROM pg_auth_members WHERE member=current_user::regrole)
 AND NOT EXISTS (SELECT FROM pg_roles WHERE rolname=current_user AND
                 (rolsuper OR rolcreatedb OR rolcreaterole OR rolreplication OR rolbypassrls))
 AND has_database_privilege(current_database(),'CONNECT')
 AND NOT has_database_privilege(current_database(),'CONNECT WITH GRANT OPTION')
 AND NOT has_database_privilege(current_database(),'CREATE,TEMP')
 AND NOT has_schema_privilege('app077','CREATE')
 AND NOT has_schema_privilege('public','CREATE')
 AND NOT has_table_privilege('app077.probe','INSERT,UPDATE,DELETE,TRUNCATE,TRIGGER,MAINTAIN')
 AND NOT has_any_column_privilege('app077.probe','SELECT WITH GRANT OPTION')
 AND NOT has_schema_privilege('app077','USAGE WITH GRANT OPTION')
 AND NOT has_any_column_privilege('app077.probe','INSERT,UPDATE,REFERENCES')
 AND EXISTS (SELECT FROM app077.probe WHERE id=77), false) AS verified \gset
\if :verified
\echo Expected direct TLS session and sample permissions observed
\else
DO $$ BEGIN RAISE EXCEPTION 'Unexpected identity, TLS state or permissions'; END $$;
\endif
