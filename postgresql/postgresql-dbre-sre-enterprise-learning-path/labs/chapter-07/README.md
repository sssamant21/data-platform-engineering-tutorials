# Chapter 07 Lab — RDS Operational Readiness Without Creating AWS Resources

**Lesson:** [PostgreSQL on AWS RDS](../../chapters/07-postgresql-on-aws-rds.md)  
**Guided duration:** 23 minutes in the 60-minute chapter · **Local runtime:** PostgreSQL 18 on Docker Desktop (Windows PowerShell)  
**AWS account:** Not required for core lab · **State:** Written, not executed or independently reviewed

> This is a **self-managed PostgreSQL comparison lab**, not an RDS emulator. It teaches the SQL and evidence-gathering responsibilities that remain with DBRE/SRE on RDS. It does **not** simulate AWS-managed backups, Multi-AZ failover, RDS-specific roles, CloudWatch, or RDS point-in-time recovery.

## 0. Prerequisites and safety (3 minutes)

Use a **new, isolated PostgreSQL 18** Docker container and named volume solely for Chapter 07. Do not attach Chapter 01 data or operate on a remote/shared Docker engine. No AWS resources are created.

In **PowerShell**, use a new terminal and retain the full container ID for every subsequent command:

```powershell
$ErrorActionPreference = 'Stop'
$context = docker context show
if ($LASTEXITCODE -ne 0 -or -not $context) { throw 'Docker context unavailable' }
# Independently verify this is your local disposable Docker Desktop endpoint before proceeding.
docker context inspect $context
if ($LASTEXITCODE -ne 0) { throw 'Cannot inspect Docker endpoint' }
$engine = docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0 -or $engine -ne 'linux') { throw 'Expected local Linux Docker engine' }
$existing = @(docker ps -a --filter 'name=^/pg18-rds-ch07$' --format '{{.ID}}')
if ($LASTEXITCODE -ne 0 -or $existing.Count -ne 0) { throw 'Container name occupied' }
$volumes = @(docker volume ls --filter 'name=^pg18_rds_ch07_data$' --format '{{.Name}}')
if ($LASTEXITCODE -ne 0 -or $volumes.Count -ne 0) { throw 'Volume name occupied' }
$port = Get-NetTCPConnection -LocalPort 55437 -State Listen -ErrorAction SilentlyContinue
if ($port) { throw 'Port 55437 occupied' }
$actualId = docker run -d `
  --name pg18-rds-ch07 `
  --label dbre.training.track=postgresql-enterprise `
  --label dbre.training.lab=chapter-07 `
  --publish 127.0.0.1:55437:5432 `
  --mount type=volume,source=pg18_rds_ch07_data,target=/var/lib/postgresql `
  --env POSTGRES_PASSWORD=LocalCh07_TrainingOnly_123 `
  postgres:18
if ($LASTEXITCODE -ne 0 -or $actualId -notmatch '^[0-9a-f]{64}$') { throw 'Container creation failed' }
$image = docker inspect --format '{{.Config.Image}}' $actualId
$lab = docker inspect --format '{{index .Config.Labels "dbre.training.lab"}}' $actualId
$mount = docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql"}}{{.Name}}{{end}}{{end}}' $actualId
if ($LASTEXITCODE -ne 0 -or $image -ne 'postgres:18' -or $lab -ne 'chapter-07' -or $mount -ne 'pg18_rds_ch07_data') { throw 'Container identity mismatch' }
$identity = docker exec $actualId psql -U postgres -d postgres -X -v ON_ERROR_STOP=1 -tAc "SELECT current_setting('server_version_num')::int / 10000, pg_is_in_recovery();"
if ($LASTEXITCODE -ne 0 -or $identity.Trim() -ne '18|f') { throw 'Expected PostgreSQL 18 writable primary; retry readiness or inspect logs' }
```

The password is a disposable training-only value visible to Docker administrators; never use this pattern in production. Record the original Docker context/endpoint, full ID, image digest, labels and mount in private sanitized evidence. **Before every subsequent block**, re-check the Docker context and container identity against that independent record; stop on mismatch. Do not infer ownership from a reused name alone.

Check for existing objects (must be blank):

```powershell
docker exec $actualId psql -U postgres -d postgres -X -v ON_ERROR_STOP=1 -tAc "SELECT datname FROM pg_database WHERE datname IN ('training_ch07','training_ch07_restore') ORDER BY datname;"
if ($LASTEXITCODE -ne 0) { throw 'Database inventory failed' }
docker exec $actualId psql -U postgres -d postgres -X -v ON_ERROR_STOP=1 -tAc "SELECT rolname FROM pg_roles WHERE rolname='ch07_reader';"
if ($LASTEXITCODE -ne 0) { throw 'Role inventory failed' }
```

Stop if any target already exists; do not delete or reuse unknown data.

## 1. Create an isolated database (2 minutes)

Only after verifying the name is unused:

```powershell
docker exec $actualId createdb -U postgres training_ch07
if ($LASTEXITCODE -ne 0) { throw 'Database creation failed' }
docker exec -it $actualId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch07
```

The following SQL blocks are run inside this interactive `psql` session until you see `\q`.

```sql
SELECT current_database() AS database, current_user AS connected_as;
SELECT version();
SELECT pg_is_in_recovery() AS is_replica;
```

**Expected:** `training_ch07`, `postgres`, PostgreSQL 18, and `false`. A local primary does not demonstrate RDS Multi-AZ.

## 2. Create synthetic application data (3 minutes)

```sql
CREATE SCHEMA rds_compare;

