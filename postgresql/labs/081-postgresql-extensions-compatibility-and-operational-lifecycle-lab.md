# Chapter 081 — Extensions, Compatibility and Operational Lifecycle Lab

**PostgreSQL 18 · Isolated lab · [Partial test results](../REVIEW-081-090.md) · Acceptance pending**

## 1. Scope and inventory

Use an isolated PostgreSQL 18 cluster, a fresh ch081_lab database, a second recovery cluster and protected disposable storage. Allow only reviewed extension packages. Verify independent backup recovery before changes. Use direct TLS service profiles with protected credentials. Lab service lab081_writer must connect to the approved extension installer with database CREATE and access to pg_control_system(). Confirm the database has no untrusted creators, default grants or concurrent DDL. Keep production services out of the exercise.

Run the [inventory](sql/081-extension-lifecycle-inspect.sql) in each database on relevant nodes. From the postgresql directory in Bash, set NODE_SERVICE to the verified profile.

~~~bash
psql -X "service=${NODE_SERVICE:?}" -f labs/sql/081-extension-lifecycle-inspect.sql
~~~

Record node, database, OS package, PostgreSQL build, SQL version, preload settings, restart state and vendor evidence in the [matrix](acceptance/081-extension-compatibility-matrix.csv). Add one row per deployment. Reconcile the same data on physical standbys and DR hosts. Keep a missing package, unsupported build or skipped rehearsal NOT VERIFIED. Verify pg_stat_statements separately when required. The pg_trgm exercise cannot establish preload readiness.

## 2. Privilege boundary and installation

Before installation, verify pg_trgm availability and the approved starting version. On a separate empty disposable database, use a real unprivileged login with schema CREATE in a dedicated empty schema but without database CREATE or elevated memberships. In a transaction attempt CREATE EXTENSION pg_trgm in that schema. Require SQLSTATE 42501 for the intended privilege failure and roll back even on unexpected success. An existing extension or missing package invalidates this check.

Set CLUSTER_ID, LAB_IP and LAB_PORT from independent inventory and START_VERSION to the approved installable label. Verify the package supports the functions and index class in this fixture. Use a fresh database for each run.

~~~bash
set -eu
args=(-X "service=lab081_writer" -v cluster_id="${CLUSTER_ID:?}" -v server_ip="${LAB_IP:?}" -v port="${LAB_PORT:?}" -v confirm=isolated081)
psql "${args[@]}" -v action=install -v expected_version="${START_VERSION:?}" -f labs/sql/081-lifecycle.sql
~~~

The [transactional script](sql/081-lifecycle.sql) creates protected schemas, sample rows and a GIN index. It runs [verification SQL](sql/081-verify.sql) before committing. Repeat the inventory. Find gin_trgm_ops among extension members and app081.documents_trgm among external dependents. The two-row check tests results and metadata. Measure plans and latency separately using representative data and the actual application role.

## 3. Preserve and prove rollback

Choose a new protected directory, a fresh empty database on the isolated restore cluster and a verified lab081_restore service. Provision required owner and grantee roles and matching packages first. Review the archive's extension creation command and package default. Use only trusted archives because restores can execute code.

~~~bash
umask 077
work=$(mktemp -d)
pg_dump --format=custom --file="$work/pre.dump" --dbname="service=lab081_writer"
pg_restore --list "$work/pre.dump" > "$work/contents.txt"
pg_restore --schema-only --file="$work/schema.sql" "$work/pre.dump"
~~~

Stop here. Review the generated SQL and contents list privately. Check the target default if CREATE EXTENSION omits VERSION. If it differs, skip the next block and review the alternative below. Verify the restore service points to the separate empty recovery database and the required package is available before continuing in the same shell.

~~~bash
pg_restore --single-transaction --dbname="service=lab081_restore" "$work/pre.dump"
psql -X "service=lab081_restore" -v expected_version="$START_VERSION" -f labs/sql/081-verify.sql
~~~

If the target default differs, choose the following alternative **before** running the ordinary restore above, or start again in another empty database. In the PostgreSQL 18 exercise, the source used `pg_trgm` 1.5 and the target default was 1.6. Use this procedure only if the approved package can install 1.5 and the rendered archive uses `CREATE EXTENSION IF NOT EXISTS` without an explicit version.

1. As the intended owner in the verified empty database, run `CREATE SCHEMA ext081;`, `REVOKE CREATE ON SCHEMA ext081 FROM PUBLIC;` and `CREATE EXTENSION pg_trgm WITH SCHEMA ext081 VERSION '1.5';` with error stopping enabled. Check for other untrusted grants.
2. Copy `contents.txt` to `matching.list` in the protected work directory. Prefix just the single `SCHEMA - ext081` entry with a semicolon. Review the diff. Retain the extension entry, grants, application schema, data and indexes.
3. Run `pg_restore --single-transaction --use-list="$work/matching.list" --dbname="service=lab081_restore" "$work/pre.dump"` and repeat the verification command above with START_VERSION set to 1.5. The existing extension bypasses default version selection. Verify the actual package separately. This exercise does not roll back the shared library.

Check ownership and grants too. If the restored version differs, stop. Reconstruct a compatible target using the approved historical package and restore into a new empty database. Preserve the pre-change archive. Restoring a baseline can discard later writes, so document the freeze or reconciliation plan before relying on rollback.

## 4. Review and rehearse an update

On the writer inspect the actual source and every candidate route.

~~~sql
SELECT u.source,u.target,u.path
FROM pg_extension e
JOIN pg_extension_update_paths('pg_trgm') u ON u.source=e.extversion
WHERE e.extname='pg_trgm' ORDER BY u.target;
~~~

Select only a distinct vendor-supported target with a non-null path. Review every script and record the exact returned string as APPROVED_PATH. If no supported move exists, skip the update and leave EXT07 NOT VERIFIED. Never infer the next version by sorting. In the same Bash session run the following only after rollback verification.

~~~bash
psql "${args[@]}" -v action=update -v source_version="$START_VERSION" \
  -v expected_version="${TARGET_VERSION:?}" -v approved_path="${APPROVED_PATH:?}" \
  -f labs/sql/081-lifecycle.sql
psql -X "service=lab081_writer" -v expected_version="$TARGET_VERSION" -f labs/sql/081-verify.sql
~~~

Require success in both sessions. Recheck grants, dependencies, query plans, representative application operations, replica replay and standby library loading. Repeat backup and restore into another empty target at the approved new version. For major upgrades use the target pg_upgrade --check with matching libraries on a separate disposable pair. Capture compatibility reports and any required follow-up scripts. A precheck cannot substitute for an actual upgrade rehearsal.

## 5. Failure, retirement and cleanup

On a separate disposable restore target provisioned without the extension package, confirm restore fails for the expected missing extension. Never remove libraries from a running system for this drill. Provision a compatible clean target, retry and verify the restored version and data.

On a disposable restored clone only, as extension owner, begin a transaction and attempt `DROP EXTENSION pg_trgm RESTRICT`. Require a dependency error identifying the application index. Roll back immediately whether or not the statement succeeds. Investigate unexpected success. Never add CASCADE. Verify the index and extension again.

Complete the [scorecard](acceptance/081-extension-lifecycle-scorecard.csv) with redacted logs and owner decisions. Mark unexecuted controls NOT VERIFIED. Retire disposable environments through the lab provisioner after preserving recovery evidence.

[Return to Chapter 081](../chapters/081-postgresql-extensions-compatibility-and-operational-lifecycle.md) · [Course index](../README.md)
