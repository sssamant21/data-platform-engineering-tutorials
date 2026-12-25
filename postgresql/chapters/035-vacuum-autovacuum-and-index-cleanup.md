# Chapter 035 — VACUUM, Autovacuum and Index Cleanup

**Audience:** DBRE/SRE. **Baseline:** PostgreSQL 18. **Outcome:** diagnose dead-tuple accumulation and autovacuum lag, perform bounded maintenance, and preserve transaction-ID safety.

## 1. Why VACUUM exists

PostgreSQL MVCC leaves obsolete row versions after UPDATE and DELETE. Plain `VACUUM` makes reclaimable space available for reuse, updates visibility-map information and may clean dead index entries. It does **not** generally return heap or index space to the filesystem. `VACUUM FULL` rewrites a table, needs an ACCESS EXCLUSIVE lock and extra disk, and is unsuitable as a routine online cleanup.

`VACUUM (ANALYZE)` combines dead-tuple cleanup with planner-statistics refresh. `ANALYZE` alone updates planner statistics but does not remove dead tuples.

VACUUM can be prevented from removing still-visible-to-old-snapshots row versions by long transactions, prepared transactions, replication slots and standby feedback. Distinguish slow vacuum from vacuum that cannot advance its cleanup horizon.

## 2. Read-only triage

```sql
SELECT clock_timestamp() AS sampled_at, datname, age(datfrozenxid) AS xid_age,
       mxid_age(datminmxid) AS multixact_age
FROM pg_database ORDER BY age(datfrozenxid) DESC;

SELECT schemaname, relname, n_live_tup, n_dead_tup,
       last_vacuum, last_autovacuum, vacuum_count, autovacuum_count,
       last_analyze, last_autoanalyze
FROM pg_stat_user_tables ORDER BY n_dead_tup DESC LIMIT 30;

SELECT pid, backend_start, datname, usename, state, xact_start, backend_xid, backend_xmin,
       wait_event_type, wait_event
FROM pg_stat_activity
WHERE pid <> pg_backend_pid() AND (backend_xid IS NOT NULL OR backend_xmin IS NOT NULL
 OR xact_start IS NOT NULL) ORDER BY xact_start NULLS LAST LIMIT 30;

SELECT database, owner, prepared, age(transaction) AS xid_age
FROM pg_prepared_xacts ORDER BY prepared LIMIT 30;

SELECT slot_name, slot_type, database, active, xmin, catalog_xmin, restart_lsn
FROM pg_replication_slots;
SELECT pid, application_name, state, backend_xmin FROM pg_stat_replication;
```

`n_dead_tup` and `n_live_tup` are estimates; `last_autovacuum` being NULL does not prove autovacuum is disabled. Look at table creation, workload, resets, thresholds, partitions and statistics timing. For large partitioned structures inspect each leaf partition, not just the parent.

Use a monitoring role with enough visibility. Transaction start time helps prioritize inspection. Check retained XIDs and snapshot horizons before attributing a delay. A slot's xmin can retain ordinary tuples, catalog_xmin protects catalog rows, and restart_lsn describes WAL retention. A slot can retain WAL without holding back cleanup of the target table. Confirm consumers and recovery impact before intervening.

## 3. Autovacuum trigger and tuning

PostgreSQL 18 evaluates separate triggers. Let N be the estimated row count from `pg_class.reltuples` and U the estimated fraction of heap pages that are not all-frozen, between zero and one. Treat an unknown row estimate as missing evidence in a manual calculation.

| Trigger | Illustrative threshold | Counter to inspect |
|---|---|---|
| Update/delete vacuum | vacuum base + vacuum scale × N, capped by vacuum max unless max is −1 | `n_dead_tup` |
| Insert vacuum | insert base + insert scale × N × U, disabled when insert base is −1 | `n_ins_since_vacuum` |
| Analyze | analyze base + analyze scale × N | `n_mod_since_analyze` |

For example, a base of 1,000 and scale of 0.02 on 100,000 estimated rows gives 3,000 before the cap. A cap of 2,500 reduces that threshold to 2,500. Exceeding the threshold makes a relation eligible. Worker availability, scheduling, conflicting locks and competing work affect start time. Statistics are approximate and can lag. Freeze-driven maintenance has separate triggers.

Inspect the effective server settings and look for per-table overrides. Replace the example target below with the schema-qualified relation under review.

