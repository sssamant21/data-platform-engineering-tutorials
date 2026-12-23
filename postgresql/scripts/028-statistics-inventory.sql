-- Internal fixed owner-visible numeric inventory: use 028-statistics-lab.py.
\set ON_ERROR_STOP on
BEGIN READ ONLY;
SET LOCAL statement_timeout = '3s';
SET LOCAL lock_timeout = '500ms';
SELECT jsonb_build_object(
  'columns', (SELECT jsonb_object_agg(attname,
      jsonb_build_object('null_frac',null_frac,'avg_width',avg_width,
      'n_distinct',n_distinct,'correlation',correlation,
      'mcv_entries',cardinality(most_common_freqs)))
    FROM pg_stats WHERE schemaname='c028_stats' AND tablename='correlated'
      AND NOT inherited),
  'extended', coalesce((SELECT jsonb_agg(jsonb_build_object(
      'name',statistics_name,'owner',statistics_owner,'kinds',kinds,
      'columns',attnames,'dependencies_present',dependencies IS NOT NULL,
      'ndistinct_present',n_distinct IS NOT NULL,
      'mcv_entries',cardinality(most_common_freqs)) ORDER BY statistics_name)
    FROM pg_stats_ext WHERE schemaname='c028_stats' AND tablename='correlated'
      AND statistics_schemaname='c028_stats' AND NOT inherited),'[]'::jsonb),
  'activity', (SELECT jsonb_build_object('observed_at',clock_timestamp(),
      'last_analyze',last_analyze,'last_autoanalyze',last_autoanalyze,
      'n_mod_since_analyze',n_mod_since_analyze)
    FROM pg_stat_user_tables WHERE schemaname='c028_stats' AND relname='correlated'),
  'default_statistics_target',current_setting('default_statistics_target')::integer
);
ROLLBACK;
