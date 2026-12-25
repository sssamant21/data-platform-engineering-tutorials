# Chapter 028 — Planner Estimates, Statistics and Extended Statistics

**Audience:** DBRE and SRE. **Baseline:** PostgreSQL 18. **Outcome:** identify an estimate failure, choose a scoped statistics change, and prove its effect without treating maintenance as an emergency cure-all.

## 1. Operational purpose

Cardinality estimates influence join order, scan selection, aggregation strategy and memory expectations. A small error near a scan can amplify through a join. A slow query with accurate estimates can still have an I/O, contention, indexing or capacity problem.

Start with Chapter 026 evidence and Chapter 027 execution safeguards. Preserve the query shape, parameter values in a restricted evidence channel, role, settings, schema version, plan mode and measurement time. Generic prepared plans and parameter-specific plans may estimate differently. Statistics cannot make an unknown parameter behave like a known literal.

## 2. Locate the estimate failure

Compare Plan Rows with Actual Rows at the same node, per invocation. Actual Rows in EXPLAIN ANALYZE is an average per loop; multiply by loops only when estimating total work. Follow the plan tree from the input producers toward the root to find the first substantial mismatch that feeds the expensive operation. For joins, inspect both inputs as well as the join output. The top aggregate of count(*) usually returns one row and hides a scan's error.

For positive estimates and actual counts, q-error is max(actual/estimate, estimate/actual). A 2-row estimate against 200 actual rows has q-error 100. Record zero observed or zero estimated rows separately rather than dividing by zero; a node with zero loops is not an observed zero-cardinality result. LIMIT, EXISTS, cancelled execution and nodes never executed can prevent complete cardinality observations. Parent and child buffer counts are inclusive: do not sum them.

A better estimate does not guarantee a faster plan. Compare the same workload, SLO impact, resource use and plan stability after the change.

## 3. What the planner knows

Planner statistics are distribution summaries maintained by ANALYZE. They are distinct from the cumulative activity counters in Chapter 022. Resetting activity statistics does not refresh distributions. ANALYZE collects statistics; EXPLAIN ANALYZE executes a statement and reports execution.

| Evidence | Meaning | Operational caution |
|---|---|---|
| pg_class.reltuples / relpages | Approximate row and page counts | Planner may scale counts for current physical size |
| pg_stats.null_frac | Estimated NULL fraction | NULL predicates differ from ordinary equality |
| pg_stats.n_distinct | Positive distinct count; negative fraction of row count | -1 means distinct count scales approximately with rows |
| most-common values and frequencies | Common values and their estimated shares | Values may contain customer data |
| histogram_bounds | Distribution of remaining values | Finite sampling can miss skew or new ranges |
| avg_width | Average width in bytes reported by ANALYZE | Wide intermediates affect resource needs |
| correlation | Relationship between column order and physical row order | This is not cross-column dependency |

Inspect only relevant relations and columns. pg_stats exposes statistics for tables the caller can read; PostgreSQL 18 pg_stats_ext restricts rows to tables the caller owns. An empty result can mean missing or uncollected statistics, an access restriction, or filtering by the wrong schema or inheritance scope. The definition in pg_statistic_ext is separate from the collected data in pg_statistic_ext_data; use the owner-visible view rather than granting access to raw statistics. Do not grant broad catalog access just to fill a dashboard.

## 4. Freshness and sampling

Review last_analyze, last_autoanalyze and n_mod_since_analyze with collection time and the Chapter 022 counter limitations. These are clues, not proof that every relevant distribution is current. A bulk import, tenant migration or newly dominant value can make old summaries misleading.

Use explicitly scoped ANALYZE after a material distribution change. Autovacuum analyzes ordinary tables according to the configured analyze threshold plus scale factor multiplied by estimated table rows, and its modification counters; the formula determines eligibility, not an execution deadline; partitioned parents require an intentional manual ANALYZE policy. Fresh leaf statistics do not prove parent hierarchy statistics are current.

