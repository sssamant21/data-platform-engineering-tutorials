# Chapter 033 — Index Build, Reindex and Concurrent Maintenance

**Audience:** DBRE/SRE. **Baseline:** PostgreSQL 18. **Outcome:** select, execute, observe and recover index maintenance with explicit lock, capacity and rollback controls.

## 1. Decide why maintenance is needed

Identify the specific query regression, index corruption indication, excessive index size, invalid index or change requirement. Collect baseline query plans, relation and index sizes, write rates, replica lag, available disk, WAL volume and transaction age. An index with low scan counts is not automatically redundant. REINDEX is not a routine substitute for VACUUM or a cure for every slow query.

Use this read-only inventory in the target database. Replace the schema filter with the reviewed target. The size covers the main fork of each physical index. Partitioned parents have no index storage of their own.

```sql
SELECT n.nspname, t.relname AS table_name, i.relname AS index_name,
       t.oid AS table_oid, i.oid AS index_oid, pg_get_userbyid(i.relowner) AS owner_name,
       i.relkind, i.relispartition, x.indisunique, x.indisprimary,
       EXISTS (SELECT FROM pg_constraint k WHERE k.conindid=i.oid) AS constraint_link,
       pg_size_pretty(pg_relation_size(i.oid)) AS index_size,
       x.indisvalid, x.indisready, x.indislive,
       pg_get_indexdef(i.oid) AS definition
FROM pg_index x
JOIN pg_class i ON i.oid = x.indexrelid
JOIN pg_class t ON t.oid = x.indrelid
JOIN pg_namespace n ON n.oid = t.relnamespace
WHERE n.nspname = 'public'
ORDER BY pg_relation_size(i.oid) DESC;
```

For the lab inventory, replace `public` with `ch033` while the fixture exists. Check index ownership, constraints, partitioning, dependencies and whether an invalid index still imposes write overhead. Treat catalog state as evidence, not authorization to drop.

Read the flags together. `indisvalid` indicates whether queries may rely on the index. `indisready` controls whether inserts and updates maintain it. A false `indislive` indicates removal is underway. An invalid but ready index can impose write costs. Recheck after active maintenance finishes. A constraint link warrants inspecting the specific constraint and its dependencies.

## 2. Regular CREATE INDEX versus CONCURRENTLY

`CREATE INDEX` normally blocks writes to the target table while building (reads continue). `CREATE INDEX CONCURRENTLY` permits normal INSERT/UPDATE/DELETE activity but typically takes longer, performs multiple scans, and waits for transactions/snapshots at different stages. It can increase CPU, I/O, WAL, disk use and replication lag.

```sql
-- Maintenance window only, with approved write blocking:
CREATE INDEX orders_customer_idx ON ch033.orders (customer_id);

-- Low-write-blocking approach, executed as a standalone statement:
CREATE INDEX CONCURRENTLY orders_created_idx
ON ch033.orders (created_at);
```

`CREATE INDEX CONCURRENTLY` cannot run inside an explicit transaction block or a multi-command transaction wrapper. Concurrent builds cannot be run simultaneously on the same table. A unique concurrent index can begin enforcing uniqueness before the index becomes valid; failures may leave an invalid index that continues enforcing uniqueness. Never assume a failed command means no side effects.

The ordinary build takes SHARE on the table, conflicting with the ROW EXCLUSIVE lock used by writers. Concurrent creation takes SHARE UPDATE EXCLUSIVE, which allows ordinary writes but conflicts with another such lock, including one held by VACUUM or ANALYZE. It registers an initially invalid index, builds and validates it in separate transactions, and may wait for old snapshots before marking it valid.

For a partitioned table, PostgreSQL 18 does not support concurrent creation directly on the parent. Plan concurrent builds on individual partitions, verify equivalent definitions on every leaf, then schedule the parent index creation and attachment with a lock budget. An unmatched partition can require a build during that final step.

## 3. REINDEX choices

```sql
-- Blocks writes; use an approved maintenance window:
REINDEX INDEX ch033.orders_created_idx;

-- Lower-write-blocking replacement, standalone statement:
REINDEX INDEX CONCURRENTLY ch033.orders_created_idx;
```

