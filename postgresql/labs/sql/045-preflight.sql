\set ON_ERROR_STOP on
\ir 044-preflight.sql
SELECT current_setting('data_directory') AS source_path,
       extract(epoch FROM pg_postmaster_start_time())::text AS primary_start,
       to_regnamespace('ch045') IS NULL AS unused_schema;
