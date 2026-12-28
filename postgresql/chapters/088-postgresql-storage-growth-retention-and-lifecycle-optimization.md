# Chapter 088 — PostgreSQL Storage Growth, Retention and Lifecycle Optimization

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial test results](../REVIEW-081-090.md) · Acceptance pending

## 1. Mission

Forecast, control and safely reclaim PostgreSQL storage while preserving application correctness, retention obligations, backups and disaster recovery. Build on [Chapter 086 — Capacity and FinOps](086-postgresql-capacity-forecasting-cost-optimization-and-finops.md) and [Chapter 087 — Workload and Stress Testing](087-postgresql-workload-forecasting-performance-baselines-and-capacity-stress-testing.md).

**Key distinction:** ordinary `VACUUM` makes dead tuple space reusable within relations; it generally does not return relation-file space to the filesystem. `VACUUM FULL` rewrites the relation, requires an ACCESS EXCLUSIVE lock and temporary free space.

## 2. Storage components

| Measurement | Scope | Planning use |
|---|---|---|
| Relation bytes | Heap, auxiliary forks, TOAST and indexes | Identify growing physical relations |
| Database bytes | Database files across tablespaces | Compare database growth over time |
| Volume usage | Files sharing a mount, including local WAL or spills where colocated | Forecast exhaustion per mount |
| External copies | Replicas, archives, backups and snapshots | Budget recovery capacity and billed storage separately |

`pg_total_relation_size` includes a relation's indexes and TOAST; `pg_relation_size` measures a selected relation fork (main by default). Avoid summing overlapping size functions as if they were independent components.

## 3. Read-only inventory

Use [088 storage inspection SQL](../labs/sql/088-storage-lifecycle-inspect.sql). Key queries:

```sql
SELECT schemaname,relname,
       pg_size_pretty(pg_table_size(relid)) AS table_including_toast,
       pg_size_pretty(pg_indexes_size(relid)) AS indexes,
       pg_size_pretty(pg_total_relation_size(relid)) AS total,
       n_live_tup,n_dead_tup,last_autovacuum
FROM pg_stat_user_tables
ORDER BY pg_total_relation_size(relid) DESC LIMIT 20;
```

`n_live_tup` and `n_dead_tup` are estimates, not exact counts. Collect timestamped samples, including relation size, filesystem free space, WAL size, archive/slot health and statistics resets.

Partitioned parents have no heap of their own. Sum each local physical leaf once, including empty leaves in the inventory. Report foreign storage separately. The inspection ranks the largest 25 objects and filters database size queries by access. A complete inventory requires reconciling omitted databases and collecting every in-scope relation in bounded batches. Even a top-25 query may inspect every relation. The TOAST subset already contributes to table bytes.

## 4. Growth forecasting

Track data growth by tenant, partition, table, index and TOAST. Separate net new business data from churn and maintenance overhead.

```text
Observed net growth per period = (ending used bytes - starting used bytes) / elapsed periods
Forecast used(t) = current used + measured net growth per period × t
Safe usable capacity = provisioned capacity - reserved maintenance/WAL/restore headroom
```

Model linear, compound and step-change scenarios. Reindex, table rewrites and logical migrations can require substantial temporary disk, often before any space is reclaimed. Forecast based on measured growth and the storage tier's scaling lead time.

## 5. MVCC, autovacuum and bloat

UPDATE/DELETE create obsolete row versions. Autovacuum removes dead tuples when safe and advances transaction ID freeze horizons. Long transactions, idle-in-transaction sessions, replication feedback and other retention horizons can delay cleanup.

**Do not disable autovacuum as a storage optimization.** Inspect XID age, table-level vacuum statistics, long-running transactions and `pg_stat_progress_vacuum`. Tune per-table autovacuum thresholds only after measuring write churn and capacity.

