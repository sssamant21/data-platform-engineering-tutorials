SELECT jsonb_build_object(
 'parent_oid','ch040.events'::regclass::oid::bigint,
 'key',pg_get_partkeydef('ch040.events'::regclass),
 'attached',(SELECT jsonb_agg(c.relname ORDER BY c.relname)
  FROM pg_partition_tree('ch040.events'::regclass) p JOIN pg_class c ON p.relid=c.oid
  WHERE p.isleaf AND p.level=1 AND p.parentrelid='ch040.events'::regclass),
 'leaves',(SELECT jsonb_object_agg(c.relname,jsonb_build_object(
  'oid',c.oid::bigint,'bound',pg_get_expr(c.relpartbound,c.oid),
  'partition',c.relispartition,'estimate',c.reltuples,'live',s.n_live_tup,
  'dead',s.n_dead_tup,'analyzed',s.last_analyze,'heap',pg_relation_size(c.oid)))
  FROM pg_class c JOIN pg_stat_user_tables s ON s.relid=c.oid
  WHERE c.relnamespace='ch040'::regnamespace AND c.relkind='r'),
 'indexes',(SELECT jsonb_agg(jsonb_build_object(
  'oid',i.indexrelid::bigint,'table_name',c.relname,'primary',i.indisprimary,
  'unique',i.indisunique,'valid',i.indisvalid,'ready',i.indisready,'live',i.indislive,
  'keys',i.indkey::text,'parent',h.inhparent::bigint,'definition',pg_get_indexdef(i.indexrelid))
  ORDER BY i.indexrelid)
  FROM pg_index i JOIN pg_class c ON c.oid=i.indrelid
  LEFT JOIN pg_inherits h ON h.inhrelid=i.indexrelid WHERE c.relnamespace='ch040'::regnamespace),
 'routing',(SELECT jsonb_object_agg(name,n) FROM
  (SELECT c.relname AS name,count(*) AS n FROM ch040.events e
   JOIN pg_class c ON c.oid=e.tableoid GROUP BY c.relname) r),
 'parent_count',(SELECT count(*) FROM ch040.events),
 'january',(SELECT count(*) FROM ch040.events_2026_01),
 'verified_rows',(SELECT count(DISTINCT event_id) FROM (
   SELECT *,1 AS m FROM ch040.events_2026_01
   UNION ALL SELECT *,2 FROM ch040.events_2026_02
   UNION ALL SELECT *,3 FROM ch040.events_2026_03
   UNION ALL SELECT *,4 FROM ch040.events_2026_04) q
   WHERE ((event_id BETWEEN 1 AND 12000 AND tenant_id=event_id%100 AND payload=md5(event_id::text)
   AND event_time=timestamptz '2026-01-01 00:00+00'+(event_id-1)*interval '10 minutes'
   ) OR (event_id=12001 AND event_time=timestamptz '2026-04-02 00:00+00' AND tenant_id=1 AND payload='future')
   OR (event_id=12002 AND event_time=timestamptz '2026-01-15 00:00+00' AND tenant_id=1 AND payload='late-arrival'))
   AND extract(month FROM event_time)=m));
