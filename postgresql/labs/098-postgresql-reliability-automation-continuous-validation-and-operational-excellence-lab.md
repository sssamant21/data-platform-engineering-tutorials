# Chapter 098 — Reliability Automation and Continuous Validation Lab

**PostgreSQL 18 · PowerShell 7 and psql 18 · Linux collector tested**

## 1. Preflight

Use an approved disposable PostgreSQL 18 instance or a read-only monitoring target. Confirm `psql --version`, connectivity, least-privilege monitoring identity and output directory access. Never put passwords in scripts or GitHub.

Create a private directory at `./evidence/pg098` outside tracked content or substitute an approved absolute path. Restrict it to the job identity and authorized reviewers. Use a clean process environment, trusted client binaries and an approved passfile. Check host, port, database and login against inventory before connecting. The sample values below describe a local lab only.

## 2. Collect baseline

Run [098 SQL](../labs/sql/098-reliability-validation.sql) manually first. Capture server version, role, UTC time, database counters, replication, WAL archive, slots, autovacuum and settings. Supplement with host and application metrics.

## 3. Run PowerShell collector

```powershell
$env:PGHOST = "127.0.0.1"
$env:PGPORT = "5432"
$env:PGDATABASE = "postgres"
$env:PGUSER = "monitor"
pwsh -NoProfile -NonInteractive -File ./postgresql/labs/scripts/098-run-reliability-validation.ps1 -SqlPath ./postgresql/labs/sql/098-reliability-validation.sql -OutputDirectory ./evidence/pg098
if ($LASTEXITCODE -ne 0) { throw "Collection failed. Health UNKNOWN." }
```

Credentials must be supplied through approved secret handling. Review output and exit status; this script collects evidence and does not change PostgreSQL state.

Confirm the COLLECTED path is unique and the report starts with PG098_BEGIN and ends with PG098_COMPLETE. Check the reported server address and port, database, login, server start and role against the approved inventory. A Unix socket connection returns null for the server address and port. Treat the endpoint as restricted evidence. For manual SQL only, if has_read_all_stats is false, other sessions may be hidden from the activity breakdown. Mark cross-session coverage unverified and seek an authorized observation before drawing conclusions. A true flag alone cannot establish complete monitoring coverage. Repeat and verify the first file is unchanged. A complete report for an unexpected target is unusable.

## 4. Failure injection

The runner sets require_activity_stats=on. In a disposable lab, repeat with a restricted login that lacks effective pg_read_all_stats. Manual SQL should show has_read_all_stats as false. The runner must fail without adding a report. Repeat with the approved collector. Escalate missing access for review instead of expanding privileges solely to pass the exercise.

In a disposable environment only, test missing `psql`, invalid SQL path, unreachable host and expired/invalid monitoring credentials. Each must return nonzero and must not be treated as a healthy result.

Use a fresh private output folder for each failure test or compare directory contents before and after. Preserve the exit code immediately. Never substitute an untrusted executable on a shared host. Simulate partial output only in an isolated test harness.

### Recorded Linux execution

PowerShell 7.4.19 and PostgreSQL server and client 18.7 ran against a disposable loopback instance with a non-superuser login.

| Cases | Count | Observed result |
|---|---:|---|
| Baseline, CRLF repeat, successful retry after restoring permissions | 3 | Exit 0 and one complete file per run |
| Missing user, host override, invalid port | 3 | Rejected target |
| Missing psql, missing SQL, altered SQL, missing directory | 4 | Rejected prerequisites |
| Unreachable endpoint, invalid credential, superuser, SQL permission failure near the end | 4 | Collection failed |
| Empty and incomplete output from a simulated client returning zero | 2 | Collection failed |
| Unwritable destination | 1 | Output failed |

All 14 negative cases exited nonzero without adding a finished report. The SQL failure used restricted access to pg_stat_wal in the disposable instance. No production permissions were changed. A separate Linux test used a simulated psql process that read the entire SQL script and then slept for 90 seconds. The runner returned exit 1 after 60.8 seconds with health UNKNOWN, stopped the child and left the private report directory empty. This tests the wait after SQL input. Windows behavior, the overall scheduler deadline, live alert routing and HA/DR exercises remain unverified.

## 5. Scheduling and governance

Populate [098 schedule](../labs/automation/098-reliability-validation-schedule.csv) with control owner, frequency, runbook, alert and evidence retention. Keep destructive restore/failover exercises in separately approved workflows.

Keep control_id and gate_id separate. Use the gate_ids mapping, then review any remaining gates independently. In particular, schedule the AUTO03 negative tests separately in the lab and obtain independent AUTO12 signoff. For each scheduled control define its freshness deadline, escalation owner and maximum concurrent jobs. For example, with a five-minute period and a two-minute grace period, a 12:00 UTC result is overdue at 12:07 if no replacement arrived. Trigger an independent missed-run alert even when the runner never started. Compare the achieved result with a versioned policy and preserve earlier failures.

## 6. Acceptance

Complete [098 scorecard](../labs/acceptance/098-reliability-automation-scorecard.csv). A successful SQL collector run does not certify backup recoverability, HA or production readiness.

**Full operational acceptance remains pending.**

[Return to Chapter 098](../chapters/098-postgresql-reliability-automation-continuous-validation-and-operational-excellence.md) · [Course index](../README.md)
