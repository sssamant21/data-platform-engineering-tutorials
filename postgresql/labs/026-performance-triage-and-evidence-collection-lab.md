# Lab 026 — Performance Triage Evidence

Audience: DBRE/SRE. PostgreSQL 18. [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)
[Chapter](../chapters/026-performance-triage-and-evidence-collection.md) · [Collector](../scripts/026-collect-lab-triage.sh) · [Guarded fixture helper](../scripts/026-triage-lab.py) · [Snapshot SQL](../scripts/026-triage-snapshot.sql) · [Offline tests](../validation/test_ch026_triage.py)

## Scenario and boundaries

Use the verified Chapter 004 primary, existing roles and credentials on a private single-operator non-root lab host. Distinguish an idle transaction, a lock-waiting request, an active sleep and a strong relation lock. Collect baseline/incident/recovery bundles, then write one evidence-based hypothesis.

No server restart, statistics reset, configuration change, broad session termination or arbitrary EXPLAIN ANALYZE is required. Provisioning and cleanup create/remove one uniquely tagged fixture; the workload's updates and strong lock are rolled back. Collector SQL reads server metadata only, not fixture rows.

Use O for operator, A/B for actors. Export the same PG_LAB_ROOT from Chapter 004 in each terminal, with no concurrent lifecycle or fixture changes. Keep each phase below the actor guards (45s statement, 30s lock, 90s idle-in-transaction and 120s transaction budgets). If a wait or transaction expires, recover and record the real outcome; never fabricate a successful phase.

## 1. Guard, provision and collect baseline

In O, from repository root:

~~~bash
set -euo pipefail
umask 077
python3 postgresql/scripts/026-triage-lab.py provision
bash postgresql/scripts/026-collect-lab-triage.sh --help
~~~

The helper reuses Chapter 012's private path/passfile and SCRAM identity checks, captures the exact primary epoch, database OID and server version, and gates SQL in the same authenticated session. Provisioning creates c026_triage.probe with one row (id 1, value 100), grants narrowly scoped fixture privileges, tags schema/table with a unique run token, and verifies their OIDs. The private provision-attempt.json and run.json receipts prevent reuse or automatic cleanup of unknown objects. Existing schema or attempt is a refusal; investigate rather than using DROP CASCADE or overwriting evidence.

Collect baseline:

~~~bash
capture_phase() {
  local path
  if path="$(bash postgresql/scripts/026-collect-lab-triage.sh "$1")"; then
    printf '%s\n' "$path"
  else
    printf 'Capture incomplete; retained bundle if allocated: %s\n' "$path" >&2
    return 1
  fi
}
baseline_bundle="$(capture_phase baseline)"
python3 -m json.tool "$baseline_bundle/manifest.json"
python3 -m json.tool "$baseline_bundle/database.json"
~~~

Require database_valid true, execution outcome exited with exit_code 0 and validation PASSED. Optional host observations can be absent, clipped or unsuccessful; that is unknown, not zero demand. The capture_phase function prints the retained bundle path to stderr on failure. If the command exits nonzero (and the guarded operator shell exits under set -e), reopen O with the verified root, recover any owned actors promptly, and inspect the private manifest and diagnostics; do not continue using it as a valid sample. The bundle contains the verified source receipt and optional current run token; compare equal source, epoch, version, database OID and run token in all the lab phases.

## 2. Observe the idle transaction

In A and B (separate interactive terminals, repository root):

~~~bash
# A
python3 postgresql/scripts/026-triage-lab.py a
~~~

~~~bash
# B
python3 postgresql/scripts/026-triage-lab.py b
~~~

Each actor is lab_app, has a uniquely tagged application_name, and must pass the same-connection PG18 identity and fixture OID/tag gate before accepting interactive commands. Do not change user, database, session tag or timeout settings after the guard. These are restricted disposable-lab sessions, not a SQL sandbox. In each psql session:

~~~sql
\set VERBOSITY verbose
\set ON_ERROR_STOP off
\set ON_ERROR_ROLLBACK off
\pset pager off
SELECT pg_backend_pid(), backend_start, application_name
FROM pg_stat_activity WHERE pid=pg_backend_pid();
~~~

Record A/B PID, backend_start and run tags. In A:

~~~sql
BEGIN;
UPDATE c026_triage.probe SET value=101 WHERE id=1;
~~~

Leave A idle at its prompt. In O:

~~~bash
held_bundle="$(capture_phase held-transaction)"
python3 -m json.tool "$held_bundle/database.json"
~~~

Require A's original identity, state idle in transaction, nonnegative transaction_age_ms and idle_age_ms and null active_age_ms. An uncommitted value is not consumer-visible. query_start is the last query's start for an idle session, not a running duration.

