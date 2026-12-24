# Lab 018 — Lock Chains, Queued Strong Locks and Deadlocks

**Audience:** DBRE/SRE. **Baseline:** Chapter 004 PostgreSQL 18 Linux lab.
**Duration:** 90–120 minutes; four terminals.
**Status** · [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-011-020.md)

[Chapter](../chapters/018-locks-blocking-chains-and-deadlocks.md) · [Setup](004-reproducible-postgresql-operations-lab.md) · [Guarded helper](../scripts/018-lock-lab.py) · [Provisioning](../scripts/018-provision-lock-lab.sql) · [Reset](../scripts/018-reset-lock-lab.sql) · [Inspector](../scripts/018-lock-chain-inspection.sql)

Actors A/B/C use lab_app; D uses the observer/admin. All target the same primary and only c018_locks fixtures. Prepare the observer terminal before starting waits. Complete each live wait observation/release within its 90-second lock budget; otherwise roll actors back and rerun the phase.

## 1. Guard and provision the disposable fixture

Run from the repository's `postgresql/` directory as the non-root lab owner. Export the same existing Chapter 004 `PG_LAB_ROOT` in all four terminals, finish Chapter 017 cleanup, and reserve this primary exclusively for the lesson. Do not reconnect or change the actor session endpoint mid-phase.

Terminal D:

~~~bash
: "${PG_LAB_ROOT:?Export the disposable Chapter 004 root}"
bash scripts/004-operations-lab.sh verify
python3 scripts/018-lock-lab.py provision
python3 scripts/018-lock-lab.py data
python3 scripts/018-lock-lab.py observe
~~~

Expected rows (1,100),(2,200). The helper verifies the private root, original HBA, PG18 client, primary identity/start time, and tagged schema/table ownership in the actual target connection. It uses a clean libpq environment; credentials are not printed. Occupied schemas, incomplete markers or restarted primaries are refused.

Open the actors separately, each with the same lab root. A:

~~~bash
python3 scripts/018-lock-lab.py a
~~~

B:

~~~bash
python3 scripts/018-lock-lab.py b
~~~

C:

~~~bash
python3 scripts/018-lock-lab.py c
~~~

In each psql terminal verify the actual limits and identity:

~~~sql
SELECT pg_backend_pid(), current_user, current_database(), inet_server_port();
SHOW statement_timeout;
SHOW lock_timeout;
SHOW deadlock_timeout;
SHOW transaction_timeout;
SHOW idle_in_transaction_session_timeout;
~~~

Require the equivalent of 120s statement timeout, 90s lock timeout, one-second deadlock check, disabled transaction_timeout and 10min idle-in-transaction timeout. These are disposable session budgets; the helper refuses an unexpected deadlock/transaction timeout instead of changing global policy. Observer/admin commands remain short and the observer never reads the locked fixture. Do not issue a new command while an actor is waiting. If any unexpected error closes a session, stop and reconcile all transactions; do not silently replace a lost actor.

Record exact PIDs/backend start and this run's unique actor labels. ON_ERROR_STOP is enabled except for the carefully scoped expected-error blocks. ON_ERROR_ROLLBACK is off, so the explicit transaction really becomes aborted after an expected statement error.

## 2. Row chain: C waits for B, B waits for A

A:

~~~sql
BEGIN;
UPDATE c018_locks.probe SET quantity=quantity+10 WHERE id=1;
~~~

Leave A idle in transaction.

B:

~~~sql
BEGIN;
UPDATE c018_locks.probe SET quantity=quantity+20 WHERE id=2;
UPDATE c018_locks.probe SET quantity=quantity+20 WHERE id=1;
~~~

The last statement waits for A; B already holds row 2. D runs `python3 scripts/018-lock-lab.py observe` to confirm B is waiting before C starts.

C:

~~~sql
BEGIN;
UPDATE c018_locks.probe SET quantity=quantity+30 WHERE id=2;
~~~

C waits for B. Do not infer the schedule from terminal order alone. D immediately runs `python3 scripts/018-lock-lab.py observe`. Require blocking edges C→B and B→A, with A a root candidate. Inspect Lock waits, transaction-ID locks, held relation modes and actor transaction state. Exact raw lock rows can vary.

Release only the root in A:

