# Chapter 085 — Production Operations, Change Management and Reliability Acceptance Lab

**PostgreSQL 18 · Disposable cluster only · [Partial test results](../REVIEW-081-090.md) · Acceptance pending**

## 1. Prerequisites

Provision a disposable PostgreSQL 18 cluster, application smoke-test client, approved lab identity, monitoring and isolated backup/restore target. Assign change commander, executor, independent verifier and application owner. Never use production customer data or execute a real destructive change as a demonstration.

## 2. Baseline and readiness

Run [085 preflight SQL](../labs/sql/085-production-change-preflight.sql). Record version, recovery role, extension inventory, settings source, pending restarts, replication/archiving, XID age, active sessions and lock waits. Independently verify backup recovery, disk headroom, app latency and change approvals.

## 3. Change plan

Use a fresh disposable database named `ch085_lab` on a dedicated local instance with synthetic traffic only. Connect directly with `psql -X -w -v ON_ERROR_STOP=1`. Confirm endpoint, database, login, PostgreSQL 18 and writer identity before setup and after each reconnect. Stop on unknown identity or restricted visibility. Create a ticket describing the disposable lab database, intended config change, targeted table maintenance, risk, start/end UTC, abort criteria, rollback owner and application smoke tests. Complete [085 change evidence template](../labs/acceptance/085-change-evidence-template.md).

## 4. Disposable fixture

```sql
CREATE TABLE public.ch085_orders (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  status text NOT NULL DEFAULT 'new',
  created_at timestamptz NOT NULL DEFAULT now()
);
INSERT INTO public.ch085_orders(status)
SELECT CASE WHEN g % 2 = 0 THEN 'new' ELSE 'done' END
FROM generate_series(1,1000) AS g ORDER BY g;
```

Run setup once as the lab fixture owner. The ordered insert on a fresh identity sequence makes the first row deterministic. Confirm id 1 starts as done before testing rollback. Before and after the rehearsal run this smoke test through the approved lab client with SELECT and UPDATE on the fixture. Expect 1,000 rows, 500 new orders, one returned probe and no persisted probe. Keep concurrent writers off this fixture.

```sql
SELECT count(*), count(*) FILTER (WHERE status = 'new') FROM public.ch085_orders;
BEGIN;
SET LOCAL lock_timeout = '2s';
SET LOCAL statement_timeout = '5s';
UPDATE public.ch085_orders SET status = 'probe' WHERE id = 1 RETURNING id, status;
ROLLBACK;
SELECT status FROM public.ch085_orders WHERE id = 1; -- done
```

The rolled-back update tests statement execution. Separately confirm committed writes and read-back with the application owner's synthetic transaction and cleanup procedure.

## 5. Controlled change

### 5.1 Session rehearsal

Use a dedicated lab login authorized to SET this parameter. In one connection, simulate a policy that requires 500 ms. A higher threshold misses statements the policy intends to capture.

```sql
SHOW log_min_duration_statement;
BEGIN;
SET LOCAL log_min_duration_statement = '500ms';
SELECT setting, unit, source FROM pg_settings WHERE name = 'log_min_duration_statement';
SET LOCAL log_min_duration_statement = '2s';
SELECT setting, unit, source FROM pg_settings WHERE name = 'log_min_duration_statement';
ROLLBACK;
SHOW log_min_duration_statement;
```

Expect 500 then 2000 in ms with session source and the initial value after rollback. Record the deviation and test notification receipt. This exercise alone cannot pass the reload or HA gates.

### 5.2 Integrated rehearsal

Require the chapter readiness gates before proceeding. Reserve time for reversal. Freeze other configuration edits, verify no unapplied changes and check logging capacity and access controls. A reload can apply unrelated settings. For managed or operator-owned instances, use the controller's approved revision and reversal workflow throughout. Record equivalent controller evidence. Skip the file commands there.

