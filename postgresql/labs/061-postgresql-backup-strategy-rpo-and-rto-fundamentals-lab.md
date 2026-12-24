# Chapter 061 — Backup Strategy, RPO and RTO Fundamentals Lab

**PostgreSQL 18 · Isolated logical restore** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

Use [Chapter 061](../chapters/061-postgresql-backup-strategy-rpo-and-rto-fundamentals.md) to distinguish a logical snapshot from a complete service recovery. The experiment asks which rows remain after restoring a dump taken before a third write.

## 1. Prepare two independent clusters

Use two newly initialized, disposable PostgreSQL 18 clusters with no application traffic, replication, failover routing, external side effects or shared storage. Reserve a fresh empty database on each. This profile intentionally excludes physical clones that share a system identifier. Keep the target isolated from production and disable outbound integrations. Restore only a trusted archive created by the exercise.

| libpq service | Database | Access |
|---|---|---|
| ch061_source | ch061_source | Direct connection to the source primary |
| ch061_target | ch061_target | Direct connection to the separate restore primary |

On each database use the restricted login ch061_owner with CONNECT, database CREATE, access to pg_control_system() and no administrative attributes or elevated memberships. Confirm the ch061 schema is absent and default permissions are private. Do not use a superuser. The two services can use different passwords.

Use Python 3.11+ and PostgreSQL 18 psql, pg_dump and pg_restore on a trusted Linux host. Export PGSERVICEFILE and PGPASSFILE as absolute paths to private files. Use explicit single hosts, ports, database names, users, trusted root CA paths, sslmode=verify-full, gssencmode=disable and connect_timeout=4. Use a private password file with mode 0600. Never embed passwords in commands. Set SOURCE_ID and TARGET_ID from independently verified cluster inventory and PRIVATE_DIR to an existing private, writable directory outside the repository.

The [runner](../scripts/061-restore-drill.py) checks server identity in psql sessions. Dump and restore use separate connections. Keep DNS, service files, credentials and endpoints fixed throughout. The checks cannot prevent an endpoint switch between processes.

## 2. Inspect and test

Run from the repository root. Keep output private. The [read-only inspection](sql/061-backup-inspect.sql) masks archive settings that can contain sensitive values. Missing configuration visibility is an evidence gap. Review stored objects, backup status and archive health with the authorized operator.

~~~bash
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch061_source' -f postgresql/labs/sql/061-backup-inspect.sql
~~~

Run the mocked tests without database connections.

~~~bash
python3 -m unittest discover -s postgresql/tests -p test_061_restore.py
~~~

Run the live exercise only after checking both disposable endpoints. It creates persistent synthetic objects and a private archive. Each subprocess has a 30-second ceiling suitable for this tiny fixture.

~~~bash
python3 postgresql/scripts/061-restore-drill.py --reserved-disposable-lab \
  --source-id "${SOURCE_ID:?required}" --target-id "${TARGET_ID:?required}" \
  --private-dir "${PRIVATE_DIR:?required}"
~~~

## 3. Verify the evidence

1. The runner checks tool versions, distinct system identifiers, database names, role attributes, TLS, primary state and schema availability. A collision stops the trial.
2. It commits two synthetic rows and checks their values. It dumps only the ch061 schema to a custom archive, records a SHA-256 digest and inspects the table of contents.
3. It commits a third row after the dump finishes and verifies all three source rows. It rechecks the target and compares the archive digest before restoring in a single transaction.
4. The target must contain exactly the first two rows with the original unique marker, column types, required nullability and primary key. Finding row 3 or a wrong payload fails the drill. Owner and ACL restoration are excluded by design.

Require a successful exit and verified.json in the printed directory. Preserve probe.dump, toc.txt and the receipt securely. Compare the digest with an independently protected copy for longer-term integrity checks. A local digest cannot authenticate a maliciously replaced archive. The runner records dump, restore and verification intervals in nanoseconds. Divide by 1,000,000,000 for seconds. Unexpected tool diagnostics stop the drill. Review private logs and any partial artifacts before retrying with fresh disposable databases.

## 4. Measure recovery objectives separately

The missing third row illustrates the snapshot boundary. It does not quantify the entire time gap. For an independent timed drill, set an illustrative 15-minute RPO and 120-minute RTO before starting.

| Evidence | Record |
|---|---|
| Recovery point | Incident time, last verified consistent point, inclusive or exclusive target, timeline and timestamp uncertainty |
| Data correctness | Independent acknowledged request journal, restored keys and payloads, missing or ambiguous operations |
| Service recovery | Monotonic start and stop, phase durations, validated reads and writes, routing and sustained service threshold |
| Physical recovery | Retained base and incremental chain, WAL continuity, timeline history, target reached and validated |
| Offsite recovery | Protected copy retrieval, credentials, key availability and measured transfer rate |

Use a disposable physical restore to check records immediately before and after a selected target. Validate ownership, extensions, sequences, permissions and application behavior with representative identities. For a 10:00 UTC incident, a verified 09:52 point and service restored at 11:40 imply eight minutes of exposure and 100 minutes of interruption. Replace illustrative values with observed evidence. Leave physical PITR, service RTO and recovery point gap pending until demonstrated.

## 5. Close the drill

Do not rerun over existing objects. Preserve required evidence under the approved retention policy. Dispose of the dedicated infrastructure only after confirming ownership and dependencies. The runner never drops a database, deletes WAL or removes backup files.

[Return to Chapter 061](../chapters/061-postgresql-backup-strategy-rpo-and-rto-fundamentals.md) · [Course index](../README.md)