ANALYZE takes SHARE UPDATE EXCLUSIVE on an ordinary table, permitting ordinary concurrent DML but potentially conflicting with maintenance or DDL and consumes I/O and CPU. Use lock and statement budgets, a maintenance-capable role (ordinarily MAINTAIN on the table; database owners have additional scope) and a defined relation list. SKIP_LOCKED can skip work and does not eliminate every possible wait; a command completing is not proof every target was refreshed. Track warnings and progress, then inspect results.

## 5. Choose the smallest useful change

The built-in default statistics target is 100; the effective setting may differ by database, role or session. A higher per-column target can represent more common values and histogram detail, at increased sampling, storage and maintenance cost. It does not teach the planner that two columns are related.

~~~sql
-- Illustrative, reviewed change on a known nonpartitioned table.
-- Record original configured and effective targets first; never assume the default.
SELECT a.attname, a.attstattarget AS configured_target,
       coalesce(a.attstattarget, current_setting('default_statistics_target')::integer)
           AS target_in_this_session
FROM pg_attribute a
WHERE a.attrelid='app.events'::regclass AND a.attname='tenant_id'
  AND NOT a.attisdropped;

BEGIN;
SET LOCAL lock_timeout = '1s';
SET LOCAL statement_timeout = '30s';
ALTER TABLE app.events ALTER COLUMN tenant_id SET STATISTICS 250;
ANALYZE app.events;
COMMIT;
~~~

Record the previous target before changing it. Restore that exact value in a separate reviewed rollback if the change has committed. PostgreSQL 18 represents inherited targets as SQL NULL in pg_attribute.attstattarget; use SET STATISTICS DEFAULT to restore inheritance (the older -1 command spelling remains accepted but obsolete). Restore any explicit original value numerically, including zero. DEFAULT would re-enable inherited collection for a previously disabled column. Re-analyze after restoring configuration. When the restored target is zero, ANALYZE skips the column and cannot recreate its previous distribution summary. Verify what remains visible in pg_stats. For a nonzero target, sampling may also produce different results. An inherited target is resolved in the analyzing session, not necessarily the querying session. Avoid changing the cluster-wide default to solve one query. Target zero skips collection for that column; do not treat it as a safe data-redaction mechanism.

## 6. Extended statistics: three different questions

| Kind | Best starting use | Boundary |
|---|---|---|
| dependencies | Related columns with compatible equality/constant IN predicates | Does not enforce a constraint; not a general fix for ranges, LIKE or contradictory combinations |
| mcv | Common combinations whose joint frequencies differ from independent marginals | Represents sampled combinations; not exhaustive truth for rare values |
| ndistinct | Number of distinct combinations for multi-column grouping | Does not by itself fix WHERE selectivity |

CREATE STATISTICS defines the object; ANALYZE populates it. Explicit kinds make a hypothesis easier to review. Creating the object requires table ownership and permission to create it in the chosen schema; its ownership is subsequently independent. pg_statistic_ext.stxstattarget is also NULL for the inherited setting in PostgreSQL 18: it uses the maximum explicitly configured referenced-column target, or the system default if none is set. SET STATISTICS DEFAULT restores that behavior. Raising targets can increase the sample and maintenance cost; an MCV target is not a guarantee of that many entries. PostgreSQL 18 does not use extended statistics for table-join selectivity estimates.

~~~sql
-- Illustrative: scope, name, ownership and maintenance window reviewed first.
BEGIN;
SET LOCAL lock_timeout = '1s';
SET LOCAL statement_timeout = '30s';
CREATE STATISTICS app.events_tenant_state (mcv)
    ON tenant_id, state FROM app.events;
ANALYZE app.events;
COMMIT;
~~~

For perfectly related columns a and b, each with 100 equally common values, independence predicts 20,000 × 0.01 × 0.01 = 2 matching rows for a=7 AND b=7. The fixture actually has 200, so the independence hypothesis yields q-error 100 (not a required observed planner estimate). Dependencies can recognize redundant compatible conditions. For a=7 AND b=8, dependencies may still predict matching rows although none exist; MCV can model common combinations more directly. The planner commonly floors row estimates at one; a zero actual count versus one estimated row is not evidence of a broken MCV list. An MCV combination is compared with its base frequency, the product of the marginal frequencies; e.g. 0.01 versus 0.0001 in this fixture. Group cardinality has a different independence hypothesis (up to 10,000 distinct pairs, before planner bounds versus 100 actual pairs). The ndistinct estimate need not equal that naive product.

