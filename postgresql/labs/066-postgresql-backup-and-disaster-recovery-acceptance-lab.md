# Chapter 066 — Backup and Disaster Recovery Acceptance Lab

**PostgreSQL 18 · Isolated Linux lab** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

Use the [chapter](../chapters/066-postgresql-backup-and-disaster-recovery-acceptance-lab.md) and a private copy of the [12-gate scorecard](acceptance/066-dr-acceptance-scorecard.csv). Every gate is mandatory. Treat regional failover separately. Never perform these injections on production, shared archives or the sole recovery copy.

## 1. Assign roles and freeze the contract

Name the incident commander, backup and recovery operators, application verifier and independent reviewer. Sign the RPO, RTO, stable window, workload, latency and error thresholds before testing. Preserve a separate administration path. Stop on target ambiguity, clock jumps, missing WAL, unexpected writers, unsafe storage paths or a breached resource limit. Record failures even if a later trial succeeds.

Prepare a new ch066_lab database on a dedicated PostgreSQL 18 primary with only built-in tablespaces. Use the [Chapter 064 archive setup](064-postgresql-wal-archiving-and-point-in-time-recovery-lab.md) with a fresh private archive namespace and the [Chapter 063 physical backup safeguards](063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification-lab.md). Reserve independent storage, recovery credentials and isolated restore hosts. Use no competing writers or scheduled jobs.

| Direct libpq service | Required setup |
|---|---|
| ch066_source | ch066_operator, an ordinary login with database CREATE, pg_control_system(), pg_switch_wal() and required WAL inspection access |
| ch066_replication | Dedicated physical replication login with appropriate HBA, two available senders and one free temporary slot |
| ch066_clone | Precreated ch066_observer with LOGIN, CONNECT, pg_control_system() and recovery inspection access. Use only on the isolated clone on port 55466. |

Use fixed endpoints, private password files, SCRAM, trusted CA, sslmode=verify-full, gssencmode=disable and bounded connection timeouts. Confirm the source operator and observer have no privileged memberships. Verify the source identity against independent inventory. Use Bash from the repository root. Set SOURCE_ID, a new RUN_ID of 1–48 ASCII letters, digits, hyphens or underscores, and a private absolute BACKUP_ROOT outside all data and archive paths.

## 2. Baseline and physical backup

~~~bash
set -eu
umask 077
: "${SOURCE_ID:?required}" "${RUN_ID:?required}" "${BACKUP_ROOT:?required}"
run_dir=$(mktemp -d "$BACKUP_ROOT/ch066.XXXXXXXX")
printf '%s\n' "$run_dir"
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch066_source' -f postgresql/labs/sql/066-dr-inspect.sql > "$run_dir/preflight.txt"
cat "$run_dir/preflight.txt"
~~~

Review the [inventory](sql/066-dr-inspect.sql), roles, database sizes, archive settings and source paths privately. Confirm actual archive retrieval. The [guard](sql/066-source-guard.sql) checks selected session properties and cannot detect a wrong physical clone sharing the system ID. Keep services and routes fixed.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch066_source' -v expected_id="$SOURCE_ID" -v run_id="$RUN_ID" -f postgresql/labs/sql/066-dr-fixture.sql
pg_basebackup -w -d 'service=ch066_replication' -D "$run_dir/base" -Fp -X stream -c spread -P --manifest-checksums=SHA256
python3 postgresql/scripts/063-verify.py "$run_dir/base" --source-id "$SOURCE_ID" > "$run_dir/base.json"
~~~

The [fixture](sql/066-dr-fixture.sql) refuses an existing schema. Record the run marker and reference payload. Confirm the [verification receipt](../scripts/063-verify.py), protect the manifest digest separately and verify the retrieved copy. Record the selected timeline as a decimal number. Even a verified base does not prove later WAL coverage.

## 3. Controlled incident on the source only

The [incident script](sql/066-incident.sql) deletes exactly the synthetic row matching this run after two committed markers. Confirm the endpoint again, verify the protected base and start external monotonic timing before launching the command. This conservative start includes marker setup. Record it as incident_ms. The server's incident_utc immediately before the deletion is the reference for data loss. Never wrap this script in a single transaction.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch066_source' -v expected_id="$SOURCE_ID" -v run_id="$RUN_ID" -f postgresql/labs/sql/066-incident.sql > "$run_dir/incident.txt"
cat "$run_dir/incident.txt"
~~~

Require a strictly bracketed UTC target, three source events, deleted ID 1 and zero remaining reference rows. A missing row makes DELETE RETURNING with psql's gset fail. Stop on any error and investigate before a fresh trial. Record final_flush and the segment containing its last flushed byte and retrieve the complete WAL range through it with the required history. A switch request does not wait for delivery.

## 4. Historical PITR and latest safe recovery

Prepare a new offline working copy, verify it again against the protected digest and isolate all outbound connections. Review configuration includes, paths, services, TLS, HBA and preload libraries. Keep backup_label and required WAL. Use a read-only archive, recovery.signal, no standby.signal, no upstream, archive_mode off, loopback only and port 55466. Follow Chapter 064 with this run's target_utc, numeric recovery_target_timeline, recovery_target_inclusive false, recovery_target_action pause and hot_standby on. Require target-stop logs. Never manually pause replay to satisfy the check.

