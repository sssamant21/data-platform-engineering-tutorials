# Chapter 036 — Autovacuum Tuning, Freeze and Wraparound Incident Response

**Audience:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18

## 1. Operational mission

Prevent vacuum starvation and transaction-ID/multixact wraparound while preserving query latency, write throughput and replication health. Learn to calculate vacuum triggers, diagnose workers and cleanup horizons, tune per-table settings, monitor freeze age, and respond safely to anti-wraparound emergencies.

**Critical:** Wraparound protection is a data-integrity safeguard, not a tuning option. Never disable anti-wraparound protection or deliberately age a production database to test it.

## 2. Vacuum triggers and statistics

Ordinary dead-tuple autovacuum thresholds are influenced by `autovacuum_vacuum_threshold`, `autovacuum_vacuum_scale_factor`, and `autovacuum_vacuum_max_threshold` (when applicable). The trigger uses estimated relation size and change counters; actual behavior also includes insert-triggered vacuum and freeze-driven work. `ANALYZE` has its own thresholds. Read effective settings and table reloptions before calculating a candidate trigger.

```sql
SELECT name, setting, unit, source
FROM pg_settings
WHERE name LIKE 'autovacuum%' OR name IN
('track_counts','vacuum_failsafe_age','vacuum_multixact_failsafe_age','vacuum_freeze_min_age','vacuum_freeze_table_age',
 'vacuum_multixact_freeze_min_age','vacuum_multixact_freeze_table_age')
ORDER BY name;

SELECT n.nspname, c.relname, c.reltuples::bigint AS estimated_rows, c.reloptions,
       s.n_dead_tup, s.n_ins_since_vacuum, s.n_mod_since_analyze,
       s.last_autovacuum, s.autovacuum_count
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
LEFT JOIN pg_stat_all_tables s ON s.relid=c.oid
WHERE c.relkind='r' AND n.nspname NOT IN ('pg_catalog','information_schema')
ORDER BY s.n_dead_tup DESC NULLS LAST LIMIT 30;
```

A simple **illustrative** threshold for a table with 10 million estimated rows, fixed threshold 1,000 and scale factor 0.02 is approximately 201,000 dead tuples, subject to configured maximums and other triggers. Do not equate this estimate with exact scheduling or worker start time.

For the update/delete trigger, multiply estimated rows by the effective scale factor and add the effective base. Apply the maximum only when enabled (−1 disables the cap). With a 150,000 cap, the example becomes 150,000. Each setting can have a separate override. Exceeding the threshold establishes eligibility. Scheduling, competing work and I/O determine when cleanup finishes.

Compare the time needed to clear a backlog with the rate at which it grows. For example, 201,000 dead tuples at 1,000 new dead tuples per second would accumulate in roughly 201 seconds from zero if none were reclaimed. If a cycle takes eight minutes, measure sustained cleanup capacity before lowering the threshold further. This arithmetic cannot predict the freeze deadline. Insert-triggered vacuum uses a separate threshold incorporating the unfrozen page fraction. See [Chapter 035](035-vacuum-autovacuum-and-index-cleanup.md) for the three trigger formulas.

## 3. Worker concurrency and I/O

Autovacuum workers share server resources with application queries. Review `autovacuum_max_workers`, `autovacuum_worker_slots`, `autovacuum_naptime`, cost delay/limit, per-table storage parameters, CPU and disk headroom. In PostgreSQL 18, the smaller of max workers and worker slots bounds worker concurrency. Changing autovacuum_worker_slots requires a restart. In PostgreSQL 18, autovacuum_max_workers can change on configuration reload. Raising it above the allocated slots cannot increase concurrency beyond those slots. Check pending_restart in pg_settings before counting a planned change as active. Naptime controls the minimum interval between rounds on a database. It gives no deadline for a particular table.

