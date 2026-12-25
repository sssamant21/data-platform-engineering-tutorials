-- Standalone or included by the lab transaction. Set expected_version.
\set ON_ERROR_STOP on
SELECT current_database(),e.extversion,e.extowner::regrole AS owner,
       n.nspname,ext081.similarity('postgres','postgres') AS identical
FROM pg_catalog.pg_extension e JOIN pg_catalog.pg_namespace n ON n.oid=e.extnamespace
WHERE e.extname='pg_trgm';
SELECT EXISTS (
 SELECT FROM pg_catalog.pg_extension e JOIN pg_catalog.pg_namespace n ON n.oid=e.extnamespace
 WHERE e.extname='pg_trgm' AND e.extversion=:'expected_version' AND n.nspname='ext081')
 AND ext081.similarity('postgres','postgres')=1
 AND ext081.similarity('postgres','xyz')=0
 AND (SELECT count(*) FROM app081.documents)=2
 AND EXISTS (SELECT FROM app081.documents WHERE id=1 AND body='postgres')
 AND EXISTS (SELECT FROM app081.documents WHERE id=2 AND body='xyz')
 AND (SELECT count(*) FROM app081.documents WHERE body LIKE '%gres%')=1
 AND EXISTS (
  SELECT FROM pg_catalog.pg_index i
  JOIN pg_catalog.pg_opclass op ON op.oid=i.indclass[0]
  JOIN pg_catalog.pg_depend dep ON dep.classid='pg_opclass'::regclass AND dep.objid=op.oid
  JOIN pg_catalog.pg_extension e ON dep.refclassid='pg_extension'::regclass AND dep.refobjid=e.oid
  WHERE i.indexrelid='app081.documents_trgm'::regclass
  AND i.indrelid='app081.documents'::regclass AND i.indisvalid AND i.indisready
  AND op.opcname='gin_trgm_ops' AND dep.deptype='e' AND e.extname='pg_trgm')
 AS verified \gset
\if :verified
\echo Version, function, fixture and index checks passed
\else
DO $$ BEGIN RAISE EXCEPTION 'Extension smoke checks failed'; END $$;
\endif
