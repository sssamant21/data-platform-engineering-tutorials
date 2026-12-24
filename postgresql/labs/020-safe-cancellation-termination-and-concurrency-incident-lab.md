# Lab 020 — Safe Intervention in a Concurrency Incident

Audience: DBRE/SRE. PostgreSQL 18; Chapter 004 disposable primary.
**Status** · [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-011-020.md)
Estimated duration: 60–90 minutes, with incident phases prepared before opening transactions.

[Chapter](../chapters/020-safe-cancellation-termination-and-concurrency-incident-lab.md) · [Guarded helper](../scripts/020-incident-lab.py) · [Snapshot](../scripts/020-concurrency-incident-snapshot.sql) · [Reviewed signal SQL](../scripts/020-reviewed-session-signal.sql) · [Provision SQL](../scripts/020-provision-incident-lab.sql)

## Scenario and safety

A holds row 1. B holds row 2 and waits on row 1. C waits on row 2. Inspect the chain, cancel B, confirm that A remains, reject stale evidence, demonstrate idle cancellation, then terminate the specifically reviewed root blocker A in a second phase.

Every fixture mutation is rolled back; the expected final values are row 1 = 100 and row 2 = 200. Use four terminals A, B, C and O. O is the operator; actors use lab_app, observation uses lab_observer, and only the existing disposable lab_admin can actuate. No OS kill, restart, prepared transaction or global setting change is required.

Actor budgets are 90 seconds for lock waits, 120 seconds for statements, and 180 seconds for transactions and idle-in-transaction time. These are lab guardrails, not production values. Read the entire phase before starting. If a budget expires or a session changes, stop, recover the actors and rebuild the phase with fresh evidence. Never extend a transaction merely to preserve an example.

## 1. Provision the verified disposable fixture

From the repository's postgresql directory, with the Chapter 004 PG_LAB_ROOT set in every terminal, use Python 3 and the PostgreSQL 18 client. Restore the original HBA and finish earlier fixture cleanup. The helper refuses an unverified primary, changed HBA, restarted primary, conflicting fixture, and missing private run marker. Do not run its SQL scripts directly.

In O:

~~~bash
python3 scripts/020-incident-lab.py provision
python3 scripts/020-incident-lab.py data
~~~

Expect exactly two baseline rows. Provision is intentionally not idempotent: do not delete evidence to bypass a refusal. If provisioning was interrupted, inspect the fixture and Chapter 004 environment before starting a new disposable cluster.

Open each actor independently:

~~~bash
# Terminal A
python3 scripts/020-incident-lab.py a
~~~

~~~bash
# Terminal B
python3 scripts/020-incident-lab.py b
~~~

~~~bash
# Terminal C
python3 scripts/020-incident-lab.py c
~~~

In each actor, record the backend identity and effective limits before opening a transaction:

~~~sql
SELECT pg_backend_pid() AS pid, backend_start, application_name
FROM pg_stat_activity WHERE pid=pg_backend_pid();
SHOW lock_timeout;
SHOW statement_timeout;
SHOW transaction_timeout;
SHOW idle_in_transaction_session_timeout;
SHOW idle_session_timeout;
~~~

Expect distinct run-specific suffixes -a, -b, -c and the stated budgets (idle_session_timeout is 0). Do not change application_name, error-handling settings except as explicitly shown, or session timeouts. Do not reconnect automatically if a session exits. The helper uses psql -X with ON_ERROR_STOP enabled by default and a same-session guard before reading commands.

## 2. Build the three-actor blocking chain

A:

~~~sql
BEGIN;
UPDATE c020_incident.balance SET value=101 WHERE id=1;
~~~

Leave A idle inside its transaction.

B:

~~~sql
BEGIN;
UPDATE c020_incident.balance SET value=201 WHERE id=2;
\set ON_ERROR_STOP off
UPDATE c020_incident.balance SET value=102 WHERE id=1;
~~~

The final UPDATE waits. The bounded error-handling override is necessary to retain this psql process after the intended cancellation; do not issue unrelated SQL while it is off. In O confirm B is waiting on A:

