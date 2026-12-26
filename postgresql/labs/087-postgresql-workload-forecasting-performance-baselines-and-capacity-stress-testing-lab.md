# Chapter 087 — Workload Forecasting, Performance Baselines and Capacity Stress Testing Lab

**PostgreSQL 18 · Disposable database only · [Partial test results](../REVIEW-081-090.md) · Acceptance pending**

## 1. Safety

Use a dedicated disposable PostgreSQL 18 instance. Install matching `pgbench` client tools and secure test credentials. Record CPU, memory, disk, IOPS, network, PostgreSQL version, connection pooler, test host and storage limits. Never run the example stress profile against production.

Before initialization, fill in the [plan](performance/087-load-test-plan.csv) with approved limits and an owner. Include minimum successful TPS, p95/p99, errors, skipped demand, generator and server CPU, memory, free space, lag, observation periods and recovery deadline. Set an independent process deadline and arrange a second observer with live telemetry. Missing controls block the test. The offline analyzer cannot stop an active run.

## 2. Initialize once

Have the lab administrator provision an empty ch087_lab owned by a dedicated non-superuser ch087_runner. Use a private passfile and a dedicated local instance without forwarding. Verify the port against your lab inventory and ensure space for scale 32, WAL, logs and history. Run in a clean PowerShell process from the repository root. Never reuse an existing database.

```powershell
$ErrorActionPreference = 'Stop'
if ($env:PGHOSTADDR -or $env:PGSERVICE) { throw 'Use a clean direct connection' }
$env:PGCONNECT_TIMEOUT = '5'
$conn = @('-h','127.0.0.1','-p','5432','-U','ch087_runner')
$check = @"
SELECT current_database()='ch087_lab' AND current_user='ch087_runner'
 AND current_setting('is_superuser')='off' AND NOT pg_is_in_recovery()
 AND current_setting('server_version_num')::int / 10000 = 18
 AND NOT EXISTS (SELECT FROM pg_class WHERE relname LIKE 'pgbench%')
 AND NOT EXISTS (SELECT FROM pg_stat_user_tables);
"@
$ok = & psql @conn -X -w -At -d ch087_lab -c $check
if ($LASTEXITCODE -ne 0 -or $ok -cne 't') { throw 'Refusing initialization' }
& pgbench @conn -i -s 32 ch087_lab
if ($LASTEXITCODE -ne 0) { throw 'Initialization failed' }
```

Initialization can replace benchmark tables. Keep the endpoint exclusive throughout. Disable interactive input in unattended jobs and never log credentials.

## 3. Capture evidence

Run [inspection SQL](sql/087-workload-baseline-inspect.sql) before and after each phase in fresh connections. Sample activity and resource usage during the run too. Save UTC times, node identity, resets and role. Discard deltas across restarts, resets, role changes or decreasing counters. Database commits include observer activity. Use pgbench successful transactions for benchmark TPS and compare cluster WAL deltas separately.

## 4. Execute one approved phase at a time

Start with warmup. For each subsequent approved row set the phase, clients, duration and unique repetition ID from the plan. Keep two threads and the same workload throughout. Store logs on a monitored client volume. Preserve stdout, stderr and actual start and end times separately.

```powershell
$phase = 'warmup'
$clients = 2
$seconds = 60
$run = "ch087-$phase-r1"
if (Test-Path $run) { throw 'Choose a fresh run ID' }
New-Item -ItemType Directory -Path $run | Out-Null
Push-Location $run
try {
    & pgbench @conn -n -c $clients -j 2 -T $seconds -P 10 -r -l --log-prefix=txn ch087_lab
    if ($LASTEXITCODE -ne 0) { throw 'Run incomplete. Stop escalation.' }
} finally {
    Pop-Location
}
python postgresql/labs/performance/latency_087.py $run
if ($LASTEXITCODE -ne 0) { throw 'Incomplete evidence' }
```

Here -n skips automatic pre-run vacuum and history truncation. History, cache and dead rows evolve across phases. Restore an identical clean fixture before each independent series and repeat the same warmup. Run at least three series for this exercise and report the spread. Stop increasing load at the first failed gate. Stop the generator immediately on a hard limit or loss of monitoring. Confirm its sessions drain. The duration option alone cannot guarantee a hard deadline.

## 5. Analyze each run

The [analyzer](performance/latency_087.py) expects exactly two raw worker logs from one default-script run with no sampling, aggregation or retries. Run [its tests](performance/test_latency_087.py) with Python 3.10 or newer. It sorts all successful latencies in memory, so budget client RAM or use a validated streaming telemetry pipeline for large runs.

- Preserve raw line endings. The analyzer rejects an unterminated record and a client ID shared by both workers. A log can still lose whole records without triggering either check.
- Reconcile successful, failed and skipped counts with the captured summary. Reject an incomplete run even if some logs parse.
- Pool both workers within one run. For percentile p select the one-based rank ceil(p × successes / 100) and divide microseconds by 1,000 for milliseconds. Never average worker percentiles.
- Attempt error percentage uses failures divided by successes plus failures. Unserved percentage includes failures and skips over all scheduled outcomes. Report late completions separately against the SLO.
- In a separate approved arrival-rate experiment add `--rate=100 --latency-limit=200` before the database name only if 100 TPS and 200 ms are safe illustrative settings. The rate covers all clients. Latency includes schedule lag. The limit can skip late starts and does not cancel running SQL. For that separate run, analyze the new directory with `python postgresql/labs/performance/latency_087.py --rate-log $run`. Verify the saved command used --rate and no retries. A retries-only log also has seven fields. The analyzer reports p95 scheduling delay for successful transactions only. Reconcile skips and failures separately even when successful p99 looks healthy.

## 6. Recovery and decision

After load stops, check active sessions, WAL archive progress, replica lag, disk and memory against approved ranges before applying the four-client recovery probe. Compare its latency, errors and TPS with the four-client baseline within the declared deadline. After a hard abort require clearance before resuming. If recovery stalls, keep load off, preserve evidence and escalate to the owner.

Complete the [scorecard](acceptance/087-workload-capacity-scorecard.csv). Exclude warmup and recovery from the ramp ranking. Report the highest repeatable passing level and the first failing gate, or state that saturation was not observed. Mark untested failover, representative traffic and external metrics NOT VERIFIED. A single-node synthetic run cannot establish production readiness.

**Full lab acceptance pending.**

[Return to Chapter 087](../chapters/087-postgresql-workload-forecasting-performance-baselines-and-capacity-stress-testing.md) · [Course index](../README.md)
