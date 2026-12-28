# Chapter 062 — PostgreSQL Logical Backups with pg_dump, pg_restore and pg_dumpall

**Track:** PostgreSQL DBRE/SRE · **Baseline:** PostgreSQL 18 · **Status:** [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

## 1. Mission and scope

Design, execute, inspect and validate logical backups with `pg_dump`, `pg_restore` and `pg_dumpall`. Recover databases, schemas and tables without confusing logical exports with physical backups or point-in-time recovery. Follows [Chapter 061 — Backup Strategy, RPO and RTO](061-postgresql-backup-strategy-rpo-and-rto-fundamentals.md).

A pg_dump export represents a consistent snapshot of the selected database data. It cannot replay WAL to a later instant. pg_dumpall invokes pg_dump for individual databases, so their snapshots can differ. If an operation spans databases, quiesce writes or reconcile across those snapshots. Sequence changes can also advance independently of transaction rollback.

## 2. Tool comparison

| Tool | Scope | Output | Restore |
|---|---|---|---|
| `pg_dump` | One database, optional object filters | Plain, custom, directory, tar | `psql` for plain; `pg_restore` for archives |
| `pg_restore` | Restore or inspect archive | Database objects and data | Supports selective and parallel restore |
| `pg_dumpall` | All databases or cluster globals | Plain SQL | `psql` |
| `pg_basebackup` | Physical cluster files | Physical backup | Physical recovery procedure, not `pg_restore` |

Use PostgreSQL 18 tools throughout this PostgreSQL 18 lab. pg_dump refuses newer server majors and has a finite range of supported older versions. Test the exact source, dump client, restore client and target combination. Loading into an older server can fail. Inventory extension packages, collation providers, roles, tablespaces and database settings separately.

## 3. Archive formats

| Format | Flag | Advantages | Limitations |
|---|---|---|---|
| Plain SQL | `-Fp` (default) | Readable, `psql` restore | No `pg_restore` selective/parallel features |
| Custom | `-Fc` | Compressed archive, flexible selective restore | `pg_restore` required |
| Directory | `-Fd` | Parallel dump (`-j`), flexible restore | Directory of multiple files; protect whole set |
| Tar | `-Ft` | Single archive, portable | No parallel restore; less flexible than custom/directory |

**Parallelism:** `pg_dump -j` is supported with directory format; `pg_restore -j` supports custom and directory archives. A directory dump with four workers opens five source connections. Reserve slots and I/O capacity accordingly. Parallel restore needs a regular archive file or directory and cannot run in a single transaction. A partial failure can leave committed objects. Discard the disposable target after preserving evidence and start again with a fresh database.

## 4. Choosing a backup format

The following PowerShell examples illustrate a separate application export. For the synthetic drill use the runner in Section 10. Configure protected libpq services with verified TLS, private password files and fixed endpoints. Use a new empty private directory for each run. Review stderr even when the exit code is zero.

~~~powershell
$ErrorActionPreference = 'Stop'
function Invoke-Ch062Tool {
    param([string]$Tool, [string[]]$Arguments)
    & $Tool @Arguments
    if ($LASTEXITCODE -ne 0) { throw "$Tool failed with exit code $LASTEXITCODE" }
}
if (-not $env:PRIVATE_DIR) { throw 'Set PRIVATE_DIR to a protected existing directory' }
$run = Join-Path $env:PRIVATE_DIR ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run | Out-Null
$archive = Join-Path $run 'appdb.dump'
$directory = Join-Path $run 'appdb.dir'
$plain = Join-Path $run 'appdb.sql'
$source = 'service=appdb_backup'
Invoke-Ch062Tool 'pg_dump' @('-w','-d',$source,'-Fc','-f',$archive)
Invoke-Ch062Tool 'pg_dump' @('-w','-d',$source,'-Fd','-j','4','-f',$directory)
Invoke-Ch062Tool 'pg_dump' @('-w','-d',$source,'-Fp','-f',$plain)
~~~

These are independent backups with separate snapshot times. Select the format needed. Directory format creates its own output directory. Avoid concurrent schema changes during export. Each parallel worker needs access to the same objects.

By default pg_dump sets row_security to off. That setting causes an error if a policy would filter the dump and the role cannot bypass RLS. It does not grant access. Using --enable-row-security can intentionally export only visible rows. Label such a copy as partial and test restore privileges and policies separately.

Check the extraction endpoint. A dump from a standby always omits data from unlogged tables and sequences. Their definitions can still appear in the archive. Compare expected data separately and arrange a primary-side export if the application needs those contents.

## 5. Inspect before restoring

~~~powershell
Invoke-Ch062Tool 'pg_restore' @('--list',$archive)
Invoke-Ch062Tool 'pg_restore' @('--schema-only','--file',(Join-Path $run 'schema.sql'),$archive)
Get-FileHash -LiteralPath $archive -Algorithm SHA256
~~~

A readable table of contents (TOC) confirms the index can be read. Check extensions, schema objects, table data, sequence values, constraints, owners and ACL entries. A schema preview omits data. A complete SQL review can use pg_restore with --file and no database connection. Treat every dump as executable input. Partial restores can still execute code selected by the source administrator. Never restore an untrusted archive into a privileged or network-connected environment.

## 6. Restore patterns

Prepare separate empty databases from template0 for each destination service. Confirm their identities and provision reviewed roles, extension packages and tablespace paths first. Use the PowerShell helper and variables from Section 4.

~~~powershell
Invoke-Ch062Tool 'pg_restore' @('-w','-d','service=restore_custom','--exit-on-error','--single-transaction',$archive)
Invoke-Ch062Tool 'pg_restore' @('-w','-d','service=restore_parallel','--exit-on-error','-j','4',$directory)
Invoke-Ch062Tool 'psql' @('-X','-w','-v','ON_ERROR_STOP=1','-d','service=restore_plain','-f',$plain)
~~~

The first restore is atomic for compatible commands. A single transaction can consume substantial lock resources. The other examples can leave partial state. Avoid --clean on existing databases. With --create, pg_restore uses the initial database for setup and restores into the name recorded in the archive. Confirm the actual destination before connecting.

### Selective recovery

pg_dump accepts schema-qualified table patterns. pg_restore expects an unqualified table name and a separate schema filter. Generate a review file first.

~~~powershell
Invoke-Ch062Tool 'pg_restore' @('--schema=public','--table=orders','--file',(Join-Path $run 'orders-review.sql'),$archive)
~~~

Inspect the file and TOC for matching objects. The table filter can omit indexes, constraints, sequence state and other dependencies. A list edited for --use-list also requires dependency review. For an accidental deletion, restore the full database in isolation, validate related data and reconcile the selected rows through a reviewed application change.

## 7. Roles, ownership and security

Use a separately authorized globals service. pg_dumpall ignores a database name in the connection string when choosing its initial database. Specify it with -l.

~~~powershell
Invoke-Ch062Tool 'pg_dumpall' @('-w','-d','service=globals_inventory','-l','postgres','--globals-only','--no-role-passwords','-f',(Join-Path $run 'globals.sql'))
~~~

Review and provision required roles, memberships and tablespaces before restoring dependent objects. Never replay the entire globals file blindly. Existing bootstrap roles can collide and tablespace locations may need remapping. With --no-role-passwords, newly restored roles have no password. Plan credential provisioning through an authorized secret workflow and test real logins. Protect the file even without password verifiers.

- `pg_restore --no-owner --no-acl` can simplify isolated migration tests but intentionally changes ownership/grant semantics; it is **not** a production-equivalent restore.
- Dumps can contain sensitive data. Encrypt in transit and at rest, limit retention, protect keys and audit access.
- A dump may contain SQL or extension definitions. Treat restores from untrusted sources as executable code; restore into an isolated environment first.
- Large objects, extensions, partitioned tables, foreign servers, publications and subscriptions need explicit inventory and validation. Not every external dependency is included in a database dump.

## 8. Integrity and recovery acceptance

Validate more than file existence:

1. Backup process exit status and archive TOC readability.
2. Artifact size, timestamp, checksum, secure storage and retention.
3. Isolated restore without unreviewed errors.
4. Database schemas, tables, row counts, key business queries and constraints.
5. Extensions, roles, ownership, grants, sequences, functions and application connectivity.
6. Verify the recovered snapshot against acknowledged writes and time the entire service recovery through validation and cutover.
7. Offsite copy and restore credentials independently recoverable.

For directory archives compare a complete manifest of relative paths and file digests. Store the trusted manifest separately. A checksum only verifies that the artifact matches a recorded digest; it does not prove logical correctness or completeness.

## 9. Operational pitfalls and troubleshooting

| Symptom | Cause | Response |
|---|---|---|
| `permission denied for table` | Backup role lacks read rights | Review privileges; avoid blind SUPERUSER grants |
| `role does not exist` | Globals not restored | Restore reviewed globals or map ownership |
| `extension is not available` | Target lacks extension package | Install compatible extension before restore |
| `relation already exists` | Target not empty | Restore into new isolated database |
| `could not open input file` | Wrong format/path | Check `pg_restore -l` and artifact integrity |
| Slow parallel restore | CPU, I/O, locks or indexes | Tune worker count and target capacity |
| Missing data after filtered restore | Dependency/selection mismatch | Restore full archive in isolation and reconcile |
| Different collation behavior | OS/ICU version mismatch | Validate collations and reindex requirements |

## 10. Lab

The [Chapter 062 lab](../labs/062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall-lab.md) populates a dedicated source schema, creates custom and directory backups, inspects archives, restores into two independent empty target databases and verifies schema, row counts, constraints and sequence state. The [SQL fixture](../labs/sql/062-fixture.sql) and [verification SQL](../labs/sql/062-verify.sql) are scoped to lab databases.

**Acceptance:** valid archive, error-free isolated restore, matching expected data, validated ownership/grants and measured restore duration.

## References

- [Sequence functions](https://www.postgresql.org/docs/18/functions-sequence.html)
- [Privilege checks](https://www.postgresql.org/docs/18/functions-info.html)
- [psql](https://www.postgresql.org/docs/18/app-psql.html)
- [PostgreSQL SQL dump](https://www.postgresql.org/docs/18/backup-dump.html)
- [pg_dump](https://www.postgresql.org/docs/18/app-pgdump.html)
- [pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html)
- [pg_dumpall](https://www.postgresql.org/docs/18/app-pg-dumpall.html)

### Additional primary sources

- [PostgreSQL 18 · pg_basebackup](https://www.postgresql.org/docs/18/app-pgbasebackup.html)

[Previous · 061](061-postgresql-backup-strategy-rpo-and-rto-fundamentals.md) · [Course index](../README.md) · [Lab 062](../labs/062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall-lab.md) · [Next · 063 — PostgreSQL Physical Backups with pg_basebackup and Backup Verification](063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification.md)
