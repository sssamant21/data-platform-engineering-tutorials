# Chapter 030 Lab — Production Slowness Investigation Project

**Environment:** Chapter 004 disposable PostgreSQL 18 primary, ops_lab, port 55432. Run from repository root as the non-root OS lab owner on Linux. Use the original PG_LAB_ROOT, psql 18, Python 3, lab_admin, lab_app and lab_observer (pg_monitor). Exclusive operator control is required: no concurrent fixture DDL, data, role, server or other workload changes.

**Resource budget:** 20,000 synthetic rows, eight serial requests per phase, one timed holder and bounded observers. No global tuning, resets, production faults, broad signals, cache flushes or server restarts. [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)

[Controller](../scripts/030-project-lab.py) · [Request classifier](../scripts/030-request-probe.py) · [Setup](../scripts/030-project-setup.sql) · [Observer](../scripts/030-project-observer.sql) · [Plan](../scripts/030-project-plan.sql) · [RCA template](../templates/030-slowness-investigation-report.md) · [Regression tests](../validation/test_ch030_project.py)

## 1. Prepare and guard the fixture

~~~bash
python3 postgresql/scripts/030-project-lab.py setup
~~~

The controller verifies canonical private Chapter 004 root, marker, authenticated SCRAM primary, PostgreSQL 18 client/server, exact database OID, start epoch and role in the same session as each operation. It creates a tagged schema, ordinary heap table and primary key in one bounded transaction with ANALYZE; lab_app receives only fixture SELECT. It verifies exact schema/table/index identities, metadata and catalog targets, no extra objects, triggers, rules, inheritance or row security. These checks assume exclusive operator control, not adversarial administrator isolation.

The private PG_LAB_ROOT/evidence-030 directory (0700), operation lock and exclusive 0600 attempt/result receipts protect against overlapping actions and accidental replay. The controller stores independent stdout/stderr with hashes, timestamps and separate verified phase receipts. Setup also copies the blank RCA report template. Do not invoke internal SQL files directly. Existing fixture/evidence, a changed primary, a warning, partial/uncertain dispatch or a failed phase requires inspection; do not delete or edit receipts to retry.

Fixture truth: 20,000 rows, 100 distinct pairs, 200 matching rows, every row following the intended pattern a=b=(id-1)%100. The correct request result is the count 200. No predicate index exists. Default statistics target is set only in the analyzing and measuring sessions at 100.

## 2. Healthy baseline

~~~bash
python3 postgresql/scripts/030-project-lab.py baseline
~~~

Each request uses an independent lab_app connection, a same-session guard, unique application name, PID/backend_start and server request-preamble time, an identical read-only count query, a 700ms lock timeout, two-second statement timeout and six-second client process deadline, with parallelism and JIT disabled locally. There are no automatic retries. The result receipt records monotonic duration including connection/preamble/teardown, exact classification and actual correct-result check. A missing guard or preamble aborts rather than treating a request as executed.

The Chapter 029 read-only resource collector has explicit barriers: first sample before the workload; last sample after known workload clients finish. Eight intermediate samples may miss short waits. Host observations have their own timestamps and may be missing or misaligned. Use the private resource-window.json path for these samples and window-summary.json. Do not infer timing-policy or cgroup visibility from the observer.

All eight baseline requests must return 200. The fixed EXPLAIN ANALYZE runs the **same count query**, in an explicit read-only transaction with the same parallel/JIT settings, TIMING OFF and BUFFERS; the diagnostic statement budget is three seconds. Root aggregate actual output is one row; the fixture scan must produce 200 rows. The report uses scan estimated/actual rows and q-error, not the aggregate estimate. Exact plan node and estimate may vary.

## 3. Controlled maintenance lock and live impact

~~~bash
python3 postgresql/scripts/030-project-lab.py incident
~~~

The controller starts one tagged admin holder after the first resource sample. It obtains an ACCESS EXCLUSIVE lock NOWAIT on the known relation, verifies identity again, sleeps for 18 seconds within bounded statement/transaction/client deadlines and rolls back. Before dispatching eight requests it checks exact granted lock OID, holder PID/backend_start, role and PgSleep state. The observer samples at most 40 times within a bounded scheduling window, with individual query/client deadlines. It reads only metadata and uses bounded pg_blocking_pids calls for tagged actors. It does not read the locked fixture.

A request's SQLSTATE 55P03 with psql script-error status and a verified request preamble is classified as lock_unavailable. 57014 is query_canceled, not automatically statement timeout. Connection/guard failures, client timeouts, unrelated SQL errors and wrong results are separate outcomes. To attribute one failed request to this incident, matched-edges.json must link that exact application name, PID and backend_start to the observed holder PID/backend_start on the exact table OID. The observation requires an ungranted AccessShareLock and granted AccessExclusiveLock plus pg_blocking_pids, with overlapping client intervals and a server observation after the request preamble. Sampling may race; a missing edge is unconfirmed, not a successful diagnosis.