On a dedicated self-managed instance, have an authorized administrator run the following restricted inspection before, after and following reversal. Keep the results private. Never grant broad file access to the application.

```sql
SELECT count(*) FILTER (WHERE error IS NOT NULL) AS file_errors
FROM pg_file_settings;
SELECT seqno, right(replace(sourcefile, chr(92), '/'), length('/postgresql.auto.conf')) = '/postgresql.auto.conf' AS in_auto_conf,
       setting, applied, error IS NOT NULL AS has_error
FROM pg_file_settings
WHERE name = 'log_min_duration_statement' ORDER BY seqno;
SELECT pg_conf_load_time(), setting, unit, source, pending_restart
FROM pg_settings WHERE name = 'log_min_duration_statement';
```

Require zero file errors. Save the exact prior auto.conf value with its unit or confirmed absence, even if another source wins. Stop on ambiguous entries, masked settings, unknown ownership, an already effective 500 ms threshold or a missing reversal plan. An earlier duplicate may show applied=false because a later entry supersedes it. File inspection alone cannot prove activation.

Run each statement separately in autocommit mode using the authorized configuration identity. Never use a transaction wrapper or a combined psql -c string.

```sql
ALTER SYSTEM SET log_min_duration_statement = '500ms';
SELECT pg_reload_conf();
```

A true result indicates signal delivery. Within the approved deadline, check the load timestamp, server logs and the effective setting in fresh direct and application connections. Require 500 ms, expected source and no pending restart for this setting. Recycle test pool connections if required. On mismatch, timeout or a failed reload request, stop and reconcile the persistent entry immediately using section 6. Even a failed reload can leave a change on disk.

### 5.3 Targeted maintenance

Connect as fixture owner with no competing DDL or manual maintenance. Use a single direct session with autocommit enabled. Execute only when the privilege check is true and the baseline row exists.

```sql
SET lock_timeout = '3s';
SET statement_timeout = '60s';
SELECT has_table_privilege('public.ch085_orders','MAINTAIN');
SELECT relid, vacuum_count, analyze_count FROM pg_stat_user_tables
WHERE relid = 'public.ch085_orders'::regclass;
VACUUM (ANALYZE) public.ch085_orders;
```

Repeat the counter query in fresh transactions within the observation deadline. Require the same OID and increases in both manual counters. Investigate warnings or missing statistics before retrying. Repeat the smoke tests and measure latency. Completed vacuum work persists after the configuration reversal.

## 6. Failure and rollback

Restore the baseline even after a successful rehearsal. Recheck ownership and compare the current file to the expected change before editing. Escalate competing edits to the controller owner. Never overwrite them blindly.

- If the entry was absent and this rehearsal added it, run `ALTER SYSTEM RESET log_min_duration_statement;` as a standalone command.
- If it existed, use standalone `ALTER SYSTEM SET` with the recorded original literal. A reset would discard that override.
- For managed configuration, restore the prior approved revision and observe reconciliation.

For self-managed changes request `SELECT pg_reload_conf();` again. Repeat section 5.2 checks against the original file entry, effective value, unit and source. Check fresh application sessions and logs, repeat the smoke tests and escalate unresolved drift before the deadline. Do not use RESET ALL.

## 7. Independent verification

Have a second reviewer compare the before/after SQL, application SLOs, isolated restore evidence, test alert receipt and configuration source. Verify that every failed step has an explicit disposition.

## 8. Acceptance and closure

Complete the [scorecard](acceptance/085-production-operations-scorecard.csv). Record evidence and owner for every PASS. Mark observed failures FAIL and incomplete or unexecuted gates NOT VERIFIED at closure. Any mandatory result other than PASS blocks acceptance. Retire the disposable environment after evidence review.

**Full lab acceptance pending.**

[Return to Chapter 085](../chapters/085-postgresql-production-operations-change-management-and-reliability-acceptance-project.md) · [Course index](../README.md)
