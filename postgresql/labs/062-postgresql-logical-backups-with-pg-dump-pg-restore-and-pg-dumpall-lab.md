# Chapter 062 — Logical Backups with pg_dump, pg_restore and pg_dumpall Lab

**PostgreSQL 18 · PowerShell and Python 3.11+** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

Restore one known schema from two archive formats. Require the same data and security behavior on both targets. The [chapter](../chapters/062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall.md) covers full-database, plain SQL and selective recovery separately.

## 1. Prepare isolated services

Use two independently initialized disposable PostgreSQL 18 clusters. Reserve fresh empty databases created from template0 with no external integrations or competing traffic. Set up private libpq services with the following names. Each service connects directly to the matching database as ch062_owner.

| Service and database | Cluster | Purpose |
|---|---|---|
| ch062_source | Source | Synthetic orders only |
| ch062_custom | Target | Custom archive, single transaction |
| ch062_directory | Target | Directory archive, two restore jobs |

Precreate ch062_owner and ch062_reader on both clusters. Use ordinary roles without elevated attributes. Give ch062_owner LOGIN, CONNECT, database CREATE and permission to execute pg_control_system(). Give ch062_reader LOGIN and CONNECT with no memberships, database CREATE privilege or default write access. Confirm private default privileges and no existing ch062 schema. The [guard](sql/062-guard.sql) checks system identity, database, role and upstream TLS. The [target check](sql/062-empty.sql) checks schema absence. Verify database emptiness and fixed routes independently because pg_dump and pg_restore open separate connections.

Use explicit hosts, ports, trusted CA paths, sslmode=verify-full, gssencmode=disable, connect_timeout=4 and protected passwords. Export PGSERVICEFILE and PGPASSFILE with absolute paths, SOURCE_ID and TARGET_ID from independent inventory, and PRIVATE_DIR pointing to an existing restricted directory outside the repository. On Windows restrict inherited directory and credential ACLs to the lab operator. A Unix umask cannot enforce Windows ACLs. Use trusted PostgreSQL 18 executables on PATH. Reserve at least three source connections for the two-worker directory dump plus independent administrative headroom.

## 2. Run the exercise

Run from the repository root. The first command uses mocked tools only.

~~~powershell
python -m unittest discover -s postgresql/tests -p test_062_logical.py
if ($LASTEXITCODE -ne 0) { throw 'Offline tests failed' }
~~~

Run the [drill](../scripts/062-logical.py) only on the prepared disposable services. Do not run individual SQL includes separately.

~~~powershell
python postgresql/scripts/062-logical.py --reserved-disposable-lab --source-id $env:SOURCE_ID --target-id $env:TARGET_ID --private-dir $env:PRIVATE_DIR
if ($LASTEXITCODE -ne 0) { throw 'Archive or restore validation failed' }
~~~

The [fixture](sql/062-fixture.sql) creates three orders totaling 61.50 and grants a reader schema USAGE and table SELECT. The runner verifies the source, creates both archive types, inspects the table data and sequence entries and rechecks SHA-256 digests before each restore. It keeps owner and grant commands enabled. The two archives represent separate snapshots. Keep the source unchanged.

Each tool invocation has a 90-second limit for this small exercise. Stop on tool diagnostics or an incomplete restore. A failed parallel restore can leave committed objects. Preserve evidence, then use fresh disposable databases for another attempt.

## 3. Interpret the results

Require successful exit and verified.json in the printed directory. Compare the two TOCs, complete archive manifests and dump and restore intervals in nanoseconds. Keep a protected independent copy of trusted digests. A successful check covers only this fixture.

The [verification SQL](sql/062-verify.sql) checks all three order IDs, references, amounts and timestamps. It checks the identity column, primary and unique constraints, required columns, schema, table and sequence owners, reader grants and forbidden writes. On each target it requires a negative amount to fail and the next generated order ID to equal 4.

The test rolls back the fourth row. PostgreSQL does not undo nextval on rollback. Each target should now have three rows and sequence value 4. The source remains at 3. Repeating the verification on that target would consume another value or fail the starting-state check. Never reset the sequence to disguise a failure.

## 4. Verify reader behavior independently

Create ch062_custom_reader and ch062_directory_reader services for ch062_reader on the two corresponding targets. Confirm the login, database and expected three rows. Use a separate transaction for the denied update. The false predicate avoids changing data even if privileges are wrong.

~~~powershell
foreach ($service in @('ch062_custom_reader','ch062_directory_reader')) {
    psql -X -w -v ON_ERROR_STOP=1 -d "service=$service" -c 'SELECT current_database(),session_user,order_id,order_ref,amount FROM ch062.orders ORDER BY order_id'
    if ($LASTEXITCODE -ne 0) { throw 'Reader query failed' }
    psql -X -w -v ON_ERROR_STOP=1 -v VERBOSITY=verbose -d "service=$service" -c 'BEGIN; UPDATE ch062.orders SET amount=0 WHERE false; ROLLBACK;'
    if ($LASTEXITCODE -eq 0) { throw 'Unexpected reader write privilege' }
}
~~~

Require SQLSTATE 42501 for the table update on **each** target. Capture each failure independently. A connection error, absent table or any other error leaves this gate unverified. If your PowerShell profile treats nonzero native exits as terminating errors, run each negative test separately and review its stderr.

## 5. Inspect globals without applying them

Use a separate authorized service ch062_globals on the source cluster. The output omits password verifiers and still contains sensitive role, membership and tablespace information.

~~~powershell
if (-not $env:PRIVATE_DIR) { throw 'Set PRIVATE_DIR first' }
$globalsPath = Join-Path $env:PRIVATE_DIR ("globals-" + [guid]::NewGuid().ToString('N') + ".sql")
pg_dumpall -w -d 'service=ch062_globals' -l ch062_source --globals-only --no-role-passwords -f $globalsPath
if ($LASTEXITCODE -ne 0) { throw 'Globals export failed' }
Get-FileHash -LiteralPath $globalsPath -Algorithm SHA256
~~~

Review required roles, memberships, tablespace paths and credential provisioning privately. Do not replay this file. The lab uses precreated roles and does not test globals restoration.

## 6. Record scope and cleanup

Record custom and directory results independently. Keep separate evidence for reader logins, globals review, ownership, access rights, dependency inventory, offsite retrieval and full service recovery. Leave untested gates pending. A one-table exercise cannot establish parallel throughput, RPO or RTO. Preserve protected artifacts before disposing of the dedicated environments. The runner does not drop databases or remove backups.

[Return to Chapter 062](../chapters/062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall.md) · [Course index](../README.md)
