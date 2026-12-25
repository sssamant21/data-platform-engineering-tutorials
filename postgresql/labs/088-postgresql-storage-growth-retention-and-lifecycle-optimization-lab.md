# Chapter 088 — Storage Growth, Retention and Lifecycle Optimization Lab

**PostgreSQL 18 · Disposable lab only · [Partial test results](../REVIEW-081-090.md) · Acceptance pending**

## 1. Safety and prerequisites

Use a disposable PostgreSQL 18 database with adequate disk space. Capture a backup before any cleanup. Never run destructive partition retention or `VACUUM FULL` against production as part of this lab. Do not delete WAL files manually.

## 2. Establish baseline

Run [088 storage inspection SQL](../labs/sql/088-storage-lifecycle-inspect.sql). Record database/table/index/TOAST sizes, dead tuple estimates, autovacuum history, XID age, WAL/slot/archiver health, filesystem free space and UTC time.

## 3. Controlled data churn

Use a fresh disposable PostgreSQL 18 writer named `ch088_lab` and a non-superuser fixture owner with CREATE on the database and public schema. Verify the endpoint against lab inventory and ensure no concurrent fixture changes. Run in psql with autocommit and stop on errors. Create the fixture once.

```sql
CREATE TABLE public.ch088_events (
 id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
 event_date date NOT NULL,
 payload text NOT NULL
);
INSERT INTO public.ch088_events(event_date,payload)
SELECT current_date - (g % 30),repeat(md5(g::text),10)
FROM generate_series(1,20000) AS g;
-- Pause here to capture the pre-churn readings below.
UPDATE public.ch088_events SET payload=payload||'changed' WHERE id % 4=0;
DELETE FROM public.ch088_events WHERE id % 10=0;
```

Run the following after insert, after churn and after vacuum.

```sql
SELECT count(*) AS rows, count(*) FILTER (WHERE right(payload,7)='changed') AS changed
FROM public.ch088_events;
SELECT relid, pg_total_relation_size(relid) AS bytes, n_dead_tup,
       vacuum_count, analyze_count, last_vacuum, last_autovacuum
FROM pg_stat_user_tables WHERE relid='public.ch088_events'::regclass;
```

Expect 20,000 rows initially. Updating 5,000 and deleting 2,000 removes 1,000 updated rows. Expect 18,000 survivors including 4,000 changed payloads before and after vacuum. Run the following separately outside a transaction block.

```sql
SET lock_timeout = '2s';
SET statement_timeout = '60s';
VACUUM (ANALYZE, TRUNCATE FALSE) public.ch088_events;
```

Confirm both manual counters advance in fresh samples within the observation window. Investigate warnings or stale counters. Autovacuum can run between samples. Neither an exact dead tuple count nor filesystem shrinkage is required. Disconnect after the exercise to clear session settings.

## 4. Partition retention design

Review the [rollback-only rehearsal](sql/088-retention-rehearsal.sql) and the [example manifest](retention/088-partition-retention-manifest.csv). Use the verified local disposable instance only. Run from the repository root as the restricted fixture owner with a private passfile.

```bash
psql -X -w -h 127.0.0.1 -p 5432 -U ch088_owner -d ch088_lab -v ON_ERROR_STOP=1 -f postgresql/labs/sql/088-retention-rehearsal.sql
```

The script creates an isolated schema and two monthly partitions inside a transaction. Compare the printed catalog bounds and exact counts with the manifest. January qualifies by age alone. February 1 stays visible. Both rows in the manifest remain blocked because hold status is unknown and verification is missing.

An ordinary detach inside a savepoint leaves two rows visible through the parent and two in the detached child. The script verifies four parent rows after reversing the detach, then rolls back all fixture creation. Require a zero exit and final ROLLBACK. The checks also verify that the exact February 1 key stays on the February leaf during detach and that the January 31 key returns through the parent after rollback. The transient OIDs expire with the transaction. Never reuse this manifest to authorize real DDL.

For an independent restore drill use a separately committed synthetic dataset and restore its backup or export to an isolated target. Compare schema, bounds, exact counts, key sets, representative payloads and cutoff routing. Record recovery time, restore point and evidence. The rollback exercise cannot establish backup recoverability. Keep all destructive operations outside this lab.

## 5. WAL and storage headroom

Collect two timestamped `pg_stat_wal` samples and compute WAL byte deltas, accounting for reset. Inspect replication slots and archiver. Calculate free-space headroom for a hypothetical 4-hour CDC outage and an index rebuild. Record the source of physical volume metrics separately.

For example, 30 GiB of additional WAL over 90 minutes is 20 GiB/hour. Four hours of complete retention adds about 80 GiB at that rate. With 150 GiB free on a shared mount, 60 GiB of incremental rebuild scratch and a 20 GiB reserve, the plan is short by 10 GiB even before extra rebuild WAL. Defer the rebuild. Budget separate mounts independently. Check slot status and safe_wal_size because consumer recovery can fail before disk fills. Avoid summing overlapping slot distances. Reject samples across node changes, restarts, role changes, resets or counter decreases.

## 6. Reclaim method decision

Compare regular VACUUM, REINDEX CONCURRENTLY, VACUUM FULL and partition removal on locking, disk scratch, outage, WAL and reversibility. Do not execute heavyweight rewrites without a separate approved rehearsal.

## 7. Acceptance

Complete [088 scorecard](../labs/acceptance/088-storage-lifecycle-scorecard.csv). Verify application reads, row counts, backups and recovery expectations. Preserve logs and mark unexecuted destructive retention tests NOT VERIFIED.

**Full lab acceptance** remains pending.

[Return to Chapter 088](../chapters/088-postgresql-storage-growth-retention-and-lifecycle-optimization.md) · [Course index](../README.md)
