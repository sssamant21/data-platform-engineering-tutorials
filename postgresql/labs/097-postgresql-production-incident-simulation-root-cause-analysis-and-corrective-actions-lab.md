# Chapter 097 — Production Incident Simulation, RCA and Corrective Actions Lab

**PostgreSQL 18 · Disposable database only**

## 1. Safety and baseline

Use three direct psql sessions A, B and C on a fresh isolated PostgreSQL 18 writer named ch097_lab. Use the same restricted fixture owner with schema creation rights. Confirm the endpoint against the lab inventory. Start with psql -X and autocommit enabled. Record each PID in private evidence.

```sql
SELECT current_database(), current_user, inet_server_addr(), inet_server_port(),
       pg_backend_pid(), pg_is_in_recovery(), current_setting('server_version');
```

Stop on any identity mismatch. Assign the incident commander, DBRE, application owner and scribe. Preapprove rollback by A's owner, agree on the observation window and abort on unexpected traffic or loss of control. Use only training communications.

## 2. Create a fresh fixture

Run once in A. On any setup error roll back and stop. Never reuse an existing schema.

```sql
BEGIN;
CREATE SCHEMA incident097;
CREATE TABLE incident097.accounts (
  id bigint PRIMARY KEY,
  balance numeric(12,2) NOT NULL
);
INSERT INTO incident097.accounts VALUES (1,100.00);
COMMIT;
```

In C confirm the starting balance is 100.00. Record synthetic application metrics separately if available.

```sql
SELECT balance FROM incident097.accounts WHERE id=1;
```

## 3. Reproduce and observe the timeout

Prepare B and C first. In A run this block, then leave the transaction open briefly.

```sql
BEGIN;
SET LOCAL idle_in_transaction_session_timeout='45s';
SET LOCAL statement_timeout='5s';
SET LOCAL lock_timeout='2s';
UPDATE incident097.accounts SET balance=balance+1 WHERE id=1;
```

Immediately in B turn on client timing with `\timing on`, enable verbose error output with `\set VERBOSITY verbose` and run the following once.

```sql
SET lock_timeout='10s';
SET statement_timeout='15s';
UPDATE incident097.accounts SET balance=balance+2 WHERE id=1 RETURNING balance;
```

While B waits, run the [diagnostic SQL](sql/097-incident-rca-inspect.sql) in C. From the repository root use the following psql command.

```text
\i postgresql/labs/sql/097-incident-rca-inspect.sql
```

Expect B active with a Lock wait, commonly transactionid, and A in its blocker list. A should be idle in transaction. Capture UTC evidence immediately. In B expect SQLSTATE 55P03 and a message identifying lock timeout. The code alone also covers other lock-unavailable conditions. Record the actual outcome.

## 4. Mitigate and reconcile

As soon as B returns, issue `ROLLBACK;` in A. If the drill must stop early, roll back immediately. The idle timeout is a fallback and may disconnect A. Verify the balance in C before proceeding.

| Outcome | Expected committed balance | Next step |
|---|---:|---|
| B timed out and A rolled back | 100.00 | Proceed to the retest |
| A released early and B committed | 102.00 | Record the deviation and use a fresh fixture for the timeout comparison |
| Unknown result or unexpected balance | Unknown | Stop and reconcile before any retry |

Record the [timeline](incident/097-incident-simulation-timeline.csv) and use the [RCA template](incident/097-blameless-rca-template.md). A lost reply does not establish rollback.

## 5. Retest one change

Starting at 100.00, repeat A's update block and immediately issue `ROLLBACK;` before waiting for any external work. Keep A connected. Repeat B's block once with the same timeouts and timing enabled. Record both client durations and the number of attempts. If B or the connection pool retried automatically, discard the comparison and reconcile the committed balance. Expect one updated row returning 102.00. Confirm 102.00 from C and repeat the inspection to check the wait cleared.

In C test a reversible write and confirm no persistent extra increment.

```sql
BEGIN;
UPDATE incident097.accounts SET balance=balance+1 WHERE id=1 RETURNING balance;
ROLLBACK;
SELECT balance FROM incident097.accounts WHERE id=1;
```

Expect 103.00 inside the transaction and 102.00 after rollback. This demonstrates the effect of releasing a synthetic lock early. In a real workflow preserve intended commits and atomicity when reducing transaction scope.

## 6. Corrective actions and acceptance

Use the [corrective action tracker](incident/097-corrective-action-tracker.csv) and [scorecard](acceptance/097-incident-rca-scorecard.csv). Treat the suggested conditions as hypotheses. Test alert delivery, retry behavior and application latency under a matched workload before closing those findings. A single blocked statement cannot establish p95 or p99.

## 7. Execution evidence and cleanup

On PostgreSQL 18.7 with three local connections and a non-superuser fixture owner, the observer saw B waiting on transactionid with A as blocker. B returned 55P03 with a lock timeout. The committed balances were 100.00 after mitigation and 102.00 after retest. The reversible probe returned 103.00 and left 102.00 committed. The server was stopped after testing. Application load, incident command, paging and independent signoff remain unverified.

End open test transactions with rollback. Disconnect all sessions and retire only the dedicated lab environment after evidence capture. Avoid schema-wide cascading deletion.

[Return to Chapter 097](../chapters/097-postgresql-production-incident-simulation-root-cause-analysis-and-corrective-actions.md) · [Course index](../README.md)
