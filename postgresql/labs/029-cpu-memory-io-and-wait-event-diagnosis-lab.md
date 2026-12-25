# Chapter 029 Lab — CPU, Memory, I/O and Wait Event Diagnosis

**Target:** Chapter 004 disposable PostgreSQL 18 primary, 127.0.0.1:55432, ops_lab. Run from the repository root as its non-root OS owner on Linux with Python 3, psql 18 and the original PG_LAB_ROOT. One operator only; no concurrent fixture changes, roles/server changes or unrelated load tests.

**Limits:** one bounded synthetic workload at a time (two actors for the lock demonstration), local parallelism and JIT disabled for the synthetic queries, at most 32MB simultaneous executor temporary-file space per workload backend. No OOM, disk exhaustion, cache flush, statistics reset, restart or global tuning. [Partial PostgreSQL 18.7 test results and remaining checks](../REVIEW-021-030.md)

[Controller](../scripts/029-resource-lab.py) · [Window wrapper](../scripts/029-resource-window.sh) · [Fixed SQL snapshot](../scripts/029-resource-snapshot.sql) · [Fixed workload](../scripts/029-resource-workload.sql) · [Regression tests](../validation/test_ch029_resources.py)

## 1. Guard and reserve the fixture

~~~bash
bash postgresql/scripts/029-resource-window.sh setup
~~~

The controller checks the original canonical private Chapter 004 root, marker, PostgreSQL version and authenticated SCRAM primary identity. In each connection it verifies the role, version, database OID, postmaster start and exact catalog fixture identity before SQL execution. It creates a tagged schema, one small lock table and primary-key index; lab_app receives only the fixture SELECT privilege. Metadata checks reject unexpected relations, tags, owners, triggers, rules, inheritance or row security. This assumes exclusive operator control and is not a sandbox against concurrent privileged administrators.

A private evidence-029 directory and exclusive operation lock prevent concurrent controller actions. Files are mode 0600; directories are mode 0700. Each phase creates a new subdirectory exclusively before dispatch, with attempt receipts, result receipts (including SHA-256 for SQL output/error), and separate validated summaries. Do not invoke the internal SQL directly or delete/reuse attempt files. A failed or uncertain phase is not a completed window.

## 2. Collect the baseline

~~~bash
bash postgresql/scripts/029-resource-window.sh baseline
~~~

Every phase collects ten fresh-session snapshots as lab_observer (pg_monitor). Sample 1 precedes any workload. Samples 2–9 are approximately one second apart plus connection/query overhead. Sample 10 follows known workload client completion and a brief publication allowance, not a guarantee of an immediate statistics flush.

The snapshot is version 2: source and cumulative snapshot clock, timestamp, bounded activity (at most 50 rows, tagged actors prioritized, explicit clipping), database counter row, cluster-wide I/O/checkpointer/WAL and scoped lock edges. No query text or client addresses are included. The observer's session settings are not proof of workload timing policy.

Optional vmstat and iostat are bounded independently to 15 seconds, with start/end/status receipts. Before/after memory and PSI are from the collector host/namespace, not a demonstrated database cgroup or device mapping. A completed SQL window can coexist with missing, failed or differently timed host observations. Use the actual timestamps.

## 3. Intentional sleep

~~~bash
bash postgresql/scripts/029-resource-window.sh sleep
~~~

The fixed query sleeps four seconds. If sampled, its active Timeout/PgSleep state shows a deliberate timed wait; it does not prove CPU demand. Inspect sleep_observed and fixture_activity in window-summary.json. A missed observation remains unconfirmed. Compare actual backend CPU only if separately measured using the correct PID and start identity in the server PID namespace.

## 4. CPU demand and sampling limits

~~~bash
bash postgresql/scripts/029-resource-window.sh cpu
~~~

The query produces MD5 lengths for two million integers in one backend, bounded by eight seconds with JIT and parallel workers disabled locally. Successful checksum is 64000000. A timeout or resource error is a recorded failure, not successful computation. Do not enlarge the workload to force visibility.

Active with NULL reported wait is a CPU hypothesis, not proof. The collector does not capture per-PID CPU. Host utilization can dilute one busy core across many processors; use a separately authorized, identity-checked pidstat window if needed, and record cgroup quota/pressure. A quick query can finish between samples; neither absence nor a low host average rules out CPU demand.

## 5. Controlled relation lock

~~~bash
bash postgresql/scripts/029-resource-window.sh lock
~~~

The fixed admin holder uses an ACCESS EXCLUSIVE lock NOWAIT and a ten-second sleep. Before launching the lab_app waiter, the controller verifies the tagged holder PID/backend_start, Timeout/PgSleep and the granted lock on the exact fixture table OID. The waiter does one read-only SELECT, with finite statement, lock and transaction budgets. Both sessions complete normally or fail within their deadlines; no cancellation or termination is used.

