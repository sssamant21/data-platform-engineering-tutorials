# Chapter 064 — PostgreSQL WAL Archiving and Point-in-Time Recovery

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

## 1. Mission

Recover a cluster to the instant between two commits. Prove that the first change survived, the second was excluded and recovery used the intended archive. Start with [Chapter 063](063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification.md) for physical backup verification.

## 2. What must survive?

A base backup supplies the files. Write-ahead log (WAL) records let PostgreSQL reconstruct a consistent cluster and replay later changes. Recovery applies to the entire cluster. For a single dropped table, recover in isolation first and reconcile the selected data before any application change.

Choose a base whose required consistency point precedes the target. Retain the WAL from the start of that backup through the records needed to establish the stopping boundary, plus the correct timeline history. Keep decryption keys, configuration, extension libraries and restore credentials accessible separately. Test retrieval from the protected copy. A replica can replay the very deletion the operator needs to undo.

## 3. PostgreSQL settings

| Setting | Decision |
|---|---|
| wal_level | Use replica or logical. Changing it requires restart. |
| archive_mode | Enable on the source at startup. Use off on the standalone recovery host to prevent archive writes. |
| archive_command or archive_library | Select one active method. An empty command with archiving enabled can leave WAL accumulating. |
| archive_timeout | Encourages segment switches during low activity. Allow for transfer delays and increased storage from early switches. |
| full_page_writes | Keep enabled to protect recovery from partially written pages. |
| restore_command | Retrieve the requested file from a read-only archive. Return nonzero if unavailable. |
| recovery_target_time | Use one explicit timestamp with numeric UTC offset. Do not combine it with another target type. |
| recovery_target_inclusive | With a time target, false excludes a commit exactly at the target. A commit strictly before it is included. |
| recovery_target_timeline | Pin the intended numeric timeline for this drill. The default latest may follow a different descendant. |
| recovery_target_action | Use pause with hot_standby enabled for read-only inspection. With hot_standby off, pause behaves like shutdown. |

Review the [redacted inventory](../labs/sql/064-archive-inspect.sql) and authoritative configuration privately. Changes to archive_command can be reloaded. Verify effective values and logs after reload or restart.

## 4. Archive publication and retries

PostgreSQL may submit an already archived file after a crash. Return success only for a durable new copy or a durable byte-identical existing copy. A differing object under the same name is a collision. Preserve both sources of evidence, report failure and investigate cluster identity and archive routing. A check followed by an ordinary copy can race another writer or expose a partially written file.

The [Linux lab helper](../scripts/064-archive.py) copies to a private temporary file inside the destination filesystem, flushes the file, creates the final name with a hard link that cannot overwrite an existing name, removes the staging name and synchronizes the directory. On a duplicate it compares bytes and syncs the identical file. Failure propagates through the command exit status. The helper expects stable completed input files, trusted parent directories and a private local filesystem supporting hard links and directory fsync. It does not implement object storage, encryption, remote durability, archive expiration or immutable retention.

Use a distinct archive namespace for each independent cluster history. Never let a restored clone write to its source archive. Monitor archive capacity, source pg_wal free space, retry logs and sustained failure counts. An archiver outage can fill the source disk. Never delete live WAL to relieve that pressure.

## 5. Observe the archive

A completed WAL segment becomes eligible for file archiving. An old last_archived_time during a quiet period can be benign. Conversely, last_archived_wal does not establish that every earlier file is present. Compare counters within the same stats_reset interval and inspect server logs because some archiver process failures escape failed_count.

A privileged pg_switch_wal() request can close the current segment early. If no WAL has been written since the previous switch, it can do nothing. It does not wait for durable archive delivery. Verify retrieval separately under the restore identity. Record timeline and segment boundaries, file integrity and elapsed delivery time.

The lab samples a flush position after each commit. This position is the exclusive end of the flushed range and can include unrelated WAL. To locate its last byte on PostgreSQL 18, the script subtracts one byte before calling pg_walfile_name. With 16 MiB segments, a flush at 0/2000000 covers bytes through 0/1FFFFFF. The unadjusted address names the following file. Preserve the original LSN for comparisons and verify the entire archive range.

## 6. Establish the recovery base