```sql
SELECT name, setting, unit, source
FROM pg_settings
WHERE name IN ('track_counts', 'autovacuum', 'autovacuum_worker_slots',
'autovacuum_vacuum_insert_threshold', 'autovacuum_vacuum_insert_scale_factor', 'autovacuum_vacuum_threshold',
'autovacuum_vacuum_scale_factor', 'autovacuum_vacuum_max_threshold',
'autovacuum_analyze_threshold', 'autovacuum_analyze_scale_factor',
'autovacuum_max_workers', 'autovacuum_naptime',
'autovacuum_vacuum_cost_limit', 'autovacuum_vacuum_cost_delay',
'autovacuum_freeze_max_age','autovacuum_multixact_freeze_max_age',
'vacuum_failsafe_age','vacuum_multixact_failsafe_age')
ORDER BY name;

SELECT c.oid AS table_oid, c.oid::regclass AS target, c.reltuples, c.relpages, c.relallfrozen, c.reloptions,
       s.n_dead_tup, s.n_ins_since_vacuum, s.n_mod_since_analyze
FROM pg_class c JOIN pg_stat_user_tables s ON s.relid=c.oid
WHERE c.oid='app.orders'::regclass;
```

Record the previous reloptions before changing anything. RESET restores inherited settings only for options that originally had no table override. Restore any pre-existing explicit values with SET. Verify the resulting reloptions and monitor several maintenance cycles. The following example assumes neither option was previously set.

```sql
ALTER TABLE app.orders SET (
  autovacuum_vacuum_scale_factor = 0.02,
  autovacuum_vacuum_threshold = 1000
);
-- Only if both settings were inherited before this change, after approval:
-- ALTER TABLE app.orders RESET
-- (autovacuum_vacuum_scale_factor, autovacuum_vacuum_threshold);
```

These are illustrative, **not universal recommendations**. Model actual update/delete rates, relation size, I/O headroom, vacuum duration and worker concurrency. Too-aggressive settings can overload disks; too-relaxed settings can increase dead tuples and wraparound risk. Autovacuum can launch anti-wraparound work even if ordinary autovacuum is disabled; do not attempt to disable anti-wraparound protection.

## 4. Index cleanup and VACUUM options

AUTO lets VACUUM skip index vacuuming when little would be gained. ON requests conservative cleanup whenever dead tuples exist. OFF skips index vacuuming and can leave dead references and heap line pointers for future work. Repeatedly skipping cleanup can increase maintenance debt. **The wraparound failsafe skips index vacuuming even with ON** so it can prioritize freezing. Leave AUTO in place for routine work unless measurements justify a change.

Plain VACUUM can truncate completely empty pages at the end of a heap. That step needs ACCESS EXCLUSIVE. The example and lab use TRUNCATE FALSE to avoid the truncation lock and isolate reusable-space behavior. Run VACUUM outside a transaction block.

```sql
VACUUM (VERBOSE, ANALYZE, INDEX_CLEANUP AUTO, TRUNCATE FALSE) app.orders;
```

Reserve `VACUUM (DISABLE_PAGE_SKIPPING)` for suspected visibility-map corruption after investigation. `VACUUM FULL` rewrites the table and requires a separately approved outage/lock and storage budget. For index-specific rebuild decisions see Chapters 033–034.

## 5. Progress, blocking and I/O impact

```sql
SELECT p.pid, p.relid::regclass AS relation, p.phase,
       p.heap_blks_total, p.heap_blks_scanned, p.heap_blks_vacuumed,
       p.index_vacuum_count, p.num_dead_item_ids, p.dead_tuple_bytes,
       p.max_dead_tuple_bytes, p.indexes_processed, p.indexes_total,
       a.wait_event_type, a.wait_event
FROM pg_stat_progress_vacuum p
LEFT JOIN pg_stat_activity a USING (pid)
WHERE p.datid=(SELECT oid FROM pg_database WHERE datname=current_database());
```

Filter by database before interpreting relation OIDs. Heap blocks scanned includes skipped blocks. The dead item count tracks the current cycle, while index_vacuum_count records completed index vacuum cycles. Limited memory can require several cycles. Index processing counters apply during index vacuuming or cleanup. A completed heap scan can still leave index work. VACUUM FULL appears in `pg_stat_progress_cluster`. Also monitor WAL generation, disk latency, replica lag, oldest snapshots, autovacuum worker utilization and the visibility map. A regular VACUUM normally coexists with DML, but it still consumes resources and takes locks that can conflict with DDL.

