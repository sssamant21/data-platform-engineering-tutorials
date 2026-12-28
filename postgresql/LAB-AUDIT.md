# PostgreSQL 18 lab audit — 2026-12-25

[Course index](README.md) · [Chapter tracker](PROGRESS.md) · [Audit script](tools/audit_labs.py)

**Ready for educational publication with limitations, subject to approval.** All 100 labs have some evidence. None has full operational signoff. Keep the partial labels visible. A successful inspection, local simulation or mock cannot certify an entire exercise.

## What was checked

The audit started at draft PR #57 revision `35e2fcc` and incorporated the shared-site audit at `5ab95a7`. It reconciled all 100 tracker entries with the numbered lab files and ten isolated-execution reports. The reports include earlier live observations, simulations and tabletop decisions. This pass reran the offline tests and strict preview and added a Linux process timeout test. It did not repeat every live procedure.

The [chapter tracker](PROGRESS.md) gives the individual status. Each linked report below describes what ran, including failures and recovery steps. The final column lists representative evidence still needed before operational acceptance.

| Labs | Evidence recorded | Remaining work |
|---|---|---|
| [001–010](REVIEW-001-010.md#isolated-lab-execution-on-2026-12-25) | TCP cluster lifecycle, settings, cancellation, shutdown and recovery | Test peer and socket paths, service supervision and failed startup recovery on an appropriate host. |
| [011–020](REVIEW-011-020.md#isolated-lab-execution-on-2026-12-25) | Role and connection denials, TLS rotation, audit events, locks and retries | Exercise application driver and pool recovery. Verify external audit delivery and independent incident review. |
| [021–030](REVIEW-021-030.md#isolated-lab-execution-on-2026-12-25) | Synthetic service windows, statistics resets, plans, host samples and rollback | Correlate a sustained representative workload with remote telemetry, paging and service recovery. |
| [031–040](REVIEW-031-040.md#isolated-lab-execution-on-2026-12-25) | Access methods, concurrent maintenance, vacuum phases and partition recovery | Measure write contention and autovacuum capacity. Restore partitions and schema off host. |
| [041–050](REVIEW-041-050.md#isolated-lab-execution-on-2026-12-25) | Backup verification, corrupt copies, point-in-time recovery and promotion | Restore globals on an independent target, validate authentication and rehearse fencing and reopening. |
| [051–060](REVIEW-051-060.md#isolated-lab-execution-on-2026-12-25) | Privilege drift, pooled tenant isolation, audit records and timeouts | Test application integrations, central log retention and notification delivery with independent reviewers. |
| [061–070](REVIEW-061-070.md#isolated-lab-execution-on-2026-12-25) | Archive gaps, recovery boundaries, slots, replication waits and marker reconciliation | Verify remote recovery isolation, persistent consumers, controller authority and service recovery objectives. |
| [071–080](REVIEW-071-080.md#isolated-lab-execution-on-2026-12-25) | Replay, placement models, certificate rotation, encrypted recovery and local forwarding | Test independent controller election, zone failure, key access, central delivery and failback. |
| [081–090](REVIEW-081-090.md#isolated-lab-execution-on-2026-12-25) | Extension versions, logical migration, maintenance contention, short benchmarks and cost models | Complete the physical upgrade on a Unix-socket-capable host. Validate cutover, rollback, sustained load and real billing inputs. |
| [091–100](REVIEW-091-100.md#isolated-lab-execution-on-2026-12-25) | Single-host promotion and return through timeline 3, marker checks, lock drills and collector failures | Exercise independent fencing, cross-region routing, Windows scheduling, alert delivery and sustained application acceptance. |

## Acceptance templates

The 31 scorecards and Chapter 079 checklist under labs/acceptance contain **523 mandatory rows**. Of these, 315 are PENDING and 208 are NOT VERIFIED. One additional optional row is NOT VERIFIED. These are initial values in reusable templates. They do not count failed executions. Chapter 090 uses required and status for the same fields. The Chapter 069 monitoring worksheet records observations without a mandatory flag and falls outside this count.

For each real exercise, retain a separate completed copy with the target, revision, expected outcome, evidence, actual result, reviewer and retest date. Keep service acceptance blocked when required evidence is missing, stale or inconclusive. Preserve the blank teaching templates.

## Chapter 098 timeout retest

On Linux with PowerShell 7.6.3, an isolated test used the unchanged runner, its pinned SQL, a private output directory and a local simulated psql executable. Telemetry and update checks were disabled. The executable verified the activity visibility argument, consumed the SQL and slept for 90 seconds. The runner returned exit 1 after 60.8 seconds, reported health UNKNOWN and left no child process or output file. This checks the 60-second wait after input delivery. A real stalled network, the end-to-end job deadline, Windows scheduling and paging still need separate tests.

## Regression and release

Nine suites passed 1,110 tests, including ten from the separate enterprise track. The inventory tests check grouped evidence, alternate column names, duplicate gate IDs and the shipped totals. If evidence or templates change, review the corresponding counts and status before updating the assertions.

Run from the PostgreSQL directory with Python 3.12, Bash and MkDocs Material 9.6.23 installed.

~~~bash
set -e
python tools/audit_labs.py
for suite in tests validation labs/finops labs/performance labs/acceptance labs/dr postgresql-dbre-sre-enterprise-learning-path/validation; do
  python -m unittest discover -s "$suite"
done
python scripts/010-test-compare-baseline.py
python scripts/017-test-transaction-retry-pattern.py
python tools/check_preview.py
~~~

The strict preview checks course navigation, local article links, fragments and referenced downloads. The earlier shared-site comparison is recorded in the tracker. This final pass rebuilt the PostgreSQL reference course only. After an approved release, verify the deployed revision, public navigation, downloads and the other course entry points.