```sql
SELECT name, setting, context, pending_restart FROM pg_settings
WHERE name IN ('autovacuum_worker_slots','autovacuum_max_workers');
SELECT pid, datname, backend_start, query_start, wait_event_type, wait_event,
       pg_blocking_pids(pid) AS blockers
FROM pg_stat_activity WHERE backend_type='autovacuum worker';
```

Compare repeated samples with autovacuum logs. Workers may be analyzing tables or waiting on locks. Count alone cannot establish saturation.

Tuning matrix:

| Signal | Potential issue | Investigation |
|---|---|---|
| Dead tuples rise across many tables | Worker saturation or slow vacuum | Active workers, I/O, autovacuum logs |
| One high-churn table grows | Per-table threshold too high | Estimate trigger, update rate, duration |
| Workers run but make little progress | Old snapshots or I/O bottleneck | Backend xmin, replication slots, standby feedback |
| Replication lag increases during vacuum | WAL/IO contention | WAL generation, replay lag, slots |
| Freeze age grows steadily | Vacuum cannot keep up or is blocked | Database and relation ages, anti-wraparound status |

Do not globally increase concurrency or remove cost delays without testing; higher worker counts can amplify storage contention.

## 4. Per-table change with rollback

```sql
-- Capture this result before changing any options. Retain the OID and the full list.
SELECT c.oid, c.reloptions
FROM pg_class AS c WHERE c.oid = 'app.events'::regclass;
```

For example, apply these settings only after reviewing capacity, churn and lock impact. Run the change separately from rollback.

```sql
ALTER TABLE app.events SET (
  autovacuum_vacuum_threshold = 1000,
  autovacuum_vacuum_scale_factor = 0.02,
  autovacuum_analyze_scale_factor = 0.01
);

```

**Rollback when all three settings were inherited.** Recheck the OID and current options first. Stop if the target or settings have changed unexpectedly. When an original value was explicit, restore that value with SET and reset only the previously inherited options.

```sql
ALTER TABLE app.events RESET (
  autovacuum_vacuum_threshold,
  autovacuum_vacuum_scale_factor,
  autovacuum_analyze_scale_factor
);
```

Repeat the inventory query and compare each option with its recorded state. In the [lab run](../REVIEW-031-040.md), the original scale factor was 0.1. Resetting it would have inherited 0.2 and nearly doubled the estimated update/delete threshold from 10,050 to 20,050 rows.

## 5. Freeze and wraparound mechanics

PostgreSQL uses 32-bit transaction IDs with wraparound-safe comparisons and freezing to preserve visibility. The database `datfrozenxid` and table `relfrozenxid` summarize old XID horizons; multixact IDs have a separate lifecycle. `autovacuum_freeze_max_age` and `autovacuum_multixact_freeze_max_age` govern anti-wraparound activity; they are not targets to approach.

```sql
SELECT datname, age(datfrozenxid) AS xid_age,
       mxid_age(datminmxid) AS multixact_age
FROM pg_database
ORDER BY age(datfrozenxid) DESC;

SELECT n.nspname, c.relname, age(c.relfrozenxid) AS xid_age,
       mxid_age(c.relminmxid) AS multixact_age,
       pg_size_pretty(pg_total_relation_size(c.oid)) AS total_size
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE c.relkind IN ('r','m','t')
ORDER BY age(c.relfrozenxid) DESC LIMIT 30;

-- Independently rank MXID age, including catalogs and TOAST.
SELECT datname, mxid_age(datminmxid) AS multixact_age
FROM pg_database ORDER BY multixact_age DESC;
SELECT n.nspname, c.relname, mxid_age(c.relminmxid) AS multixact_age
FROM pg_class c JOIN pg_namespace n ON n.oid=c.relnamespace
WHERE c.relkind IN ('r','m','t')
ORDER BY multixact_age DESC LIMIT 30;
```

Watch both XID and multixact ages, especially during sustained write workloads. Freeze thresholds and age values require interpretation with the server's actual configuration and the PostgreSQL version. Database age can reflect a different relation than the current largest table.

