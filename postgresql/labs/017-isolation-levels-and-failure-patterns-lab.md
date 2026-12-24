# Lab 017 — Isolation Levels and Application Failure Patterns

**Audience:** DBRE/SRE. **Baseline:** Chapter 004 PostgreSQL 18 Linux lab.
**Duration:** 90–120 minutes. **Status** · [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-011-020.md)

[Chapter](../chapters/017-isolation-levels-and-application-failure-patterns.md) · [Setup](004-reproducible-postgresql-operations-lab.md) · [Guarded helper](../scripts/017-isolation-lab.py) · [Provisioning](../scripts/017-provision-isolation-lab.sql) · [Reset](../scripts/017-reset-isolation-lab.sql) · [Observer](../scripts/017-isolation-inspection.sql) · [Retry pattern](../scripts/017-transaction-retry-pattern.py) · [Retry tests](../scripts/017-test-transaction-retry-pattern.py)

Use actor terminals A/B and administrator/observer C. All connect to the same disposable primary. Only c017_iso fixtures change. Do not wrap all phases in one script: the ordering between sessions is the trigger.

## 1. Guard and provision in the disposable lab

Run in the repository's `postgresql/` directory as the non-root Chapter 004 lab owner. Export the **same** `PG_LAB_ROOT` in all three terminals; finish Chapter 016 cleanup and reserve the lab exclusively. Do not reconnect a psql actor mid-phase or change its endpoint with a meta-command.

Terminal C provisions once:

~~~bash
: "${PG_LAB_ROOT:?Export the disposable Chapter 004 root}"
bash scripts/004-operations-lab.sh verify
python3 scripts/017-isolation-lab.py provision
python3 scripts/017-isolation-lab.py observe
~~~

Expected units 100 and two on-call rows. The helper checks the private root/marker/credentials, original HBA, PostgreSQL 18 client, authenticated loopback primary, admin data/HBA paths and primary start epoch. Each actual psql connection has an initial fail-closed guard. A unique private run token tags the schema, both tables and actor labels. The observer uses a read-only login with pg_monitor. Occupied or unconfirmed fixtures and restarted primaries are refused; inspect an ambiguous run rather than overwrite it.

Terminal A:

~~~bash
python3 scripts/017-isolation-lab.py a
~~~

Terminal B:

~~~bash
python3 scripts/017-isolation-lab.py b
~~~

Enter subsequent SQL in those terminal psql sessions. The helper enforces 5s statement timeout, 1s lock timeout and 10min idle-in-transaction timeout. Outside the deliberately scoped expected-error blocks below, ON_ERROR_STOP remains enabled; ON_ERROR_ROLLBACK is explicitly off so the deliberate RR failure aborts the transaction rather than being hidden by a psql savepoint. If a session exits or a different failure occurs, stop and reconcile; do not silently reconnect and pretend the old transaction exists.

For every phase, record the actor PID, actual isolation level, expected row count/value, SQLSTATE and explicit COMMIT/ROLLBACK response. The C observer reads fresh committed values, never infers an actor's own uncommitted view from its output.

Before every reset, finish both actors' transactions. The reset helper rechecks the tagged, owned fixture and no open actor transaction under bounded table locks. Never reset while a phase is still running.

## 2. Read Committed cached-value overwrite

A:

~~~sql
BEGIN ISOLATION LEVEL READ COMMITTED;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT units FROM c017_iso.counter WHERE id=1;
~~~

B, before A writes:

~~~sql
BEGIN ISOLATION LEVEL READ COMMITTED;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT units FROM c017_iso.counter WHERE id=1;
~~~

Both read 100. Simulate application arithmetic cached outside SQL.

A writes its planned decrement of 10:

~~~sql
UPDATE c017_iso.counter SET units=90 WHERE id=1;
COMMIT;
~~~

B writes its already computed value for a decrement of 20:

~~~sql
UPDATE c017_iso.counter SET units=80 WHERE id=1;
COMMIT;
~~~

C runs `python3 scripts/017-isolation-lab.py observe`: final units 80, not the intended 70. Both transactions succeeded; there was no dirty read. B could have reread but did not.

Reset from C after both actors finish:

~~~bash
python3 scripts/017-isolation-lab.py reset
~~~

Repeat the two Read Committed transactions, but use these updates instead of absolute cached values:

A:

~~~sql
BEGIN ISOLATION LEVEL READ COMMITTED;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT units FROM c017_iso.counter WHERE id=1;
~~~

B:

