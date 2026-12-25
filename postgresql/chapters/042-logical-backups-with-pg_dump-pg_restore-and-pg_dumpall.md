# Chapter 042 — Logical Backups with pg_dump, pg_restore and pg_dumpall

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-041-050.md)

## 1. Objectives

Perform and validate logical backups using `pg_dump`, `pg_restore` and `pg_dumpall`; choose the correct format, scope and parallelism; preserve roles and permissions; restore selected objects safely; and diagnose incomplete restores. This chapter follows [Chapter 041 — Backup Architecture and Recovery Objectives](041-postgresql-backup-architecture-and-recovery-objectives.md).

## 2. Choose a backup format

| Format | Example | Strength | Limitation |
|---|---|---|---|
| Plain SQL | `pg_dump -Fp` | Readable, restore via psql | No pg_restore object selection or parallel restore |
| Custom | `pg_dump -Fc` | Compressed archive, selective and parallel restore | Dump creation itself is single-process |
| Directory | `pg_dump -Fd -j 4` | Parallel dump and restore | Directory contains multiple files; protect all |
| Tar | `pg_dump -Ft` | Portable archive | No parallel restore; restrictions on reordering |

Use `pg_dump` for one database and `pg_dumpall` for a cluster-wide logical export, including roles and tablespaces. `pg_dumpall --globals-only` exports global objects such as roles and tablespaces. A `pg_dump` archive alone does not preserve all cluster-level dependencies.

Each pg_dump reads a consistent snapshot of one database. Concurrent writes can continue, while exclusive DDL can conflict with dump locks. pg_dumpall invokes separate dumps, so a transfer recorded in two databases can appear on only one side after restoration. Coordinate writers if cross-database consistency matters. Sequence state can also move outside the snapshot. For point-in-time recovery, use a physical backup with continuous WAL archiving.

## 3. Preflight and security

Verify the source PostgreSQL major version, dump client version, database size, disk space, object ownership, extensions, collations, privileges and restore target compatibility. `pg_dump` cannot dump from a server newer than its own major version; restoring into an older major version is not guaranteed to work. Prefer matching or newer target tooling and test extensions and collation differences.

```bash
pg_dump --version
pg_dumpall --version
pg_restore --version
psql --version
psql -X -d postgres -c "SELECT version();"
psql -X -d postgres -c "SELECT datname, pg_size_pretty(pg_database_size(oid)) FROM pg_database WHERE datallowconn;"
```

Use protected credentials (`.pgpass`, secret manager, or interactive prompt) rather than plaintext passwords on command lines. Encrypt backup storage and restrict file access. Protect dumps as production data.

## 4. Backup examples

These are Bash templates for a trusted, isolated environment. Confirm source connection settings before starting and use a new private directory on protected storage. Substitute the actual database and object names. A directory dump creates its own output directory. Four parallel dump workers require five source connections including the leader. Check the remaining connection budget first.

```bash
set -euo pipefail
umask 077
work=$(mktemp -d ./logical.XXXXXXXX)
cd "$work"

# Custom-format full database
pg_dump -Fc -d appdb -f appdb.dump

# Directory format with four parallel dump jobs
pg_dump -Fd -j 4 -d appdb -f appdb_dir

# Plain SQL, suitable for psql restore
pg_dump -Fp --no-owner --no-privileges -d appdb -f appdb.sql

# One schema or table (external dependencies may be omitted)
pg_dump -Fc -n reporting -d appdb -f reporting.dump
pg_dump -Fc -t reporting.events -d appdb -f events.dump

# Cluster-global definitions (review secrets/roles in resulting SQL)
pg_dumpall --globals-only --no-role-passwords -f globals.sql
```

A selective `-t` dump does not automatically include everything needed by the selected table (e.g. external dependencies). A `-n` dump may omit objects outside the selected schema. Plan restore ordering.

## 5. Restore safely

Treat a restore as code execution. Use trusted inputs and a separately verified, isolated destination. Review SQL with pg_restore --file in a protected directory before execution when source trust is uncertain. An archive listing alone cannot establish safety or data completeness.

For plain SQL, specify --no-owner at dump time. The plain example also omits grants at dump time. Regenerate the script without either omission if the restore must reproduce ownership and privileges. Archive formats ignore that dump option. Apply it with pg_restore instead. The examples below assign ownership to the restoring role and omit original grants. For a faithful recovery, prepare the original roles, omit both suppression flags and verify effective access as application users.

Choose one path in a fresh Bash shell with access to the artifacts. Set PGHOST, PGPORT and PGUSER explicitly for the isolated destination and check the identity against its inventory. Use a protected password file. Stop on any mismatch.

```bash
set -euo pipefail
: "${PGHOST:?set target host}" "${PGPORT:?set target port}" "${PGUSER:?set target role}"
psql -X -v ON_ERROR_STOP=1 -d postgres -c "SELECT current_user, inet_server_addr(), inet_server_port(), version();"
```

After verifying the destination, run just one of these alternatives. Each uses template0 to avoid copying local additions from template1.

```bash
# Serial archive restore with one transaction
createdb -T template0 appdb_serial &&
  pg_restore --single-transaction --exit-on-error --no-owner --no-privileges -d appdb_serial appdb.dump
```

