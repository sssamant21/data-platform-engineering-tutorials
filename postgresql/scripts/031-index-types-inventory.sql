\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout='3s';
SET LOCAL lock_timeout='500ms';
SELECT jsonb_build_object(
 'indexes',coalesce((SELECT jsonb_object_agg(c.relname,jsonb_build_object(
  'oid',c.oid::bigint,'method',am.amname,'primary',i.indisprimary,
  'unique',i.indisunique,'valid',i.indisvalid,'ready',i.indisready,'live',i.indislive,
  'main_bytes',pg_relation_size(c.oid),'options',c.reloptions,
  'classes',(SELECT jsonb_agg(op.opcname ORDER BY u.ord)
   FROM unnest(i.indclass::oid[]) WITH ORDINALITY AS u(opclass_oid,ord)
   JOIN pg_opclass op ON op.oid=u.opclass_oid)))
 FROM pg_index i JOIN pg_class c ON c.oid=i.indexrelid
 JOIN pg_am am ON am.oid=c.relam
 WHERE i.indrelid='c031_indexes.events'::regclass),'{}'::jsonb),
 'correlation',(SELECT jsonb_object_agg(attname,correlation) FROM pg_stats
  WHERE schemaname='c031_indexes' AND tablename='events' AND NOT inherited
  AND attname IN ('ordered_at','scattered_at')),
 'heap_main_bytes',pg_relation_size('c031_indexes.events'::regclass),
 'all_index_bytes',pg_indexes_size('c031_indexes.events'::regclass));
ROLLBACK;