~~~sql
BEGIN ISOLATION LEVEL READ COMMITTED;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT units FROM c017_iso.counter WHERE id=1;
~~~

A, then commit before B updates:

~~~sql
UPDATE c017_iso.counter SET units=units-10 WHERE id=1 AND units>=10 RETURNING units;
COMMIT;
~~~

B:

~~~sql
UPDATE c017_iso.counter SET units=units-20 WHERE id=1 AND units>=20 RETURNING units;
COMMIT;
~~~

C runs `python3 scripts/017-isolation-lab.py observe` and requires final units 70. This single-row pattern incorporates the current row and a capacity guard; it is not a universal multi-row invariant solution.

## 3. Repeatable Read concurrent-update failure

C runs `python3 scripts/017-isolation-lab.py reset` after the preceding phase. A:

~~~sql
BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT units FROM c017_iso.counter WHERE id=1;
~~~

Expected 100. B:

~~~sql
BEGIN ISOLATION LEVEL READ COMMITTED;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
UPDATE c017_iso.counter SET units=units-10 WHERE id=1;
COMMIT;
~~~

A now attempts its stale decision. Temporarily disable ON_ERROR_STOP **only** around the deliberate failure, so psql does not close the session. Capture the driver/server SQLSTATE immediately:

~~~text
\set ON_ERROR_STOP off
UPDATE c017_iso.counter SET units=80 WHERE id=1;
\echo observed_update_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
~~~

Require exactly 40001. If the UPDATE succeeded or any other code appeared, roll back and stop; do not commit. Only after observing 40001, A probes the still-aborted transaction:

~~~text
\set ON_ERROR_STOP off
SELECT 1;
\echo observed_secondary_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
~~~

Require 25P02 and record the preceding 40001 as the root error. If the secondary probe gives any other result, roll back and investigate.

A starts a full retry after rollback:

~~~sql
ROLLBACK;
BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT units FROM c017_iso.counter WHERE id=1;
UPDATE c017_iso.counter SET units=units-20 WHERE id=1 AND units>=20 RETURNING units;
COMMIT;
~~~

Require fresh input 90 and final units 70. The retry reread the decision data rather than replaying an old absolute value.

## 4. Repeatable Read write skew

C runs `python3 scripts/017-isolation-lab.py reset` after the preceding phase. The invariant is at least one on-call worker.

A:

~~~sql
BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT count(*) FROM c017_iso.roster WHERE on_call;
~~~

B, before either updates:

~~~sql
BEGIN ISOLATION LEVEL REPEATABLE READ;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT count(*) FROM c017_iso.roster WHERE on_call;
~~~

Both see 2. A then B update different rows:

A:

~~~sql
UPDATE c017_iso.roster SET on_call=false WHERE id=1;
~~~

B:

~~~sql
UPDATE c017_iso.roster SET on_call=false WHERE id=2;
~~~

COMMIT in A and B. C runs `python3 scripts/017-isolation-lab.py observe` and requires on_call_count 0 / invariant false. Both decisions used stable snapshots, but the combined committed result violated the cross-row rule.

No other actor may write these fixtures. If a different error occurs, investigate the schedule rather than claiming the anomaly.

## 5. Serializable detects the incompatible schedule

C runs `python3 scripts/017-isolation-lab.py reset` after the preceding phase. A:

~~~sql
BEGIN ISOLATION LEVEL SERIALIZABLE;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT count(*) FROM c017_iso.roster WHERE on_call;
~~~

B:

~~~sql
BEGIN ISOLATION LEVEL SERIALIZABLE;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT count(*) FROM c017_iso.roster WHERE on_call;
~~~

Both must read 2 before either writes. C runs `python3 scripts/017-isolation-lab.py observe` to inspect SIReadLock metadata and backend state; these predicate-read locks are not ordinary blockers.

A attempts (only this statement may fail without ending psql):

~~~text
\set ON_ERROR_STOP off
UPDATE c017_iso.roster SET on_call=false WHERE id=1;
\echo a_update_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
~~~

B attempts:

~~~text
\set ON_ERROR_STOP off
UPDATE c017_iso.roster SET on_call=false WHERE id=2;
\echo b_update_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
~~~

Record 00000 and UPDATE 1 for a successful update, or exactly 40001 for a serialization failure. For a 40001 actor, ROLLBACK immediately and **do not** attempt COMMIT. Any other state is a failed experiment; roll back both actors and diagnose.

For each actor with a successful update, separately attempt COMMIT (A first if both updates succeeded). Error at COMMIT is possible:

~~~text
\set ON_ERROR_STOP off
COMMIT;
\echo commit_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
~~~

Require the explicit COMMIT command tag together with 00000 for success; a ROLLBACK tag is not a successful commit even if the command returned 00000. Require 40001 for a rejected transaction; if COMMIT failed, inspect state and explicitly ROLLBACK if still in a transaction. Never send business SQL into an aborted block.

At least one exact 40001 and exactly one committed initial removal must be established. Do not require a particular victim or failure point. If both abort, there is no qualifying single-winner schedule: inspect and repeat from a guarded reset. If both report success or either error is not 40001, stop and investigate isolation, phase ordering and unexpected actors.

C runs `python3 scripts/017-isolation-lab.py observe`. Require exactly one on-call worker, not merely the invariant true. Record which worker remains on call and which actor was rejected.

Retry the rejected operation in a **new Serializable transaction** using its own worker ID. Replace the example ID 1 below with 2 if B was rejected:

~~~sql
BEGIN ISOLATION LEVEL SERIALIZABLE;
SELECT pg_backend_pid(), current_setting('transaction_isolation') AS isolation;
SELECT count(*) AS fresh_on_call_count FROM c017_iso.roster WHERE on_call;
UPDATE c017_iso.roster SET on_call=false
WHERE id=1 AND (SELECT count(*) FROM c017_iso.roster WHERE on_call)>1;
COMMIT;
~~~

Expected fresh count 1, UPDATE 0, acknowledged COMMIT and invariant still true. C observes again; the roster must still have exactly one active worker. The correct business result is declining the last worker's request, not forcing the first attempt's decision through.

If both initial writes unexpectedly fail, roll both back, inspect other writers/schedule, and rerun from reset. Do not invent a successful concurrent outcome.

## 6. Retry-helper boundary review

The Python helper is an importable teaching function, not an executable database client. Its factory must open a fresh exclusively owned Psycopg 3-compatible non-autocommit connection in IDLE state; the callback must rerun all decision reads and transactional SQL.

Review that failure on COMMIT is inside the retry boundary; only confirmed 40001/40P01 aborts retry after successful rollback/close. A callback leaving an aborted or ended transaction is rejected. Unacknowledged non-retryable COMMIT raises CommitOutcomeUnknown and requires reconciliation; a close failure after successful COMMIT raises TransactionCleanupError with outcome='committed', never a retry. Success is returned only after acknowledged COMMIT and successful connection cleanup. Do not place external side effects or callback-owned commits inside it.

Run the reproducible, dependency-free fixture tests from the postgresql directory:

~~~bash
python3 scripts/017-test-transaction-retry-pattern.py
~~~

Fixture tests of its orchestration do not verify real PostgreSQL conflicts, pool integration or application idempotency. Production testing must include all three.

## 7. Acceptance and cleanup

| Evidence | Required observation |
|---|---|
| Cached overwrite | Two RC successes leave 80 |
| Atomic change | Both decrements preserved; final 70 |
| RR same-row conflict | 40001, then 25P02 before rollback |
| RR retry | Fresh 90 becomes 70 |
| RR write skew | Both commit; on-call invariant false |
| Serializable schedule | At least one 40001; incompatible result cannot commit |
| Business retry | Fresh decision declines last-worker removal |
| Observer | Actual session/lock metadata; no inference from missing blockers alone |
| Restoration | Fixture schema absent; original topology/probe healthy |

Retain ordered session actions, isolation levels, actual SQLSTATEs, commit outcomes and invariant checks. Keep statement timing/labels so another operator can reproduce the schedule.

In A/B, roll back any remaining transaction and exit using \q. C verifies no remaining tagged actor session and drops only the marked fixture; no reset is needed immediately before dropping:

~~~bash
python3 scripts/017-isolation-lab.py observe
python3 scripts/017-isolation-lab.py cleanup
bash scripts/004-operations-lab.sh verify
~~~

Require fixture_removed=1 and original primary/two-standby/probe success. The cleanup transaction checks the ownership and unique token on the schema and both tables under bounded locks and refuses active experiment sessions. It never uses CASCADE or terminates unrelated clients. If lock timeout, unknown objects, a restarted primary or incomplete marker is observed, stop and inspect protected evidence; use a fresh disposable root for a full rerun.

No global/default isolation setting, role attribute, password or HBA policy changed. Full lab acceptance remains pending.

[Return to Chapter 017](../chapters/017-isolation-levels-and-application-failure-patterns.md) · [Course index](../README.md)