A dead row estimate is insufficient to measure bloat. Compare relation growth with live-row growth, transaction horizons and later reuse under comparable inserts. Plain vacuum can truncate empty pages at the end of a table when it obtains the required exclusive lock. Use `VACUUM (TRUNCATE FALSE)` when that truncation attempt is undesirable. The lab uses this option to exclude end-of-file truncation. The post-vacuum counts test data preservation. Demonstrating reuse requires additional inserts and a comparison of relation growth against an equivalent control.

## 6. Reclaim methods and tradeoffs

| Method | What it does | Key risk |
|---|---|---|
| Regular VACUUM | Marks dead tuple space reusable; updates visibility map | I/O and WAL; limited filesystem shrink |
| VACUUM (ANALYZE) | VACUUM plus planner statistics | I/O and lock interaction |
| VACUUM FULL | Rewrites relation, can shrink file | ACCESS EXCLUSIVE lock, large scratch space |
| REINDEX CONCURRENTLY | Rebuilds eligible indexes with reduced write blocking | Additional disk, long runtime, invalid artifacts on failure |
| CLUSTER | Physically rewrites table by index order | Heavy locks and rewrite |
| Partition DROP after retention approval | Removes whole partition files | Destructive; backup/legal hold concerns |
| pg_repack (third-party) | Extension-assisted rewrite with brief exclusive lock phases | Extension support, triggers, disk, operational risk |

Reclaim choice must be justified by a measurable storage or performance benefit. Never blanket-reindex or force VACUUM FULL in production as routine cleanup.

**Before considering pg_repack**, verify that the installed client and extension support your PostgreSQL major version. A full-table repack needs exclusive locks at the beginning and end. In the project’s documented 1.5.3 behavior, lock conflicts can lead to query cancellation after the wait timeout and termination of remaining sessions after twice that interval. For a non-disruptive rehearsal use `--no-kill-backend` with a bounded `--wait-timeout` on a disposable copy. Check for skipped tables and measure lock waits and peak disk use. This option still allows lock waits. Stop if the installed version or conflict policy is unclear.

## 7. Partitioning and retention

Partition large time-series tables when pruning and lifecycle operations justify the complexity. Design partition keys, indexes, constraints, future partition creation, and retention automation before ingest.

For a single date key with a policy that expires events strictly before a cutoff, a finite monthly range [lower, upper) qualifies by age only if upper is at or before the cutoff. A February 1 cutoff includes the entire January partition but excludes February 1 itself. For timestamps, define the business timezone and convert boundaries to actual instants. Never infer eligibility from partition names or the latest observed row. Route default, mixed-policy, unbounded or partially expired partitions to manual review.

Follow these steps for retention.


1. Identify partitions beyond retention and check actual bounds.
2. Verify policy, legal holds, application dependencies and downstream CDC/ETL consumers.
3. Validate backup/archive export and restore ability.
4. Prepare an immutable manifest of approved partitions.
5. Detach/drop only through reviewed DDL with lock and timeout controls.
6. Verify catalog, row visibility, application queries, backups and metrics.

### Detach, recover or delete

Ordinary detach takes ACCESS EXCLUSIVE on the parent. The child retains its rows and storage as a standalone table. Parent reads lose those rows and late inserts may fail or go to a default partition. Before commit, a transaction rollback can undo ordinary detach. After commit, freeze conflicting writes and reconcile late arrivals, bounds, constraints, indexes and dependencies before attempting an approved reattachment. Validate parent queries and routing after recovery.

Concurrent detach reduces the parent lock to SHARE UPDATE EXCLUSIVE but uses two transactions, waits for existing users and requires ACCESS EXCLUSIVE on the child during completion. PostgreSQL 18 disallows this form inside a transaction block or with a default partition. After interruption inspect `pg_inherits.inhdetachpending`. Stop automation and reconcile state before authorizing `FINALIZE`, which completes the detach. It cannot reverse it.

Dropping the table after approval removes its live data at commit. Recover a mistaken committed drop from a verified isolated restore, reconcile subsequent writes and validate before reintroducing data. Recheck holds, consumer approvals, archive integrity and target identity immediately before any action. A changed manifest requires fresh review. Never use CASCADE as a shortcut.