Run relation queries in each affected database. Keep databases with connections disabled in the inventory and escalate access constraints to the platform owner. A catalog or TOAST relation can determine the database horizon. Inspect the parent of an aged TOAST relation. An all-visible heap page can still require freezing.

| Stage | Operational meaning |
|---|---|
| Aggressive scan | Vacuum needs to examine pages that may contain unfrozen IDs. A routine vacuum can finish without advancing the oldest horizon. |
| Anti-wraparound scheduling | A relation reaching the effective freeze maximum can trigger protective maintenance even with ordinary autovacuum disabled. |
| Failsafe | A running vacuum can remove cost delays and skip index cleanup to prioritize freezing. Check XID and multixact failsafe settings separately. |
| XID assignment refused | The cluster refuses transactions that need new XIDs, even in other databases. Read-only transactions that do not need an XID can still run. Use the emergency procedure below and verify the database identified in the logs. |

Multixacts represent groups of transactions, commonly concurrent row lockers. Their members consume separate storage. Heavy row locking can increase multixact pressure even with modest update volume. Track member storage and server warnings alongside age. Do not project multixact exhaustion from the transaction rate.

## 6. Cleanup horizon blockers

```sql
SELECT pid, backend_start, datname, usename, state, xact_start, backend_xid, backend_xmin,
       wait_event_type, wait_event
FROM pg_stat_activity
WHERE pid<>pg_backend_pid() AND (xact_start IS NOT NULL OR backend_xid IS NOT NULL OR backend_xmin IS NOT NULL)
ORDER BY xact_start NULLS LAST LIMIT 40;

SELECT slot_name, slot_type, active, xmin, catalog_xmin,
       restart_lsn, confirmed_flush_lsn
FROM pg_replication_slots;

SELECT database, owner, prepared, age(transaction) AS prepared_xid_age
FROM pg_prepared_xacts ORDER BY prepared;
SELECT pid, application_name, state, backend_xmin
FROM pg_stat_replication WHERE backend_xmin IS NOT NULL;
```

Long-running transactions, prepared transactions, logical slots and hot-standby feedback can retain old row versions or horizons. Inspect `pg_prepared_xacts` and `pg_stat_replication` when relevant. Not every slot blocks vacuum; interpret non-null `xmin`/`catalog_xmin` and retention behavior. Do not drop replication slots, cancel business transactions or disable `hot_standby_feedback` without understanding replication and data-loss consequences.

Slot xmin can retain ordinary row versions. Catalog xmin protects catalog rows. Restart LSN concerns WAL retention. Distinguish a lock wait from an old visibility horizon that leaves tuples in place even when vacuum finishes. Confirm the affected database, transaction owner, consumer state and oldest horizon before proposing intervention.

## 7. Vacuum progress and anti-wraparound evidence

```sql
SELECT p.pid, p.relid::regclass AS relation, p.phase,
       p.heap_blks_total, p.heap_blks_scanned,
       p.heap_blks_vacuumed, p.index_vacuum_count,
       a.backend_start, a.backend_type, a.wait_event_type, a.wait_event,
       pg_blocking_pids(p.pid) AS blockers
FROM pg_stat_progress_vacuum p
LEFT JOIN pg_stat_activity a USING (pid)
WHERE p.datid=(SELECT oid FROM pg_database WHERE datname=current_database());
```

Check autovacuum log messages for wraparound-prevention activity and stalls. A high phase-specific progress count is not proof that freezing has advanced. Correlate age changes after completion and across all at-risk relations.

## 8. Incident severity and runbook

**Warning:** age is trending toward configured freeze thresholds, or autovacuum backlog is rising. **Critical:** anti-wraparound work repeatedly fails, XID/multixact age approaches safety limits, or writes are threatened. Set site-specific thresholds with substantial headroom, not a hardcoded universal percentage.