CREATE TABLE rds_compare.order_events (
    event_id BIGINT GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    external_order_id TEXT NOT NULL,
    event_type TEXT NOT NULL CHECK (event_type IN ('created','paid','shipped')),
    created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);

INSERT INTO rds_compare.order_events (external_order_id, event_type)
VALUES
  ('DEMO-1001','created'),
  ('DEMO-1001','paid'),
  ('DEMO-1002','created');

SELECT count(*) AS event_count FROM rds_compare.order_events;
```

**Expected:** `3`. Data is synthetic and disposable.

## 3. Inspect configuration, capacity and sessions (4 minutes)

These read-only SQL queries also work on RDS when the account has appropriate database privileges:

```sql
SELECT name, setting, unit, context, pending_restart
FROM pg_settings
WHERE name IN (
  'max_connections',
  'shared_buffers',
  'work_mem',
  'log_min_duration_statement'
)
ORDER BY name;

SELECT current_database() AS db_name,
       pg_size_pretty(pg_database_size(current_database())) AS db_size;

SELECT datname, numbackends, xact_commit, xact_rollback, deadlocks
FROM pg_stat_database
WHERE datname = current_database();

SELECT pid, usename, state, wait_event_type
FROM pg_stat_activity
WHERE datname = current_database()
ORDER BY pid;
```

**Expected:** settings and a small database size; `pending_restart` values normally `false` in a fresh lab. Actual memory settings, counters, PIDs and session state vary.

Record:
- Which settings are `postmaster` (restart context) versus user/session configurable?
- What would you monitor before changing `max_connections`?
- What is missing from local SQL evidence that AWS RDS CloudWatch and event logs would add?

**Do not issue `ALTER SYSTEM`, edit configuration files, or restart the container in this lab.** On RDS, supported settings are managed through parameter groups and approved change processes.

## 4. Least-privilege database role (4 minutes)

This role is **not** `rds_superuser`. It demonstrates ordinary PostgreSQL privileges only.

```sql
CREATE ROLE ch07_reader NOLOGIN NOSUPERUSER;
GRANT CONNECT ON DATABASE training_ch07 TO ch07_reader;
GRANT USAGE ON SCHEMA rds_compare TO ch07_reader;
GRANT SELECT ON TABLE rds_compare.order_events TO ch07_reader;

SET ROLE ch07_reader;
SELECT current_user AS effective_role;
SELECT count(*) AS readable_rows FROM rds_compare.order_events;
```

**Expected:** effective role `ch07_reader` and readable rows `3`.

Now intentionally attempt a forbidden write (temporarily allow this **expected** SQL error without exiting `psql`):

```sql
\\set ON_ERROR_STOP off
INSERT INTO rds_compare.order_events (external_order_id, event_type)
VALUES ('DEMO-BLOCKED','created');
\\set ON_ERROR_STOP on
```

**Expected error:** `permission denied for table order_events`. This is a planned negative test. Since `psql` is in autocommit mode, the error does not leave an explicit transaction open.

Restore the original role and verify no data was added:

```sql
RESET ROLE;
SELECT current_user AS effective_role;
SELECT count(*) AS event_count FROM rds_compare.order_events;
```

**Expected:** `postgres`, `3`.

**Production warning:** do not grant RDS `rds_superuser` to application accounts. The local container's true PostgreSQL superuser cannot model the RDS administrative boundary.

## 5. Logical backup and independent local restore (5 minutes)

Leave `psql`:

```text
\q
```

In **PowerShell**:

```powershell
# Re-run the independent container/daemon ownership comparison from Step 0.
# Do not proceed if the exact container identity has changed.
$existingRestore = docker exec $actualId psql -U postgres -d postgres -X -v ON_ERROR_STOP=1 -tAc "SELECT 1 FROM pg_database WHERE datname = 'training_ch07_restore';"
if ($LASTEXITCODE -ne 0) { throw 'Cannot verify restore database name availability' }
if ($existingRestore.Trim() -ne '') { throw 'Restore database already exists; stop and inspect, do not overwrite' }