```bash
# Parallel restore from a regular custom archive file
createdb -T template0 appdb_parallel &&
  pg_restore --exit-on-error -j 4 --no-owner --no-privileges -d appdb_parallel appdb.dump
```

```bash
# Plain SQL generated with the ownership and grant options above
createdb -T template0 appdb_plain &&
  psql -X -v ON_ERROR_STOP=1 -d appdb_plain -f appdb.sql
```

Parallel restore needs custom or directory format and cannot use --single-transaction. Monitor connections, I/O and WAL. With parallel or ordinary script execution, earlier changes can remain after an error. Diagnose and retry on a new target.

### Selective recovery

```bash
pg_restore --list appdb.dump
pg_restore --schema=reporting --table=events --file=- appdb.dump
```

The second command previews selected SQL on standard output. Use a private terminal because rows can be visible. pg_dump -t includes subsidiary objects such as indexes, while pg_restore -t can omit them. Neither resolves every external dependency. Inspect the inventory for types, sequences, constraints, indexes, grants and extensions. For complicated dependencies, restore the whole archive into isolation and reconcile the required rows there. Avoid --clean on a populated destination.

## 6. Globals and role restoration

Review globals.sql privately. The password omission option leaves newly created roles without a password. Arrange separate credential provisioning and test authentication. Role privileges, memberships, settings and tablespace paths remain sensitive. Resolve conflicts with bootstrap roles and remap storage before applying any reviewed global definitions to a separate cluster. Prepare required roles and tablespaces before restoring dependent objects. Never replay globals on the source as a test.

## 7. Verification checklist

1. Check exit codes and logs; `pg_restore --exit-on-error` prevents silent continuation after SQL errors.
2. Confirm restored schemas, tables, views, functions, sequences, indexes, constraints and extensions.
3. Compare row counts, aggregate checksums and application invariants. Counts alone are insufficient for complex data.
4. Check sequence state, foreign keys, privileges and object ownership. Inspect last_value, is_called, increment and cache settings in isolation. Calling nextval consumes a value even if the transaction rolls back. A cached last_value can be ahead of the last value handed out.
5. Run `ANALYZE` on restored tables where appropriate. The examples omit optimizer statistics by default. PostgreSQL 18 pg_dump supports `--statistics`, but this does not export all planner statistics, including collected extended statistics. Cumulative activity counters are separate.
6. Execute representative application queries and compare expected results.
7. Record phase timings, throughput and resource use. Measure recovery objectives separately using the commit and service evidence from Chapter 041.

## 8. Troubleshooting

| Symptom | Likely cause | Response |
|---|---|---|
| pg_dump refuses newer server | Client/server version mismatch | Use compatible newer pg_dump |
| Restore role does not exist | Missing globals or owner mapping | Review roles or use approved no-owner restore |
| Extension missing | Target prerequisites absent | Install compatible extension before restore |
| Duplicate object errors | Target not empty | Restore into new isolated database |
| Disk/WAL saturation | Large restore or excessive parallelism | Throttle jobs, add headroom, monitor replicas |
| Missing dependencies in selective dump | Scope excludes referenced objects | Expand export/restore scope |
| Counts match but app fails | Grants, sequences, functions, collations | Run deeper validation and application smoke tests |

## 9. Hands-on lab

[Chapter 042 lab](../labs/042-logical-backups-with-pg_dump-pg_restore-and-pg_dumpall-lab.md) creates two disposable databases on one lab primary, restores a custom archive, checks rows, indexes and identity state, and saves globals for manual review.

**Acceptance:** format selection explained, separate database restore validated, ownership/role considerations documented, restore duration measured, and no source overwrite.

## Official references

- [pg_dump](https://www.postgresql.org/docs/18/app-pgdump.html)
- [pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html)
- [pg_dumpall](https://www.postgresql.org/docs/18/app-pg-dumpall.html)
- [SQL dump and restoration](https://www.postgresql.org/docs/18/backup-dump.html)
- [Sequence functions](https://www.postgresql.org/docs/18/functions-sequence.html)
- [createdb](https://www.postgresql.org/docs/18/app-createdb.html)

### Additional primary sources

- [PostgreSQL 18 · pg_database_size, pg_size_pretty](https://www.postgresql.org/docs/18/functions-admin.html)
- [PostgreSQL 18 · pg_database](https://www.postgresql.org/docs/18/catalog-pg-database.html)
- [PostgreSQL 18 · `current_user`, `inet_server_addr`, `inet_server_port`](https://www.postgresql.org/docs/18/functions-info.html#FUNCTIONS-INFO-SESSION-TABLE)
- [PostgreSQL 18 · `pg_basebackup`](https://www.postgresql.org/docs/18/app-pgbasebackup.html)

[Previous · 041](041-postgresql-backup-architecture-and-recovery-objectives.md) · [Course index](../README.md) · [Lab 042](../labs/042-logical-backups-with-pg_dump-pg_restore-and-pg_dumpall-lab.md) · [Next · 043 — Physical Backups with pg_basebackup and Backup Manifests](043-physical-backups-with-pg_basebackup-and-backup-manifests.md)
