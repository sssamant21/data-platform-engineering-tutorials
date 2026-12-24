SELECT jsonb_build_object(
 'parent_oid','ch038.events'::regclass::oid::bigint,
 'key',pg_get_partkeydef('ch038.events'::regclass),
 'attached',(SELECT jsonb_agg(c.relname ORDER BY c.relname)
  FROM pg_partition_tree('ch038.events'::regclass) p JOIN pg_class c ON p.relid=c.oid
  WHERE p.isleaf AND p.level=1 AND p.parentrelid='ch038.events'::regclass),
 'leaves',(SELECT jsonb_object_agg(c.relname,jsonb_build_object(
  'oid',c.oid::bigint,'bound',pg_get_expr(c.relpartbound,c.oid),
  'partition',c.relispartition,'estimate',c.reltuples,'live',s.n_live_tup,
  'dead',s.n_dead_tup,'analyzed',s.last_analyze,'heap',pg_relation_size(c.oid)))
  FROM pg_class c JOIN pg_stat_user_tables s ON s.relid=c.oid
  WHERE c.relnamespace='ch038'::regnamespace AND c.relkind='r'),
 'indexes',(SELECT jsonb_agg(jsonb_build_object(
  'oid',i.indexrelid::bigint,'table_name',c.relname,'primary',i.indisprimary,
  'unique',i.indisunique,'valid',i.indisvalid,'ready',i.indisready,'live',i.indislive,
  'keys',i.indkey::text,'parent',h.inhparent::bigint,'definition',pg_get_indexdef(i.indexrelid))
  ORDER BY i.indexrelid)
  FROM pg_index i JOIN pg_class c ON c.oid=i.indrelid
  LEFT JOIN pg_inherits h ON h.inhrelid=i.indexrelid WHERE c.relnamespace='ch038'::regnamespace),
 'routing',(SELECT jsonb_object_agg(name,n) FROM
  (SELECT c.relname AS name,count(*) AS n FROM ch038.events e
   JOIN pg_class c ON c.oid=e.tableoid GROUP BY c.relname) r),
 'parent_count',(SELECT count(*) FROM ch038.events),
 'february',(SELECT count(*) FROM ch038.events_2026_02),
 'verified_rows',(SELECT count(DISTINCT event_id) FROM (
   SELECT *,1 AS m FROM ch038.events_2026_01
   UNION ALL SELECT *,2 FROM ch038.events_2026_02
   UNION ALL SELECT *,3 FROM ch038.events_2026_03) q
   WHERE event_id BETWEEN 1 AND 9000 AND tenant_id=event_id%100 AND payload=md5(event_id::text)
   AND event_time=timestamptz '2026-01-01 00:00+00'+(event_id-1)*interval '10 minutes'
   AND extract(month FROM event_time)=m));