`REINDEX` rebuilds existing index contents and can help when an index is bloated or must be rebuilt for supported operational reasons. `REINDEX CONCURRENTLY` uses a replacement-and-swap workflow with additional resource and waiting costs; not all index types or contexts support concurrent reindexing. Check PostgreSQL 18 restrictions before applying to system catalogs, partitioned relations, exclusion constraints or specialized index definitions. Reindexing does not rewrite heap tuples or automatically reclaim table bloat.

Regular REINDEX takes ACCESS EXCLUSIVE on the index being rebuilt. Even a read that would use a different index can wait because the planner normally locks every index on the table. Budget for read disruption as well as blocked writes.

Concurrent reindex creates a replacement, validates it, transfers references and swaps names, then retires the original after readers drain. Capture the old OID and definition first. After success, look for a new OID under the original name with the intended definition. Run concurrent reindex outside transaction blocks. System catalogs and exclusion-constraint indexes cannot be rebuilt concurrently. Naming an exclusion index directly in a concurrent reindex raises an error. Concurrent table or database reindexing skips those indexes. For an invalid index, only the INDEX form of REINDEX supports a concurrent rebuild. Check each target individually before marking the work complete. REINDEX INDEX or TABLE on a partitioned target processes partitions in separate transactions and also requires execution outside a transaction block. Verify each partition after interruption.

Prefer the narrowest object scope. `REINDEX TABLE`, `REINDEX SCHEMA` and `REINDEX DATABASE` have broader impact than a single index; assess each target and mode separately. A constraint-backed index needs special care: do not casually DROP it to repair a uniqueness or primary-key problem.

## 4. Progress and blocking visibility

```sql
SELECT p.pid, p.command, p.phase, p.relid::regclass AS table_name,
       NULLIF(p.index_relid, 0::oid)::regclass AS index_name,
       p.blocks_done, p.blocks_total, p.tuples_done, p.tuples_total,
       p.lockers_done, p.lockers_total, p.current_locker_pid,
       a.backend_start, a.wait_event_type, a.wait_event, pg_blocking_pids(p.pid) AS blockers
FROM pg_stat_progress_create_index p
LEFT JOIN pg_stat_activity a USING (pid)
WHERE p.datid = (SELECT oid FROM pg_database WHERE datname=current_database());
```

Filter by database before interpreting relation OIDs. Ordinary CREATE INDEX reports zero for index_relid, shown here as NULL. Read the phase first. During a writer wait, inspect lockers and the current locker PID. During a scan, compare blocks within that phase. During an old-snapshot wait, investigate transaction age. Counters can reset or change meaning between phases. A missing progress row alone cannot establish success. Investigate waits with `pg_blocking_pids(pid)`, `pg_stat_activity`, `pg_locks` and oldest transactions. Avoid killing application backends automatically. Coordinate cancellation with the change owner, then inspect index validity and replacement artifacts.

## 5. Preflight, execution and acceptance

| Stage | DBRE/SRE checkpoint |
|---|---|
| Preflight | Confirm index definition, target table, dependencies, free space, WAL/replica headroom and long transactions |
| Safety | Approved window, query/load baseline, timeouts, operator identity, monitoring and rollback owner |
| Execution | Run one standalone DDL at a time; capture start/end, PID, progress, waits and replica lag |
| Postflight | Check `indisvalid`, `indisready`, plans, write latency, disk/WAL, replication and application errors |
| Recovery | If invalid artifacts remain, inspect exact object identity/dependencies; choose approved retry or removal |

**Capacity:** A rebuild can temporarily require space for the new index while the old one remains; budget additional WAL, temporary files and replication retention. Exact requirements depend on index size, workload, access method and concurrent operations. Do not treat available table free space as sufficient evidence.

**Timeouts:** Set an appropriate `lock_timeout` and `statement_timeout` per change plan. A short `lock_timeout` can intentionally fail a concurrent build while it waits; do not confuse that with a harmless no-op. Confirm `idle_in_transaction_session_timeout` and connection-pool behavior.

## 6. Failure and rollback runbook

