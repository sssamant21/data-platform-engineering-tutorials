# Chapter 034 — Index bloat, usage and lifecycle lab

**Goal** — Decide which indexes to retain, investigate or redesign. Observe a removal and restoration in isolation and explain the limits of the evidence.

## 1. Run on the disposable primary

Use the Chapter 004 PostgreSQL 18 primary on Linux, psql 18 and Python 3.11 or later. Run as the non-root lab owner from the repository root with PG_LAB_ROOT set. The runner checks the primary, start time, lab_admin login and ops_lab database on loopback port 55432. It requires track_counts enabled and refuses an existing ch034 schema. Reserve the instance for this exercise. Another privileged session could replace objects between a catalog check and standalone DDL.

~~~bash
python3 postgresql/scripts/034-index-lifecycle.py
~~~

One psql session runs [setup](sql/034-setup.sql), [investigation](sql/034-investigate.sql) and [cleanup](sql/034-cleanup.sql). Keep autocommit enabled. VACUUM and concurrent index operations run outside explicit transactions. Setup creates a permanent, tagged table so concurrent DDL has its normal semantics. The runner prints a private evidence directory and run tag.

## 2. Compare six stages

Each stage executes both queries with EXPLAIN ANALYZE and then samples the catalogs. The first query returns the latest 20 IDs for customer 42. The second returns all open IDs. The matched plans let you compare a customer/time lookup with a status filter. Neither query requires a particular plan.

| Stage | Rows | Open | What changed |
|---|---:|---:|---|
| baseline | 100,000 | 20,000 | 2,000 customers, 50 events each |
| payload | 100,000 | 20,000 | Append one character to 10,000 unindexed payloads. HOT is possible if the original pages have space. |
| churn | 90,000 | 14,000 | Change 20,000 indexed statuses to reopened and delete a separate 10,000 rows. Customer 42 retains 45 events. |
| vacuumed | 90,000 | 14,000 | Run VACUUM with ANALYZE. Compare estimates, maintenance timestamps and physical sizes. |
| absent | 90,000 | 14,000 | Remove only the verified status index concurrently. Repeat the same workload. |
| restored | 90,000 | 14,000 | Rebuild that index concurrently and check its definition, flags and new OID. |

The initial 20,000 updated rows include 4,000 open events. The following 10,000 deleted rows include 2,000 more. These totals provide a check independent of the planner's estimates.

## 3. Interpret the evidence

Inspect run.stdout for plans, conditions, index names and samples. Check run.stderr for errors. The runner writes verified.json after checking all six samples, 12 plan root counts, index identities, definitions relative to baseline, catalog flags and final schema absence. These checks verify row counts, leaving individual result IDs and the suitability of each plan for separate review.

- **Usage** — Compare each index's observed searches, entries read and heap rows fetched. The runner suppresses deltas across database reset changes, non-increasing timestamps, counter decreases and missing index identities. The restored status index starts a new series. Check for individual resets separately.
- **Writes** — Compare update and HOT deltas. No published updates means no measurable ratio. A short interval can miss delayed counts. The payload and indexed-status stages illustrate eligibility, but cannot isolate a causal write-cost difference.
- **Storage** — Record heap main bytes, total relation bytes and individual index main bytes. The total already includes indexes. Compare vacuum and autovacuum timestamps. An unchanged file size can coexist with reusable space.
- **Read paths** — Compare actual and estimated rows, sort nodes, scan choice and root shared buffers. Inspect the short customer index and the composite customer/time index. Explain how ordering affects the limited query and which additional workloads would be needed to justify consolidation.
- **Rollback** — Compare the status plans before removal, during absence and after restoration. A rebuilt index can differ physically even with matching SQL. Record how long the missing access path would be acceptable and what capacity restoration would require.

## 4. Record a decision

| Index | Required evidence |
|---|---|
| events_pkey | Identify the integrity dependency and retain it. |
| events_customer_idx | Compare storage and customer-only filters with the composite alternative. |
| events_customer_time_idx | Check ordering and early termination for the latest 20 rows. |
| events_status_idx | Compare all three lifecycle plans and account for status changes on writes. |

For each index, document the proposed action, supporting evidence, unresolved questions and recovery plan. This short synthetic exercise cannot establish an exact bloat percentage, seasonal usage, production WAL costs or a safe retirement decision.

## 5. Failure and cleanup

Cleanup checks identities and restored state under a NOWAIT exclusive table lock before restricted drops. Evidence validation runs after the SQL session, so a failed check can occur after successful cleanup. On interruption, preserve the run tag and logs, verify whether the backend is still active, and inspect remaining objects with the [Chapter 033 recovery guidance](../chapters/033-index-build-reindex-and-concurrent-maintenance.md). Avoid blind retries and forced deletion. If the target cannot be reconciled, follow Chapter 004 disposable-instance teardown after verifying its identity.

**Runtime status** — PostgreSQL 18 execution pending. Offline tests use synthetic evidence.

[Return to Chapter 034](../chapters/034-index-bloat-usage-and-lifecycle-decisions.md) · [Course index](../README.md)
