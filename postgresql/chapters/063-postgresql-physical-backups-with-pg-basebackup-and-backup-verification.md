# Chapter 063 — PostgreSQL Physical Backups with pg_basebackup and Backup Verification

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

## 1. Learning objectives

Create a full physical base backup, check its consistency WAL, verify an independently transferred copy and plan a safe startup drill. Track each result separately. [Chapter 062](062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall.md) covers logical exports for selective recovery.

A physical base backup captures the cluster, including its databases, catalogs and tablespaces. It does not install operating system packages, extension binaries or files maintained outside the copied paths. Inventory external configuration, certificates and encryption keys separately. Treat the entire artifact as sensitive because it includes role metadata and application data.

## 2. What has been proved?

| Evidence | Supported conclusion | Remaining question |
|---|---|---|
| pg_basebackup exits successfully | The tool completed the requested copy | Did storage or transfer change any required bytes? |
| Manifest and plain-format WAL verification succeed | The checks passed for the covered files and consistency WAL | Can a compatible server start with the intended paths and dependencies? |
| An isolated clone starts and finishes recovery | The clone reached a usable database state | Are the right data, access controls and business operations available? |
| Application probes and journal reconciliation succeed | The tested workload works at the observed recovery point | Can the service meet its recovery objectives during the specified failure? |

## 3. Preflight and capacity

Use a dedicated LOGIN role with REPLICATION and narrow physical replication HBA access. Require verified TLS and protected credentials. Replication access can expose all database contents. Keep it separate from the monitoring identity. Verify the intended primary against independent inventory and freeze routing and tablespace changes during the lab.

Run the [preflight SQL](../labs/sql/063-preflight.sql). The lab expects wal_level of replica or logical, full_page_writes enabled, two free WAL senders and one free replication slot. The main backup connection and concurrent WAL stream each use a sender. With PostgreSQL 18 streaming and no named slot, pg_basebackup normally creates a temporary slot. The counts are estimates at inspection time. Reserve capacity for existing replication and reconnects.

Monitor free space in source pg_wal, replication slot retention, WAL generation, backup throughput and service latency. A slow stream can accumulate retained WAL. A retention limit can also invalidate a lagging slot. On a threatened capacity breach, stop the trial and investigate. Never remove WAL files manually.

### Size each storage location

For a plain backup, suppose copied files excluding WAL occupy 400 GiB. At 20 MiB/s over 30 minutes, the source generates about 35.2 GiB of WAL. Plan for at least 435.2 GiB before segment rounding, earlier required WAL, metadata, growth and safety margin. A second working copy needs its own allocation. Assess source retention separately. Compression, tablespaces and workload bursts change the calculation.

If the backup source is a standby, verify that its upstream primary has full_page_writes enabled. Promotion during the copy fails the backup. With -X none, a quiet primary can also delay completion because the standby cannot force a WAL switch on the primary. Plan for these conditions before moving backup load to a replica.

## 4. Choose the backup layout and WAL method

| Choice | Behavior | Operational consequence |
|---|---|---|
| Plain, -Fp | Produces a directory tree | Supports direct consistency WAL verification. Check tablespace destinations before copying. |
| Tar, -Ft | Produces archives for the base and any tablespaces, plus a WAL archive with streaming | PostgreSQL 18 can verify tar file contents, including supported compression. Direct tar verification requires --no-parse-wal. |
| -X stream | Receives WAL during the backup | Two replication connections. The lab uses this mode. |
| -X fetch | Requests required WAL at the end | The source must retain the entire required range until collection. Recycling can fail the backup. |
| -X none | Omits WAL | Supply the correct WAL independently before claiming recoverability. |
| -c spread | Spreads the initial checkpoint | Usually less disruptive than a fast checkpoint. Measure the initial wait. |
| --manifest-checksums=SHA256 | Records file digests in the manifest | Protect the manifest independently. File checksums do not encrypt the backup. |

A tar check with WAL parsing disabled leaves a coverage gap. For full validation, reconstruct the plain layout including tablespaces and streamed WAL in isolated storage, then run full verification with the correct WAL location. Never label a skipped WAL check as successful.

## 5. Protect tablespaces and source paths

In plain mode, additional tablespaces default to the same absolute paths on the backup host as on the source. A new destination for the main data directory does not isolate these paths. The basic [PowerShell lab](../labs/063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification-lab.md) rejects all user-defined tablespaces.

For a separately designed plain backup, inventory every location and supply one --tablespace-mapping=olddir=newdir per external tablespace. The old absolute path must match the source. Allocate private, unused destinations. Review all links after copying to the restore host and ensure they resolve exclusively to clone storage. Keep source volumes unmounted. Also inventory any external WAL directory. Preserve the original artifact unchanged.

