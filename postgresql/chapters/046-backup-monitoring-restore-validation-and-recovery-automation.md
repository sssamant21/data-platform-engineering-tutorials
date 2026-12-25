# Chapter 046 — Backup Monitoring, Restore Validation and Recovery Automation

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Mission

Decide whether a service can recover from its backups. Combine PostgreSQL telemetry with backup records, archive inventory and isolated restore results. Use the [Chapter 045 recovery drill](045-point-in-time-recovery-and-disaster-recovery-lab.md) as one source of evidence.

## 2. Reliability model

| Question | Evidence | What remains open |
|---|---|---|
| Did the scheduled job finish? | Scheduler run ID, exit status and destination inventory | Whether the files are usable |
| Can the artifact be read and checked? | Trusted manifest, file checks and required WAL inventory | Whether recovery reaches the intended point |
| Did an isolated copy recover correctly? | Replay logs, exact data checks and application results for that backup ID | Whether later backups work and service can reopen on time |

**Worked example.** Monday’s restore drill validated backup B1. Tuesday’s backup B2 finished and passed integrity checks. The service has a recent drill, but B2 still needs its own restore test. If Wednesday’s backup fails, retain both earlier records and report the failure even when B2 remains within the age limit.

## 3. SLIs, SLOs and alerting

| Signal | Example objective | Alert example | Evidence source |
|---|---|---|---|
| Latest verified backup age | Under 24 hours | No verified backup within 24 h | Backup tool metadata |
| WAL archive delay | Within agreed RPO budget | Delivery lag approaching RPO | Archive storage inventory + PG metrics |
| Archive failures | No persistent errors | Repeated failure and WAL growth | pg_stat_archiver, disk |
| Backup integrity | Every new backup verified | Manifest/hash mismatch | pg_verifybackup or tool equivalent |
| Restore test freshness | Within 30 days | No successful drill in 30 d | Restore-test ledger |
| Restore and validation duration | Within allocated recovery phase budget | Drill exceeds phase budget | Run timestamps |
| Restore correctness | Critical invariants pass | Missing records or wrong recovery point | SQL + app checks |

All values are **illustrative**. Tune to service tier, workload, business-approved RPO/RTO, backup frequency and actual recovery duration. Avoid treating the `pg_stat_archiver` counter as a complete archive inventory: statistics can reset, and files can disappear after reporting success.

## 4. Monitoring SQL

The [read-only collector query](../labs/sql/046-monitor.sql) checks PostgreSQL 18, records the endpoint and server start time, and suppresses raw archive command values. Use a dedicated monitoring identity with access to the required statistics. Treat missing permissions or invisible settings as unknown.

### Archiver health

```sql
SELECT archived_count, last_archived_wal, last_archived_time,
       failed_count, last_failed_wal, last_failed_time, stats_reset
FROM pg_stat_archiver;
```

Compare counters only for the same source and reset period. If failed_count moves from 12 to 15 within five minutes, investigate three failed attempts. They may involve the same file. If stats_reset changed, establish a new baseline. Archiver crashes and certain shell failures can escape these counters. Inspect PostgreSQL logs, WAL generation, archive arrival and disk headroom together.

An idle primary may have no completed segment to archive. Conversely, a fresh last_archived_time can coexist with a gap because files can arrive out of order or disappear later. On a standby, check recovery state and archive_mode before expecting local archiver activity. Track the last continuous recoverable point against independent commit evidence.

### Slot exposure and active backups

```sql
WITH sample AS MATERIALIZED (
  SELECT CASE WHEN pg_is_in_recovery() THEN pg_last_wal_replay_lsn()
              ELSE pg_current_wal_lsn() END AS reference_lsn
)
SELECT slot_name, active, restart_lsn, wal_status, safe_wal_size, reference_lsn,
       invalidation_reason, pg_wal_lsn_diff(reference_lsn,restart_lsn) AS distance_bytes
FROM pg_replication_slots CROSS JOIN sample;

SELECT pid, phase, backup_total, backup_streamed
FROM pg_stat_progress_basebackup;
```

Keep the reference LSN alongside each distance and record whether the source was in recovery. A primary reports a distance from its WAL write position. A recovering node uses its replay position, which can trail received WAL. Keep null positions visible. These distances can overlap. Two slots spanning the latest 8 GiB and 5 GiB cover 8 GiB of overlapping history in total. Summing them would overstate the range. Measure actual disk usage separately.

Investigate an unreserved slot before required files disappear. A lost slot is unusable. A null safe_wal_size can occur with unlimited slot retention or a lost slot. Check wal_status and the configured cap before interpreting it. Do not automatically drop slots.

The progress view covers active base backup streaming. An empty view gives no outcome for a completed job. backup_total can be approximate or unavailable. Use the job record for completion and the inventory for artifact size.

