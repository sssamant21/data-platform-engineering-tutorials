# Chapter 084 — Maintenance Automation, Scheduling and Operational Runbooks Lab

**PostgreSQL 18 · Disposable database only · [Partial test results](../REVIEW-081-090.md) · Acceptance pending**

## 1. Prerequisites and safeguards

Use a disposable PostgreSQL 18 cluster and PowerShell 7 or Windows PowerShell with `psql` 18 in PATH. Provision a restricted lab maintenance identity and a secure libpq passfile or approved secret provider. Do not place credentials in the script or Git.

Use an isolated local cluster listening on 127.0.0.1 with no tunnel, pooler or port forwarding. Confirm the port against the lab inventory. Have the administrator provision a non-owner login `ch084_maint` without elevated memberships, superuser or role switching. Connect as the fixture owner to a fresh `ch084_lab` with no concurrent DDL or other manual maintenance. Confirm the database name before running this setup.

```sql
CREATE TABLE public.ch084_events (
  id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  created_at timestamptz NOT NULL DEFAULT clock_timestamp(),
  payload text NOT NULL
);
INSERT INTO public.ch084_events(payload)
SELECT repeat('x',200) FROM generate_series(1,10000);
UPDATE public.ch084_events SET payload=repeat('y',200) WHERE id % 3=0;
GRANT CONNECT ON DATABASE ch084_lab TO ch084_maint;
GRANT USAGE ON SCHEMA public TO ch084_maint;
GRANT MAINTAIN ON TABLE public.ch084_events TO ch084_maint;
```

## 2. Read-only baseline

Run [084 preflight SQL](../labs/sql/084-maintenance-preflight.sql). Record database identity, `pg_is_in_recovery()`, XID age, table statistics, WAL/archiver health, locks, disk headroom and UTC time. Check application SLOs and active incidents outside SQL.

Use an authorized observer for the baseline. Capture the runner’s job_pid and job_backend_start from its output. If the output is buffered or missing, verify identity independently in pg_stat_activity before any intervention. Never act on a PID alone. Restricted visibility can hide other sessions. Record the server address, port and current database, then confirm backups, capacity and change approval. Stop if any required evidence is missing. The wrapper cannot verify these external gates.

## 3. Controlled maintenance

Review the [PowerShell wrapper](scripts/084-maintenance-job.ps1) and [single-session SQL](sql/084-maintenance-run.sql). Run each invocation as a child process from the repository root. Use powershell.exe in place of pwsh on Windows PowerShell. Change the port only to match the isolated instance.

```powershell
$job = './postgresql/labs/scripts/084-maintenance-job.ps1'
pwsh -NoProfile -File $job -Database ch084_lab -Port 5432 -DryRun
$LASTEXITCODE
```

Omitting both switches also prints the target without connecting. Expect DRY_RUN and exit 0. Once all manual gates pass, run the following under a supervisor with a 180-second deadline.

```powershell
pwsh -NoProfile -File $job -Database ch084_lab -Port 5432 -Execute
$LASTEXITCODE
```

Expect SQL_VERIFIED and exit 0 only when both manual counters increase. Independently check the following as fixture owner and compare with baseline. Expect 10,000 rows and 3,333 changed payloads. Review application latency and any warnings before signing off.

```sql
SELECT count(*), count(*) FILTER (WHERE payload = repeat('y',200))
FROM public.ch084_events;
SELECT relid, vacuum_count, analyze_count, last_vacuum, last_analyze
FROM pg_stat_user_tables WHERE relid = 'public.ch084_events'::regclass;
```

## 4. Failure injection

Repeat the execute command for each case. Capture stderr and exit status. Expect nonzero status and no SQL_VERIFIED marker. Use a second direct session in the same database and always clean up before the next test.

| Case | Setup | Expected outcome and cleanup |
|---|---|---|
| Overlap | Hold `SELECT pg_advisory_lock(84084, 1);` in session A | Immediate refusal in B. Run `SELECT pg_advisory_unlock(84084, 1);` in A and confirm true. |
| Blocker | As owner run `BEGIN; LOCK TABLE public.ch084_events IN ACCESS EXCLUSIVE MODE;` | Expect a lock timeout after about three seconds of lock waiting. Immediately issue `ROLLBACK;` in A. |
| Missing privilege | Owner runs `REVOKE MAINTAIN ON public.ch084_events FROM ch084_maint;` | Guard refuses maintenance. Restore the fixture grant from step 1. |
| Connection failure | Select a confirmed unused local port | Connection fails without prompting. Restore the lab port. |
| Invalid arguments | Supply both switches | Wrapper refuses before connecting. |

Check that counters remained unchanged for each refusal. For delayed statistics after an actual vacuum, repeat the observer query in fresh transactions before considering another run. A missing result can mean the work already completed.

## 5. Scheduler and recovery tabletop

Rehearse the [chapter schedule](../chapters/084-postgresql-maintenance-automation-scheduling-and-operational-runbooks.md) including a late start and a lost client. Identify the operator who checks surviving backends and authorizes a rerun. Verify alert delivery separately. After evidence collection, retire the disposable environment through its normal teardown procedure.

## 6. Acceptance

Complete the [scorecard](acceptance/084-maintenance-automation-scorecard.csv) with UTC times, redacted logs, counters, exit status and health evidence. Leave distributed coordination, HA and scheduler claims unverified until separately exercised.

**Full lab acceptance pending.**

[Return to Chapter 084](../chapters/084-postgresql-maintenance-automation-scheduling-and-operational-runbooks.md) · [Course index](../README.md)
