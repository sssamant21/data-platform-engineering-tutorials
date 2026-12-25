# Chapter 040 — Partition Lifecycle, Retention and Recovery Project

**PostgreSQL 18 · DBRE/SRE capstone**

## 1. Define the recovery contract

Operate a monthly event table through provisioning, late writes, retirement and recovery. Use the [partitioning fundamentals](038-table-partitioning-fundamentals-and-operational-tradeoffs.md) and [pruning investigation](039-partition-pruning-indexes-and-query-performance.md) to verify both data and access paths.

The project has two recovery questions. Can you return the detached table to the parent quickly? Can you reconstruct the retired rows from independent evidence if that table is lost? Record separate results and elapsed times for each. Reattaching the original table answers only the first question.

## 2. Choose the retention boundary

Use UTC instants and half-open ranges. For an illustrative approved policy that expires events strictly before February 1, 2026 at 00:00 UTC, January qualifies only if the policy uses event time, the whole partition is eligible and no hold or exception applies. The instant at the cutoff belongs to February. If the cutoff falls inside a partition, keep it intact until an approved strategy handles the mixed retention periods.

Assign the business and data owners responsibility for the cutoff, holds and exceptions. The application owner confirms read paths, retry behavior and late-write handling. DBRE verifies the target, maintenance window, recovery path and stop conditions. Record who can authorize final disposal.

Pre-create April before accepting April events. Detect missing coverage using actual bounds and the latest accepted event time. A late January event arriving while January is attached routes there. During a detach gap, a matching default partition may absorb it, or the insert can fail. Define a replay or quarantine path with duplicate detection. Reconcile late writes before reattachment and before finalizing the archive.

## 3. Capture the preflight evidence

Use the following read-only example against a reviewed target. Replace ch040.events when working outside the exercise. The lab records its own equivalent inventory before rollback.

~~~sql
SELECT p.level, p.parentrelid, p.relid, p.isleaf,
       pg_get_expr(c.relpartbound,c.oid) AS bound,
       CASE WHEN p.isleaf THEN pg_total_relation_size(c.oid) END AS total_bytes
FROM pg_partition_tree('ch040.events'::regclass) p
JOIN pg_class c ON c.oid=p.relid
ORDER BY p.level,p.relid;

SELECT tableoid::regclass AS leaf, count(*) AS rows,
       min(event_time) AS first_event, max(event_time) AS last_event
FROM ch040.events GROUP BY tableoid ORDER BY tableoid;
~~~

The second query reads the hierarchy and omits empty leaves. Compare its output with the first inventory before declaring a partition missing. A detached table disappears from both results. Check that standalone table separately by its recorded OID and qualified name. Budget for its cost or narrow it to the approved interval. With active writes, use a consistent snapshot for comparable counts and reconcile later changes against an agreed ingestion watermark. Confirm the exact partition OID, owner, bounds, indexes, constraints, grants, foreign keys, triggers, publication membership and dependent jobs. The composite primary key in this exercise protects the event ID and time pair. It allows an ID to recur at another time.

Review lock waits, transaction ages, available storage, WAL retention, replica health, backup currency and the impact on consumers. Define stop limits before starting. A detach removes rows from parent queries while the standalone table continues occupying disk.

## 4. Execute and verify the change

| Stage | Action and evidence |
|---|---|
| Provision | Creating a partition directly takes ACCESS EXCLUSIVE on the parent. For a busy hierarchy, consider preparing a standalone table and validating bounds and indexes before attachment. |
| Detach | Ordinary detach takes ACCESS EXCLUSIVE on the parent. Verify that the parent loses exactly the eligible rows and the detached table retains its identity and full contents. |
| Preserve | Control direct writes to the detached table. Capture schema, source identity, UTC bounds, export snapshot, row counts, content checks, storage location, access restrictions and retention metadata. |
| Restore | Import into a clean target, check missing and extra rows, validate representative reads and record elapsed time against the recovery objective. |
| Reattach | Confirm the original definition and bounds, reconcile conflicting rows, attach, refresh parent statistics and check physical routing, index attachment and pruning. |
| Dispose | Keep final deletion separate. Require resolved holds, ownership approval, validated recovery, dependency checks and an explicit disposal record. |

