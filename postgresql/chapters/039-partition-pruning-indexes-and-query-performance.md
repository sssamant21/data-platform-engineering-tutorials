# Chapter 039 — Partition Pruning, Indexes and Query Performance

**Audience:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18

## 1. Objectives

Distinguish plan-time pruning from execution-time pruning; interpret `EXPLAIN (ANALYZE, BUFFERS)`; evaluate generic versus custom prepared plans; design partition-local indexes; recognize missing parent statistics and excessive partition counts; and build a safe, evidence-backed query-performance investigation.

## 2. Pruning is not indexing

Partition pruning excludes partitions whose bounds cannot satisfy the query. PostgreSQL compares eligible predicates with declarative partition bounds. Constraint exclusion is a separate plan-time optimization that can use CHECK constraints. Indexes determine access paths *within* remaining partitions. A query can prune correctly but still scan millions of qualifying rows, and an indexed query may still be slow due to heap fetches, poor selectivity, cache misses or planning overhead.

```text
Query predicate on event_time
        |
   Partition pruning
        |
   selected leaf partitions
        |
  local index / bitmap / seq scan
        |
       result
```

## 3. Plan-time and execution-time pruning

The following examples use the lab schema inside its transaction. The runner rolls the fixture back when it exits. Use the recorded output for review.

| Stage | Evidence | Interpretation |
|---|---|---|
| Planning | Constant bounds and unrelated children absent | Compare against the partition inventory and a control query. |
| Executor initialization | Subplans Removed on an Append-like node | Startup parameters enabled pruning. Children removed at initialization can disappear from the plan display even though PostgreSQL locks them at the start of execution. |
| Repeated execution | Different child loop counts under changing parameter values | Inspect each loop and the supplying join. A branch with zero loops received no work. |

A LIMIT, an empty outer input or another early stop can also leave branches unexecuted. The lab uses unlimited projections to check partition coverage and a separate top-20 query to study ordered access.

```sql
EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT event_id FROM ch039.events
WHERE event_time >= timestamptz '2026-02-01 00:00:00+00'
  AND event_time < timestamptz '2026-03-01 00:00:00+00';

EXPLAIN (ANALYZE, BUFFERS, SETTINGS)
SELECT event_id FROM ch039.events WHERE tenant_id=42;
```

The first query can prune to February and still choose a sequential scan because the full month qualifies. The second lacks a time bound. Tenant 42 has rows in all three leaves, so the full-result query needs all three. A local index can reduce the work within each leaf. Projecting IDs makes root Actual Rows directly comparable with qualifying events. With count(*), the final aggregate would emit one row.

## 4. Prepared statements and plan caching

A custom plan can use current bind values when planning. A generic plan is reusable and can prune at execution. For a parameterized statement in PostgreSQL 18 auto mode, the first five executions normally use custom plans. PostgreSQL then compares their average estimated cost with the generic alternative. This cost comparison does not measure client latency.

The plan_cache_mode setting applies when executing a cached statement. Use one session and one prepared statement. Run this block inside the open fixture transaction. Record SHOW plan_cache_mode before the comparison. Rolling back to the savepoint restores the previous mode even when the session started with a forced plan. The prepared statement belongs to the session, so deallocate it explicitly.

~~~sql
SHOW plan_cache_mode;
PREPARE monthly(timestamptz,timestamptz) AS
SELECT event_id FROM ch039.events WHERE event_time >= $1 AND event_time < $2;

SAVEPOINT monthly_plan_modes;
SET LOCAL plan_cache_mode = force_custom_plan;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF)
EXECUTE monthly('2026-02-01 00:00:00+00','2026-03-01 00:00:00+00');

SET LOCAL plan_cache_mode = force_generic_plan;
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF)
EXECUTE monthly('2026-02-01 00:00:00+00','2026-03-01 00:00:00+00');
EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF)
EXECUTE monthly('2026-01-01 00:00:00+00','2026-02-01 00:00:00+00');

SELECT name, custom_plans, generic_plans
FROM pg_prepared_statements WHERE name='monthly';
ROLLBACK TO SAVEPOINT monthly_plan_modes;
RELEASE SAVEPOINT monthly_plan_modes;
DEALLOCATE monthly;
SHOW plan_cache_mode;
~~~

The counters record how often each kind of plan was chosen in this session. They cannot establish whether pruning occurred. Match the February plans first, then inspect whether January parameters change the executed leaf. A generic plan's first execution can include plan construction. Compare repeated executions under representative parameter distributions before recommending a change. EXPLAIN with GENERIC_PLAN alone shows a hypothetical parameterized plan and cannot be combined with ANALYZE.

## 5. Index design on partitioned tables

A recursive parent `CREATE INDEX` defines a partitioned index, attaches equivalent existing indexes and builds missing ones on leaves. PostgreSQL has no general-purpose global index spanning all partitions. Choose local index key order from workload predicates, selectivity and ORDER BY. Examples:

```sql
CREATE INDEX events_tenant_time_idx ON ch039.events(tenant_id,event_time DESC);

EXPLAIN (ANALYZE, BUFFERS, SETTINGS, TIMING OFF)
SELECT event_id FROM ch039.events
WHERE tenant_id = 42
  AND event_time >= timestamptz '2026-02-01 00:00:00+00'
  AND event_time <  timestamptz '2026-03-01 00:00:00+00'
ORDER BY event_time DESC LIMIT 20;
```