## 3. Observe a blocked request and owner rollback

In B:

~~~sql
BEGIN;
UPDATE c026_triage.probe SET value=102 WHERE id=1;
~~~

While B is waiting, O promptly captures:

~~~bash
blocked_bundle="$(capture_phase blocked-request)"
python3 -m json.tool "$blocked_bundle/database.json"
~~~

Require B's original PID/start and tag, active state with Lock wait, blocker_status LOOKUP_NONEMPTY and A's PID in blocker_pids. Confirm A's original PID/start/tag and open idle transaction in the same cohort. Look at selected_session_count, session_cohort_clipped, blocker_lookup_count, distinct_blocker_count and blocker_ids_clipped. If A is not visible, the lookup is skipped/empty or the identity changed, the direct chain is not established; obtain fresh bounded evidence, not a stale PID intervention. Even a complete-looking cohort is not atomic.

Write the initial hypothesis: B is delayed acquiring a lock associated with A's open transaction. Confirm it with the controlled one-row workload and B's progress after A's rollback. The cause of the open application transaction would require application/trace evidence in production.

In A issue ROLLBACK. B's UPDATE should complete (confirm the actual result and absence of SQLSTATE error), then B ROLLBACK. In O:

~~~bash
recovered_bundle="$(capture_phase recovered)"
python3 -m json.tool "$recovered_bundle/database.json"
python3 postgresql/scripts/026-triage-lab.py data
~~~

Require original B idle with no open transaction or lock wait, and A idle outside a transaction. The guarded observer data check verifies that the exact fixture's value is 100 only when tagged actors have no open transaction. The recovery action was owner rollback; no administrative cancellation/termination. If B got SQLSTATE 55P03 or 57014 first, roll it back explicitly, record the real error and use fresh identities/evidence if you repeat. A recovered SQL statement is not a recovered consumer SLO.

## 4. Observe active work without implying CPU saturation

In A, outside a transaction:

~~~sql
SELECT pg_sleep(20);
~~~

In O, while sleep is still active:

~~~bash
sleep_bundle="$(capture_phase active-sleep)"
python3 -m json.tool "$sleep_bundle/database.json"
~~~

Require original A active and the PG18 Timeout/PgSleep wait while the sleep runs. The active age now describes the current statement; blocker_status is NOT_OBSERVED_LOCK_WAIT, not proof that no other lock exists. A slow active statement is not necessarily CPU-intensive. Verify that the observed statement completed before progressing.

Review optional host files with their manifest outcome, exit code, truncation and capture windows. ps percentages can be lifetime averages and include other visible postgres clusters; vmstat's initial line has a different baseline from interval lines. df describes the filesystem of the primary data directory, not every WAL/tablespace device, IOPS or storage latency. Data is limited to the collector namespace and is not automatically mapped to a container cgroup or cloud disk.

Do not artificially exhaust CPU, fill disk or cause OOM. List independent interval CPU/throttling, storage/device and memory/cgroup evidence that would support a real hypothesis.

## 5. Prove collection does not read the strongly locked fixture

Quit A after confirming the sleep ended. Open the named strong-lock actor in a fresh interactive terminal:

~~~bash
python3 postgresql/scripts/026-triage-lab.py strong
~~~

This remains lab_app. The role's UPDATE grant on the exact tagged fixture is sufficient for ACCESS EXCLUSIVE under PostgreSQL 18; no interactive superuser session or additional grant is needed. In that actor:

~~~sql
SELECT pg_backend_pid(), backend_start, application_name
FROM pg_stat_activity WHERE pid=pg_backend_pid();
BEGIN;
LOCK TABLE c026_triage.probe IN ACCESS EXCLUSIVE MODE NOWAIT;
SELECT mode, granted FROM pg_locks
WHERE pid=pg_backend_pid()
  AND relation='c026_triage.probe'::regclass
  AND mode='AccessExclusiveLock';
~~~

Require the exact granted AccessExclusiveLock and record the actor PID/start/tag. NOWAIT refuses if another owner holds a conflicting lock; roll back and resolve the actor rather than forcing it. In O while the lock is held:

~~~bash
strong_bundle="$(capture_phase strong-lock)"
python3 -m json.tool "$strong_bundle/manifest.json"
python3 -m json.tool "$strong_bundle/database.json"
~~~

Require a valid metadata capture and matching strong-lock actor still in its open transaction. Confirm the strong actor's lock is still granted, then ROLLBACK and quit it. This demonstrates metadata capture while that relation lock is held, not a guarantee that metadata inspection never waits on catalog/lock-manager resources. The collector never reads fixture rows, runs arbitrary application SQL or estimates relation size. Do not run the fixture data check during the held lock.

