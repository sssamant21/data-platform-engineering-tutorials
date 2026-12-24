# Chapter 038 — Table partitioning lab

**Goal** — Show where events are stored, identify the leaves actually scanned by a query, and check what remains accessible when February is detached.

## 1. Run the isolated experiment

Use the Chapter 004 disposable PostgreSQL 18 primary on Linux with psql 18, Python 3.11 or later and the non-root lab owner’s PG_LAB_ROOT. Keep other writers and schema changes out of the exercise. Run from the repository root.

~~~bash
python3 postgresql/scripts/038-partition-lab.py
~~~

The runner checks the primary, server start, lab_admin login, ops_lab database on loopback port 55432, tracking and absence of ch038. One psql session runs [setup](sql/038-setup.sql), [investigation](sql/038-investigate.sql) and [rollback](sql/038-cleanup.sql). The [catalog and routing sample](sql/038-sample.sql) runs three times. Use the runner to keep the connection and transaction intact.

All schema changes and data belong to one transaction. Ordinary detach is intentional. Concurrent detach cannot run inside this transaction. Other sessions cannot observe the uncommitted hierarchy. This exercise cannot establish production lock duration or concurrent write behavior.

## 2. Check monthly routing

The fixture starts at midnight UTC on January 1, 2026 and inserts one event every ten minutes. Each complete day has 144 events. The last event is March 4 at 11:50 UTC.

| Leaf | Initially visible through parent | During detach | After reattach |
|---|---:|---:|---:|
| January | 4,464 | 4,464 | 4,464 |
| February | 4,032 | 0 | 4,032 |
| March | 504 | 504 | 504 |
| Total | 9,000 | 4,968 | 9,000 |

While detached, February still contains 4,032 rows when queried directly. The script attempts a valid event at the February lower bound. Without a matching leaf or default partition, the expected check violation is caught in a subtransaction. Unexpected insertion aborts the run. The parent must return zero February rows during the gap.

Review the three snapshots. Compare table OIDs, bounds, partition membership, parent and leaf index definitions, validity and parent index links. The verification checks all 9,000 distinct event IDs against their expected timestamps, month, tenant and payload. Leaf statistics can lag because the transaction has not committed. Use the routing counts for exact results.

## 3. Read the two plans

Both queries project event IDs. The UTC February range should return 4,032 rows and execute scans only on February. The unbounded control should return 9,000 rows across all three leaves. The lab enables partition pruning and disables constraint exclusion locally to isolate the mechanism.

Inspect run.stdout for the JSON plans, scan types, loops, buffers and planning and execution times. The runner checks executed leaf names and counts without prescribing a scan type. Compare the results with the [chapter’s pruning guidance](../chapters/038-table-partitioning-fundamentals-and-operational-tradeoffs.md). Explain why an index scan is unnecessary for this demonstration.

## 4. Review evidence and cleanup

The printed private directory contains run.stdout and run.stderr. The runner writes verified.json only after checking the snapshots, plans, rejected gap insert evidence and schema absence after rollback. A successful rollback removes only this transaction’s fixture. There is no cascading schema drop.

On timeout or failure, retain the logs and confirm that the backend transaction has ended. If a schema exists, inspect ownership and session state before any action. Do not remove an unexpected schema.

**Acceptance** — Explain the three routing snapshots, the two executed leaf sets, the late-write risk and the lock budget for a real retention change. Offline tests use synthetic evidence. Live PostgreSQL 18 execution remains pending.

[Return to Chapter 038](../chapters/038-table-partitioning-fundamentals-and-operational-tradeoffs.md) · [Course index](../README.md)