Expression statistics can model a predicate expression without building an expression index, e.g. CREATE STATISTICS app.events_state_lower ON (lower(state)) FROM app.events; followed by ANALYZE of that table in a reviewed maintenance window. They provide distribution information, not an index access path. Match the query expression and validate the actual plan. Raising a sample target, adding dependencies and building an index solve different problems.

## 7. Change acceptance and rollback

Capture before/after plans for representative values, including common, rare, NULL and incompatible combinations where applicable. Keep plan mode and session settings fixed. Validate row counts independently on safe fixtures; do not run unbounded COUNT scans on a production incident path.

Accept a change only when relevant estimates improve and representative latency/resource behavior remains acceptable. Record maintenance duration, locks, new objects/targets, owner, rollback steps and the next distribution-change trigger. Drop only the statistics object introduced by the change; restore original targets and ANALYZE if targets changed. Dropping an object changes future planning, not an already running query.

## 8. Hands-on lab and completion

Run the [lab](../labs/028-planner-estimates-statistics-and-extended-statistics-lab.md). The guarded controller compares independence, dependencies, contradictory predicates, MCV and grouping estimates one kind at a time. It fixes the analyzing session default at 100, verifies NULL versus explicit targets, collects owner-visible statistics data without exporting MCV values, and records the exact fixture identity and phase result. It confirms actual counts but does not hard-code a desired estimated count. It also demonstrates why a larger single-column target does not fix cross-column correlation.

Deliver a restricted evidence bundle with plans, summary outputs, recorded exact fixture counts, estimate comparisons, maintenance results and successful cleanup. Explain one improvement and one remaining limitation.

[Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)

## Official PostgreSQL 18 references

- [Planner statistics](https://www.postgresql.org/docs/18/planner-stats.html)
- [Row estimation examples](https://www.postgresql.org/docs/18/row-estimation-examples.html)
- [CREATE STATISTICS](https://www.postgresql.org/docs/18/sql-createstatistics.html)
- [ALTER STATISTICS](https://www.postgresql.org/docs/18/sql-alterstatistics.html)
- [ANALYZE](https://www.postgresql.org/docs/18/sql-analyze.html)
- [pg_stats](https://www.postgresql.org/docs/18/view-pg-stats.html)
- [pg_stats_ext](https://www.postgresql.org/docs/18/view-pg-stats-ext.html)

- [pg_attribute (configured column targets)](https://www.postgresql.org/docs/18/catalog-pg-attribute.html)
- [pg_statistic_ext (configured object targets)](https://www.postgresql.org/docs/18/catalog-pg-statistic-ext.html)
- [pg_statistic_ext_data (collected statistics)](https://www.postgresql.org/docs/18/catalog-pg-statistic-ext-data.html)
- [ALTER TABLE statistics targets and locks](https://www.postgresql.org/docs/18/sql-altertable.html)
- [Routine vacuuming and analysis](https://www.postgresql.org/docs/18/routine-vacuuming.html)
- [Explicit lock modes](https://www.postgresql.org/docs/18/explicit-locking.html)
- [PostgreSQL 18 · `last_analyze`, `last_autoanalyze`, `n_mod_since_analyze`](https://www.postgresql.org/docs/18/monitoring-stats.html#PG-STAT-ALL-TABLES-VIEW)
- [PostgreSQL 18 · `current_setting`](https://www.postgresql.org/docs/18/functions-admin.html#FUNCTIONS-ADMIN-SET-TABLE)
- [PostgreSQL 18 · `lock_timeout`, `statement_timeout`](https://www.postgresql.org/docs/18/runtime-config-client.html#GUC-LOCK-TIMEOUT)

[Previous · 027](027-explain-and-explain-analyze-safely.md) · [Course index](../README.md) · [Lab 028](../labs/028-planner-estimates-statistics-and-extended-statistics-lab.md) · [Next · 029 — CPU, Memory, I/O and Wait Event Diagnosis](029-cpu-memory-io-and-wait-event-diagnosis.md)