Incident acceptance requires at least one matched failed request, at least one classified lock-unavailable outcome, all other attempts either correct or classified lock-unavailable, and confirmed holder completion. The controller retains all observations. It never extends the lock to force a sample, cancels a broad match, or dispatches an execution plan while the blocker runs.

## 4. Containment and recovery before any planner change

~~~bash
python3 postgresql/scripts/030-project-lab.py recovered
~~~

The holder has rolled back and exited in its own session, with no tagged actors remaining. The controller verifies there is still no extended statistics object before running eight recovered requests, resource collection and comparable count plan. All eight must return 200. The incident and recovered measurements demonstrate the controlled mechanism, not why a real production maintenance transaction was left open. Do not call the remaining estimate error the lock incident's cause.

## 5. Separate statistics experiment

~~~bash
python3 postgresql/scripts/030-project-lab.py after-stats
~~~

A bounded maintenance transaction locks the known table SHARE UPDATE EXCLUSIVE NOWAIT, rechecks the metadata, creates and tags precisely one dependencies object on a,b and runs ANALYZE. The controller verifies the exact new statistics definition and collected dependency data visible to the table owner, with original column targets unchanged. Only after verified recovery is this experiment allowed.

The probe is repeated and the exact count plan captured. The independence hypothesis is about 2 estimated rows versus 200 actual at the fixture scan; dependencies can improve compatible equality estimates, not enforce equality or solve arbitrary incompatible predicates. Compare baseline, recovered and after-statistics scan estimates and q-error. If timing changes are small or the sequential scan is unchanged, do not claim a latency gain. Eight independent serial connections are not a production SLO measurement.

## 6. Roll back the introduced statistics object

~~~bash
python3 postgresql/scripts/030-project-lab.py after-rollback
~~~

The controller verifies the known statistics object identity, then drops only that object under a bounded guarded transaction. Refreshed single-column statistics remain; no lock incident is recreated. Verify absence of the introduced object, eight correct requests and the rollback plan. machine-evidence-summary.json contains the verified per-phase evidence (including outcome counts, duration ranges, scan estimates and causal-edge count); it is not a completed human RCA.

## 7. Complete the evidence report

Use the private report.md copied at setup. Keep the raw request output, per-attempt classification and receipt, matched observer/holder identity, Chapter 029 resource-window path and evidence, and plan/inventory receipts. The machine summary intentionally avoids tail percentiles and error-budget claims from eight attempts.

| Phase | Required machine evidence | Human conclusion |
|---|---|---|
| Baseline | 8 correct; scan actual 200 | Healthy diagnostic reference; coverage gaps |
| Incident | Classified failure plus exact matched edge; holder rolled back | Confirmed simulated relation-lock mechanism |
| Recovered | 8 correct; no extended statistics object | Recovery before planner change |
| After statistics | Exact object and collected dependency data; 8 correct; plan | Estimate effect separate from incident containment |
| Rollback | Object absent; 8 correct; plan | Future planning effect reversed; no latency promise |

Complete the blameless timeline, impact boundary, ranked hypotheses, counter-evidence, remaining visibility gaps and production acceptance plan. Use actual UTC intervals, distinct failure categories, reset-aware counter comparisons, appropriate SLO/traffic thresholds, and owner/rollback for each action. The lab has no representative pool/trace telemetry, sustained production load, verified device/cgroup mapping or stable tail latency. Do not invent any.

A phase with missing causal evidence or an uncertain operation is not verified. Preserve partial evidence; a fresh full demonstration requires a fresh disposable lab. Owner-led inspection/recovery is required if interrupted.

## 8. Verify cleanup and offline checks

~~~bash
python3 postgresql/scripts/030-project-lab.py cleanup
~~~

Only after verified rollback: the controller verifies exact original fixture metadata and absence of tagged actors, obtains the exclusive table lock NOWAIT, checks identity again, and drops only the table and schema without CASCADE. Confirm namespace absence in cleanup-verified.json. Keep the completed report and private evidence under the team retention policy. If an earlier phase failed or cleanup acknowledgement is uncertain, stop for owner-led scoped inspection rather than automatically replaying DDL or signaling unrelated sessions.

~~~bash
python3 -m unittest discover -s postgresql/validation -p 'test_ch030_project.py' -v
~~~

The offline tests use synthetic plans, classifications and mocked control flow. They cannot establish live blocking, request timing, plan estimates or actual recovery. Full acceptance requires verified runtime phase receipts, matching failed-request edge, correct results, separate statistics and rollback comparison, scoped cleanup and a reviewed human incident report.

[Return to chapter](../chapters/030-production-slowness-investigation-project.md)

[Return to Chapter 030](../chapters/030-production-slowness-investigation-project.md) · [Course index](../README.md)
