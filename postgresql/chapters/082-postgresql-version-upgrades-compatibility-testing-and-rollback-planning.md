# Chapter 082 — PostgreSQL Version Upgrades, Compatibility Testing and Rollback Planning

**Track:** PostgreSQL DBRE/SRE | **Baseline:** PostgreSQL 18 target | **Status:** [Partial test results](../REVIEW-081-090.md) · Acceptance pending

## 1. Objectives

Plan and validate minor and major PostgreSQL upgrades without assuming that a successful server startup means the application is ready. Integrate [Chapter 081 — Extensions and Compatibility](081-postgresql-extensions-compatibility-and-operational-lifecycle.md), backups, replication, query performance, application testing and operational rollback.

By the end, you should be able to select an upgrade approach, build a compatibility inventory, rehearse `pg_upgrade --check`, set cutover gates, and explain exactly when rollback is still safe.

## 2. Upgrade types

| Type | Mechanism | Main concern |
|---|---|---|
| Minor release, same major | Replace binaries/packages; restart or provider-managed maintenance | Extension/OS packaging, restart and replication compatibility |
| Major version, in-place cluster migration | `pg_upgrade` with old and new binaries | Catalog/data compatibility, extension binaries, downtime, rollback boundary |
| Major version, logical migration | Logical replication, dump/restore or managed migration | Schema/DDL coordination, sequences, replication lag and cutover consistency |
| New cluster restore | `pg_dump`/`pg_restore` to supported target | Restore time, schema compatibility, object ownership and extension availability |

PostgreSQL minor releases within one major version use compatible data directories, but still require controlled package and process management. Major releases are **not** in-place binary swaps of an existing data directory.

## 3. Preflight inventory

Collect the following evidence in the isolated rehearsal.

- Exact source/target PostgreSQL major and minor versions, OS, architecture, package repositories and provider restrictions.
- All databases, roles, privileges, tablespaces, collation providers/versions, locales and encoding.
- Extensions and native libraries on every server; `shared_preload_libraries`, background workers and version support.
- Replication topology, physical slots, logical publications/subscriptions, replication origins, WAL archive, backups and PITR.
- Application drivers, ORMs, SQL syntax, prepared statements, stored procedures, authentication/TLS and poolers.
- Database size, index size, transaction throughput, WAL generation, free disk space, CPU/IO headroom and maintenance-window constraints.
- Measured RPO/RTO, application error budget and business change freeze.

Run [082 preflight SQL](../labs/sql/082-upgrade-preflight.sql) in each relevant database. SQL alone cannot verify OS package compatibility, cloud provider support, or extension binary availability.

## 4. Choosing the method

### pg_upgrade

Run the target version of pg_upgrade with both binary installations and distinct data directories. A compatibility check can inspect a running source with appropriate ports. The actual migration requires clean shutdown. Check the server executables in both binary directories and the target pg_upgrade itself. A PG_VERSION file identifies the data directory and says nothing about which binary will be invoked. The [lab](../labs/082-postgresql-version-upgrades-compatibility-testing-and-rollback-planning-lab.md) uses a stopped PostgreSQL 17 copy and a freshly initialized PostgreSQL 18 target. Repeat the check with the exact transfer option intended for migration.

### PostgreSQL 18 preparation