# Require the expected source data before making a new archive.
$sourceCount = docker exec $actualId psql -U postgres -d training_ch07 -X -v ON_ERROR_STOP=1 -tAc "SELECT count(*) FROM rds_compare.order_events;"
if ($LASTEXITCODE -ne 0 -or $sourceCount.Trim() -ne '3') { throw "Unexpected source row count: $sourceCount" }

# Do not overwrite an archive left by another attempt.
docker exec $actualId test ! -e /tmp/training_ch07.dump
if ($LASTEXITCODE -ne 0) { throw 'Archive path already exists; inspect before retrying' }
docker exec $actualId pg_dump -U postgres -Fc -f /tmp/training_ch07.dump training_ch07
if ($LASTEXITCODE -ne 0) { throw 'pg_dump failed; restore must not proceed' }
docker exec $actualId test -s /tmp/training_ch07.dump
if ($LASTEXITCODE -ne 0) { throw 'Archive missing or empty' }

docker exec $actualId createdb -U postgres training_ch07_restore
if ($LASTEXITCODE -ne 0) { throw 'createdb failed; restore must not proceed' }
docker exec $actualId pg_restore --exit-on-error --single-transaction -U postgres -d training_ch07_restore /tmp/training_ch07.dump
if ($LASTEXITCODE -ne 0) { throw 'pg_restore failed; inspect disposable target, do not claim success' }
$restoredCount = docker exec $actualId psql -U postgres -d training_ch07_restore -X -v ON_ERROR_STOP=1 -tAc "SELECT count(*) FROM rds_compare.order_events;"
if ($LASTEXITCODE -ne 0 -or $restoredCount.Trim() -ne '3') { throw "Restore verification failed: $restoredCount" }
Write-Host "Verified three restored events in disposable training_ch07_restore"
```

**Expected (not yet observed):** Every command exits successfully, the source contains three events, the archive is nonempty, and the restored count is exactly `3`. Any failure stops the sequence. If a failure leaves a partial disposable restore database or archive, inspect it manually; do not delete or overwrite it automatically. The archive is stored **inside the disposable container**; copy it out and protect it appropriately only if your training workflow requires it.

**Important limitations:** this is a PostgreSQL **logical backup** restored to another database on the **same host/container**. It does **not** prove independent-node recovery, AWS automated backups, RDS snapshots, PITR, RPO/RTO, encryption policy or cross-region DR. Those require separate approved tests and evidence.

## 6. Optional AWS CLI inventory — existing resources only (outside core lab)

**Skip unless** you already have an approved AWS account, a read-only role, an installed AWS CLI, a known region and an existing RDS identifier. These commands make **no AWS mutations** and create no RDS resources. Do not invent identifiers, run provisioning commands, or modify credentials. Existing organizational logging and service costs may still apply.

In **PowerShell** (substitute only authorized existing values):

```powershell
# OPTIONAL: do not run unless you have authorized read-only AWS access.
$Region = "us-east-1"       # Replace with the actual authorized Region.
$DbId = "EXISTING-DB-ID"     # Replace with an existing authorized DB instance ID.

