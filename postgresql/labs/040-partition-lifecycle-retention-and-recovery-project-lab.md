# Chapter 040 — Partition lifecycle, retention and recovery lab

**Scope** — A transaction-local lifecycle exercise in ops_lab followed by a separate, operator-initiated CSV restore in the postgres database of the same disposable Chapter 004 primary. The restore uses a temporary table. Neither phase deletes retained production data or tests loss of the entire cluster.

## 1. Run the lifecycle exercise

Use the non-root Chapter 004 lab owner on Linux, PostgreSQL and psql 18, Python 3.11 or later and PG_LAB_ROOT. Reserve the instance for this exercise. Both phases require the same running primary and lab_admin credentials for the two local databases. Never run against a shared or production instance.

~~~bash
python3 postgresql/scripts/040-retention-lab.py run
~~~

From the repository root, the command verifies the authenticated primary, server start, database, role, local endpoint and absent ch040 schema. Save the printed tag and private evidence directory. The [setup](sql/040-setup.sql), [investigation](sql/040-investigate.sql), [catalog samples](sql/040-sample.sql) and [rollback](sql/040-cleanup.sql) use a single connection.

The source starts with 12,000 events at ten-minute intervals from January 1, 2026 UTC. It provisions April, accepts event 12001 on April 2 and routes late event 12002 to January 15. The original January table is detached, exported through psql and reattached. The final rollback removes the synthetic database objects. Client-side files survive rollback.

| Evidence | Before detach | Detached | Reattached |
|---|---:|---:|---:|
| January directly | 4,465 | 4,465 | 4,465 |
| January through parent | 4,465 | 0 | 4,465 |
| February | 4,032 | 4,032 | 4,032 |
| March | 3,504 | 3,504 | 3,504 |
| April | 1 | 1 | 1 |
| Parent total | 12,002 | 7,537 | 12,002 |

Inspect run.stdout, run.stderr and run.verified.json. Check the three routing snapshots, table OIDs, monthly bounds and both index hierarchies. The February plan should execute only February, the unbounded control all four leaves, and the recovered January plan only January. The runner checks row contents against the generator and validates january.csv, including the late event. The receipt records byte length and SHA-256. Do not edit the files or treat a partial export as accepted.

## 2. Restore the exported rows

After reviewing the first receipt, enter the printed tag. Use the same disposable primary without restarting it. The runner deliberately refuses a stale source receipt.

~~~bash
read -r -p "Reviewed Chapter 040 tag: " reviewed_tag
python3 postgresql/scripts/040-retention-lab.py restore --tag "$reviewed_tag"
~~~

The [restore script](sql/040-restore.sql) runs in a new connection to the local postgres database. The runner rechecks the archive against its receipt. The import checks the header, data types, January range and fixture-specific unique event IDs. This temporary uniqueness check is stricter than the original composite key because the generator uses distinct IDs.

The restore reconstructs expected rows independently, compares both directions with EXCEPT ALL, exports the result in event ID order and rolls back. Require 4,465 restored rows, zero differences, a byte-identical roundtrip.csv and restore.verified.json. A successful run.verified.json alone leaves restoration pending.

## 3. Submit the decision record

Record the exact retention cutoff, late-write policy, original and recovered bounds, lock budget, source and target, count reconciliation, digest, elapsed restore time and remaining risks. Explain why an archive with the right count but a changed payload fails. Record owner approval and hold status as simulated decisions. Do not authorize disposal based on this exercise.

The two databases share infrastructure. This drill covers a deterministic data-only extract. Full schema and dependency recovery, off-host durability, point-in-time recovery, production concurrency and recovery-time objectives require independent validation.

**On failure** — Preserve the private logs and any CSV files. Confirm the original session ended and inspect unexpected database objects. Do not reuse a partial archive, overwrite an attempted restore or issue cascading drops. Start a fresh run after resolving the cause. Handle the evidence under the disposable lab's retention policy.

[Return to Chapter 040](../chapters/040-partition-lifecycle-retention-and-recovery-project.md)

**Runtime status** — Live source execution and restore remain pending.

[Return to Chapter 040](../chapters/040-partition-lifecycle-retention-and-recovery-project.md) · [Course index](../README.md)
