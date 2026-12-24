# Chapter 037 — Maintenance strategy lab

**Goal** — Decide whether a batch workload warrants new planner statistics, vacuuming, an index rebuild, a table rewrite or continued observation. Only ANALYZE and ordinary VACUUM are exercised.

## 1. Collect evidence

Use the Chapter 004 disposable PostgreSQL 18 primary, psql 18 and Python 3.11 or later on Linux. Run as the non-root lab owner with PG_LAB_ROOT set, from the repository root. Reserve the instance for this exercise. Other writers or privileged schema changes can invalidate measurements and checks between statements. Do not use production or shared staging.

~~~bash
python3 postgresql/scripts/037-maintenance.py run
~~~

The runner checks the primary, server start, lab_admin login, ops_lab database, loopback port 55432 and track_counts. It refuses an existing ch037 schema. One psql session runs [setup](sql/037-setup.sql) and the [investigation](sql/037-investigate.sql) using a shared [catalog query](sql/037-catalog.sql). The workload commits before VACUUM. Preserve the printed tag and private evidence directory. The table remains available for review.

## 2. Compare the measurements

| Stage | Total rows | Customer 42 | Updated | Open |
|---|---:|---:|---:|---:|
| Baseline after initial ANALYZE | 100,000 | 50 | 0 | 20,000 |
| After 20,000 updates and 10,000 deletes | 90,000 | 45 | 20,000 | 14,000 |
| After ANALYZE alone | 90,000 | 45 | 20,000 | 14,000 |
| After VACUUM with ANALYZE | 90,000 | 45 | 20,000 | 14,000 |

The initial dataset has 50 groups of 2,000 orders. Every fifth group is open. Updating the first ten groups changes 4,000 open orders and deleting the next five groups removes another 2,000.

Review run.stdout, run.stderr and verified.json. Each sample precedes two executed plans. The latest-orders query returns ten rows at every stage. Compare its sort and access path. The status query returns all rows marked updated. Compare estimated and actual rows before and after ANALYZE. Automatic maintenance can refresh statistics before the manual step. VACUUM with ANALYZE also resamples data, so a later plan change cannot be attributed solely to vacuuming.

Record heap, index and total bytes, live and dead estimates, automatic maintenance times, database and table XID and multixact ages, and the oldest other visible transaction. Slot counts are cluster-wide. Use the [horizon queries](../chapters/036-autovacuum-tuning-freeze-and-wraparound-incident-response.md) for a deeper investigation. Stable file sizes and delayed statistics are possible. The runner checks cardinalities, object identities and evidence structure. Review the returned plans and definitions yourself.

## 3. Write the decision before cleanup

| Question | Evidence to record |
|---|---|
| Would waiting be safe? | SLO impact, maintenance history and remaining capacity |
| Did ANALYZE help? | Status estimate error, actual rows and selected plan |
| What did VACUUM change? | Verbose log, estimates, age and storage before and after |
| Would REINDEX help? | Specific index problem, replacement space, lock risk and recovery |
| Would a rewrite help? | Expected space or locality benefit, outage and rollback budget |

Document the least disruptive justified choice. Record WAL, disk headroom, replica lag and application latency separately if available. The runner does not measure these production outcomes.

## 4. Operator-reviewed cleanup

Compare the tagged schema, table, indexes and definitions with the final identity in verified.json using the [chapter inventory](../chapters/037-table-and-index-maintenance-strategy.md). Confirm there are no unrelated objects or changes. Only after this review, enter the run tag printed in step 1.

~~~bash
read -r -p "Reviewed run tag: " reviewed_tag
python3 postgresql/scripts/037-maintenance.py cleanup --reviewed-tag "$reviewed_tag"
~~~

The [cleanup transaction](sql/037-cleanup.sql) requires the same server start and saved identity. Under an exclusive NOWAIT table lock it checks the catalog and remaining row contents before restricted drops. Confirm cleanup.verified exists in the evidence directory. On failure, preserve the evidence, inspect the backend and remaining objects, and reconcile any changes before further DDL. Avoid blind retries and cascading removal.

**Acceptance** — Four checked samples, eight plans, a written decision and a separate cleanup confirmation. [PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

[Return to Chapter 037](../chapters/037-table-and-index-maintenance-strategy.md) · [Course index](../README.md)
