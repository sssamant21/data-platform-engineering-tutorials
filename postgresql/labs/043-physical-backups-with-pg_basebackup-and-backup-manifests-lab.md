# Chapter 043 — Physical backup and manifest verification lab

**Disposable Chapter 004 primary · PostgreSQL 18** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Reserve the cluster

Use Linux, Python 3.11 or later, the non-root lab owner, PG_LAB_ROOT and PostgreSQL 18 psql, pg_basebackup, pg_verifybackup and pg_waldump. Confirm the entire cluster contains disposable data. A physical copy includes all databases and sensitive role information.

Reserve the instance against restarts, tablespace changes and other backup jobs. Separate connections cannot exclude concurrent changes. Check free bytes and inodes for the source and destination, including WAL growth during a slow checkpoint. Avoid a constrained memory-backed /tmp. The [runner](../scripts/043-physical-lab.py) requires twice the summed database sizes plus 1 GiB free as a small-lab precaution. This estimate excludes some cluster files and cannot guarantee sufficient space.

Before copying, record a known committed fixture result from ops_lab and a corresponding business invariant. For a fresh lab without application data, record the sorted database inventory and use the following catalog check as a minimal baseline. Leave application validation pending in that case.

~~~sql
SELECT datname, datallowconn FROM pg_database ORDER BY datname;
SELECT rolname, rolcanlogin, rolreplication FROM pg_roles
WHERE rolname IN ('lab_admin','lab_repl') ORDER BY rolname;
~~~

## 2. Take and verify the full backup

Run once from the repository root on the reserved instance.

~~~bash
python3 postgresql/scripts/043-physical-lab.py --reserved-disposable-lab
~~~

The runner checks the lab marker, authenticated primary and server start time. The [preflight query](sql/043-preflight.sql) estimates sender capacity and checks the replication role, WAL settings and tablespaces. The replication connection itself tests authentication. The runner requires the original zero-slot configuration and two free sender positions. It streams WAL with --no-slot using lab_repl. Monitor source disk use and stop if streaming cannot keep pace. Never weaken production retention to reproduce this configuration.

The printed private directory contains base and its sibling evidence files. Keep logs outside base so they do not appear as unexpected files during verification. Never start PostgreSQL in the evidence copy.

| Evidence | What to check |
|---|---|
| preflight.stdout | Connection guard 1, source system identifier, sender estimate and zero extra tablespaces |
| backup.stdout and backup.stderr | Review any diagnostics and confirm the backup step completed |
| base/backup_manifest | Version 2, expected source identifier, file checksums and required WAL ranges |
| verify.stdout and verify.stderr | Successful pg_verifybackup without filtering or skipping WAL |
| integrity.json | Manifest digest, timelines and LSNs, exit codes, UTC start times, elapsed seconds and recovery pending |

A missing receipt, timeout, unexpected diagnostics or changed manifest leaves integrity unverified. Inspect the failed attempt before retrying in a fresh directory. The runner limits each subprocess to 15 minutes and the manifest to 16 MiB for this small exercise. Preserve evidence privately. The lab copy shares the source failure domain.

## 3. Rehearse recovery separately

1. Transfer a copy to a separate disposable host with compatible PostgreSQL 18 binaries. Verify the digest against the protected receipt and run pg_verifybackup again on the untouched copy.
2. Apply the [chapter isolation checklist](../chapters/043-physical-backups-with-pg_basebackup-and-backup-manifests.md) to a new working copy. Stop if any source path, network route, job or archive destination remains reachable. Keep the original evidence untouched.
3. Start the working copy under its dedicated OS owner. Inspect recovery logs for consistency and readiness. Connect only through the isolated endpoint. Check data_directory, server version and pg_is_in_recovery() returning false for this standalone exercise. A matching system identifier is expected for a physical clone and cannot distinguish the two endpoints.
4. Compare the recorded inventory, committed fixture and application results. Measure transfer, verification, startup, replay and validation separately. Record any missing transactions against independent commit evidence. Restore duration alone cannot establish RTO.
5. Stop only the isolated instance after confirming its identity. Retain approved evidence before retiring disposable resources. Do not issue cleanup commands against the source.

## 4. Failure exercises and acceptance

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_043_physical.py
~~~

The offline tests simulate commands and manifests. Explain why a changed source identifier, missing WAL range or verifier error must prevent an integrity receipt. Describe the extra archive evidence needed for recovery after the base backup ends.

Record backup integrity, independent startup, data reconciliation and recovery objectives separately. Require all applicable evidence before claiming a recovery drill passed. This runner performs only backup and integrity checks.

[Return to Chapter 043](../chapters/043-physical-backups-with-pg_basebackup-and-backup-manifests.md) · [Course index](../README.md)
