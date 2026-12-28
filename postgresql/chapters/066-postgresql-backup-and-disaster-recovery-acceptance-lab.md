# Chapter 066 — PostgreSQL Backup and Disaster Recovery Acceptance Lab

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 | **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

## 1. Mission

Prove that PostgreSQL can recover from a destructive incident within declared RPO and RTO, with correct data, secure artifacts, observable failures, and controlled cutover/rollback. This capstone integrates [Chapter 061](061-postgresql-backup-strategy-rpo-and-rto-fundamentals.md), [062](062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall.md), [063](063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification.md), [064](064-postgresql-wal-archiving-and-point-in-time-recovery.md), and [065](065-postgresql-backup-retention-automation-and-restore-testing.md).

## 2. Safety boundary and architecture

Use a dedicated PostgreSQL 18 source, a protected archive and a separate isolated restore environment. A physical copy inherits the source system identifier. Verify host, canonical data directory, service identity, port and network isolation independently. Never point this exercise at production data or routing.

Use independent working copies for three questions.

| Exercise | What must be demonstrated |
|---|---|
| Historical PITR | Replay stopped between known commits, retaining the reference row and first marker while excluding the second. |
| Latest safe recovery | The newest proven consistent state can be reconstructed from protected artifacts and reconciled against an independent journal. |
| Service recovery | The intended application path sustains agreed operations after validation and controlled lab routing. |

Use fresh disposable copies for negative tests. Keep the original backup, archive and source unchanged during restoration. Regional failover requires its own topology and evidence. Never imply it passed from a local exercise.

## 3. Recovery objectives and incident definition

Before execution sign the workload, maximum tolerable recovery point gap (RPO), service recovery deadline (RTO), stable observation window and permitted data loss. Specify success rate, latency, throughput, application reads and writes and the stop conditions. Use a unique run ID across evidence. Record scenario-specific host and backup identities separately.

In the synthetic incident the first marker commits, the source samples a UTC target, the second marker commits and only then does a guarded transaction remove the run-specific reference row. The second marker is deliberately excluded by the historical restore. It represents a legitimate pre-incident write that needs separate reconciliation before service acceptance. A timestamp observed after COMMIT bounds that commit. It does not provide the exact commit timestamp.

Start an external monotonic timer at the simulated interruption, no later than dispatching the destructive phase. Keep it running through detection, authorization, retrieval, replay, validation, routing and the full stable window. Do not restart the timer after a failed attempt.

## 4. Prerequisite acceptance

| Gate | Evidence |
|---|---|
| Source inventory | Version, system ID, database sizes, tablespaces, extensions, roles |
| Backup strategy | Logical and physical scope, WAL policy, schedule and retention |
| Integrity | pg_verifybackup success, manifests/checksums, offsite copy |
| Security | Least privilege, TLS, protected storage, encryption keys and audit trail |
| Archive health | WAL chain continuity, timeline history, no missing required segments |
| Operational readiness | Runbook, escalation, isolation, backup storage, spare capacity |
| Observability | Backup age, archive failures, disk/WAL growth, restore drill status |

Run [Chapter 066 inspection SQL](../labs/sql/066-dr-inspect.sql) and preserve its output. A green archive metric alone does not establish recoverability.

## 5. End-to-end test sequence

1. Record service objectives, recovery authority, clock health, source identity, endpoint isolation, capacity and a known-good rollback destination. Keep administrative access independent of test routing.
2. Create a fresh synthetic fixture and preserve its exact run-specific values externally before taking the base backup.
3. Capture and verify a plain base backup with streaming WAL. Retrieve it independently with the recovery credentials. Recheck the protected manifest and consistency WAL.
4. Record both committed markers, the target, simulated incident and deleted ID. Confirm the source state. Await durable archival through the later boundary and preserve segment inventory and history.
5. On the historical clone, use the selected timeline and exclusive time target. Require a target-stop log and a genuinely paused read-only server. Verify exact rows, primary keys and permissions.
6. On a second copy, recover the most recent safe state supported by the incident evidence. A replay through the deletion reproduces the damage. Validate the latest safe transaction boundary or reconcile a reviewed selective repair. Record any missing writes or uncertain outcomes.
7. Exercise the lab application through a separately authorized writable candidate with the prior writer fenced. Measure uninterrupted recovery time and reconcile the application journal.
8. Restore only a verified destination. Account for all accepted writes during the trial before moving the endpoint again. Preserve evidence and shut down identified test instances.

For the Chapter 064 command-based archive profile, the incident script requires a configured archive_command and an empty archive_library before modifying the fixture. Verify delivery independently. Record final_flush unchanged and retrieve WAL through the segment containing the byte immediately before that position. This sample bounds the deletion commit from above. It can include other WAL.

## 6. Scenarios and pass/fail

