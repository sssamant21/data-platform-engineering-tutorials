# Chapter 046 — Backup monitoring and restore validation lab

**PostgreSQL 18 · Linux with Bash, GNU coreutils and Python 3.11 or later** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Evaluate a stale summary offline

From the repository root, run the [evidence checker](../scripts/046-check-evidence.py) against the [dated example](046-example.json). This exercise needs no database credentials.

~~~bash
rc=0
python3 postgresql/scripts/046-check-evidence.py postgresql/labs/046-example.json --system-id 123 || rc=$?
printf 'Example exit code %s\n' "$rc"
~~~

After January 2026 the example should return 1 and flag the snapshot, backup and restore ages. It describes a restore of B1 and a newer backup B2. Even if the times were fresh, the B1 result would leave B2 untested. Keep the original dates for the stale case. Use synthetic tests for fresh records.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_046_monitor.py
~~~

| Exit | Interpretation | Operator action |
|---|---|---|
| 0 | Submitted checks meet example limits | Check which backup was rehearsed and review underlying records |
| 1 | Stale evidence or an explicitly failed check | Investigate the named issue and preserve earlier verified copies |
| 2 | Missing, malformed, future-dated or inconsistent evidence | Restore observability and withhold a health decision |
| Other failure or missing run | Evaluation unavailable | Inspect the scheduler, environment and logs |

These codes apply to the Python checker. The shell collector has its own exit status.

## 2. Build the evidence ledger

Keep an access-controlled history with one record per attempt. Export the latest finished attempts to the sample JSON shape. Also track overdue, absent and running jobs separately. A failed latest job must remain visible even when an earlier success meets the age objective.

| Field | Required evidence |
|---|---|
| system_id | PostgreSQL system identifier as a string on the summary and each attempt. Supply the expected ID separately from trusted inventory |
| observed | Time of the underlying snapshot, independent of when a report was copied |
| backup_id and evidence_id | Artifact identifier and protected record reference for each attempt |
| finished | Actual completion time of that attempt, including failures |
| completed, integrity, wal_checked | Backup exit and inventory, artifact verification, and independently checked WAL through the recorded objective |
| isolated, target_reached, data_checks, application_checks | Isolation review, target logs, row reconciliation and application smoke evidence |

Use UTC timestamps in YYYY-MM-DDTHH:MM:SSZ format and JSON booleans. Missing proof stays unknown. Never turn an unrun check into true. The example alerts at 15 minutes for snapshot age, 24 hours for backup age and 30 days for drill age. Set service-specific limits before adoption. The checker expects one summary up to 64 KiB. It trusts the producer and does not retrieve evidence IDs. Pair the system identifier with an independently verified environment identity because physical clones share it.

## 3. Collect PostgreSQL telemetry

Use PostgreSQL 18 psql and an authorized monitoring role. Review the [Bash wrapper](scripts/046-monitor.sh) and [SQL](sql/046-monitor.sql). Set PGHOST to a single approved DNS name or absolute Unix socket directory. Set PGPORT, PGDATABASE and PGUSER explicitly. Set PGPASSFILE to an absolute, owner-only regular file with mode 0400 or 0600. For TCP, set PGSSLROOTCERT to an absolute readable CA file for verify-full. The wrapper accepts simple database and role names and ignores ambient libpq services and connection overrides. Use a trusted PATH and HOME.

~~~bash
set -euo pipefail
umask 077
run=$(mktemp -d ./monitor-046.XXXXXXXX)
printf 'Private output directory %s\n' "$run"
bash postgresql/labs/scripts/046-monitor.sh > "$run/sample.txt" 2> "$run/diagnostics.txt"
~~~

The wrapper imposes a five-second connection timeout, ten-second statement limit and 45-second process deadline with a five-second termination grace period. Reject partial output after any error. Exit zero means the query completed. Check the endpoint, identity, recovery state and permissions before accepting the sample. Treat hidden values as unknown. Keep the output private.

Collect a second sample after a normal observation interval. Compare archiver counters only within one reset period. Inspect server logs, disk usage, source WAL activity and archive arrivals. Explain why a quiet source, inactive slot or empty progress view alone cannot establish failure. Never add slot distances together to estimate disk consumption.

## 4. Verify recovery independently

1. Select a verified backup and matching archive chain. Record the exact backup ID, timeline and intended target.
2. Use the [Chapter 045 procedure](045-point-in-time-recovery-and-disaster-recovery-lab.md) on a separate fenced host. Preserve the original evidence. Do not promote or route production traffic.
3. Collect startup and replay logs, compare the intended rows and run representative application checks. Keep any failed checks in the ledger.
4. Record elapsed transfer, startup, replay and validation times. Compare recovered commits with an independent ledger. Keep end-to-end RTO open without measured service reopening.
5. Preserve the protected results before retiring approved disposable resources.

## 5. Acceptance

Demonstrate a failed restore, stale backup, wrong system ID and missing evidence using the offline suite. Document the incident owner and response for each. Separately require live samples, archive inventory, isolated recovery logs and application evidence for operational acceptance. The offline suite uses a stand-in for psql and synthetic records. It cannot establish live recoverability.

[Return to Chapter 046](../chapters/046-backup-monitoring-restore-validation-and-recovery-automation.md) · [Course index](../README.md)
