-- Restricted administrator report. Review file paths and identities before sharing.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL search_path = pg_catalog, pg_temp;
SELECT current_setting('server_version') AS version,clock_timestamp() AS inspected_at,
 inet_server_addr(),inet_server_port(),current_database(),session_user,current_user,
 pg_is_in_recovery(),pg_postmaster_start_time(),pg_conf_load_time();
SELECT name,setting,unit,reset_val,source,sourcefile,sourceline,context,pending_restart
FROM pg_settings WHERE name IN
 ('shared_buffers','max_connections','work_mem','statement_timeout',
  'log_min_duration_statement','checkpoint_timeout','wal_level',
  'max_wal_senders','ssl','password_encryption')
ORDER BY name;
SELECT seqno,sourcefile,sourceline,name,applied,error IS NOT NULL AS has_error
FROM pg_file_settings
WHERE name IN ('work_mem','statement_timeout','shared_buffers',
               'log_min_duration_statement','checkpoint_timeout')
   OR error IS NOT NULL
ORDER BY seqno;
SELECT s.setdatabase,d.datname,s.setrole,r.rolname,split_part(opt,'=',1) AS name,
 split_part(opt,'=',2) AS configured_value
FROM pg_db_role_setting s
LEFT JOIN pg_database d ON d.oid=s.setdatabase
LEFT JOIN pg_roles r ON r.oid=s.setrole
CROSS JOIN LATERAL unnest(s.setconfig) AS cfg(opt)
WHERE split_part(opt,'=',1) IN ('work_mem','statement_timeout','log_min_duration_statement')
ORDER BY s.setdatabase,s.setrole,name;
COMMIT;