A sampled edge requires the tagged waiter, Lock/relation state, ungranted AccessShareLock and the same fixture OID, a granted AccessExclusiveLock for the tagged holder and matching pg_blocking_pids. The summary verifies the holder PID/start against the readiness evidence. Inspect verified_holder_edge_observed. If no matching edge is sampled, the diagnosis is unconfirmed, even if the waiter returns 1 successfully. These catalog/activity/lock observations can still race; they are not a globally atomic graph.

## 6. Operation memory and temporary files

~~~bash
bash postgresql/scripts/029-resource-window.sh spill-low
bash postgresql/scripts/029-resource-window.sh spill-high
~~~

Both read-only executions sort the same 30,000 rows with 256-byte synthetic payloads, using 64kB versus 32MB local work_mem. A 32MB temp_file_limit applies to simultaneous executor temp-file space in each backend; explicit temporary tables are excluded by PostgreSQL. It is not a cumulative temp_bytes limit. No explicit temporary table is created. All local settings disappear on rollback/session closure.

The controller verifies root actual rows and loops, captures the raw JSON plan, and records sort method, space type (Disk/Memory), space used in kB and the Chapter 027 numeric summary. Expect the low-budget sort to spill and higher-budget sort to reduce or avoid spilling; inspect actual plans rather than requiring a particular method or exact size. Function/materialization work can also contribute temporary blocks. A fast cached spill may not produce a sampled IO event.

Compare database temp_files/temp_bytes deltas only if the window marks those fields comparable. Cluster-wide pg_stat_io is not a per-query device trace, and temporary-relation counters do not describe all sort/hash workfiles. No cache flushing or storage overload is permitted.

## 7. Read the retained evidence

Each phase's path is PG_LAB_ROOT/evidence-029/PHASE. Inspect window-complete.json and window-summary.json after completion. A window receipt confirms successful collection, not diagnosis or a throughput gain. A failed workload or snapshot does not create a completion receipt. Preserve partial evidence.

The summary validates source, cumulative and capture clocks, bounded activity and unique I/O row keys. It evaluates each counter across **all ten** snapshots: missing rows, unknown or changed reset epochs, NULL fields and decreases are reported explicitly, not converted to zero. For comparable counts, deltas and per-second rates use elapsed statistics-snapshot time. It deliberately does not calculate average I/O latency because workload timing policy has not been verified. Cumulative counters include observer and background activity. Counter resets between samples may still be missed.

| Phase | Required evidence | Diagnostic question |
|---|---|---|
| Baseline | Comparable counters or explicit limitations | Healthy reference or background workload? |
| Sleep | PgSleep observation or explicit miss | Waiting rather than CPU work? |
| CPU | Checksum, observed state, optional PID CPU | Compute demand confirmed or unconfirmed? |
| Lock | Holder identity, sampled edge or explicit miss | Verified fixture contention? |
| Low-memory sort | Actual sort output and temp blocks | Operation spill versus system memory pressure? |
| Higher-memory sort | Same query, different local budget | Different spill behavior; acceptable concurrency envelope? |

Record the real phase observations, host visibility/clock gaps, actual plan evidence, resource limits, one operational response per demonstrated finding and rollback. Do not invent sample durations from iteration count or attribute all database/cluster deltas to one query.

## 8. Reuse as a read-only observer

Chapter 030 uses the same wrapper with the fixed c030-baseline, c030-incident and c030-recovered labels. These observe the authenticated primary independently of the Chapter 029 fixture, write a fresh private directory under PG_LAB_ROOT, and never dispatch a workload or fixture DDL. Their ten snapshots bracket the observer window only; the separate caller must coordinate its own workload. The scoped Chapter 029 lock edge fields are empty; use Chapter 030’s own blocking evidence. The compatibility collection-status.txt marker and version 2 window-summary.json distinguish completed collection from diagnosis.

## 9. Cleanup and offline tests

~~~bash
bash postgresql/scripts/029-resource-window.sh cleanup
~~~

After all known jobs have exited, cleanup verifies exact fixture identity and absence of active tagged actors; it takes the table lock NOWAIT, rechecks identity and drops only the known table and schema without CASCADE. Verify cleanup-verified.json and retain evidence. A prior cleanup attempt, uncertain acknowledgement, changed primary or fixture, or residual actors requires owner-led inspection, not an automatic retry or termination. A fresh experiment requires a fresh disposable lab.

~~~bash
python3 -m unittest discover -s postgresql/validation -p 'test_ch029_resources.py' -v
~~~

Offline regression tests exercise validation and mocked dispatch; they do not verify live server or host behavior. Live acceptance requires explanation of actual per-phase evidence, scope and reset checks, reported missing observations, a safe response and confirmed cleanup.

[Return to chapter](../chapters/029-cpu-memory-io-and-wait-event-diagnosis.md)

[Return to Chapter 029](../chapters/029-cpu-memory-io-and-wait-event-diagnosis.md) · [Course index](../README.md)
