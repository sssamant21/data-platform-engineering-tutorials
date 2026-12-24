# Chapter 033 — Index maintenance and recovery lab

**Goal** — Compare an ordinary build, a concurrent build and a concurrent replacement. Recover from one deliberate duplicate-key failure and preserve the evidence needed to explain the decision.

## 1. Prepare the disposable instance

Use the Chapter 004 PostgreSQL 18 primary, psql 18 and Python 3.11 or later as the non-root lab OS owner on Linux. Run from the repository root with PG_LAB_ROOT set. The runner connects as lab_admin to ops_lab on loopback port 55432. It requires an unused ch033 schema name. Keep other writers and schema changes out of the lab. A separate read-only observer is fine.

The fixture uses a permanent table because PostgreSQL builds indexes on temporary tables non-concurrently. Standalone concurrent statements leave intervals between catalog checks and DDL. The checks cannot protect against another privileged session replacing objects during those intervals. Never use this exercise on a shared or production instance.

~~~bash
python3 postgresql/scripts/033-index-maintenance.py
~~~

The runner uses one authenticated psql connection and the [setup](sql/033-setup.sql), [investigation](sql/033-investigate.sql) and [cleanup](sql/033-cleanup.sql) files in sequence. They share psql variables and session-local views. Keep autocommit enabled and run them through the runner. Setup refuses an existing schema and creates a tagged fixture in a transaction. The 45-second statement and 2-second lock timeouts are lab settings.

## 2. Observe progress if available

Before starting the runner, open a second verified Chapter 004 psql session in ops_lab. Run this read-only query in autocommit mode. Repeat it with the psql command `\watch 1` and stop sampling with Ctrl+C in that observer session.

~~~sql
SELECT clock_timestamp(), a.application_name, p.pid, a.backend_start,
       p.command, p.phase, p.blocks_done, p.blocks_total,
       p.lockers_done, p.lockers_total, p.current_locker_pid,
       a.wait_event_type, a.wait_event, pg_blocking_pids(p.pid) AS blockers
FROM pg_stat_progress_create_index p
JOIN pg_stat_activity a USING (pid)
WHERE p.datid=(SELECT oid FROM pg_database WHERE datname=current_database())
  AND p.relid=to_regclass('ch033.orders')
  AND a.application_name LIKE 'ch033-%';
~~~

Match the application name to the printed run tag and the PID in the source record. Save observed phases and waits separately. The runner does not poll this view. If a short build finishes between samples, record “not observed.” A progress sample cannot prove which statements blocked writes.

## 3. Review the evidence

The private evidence directory contains run.stdout, run.stderr and, after automated checks pass, verified.json. Inspect the actual error in stderr. Verbose psql output should identify a duplicate key on the deliberate status index. The runner only relaxes stop-on-error for that statement and immediately saves its SQLSTATE.

| Stage | Required observation |
|---|---|
| Initial | 100,000 rows, 20,000 open, two statuses, 100 rows for customer 42 and only the primary key |
| Ordinary | A valid customer index appears. Explain which writers would conflict with this build. |
| Concurrent | Record the created_at index OID, definition, size and validity. |
| Rebuilt | Same logical definition and name, different OID. The primary and customer indexes remain unchanged. |
| Failure | SQLSTATE 23505, one invalid unique status index on this table and no linked constraint. Inspect readiness separately. |
| Recovered | The failed index is gone. All three expected indexes are valid, ready and live. |
| Query | Baseline and final plans each return 20 rows. Final IDs descend from 99042 through 80042 by 1000. Compare buffers, sorting and execution time. |
| Cleanup | A NOWAIT table lock, identity and inventory checks precede restricted drops. The schema must be absent afterward. |

The two secondary indexes support different parts of the query. Neither alone guarantees both customer filtering and time ordering. Explain the observed choice. Record start/end times, main-fork index bytes, locks, WAL and replica impact where measured. Mark missing observations explicitly. The runner checks recorded output after the SQL completes, so a failed evidence check can occur even after schema removal.

## 4. Respond to an interrupted run

Stop further DDL. Preserve the printed tag, server logs and any partial output. Confirm whether the original backend is still active, then inspect the schema, table, index OIDs and constraint links using the [chapter runbook](../chapters/033-index-build-reindex-and-concurrent-maintenance.md). A timeout can leave committed objects. The runner performs no automatic retry or fallback deletion. If identity is uncertain, use the established Chapter 004 disposable-instance teardown procedure after reviewing the target.

**Runtime status** — Pending PostgreSQL 18 execution. Offline tests exercise simulated evidence and SQL structure only.

[Return to Chapter 033](../chapters/033-index-build-reindex-and-concurrent-maintenance.md) · [Course index](../README.md)