On the clone host set the variables from the source record. Check its process and directory independently.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch066_clone' -v expected_id="${SOURCE_ID:?required}" -v run_id="${RUN_ID:?required}" -v timeline="${TIMELINE:?required}" -v target_utc="${TARGET_UTC:?required}" -f postgresql/labs/sql/066-paused.sql
~~~

The [paused assertions](sql/066-paused.sql) require the run marker, first event and original payload, with no second event. Record the replay position and compare the logs with the archived timeline. Keep this clone read-only and stop it after evidence collection.

For DR11 use a different verified copy. Use the separately recorded safe_target_utc between second_ack and incident_utc. Verify that the logs and restored state actually establish this boundary before using it for verified_through_utc. If timestamp resolution is insufficient, use independently verified transaction or WAL evidence. Require both markers and the reference row, plus journal reconciliation. Record the latest verified safe point separately. A later replay that reproduces the deletion is unsuitable for service. Never reuse the historical assertion script for this different expected state.

After stopping the historical copy, configure the second copy with the later target and repeat the endpoint and log checks. Set SAFE_TARGET_UTC, SECOND_ACK and INCIDENT_UTC from the same incident record. Run the [later boundary check](sql/066-safe.sql) on that paused copy.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch066_clone' -v expected_id="${SOURCE_ID:?required}" -v run_id="${RUN_ID:?required}" -v timeline="${TIMELINE:?required}" -v target_utc="${SAFE_TARGET_UTC:?required}" -v second_ack="${SECOND_ACK:?required}" -v incident_utc="${INCIDENT_UTC:?required}" -f postgresql/labs/sql/066-safe.sql
~~~

The second marker’s stored description says “must be absent” because it describes the earlier exercise. At the later target that row must be present. An intact reference row demonstrates that the subsequent deletion has not replayed. A paused copy cannot establish service recovery time.

## 5. Complete the remaining gates

- **DR05–DR06.** Rehearse the [logical restore](062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall-lab.md) and [retention review](065-postgresql-backup-retention-automation-and-restore-testing-lab.md) with fresh evidence linked to the capstone run. Verify reader permissions and the surviving physical recovery paths.
- **DR07.** Exclude a required post-base segment from a separate read-only test view. Ensure no bundled WAL, streaming peer or fallback path supplies it. Require evidence that the intended gap prevented target recovery. An unrelated startup failure is inconclusive.
- **DR08.** On a separate disposable copy with no hard links or shared writable files, change a manifest-covered data file. Require pg_verifybackup to identify the intended mismatch. Never start this copy. Preserve the verified original.
- **DR09–DR10.** Retrieve protected artifacts with independent credentials and keys. Replay archive-failure and missed-backup signals through a test receiver. Record delivery, ownership and resolution.
- **DR11–DR12.** Fence the previous lab writer before authorizing a writable recovery candidate. Confirm a single writer and test fresh application reads and idempotent writes through the lab route. Restart the stable observation window after any threshold violation. Reconcile all acknowledged writes before switching back. Never route to the damaged original just because it starts. Restore and validate a safe fallback first, or keep traffic stopped and mark rollback unverified.

## 6. Review the scorecard

Fill every gate with the same run ID, measured observation, protected evidence reference, result and owner. Preserve original targets and mandatory flags. Record FAIL or PENDING when applicable. Prepare a separate timing JSON file. The following synthetic values illustrate the format. Replace every value with real observations. Normalize server timestamps to UTC ending in Z without dropping fractional seconds.

~~~json
{
  "run_id": "example-066",
  "first_ack": "2026-12-23T09:59:55Z",
  "target_utc": "2026-12-23T09:59:56Z",
  "second_start": "2026-12-23T09:59:57Z",
  "second_ack": "2026-12-23T09:59:58Z",
  "incident_utc": "2026-12-23T10:00:00Z",
  "verified_through_utc": "2026-12-23T09:59:59Z",
  "incident_ms": 1000,
  "stable_start_ms": 5881000,
  "validated_ms": 6181000
}
~~~

Use one external monotonic clock in milliseconds. The sample yields a one-second recovery point gap, a five-minute stable window and 103 minutes total recovery. Supply the signed objective limits in seconds. Use Python 3.11+ and private input files.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_066_review.py
python3 postgresql/scripts/066-dr-review.py "${SCORECARD:?required}" "${TIMING_JSON:?required}" --run "${RUN_ID:?required}" --rpo "${RPO_SECONDS:?required}" --rto "${RTO_SECONDS:?required}" --window "${WINDOW_SECONDS:?required}"
~~~

The [checker](../scripts/066-dr-review.py) tests structure, gate completeness, timestamp ordering and limits. It cannot prove that the evidence is authentic or that a stable window met service thresholds. An independent reviewer must compare the signed contract, original logs, journal, clocks and test results. Require explicit signoff and no unresolved critical findings.

## 7. Shutdown

Preserve the evidence bundle, isolate failed candidates and shut down only the identified lab processes. Verify listener closure, source archive health and retention protection. Never remove required WAL or backups during cleanup.

[Return to Chapter 066](../chapters/066-postgresql-backup-and-disaster-recovery-acceptance-lab.md) · [Course index](../README.md)
