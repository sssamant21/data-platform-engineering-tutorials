# Chapter 065 — Backup Retention, Automation and Restore Testing Lab

**PostgreSQL 18 · PowerShell and Python 3.11+** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

Use the [chapter](../chapters/065-postgresql-backup-retention-automation-and-restore-testing.md) to answer two separate questions. Which artifacts does the policy protect? Can a recovery operator actually restore them? This exercise makes no storage changes during the retention review.

## 1. Rehearse retention offline

From the repository root, inspect the [example CSV](retention/065-retention-decision-template.csv). The rows and evidence references are synthetic. Use the approved target list independently of the inventory. The three targets in this exercise are oldest, branch and recent.

~~~powershell
python -m unittest discover -s postgresql/tests -p test_065_retention.py
if ($LASTEXITCODE -ne 0) { throw 'Retention tests failed' }
python postgresql/scripts/065-retention.py postgresql/labs/retention/065-retention-decision-template.csv --cluster lab1 --at 2026-12-23T00:00:00Z --target oldest --target branch --target recent
if ($LASTEXITCODE -ne 0) { throw 'Block expiration and investigate inventory' }
~~~

The [checker](../scripts/065-retention.py) reads one cluster's CSV and prints JSON. Exit zero means it could evaluate the declared references. It has no deletion mode.

| CSV fields | Meaning |
|---|---|
| cluster, artifact, kind | Single inventory namespace, unique object ID and type. A target is a policy requirement. |
| timeline, depends_on | Decimal timeline, or 0 for logical copies and keys. Separate direct dependencies with a vertical bar. |
| expires_utc, immutable_until_utc | UTC timestamps to whole seconds with Z. Use none only for a confirmed absence of an immutable lock. |
| legal_hold, verified, offsite_verified | Explicit yes or no. This conservative exercise blocks the report on any unverified artifact or offsite path. |
| evidence | Short reference to a separate verification record. Store no access tokens, passwords or actual key material. |

The example uses one encrypted recovery path per target. Keys are leaves. Each physical backup and target names its own timeline's WAL and a key. An incremental or target must reference exactly one physical parent. A cross-timeline path also lists parent WAL and the child history file. This simplified model cannot validate actual LSN coverage or infer a multi-branch history from timeline numbers.

## 2. Explain and challenge the result

Expect 12 protected entries, only old-export under manual_review_only and deletion_authorized set to false. Trace oldest through inc2 to full1. Trace branch through history2 and both WAL ranges. Identify why held and locked remain protected independently of age.

Edit only a private copy of the synthetic CSV for each independent case. Reset it between cases and keep the command-line targets unchanged.

| Change | Required result |
|---|---|
| Remove full1 or history2 | Reject the missing reference |
| Remove the oldest target row | Reject disagreement with the external policy |
| Make inc2 depend on itself | Reject the dependency cycle |
| Leave legal_hold empty | Reject unknown hold status |
| Set offsite_verified to no on wal2 | Block the report |
| Change old-export to legal_hold yes | Protect all 13 entries |

A missing row in a real archive could remain invisible if the catalog never recorded it. Compare object versions and every required WAL segment with an independent inventory. Verify timeline history, key retrieval, backup dates and recovery logs. Never translate the report into storage lifecycle actions.

## 3. Inspect and exercise a logical backup

Use a fresh copy of the [Chapter 062 disposable environment](062-postgresql-logical-backups-with-pg-dump-pg-restore-and-pg-dumpall-lab.md). Reserve its ch062_source, ch062_custom and ch062_directory services and their matching databases. Keep source and target on independently initialized PostgreSQL 18 clusters. Use restricted roles, verified TLS, private credentials and a protected artifact directory. Export PGSERVICEFILE, PGPASSFILE, SOURCE_ID, TARGET_ID and PRIVATE_DIR as described there. Exclude concurrent jobs. Do not reuse populated targets.

~~~powershell
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch062_source' -f postgresql/labs/sql/065-backup-inspect.sql
if ($LASTEXITCODE -ne 0) { throw 'Inspection failed' }
python -m unittest discover -s postgresql/tests -p test_062_logical.py
if ($LASTEXITCODE -ne 0) { throw 'Runner tests failed' }
~~~

Review the [inspection output](sql/065-backup-inspect.sql) privately. It redacts archive commands and reports the connected database size. Inventory other databases and tablespaces separately. Compare archiver counters only within one stats_reset interval. Verify actual archive objects under the restore identity.

Run the [logical drill](../scripts/062-logical.py) once. This creates synthetic objects and protected archives. It does not install a scheduler.

~~~powershell
python postgresql/scripts/062-logical.py --reserved-disposable-lab --source-id $env:SOURCE_ID --target-id $env:TARGET_ID --private-dir $env:PRIVATE_DIR
if ($LASTEXITCODE -ne 0) { throw 'Stop publication and review the failed run' }
~~~

Require verified.json for this run. Inspect both archive manifests, transfer evidence if available, dump and restore intervals, exact order values, constraints, ownership and sequence results. Perform the separate reader checks in Chapter 062. Preserve partial artifacts securely on failure. A local receipt cannot prove offsite retrieval, scheduler behavior, PITR or full service recovery.

## 4. Test automation and recovery separately

1. In a scheduler sandbox, submit two jobs for the same source and period. Require one authorized publisher. Simulate a lost lease and confirm that the previous worker cannot publish stale results.
2. Interrupt a test upload to a dedicated staging prefix. Verify the previous good record remains usable, the incomplete object is excluded, retries stop at the deadline and a test notification reaches the owner.
3. Retrieve an independent protected copy with recovery credentials. Compare the trusted manifest, rehearse key access and verify each parent required by an incremental. Reconstruct the full copy before physical recovery.
4. Use the [Chapter 064 PITR procedure](064-postgresql-wal-archiving-and-point-in-time-recovery-lab.md) on isolated copies for the oldest, recent and branch targets. Check records on both sides of the intended boundary. Measure retrieval, replay, application checks and service recovery separately.
5. Simulate a proposed expiration by restricting the drill's read-only test view to the planned survivors. Repeat recovery without deleting or changing the original objects. Stop if any target, key or timeline dependency becomes unavailable.

## 5. Acceptance record

For every gate record policy version, inventory timestamp, owner, expected result, observed result and sanitized evidence. Track offline decisions, scheduler overlap, failed publication, logical restore, independent copy retrieval, key recovery, PITR boundaries, alert delivery and recovery objectives separately. Missing evidence stays pending. A failed or unknown dependency blocks expiration. Preserve evidence before retiring the disposable environment.

[Return to Chapter 065](../chapters/065-postgresql-backup-retention-automation-and-restore-testing.md) · [Course index](../README.md)