## 6. Interpret evidence limits and partial capture

| Artifact | Meaning |
|---|---|
| database.json | Version 2 validated metadata, written only after all execution/identity/schema checks pass |
| database.stdout / database.stderr | Restricted raw psql output, including the initial same-session guard and any diagnostics |
| filesystem.txt, vmstat.txt, processes.txt and corresponding stderr | Optional bounded host evidence |
| manifest.json | Version 2, label/run token, source/epoch/OID/version, phase and per-command UTC time windows, outcomes, exit codes, truncation, validation status and SHA-256 digests |

Check the manifest even when optional data files exist. A deadline, nonzero exit, spawn failure, unavailable utility, clipped output or failed validation is explicit; an unvalidated database capture never has database.json. Execution and validation status are distinct. Retained stream bytes are capped at 512 KiB; collection commands are time-bounded, but the cap is not a host memory quota or arbitrary-command sandbox. Retain all files privately (0600) inside the unique 0700 bundle, including application_name/role metadata and raw diagnostic text; never paste unchecked raw files into a public ticket.

The activity cohort is limited to 50 sessions, prioritized for active lock waits then older transactions. The collector makes at most ten direct blocker calls only for observed active Lock waiters and retains at most 20 distinct blocker IDs per lookup.

| blocker_status | Interpretation |
|---|---|
| NOT_OBSERVED_LOCK_WAIT | No blocker call was made for this session; IDs are null |
| SKIPPED_BUDGET | Lock waiter was observed but lookup budget was exhausted; IDs are null |
| LOOKUP_EMPTY_OR_CHANGED | Lookup returned no blockers at that moment; IDs are an empty array |
| LOOKUP_NONEMPTY | Direct IDs observed, possibly clipped; PID zero can mean a prepared transaction |

Lookups and activity observation are not an atomic graph. Duplicate parallel-worker IDs are deduplicated before the distinct cap; an absent upstream row remains unresolved. Use a fresh targeted Chapter 018/020 graph/identity check if a decision requires it; do not call pg_blocking_pids in a tight polling loop. Snapshot-mode statistics use a separate statistics_snapshot_at clock; missing timing is not zero. The validator checks millisecond ages against the activity observation clock. Query IDs and cumulative bigint counters are exact decimal strings (query ID signed, counters nonnegative); null query IDs are unavailable.

For interval counter analysis, capture through Chapter 022's dedicated collector/delta helper, not by feeding this different v2 schema directly into that helper. Preserve before/after identity, reset markers, sample times and tracking conditions. If pg_stat_statements is unavailable after Chapter 023 restoration, note that fact; never preload/restart or reset statistics for the evidence pack.

Use labeled synthetic partial evidence and offline orchestration fixtures to discuss incomplete capture. Do not corrupt real credentials or disable statistics to simulate a collection failure.

## 7. Clean up and record the triage decision

Close any remaining A/B/strong actors with ROLLBACK where applicable and the psql quit command. In O:

~~~bash
python3 postgresql/scripts/026-triage-lab.py data
python3 postgresql/scripts/026-triage-lab.py cleanup
~~~

Cleanup requires the original run source and database/schema/table OIDs, fixture tags and ownership, no tagged actor connections, and a bounded exclusive fixture lock. It rechecks identity under that lock, drops only the exact table/schema without CASCADE in one transaction, verifies the schema is absent, and records a private cleanup receipt. Unexpected dependencies, waiting sessions, missing receipt or changed epoch are a stop-and-investigate condition. No statistics, server settings or roles were modified.

Produce a short incident narrative with impact and observation window, verified source/actor identities, lock mechanism, owner rollback and B's recovery, final value 100, metadata capture under the strong lock, evidence limits and residual uncertainty. Reject unsupported conclusions that active means CPU saturation, buffer misses equal physical reads, filesystem utilization proves IOPS saturation or a successful lab statement proves real service SLO recovery.

Acceptance requires observed baseline, held-transaction, blocked-request, recovered, active-sleep and strong-lock phases; matching identities; validated database evidence, real client outcomes, final value 100, checked cleanup receipt and a defensible triage narrative. Offline checks do not verify live PostgreSQL activity/wait visibility, lock behavior, statistics publication or workload recovery.

## Offline regression tests

~~~bash
python3 -m unittest discover -s postgresql/validation -p 'test_ch026_triage.py' -v
~~~

These are synthetic schema/identity/clock/budget and mocked orchestration checks. They do not connect to PostgreSQL.

[Return to Chapter 026](../chapters/026-performance-triage-and-evidence-collection.md) · [Course index](../README.md)
