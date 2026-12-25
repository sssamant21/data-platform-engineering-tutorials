# Chapter 038 — Table Partitioning Fundamentals and Operational Tradeoffs

**Audience:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18

## 1. Learning outcomes

Choose between range, list and hash declarative partitioning; explain partition pruning, local indexes, partition keys, constraints, retention and operational tradeoffs; validate pruning with EXPLAIN; design safe partition creation and retirement.

## 2. Architecture

A partitioned parent defines the logical table. Storage-bearing leaf partitions hold actual rows; routing uses partition bounds. The parent does not store ordinary heap rows. PostgreSQL supports RANGE (time windows), LIST (categories/regions), and HASH (hash remainder of a key). RANGE and LIST can have a DEFAULT partition that receives unmatched values. HASH has no DEFAULT partition.

```text
events (partitioned parent, RANGE(event_time))
   ├── events_2026_01  [2026-01-01, 2026-02-01)
   ├── events_2026_02  [2026-02-01, 2026-03-01)
   └── events_2026_03  [2026-03-01, 2026-04-01)
```

Each RANGE interval includes its lower bound and excludes its upper bound. Midnight UTC on February 1 therefore belongs to February. Use explicit offsets for timestamptz boundaries and decide whether retention follows UTC or a local business calendar. A missing partition causes inserts outside available bounds to fail unless a suitable DEFAULT partition exists.

## 3. Choosing a strategy

| Strategy | Good fit | Operational caution |
|---|---|---|
| RANGE | Event timestamps, time-series retention | Pre-create future partitions; handle late data and timezone boundaries |
| LIST | Bounded categories or tenant groups | Skew and category growth |
| HASH | Distribute many distinct keys by hash remainder | A hot key stays on one leaf. Calendar retention and modulus changes require extra planning. |

Partitioning is not a universal performance improvement. Benefits depend on pruning, retention, per-partition maintenance and workload shape. Too many tiny partitions increase planning, catalog, autovacuum and operational overhead. Partitioning does not distribute load across servers by itself.

For an event stream with monthly retention and tenant-scoped searches, monthly RANGE partitions and a local tenant/time index solve different problems. A time predicate can eliminate whole months. A tenant-only lookup may still visit every month. Estimate the number of leaves the common queries touch and compare planning time against an unpartitioned baseline.

## 4. Range partition DDL

The example assumes an empty telemetry schema. Use the separate lab for a populated example.

```sql
CREATE TABLE telemetry.events (
  event_id bigint NOT NULL,
  event_time timestamptz NOT NULL,
  tenant_id integer NOT NULL,
  payload text NOT NULL,
  PRIMARY KEY (event_id, event_time)
) PARTITION BY RANGE (event_time);

CREATE TABLE telemetry.events_2026_01 PARTITION OF telemetry.events
  FOR VALUES FROM ('2026-01-01 00:00:00+00') TO ('2026-02-01 00:00:00+00');
CREATE TABLE telemetry.events_2026_02 PARTITION OF telemetry.events
  FOR VALUES FROM ('2026-02-01 00:00:00+00') TO ('2026-03-01 00:00:00+00');
CREATE TABLE telemetry.events_2026_03 PARTITION OF telemetry.events
  FOR VALUES FROM ('2026-03-01 00:00:00+00') TO ('2026-04-01 00:00:00+00');
CREATE INDEX events_tenant_time_idx ON telemetry.events (tenant_id, event_time);
```

The primary key enforces uniqueness of the pair. Two rows with the same event_id and different timestamps are allowed. If the application requires globally unique event IDs, resolve that contract before choosing the key. A parent PRIMARY KEY or UNIQUE constraint must include every partition-key column, and the partition key cannot contain expressions or function calls for that constraint.

Updating event_time across a bound can move a row between partitions. The destination must accept the row. A concurrent update or delete can encounter serialization failure during movement. Test the application's transaction retry behavior.

Parent indexes describe a hierarchy of physical child indexes. A concurrent index build directly on a partitioned parent is unsupported in PostgreSQL 18. On a busy existing hierarchy, plan matching concurrent leaf builds and attach the resulting indexes to a parent index created with ON ONLY. Verify attachment and parent validity after all leaves are covered.

## 5. Pruning and query plans

```sql
EXPLAIN (ANALYZE, BUFFERS)
SELECT count(*) FROM telemetry.events
WHERE event_time >= timestamptz '2026-02-01 00:00:00+00'
  AND event_time < timestamptz '2026-03-01 00:00:00+00';
```

For this count query, the aggregate returns one output row even when thousands of events qualify. Inspect the underlying scans. The lab projects event IDs so the root row count also reflects matching events.

| Pruning stage | Evidence to inspect |
|---|---|
| Planning | A constant range can eliminate unrelated leaf paths from the plan. |
| Executor initialization | Values supplied at startup can remove subplans. Check `Subplans Removed`. |
| During execution | Changing parameters can prune different leaves across loops. Inspect child loop counts and branches that never execute. |

A never-executed branch can have other causes, including an early stop. Compare an unbounded control with the same projection. A sequential scan of February alone is consistent with successful pruning. Partition bounds determine eligibility, while local indexes influence access within surviving leaves. Check enable_partition_pruning and use compatible types. Wrapping the partition key in a function can obscure a usable bound.