## 5. Automation stages

**Stage A — scheduled backup:** orchestration creates a unique destination, records tool version, command parameters (excluding secrets), source identity, timeline, start/end, exit code and artifact inventory. A failed run must not overwrite the last verified backup.

**Stage B — integrity check:** use `pg_verifybackup` for compatible physical layouts. Direct tar verification in PostgreSQL 18 requires skipping WAL parsing. Stage the plain layout for WAL checks. Verify later PITR coverage separately. For logical archives, compare trusted digests and inspect `pg_restore --list`. A listing alone cannot establish row integrity. Plain SQL requires a separate psql restore test.

**Stage C — isolated restore:** provision an ephemeral, access-controlled target; restore using verified files and required WAL; start PostgreSQL; execute schema/data checks and application smoke tests; record the recovered point and phase timings. Measure RTO from service disruption to validated reopening. A paused copy alone leaves RTO unverified.

**Stage D — report and alert:** publish success/failure with immutable evidence, classify causes, open incidents when RPO/RTO is at risk and notify owners. Keep the last known-good recovery chain intact.

**Stage E — retention:** delete artifacts only through an independently approved, dependency-aware retention process. Verify that removing a base backup or WAL segment cannot invalidate the required recovery window. Do not let the same unattended workflow both declare backups valid and erase all alternatives.

## 6. Backup/restore evidence ledger

Record backup ID, cluster/system identifier, PostgreSQL major version, base-backup start/stop LSN, timeline, WAL coverage, manifest/hash status, destination, encryption state, retention expiry, restore-test date, achieved recovery point, validation results, elapsed RTO, operator and ticket. Protect evidence from unauthorized edits and exclude passwords.

Keep latest attempts and last verified successes separately. A fresh upload can contain an old snapshot. Determine RPO using commit evidence at the disruption reference and the state actually recovered. Oldest retained recovery points also need their base backups, incremental dependencies, WAL and timeline history.

## 7. Failure response runbook

1. **Backup missed:** inspect scheduler, access, disk, network and backup-tool exit status; confirm last verified recovery point.
2. **Archiver failing:** inspect `pg_stat_archiver`, archive destination and `pg_wal` free space; avoid manual WAL deletion.
3. **Manifest mismatch:** quarantine failed artifact, retain alternate copies and run fresh verification; never mark usable.
4. **Restore failed:** preserve logs, isolate missing roles/extensions/tablespaces/WAL and retry on a fresh disposable target.
5. **RPO/RTO breach:** declare incident, estimate recoverable point and elapsed recovery time, engage application/business owners and prioritize a verified restore path.
6. **Repeated false alerts:** improve signal design and quiet-period handling, not by disabling recovery-critical monitoring.

## 8. Safe automation design

Use least-privilege backup/restore identities, secret injection, immutable backup IDs, per-run timeouts, idempotent scheduling, concurrency controls, resource quotas, isolated network access and auditable approval gates. A recovery job must not point at production PGDATA, promote a restored node into live traffic, or remove old backups without explicit authorization. Implement dry-run, rollback and failure injection tests.

The [summary checker](../scripts/046-check-evidence.py) evaluates the latest finished backup and drill attempts for one physical cluster. It checks recorded flags, identifiers and ages. It cannot authenticate records, detect a scheduler that omits failures, or inspect live WAL. Monitor scheduler deadlines and collector heartbeats independently. Alert on both policy failures and unknown evidence. Never use a successful summary to authorize deletion or promotion.

## 9. Hands-on lab and acceptance

[Chapter 046 lab](../labs/046-backup-monitoring-restore-validation-and-recovery-automation-lab.md) provides read-only monitoring SQL, a sample evidence ledger, a safe local monitoring script and a restore-validation checklist. The Bash collector reports telemetry. The offline checker evaluates the separate ledger summary. Neither performs a restore or changes backup retention.

**Acceptance:** distinguish freshness, integrity and restore success; define actionable SLOs; detect archive risk; produce auditable restore evidence; demonstrate that automation fails closed.

## Official references

- [Replication slot states](https://www.postgresql.org/docs/18/view-pg-replication-slots.html)
- [Backup progress](https://www.postgresql.org/docs/18/progress-reporting.html)
- [WAL and recovery functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html)
- [Monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [pg_verifybackup](https://www.postgresql.org/docs/18/app-pgverifybackup.html)
- [Continuous archiving](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)

[Previous · 045](045-point-in-time-recovery-and-disaster-recovery-lab.md) · [Course index](../README.md) · [Lab 046](../labs/046-backup-monitoring-restore-validation-and-recovery-automation-lab.md) · [Next · 047 — PostgreSQL Replication Slots, WAL Retention and Failure Modes](047-postgresql-replication-slots-wal-retention-and-failure-modes.md)