| ID | Scenario | Expected result |
|---|---|---|
| DR01 | Physical backup + manifest verification | Artifact complete, verified and protected |
| DR02 | Continuous WAL archiving | Required segments and history accessible |
| DR03 | PITR before accidental delete | Pre-target row present; post-target change absent |
| DR04 | Isolated recovery startup | PostgreSQL 18 starts without production connectivity |
| DR05 | Logical selective recovery | Isolated pg_restore restores object and permissions as designed |
| DR06 | Retention dry run | No required WAL/base backup selected for deletion |
| DR07 | Missing-WAL failure rehearsal | Recovery failure detected and not falsely accepted |
| DR08 | Backup corruption rehearsal | Verification rejects modified lab copy |
| DR09 | Key/offsite recovery | Copy and encryption keys independently available |
| DR10 | Monitoring and alert delivery | Archive failure and missed backup alerts routed |
| DR11 | Timed service recovery | Achieved RPO/RTO meet signed objectives |
| DR12 | Rollback | Prior writer fenced and destination reconciled before routing |

**Never intentionally corrupt the sole good backup.** For DR08, modify only a disposable *copy* of the artifact. For DR07, hide a segment only in a cloned lab archive, never the authoritative archive.

## 7. Recovery time and point calculations

| Measurement | Calculation |
|---|---|
| Recovery point gap | Simulated incident UTC minus the latest verified safe point at or before that incident |
| Elapsed service recovery | External monotonic time at the end of the first qualifying stable window minus interruption start |
| Recovery phase costs | Record phase start and end times. Use elapsed time for overlapping work. |

For example, if the interruption begins at 10:00 UTC and recovery is verified through 09:52, the gap is eight minutes. If service first meets all thresholds after 98 minutes and stays healthy for the required five minutes, recovery takes 103 minutes. Both meet illustrative limits of 15 and 120 minutes. A later relapse before the five minutes elapse restarts the observation window while the recovery clock continues.

Use a measured conservative point supported by replay, application records and clock uncertainty. An old last_archived_time, a successful pg_verifybackup result and the historical target time cannot establish that point. A lost acknowledgement requires reconciliation. Even when time limits are met, missing required operations or an unverified service path block acceptance.

## 8. Operational failure modes

| Failure | Investigation | Response |
|---|---|---|
| pg_verifybackup failure | Missing/changed files, WAL, manifest | Quarantine backup; use verified alternative |
| WAL archive gap | archive_command failures, retention, timeline | Stop promotion and investigate chain |
| Recovery target not reached | Missing WAL, wrong UTC, timeline | Preserve logs, select valid target |
| Startup fails | Permissions, config, extensions, tablespaces | Correct isolated restore only |
| Backup inaccessible | Credentials, KMS, region outage | Test independent key and storage recovery |
| RTO exceeded | Slow provisioning, transfer or replay | Measure bottleneck and revise architecture |
| Data mismatches | Wrong recovery target or application reconciliation | Fail acceptance; do not cut over |

## 9. Evidence and signoff

Use the [lab runbook](../labs/066-postgresql-backup-and-disaster-recovery-acceptance-lab.md), [inspection SQL](../labs/sql/066-dr-inspect.sql), [fixture SQL](../labs/sql/066-dr-fixture.sql) and [scorecard CSV](../labs/acceptance/066-dr-acceptance-scorecard.csv). The [offline checker](../scripts/066-dr-review.py) validates the twelve scorecard entries and compares recorded intervals against supplied limits. It cannot authenticate evidence or sign a recovery decision. Attach timestamps, commands, exit codes, manifest hashes, archive inventory, recovery logs, SQL results, metrics screenshots, RPO/RTO calculation, deviation log and named approvers.

**PASS requires all mandatory gates proven, no unresolved critical findings, achieved RPO/RTO within signed limits, and explicit signoff.** Any unexecuted mandatory test is NOT VERIFIED and cannot count as PASS. GitHub publication is not runtime acceptance.

## Official references

- [Backup and restore](https://www.postgresql.org/docs/18/backup.html)
- [Continuous archiving and recovery](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)
- [pg_verifybackup](https://www.postgresql.org/docs/18/app-pgverifybackup.html)
- [Recovery targets and actions](https://www.postgresql.org/docs/18/runtime-config-wal.html)
- [WAL and recovery controls](https://www.postgresql.org/docs/18/functions-admin.html)
- [System identity](https://www.postgresql.org/docs/18/functions-info.html)
- [Failover and fencing](https://www.postgresql.org/docs/18/warm-standby-failover.html)
- [PostgreSQL 18 · `last_archived_time`](https://www.postgresql.org/docs/18/monitoring-stats.html#PG-STAT-ARCHIVER-VIEW)

[Previous · 065](065-postgresql-backup-retention-automation-and-restore-testing.md) · [Course index](../README.md) · [Lab 066](../labs/066-postgresql-backup-and-disaster-recovery-acceptance-lab.md) · [Next · 067 — PostgreSQL Streaming Replication and High Availability Architecture](067-postgresql-streaming-replication-and-high-availability-architecture.md)