aws --version
aws sts get-caller-identity
aws rds describe-db-instances --region $Region --db-instance-identifier $DbId --query 'DBInstances[0].{Engine:Engine,EngineVersion:EngineVersion,Class:DBInstanceClass,MultiAZ:MultiAZ,BackupRetentionDays:BackupRetentionPeriod,LatestRestorableTime:LatestRestorableTime,StorageEncrypted:StorageEncrypted,PubliclyAccessible:PubliclyAccessible,DeletionProtection:DeletionProtection,ParameterGroups:DBParameterGroups[*].DBParameterGroupName}' --output json
```

**Expected:** a JSON inventory for the authorized instance, if it exists and the role permits access. `LatestRestorableTime` can be null when no usable point is reported. Redact account identifiers, endpoints, instance IDs, tags, and sensitive metadata before sharing.

For an **existing Multi-AZ DB cluster** (not a DB instance), use a separately authorized known cluster identifier:

```powershell
# OPTIONAL: only if a real authorized Multi-AZ DB cluster already exists.
$ClusterId = "EXISTING-CLUSTER-ID"
aws rds describe-db-clusters --region $Region --db-cluster-identifier $ClusterId --query 'DBClusters[0].{Engine:Engine,EngineVersion:EngineVersion,Members:DBClusterMembers[*].{Instance:DBInstanceIdentifier,Writer:IsClusterWriter},BackupRetentionDays:BackupRetentionPeriod,LatestRestorableTime:LatestRestorableTime,StorageEncrypted:StorageEncrypted}' --output json
```

These commands are **read-only inventory**. They do not test failover or backup restore. AWS CLI authentication failures or absent resources are an **optional step skipped**, not a reason to invent output.

## 7. Architecture review deliverable (2 minutes)

Use this table in a short review memo:

| Question | Proposed answer | Evidence still needed |
|---|---|---|
| Workload and consistency | Transactional PostgreSQL; write traffic to writer | Peak TPS, SQL plans |
| Availability topology | Compare Multi-AZ DB instance vs Multi-AZ DB cluster | SLO, read ratio, regional support |
| Read scaling | Independent read replica only if justified | Lag tolerance, query rate |
| Recovery | Explicit retention, isolated restore drills | Approved RPO/RTO and measured evidence |
| Access | Private network, TLS, least privilege | SG, IAM, DB grants and KMS review |
| Monitoring | CloudWatch Database Insights + DB metrics | Alert thresholds and on-call owner |
| Cost | Class, storage, IOPS, AZ mode, backup, logs | Current regional estimate |

State what remains unknown rather than selecting a production topology without requirements.

## 8. Troubleshooting and safe recovery

| Symptom | Explanation | Safe action |
|---|---|---|
| `$actualId` missing | Docker lab not started | Revisit Chapter 01 setup |
| Database or role already exists | Prior exercise or name collision | Inspect and use a newly approved lab name; do not drop automatically |
| Permission denied on SELECT | Grant or role context incorrect | Check `current_user` and explicit grants |
| Permission denied on INSERT | **Expected** least-privilege result | Run `RESET ROLE` and verify row count |
| `pg_restore` error | Target not empty, missing role, archive issue | Inspect output and choose a fresh disposable restore DB |
| AWS `AccessDenied` | Missing IAM permission | Skip optional inventory; request approved read-only role |
| AWS resource not found | Wrong region, ID or account | Verify with owner; do not create replacement |
| AWS CLI unavailable | Not installed or not configured | Skip optional inventory |

## 9. Evidence and acceptance checklist

- [ ] Verified PostgreSQL 18 and correct disposable container/database.
- [ ] Created synthetic table and observed exactly three events.
- [ ] Recorded configuration context, DB size and session metrics.
- [ ] Observed read-only role can SELECT but cannot INSERT.
- [ ] Restored a logical backup into `training_ch07_restore` and verified three events.
- [ ] Distinguished local backup from RDS automated backup and PITR.
- [ ] Completed an architecture recommendation with recovery and ownership assumptions.
- [ ] Optional AWS CLI inventory: mark **skipped** unless real authorized output was captured.
- [ ] Saved sanitized evidence and noted actual execution date, reviewer and environment.

**Authored is not runtime verified.** Expected values above are instructional, not observed results.

## 10. Cleanup policy

Keep `training_ch07`, `training_ch07_restore` and `ch07_reader` for review if useful. No destructive cleanup is performed or required. If removing them later, first verify the exact disposable database/role identities and obtain appropriate approval; never automate a broad `DROP DATABASE` or `DROP ROLE` on shared servers.

## 11. Official references

- [AWS RDS PostgreSQL](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/CHAP_PostgreSQL.html)
- [AWS RDS roles and `rds_superuser`](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/Appendix.PostgreSQL.CommonDBATasks.Roles.rds_superuser.html)
- [AWS RDS PITR](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_PIT.html)
- [AWS RDS automated backup retention](https://docs.aws.amazon.com/AmazonRDS/latest/UserGuide/USER_WorkingWithAutomatedBackups.BackupRetention.html)
- [PostgreSQL 18 pg_dump](https://www.postgresql.org/docs/18/app-pgdump.html)
- [PostgreSQL 18 pg_restore](https://www.postgresql.org/docs/18/app-pgrestore.html)
- [PostgreSQL 18 pg_settings](https://www.postgresql.org/docs/18/view-pg-settings.html)