# Chapter 092 — Cross-Region Backup, Restore and DR Automation Lab

**PostgreSQL 18 · Disposable isolated restore only · [Partial test results](../REVIEW-091-100.md) · Acceptance pending**

## 1. Safety

Use a disposable PostgreSQL 18 cluster and isolated restore target. Never restore into a live primary data directory or expose a recovered candidate to production write routing. Cross-region access must be verified independently; copying between folders on one host is only a local simulation.

## 2. Preflight

Run [092 recovery preflight SQL](../labs/sql/092-cross-region-recovery-preflight.sql). Record version, system identity through approved administration tooling, WAL/archive settings, slots, archiver status, backup policy, UTC time, recovery objectives and owner approvals.

Treat archive configuration flags and archiver counters as diagnostics. They cannot establish remote object durability. Use the authorized DR reader to verify actual objects. Redact addresses, object locations and identifiers before sharing.

## 3. Establish a recoverable boundary

Use a fresh disposable self-managed source with continuous archiving, no custom tablespaces and no timeline changes during this exercise. Choose a unique run suffix and replace r001 throughout. Run each statement separately with autocommit enabled and stop on errors. Restrict administrative functions to the authorized lab operator.

```sql
CREATE TABLE public.ch092_marker (
  marker text PRIMARY KEY, created_at timestamptz NOT NULL DEFAULT clock_timestamp()
);
```

Take a full plain-format PostgreSQL 18 base backup with streamed WAL and a manifest using the approved backup identity. Wait for successful completion before creating any markers. Record start, end, system identifier, timeline and backup ID in the [chain manifest](dr/092-backup-recovery-chain-manifest.csv). Switch segments so the target requires WAL beyond the backup.

```sql
SELECT pg_switch_wal();
INSERT INTO public.ch092_marker(marker) VALUES ('r001_before');
SELECT pg_create_restore_point('ch092_r001') AS target_lsn;
INSERT INTO public.ch092_marker(marker) VALUES ('r001_after');
SELECT marker FROM public.ch092_marker ORDER BY marker;
SELECT pg_switch_wal();
```

Record both acknowledged inserts, the returned LSN and the source query showing both rows. On the source, substitute the actual returned LSN for the example in `SELECT pg_walfile_name('0/12345678'::pg_lsn)` and record the segment name for the negative test. Confirm the required segment is beyond the WAL included in the base copy. If the copy already includes it, choose a new test boundary and repeat with a fresh fixture. The final switch lets archiving process the segment. It does not confirm delivery.

## 4. Verify the remote copy

Wait for independent retrieval of the backup, required timeline history and contiguous WAL through the final switch. Compare object versions, sizes and integrity evidence with the protected source inventory. Fail on a missing or conflicting object. Verify decryption with the DR identity while source access is blocked. A local simulation leaves regional independence NOT VERIFIED.

On the isolated host stage a fresh plain copy under a run-specific directory. Verify the untouched copy with matching PostgreSQL 18 tools before changing any configuration. For example, run the following from the private staging directory.

```bash
pg_verifybackup ./r001/base
```

Stop on a nonzero exit. Keep the verified original immutable and prepare a separate working copy. Check symlinks, configuration includes, postgresql.auto.conf, sockets, archive destinations, background workers and external jobs. Block production egress, disable outbound archiving and prevent automatic promotion. Do not reuse a source data path or allow access to production tablespaces.

## 5. Recover to the named point

Use the working copy only. Configure a tested restore_command that fetches the requested %f from the approved DR inventory into %p and returns success only on a complete verified copy. Return nonzero for unavailable files. Preserve recovery logs and impose an outer deadline. Create recovery.signal in the working data directory and confirm standby.signal is absent. Remove conflicting target overrides from the working configuration. For this same-timeline fixture use these settings.

```conf
hot_standby = on
archive_mode = off
recovery_target_timeline = 'current'
recovery_target_name = 'ch092_r001'
recovery_target_action = 'pause'
```

Start on an isolated endpoint. Wait for the server log naming the restore point and confirming the pause. Readiness alone is insufficient. If the server exits, unexpectedly becomes writable or misses the deadline, stop the drill and quarantine the copy.

## 6. Verify the recovered state

Connect directly to the verified restore endpoint and the original fixture database in a fresh session. Run the following read-only checks.

```sql
SELECT pg_is_in_recovery() AS recovering,
       CASE WHEN pg_is_in_recovery() THEN pg_get_wal_replay_pause_state() END AS state,
       pg_last_wal_replay_lsn() AS replay_lsn;
SELECT count(*) AS total,
       count(*) FILTER (WHERE marker='r001_before') AS earlier,
       count(*) FILTER (WHERE marker='r001_after') AS later
FROM public.ch092_marker;
```

Require recovering true, state paused and counts (1, 1, 0). Reconcile the log target, timeline and replay evidence. Both rows indicate overshoot or an incorrect endpoint. Zero rows indicate that the earlier marker is missing. Run read-only application checks and verify expected roles and extensions. Leave the server paused until controlled shutdown. Do not resume replay to conduct a write test.

For example, disruption at 12:00:00 UTC with a verified recovery point at 11:59:40 gives a 20-second recovery point age. Restore from 12:01 to 12:07 takes 360 seconds. If validated application service returns at 12:09, end-to-end recovery took 540 seconds. Deliberately excluding the later fixture row demonstrates PITR precision. This alone cannot measure actual data loss or service recovery.

## 7. Failure injection

Use separate disposable copies and a fresh destination for each run. Withhold the required post-backup segment containing the restore point from a test inventory. Confirm no alternate cache or source stream can supply it. Base verification can still pass. In the local rehearsal, pg_verifybackup succeeded but startup failed when the archive lacked the segment containing the target. Check the server log for failure to reach the configured target and verify the instance stopped. A refused connection by itself cannot identify the cause. Require a blocked restore, an alert and no writable service. Repeat with a test identity denied decryption. Preserve redacted evidence and never change production keys or source objects.

## 8. Runbook and acceptance

Complete the [restore runbook](dr/092-isolated-restore-automation-runbook.md) and [scorecard](acceptance/092-cross-region-recovery-scorecard.csv). The paused exercise supplies evidence for REC07, REC08, REC15 and REC17. It cannot complete REC09, REC10 or REC12 on its own. Keep write acceptance, fencing, application cutover and service RTO unverified unless separately exercised under Chapter 091 controls.

**Full exercise acceptance remains pending.**

[Return to Chapter 092](../chapters/092-postgresql-cross-region-backup-restore-and-disaster-recovery-automation.md) · [Course index](../README.md)
