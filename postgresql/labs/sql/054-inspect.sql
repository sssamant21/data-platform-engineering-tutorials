\set ON_ERROR_STOP on
-- Read-only snapshot of this connection before the event drill.
SELECT jsonb_build_object(
 'version',current_setting('server_version'),
 'database',current_database(),'login',session_user,'pid',pg_backend_pid(),
 'application',current_setting('application_name'),'at',clock_timestamp(),
 'transport',(SELECT row_to_json(s) FROM
    (SELECT ssl,version,cipher,bits FROM pg_stat_ssl WHERE pid=pg_backend_pid()) s),
 'package',(SELECT default_version FROM pg_available_extensions WHERE name='pgaudit'),
 'extension',(SELECT extversion FROM pg_extension WHERE extname='pgaudit'),
 'settings',(SELECT json_agg(s ORDER BY s.name) FROM
    (SELECT name,setting,unit,context,source,pending_restart FROM pg_settings
     WHERE name IN ('logging_collector','log_destination','log_line_prefix',
       'log_connections','log_disconnections','log_min_messages','log_min_error_statement',
       'log_min_duration_statement','log_statement','log_parameter_max_length',
       'log_parameter_max_length_on_error','log_lock_waits','log_checkpoints',
       'log_timezone','shared_preload_libraries') OR name LIKE 'pgaudit.%') s)
);
