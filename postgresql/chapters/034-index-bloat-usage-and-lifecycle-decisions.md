# Chapter 034 — Index Bloat, Usage and Lifecycle Decisions

**Audience:** DBRE/SRE. **Baseline:** PostgreSQL 18. **Outcome:** distinguish legitimate index growth from waste, interpret usage evidence, and make safe retain/rebuild/consolidate/retire decisions.

## 1. Operational decision framework

Index storage is not automatically bloat. An index can be large because it supports a large table, wide keys, INCLUDE payload, low deduplication opportunities, fillfactor or workload history. Dead entries, page splits and free space may increase size; PostgreSQL's B-tree bottom-up deletion and deduplication can mitigate some churn. **Do not derive a precise bloat percentage from `pg_relation_size` or dead-tuple counts alone.**

A decision requires: (1) query/constraint purpose, (2) usage across a representative window, (3) physical size and growth, (4) write/maintenance cost, (5) dependency and rollback feasibility, and (6) business SLO impact.

| Observation | Interpretation | Next action |
|---|---|---|
| Large index, high-value selective access | Could be healthy | Retain; investigate actual plan and size trend |
| Low `idx_scan` since recent stats reset | Inconclusive | Extend measurement window and inspect constraints |
| Index size rising faster than live rows | Possible churn or wider keys | Inspect workload, page density, updates, vacuum history |
| Duplicative prefix index | Potential consolidation | Compare plans and ORDER BY needs before removing |
| Invalid index | May consume writes/storage without planner use | Inspect constraint/dependency and Chapter 033 recovery |
| Sustained space pressure with verified waste | Candidate for rebuild | Budget temporary disk/WAL, choose safe maintenance mode |

## 2. Read-only inventory and reset-aware usage

```sql
SELECT clock_timestamp() AS sampled_at, pg_postmaster_start_time() AS server_start,
       current_user AS observer, pg_is_in_recovery() AS in_recovery,
       current_database() AS db, datid, stats_reset, current_setting('track_counts') AS tracking
FROM pg_stat_database WHERE datname = current_database();

SELECT s.relid, s.indexrelid, s.schemaname, s.relname AS table_name, s.indexrelname AS index_name,
       s.idx_scan, s.last_idx_scan, s.idx_tup_read, s.idx_tup_fetch,
       pg_relation_filenode(s.indexrelid) AS index_filenode,
       pg_relation_size(s.indexrelid) AS index_main_bytes,
       i.indisvalid, i.indisready, i.indislive, i.indisunique, i.indisprimary,
       i.indisexclusion, i.indisreplident, i.indisclustered,
       EXISTS (SELECT FROM pg_constraint k WHERE k.conindid=s.indexrelid) AS constraint_link,
       pg_get_indexdef(s.indexrelid) AS definition
FROM pg_stat_user_indexes s
JOIN pg_index i ON i.indexrelid = s.indexrelid
ORDER BY pg_relation_size(s.indexrelid) DESC;
```

Interpret these counters at the index level.

| Counter | What changes it | Interpretation |
|---|---|---|
| `idx_scan` | Each index search | One executor node can perform multiple searches. A statement count cannot be inferred. |
| `idx_tup_read` | Index entries retrieved | Includes bitmap index work. Some entries can reference invisible tuples. |
| `idx_tup_fetch` | Live heap rows fetched by simple index scans | Bitmap heap fetches are attributed at table level. Index-only scans can avoid heap fetches. |

For example, a bitmap scan can add 5,000 to an index's read counter and zero to its fetch counter. The difference says nothing by itself about dead entries or reclaimable bytes. Inspect the actual plan before explaining a gap.

### Build a comparable observation window