**Concurrent detach.** PostgreSQL 18 uses two transactions and reduced parent locking. It still needs ACCESS EXCLUSIVE on the leaf in its final phase. It cannot run in a transaction block or with a default partition. If interrupted, inspect pg_inherits.inhdetachpending and active operations. FINALIZE completes the pending detach. Restoring membership requires ATTACH.

**Attachment.** Plan for SHARE UPDATE EXCLUSIVE on the parent and ACCESS EXCLUSIVE on the candidate and any default partition. A validated matching CHECK can avoid scanning the candidate. A suitable exclusion check on the default can avoid a scan there. Resolve overlapping rows first. An equivalent index can be attached to the parent index. A missing match can trigger an index build.

## 5. Establish what the archive can recover

The [hands-on lab](../labs/040-partition-lifecycle-retention-and-recovery-project-lab.md) exports a deterministic CSV and compares the restored data against an independent reconstruction. CSV requires a known schema. It carries no index definitions, privileges, triggers or partition attachments.

For a separate logical recovery drill, choose the required scope before using pg_dump. A plain `-t` selection of the partitioned parent omits child data. To include the attached hierarchy, use `--table-and-children=ch040.events` on a committed copy. After detach, select the standalone table separately. A table-only dump can omit dependencies, including the containing schema. In the [isolated restore test](../REVIEW-031-040.md), the target schema had to be provisioned separately. Include the necessary schema, types, extensions and related objects, and account for cluster roles separately. An independent pg_dump connection cannot see a detach that has not committed. Do not run it against the transaction-local lab fixture.

For a trusted custom-format archive, inspect the contents with pg_restore --list, prepare a clean isolated database and restore with error handling such as --exit-on-error. Preserve logs, inspect ownership and privileges, verify constraints and compare application-visible results. A listing or checksum alone cannot establish recoverability. Measure recovery time from retrieval through application verification. Test physical recovery and point-in-time objectives separately.

## 6. Incident decisions

| Observation | Immediate response |
|---|---|
| Future insert fails or default grows | Check UTC bounds and ingestion watermark. Preserve rejected records for controlled replay. |
| Detach waits beyond budget | Pause further changes, identify blockers and confirm whether any detach phase committed. |
| Archive differs from source | Retain the source, isolate the suspect copy and investigate snapshot timing, encoding, column order and late writes. |
| Attachment fails | Preserve the standalone table. Inspect constraints, default rows, bounds, locks and index compatibility. |
| Queries regress after recovery | Compare executed leaves, estimates, local indexes, planning time and buffers against baseline. |

**Acceptance** — Deliver a decision record with retention authority, exact partition identity, dependency review, before/after counts, recovery evidence, unresolved risks and the disposal decision. [PostgreSQL 18.7 results and remaining checks](../REVIEW-031-040.md)

## PostgreSQL 18 references

- [Declarative partitioning](https://www.postgresql.org/docs/18/ddl-partitioning.html)
- [ALTER TABLE](https://www.postgresql.org/docs/18/sql-altertable.html)
- [CREATE TABLE](https://www.postgresql.org/docs/18/sql-createtable.html)
- [Partition tree inspection](https://www.postgresql.org/docs/18/functions-admin.html)
- [EXPLAIN](https://www.postgresql.org/docs/18/sql-explain.html)
- [Client-side copy](https://www.postgresql.org/docs/18/app-psql.html)
- [CSV and header matching](https://www.postgresql.org/docs/18/sql-copy.html)
- [pg_dump](https://www.postgresql.org/docs/18/app-pgdump.html)
- [pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html)

### Additional primary sources

- [PostgreSQL 18 · pg_get_expr](https://www.postgresql.org/docs/18/functions-info.html)
- [PostgreSQL 18 · pg_inherits](https://www.postgresql.org/docs/18/catalog-pg-inherits.html)

[Previous · 039](039-partition-pruning-indexes-and-query-performance.md) · [Course index](../README.md) · [Lab 040](../labs/040-partition-lifecycle-retention-and-recovery-project-lab.md) · [Next · 041 — PostgreSQL Backup Architecture and Recovery Objectives](041-postgresql-backup-architecture-and-recovery-objectives.md)
