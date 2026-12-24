# Lab 019 — Transaction Age and Timeout Recovery

**Audience:** DBRE/SRE. **Baseline:** PostgreSQL 18, disposable Chapter 004 primary. **Duration:** 75–100 minutes. **Status** · [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-011-020.md)

[Chapter](../chapters/019-long-transactions-idle-sessions-and-transaction-timeouts.md) · [Setup](004-reproducible-postgresql-operations-lab.md) · [Guarded helper](../scripts/019-timeout-lab.py) · [Provisioning](../scripts/019-provision-timeout-lab.sql) · [Metadata inspector](../scripts/019-transaction-age-inspection.sql)

## 1. Guard, provision and connect

Run from the repository's `postgresql/` directory as the non-root lab owner. Export the **same** existing Chapter 004 PG_LAB_ROOT in each of three terminals A, B and O. Finish earlier labs and reserve the primary exclusively. The helper uses the original Chapter 004 HBA and private credential file, verifies actual primary/role/version/data path/start epoch, and tags the owned schema/table and sessions with a private run token. It refuses occupied or incomplete fixtures and a changed primary epoch.

O:

~~~bash
: "${PG_LAB_ROOT:?Export the disposable Chapter 004 root}"
bash scripts/004-operations-lab.sh verify
python3 scripts/019-timeout-lab.py provision
python3 scripts/019-timeout-lab.py data
python3 scripts/019-timeout-lab.py observe
~~~

Expected fixture (1,100). Do not print the passfile or blindly drop an occupied schema.

A:

~~~bash
python3 scripts/019-timeout-lab.py a
~~~

B:

~~~bash
python3 scripts/019-timeout-lab.py b
~~~

At each psql terminal:

~~~sql
SELECT pg_backend_pid(), backend_start
FROM pg_stat_activity WHERE pid=pg_backend_pid();
SHOW statement_timeout;
SHOW lock_timeout;
SHOW transaction_timeout;
SHOW idle_in_transaction_session_timeout;
SHOW idle_session_timeout;
~~~

Require equivalent session values 30s, 2s, 120s, 60s, and disabled idle-session timeout. Record PID/backend_start. ON_ERROR_STOP is on except the explicit expected-error blocks below, and ON_ERROR_ROLLBACK is off so savepoints do not hide transaction failure. If a session exits unexpectedly, stop and reconcile. No reconnect or endpoint switch mid-phase.

O uses the following read-only monitoring command throughout:

~~~bash
python3 scripts/019-timeout-lab.py observe
~~~

This reads only metadata for this run's tagged actors; it never reads the locked fixture or exports query text. Its own effective settings do not describe the other backends. Use the data command only after actors complete/roll back.

## 2. Active work, idle transaction and retained locks

In A:

~~~sql
BEGIN;
UPDATE c019_timeouts.probe SET value=101 WHERE id=1;
SELECT pg_sleep(8);
~~~

O collects during sleep. Require active with transaction and statement age, and note the wait event (server-side sleep is still an active query). Once A returns, wait briefly and collect again without issuing SQL in A. Require the same backend identity, idle in transaction, and growing idle age. Keep both observations within A's 60s idle and 120s transaction budget.

In B:

~~~text
BEGIN;
\set ON_ERROR_STOP off
UPDATE c019_timeouts.probe SET value=102 WHERE id=1;
\echo lock_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
~~~

Require 55P03 and the lock-timeout diagnostic, not a random connection error or success. If different, roll both actors back and investigate. Only after 55P03:

~~~text
\set ON_ERROR_STOP off
SELECT 1;
\echo aborted_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK;
~~~

Require 25P02, then successful ROLLBACK in B. Roll back A. O:

~~~bash
python3 scripts/019-timeout-lab.py data
~~~

Require value 100 and original B backend still usable. An idle-in-transaction state is evidence of an open transaction, not proof of the exact resource it retains.

## 3. Statement cancellation and explicit recovery

A, outside a transaction:

~~~text
SET statement_timeout='2s';
BEGIN;
UPDATE c019_timeouts.probe SET value=103 WHERE id=1;
\set ON_ERROR_STOP off
SELECT pg_sleep(6);
\echo statement_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
~~~

Require 57014 and a statement-timeout diagnostic. If different, ROLLBACK and stop. O may inspect the aborted state within the actor budgets.

A:

~~~text
\set ON_ERROR_STOP off
SELECT 1;
\echo aborted_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK;
SELECT pg_backend_pid(), backend_start
FROM pg_stat_activity WHERE pid=pg_backend_pid();
SELECT value FROM c019_timeouts.probe WHERE id=1;
~~~

Require 25P02, original PID/start survives and value 100 after rollback.

Compare autocommit while the 2s statement budget remains active and no explicit transaction is open:

~~~text
\set ON_ERROR_STOP off
SELECT pg_sleep(6);
\echo autocommit_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
SELECT 1;
SET statement_timeout='30s';
~~~

Require original statement timeout 57014 followed by a successful SELECT without explicit rollback, and restore the baseline.

## 4. SET LOCAL restoration

A:

~~~text
SHOW statement_timeout;
BEGIN;
SET LOCAL statement_timeout='1s';
SHOW statement_timeout;
\set ON_ERROR_STOP off
SELECT pg_sleep(3);
\echo local_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK;
SHOW statement_timeout;
~~~