## 6. Freeze and wraparound risk

Vacuum freezes eligible old tuple transaction IDs and removes or replaces aging multixact references as needed. An all-visible page may still require freezing. A routine vacuum can finish without advancing the table freeze horizon. Track `age(datfrozenxid)` and `mxid_age(datminmxid)`, compare against configured thresholds, and investigate tables with old `relfrozenxid`/`relminmxid`. If approaching anti-wraparound limits, prioritize preservation of data availability, identify blockers and follow an approved incident runbook. Do not indiscriminately terminate sessions or change freeze settings.

Read-only table-age inspection:

```sql
SELECT n.nspname, c.relname, age(c.relfrozenxid) AS xid_age,
       mxid_age(c.relminmxid) AS mxid_age
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE c.relkind IN ('r','m','t')
ORDER BY age(c.relfrozenxid) DESC LIMIT 30;
-- Repeat with ORDER BY mxid_age(c.relminmxid) DESC LIMIT 30
-- to find multixact risks outside the oldest XID group.
```

## 7. Production incident runbook

1. **Observe:** capture incident window, application SLOs, table sizes, dead-tuple estimates, XID/multixact age, vacuum progress and wait events.
2. **Classify:** insufficient autovacuum cadence, resource starvation, blocked cleanup horizon, excessive indexes, large transaction bursts, or anti-wraparound urgency.
3. **Protect:** confirm free disk/WAL, replica health, backup/recovery status and maintenance window.
4. **Mitigate:** address root blockers with owner approval; use targeted plain VACUUM/ANALYZE when justified; avoid defaulting to VACUUM FULL or REINDEX.
5. **Validate:** compare dead tuples, progress, age, query plans, write latency, disk/WAL and replica lag over a meaningful window.
6. **Prevent:** document per-table threshold rationale, monitor worker saturation and long-running transactions, and establish alert thresholds with headroom.

## 8. Hands-on lab

[Chapter 035 lab](../labs/035-vacuum-autovacuum-and-index-cleanup-lab.md) creates a disposable table, generates bounded churn, records autovacuum settings, runs a targeted VACUUM with automatic index cleanup, restores the initial table options and removes the fixture. An optional second session observes progress. It cannot reliably force autovacuum to run on demand or demonstrate real wraparound risk; those require separately designed environments.

**Acceptance:** explain VACUUM versus VACUUM FULL; capture before/after dead-tuple estimates and sizes; identify long-snapshot risk; document safe per-table threshold rollback; verify cleanup. [PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

## PostgreSQL 18 references

- [Routine vacuuming](https://www.postgresql.org/docs/18/routine-vacuuming.html)
- [VACUUM](https://www.postgresql.org/docs/18/sql-vacuum.html)
- [Progress reporting](https://www.postgresql.org/docs/18/progress-reporting.html)
- [Observation clock](https://www.postgresql.org/docs/18/functions-datetime.html#FUNCTIONS-DATETIME-TABLE)
- [Monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [Storage HOT](https://www.postgresql.org/docs/18/storage-hot.html)

- [Vacuum settings and failsafes](https://www.postgresql.org/docs/18/runtime-config-vacuum.html)
- [Replication slot horizons](https://www.postgresql.org/docs/18/view-pg-replication-slots.html)
- [Prepared transactions](https://www.postgresql.org/docs/18/view-pg-prepared-xacts.html)
- [Table storage parameters](https://www.postgresql.org/docs/18/sql-createtable.html)

### Additional primary sources

- [PostgreSQL 18 · pg_namespace](https://www.postgresql.org/docs/18/catalog-pg-namespace.html)
- [PostgreSQL 18 · pg_settings](https://www.postgresql.org/docs/18/view-pg-settings.html)
- [PostgreSQL 18 · `current_database`](https://www.postgresql.org/docs/18/functions-info.html#FUNCTIONS-INFO-SESSION-TABLE)

[Previous · 034](034-index-bloat-usage-and-lifecycle-decisions.md) · [Course index](../README.md) · [Lab 035](../labs/035-vacuum-autovacuum-and-index-cleanup-lab.md) · [Next · 036 — Autovacuum Tuning, Freeze and Wraparound Incident Response](036-autovacuum-tuning-freeze-and-wraparound-incident-response.md)