## 6. Indexes, statistics and autovacuum

Each leaf partition has separate physical storage, indexes and vacuum activity. Query `pg_stat_user_tables` and `pg_stat_user_indexes` at leaf level. Autovacuum processes individual leaves. Schedule manual ANALYZE of the partitioned parent after bulk loads or major changes to partition membership to refresh inherited statistics. Review local index sizes and per-partition autovacuum settings; excessive partition counts can increase maintenance overhead.

```sql
SELECT parentrelid, relid, level, isleaf
FROM pg_partition_tree('telemetry.events'::regclass) ORDER BY level, relid;

SELECT relid::regclass, n_live_tup, n_dead_tup, last_autovacuum
FROM pg_stat_user_tables
WHERE relid IN (SELECT relid FROM pg_partition_tree('telemetry.events'::regclass) WHERE isleaf);
```

## 7. Partition lifecycle and retention

Pre-create future partitions before ingest; detect missing partitions and unexpected DEFAULT growth. Prefer partition detach/drop for whole-period retention rather than enormous DELETE batches, after verifying legal retention, backups, replication, downstream consumers and foreign-key dependencies.

| Operation | Lock and recovery considerations |
|---|---|
| CREATE TABLE ... PARTITION OF | Takes ACCESS EXCLUSIVE on the parent. Pre-create outside peak traffic. |
| ATTACH PARTITION | Takes SHARE UPDATE EXCLUSIVE on the parent and ACCESS EXCLUSIVE on the candidate and any default partition. Validated matching CHECK constraints can avoid validation scans. |
| Ordinary DETACH PARTITION | Takes ACCESS EXCLUSIVE on the parent. A detached leaf retains its data as a separate table. Its indexes detach from the parent indexes, and PostgreSQL removes trigger clones inherited from the parent. Review direct writes to that table before allowing them. |
| DETACH PARTITION ... CONCURRENTLY | Uses two transactions with reduced parent locking. The final step still needs ACCESS EXCLUSIVE on the leaf. It cannot run in a transaction block or with a default partition. |

Detach also takes SHARE locks on tables with foreign keys referencing the partitioned table. Include their writers in the lock-impact review. Only one partition per parent can be pending detach at a time.

Before attaching a new range, check the default partition for conflicting rows. Plan a controlled migration for any matches. A validated exclusion check on the default can avoid scanning it. During a detach gap, late writes may fail or land in a default partition. Reconcile them before reattachment.

For an interrupted concurrent detach, check `pg_inherits.inhdetachpending` for the intended parent and child. After verifying the operation and locks, use DETACH PARTITION ... FINALIZE to complete a pending detach. FINALIZE completes removal from the hierarchy. Restoring membership requires an explicit attach. Dropping a detached table destroys data and requires a separate retention and recovery decision.

## 8. Production change runbook

1. Baseline table sizes, workload filters, query plans, WAL, replicas and retention obligations.
2. Choose partition key and granularity from query patterns, ingestion rate and retention.
3. Verify unique/foreign-key semantics, update behavior when partition key changes, DEFAULT handling and late-arriving data.
4. Create partitions ahead of time with idempotent automation and alert on future-bound coverage.
5. Roll out queries and ingestion; inspect EXPLAIN pruning, planning time, locks, latency and worker utilization.
6. Retire partitions only after retention, archive, dependencies and replica checks.
7. Document rollback: detach/attach or route adjustments may require locks; dropped data requires restore.

## 9. Lab and acceptance

[Chapter 038 hands-on lab](../labs/038-table-partitioning-fundamentals-and-operational-tradeoffs-lab.md) builds three monthly partitions, inserts synthetic rows, checks partition routing, compares plans and performs a non-destructive detach/reattach exercise in an isolated schema.

**Acceptance:** explain bounds, missing-partition behavior, constraint restrictions, pruning evidence, per-leaf maintenance and safe retention decisions. [PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

## Official references

- [Table partitioning](https://www.postgresql.org/docs/18/ddl-partitioning.html)
- [CREATE TABLE](https://www.postgresql.org/docs/18/sql-createtable.html)
- [ALTER TABLE](https://www.postgresql.org/docs/18/sql-altertable.html)
- [EXPLAIN](https://www.postgresql.org/docs/18/sql-explain.html)

- [ANALYZE and inherited statistics](https://www.postgresql.org/docs/18/sql-analyze.html)
- [Partition tree inspection](https://www.postgresql.org/docs/18/functions-admin.html)
- [Inheritance and pending detach](https://www.postgresql.org/docs/18/catalog-pg-inherits.html)
- [Index creation](https://www.postgresql.org/docs/18/sql-createindex.html)
- [Updates and row movement](https://www.postgresql.org/docs/18/sql-update.html)

### Additional primary sources

- [PostgreSQL 18 · pg_stat_user_indexes, pg_stat_user_tables](https://www.postgresql.org/docs/18/monitoring-stats.html)

[Previous · 037](037-table-and-index-maintenance-strategy.md) · [Course index](../README.md) · [Lab 038](../labs/038-table-partitioning-fundamentals-and-operational-tradeoffs-lab.md) · [Next · 039 — Partition Pruning, Indexes and Query Performance](039-partition-pruning-indexes-and-query-performance.md)