~~~sql
ROLLBACK;
~~~

B's pending UPDATE should complete. C remains blocked because B still holds row 2. D observes again: B is now C's root candidate.

B:

~~~sql
ROLLBACK;
~~~

C's UPDATE completes. C:

~~~sql
ROLLBACK;
~~~

D runs the following only after all three rollbacks, and requires quantities 100/200 and no actor waits:

~~~bash
python3 scripts/018-lock-lab.py data
python3 scripts/018-lock-lab.py observe
~~~

Releasing A alone did not resolve every dependency.

## 3. NOWAIT and SKIP LOCKED

A:

~~~sql
BEGIN;
SELECT id FROM c018_locks.probe WHERE id=1 FOR UPDATE;
~~~

C first opens a transaction, then allows **only** the expected failing statement to return without closing psql:

~~~text
BEGIN;
\set ON_ERROR_STOP off
SELECT id FROM c018_locks.probe WHERE id=1 FOR UPDATE NOWAIT;
\echo nowait_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
~~~

Require 55P03 and the NOWAIT row-lock diagnostic for this fixture. A lock timeout arriving after 90 seconds is not an immediate NOWAIT result. Unexpected success or another error means roll back C and A and stop. C rolls back the failed transaction, then:

~~~sql
ROLLBACK;
BEGIN;
SELECT id FROM c018_locks.probe ORDER BY id FOR UPDATE SKIP LOCKED;
ROLLBACK;
~~~

Expected only ID 2. This is an intentionally incomplete view, not a corrected report. A rolls back.

## 4. Queued strong lock blocks a later reader

D runs `python3 scripts/018-lock-lab.py reset` after all actors finish. A:

~~~sql
BEGIN;
SELECT * FROM c018_locks.probe;
~~~

A holds AccessShareLock through its open transaction.

B:

~~~sql
BEGIN;
LOCK TABLE c018_locks.probe IN ACCESS EXCLUSIVE MODE;
~~~

B waits. The lab's scoped UPDATE grant permits this explicit mode; no owner-level DDL is executed.

D first observes and confirms B has an ungranted AccessExclusiveLock on the fixture and A is blocking it. Only after B is waiting, C runs a plain SELECT outside an explicit transaction:

~~~sql
SELECT * FROM c018_locks.probe;
~~~

C can queue behind B's strong request. D runs `python3 scripts/018-lock-lab.py observe` and records C→B→A, B's ungranted AccessExclusiveLock and C's read request. B is a soft blocker before holding the lock.

A ROLLBACK lets B acquire the lock, but C stays blocked. B ROLLBACK releases it; C returns both rows. This simulates a strong-lock migration convoy without schema changes.

If C ran before B queued, it may complete normally. That is a different schedule; rerun the phase rather than claiming the convoy.

## 5. Controlled opposite-order deadlock

D resets and marks a fresh protected log cursor while all three actors are idle outside transactions:

~~~bash
python3 scripts/018-lock-lab.py reset
python3 scripts/018-lock-lab.py mark-log
~~~

Save the printed window ID. The helper records log file identity/offset, actual actor PID/backend start and primary epoch. Do not rotate or truncate the log during the experiment.

A:

~~~sql
BEGIN;
UPDATE c018_locks.probe SET quantity=quantity+1 WHERE id=1;
~~~

B:

~~~sql
BEGIN;
UPDATE c018_locks.probe SET quantity=quantity+1 WHERE id=2;
~~~

A requests B's row and waits. Submit the expected-error toggle and one UPDATE; wait for a response before entering the following echo/reset.

~~~text
\set ON_ERROR_STOP off
UPDATE c018_locks.probe SET quantity=quantity+1 WHERE id=2;
~~~

D confirms A is waiting for B, then B requests A's row:

~~~text
\set ON_ERROR_STOP off
UPDATE c018_locks.probe SET quantity=quantity+1 WHERE id=1;
~~~

One actor receives 40P01 after deadlock detection, and the other pending UPDATE completes as the victim's locks are released. In **each** actor, after the pending statement returns, enter:

~~~text
\echo second_update_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
~~~

Require exactly one 40P01 and one 00000 with UPDATE 1. Record the actual error and PID; do not assume A or B is the victim. The cycle may disappear before D observes it. If any other SQLSTATE, both fail, or the survivor has no successful update, roll back both and diagnose; do not commit an incomplete operation.