## 8. WAL, archive and replication slots

WAL storage can grow independently of relation data. Monitor `pg_stat_wal`, `pg_stat_archiver`, replication slots, `pg_wal` filesystem utilization and replica replay/receive lag. A stalled logical slot can retain WAL indefinitely when no effective limit applies; `max_slot_wal_keep_size` can limit retention but risks making the slot unusable and requiring consumer recovery.

Never delete WAL files manually or drop a production slot solely to recover disk without evaluating replication, CDC and PITR impact. Archival retention and backup retention are separate policies.

## 9. TOAST, indexes and temporary files

Wide rows can move values to TOAST storage. Measure table size, index size and TOAST contribution before changing schema or compression. Monitor `temp_bytes` deltas and disk headroom; large sorts/hashes may spill under load. Indexes accelerate reads but increase writes, WAL and storage. Remove unused indexes only after workload-wide analysis and dependency checks.

## 10. Capacity and FinOps controls

Track GiB-month of provisioned storage, IOPS/throughput tier, backup/archive/snapshot storage, replica duplication and network transfer. Rightsizing a volume can be difficult or impossible without migration depending on provider. Do not assume logical free space inside PostgreSQL reduces cloud provisioned-storage charges.

Use alert thresholds based on **time-to-full**, peak growth, WAL/slot exposure and maintenance scratch requirements rather than a single fixed percentage.

## 11. Incident response

**Disk nearing full:** capture mount/volume, PostgreSQL relation growth, WAL/slot/archiver, temp files and free space. Stop optional bulk jobs, protect backup/replication, add capacity through approved scaling and resolve the cause. Avoid emergency `VACUUM FULL` when disk is already exhausted.

**Retention failure:** halt destructive steps, preserve manifests, verify affected partitions/backup, notify data owners and initiate restore if needed.

**Unexpected bloat:** inspect autovacuum, long transactions, update churn and indexes; choose a bounded remediation after checking locks and disk.

## 12. Lab and acceptance

Use [Chapter 088 lab](../labs/088-postgresql-storage-growth-retention-and-lifecycle-optimization-lab.md), [inspection SQL](../labs/sql/088-storage-lifecycle-inspect.sql), [retention manifest](../labs/retention/088-partition-retention-manifest.csv), and [acceptance scorecard](../labs/acceptance/088-storage-lifecycle-scorecard.csv).

**PASS requires:** complete size inventory, measured growth, validated reclaim method, approved retention and archive proof, WAL/slot safety, capacity headroom, postchange application tests and rollback/restore evidence. Full lab acceptance remains pending.

## References

- <https://www.postgresql.org/docs/18/functions-admin.html>
- <https://www.postgresql.org/docs/18/sql-altertable.html>
- <https://www.postgresql.org/docs/18/catalog-pg-inherits.html>
- <https://www.postgresql.org/docs/18/view-pg-replication-slots.html>

- <https://www.postgresql.org/docs/18/diskusage.html>
- <https://www.postgresql.org/docs/18/routine-vacuuming.html>
- <https://www.postgresql.org/docs/18/sql-vacuum.html>
- <https://www.postgresql.org/docs/18/ddl-partitioning.html>
- <https://www.postgresql.org/docs/18/monitoring-stats.html>

### Additional primary sources

- [pg_repack project manual · lock conflicts and wait options](https://reorg.github.io/pg_repack/)

[Previous · 087](087-postgresql-workload-forecasting-performance-baselines-and-capacity-stress-testing.md) · [Course index](../README.md) · [Lab 088](../labs/088-postgresql-storage-growth-retention-and-lifecycle-optimization-lab.md) · [Next · 089 — PostgreSQL Cloud Cost Governance, Rightsizing and FinOps Acceptance Project](089-postgresql-cloud-cost-governance-rightsizing-and-finops-acceptance-project.md)
