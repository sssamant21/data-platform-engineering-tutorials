\set ON_ERROR_STOP on
CREATE TEMP VIEW lab_identity AS
SELECT jsonb_build_object('db',d.oid::bigint,'schema',n.oid::bigint,'table',t.oid::bigint,
 'tag',obj_description(n.oid,'pg_namespace'),'table_tag',obj_description(t.oid,'pg_class'),
 'owner',pg_get_userbyid(n.nspowner),'table_owner',pg_get_userbyid(t.relowner),
 'relations',(SELECT count(*) FROM pg_class c WHERE c.relnamespace=n.oid),
 'triggers',(SELECT count(*) FROM pg_trigger WHERE tgrelid=t.oid),
 'inherits',(SELECT count(*) FROM pg_inherits WHERE inhparent=t.oid OR inhrelid=t.oid),
 'columns',(SELECT jsonb_agg(jsonb_build_array(attname,atttypid::int,attnotnull,attisdropped)
   ORDER BY attnum) FROM pg_attribute WHERE attrelid=t.oid AND attnum>0),
 'indexes',(SELECT jsonb_object_agg(c.relname,jsonb_build_array(c.oid::bigint,
  i.indisvalid,i.indisready,i.indislive,i.indisprimary,i.indisunique,i.indkey::text,
  pg_get_indexdef(c.oid))) FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
  WHERE i.indrelid=t.oid)) AS identity_data
FROM pg_namespace n JOIN pg_class t ON t.relnamespace=n.oid CROSS JOIN pg_database d
WHERE n.nspname='ch037' AND t.relname='orders' AND t.relkind='r' AND t.relpersistence='p'
 AND d.datname=current_database();