Victim: explicitly ROLLBACK. Survivor: after its successful pending UPDATE completes, COMMIT and require the COMMIT command tag (not ROLLBACK). D:

~~~bash
python3 scripts/018-lock-lab.py data
python3 scripts/018-lock-lab.py observe
# Replace the example window ID with the actual ID printed by mark-log.
python3 scripts/018-lock-lab.py deadlock-log 0123456789abcdef
~~~

The log helper requires the same three actor identities and primary start epoch, reads only the bounded new bytes of the original log file, and retains exactly one matching synthetic deadlock error in private evidence. It rejects rotation/truncation, excessive log growth, missing or multiple matching errors and actor reconnects. Client 40P01 and final rows are still required; a matching server line alone is insufficient. Do not tail or export unrelated raw logs.

Require final quantities 101/201: one full two-row increment committed, the victim's work did not. Record the database deadlock counter and stats_reset as supporting evidence; publication timing/counter history is not an exact standalone pass criterion.

55P03/57014 instead of 40P01 means a budget or schedule failure, not a passing deadlock. Roll actors back, inspect settings and rerun safely.

## 6. Consistent row order prevents this cycle

D runs `python3 scripts/018-lock-lab.py reset`. A:

~~~sql
BEGIN;
UPDATE c018_locks.probe SET quantity=quantity+1 WHERE id=1;
~~~

B:

~~~sql
BEGIN;
UPDATE c018_locks.probe SET quantity=quantity+1 WHERE id=1;
~~~

B waits on row 1. A continues in the agreed order:

~~~sql
UPDATE c018_locks.probe SET quantity=quantity+1 WHERE id=2;
COMMIT;
~~~

B's first UPDATE completes, then B:

~~~sql
UPDATE c018_locks.probe SET quantity=quantity+1 WHERE id=2;
COMMIT;
~~~

D reads the fixture after both commits:

~~~bash
python3 scripts/018-lock-lab.py data
python3 scripts/018-lock-lab.py observe
~~~

Require final quantities 102/202 and both transactions committed without a deadlock. This prevents the fixture's opposite-order cycle; other tables/triggers/advisory resources need their own complete ordering review.

## 7. Acceptance and cleanup

| Evidence | Required observation |
|---|---|
| Row chain | C→B→A; idle root and resource evidence |
| Root release | B continues while C remains blocked |
| Intermediate release | C continues; all phase writes rolled back |
| NOWAIT | Correct immediate 55P03 |
| SKIP LOCKED | Only unlocked row returned |
| Queued strong lock | Later reader waits behind B; original reader is root |
| Deadlock | One 40P01 victim; survivor commits; rows 101/201 |
| Consistent order | Both complete; rows 102/202 |
| Restoration | Exercise objects absent; original topology/probe healthy |

The inspector is bounded to three run-tagged actor labels with expected login, depth eight and 20 prepared-transaction rows. Duplicate labels are refused. The observer reports only metadata; the separate data command refuses actors with open transactions and has a bounded lock wait. The sampled state can change. Reading the fixture itself during a queued/held AccessExclusive lock would also block an observer; run data checks only after release. Do not use an out-of-scope root candidate as automatic termination authorization.

A/B/C roll back any remaining transaction and exit with \q. D:

~~~bash
python3 scripts/018-lock-lab.py observe
python3 scripts/018-lock-lab.py cleanup
bash scripts/004-operations-lab.sh verify
~~~

Require fixture_removed=1 and original primary/two-standby/probe success. The cleanup transaction acquires a bounded exclusive lock, checks both object owner/token markers and absence of tagged sessions, then drops only the table/schema without CASCADE. No global timeout, password, HBA policy or listener changed. Keep sanitized schedules, PIDs/backend starts, lock edges, exact client SQLSTATEs, private correlated log event and final row outcomes. Full lab acceptance remains pending.

If interrupted or a timeout fires, stop issuing business commands, explicitly roll all actors back and inspect before resetting. Do not add CASCADE or terminate unrelated sessions to force cleanup.

[Return to Chapter 018](../chapters/018-locks-blocking-chains-and-deadlocks.md) · [Course index](../README.md)