~~~bash
python3 scripts/020-incident-lab.py observe
~~~

C:

~~~sql
BEGIN;
UPDATE c020_incident.balance SET value=202 WHERE id=2;
~~~

In O:

~~~bash
python3 scripts/020-incident-lab.py observe
~~~

Expected graph: C → B → A, one distinct actor per label, A idle in transaction, B and C active with Lock wait events. Check exact PIDs/start times and fixture locks. Stop for extra blockers, duplicate labels, prepared-transaction PID zero, cycles, missing actors, or changed state. The snapshot captures successive observations, not an atomic graph. Do not query fixture data while transactions are active.

## 3. Cancel the middle waiter, not the root

In O, review the candidate. This does not send a signal.

~~~bash
python3 scripts/020-incident-lab.py preview cancel b
~~~

Inspect the JSON (action, target label and PID/start/query/xact/state-change times, state, wait event, blockers, full actor_graph) against the observed graph. Compare every actor's PID and backend_start with the original terminal receipts. Confirm only after deciding B is the intended waiter. The review ID is single-use and expires after 30 seconds, enforced again by server-side SQL before actuation; these commands intentionally require the actual displayed ID and are not an automatic pipeline.

~~~bash
read -r -p 'Enter the freshly reviewed B ID: ' REVIEW_B
python3 scripts/020-incident-lab.py signal "$REVIEW_B" --confirm yes
~~~

A matched true acknowledgement is not proof of cancellation or recovery. If no match, false, warning, timeout or uncertain result, stop and observe; never retry the same ID. Obtain a new preview only after a new decision.

B should receive the cancellation diagnostic, typically SQLSTATE 57014. Immediately after the waiting UPDATE ends:

~~~sql
\echo cancel_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
~~~

Require the user-request cancellation reason, not statement or lock timeout. B's explicit transaction is now failed. Demonstrate the secondary error, then recover:

~~~sql
\set ON_ERROR_STOP off
SELECT 1;
\echo failed_transaction_sqlstate :SQLSTATE
\set ON_ERROR_STOP on
ROLLBACK;
~~~

Expect 25P02 for SELECT 1, then successful rollback. PostgreSQL can release locks during transaction abort before explicit ROLLBACK, so C may progress before B issues ROLLBACK. Once C returns UPDATE 1, roll C back:

~~~sql
ROLLBACK;
~~~

If C receives any error or exits, the phase has not passed; stop and inspect. A must remain idle in its original transaction. In O:

~~~bash
python3 scripts/020-incident-lab.py observe
python3 scripts/020-incident-lab.py verify "$REVIEW_B"
python3 scripts/020-incident-lab.py recheck "$REVIEW_B"
~~~

Require B's original PID/start pair outside a transaction, a fresh server ERROR correlated by original PID and unique application label, no remaining blockers from B/C, and A still idle inside its transaction. The helper maps the exact PostgreSQL 18 user-request diagnostic to 57014; record the client SQLSTATE separately. The old review must show stale/no match, not another actuation. Do not replay it.

In A:

~~~sql
ROLLBACK;
~~~

In O:

~~~bash
python3 scripts/020-incident-lab.py data
~~~

Require (1,100) and (2,200).

## 4. Demonstrate why idle cancellation is not transaction recovery

In A, start a new transaction:

~~~sql
BEGIN;
UPDATE c020_incident.balance SET value=111 WHERE id=1;
~~~

B and C must be idle outside transactions. Observe in O:

~~~bash
python3 scripts/020-incident-lab.py observe
~~~

An ordinary preview for cancel a is intentionally refused. The separately named demonstration is allowed only under the explicit idle-A, idle-B, idle-C graph.

~~~bash
python3 scripts/020-incident-lab.py preview idle-cancel-demo a
~~~

After reviewing A's exact identity and original transaction:

