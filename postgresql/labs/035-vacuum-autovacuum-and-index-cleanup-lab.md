# Chapter 035 — VACUUM, autovacuum and index cleanup lab

**Goal** — Check how a table-level threshold changes vacuum eligibility, compare churn with manual maintenance, and verify rollback without forcing autovacuum or simulating wraparound.

## 1. Use the disposable primary

Use the Chapter 004 Linux lab with PostgreSQL and psql 18, Python 3.11 or later and the non-root lab owner's PG_LAB_ROOT. Reserve the instance for this exercise. Other writers or DDL could invalidate measurements or change objects between checks. Do not run on production or shared staging.

From the repository root run the following command. Start the optional observer first if you want to sample progress.

~~~bash
python3 postgresql/scripts/035-vacuum-lab.py
~~~

The runner checks the local primary, server start, lab_admin login, ops_lab database on loopback port 55432 and track_counts. It refuses an existing ch035 schema. The [setup](sql/035-setup.sql), [investigation](sql/035-investigate.sql) and [cleanup](sql/035-cleanup.sql) files share one psql connection. Keep autocommit enabled. The workload transaction commits before the standalone VACUUM.

## 2. Optional observer

In another authenticated Chapter 004 psql session connected to ops_lab, run the query below in autocommit mode. Repeat it with `\watch 1` and stop sampling with Ctrl+C in that observer session. Compare application_name and PID with the printed tag and recorded worker PID. An autovacuum worker can appear separately.

~~~sql
SELECT clock_timestamp(), p.pid, a.backend_type, a.application_name,
       p.phase, p.heap_blks_total, p.heap_blks_scanned, p.heap_blks_vacuumed,
       p.index_vacuum_count, p.num_dead_item_ids, p.indexes_processed,
       p.indexes_total, a.wait_event_type, a.wait_event
FROM pg_stat_progress_vacuum p JOIN pg_stat_activity a USING (pid)
WHERE p.datid=(SELECT oid FROM pg_database WHERE datname=current_database())
  AND p.relid=to_regclass('ch035.events');
~~~

Save any observations separately. A fast run may finish between samples. Record “not observed” if no rows appear. The runner cannot sample its own progress while executing VACUUM.

## 3. Read the five samples

| Stage | Expected contents | Interpretation |
|---|---|---|
| baseline | 100,000 rows, 33,333 open | Record heap and index bytes, estimated counts, age and original fillfactor 80. |
| tuned | Same rows, two table overrides | Calculate 1,000 + 0.02 × estimated rows. Apply the server maximum unless it is −1. Check whether ordinary autovacuum is enabled. |
| churn | 90,000 rows, 23,333 open, 20,000 updated | Rows 1–20,000 changed indexed status and payload. Rows 20,001–30,000 were deleted. The changed B-tree key prevents HOT for those updates. |
| vacuumed | Same logical results as churn | Inspect VACUUM VERBOSE output for index work, tuple removal and any retained versions. ANALYZE refreshes estimates. TRUNCATE FALSE skips heap tail truncation. |
| restored | Original fillfactor only | Verify both overrides were removed. RESET is appropriate because this fixture had neither override initially. |

The expected open count follows from removing all multiples of three among the first 30,000 IDs from the open set. The 30,000 updates and deletes do not guarantee that the dead-tuple estimate will read 30,000. Statistics can lag, and autovacuum can run independently.

## 4. Review evidence and cleanup

Inspect run.stdout, run.stderr and verified.json in the private evidence directory. The runner checks source and object identity, exact fixture counts, option changes, age fields, storage samples and schema removal. It flags changes in the database reset timestamp and sampled autovacuum evidence. Compare these with the verbose messages and optional observer log before attributing a change to manual vacuum.

For each stage, record live/dead estimates, heap and index bytes, manual and automatic maintenance timestamps, XID and multixact ages and the oldest other visible transaction if present. Explain any missing observations. A stable file size, unchanged age or delayed statistic can be legitimate. The short exercise cannot establish sustained autovacuum capacity or exact reclaimed bytes.

Cleanup checks the tagged schema, table, index identities, options and remaining row count under an exclusive NOWAIT lock before restricted drops. Output checks run after the SQL session. A failed verification can occur after cleanup. On failure, preserve the tag and logs, check whether the backend is still active and inspect surviving objects before further DDL. Avoid automatic retries or forced deletion.

[Return to Chapter 035](../chapters/035-vacuum-autovacuum-and-index-cleanup.md)

**Runtime status** — Offline checks only. Actual vacuum output, index cleanup, worker timing, progress and cleanup remain unverified.

[Return to Chapter 035](../chapters/035-vacuum-autovacuum-and-index-cleanup.md) · [Course index](../README.md)