Require 57014, then baseline 30s restored after ROLLBACK (values may be displayed in equivalent units). Repeat with success:

~~~sql
BEGIN;
SET LOCAL statement_timeout='1s';
SELECT 1;
COMMIT;
SHOW statement_timeout;
~~~

Require acknowledged COMMIT and 30s restored. SET inside an explicit transaction has different commit/rollback semantics; no login defaults are changed.

## 5. Fatal timeout trials with original-connection evidence

Finish all A/B transactions first; preferably exit A/B using `\q` if they are no longer needed. O runs each trial as a **fresh noninteractive psql process**. Each trial records its own backend PID/start, arms a fixed experiment, uses session-only settings, checks the exact fresh FATAL diagnostic in the original protected stderr log, verifies no replacement or original connection remains, and confirms fixture (1,100) afterward. No trial commits, including an unexpectedly successful timeout probe.

The helper keeps only selected synthetic evidence in `evidence-019`, not raw client or server logs. It requires the original Chapter 004 text prefix/stderr logging, exclusive use of the lab and no log rotation during observation. A psql exit code alone is not proof of the SQLSTATE. Client FATAL SQLSTATE is recorded when available; otherwise the exact correlated server diagnostic is classified using PostgreSQL 18 source and the SQLSTATE reference. Generic socket errors alone fail acceptance. The helper uses no automatic reconnect. A separate real driver/pool test is still required.

### Idle inside a transaction

~~~bash
python3 scripts/019-timeout-lab.py idle-tx
~~~

The new actor uses idle_in_transaction_session_timeout=5s and a much longer total transaction budget. It starts a transaction, updates the synthetic row to 104 without commit, then waits client-side for 8s before attempting another query. Expect termination due to idle-in-transaction timeout (25P03), original connection loss and unchanged committed value 100.

### Idle outside a transaction

~~~bash
python3 scripts/019-timeout-lab.py idle-plain
python3 scripts/019-timeout-lab.py idle-control
~~~

The first trial uses idle_session_timeout=5s and waits client-side for 8s outside a transaction. Require the correlated idle-session timeout FATAL (57P05). In the control, idle_session_timeout=0; the same client wait must preserve the **same** PID/backend_start within its process. Both finish with the fixture unchanged.

### Total transaction budget while active

~~~bash
python3 scripts/019-timeout-lab.py total
~~~

The trial sets transaction_timeout=5s, starts a transaction, changes the fixture to 105 without commit, and runs a server-side sleep of 8s. Statement timeout remains longer, lock timeout remains bounded, and competing idle timeouts are disabled in that isolated session. Require terminal 25P04, original backend absence and value 100. The elapsed wall time may vary.

### Cumulative transaction time versus separate statement budgets

~~~bash
python3 scripts/019-timeout-lab.py cumulative
python3 scripts/019-timeout-lab.py cumulative-control
~~~

The first process executes three separate 2s sleeps inside one transaction with statement_timeout=3s and transaction_timeout=5s. Require first two steps succeed; total transaction timeout 25P04 prevents completion of the third. Human typing delay is eliminated by an input script; scheduling/load may still affect results. In the control, transaction_timeout=0 and the same per-statement budget; all three steps must complete and the process rolls back. The control must retain the same PID/start through completion. Prepared transactions are not part of this lab.

If a different timeout wins, an actor reconnects, the log window changes, or another error occurs, the helper refuses acceptance. Stop, inspect the owner's evidence, and retry only after the primary/fixture state is understood.

## 6. Cleanup and evidence

ROLLBACK any remaining actor transaction and exit A/B with `\q`. O:

~~~bash
python3 scripts/019-timeout-lab.py observe
python3 scripts/019-timeout-lab.py cleanup
bash scripts/004-operations-lab.sh verify
~~~

Require no tagged actors, fixture_removed=1 and the original topology/probe. Cleanup takes a bounded exclusive lock, rechecks the owned schema/table's run markers and absence of tagged sessions, and drops only the fixture in one transaction without CASCADE. It does not terminate unrelated sessions or reset role/database defaults. Lock timeout or unknown ownership is a stop condition.

| Trial | Required evidence |
|---|---|
| Active and idle | Same PID/start, distinct state and clock fields |
| Lock timeout | 55P03 then 25P02 and rollback |
| Statement timeout | 57014, then 25P02; same backend survives; value 100 |
| Autocommit comparison | 57014 then successful SELECT without ROLLBACK |
| SET LOCAL | 30s restored after rollback and commit |
| Idle transaction | New matching 25P03 diagnostic; original absent; value 100 |
| Idle plain/control | New matching 57P05 diagnostic; same backend survives control |
| Total budget | New matching 25P04 diagnostic during active work; value 100 |
| Cumulative/control | First two steps then 25P04; all three complete in control |
| Cleanup | No actors; fixture removed; original topology healthy |

Record exact server version, actor session settings, observed versus classified SQLSTATE, private evidence file and final row state. Runtime acceptance remains Pending until the experiment is actually run.

[Return to Chapter 019](../chapters/019-long-transactions-idle-sessions-and-transaction-timeouts.md) · [Course index](../README.md)