Create the run-specific fixture first. Take a plain base backup with -X stream and verify its manifest and required consistency WAL. Preserve an immutable original. Only then generate the two test transactions. This ordering puts the tested changes beyond the backup's consistency point. Review the retained archive independently because bundled WAL can mask missing archive files.

## 7. Choose a defensible target

Suppose the source acknowledges the first commit by 10:00:01 UTC. Sample the server clock at 10:00:02, then start the second write at 10:00:03. With a stable clock, the sampled instant lies between commits. An inserted_at column describes insertion time and cannot establish commit order on its own.

The [marker script](../labs/sql/064-markers.sql) uses separate commits and checks the observed ordering. Retain the post-target transaction's WAL as well. For a time target, replay needs a timestamped transaction boundary that establishes where to stop. If WAL ends before the configured target can be reached, recovery can terminate fatally. Never remove the target just to get a successful startup.

For a planned change, a unique named restore point can avoid guessing a timestamp. Select recovery_target_name instead of recovery_target_time in a separate trial. Record the point's location and ensure its WAL is protected.

## 8. Restore and inspect

Use the [isolated lab procedure](../labs/064-postgresql-wal-archiving-and-point-in-time-recovery-lab.md). Start a verified working copy with recovery.signal, no standby.signal, no upstream connection and read-only archive access. Confirm the effective configuration after all includes and postgresql.auto.conf overrides. Block outbound connections independently of the listener configuration.

A readiness probe can succeed before replay reaches the target. Require a server log identifying the target stop, a matching timeline, pg_is_in_recovery() true and pg_get_wal_replay_pause_state() equal to paused. A requested pause is insufficient. Review the two markers and application evidence before any action.

The basic drill stops the clone while paused. At a configured target pause, pg_wal_replay_resume() ends recovery and can make the instance writable. Treat that as a separate cutover decision. An earlier target requires a fresh working copy. Do not promote an unverified candidate.

## 9. Timeline history and branches

Finishing archive recovery creates a new timeline. Retain the relevant parent and child WAL and history files. A child timeline can include the same segment numbers as its parent with different contents. Select a branch using the recorded history and intended incident path. A shared physical system identifier cannot distinguish a clone from its source.

## 10. Failure diagnosis

| Symptom | Investigation and response |
|---|---|
| Archive stalled | Check WAL generation, command exit, storage access, quota and logs. Protect source disk headroom. |
| Archive name collision | Preserve the existing file. Compare identities and bytes before repairing the archive path. |
| File unavailable | Distinguish a probe for nonexistent history from a required WAL gap. Check timeline, recovery logs and actual retrieval. |
| Shutdown instead of pause | Check hot_standby, target action and startup logs. Keep the candidate isolated. |
| Both markers present | Check timezone, stopping boundary, recovery.signal and target overrides. Rebuild from the verified base. |
| Neither marker present | Check the selected base, timeline, archived segments, run identifier and actual pause state. |

## 11. RPO and RTO

For an incident, measure the gap from the incident to the verified consistent point and reconcile acknowledged writes. Include detection, decision, retrieval, replay, validation and routing in elapsed service recovery time. Keep the planned exclusion of the second marker separate from unintended data loss. A paused clone demonstrates a recovery boundary. It does not demonstrate production service restoration.

## 12. Acceptance gates

Require protected base and archive evidence, actual retrieval of post-backup WAL, target-stop logs, correct marker values, independent isolation checks and verified shutdown. Keep application, retention, key recovery and service recovery results separate. Record each missing test as pending.

## Official references

- [Continuous archiving and recovery](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [WAL and recovery target settings](https://www.postgresql.org/docs/18/runtime-config-wal.html)
- [Recovery and WAL functions](https://www.postgresql.org/docs/18/functions-admin.html)
- [Physical base backups](https://www.postgresql.org/docs/18/app-pgbasebackup.html)
- [Archiver statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [Cluster identity](https://www.postgresql.org/docs/18/functions-info.html)
- [psql scripting](https://www.postgresql.org/docs/18/app-psql.html)

[Previous · 063](063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification.md) · [Course index](../README.md) · [Lab 064](../labs/064-postgresql-wal-archiving-and-point-in-time-recovery-lab.md) · [Next · 065 — PostgreSQL Backup Retention, Automation and Restore Testing](065-postgresql-backup-retention-automation-and-restore-testing.md)
