# Lab 023 — Query Families and Interval Rankings

PostgreSQL 18; DBRE/SRE only. [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)
Estimated duration: 60 minutes.

[Chapter](../chapters/023-query-statistics-with-pg-stat-statements.md) · [Guarded helper](../scripts/023-query-statistics-lab.py) · [Collector](../scripts/023-query-statistics-snapshot.sql) · [Ranking helper](../scripts/023-query-window-rank.py)

## Scope

Use only Chapter 004's disposable, loopback primary and two recovering standbys. The experiment temporarily restarts the primary with fixed preload options, creates a uniquely tagged database c023_queries, and restores normal startup after cleanup. Standbys remain running; the controller verifies two streaming senders and replicated probe before and after each restart.

No configuration file is edited, no global statistics reset is performed, and no arbitrary startup options are accepted. Use a trusted exclusive operator; close all earlier lab clients and finish earlier fixtures. Never run these commands against a supervised production server.

## 1. Preflight and activate temporary collection

From the repository's postgresql directory as the non-root Chapter 004 owner, with PG_LAB_ROOT set:

~~~bash
bash scripts/004-operations-lab.sh verify
PG_LAB_CONFIRM_PGSS=yes bash scripts/004-operations-lab.sh restart-primary-pgss
~~~

This explicitly confirmed controller action checks owned paths and process identity, loopback server identity, original empty preload list and auto query ID configuration on disk and at runtime, extension availability, no existing c023_queries database or other client sessions, and replication health. It uses its existing root lock and fixed pg_ctl options:

- shared_preload_libraries = pg_stat_statements
- compute_query_id = on
- pg_stat_statements.track = top
- pg_stat_statements.track_utility = off
- pg_stat_statements.track_planning = off
- pg_stat_statements.save = off

The last setting prevents loading/saving prior module statistics for this isolated exercise. The special start is neither a generic configuration override nor a managed-service runbook.

If any precondition fails, investigate rather than overwrite. A matching PostgreSQL 18 extension package is required; package names vary by distribution. A control file's availability cannot guarantee the library will load. If startup fails, inspect the guarded controller's status and log. A timeout does not prove the primary stopped.

~~~bash
bash scripts/004-operations-lab.sh primary-status
bash scripts/004-operations-lab.sh primary-log
~~~

If verified stopped with both original standbys running, use the controller's normal start-primary (no temporary flags). If the temporary primary is running, close clients and use restore-primary-pgss only after the isolated database is absent. Do not delete PID files, issue unmanaged pg_ctl commands, or blindly retry.

## 2. Install the interface and seed query families

In the temporary active primary:

~~~bash
python3 scripts/023-query-statistics-lab.py provision
python3 scripts/023-query-statistics-lab.py seed
~~~

The helper uses original Chapter 012 HBA/SCRAM guards, primary start identity, same-session endpoint/database/role checks and exact temporary collection policy. It creates an isolated template0 database owned by lab_admin, tags it, restricts CONNECT, installs the extension in public, and creates a tagged synthetic table with 5,000 rows. Private receipts retain the database, role and extension OIDs. Existing or incompletely provisioned state is a refusal, not permission to remove it.

The application role cannot inspect `shared_preload_libraries` on this cluster. Before seed, workload and timeout commands, the helper checks the preload list in a read-only observer session. The setting requires a restart to change. Each application session checks the same primary start time, fixture identity and visible collection settings. If either check fails, stop and inspect the configuration. Keep the application role restricted.

The helper runs three workload statements under lab_app during seeding: one lookup of payload length, one group scan of lengths, and one 50 ms sleep. Lookup returns 512; scan returns 25,600. It obtains each query identifier via guarded EXPLAIN (VERBOSE, FORMAT JSON) without ANALYZE, discards the plans and stores the three signed identifiers in families.json. Require three distinct identifiers and verify they exist as completed entries in the baseline. EXPLAIN itself does not execute these statements; verify the matching identities rather than assuming.