1. Capture time, server version, `pg_settings`, ages, affected relations, vacuum workers, logs, free disk/WAL, replica health and application symptoms.
2. Identify long snapshots, prepared transactions, replication feedback, slots, resource saturation, locks and vacuum cancellation history.
3. Escalate early. Preserve backups and replication recovery options; prioritize maintaining the ability to write safely.
4. Resolve blockers only with verified session/slot ownership and approval. Prefer bounded targeted maintenance when safe. Protect active anti-wraparound work. The failsafe can remove cost delays during any vacuum.
5. If PostgreSQL refuses new XIDs, engage the database incident lead or managed-service provider immediately. Follow the XID procedure below. For a multixact warning, preserve the exact message, inspect multixact ages and member pressure, and escalate using the corresponding server guidance.
6. Confirm age reduction and healthy vacuum completion, plus query/write latency, disk, WAL, replicas and recurring worker capacity. Write an RCA with preventive alerts and ownership.

### Emergency procedure when PostgreSQL 18 refuses new XIDs

Keep the server online under its normal protections. Confirm the affected database in the server message and coordinate a reduction in nonessential writes. Review old prepared transactions with the transaction coordinator, verify long-lived sessions and establish whether any slot is abandoned. Resolve proven blockers through the responsible owners. Never guess a prepared transaction outcome.

Have a superuser or provider operator able to process system catalogs run **plain VACUUM** in the affected database outside a transaction block. Database-wide scope covers catalogs. An experienced operator may prioritize the oldest verified relations when time is critical. Avoid VACUUM FULL, which requires an XID, and VACUUM FREEZE, which adds work beyond immediate recovery. Keep single-user mode out of the normal response. Never reset XIDs or edit catalogs.

Repeat both age rankings, check for remaining lagging databases and confirm normal transaction assignment with the application owner. Continue monitoring through the next maintenance cycle. Preserve the incident timeline, skipped maintenance and any follow-up index cleanup.

## 9. Lab and acceptance

[Chapter 036 hands-on lab](../labs/036-autovacuum-tuning-freeze-and-wraparound-incident-response-lab.md) uses safe synthetic churn, a per-table tuning/rollback exercise, XID-age inspection and an incident decision worksheet. It **does not** simulate actual wraparound.

**Acceptance:** calculate approximate trigger, capture age baselines, identify cleanup blockers, verify per-table rollback and explain safe escalation. [PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

## Official references

- [Routine vacuuming and wraparound](https://www.postgresql.org/docs/18/routine-vacuuming.html)
- [Autovacuum settings](https://www.postgresql.org/docs/18/runtime-config-vacuum.html)
- [VACUUM](https://www.postgresql.org/docs/18/sql-vacuum.html)
- [Progress reporting](https://www.postgresql.org/docs/18/progress-reporting.html)
- [Monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)

- [Replication slot horizons](https://www.postgresql.org/docs/18/view-pg-replication-slots.html)
- [Prepared transactions](https://www.postgresql.org/docs/18/view-pg-prepared-xacts.html)
- [Table storage parameters](https://www.postgresql.org/docs/18/sql-createtable.html)

### Additional primary sources

- [PostgreSQL 18 · pg_size_pretty, pg_total_relation_size](https://www.postgresql.org/docs/18/functions-admin.html)
- [PostgreSQL 18 · pg_blocking_pids](https://www.postgresql.org/docs/18/functions-info.html)
- [PostgreSQL 18 · pg_namespace](https://www.postgresql.org/docs/18/catalog-pg-namespace.html)
- [PostgreSQL 18 · pg_settings](https://www.postgresql.org/docs/18/view-pg-settings.html)

[Previous · 035](035-vacuum-autovacuum-and-index-cleanup.md) · [Course index](../README.md) · [Lab 036](../labs/036-autovacuum-tuning-freeze-and-wraparound-incident-response-lab.md) · [Next · 037 — Table and Index Maintenance Strategy](037-table-and-index-maintenance-strategy.md)