For a before-and-after comparison, run the same bounded SELECT with EXPLAIN before creating the index and again afterward. With tenant_id fixed by equality, this index can supply rows in descending event_time order and may allow an early stop for LIMIT 20. The index lacks event_id, so this projection requires heap access if PostgreSQL chooses that index. For production timestamps with ties, define a deterministic tie-breaker and evaluate the matching key order. The fixture uses distinct timestamps. A time-only query may prefer sequential scans if most rows in the selected month qualify. Avoid creating every conceivable index on every partition: each index adds storage, WAL, write amplification and maintenance cost.

For large existing partition hierarchies, building an index concurrently on the partitioned parent is not generally supported directly. A documented operational pattern is to create an invalid parent index with `ON ONLY`, build matching child indexes concurrently, and attach them; review PostgreSQL 18 restrictions and exact DDL in a change plan.

## 6. Statistics, skew and planning overhead

Autovacuum processes leaves but does not analyze the partitioned parent. Schedule manual parent ANALYZE after substantial membership or distribution changes. By default this samples the hierarchy and recursively processes partitions. ANALYZE ONLY skips recursive child updates. For skewed tenant/date distributions, inspect extended statistics and row estimate errors where applicable.

```sql
ANALYZE ch039.events;

SELECT relid::regclass AS relation, n_live_tup, last_analyze, last_autoanalyze
FROM pg_stat_user_tables
WHERE relid='ch039.events'::regclass
   OR relid IN (SELECT inhrelid FROM pg_inherits
                WHERE inhparent='ch039.events'::regclass);
```

A missing timestamp inside the fixture transaction can reflect statistics publication lag. Compare estimates with actual rows on the same query before and after the refresh. Do not sum inclusive parent and child buffers. Shared reads can be satisfied from the OS cache.

Track `Planning Time`, `Execution Time`, buffers, rows removed by filter, estimated vs actual rows, and leaf count. Too many partitions can increase catalog, lock, memory and planning overhead even when pruning works.

## 7. Production investigation workflow

1. **Baseline:** query text, bind parameter types, plan mode, p50/p95/p99 latency, throughput, CPU/I/O and data distribution.
2. **Inspect:** `EXPLAIN (ANALYZE, BUFFERS, SETTINGS)` on a bounded representative query, mindful that ANALYZE executes the statement.
3. **Confirm pruning:** identify selected partitions, `Subplans Removed`, `never executed` nodes and loops.
4. **Check access paths:** local index definitions, index-only scan visibility, heap fetches and selectivity.
5. **Check statistics:** parent/leaf ANALYZE age, estimates, skew and prepared plan behavior.
6. **Change one variable:** predicate, index or stats, with rollback and storage/WAL budget.
7. **Validate:** compare plans and production-like latency over representative load, including ingest and replica impact.

Avoid forcing planner settings globally or adding indexes without measured benefit.

## 8. Troubleshooting matrix

| Symptom | Evidence | Investigation |
|---|---|---|
| Every partition scanned | Predicate omits key or hides bounds | Rewrite to direct typed key range |
| Generic plan looks broad | Subplans Removed / loops | Verify execution-time pruning |
| Pruning succeeds but slow | Buffers and actual rows | Index/selectivity/heap I/O |
| Estimates far from actual | ANALYZE timestamps, distributions | Parent and leaf stats |
| High planning latency | Many leaf partitions, Planning Time | Revisit granularity and query design |
| Index not used | Selectivity, sort, cost, stats | Benchmark alternatives, avoid forced scans |

## 9. Lab and acceptance

[Chapter 039 lab](../labs/039-partition-pruning-indexes-and-query-performance-lab.md) compares bounded/unbounded predicates, local index behavior, forced generic/custom plans, and statistics refresh. It does not alter production planner settings.

**Pass:** explain plan-time vs execution-time pruning, capture actual child scans and buffers, compare local index paths, and justify a safe optimization with a rollback plan. [PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

## Official references

- [SET LOCAL and savepoint rollback](https://www.postgresql.org/docs/18/sql-set.html)

- [Partition pruning](https://www.postgresql.org/docs/18/ddl-partitioning.html)
- [EXPLAIN](https://www.postgresql.org/docs/18/sql-explain.html)
- [Planner configuration](https://www.postgresql.org/docs/18/runtime-config-query.html)
- [PREPARE](https://www.postgresql.org/docs/18/sql-prepare.html)
- [Statistics](https://www.postgresql.org/docs/18/planner-stats.html)

- [ANALYZE](https://www.postgresql.org/docs/18/sql-analyze.html)
- [Partitioned index creation](https://www.postgresql.org/docs/18/sql-createindex.html)
- [Prepared statement counters](https://www.postgresql.org/docs/18/view-pg-prepared-statements.html)
- [Partition tree functions](https://www.postgresql.org/docs/18/functions-admin.html)

### Additional primary sources

- [PostgreSQL 18 · pg_stat_user_tables](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PostgreSQL 18 · pg_inherits](https://www.postgresql.org/docs/18/catalog-pg-inherits.html)

[Previous · 038](038-table-partitioning-fundamentals-and-operational-tradeoffs.md) · [Course index](../README.md) · [Lab 039](../labs/039-partition-pruning-indexes-and-query-performance-lab.md) · [Next · 040 — Partition Lifecycle, Retention and Recovery Project](040-partition-lifecycle-retention-and-recovery-project.md)