1. Sample in separate transactions. Record the server or node identity, database and relation OIDs, definition, role, time, tracking state and reset timestamp. Include read replicas separately. Primary counters cannot describe queries run only on a standby.
2. Compare the same physical index across an interval covering business peaks, batch work and rare critical operations. A changed OID starts a new series. Check the physical file number too. Ordinary REINDEX can replace storage while preserving the index OID. Treat a changed filenode as a boundary for physical comparisons even if the counters continue. The last_idx_scan timestamp uses transaction stop time, so it cannot identify the exact instant the scan ran. Investigate restarts and failovers. A clean shutdown can preserve counters.
3. Compute end minus start for monotonic counters. Reject decreases, known resets or mismatched sources. A database reset timestamp alone cannot rule out a single-index reset. A null timestamp is no guarantee of complete history.
4. A fresh transaction or `pg_stat_clear_snapshot()` refreshes the reader's view of published statistics. Other backends may still have pending counts. The observation queries themselves can contribute to usage. Avoid resetting counters to simplify a review.

A zero delta only describes the observed interval. Check application ownership, integrity requirements and standby traffic before classifying an index. `n_dead_tup` estimates dead heap tuples. It cannot establish a specific index's physical waste.

## 3. Physical evidence and bloat diagnostics

```sql
SELECT c.oid::regclass AS relation, pg_relation_size(c.oid) AS heap_main_bytes,
       pg_total_relation_size(c.oid) AS total_relation_bytes
FROM pg_class c
WHERE c.oid = 'ch034.events'::regclass;
```

`pg_relation_size(index)` measures the index's main fork size; `pg_total_relation_size(table)` includes indexes and auxiliary storage. Do not add them together as though they were independent.

For an approved deeper investigation, `pgstattuple` extension functions such as `pgstatindex` (B-tree only) can expose page density, deleted and empty pages. Installation may require privileges and a change process; scans consume I/O and can be expensive. Low leaf density alone is not definitive proof of actionable bloat, particularly with recent splits or configured fillfactor. Review PostgreSQL 18 documentation and measure repeatedly.

The lab restricts search_path to pg_catalog. An unqualified function call can therefore fail even when the extension is installed. Check the installation schema first and substitute its trusted name for public in the second statement. Stop if the first query returns no rows or the schema or privileges are uncertain.

```sql
SELECT extnamespace::regnamespace AS extension_schema
FROM pg_extension WHERE extname = 'pgstattuple';

SELECT * FROM public.pgstatindex('ch034.events_customer_idx'::regclass);
```

A page scan accumulates observations over time, so concurrent changes can affect its result. Compare leaf density against the index's own fillfactor and growth history. A table fillfactor of 80 reserves heap space for updates and says nothing about its B-tree fillfactor. Ordinary VACUUM can make index space reusable while the main file remains the same size. Measure a representative rebuild on an isolated copy to estimate potential savings and peak space demand.

## 4. Why index count affects writes

Every applicable index can add INSERT cost, WAL, storage, checkpoint work, backup volume and maintenance overhead. UPDATEs may need index changes when indexed values change or when HOT update is unavailable; DELETEs leave cleanup work. Excessive indexes can increase vacuum and replication cost. A larger index is not always slower; buffer residency and access patterns matter.

Use `pg_stat_user_tables.n_tup_hot_upd`, `n_tup_upd`, `n_dead_tup`, vacuum timestamps, WAL rate, write latency and representative plans as a correlated picture. A HOT ratio can change for reasons other than index count, including page free space and which columns are updated.

For a comparable interval, divide the change in `n_tup_hot_upd` by the change in `n_tup_upd`. Report the ratio as unavailable when no updates are visible. HOT needs space on the original heap page and no changed columns referenced by non-summarizing indexes. Changing status in the lab updates a B-tree key, while changing only payload can qualify for HOT. A delayed counter update can cross measurement boundaries.

## 5. Safe index retirement

Before removal:

1. Confirm exact index definition, access method, columns, expressions, predicate, INCLUDE payload, ordering and collation.
2. Check `pg_constraint.conindid`, uniqueness, primary key, exclusion and other dependencies. A constraint-backed index must not be treated as an optional performance index.
   Check replica identity, clustering preference, partition attachments and extension ownership. Review foreign-key checks on the referencing table too. They may rely on a performance index without a direct constraint link.
