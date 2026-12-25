# Chapter 037 — Table and Index Maintenance Strategy

**Audience** — DBRE and SRE teams running PostgreSQL 18. By the end of this chapter, you should be able to justify a maintenance decision, estimate its operational cost and identify evidence that would change your recommendation.

## 1. Start with the symptom

Suppose a batch updates 20,000 orders and deletes another 10,000. A dashboard query slows down, and the table file remains the same size. These observations raise separate questions. Did the planner underestimate the new status? Are obsolete row versions eligible for reuse? Does the filesystem actually need space back? Each answer leads to a different action.

| Evidence | Candidate | What to verify |
|---|---|---|
| Estimates and latency remain acceptable, normal maintenance keeps up | Observe | Check the next workload peak and vacuum cycle |
| A changed distribution causes material estimate errors | ANALYZE | Compare the same predicate, estimates and actual rows before and after |
| Eligible dead versions accumulate or freezing needs attention | Plain VACUUM, optionally with ANALYZE | Check retained horizons, progress, reusable space and age |
| A particular index has verified waste or needs repair | Evaluate targeted REINDEX | Confirm scope, constraints, supported mode, storage and replication capacity |
| Reusable space will stay idle and must return to the filesystem | Evaluate VACUUM FULL | Quantify recoverable bytes and assess rewrite downtime |
| Repeated range reads visit scattered heap pages and physical ordering helps in a representative test | Evaluate CLUSTER | Verify the ordering index, expected locality benefit and how long it will last |

A large relation alone cannot establish bloat. If freeze safety is threatened, prioritize the [wraparound runbook](036-autovacuum-tuning-freeze-and-wraparound-incident-response.md) before routine optimization.

## 2. Establish a comparable baseline

Record the database, node, time, server start, workload parameters, application latency objective and current error rate. In the following read-only examples, substitute a reviewed, schema-qualified target. For partitioned tables inspect the leaf relations and account for parent-level statistics separately.

~~~sql
SELECT clock_timestamp() AS sampled_at, current_database(), pg_postmaster_start_time(),
       d.stats_reset AS database_reset, c.oid AS table_oid, c.reloptions, c.reltuples, s.n_live_tup, s.n_dead_tup,
       s.n_mod_since_analyze, s.last_analyze, s.last_autoanalyze,
       s.last_vacuum, s.last_autovacuum, age(c.relfrozenxid) AS xid_age,
       mxid_age(c.relminmxid) AS mxid_age,
       pg_relation_size(c.oid) AS heap_main_bytes,
       pg_indexes_size(c.oid) AS index_bytes,
       pg_total_relation_size(c.oid) AS total_bytes
FROM pg_class c JOIN pg_stat_all_tables s ON s.relid=c.oid
JOIN pg_database db ON db.datname=current_database()
JOIN pg_stat_database d ON d.datid=db.oid
WHERE c.oid='ch037.orders'::regclass;

SELECT i.indexrelid AS index_oid, i.indisvalid, i.indisready, i.indislive,
       i.indisprimary, i.indisunique, i.indisreplident,
       EXISTS (SELECT FROM pg_constraint k WHERE k.conindid=i.indexrelid) AS constraint_link,
       pg_relation_size(i.indexrelid) AS index_main_bytes,
       pg_get_indexdef(i.indexrelid) AS definition
FROM pg_index i WHERE i.indrelid='ch037.orders'::regclass;
~~~

Total bytes already include indexes and auxiliary storage. The heap figure covers only the main fork. For a partitioned parent these size functions do not sum the leaf files. Inventory each physical leaf once and check its tablespace separately. Dead and live tuple counts are estimates. A NULL database_reset means no reset timestamp is recorded. Check for object-level resets separately. Compare samples in separate transactions and check intervening automatic maintenance, statistics resets and object replacement. A single unused-looking index can still enforce integrity or support a rare query. See [index lifecycle decisions](034-index-bloat-usage-and-lifecycle-decisions.md).

Use EXPLAIN without execution for initial inspection. EXPLAIN ANALYZE runs the statement. Use approved bounded reads in an isolated environment for actual row counts and buffers. Compare the same role, SQL, binds and settings. A LIMIT can stop a scan early, so pair it with a full-result diagnostic when estimating selectivity.

## 3. Match the intervention to the risk

**ANALYZE** samples data to refresh planner statistics. It can change plans even when no storage is reclaimed. If estimates remain poor, investigate skew, expression statistics and correlated predicates before scheduling more maintenance.

