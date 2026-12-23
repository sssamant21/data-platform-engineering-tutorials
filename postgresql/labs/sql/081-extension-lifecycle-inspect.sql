-- Chapter 081: read-only extension inventory; run in each database.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL search_path = pg_catalog, pg_temp;
SET LOCAL TIME ZONE 'UTC';
SET LOCAL statement_timeout = '20s';
SELECT inet_server_addr() AS host_ip,inet_server_port() AS port,pg_is_in_recovery() AS standby,
 current_setting('server_version') AS server_version,
 current_database() AS database_name,clock_timestamp() AS inspected_at;
SELECT e.extname,e.extversion,e.extowner::regrole AS owner,n.nspname AS extension_schema,e.extrelocatable,
 a.default_version, a.name IS NOT NULL AS control_visible
FROM pg_extension e JOIN pg_namespace n ON n.oid=e.extnamespace
LEFT JOIN pg_available_extensions a ON a.name=e.extname
ORDER BY e.extname;
SELECT name,default_version,installed_version,comment
FROM pg_available_extensions ORDER BY name;
SELECT name,version,installed,superuser,trusted,relocatable,requires
FROM pg_available_extension_versions ORDER BY name,version;
SELECT e.extname,d.classid::regclass AS object_catalog,d.objid,d.deptype
FROM pg_depend d JOIN pg_extension e ON e.oid=d.refobjid
WHERE d.refclassid='pg_extension'::regclass AND d.deptype='e'
ORDER BY e.extname,d.classid::regclass::text,d.objid;
SELECT name,setting,pending_restart
FROM pg_settings WHERE name='shared_preload_libraries';
-- Direct consumers outside the same extension. Inspect indirect use separately.
SELECT e.extname,pg_describe_object(m.classid,m.objid,m.objsubid) AS member,
       pg_describe_object(d.classid,d.objid,d.objsubid) AS dependent,d.deptype
FROM pg_extension e
JOIN pg_depend m ON m.refclassid='pg_extension'::regclass
 AND m.refobjid=e.oid AND m.deptype='e'
JOIN pg_depend d ON d.refclassid=m.classid AND d.refobjid=m.objid
 AND (m.objsubid=0 OR d.refobjsubid=m.objsubid)
WHERE NOT EXISTS (
 SELECT FROM pg_depend own WHERE own.classid=d.classid AND own.objid=d.objid
 AND own.refclassid='pg_extension'::regclass AND own.refobjid=e.oid AND own.deptype='e')
ORDER BY 1,2,3;
SELECT name,setting,pending_restart FROM pg_settings
WHERE name IN ('extension_control_path','dynamic_library_path','compute_query_id');
COMMIT;