## 6. Understand pg_verifybackup

The PostgreSQL 18 version 2 manifest contains the system identifier, files, required WAL ranges and a checksum of the manifest content. WAL files are handled separately from ordinary file entries. Use matching PostgreSQL 18 tools, including pg_waldump. The verifier needs the correct version to parse WAL.

1. Validate the manifest and compare the cluster identifier with trusted inventory.
2. Check the expected file set, file sizes and recorded checksums.
3. In plain mode, require successful parsing of all consistency WAL ranges. Missing or incompatible pg_waldump is a failed prerequisite.
4. Repeat on an independent copy before editing configuration or starting PostgreSQL.

The verifier makes exceptions for files such as postgresql.auto.conf, standby.signal and recovery.signal. It also handles pg_wal separately. Inspect startup behavior independently. A local manifest digest cannot authenticate a backup and manifest replaced together. Keep the trusted digest and evidence outside the backup writer's control.

## 7. Restore and recovery drill

Use the same PostgreSQL major and compatible architecture, build settings, extension libraries, locale and collation environment. Run the clone under a dedicated non-administrator OS account on a separate isolated host. Block outbound connections before starting any copied code. Never boot the preserved backup.

Prepare a reviewed clone configuration. Inspect data_directory, include files, postgresql.auto.conf, HBA, TLS paths, preload libraries, background workers, archive commands, recovery hooks, subscriptions and replication settings. A different port alone cannot prevent outbound traffic or a redirected data directory. Keep the original backup_label and required WAL intact. Avoid -R for this standalone drill because it provisions standby behavior.

With required WAL in place, start only the working copy. Confirm the actual data directory, local endpoint, start time and expected system identifier. Physical clones normally share that identifier with the source. Verify the clone is out of recovery, check a committed pre-backup marker and run representative application and permission tests. Collect shutdown evidence before releasing the isolated environment.

## 8. Failure diagnosis

| Symptom | First investigation | Response |
|---|---|---|
| Replication refused | Physical replication HBA, source address, role, TLS | Correct the specific mismatch without weakening authentication |
| Stream cannot start | Sender and slot capacity, concurrent jobs | Reschedule or free planned capacity through the owner |
| Missing WAL | Timeline, range, method, retention, archive retrieval | Retrieve matching segments or take a new backup. Never fabricate WAL. |
| Manifest or checksum mismatch | Compare protected digest and independent copy | Quarantine the copy, preserve evidence and investigate storage or transfer |
| Clone fails to start | Review private startup logs, paths, permissions and version | Keep it isolated and investigate the original error |
| Backup degrades service | Checkpoint I/O, WAL growth and storage saturation | Stop at agreed limits, adjust scheduling or test throttling |

## 9. RPO, RTO and retention

The WAL range needed to make a base consistent is distinct from the archive required to recover beyond it. Test later targets using [Chapter 064](064-postgresql-wal-archiving-and-point-in-time-recovery.md). Keep required bases, incremental ancestors where applicable, timeline history, WAL, credentials and keys for the entire promised window.

Record backup, retrieval, verification, replay and validation durations separately. Measure elapsed interruption through service validation and routing as described in [Chapter 061](061-postgresql-backup-strategy-rpo-and-rto-fundamentals.md). A clone that starts in 12 minutes has demonstrated a startup time, while retrieval and application recovery may take much longer.

## 10. Acceptance gates

Require identity and path checks, successful capture, trusted transfer, manifest and WAL verification, isolated startup, application reconciliation, measured recovery time and safe shutdown. Mark each missing result pending. The [lab](../labs/063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification-lab.md) provides the evidence checklist.

## Official references

- [pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)
- [pg_verifybackup](https://www.postgresql.org/docs/18/app-pgverifybackup.html)
- [Continuous archiving and PITR](https://www.postgresql.org/docs/18/continuous-archiving.html)
- [Backup manifest](https://www.postgresql.org/docs/18/backup-manifest-format.html)
- [Replication settings](https://www.postgresql.org/docs/18/runtime-config-replication.html)
- [Monitoring statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [pg_ctl](https://www.postgresql.org/docs/18/app-pg-ctl.html)
- [Password files](https://www.postgresql.org/docs/18/libpq-pgpass.html)
- [Cluster information](https://www.postgresql.org/docs/18/functions-info.html)
- [PostgreSQL 18 · `data_directory`](https://www.postgresql.org/docs/18/runtime-config-file-locations.html#GUC-DATA-DIRECTORY)

[Previous · 062](062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall.md) · [Course index](../README.md) · [Lab 063](../labs/063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification-lab.md) · [Next · 064 — PostgreSQL WAL Archiving and Point-in-Time Recovery](064-postgresql-wal-archiving-and-point-in-time-recovery.md)