3. Compare all candidate query shapes, including background jobs, rarely used paths, prepared statements and replica workloads. Query statistics are supporting evidence, not a complete workload inventory.
4. Validate that an alternative index really supports the needed filters and ordering; a composite prefix is not automatically interchangeable in both directions.
5. Agree on a rollback plan, saved DDL, disk/WAL budget, observation window and deployment owner.

`DROP INDEX CONCURRENTLY` can reduce write blocking but must be a standalone command; it has restrictions (including no CASCADE and no constraint-backed index removal). It is **not a reversible toggle**: recreating an index takes time and resources. Production removal requires an approved change, with a validated restore definition and realistic recovery time.

## 6. Rebuild versus retain versus redesign

- **Retain:** access path is important, size is proportionate and write costs acceptable.
- **Rebuild:** evidence of reclaimable index waste or index repair need; assess `REINDEX INDEX CONCURRENTLY` restrictions and temporary resource headroom (Chapter 033).
- **Redesign:** wrong key order, over-wide INCLUDE columns, ineffective partial predicate, poor partitioning alignment or redundant indexes; benchmark replacement before removal.
- **Retire:** proven no dependency and low value across a representative workload, with approved rollback.
- **Defer:** insufficient statistics window, unclear standby usage, unknown application owner or inadequate free space.

Avoid automatic thresholds such as “reindex at 20% bloat” or “drop after 30 days without scans.” Choose workload-specific evidence and SLOs.

## 7. Incident runbook and acceptance

**Incident:** disk pressure and index growth. First check disk/replication safety, long transactions, autovacuum progress, index sizes and growth. Do not launch concurrent reindex when free space or WAL retention is insufficient. Escalate to capacity mitigation and controlled maintenance planning.

**Lab** — [Chapter 034 — Index Bloat, Usage and Lifecycle Lab](../labs/034-index-bloat-usage-and-lifecycle-decisions-lab.md) uses a disposable schema to compare index inventory and workload changes, capture statistics and measure a removal and subsequent rebuild with a new index OID. It intentionally does **not** claim a measured bloat percentage.

**Acceptance:** evidence includes sample timestamps and reset identity, definitions/dependencies, plan comparisons, storage deltas, a justified decision per index, and a rollback record. Runtime performance results must be measured on a real PostgreSQL 18 instance.

[PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

## Official PostgreSQL 18 references

- [Monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [Index maintenance](https://www.postgresql.org/docs/18/routine-reindex.html)
- [REINDEX](https://www.postgresql.org/docs/18/sql-reindex.html)
- [DROP INDEX](https://www.postgresql.org/docs/18/sql-dropindex.html)
- [Extension catalog](https://www.postgresql.org/docs/18/catalog-pg-extension.html)
- [pgstattuple](https://www.postgresql.org/docs/18/pgstattuple.html)
- [Heap-only tuples](https://www.postgresql.org/docs/18/storage-hot.html)

- [Index-only scans](https://www.postgresql.org/docs/18/indexes-index-only-scans.html)
- [Relation size functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [Index catalog](https://www.postgresql.org/docs/18/catalog-pg-index.html)
- [CREATE INDEX](https://www.postgresql.org/docs/18/sql-createindex.html)

### Additional primary sources

- [PostgreSQL 18 · pg_postmaster_start_time, pg_get_indexdef](https://www.postgresql.org/docs/18/functions-info.html)
- [PostgreSQL 18 · pg_constraint](https://www.postgresql.org/docs/18/catalog-pg-constraint.html)
- [PostgreSQL 18 · `clock_timestamp`](https://www.postgresql.org/docs/18/functions-datetime.html#FUNCTIONS-DATETIME-TABLE)

[Previous · 033](033-index-build-reindex-and-concurrent-maintenance.md) · [Course index](../README.md) · [Lab 034](../labs/034-index-bloat-usage-and-lifecycle-decisions-lab.md) · [Next · 035 — VACUUM, Autovacuum and Index Cleanup](035-vacuum-autovacuum-and-index-cleanup.md)