**Plain VACUUM** removes eligible obsolete versions and enables space reuse. An old snapshot or retention horizon can limit the result. File size may remain unchanged. Plain VACUUM and ANALYZE take SHARE UPDATE EXCLUSIVE, which normally permits application reads and writes but conflicts with some DDL and maintenance. Heap tail truncation can require ACCESS EXCLUSIVE. The lab disables truncation for the example. VACUUM must run outside a transaction block.

**REINDEX** rebuilds an index and leaves the heap layout in place. Regular reindexing blocks writes and its index lock can stall planning and reads. Concurrent reindexing allows ordinary writes while it builds a replacement, waits and swaps identities. Budget temporary overlap, WAL and replica catch-up. Run concurrent reindexing outside a transaction block. Inspect invalid replacements after failure using [Chapter 033](033-index-build-reindex-and-concurrent-maintenance.md).

**VACUUM FULL and CLUSTER** both rewrite the table under ACCESS EXCLUSIVE, blocking ordinary reads and writes. CLUSTER orders rows according to an eligible index once. Later writes can degrade locality. Run ANALYZE afterward. For CLUSTER, an index scan can require extra space roughly equal to the table and its indexes. A sequential scan plus sort can require up to twice the table size plus indexes in temporary space. Budget WAL, retained logs, growth and safety margins separately. Check each affected tablespace and temporary filesystem.

## 4. Plan, observe and recover

1. **Define success.** Choose a measurable outcome such as improved estimated versus actual rows, restoration of a latency objective, adequate maintenance throughput or recovered filesystem capacity.
2. **Set limits.** Agree on a change owner, affected relations, lock wait budget, maintenance window and stop conditions for latency, errors, storage and replica lag. Verify recovery readiness. A waiting exclusive lock can queue later queries behind it.
3. **Observe the correct operation.** In another session use the progress views below. Filter by the current database before resolving relation OIDs. Record PID, backend start, phase, waits and blockers. A completed scan can leave additional phases.
4. **Respond to interruptions.** Stop further DDL, preserve logs and verify backend identity and object state. Cancellation can leave an invalid concurrent index. A committed statistics refresh or rewrite has no instant undo. Plan how to mitigate a changed query plan, restore access paths or recover data under the approved procedure.
5. **Validate and close.** Repeat the baseline queries, check application metrics, verify index definitions and validity, and confirm storage, WAL and replicas have stabilized. Record the next review date and unresolved risks.

| Command | Progress view |
|---|---|
| ANALYZE | pg_stat_progress_analyze |
| Plain VACUUM | pg_stat_progress_vacuum |
| REINDEX | pg_stat_progress_create_index |
| VACUUM FULL or CLUSTER | pg_stat_progress_cluster |

## 5. Apply the decision

Run the [maintenance strategy lab](../labs/037-table-and-index-maintenance-strategy-lab.md). Explain whether the observed estimate error warrants a statistics refresh, what vacuum accomplished and what evidence would justify a rebuild or rewrite. A decision to defer is valid when the evidence is insufficient.

[PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

## PostgreSQL 18 references

- [Routine vacuuming](https://www.postgresql.org/docs/18/routine-vacuuming.html)
- [ANALYZE](https://www.postgresql.org/docs/18/sql-analyze.html)
- [VACUUM](https://www.postgresql.org/docs/18/sql-vacuum.html)
- [REINDEX](https://www.postgresql.org/docs/18/sql-reindex.html)
- [CLUSTER](https://www.postgresql.org/docs/18/sql-cluster.html)
- [Explicit locking](https://www.postgresql.org/docs/18/explicit-locking.html)
- [Statistics views](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [Progress reporting](https://www.postgresql.org/docs/18/progress-reporting.html)
- [Relation size functions](https://www.postgresql.org/docs/18/functions-admin.html)

### Additional primary sources

- [PostgreSQL 18 · pg_postmaster_start_time, pg_get_indexdef](https://www.postgresql.org/docs/18/functions-info.html)
- [PostgreSQL 18 · pg_constraint](https://www.postgresql.org/docs/18/catalog-pg-constraint.html)
- [PostgreSQL 18 · `clock_timestamp`](https://www.postgresql.org/docs/18/functions-datetime.html#FUNCTIONS-DATETIME-TABLE)

[Previous · 036](036-autovacuum-tuning-freeze-and-wraparound-incident-response.md) · [Course index](../README.md) · [Lab 037](../labs/037-table-and-index-maintenance-strategy-lab.md) · [Next · 038 — Table Partitioning Fundamentals and Operational Tradeoffs](038-table-partitioning-fundamentals-and-operational-tradeoffs.md)