- Compare data_checksums on both clusters. PostgreSQL 18 initdb enables them by default. If the restored source has checksums off, initialize the **empty** target with --no-data-checksums for this rehearsal. Plan any checksum conversion separately. Never run initdb on the source.
- Match compatible encoding, locale provider, locale and build settings. Review release notes for every intervening major and applicable minor release. Reconcile configuration changes explicitly.
- Install target-major libraries, control files and external dependencies on all relevant nodes. Leave extension SQL definitions to pg_upgrade. Follow the generated action list before accessing affected objects.
- Inspect physical standbys, logical replication and external CDC separately. Physical slots need a recreation plan. For logical topology migration through pg_upgrade, old participants must be at least version 17. Older publisher slots are silently ignored. Review the [logical upgrade prerequisites](https://www.postgresql.org/docs/18/logical-replication-upgrade.html) including drained changes, usable slots, target capacity, plugins and subscription state. Record the ordered pause and resume procedure before any change.

### Logical migration

Useful for controlled cutover and potentially reduced downtime. Initial data load plus change replication can bridge versions when supported. However, built-in logical replication does not automatically reproduce every database object or DDL change; sequence state, roles, large objects, extensions and replication configuration require explicit planning. Replication compatibility and limitations vary by source and target versions. Freeze or coordinate DDL and perform a final consistent write cutover.

### Dump and restore

Useful for smaller databases, reorganization or version leaps where direct physical migration is unsuitable. Test roles/global objects, extensions, ownership, collations, restore ordering and elapsed time.

## 5. Compatibility testing matrix

| Domain | Minimum acceptance |
|---|---|
| SQL and application | Representative CRUD, transactions, stored procedures and batch jobs pass |
| Driver/pooler | Connection, authentication, TLS and failover behavior verified |
| Extensions | Compatible binaries/control files and supported upgrade path |
| Query plans | Baseline vs target latency, plans, index usage and statistics |
| Collations | Version differences reviewed; affected indexes reindexed where required |
| Replication | Expected replicas/subscribers recreated or reattached safely |
| Backup/DR | Fresh backup, archive continuity and isolated restore |
| Security | Roles, HBA/TLS, RLS, audit and secrets verified |
| Observability | Metrics, exporter queries, logs, alerts and dashboards functional |
| Capacity | CPU, memory, disk, WAL and temporary space within approved limits |

Compare recorded and actual collation versions for databases and named collations. Identify affected dependencies and rebuild them under the intended provider before refreshing version metadata. REFRESH VERSION updates the record without verifying the rebuild. Check ordering and uniqueness on representative text.

PostgreSQL 18 pg_upgrade normally transfers most optimizer statistics. Follow its generated instructions for missing and cumulative statistics. The usual sequence is `vacuumdb --all --analyze-in-stages --missing-stats-only` followed by `vacuumdb --all --analyze-only` against the verified target. Budget for this load and compare plans again after collection.

## 6. Production-grade rehearsal

1. Take a verified source backup and restore a representative copy in an isolated environment.
2. Install exact target packages and extension binaries.
3. Run compatibility and `pg_upgrade --check` or logical-migration preflight.
4. Measure the full procedure including shutdown, migration, `ANALYZE`, reindex work, extension update, pooler restart, application checks and replication recovery.
5. Compare query plans and performance under representative load.
6. Verify application write/read consistency, audit controls and backup restore.
7. Capture rollback timing, required approvals and point-of-no-return conditions.
8. Repeat until the measured end-to-end outage fits the approved maintenance window.

## 7. Cutover runbook

**Before:** obtain change approval, verify backups and restore credentials, stop risky schema changes, freeze relevant deployments, record current version/LSNs and alert baselines.

**During:** drain application writes, stop background jobs, reconcile active transactions, execute the chosen migration, start target, validate logs/extensions, update connection routing and reopen traffic only after smoke tests.

**After:** monitor error rates, latency, locks, autovacuum, WAL/archive, replication, backups, connections and application consistency. Update version inventory, documentation and incident playbooks.

## 8. Rollback and forward-recovery decision

| Stage | Rollback feasibility | Required decision |
|---|---|---|
| Before write freeze | Straightforward abort | Cancel change and leave source authoritative |
| Copy, clone or copy-file-range before target business writes | Old data remains independent | Isolate target and verify source consistency and sole write authority first |
| Link before post-upgrade target startup | Once linking starts the old control file can have a .old suffix | Use the documented recovery procedure only after confirming the new cluster never started after linking |
| Link after post-upgrade target startup | Shared files make the old directory unsafe even before client traffic | Restore the independent backup or recover forward |
| Swap after the destructive transfer boundary | Original files may already have moved | Treat the old cluster as unsafe once pg_upgrade reports that boundary. Restore from backup if uncertain |
| Any method after target business writes | Old source lacks those changes | Freeze writes and reconcile through a tested return path or recover forward |
| After logical cutover | Requires supported reverse replication or migration | Validate schema/sequence/DDL and transaction consistency |
| Corruption, missing extension or failed DR | Recovery procedure, not simple rollback | Restore verified backup and WAL; meet RPO/RTO |

**Never promise zero-data-loss rollback after the target has accepted writes unless a tested reverse data path proves it.** Preserve an immutable evidence timeline of last source commit, first target commit and routing changes.

### Worked cutover decision

A 45-minute window reserves 12 minutes for a tested abort and 5 minutes for validation. The latest decision for that abort is minute 28, provided the method still permits it. If transfer takes another 20 minutes at minute 25, reassess immediately. A link-mode target already started at minute 20 has lost the simple restart option regardless of the clock. Keep traffic gated while authority or write history is uncertain.

## 9. Failure modes

- On Unix, verify that the account running `pg_upgrade` can create Unix-domain sockets in a private, short directory. Use `--socketdir` for a different permitted path. A successful TCP login cannot establish this prerequisite. If the host prohibits socket creation, repeat the rehearsal on a suitable host and leave the physical upgrade gate open.
- `pg_upgrade --check` failure: missing libraries, unsupported extension, locale or configuration differences.
- Startup failure: configuration parameters removed or changed; library ABI mismatch.
- Query regression: planner/statistics differences, collation or index behavior; compare `EXPLAIN (ANALYZE, BUFFERS)` safely on a clone.
- Logical replication lag: initial load, slot WAL retention or subscriber apply errors.
- Incomplete application cutover: stale pool connections or dual writers.
- Backup failures: missing target-compatible extension packages or archive configuration.
- Security drift: restored roles, default grants, HBA and RLS differ from approved state.

## 10. Acceptance

Use [Chapter 082 lab](../labs/082-postgresql-version-upgrades-compatibility-testing-and-rollback-planning-lab.md), [preflight SQL](../labs/sql/082-upgrade-preflight.sql), [upgrade decision matrix](../labs/acceptance/082-upgrade-decision-matrix.csv) and [acceptance scorecard](../labs/acceptance/082-upgrade-acceptance-scorecard.csv).

A PASS requires version and extension compatibility, clean preflight, tested application workload, restored backups, replication and monitoring, approved outage measurement, and an explicit rollback/forward-recovery boundary. Full lab acceptance remains pending.

## References

- <https://www.postgresql.org/docs/17/catalog-pg-database.html>

- <https://www.postgresql.org/docs/18/upgrading.html>
- <https://www.postgresql.org/docs/18/pgupgrade.html>
- <https://www.postgresql.org/docs/18/logical-replication.html>
- <https://www.postgresql.org/docs/18/release.html>
- <https://www.postgresql.org/docs/18/sql-alterextension.html>

- <https://www.postgresql.org/docs/18/app-initdb.html>
- <https://www.postgresql.org/docs/18/logical-replication-restrictions.html>
- <https://www.postgresql.org/docs/18/sql-altercollation.html>
- <https://www.postgresql.org/docs/18/release-18.html>
- <https://www.postgresql.org/docs/18/app-pgdump.html>
- <https://www.postgresql.org/docs/18/catalog-pg-database.html>
- [PostgreSQL 18 · `shared_preload_libraries`](https://www.postgresql.org/docs/18/runtime-config-client.html#RUNTIME-CONFIG-CLIENT-PRELOAD)
- [PostgreSQL 18 · `PG_VERSION`](https://www.postgresql.org/docs/18/storage-file-layout.html#PGDATA-CONTENTS-TABLE)

[Previous · 081](081-postgresql-extensions-compatibility-and-operational-lifecycle.md) · [Course index](../README.md) · [Lab 082](../labs/082-postgresql-version-upgrades-compatibility-testing-and-rollback-planning-lab.md) · [Next · 083 — PostgreSQL Configuration Management, Infrastructure as Code and Drift Detection](083-postgresql-configuration-management-infrastructure-as-code-and-drift-detection.md)