No raw query text or payload appears in the saved statistics. Safety guards themselves issue queries; their entries can also appear in the same cohort and must not be mistaken for the fixture families.

## 3. Capture text-free samples and run the interval

In O:

~~~bash
evidence="$PG_LAB_ROOT/c023-evidence"
python3 scripts/023-query-statistics-lab.py capture before.json
python3 -m json.tool "$evidence/families.json"
python3 -m json.tool "$evidence/before.json"
python3 scripts/023-query-statistics-lab.py workload
python3 scripts/023-query-statistics-lab.py capture after.json
python3 scripts/023-query-window-rank.py "$evidence/before.json" "$evidence/after.json"
~~~

The collector invokes pg_stat_statements(false) for the exact connected database and lab_app role, without retrieving query text. It records a schema-v2 sample, exact OIDs and collection policy, before/after global reset and deallocation markers, capture times, and entry epochs. More than 200 entries, missing visibility, changed retention or invalid output are refused; only a complete validated JSON document is written privately under a new filename.

The bounded workload runs 40 lookups, 10 scans and three sleeps as individual top-level commands. Require matching query IDs with call deltas 40, 10 and 3 respectively; other helper/guard entries may be observed. Do not interpret a valid envelope with exclusions as full acceptance.

Compare intervals under different ranking criteria:

~~~bash
python3 scripts/023-query-window-rank.py "$evidence/before.json" "$evidence/after.json" --rank-by calls
python3 scripts/023-query-window-rank.py "$evidence/before.json" "$evidence/after.json" --rank-by mean --min-calls 3
python3 scripts/023-query-window-rank.py "$evidence/before.json" "$evidence/after.json" --rank-by shared_reads
~~~

Sleep often dominates elapsed time; lookup dominates call volume among the three families. Actual execution timing, plan and buffer behavior depend on the host. An average is not a percentile; elapsed backend time is not CPU. Guard queries contribute separately.

## 4. Show that execution failures are not successful calls

Capture a fresh baseline, then run a controlled timeout:

~~~bash
python3 scripts/023-query-statistics-lab.py capture before-error.json
python3 scripts/023-query-statistics-lab.py failure
python3 scripts/023-query-statistics-lab.py capture after-error.json
python3 scripts/023-query-window-rank.py "$evidence/before-error.json" "$evidence/after-error.json"
~~~

The helper uses a same-session verified connection and requires psql -c command error exit 1 with exact SQLSTATE 57014 and statement-timeout reason from a 100 ms statement budget on the two-second sleep. It retains a private sanitized receipt. An arbitrary connection error, cancellation or guard failure is not counted as a successful experiment. The same sleep family should have zero successful execution-call delta and null interval mean; planning collection is off. The application still received a failure.

Verify the exact family ID in families.json and the ranked output; a missing, excluded or newly created sleep family is inconclusive. Statement statistics cannot replace application SLIs.

## 5. Demonstrate a scoped reset boundary

Close all target database clients. Capture and inspect the exact cohort:

~~~bash
python3 scripts/023-query-statistics-lab.py inspect
python3 scripts/023-query-statistics-lab.py capture pre-reset.json
python3 -m json.tool "$evidence/pre-reset.json"
~~~

Require zero sessions, and review the database/role/extension OIDs, physical source, entry keys/epochs/calls, global markers and current collection time. Proceed only on the isolated target. The helper consumes one attempt marker and rechecks these selectors, current cohort keys/epochs/calls, marker and age (maximum five minutes), and absence of other target sessions before calling the scoped reset. Nonzero userid/dbid are mandatory; queryid zero deliberately selects all query IDs within those two OIDs; minmax_only is false.

~~~bash
python3 scripts/023-query-statistics-lab.py reset pre-reset.json --confirm yes
python3 scripts/023-query-statistics-lab.py capture post-reset.json
~~~