~~~bash
read -r -p 'Enter the freshly reviewed idle demonstration ID: ' REVIEW_IDLE
python3 scripts/020-incident-lab.py signal "$REVIEW_IDLE" --confirm yes
python3 scripts/020-incident-lab.py verify "$REVIEW_IDLE"
python3 scripts/020-incident-lab.py observe
~~~

Expect a true signal-delivery acknowledgement but A is still waiting for client input in the same transaction. In PostgreSQL 18 a query-cancel interrupt while reading the next command does not close that idle transaction. This is not permission to use idle cancellation as mitigation. If anything differs, stop the lab and investigate, not escalate automatically.

## 5. Terminate only the reviewed idle root blocker

In B:

~~~sql
BEGIN;
UPDATE c020_incident.balance SET value=112 WHERE id=1;
~~~

In O, observe and review:

~~~bash
python3 scripts/020-incident-lab.py observe
python3 scripts/020-incident-lab.py preview terminate a
~~~

Require B → A, A idle inside the same transaction and C idle outside a transaction. In this lab the owner is deliberately unavailable to finish A's transaction. In production first use owner-directed recovery where feasible and obtain the required authorization.

~~~bash
read -r -p 'Enter the freshly reviewed A termination ID: ' REVIEW_A
python3 scripts/020-incident-lab.py signal "$REVIEW_A" --confirm yes
python3 scripts/020-incident-lab.py verify "$REVIEW_A"
~~~

The SQL uses a positive 3000 ms termination wait. Verification requires the original PID/backend_start pair to be absent, regardless of any new connection, and the fresh FATAL administrative-termination server diagnostic mapped to 57P01. If the client reports a connection error instead of 57P01, retain that distinction. Do not claim a client code you did not see.

B's waiting update should complete with UPDATE 1. B:

~~~sql
ROLLBACK;
~~~

A's original psql process may already have exited; if it is still awaiting input, issue only the following harmless connection probe:

~~~sql
SELECT 1;
~~~

Expect a disconnected-session error or administrative FATAL, not successful work on the original connection. If psql reconnects, treat it as a different backend, quit and do not retry application SQL. Optionally open a fresh guarded A session after the old process exits, compare PID/backend_start and quit; a reused application label is not the old session. In O:

~~~bash
python3 scripts/020-incident-lab.py observe
python3 scripts/020-incident-lab.py data
~~~

Require no remaining blocking edges and exactly (1,100), (2,200). Do not infer application-wide availability from signal results or fixture recovery alone.

## 6. Cleanup and acceptance

Exit all surviving actors with psql's \q; if an actor is in a transaction, explicitly roll it back first. Do not terminate arbitrary sessions for cleanup. In O:

~~~bash
python3 scripts/020-incident-lab.py cleanup
~~~

Cleanup acquires a bounded lock, checks fixture identity and absence of tagged sessions, drops only the tagged table and schema without CASCADE, and verifies removal. A refusal means inspect, not force. Run the original Chapter 004 verification procedure after cleanup. Keep private evidence under the lab root; do not commit logs, credentials, raw SQL or generated run files.

Acceptance requires:

- Three unique actors and the exact initial C → B → A wait graph.
- B's confirmed cancellation with 57014 and correct reason, followed by 25P02 and explicit recovery; original A remains.
- A stale review is rejected in read-only recheck; expired/consumed IDs cannot dispatch again. The final SQL refuses any changed full-graph receipt or server-clock expiry, including a delay opening the signaling connection.
- Idle cancellation acknowledgement leaves A's original transaction alive.
- A termination correlates original PID/start disappearance with the fresh FATAL; B progresses and rolls back.
- Final balances, graph and scoped cleanup verified; unexpected timeout/reconnect/signal outcomes are not counted as pass.
- Distinguish client-observed SQLSTATE from the server diagnostic's source-mapped SQLSTATE.

Full lab acceptance remains pending until these outcomes are observed on a real PostgreSQL 18 disposable instance. Static and mocked helper checks cannot prove backend signaling, lock timing, client behavior or recovery.

[Return to Chapter 020](../chapters/020-safe-cancellation-termination-and-concurrency-incident-lab.md) · [Course index](../README.md)