1. Stop initiating additional DDL. Record SQLSTATE, PID, logs, target definition and current phase.
2. Check `pg_index.indisvalid/indisready`, `pg_class`, constraint dependencies, `pg_stat_progress_create_index`, and any `_ccnew`/`_ccold` artifacts before acting.
3. For a failed *non-constraint* `CREATE INDEX CONCURRENTLY`, a verified invalid index may be removed with `DROP INDEX CONCURRENTLY` in a standalone statement, then retried after addressing the root cause. Do not drop an index backing a constraint or one still serving a valid access path without approval.
4. For failed `REINDEX CONCURRENTLY`, match OIDs, definitions, constraints and validity against the preflight inventory. An invalid `_ccnew` usually identifies the failed replacement. Verify the original remains usable, remove the confirmed transient object under the approved lock plan and resolve the cause before retrying. An invalid `_ccold` identifies the retired original after a successful swap. Verify the replacement before removing the obsolete object. Numeric suffixes are possible. Stop if identities or dependencies remain ambiguous.
5. Recheck application writes, plans, disk, WAL and replicas. Record rollback outcome and whether the original index remains valid.

A regular DROP INDEX takes ACCESS EXCLUSIVE on the parent table. Concurrent drop accepts one index at a time, outside a transaction block, without CASCADE. It cannot remove partitioned parent indexes or indexes supporting primary-key or unique constraints. A committed concurrent operation has no single transaction to roll back. Recovery depends on the surviving objects.

**Cancellation** — `pg_cancel_backend` can interrupt a running build, but cancellation does not guarantee automatic cleanup of all invalid artifacts. Avoid `pg_terminate_backend` unless escalation is approved and session identity is verified.

## 7. Hands-on lab and acceptance

Run [Chapter 033 lab](../labs/033-index-build-reindex-and-concurrent-maintenance-lab.md) on a disposable PostgreSQL 18 database. It exercises ordinary and concurrent builds, concurrent reindex, a deliberately failed unique concurrent build, safe invalid-index cleanup and final schema removal.

Acceptance evidence: baseline and final definitions, progress observations, exact failure SQLSTATE, invalid-index inspection, verified cleanup, correct query results and recorded operational risk assessment. Progress sampling requires a second session while the runner is active. Record a missed observation explicitly. Timing and blocking vary with host workload, and a short lab may complete before progress polling catches it.

[PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

## Official PostgreSQL 18 references

- [CREATE INDEX](https://www.postgresql.org/docs/18/sql-createindex.html)
- [REINDEX](https://www.postgresql.org/docs/18/sql-reindex.html)
- [DROP INDEX](https://www.postgresql.org/docs/18/sql-dropindex.html)
- [Index build progress](https://www.postgresql.org/docs/18/progress-reporting.html#CREATE-INDEX-PROGRESS-REPORTING)
- [Monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)

- [Index catalog flags](https://www.postgresql.org/docs/18/catalog-pg-index.html)
- [Table lock conflicts](https://www.postgresql.org/docs/18/explicit-locking.html)
- [psql error handling](https://www.postgresql.org/docs/18/app-psql.html)
- [SQLSTATE error codes](https://www.postgresql.org/docs/18/errcodes-appendix.html)

### Additional primary sources

- [PostgreSQL 18 · pg_cancel_backend, pg_terminate_backend, pg_relation_size, pg_size_pretty](https://www.postgresql.org/docs/18/functions-admin.html)
- [PostgreSQL 18 · pg_blocking_pids, pg_get_indexdef, pg_get_userbyid](https://www.postgresql.org/docs/18/functions-info.html)
- [PostgreSQL 18 · pg_namespace](https://www.postgresql.org/docs/18/catalog-pg-namespace.html)
- [PostgreSQL 18 · pg_constraint](https://www.postgresql.org/docs/18/catalog-pg-constraint.html)
- [PostgreSQL 18 · `lock_timeout`, `statement_timeout`](https://www.postgresql.org/docs/18/runtime-config-client.html#GUC-LOCK-TIMEOUT)

[Previous · 032](032-composite-partial-expression-and-covering-indexes.md) · [Course index](../README.md) · [Lab 033](../labs/033-index-build-reindex-and-concurrent-maintenance-lab.md) · [Next · 034 — Index Bloat, Usage and Lifecycle Decisions](034-index-bloat-usage-and-lifecycle-decisions.md)