The reset returns its server timestamp; the helper saves it with the exact role/database receipt. Acknowledgement is not proof of a usable interval. If refusal, timeout or unknown outcome occurs, inspect evidence, never replay. The global full-reset marker may be unchanged; if it changes, reject the envelope. Otherwise prior entries are disappeared or changed-epoch and must not be ranked as continuous. Inspect the result, not just the CLI exit code:

~~~bash
python3 scripts/023-query-window-rank.py "$evidence/pre-reset.json" "$evidence/post-reset.json"
~~~

The expected outcome is an invalid global envelope or an envelope with excluded/disappeared prior entries. If the helper refuses, verify the reason is an actual reset marker change, not a missing/corrupt sample. If no prior entries disappear or change epoch, the demonstration has not passed.

Seed the same families again and capture a fresh baseline. The helper refuses changed family mappings instead of overwriting evidence.

~~~bash
python3 scripts/023-query-statistics-lab.py seed
python3 scripts/023-query-statistics-lab.py capture new-before.json
python3 scripts/023-query-statistics-lab.py workload
python3 scripts/023-query-statistics-lab.py capture new-after.json
python3 scripts/023-query-window-rank.py "$evidence/new-before.json" "$evidence/new-after.json"
~~~

Require a valid same-epoch comparison with the three expected call deltas. Never bridge a reset by clamping negative differences. minmax_only is distinct and is not exercised here.

## 6. Offline cases and operational interpretation

Run the repository's [offline regression tests](../validation/test_ch023_query_windows.py) from the postgresql directory:

~~~bash
python3 -m unittest discover -s validation -p test_ch023_query_windows.py
~~~

The tests use synthetic JSON and mocked helper/lifecycle operations; no PostgreSQL connections or server restarts occur. They cover interval means and rates, different rankings, zero calls, after-only and missing entries, changed entry epoch even with increasing counters, decreased counters, global reset/deallocation within and between captures, duplicate keys, invalid signed bigint identifiers, malformed metadata, truncation and expired/overlapping capture boundaries.

The schema-v2 helper deliberately refuses old v1 captures. Retain older evidence but take a new pair before comparing. Its two info reads are not an atomic guarantee against all concurrent per-entry changes. Observer policy is not proof that every actor used the same settings. Do not infer absent traffic, CPU saturation or latency percentiles from a bounded retained cohort.

Write a short incident note: measured query identity, interval, call growth, aggregate/mean execution time, resource evidence, next diagnostic action and what application evidence is missing.

## 7. Cleanup and restore normal startup

Close target sessions and verify exact database identity:

~~~bash
python3 scripts/023-query-statistics-lab.py inspect
python3 scripts/023-query-statistics-lab.py cleanup --confirm yes
~~~

Require zero sessions. The helper uses a same-session verified connection to ops_lab, checks tagged database OID/name/owner, role identity and absence of clients, then issues standalone DROP DATABASE without FORCE and verifies removal. DROP cannot be combined atomically with its precheck; trusted exclusive lab ownership is required. Resolve unexpected state through the lab operator instead of forcing cleanup.

Restore normal startup using the same guarded controller, not pg_ctl restart (which could reuse temporary options):

~~~bash
PG_LAB_CONFIRM_PGSS=yes bash scripts/004-operations-lab.sh restore-primary-pgss
bash scripts/004-operations-lab.sh verify
~~~

The controller requires c023_queries absent, verifies temporary runtime and original on-disk settings, then restarts the primary without temporary options. It verifies empty preload, compute_query_id auto, the two streaming standbys and replicated probe. No manual deletion of internal stats files is needed. Other lab clients must remain closed during restoration.

Acceptance requires actual activation and restoration evidence, normalized family call deltas, text-free completed snapshots, exact timeout with no sleep call increment, scoped reset boundary and new-baseline recovery, database removal and replication health. Offline tests and source review do not establish runtime behavior.

[Return to Chapter 023](../chapters/023-query-statistics-with-pg-stat-statements.md) · [Course index](../README.md)
