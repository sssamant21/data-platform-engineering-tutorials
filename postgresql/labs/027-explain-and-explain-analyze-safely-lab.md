# Lab 027 — Estimated Plans, Execution and Side Effects

Audience: DBRE/SRE. PostgreSQL 18; Chapter 004 disposable primary only.
[Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)

[Chapter](../chapters/027-explain-and-explain-analyze-safely.md) · [Controller](../scripts/027-plan-lab.py) · [Read modes](../scripts/027-read-plan.sql) · [Write modes](../scripts/027-write-plan-rollback.sql) · [Offline summary](../scripts/027-plan-summary.py) · [Regression tests](../validation/test_ch027_plan_lab.py)

## 1. Provision a disposable fixture

Run from repository root as the non-root Chapter 004 owner, with PG_LAB_ROOT set to the original isolated lab root. Use only one operator, no other application/DDL activity against this fixture and no concurrent maintenance or restart. Python 3 and PostgreSQL 18 psql are required. Do not invoke the internal SQL files directly.

~~~bash
python3 postgresql/scripts/027-plan-lab.py provision
~~~

The controller uses explicit IPv4, port 55432, ops_lab, SCRAM credentials, clean libpq environment and the shared Chapter 012 primary identity checks. The same SQL session verifies role, server-start identity, exact version and database OID before dispatch. Provisioning creates a tagged schema with 20,000 synthetic rows, one group index and a separate sequence-backed mutation table. The subsequent guard verifies the recorded schema and relation OIDs, owners, catalog signature and tags; it rejects unexpected triggers, rules, inheritance or row security. These checks assume exclusive operator control, not a security boundary against concurrent administrators.

The private evidence directory is created exclusively at PG_LAB_ROOT/evidence-027 with mode 0700. Artifacts are mode 0600 using exclusive file creation. A prior run, existing schema, changed fixture or uncertain provisioning is a stop condition, not permission to overwrite. No passwords are printed.

## 2. Compare estimated and executed plans

~~~bash
python3 postgresql/scripts/027-plan-lab.py estimated
python3 postgresql/scripts/027-plan-lab.py executed
python3 postgresql/scripts/027-plan-lab.py repeat
~~~

Consult each action's verified receipt, raw plan JSON and summary JSON in the private evidence directory. The separate attempt/result receipts and captured stdout/stderr document dispatch and psql exit; only the verified receipt establishes that the controller's expected evidence checks passed. A failed/partial capture is not a plan. Do not share raw evidence without review.

The fixed query returns three outer IDs and counts a three-ID range for each. Compare estimated and actual output per invocation; locate the correlated subplan and interpret its loops. If a node averages three rows over three loops, approximately nine output rows traverse that node, not nine additional business rows. The controller checks the root cardinality but does not require a particular access path or exact inner loops.

ANALYZE executes the statement inside a read-only transaction. TIMING OFF avoids per-node clock measurement, not execution or all overhead. BUFFERS remains measured. Repeat evidence can differ with buffer/OS cache and concurrent host load; no cache flush or restart is permitted. Never add parent and child inclusive buffers/times. LIMIT can stop producers early and changes the query; it does not bound aggregate, join or sort input universally.

## 3. Demonstrate a planning lock timeout

Open a second terminal as the same lab owner with the same PG_LAB_ROOT and repository root. Start the fixed holder (admin only because it owns the table):

~~~bash
python3 postgresql/scripts/027-plan-lab.py holder
~~~

It obtains ACCESS EXCLUSIVE NOWAIT, rechecks fixture identity, prints HOLDER_READY and holds for 30 seconds before rolling back. When ready, promptly run this in the original terminal:

~~~bash
python3 postgresql/scripts/027-plan-lab.py locked-estimate
~~~

The expected 500 ms lock failure is accepted only when psql returns its script-error exit code, the same-session guard succeeded, verbose SQLSTATE is exactly 55P03 and the same PID/backend-start pair owns the granted lock on the exact fixture relation before and after. The failed capture remains private diagnostics; no plan file is created. Other errors and client deadlines are not success.

After the holder finishes successfully:

~~~bash
python3 postgresql/scripts/027-plan-lab.py recovered
~~~

Verify a fresh estimated plan. If holder timing, permissions or identity checks fail, stop and inspect; do not alter receipts or force the expected result. Recreating the demonstration requires a fresh disposable lab, not replaying a prior action.

## 4. Observe rollback and sequence behavior

~~~bash
python3 postgresql/scripts/027-plan-lab.py write-estimate
python3 postgresql/scripts/027-plan-lab.py write-execute
~~~

The known INSERT RETURNING uses a dedicated sequence. Both modes require an untouched fixture (zero rows, last_value=1, is_called=false), confirmed again in the SQL transaction. Estimated planning leaves this state unchanged. Analyzed execution uses one sequence value; rollback leaves zero rows and last_value=1, is_called=true. This is the first value consumed, not a change of the numeric last_value to 2.

The mutation attempt receipt is created exclusively **before** execution. A timeout, process crash or lost acknowledgement is not proof that no sequence value was consumed. Never rerun or remove the receipt. Inspect private evidence and use a fresh disposable lab if needed. Do not call nextval to check the state. Review WAL and buffer observations without requiring a fixed WAL byte count or plan node type. Rollback does not undo sequence advancement, generated WAL, resource work or external effects.

## 5. Verify read-only and generic-plan boundaries

~~~bash
python3 postgresql/scripts/027-plan-lab.py read-only-negative
python3 postgresql/scripts/027-plan-lab.py generic
python3 postgresql/scripts/027-plan-lab.py prepared-custom
python3 postgresql/scripts/027-plan-lab.py prepared-generic
~~~

The first action executes EXPLAIN ANALYZE SELECT nextval on the non-temporary sequence inside READ ONLY. It must return exact SQLSTATE 25006 and the mutation state must be unchanged. The failed transaction is rolled back on psql disconnect; the controller verifies state in a fresh guarded app session. Read-only is not a sandbox for external side effects.

GENERIC_PLAN estimates the parameter-independent query with a typed predicate inferred from grp; it cannot be combined with ANALYZE. The prepared modes explicitly PREPARE a typed integer lookup and use SET LOCAL plan_cache_mode to force custom/generic estimates of the same lookup, then DEALLOCATE and roll back. These estimates do not reproduce the driver's automatic plan choice or measure execution. The group distribution is uniform; do not expect a meaningful runtime difference.

## 6. Offline checks and cleanup

The regression suite uses synthetic plans and mocked controller behavior, not a live server.

~~~bash
python3 -m unittest discover -s postgresql/validation -p test_ch027_plan_lab.py -v
~~~

After all actors have exited, clean up:

~~~bash
python3 postgresql/scripts/027-plan-lab.py cleanup
~~~

Cleanup verifies exact recorded fixture metadata, no tagged active actors, obtains both table locks NOWAIT, rechecks identity, drops only the two known tables (including the owned sequence) and schema without CASCADE, then checks schema absence. Failed/uncertain cleanup requires inspection and owner-led recovery; no automatic retries. Preserve evidence. No server-wide settings were changed.

Acceptance: verified estimated/executed/repeat and recovered plans, correct row/loop explanation, matching holder and exact lock SQLSTATE, write estimate and one analyzed rollback with sequence advancement, read-only rejection with unchanged state, generic and prepared estimates, and verified cleanup. Offline checks alone do not establish actual PostgreSQL behavior.

[Return to Chapter 027](../chapters/027-explain-and-explain-analyze-safely.md) · [Course index](../README.md)
