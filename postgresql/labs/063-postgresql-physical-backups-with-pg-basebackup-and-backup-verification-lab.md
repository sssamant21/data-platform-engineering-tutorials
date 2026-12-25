# Chapter 063 — Physical Backup and Verification Lab

**PostgreSQL 18 · PowerShell and Python 3.11+** · [Partial PostgreSQL 18.7 results and remaining checks](../REVIEW-061-070.md)

This [chapter](../chapters/063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification.md) covers a full, plain-format backup from a disposable primary with built-in tablespaces only. Use a separate isolated restore machine. Do not run against production.

## 1. Reserve the environment

- Record SOURCE_ID from trusted cluster inventory, source endpoint, start time, free disk on each host, approved duration and abort thresholds. Commit a unique synthetic marker before capture. Record its table, key and expected value independently.
- Reserve PRIVATE_DIR on protected backup storage outside every PostgreSQL data, WAL and tablespace path. Restrict Windows ACLs to the lab operators. Use a separate backup client host without source storage mounts. Review the same restrictions on the restore host.
- Configure private libpq services ch063_monitor and ch063_replication to the same fixed primary with explicit host and port, sslmode=verify-full, trusted CA, gssencmode=disable and connect_timeout=5. The monitoring login needs statistics visibility and access to pg_control_system(). The replication login ch063_repl needs LOGIN and REPLICATION with a narrow physical replication HBA rule. Require SCRAM and protect the password file. Omit dbname in the replication service and use replication in the password file's database field.
- Keep DNS, routing and tablespaces fixed. An SQL preflight cannot lock the separate replication connection to a host. Do not proceed if identity or storage mappings are uncertain.
- Use trusted PostgreSQL 18 binaries from the same installation. Run PowerShell commands in order from the repository root. Stop if any command fails.

## 2. Preflight and capture

Run [preflight](sql/063-preflight.sql). The SQL aborts on an unexpected source, standby, external tablespaces, missing TLS on the monitor, insufficient observed sender or slot capacity, or a role mismatch. An assertion error leaves the lab ineligible. Inspect private output before continuing. Verify the replication path independently.

~~~powershell
$ErrorActionPreference = 'Stop'
if (-not $env:SOURCE_ID -or -not $env:PRIVATE_DIR) { throw 'Set SOURCE_ID and PRIVATE_DIR' }
foreach ($tool in @('psql','pg_basebackup','pg_verifybackup','pg_waldump')) {
    $version = & $tool --version
    if ($LASTEXITCODE -ne 0 -or $version -notmatch '\(PostgreSQL\) 18(\.|\s|$)') { throw "Check $tool version" }
    $version
}
psql -X -w -v ON_ERROR_STOP=1 -v "expected_id=$env:SOURCE_ID" -d 'service=ch063_monitor' -f postgresql/labs/sql/063-preflight.sql
if ($LASTEXITCODE -ne 0) { throw 'Preflight failed' }
~~~

Start only after reviewing the results. Keep progress and verification records outside the backup directory. The default temporary slot can retain WAL during the stream. Monitor source disk, latency and backup progress throughout. Cancel the trial via the supervising client at the agreed stop limits. Confirm sender and temporary slot cleanup. Do not remove unrelated slots.

~~~powershell
$root = (Resolve-Path -LiteralPath $env:PRIVATE_DIR).Path
$run = Join-Path $root ([guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $run -ErrorAction Stop | Out-Null
$base = Join-Path $run 'base'
$timer = [Diagnostics.Stopwatch]::StartNew()
pg_basebackup -w -d 'service=ch063_replication' -D $base -Fp -X stream -P -c spread --manifest-checksums=SHA256
if ($LASTEXITCODE -ne 0) { throw 'Backup failed. Quarantine any partial output.' }
$timer.Stop()
$timer.Elapsed
~~~

## 3. Verify before transfer

The [verification helper](../scripts/063-verify.py) is for a small trusted offline lab copy with a manifest that fits in memory. Its mocked tests require no server. The second command runs the real PostgreSQL verifier with WAL parsing enabled and a ten-minute process limit. If the limit is reached, preserve evidence and investigate. It never starts PostgreSQL.

~~~powershell
python -m unittest discover -s postgresql/tests -p test_063_verify.py
if ($LASTEXITCODE -ne 0) { throw 'Offline tests failed' }
$receipt = python postgresql/scripts/063-verify.py $base --source-id $env:SOURCE_ID
if ($LASTEXITCODE -ne 0) { throw 'Backup verification failed' }
$receipt | Set-Content -LiteralPath (Join-Path $run 'verification.json') -Encoding utf8
$receipt | ConvertFrom-Json
~~~

Require the expected source ID, file checksums, nonempty WAL ranges and successful pg_verifybackup exit. Store the manifest SHA-256 from the receipt in an independent protected record. If the helper reports a tool diagnostic, inspect pg_verifybackup output in a private terminal. Never bypass missing WAL using --no-parse-wal for this exercise.

## 4. Verify the isolated copy

Transfer the backup to a new offline working directory on the restore host using a trusted transfer procedure. Preserve required files and permissions. Do not copy into an existing data directory. Never follow an unexpected link or junction. Keep the original artifact and evidence immutable. Set CLONE_DATA to the absolute path of the copy, SOURCE_ID from inventory and MANIFEST_SHA256 from the independent record.

~~~powershell
if (-not $env:CLONE_DATA -or -not $env:SOURCE_ID -or $env:MANIFEST_SHA256 -notmatch '^[0-9a-fA-F]{64}$') { throw 'Missing copy identity or trusted manifest digest' }
python postgresql/scripts/063-verify.py $env:CLONE_DATA --source-id $env:SOURCE_ID --expected-sha256 $env:MANIFEST_SHA256
if ($LASTEXITCODE -ne 0) { throw 'Transferred copy rejected' }
~~~

Verify before configuration edits. The helper covers a narrow profile and does not inspect every link, hook or executable. Preserve both receipts separately.

## 5. Rehearse startup and shutdown

1. Block outbound traffic and production storage access at the host or network layer. Use a compatible PostgreSQL 18 installation and a dedicated non-administrator service identity. Ensure no other server uses the intended port. Keep log output outside the copy.
2. Inspect the whole tree, including Windows junctions and pg_tblspc. Reject any path into source storage. Inspect postgresql.conf, all includes, postgresql.auto.conf, TLS, HBA, preload libraries, extensions, archive and recovery commands and external job integrations. Preserve backup_label and pg_wal. Stop on unexpected standby or recovery signals.
3. Prepare a reviewed standalone configuration on the working copy with data_directory pinned to the copy, loopback only, port 55433, private HBA, no archive uploads, no upstream replication and no external jobs. Retain required recovery settings and compatible resource limits. Confirm effective paths and settings with the service owner before startup.
4. Use the isolated host's approved service procedure to start only the reviewed copy. Check exit status and private logs. A pg_ctl wait timeout can leave startup running. Inspect the exact data directory and process before any retry. Never start another server blindly.
5. Use an independently configured local service ch063_clone pointing to the loopback listener with verified TLS and a certificate-matching hostname. Run the query below. Compare the canonical path, port, start time and system ID to the restore inventory. Require recovery to have completed. An inherited system ID alone cannot distinguish the clone from the source.

~~~powershell
psql -X -w -v ON_ERROR_STOP=1 -d 'service=ch063_clone' -c "SELECT current_setting('data_directory'), inet_server_addr(), inet_server_port(), pg_postmaster_start_time(), system_identifier, pg_is_in_recovery() FROM pg_control_system()"
if ($LASTEXITCODE -ne 0) { throw 'Clone identity check failed' }
~~~

6. Verify the marker through a restricted application login. Compare expected databases, roles, extensions, permissions, constraints and representative reads. Record missing operations, endpoint and elapsed validation time.
7. On success or failure, keep isolation in place. Use the host's service procedure to stop the identified clone and confirm process exit and listener closure. If identity is uncertain, keep the host isolated and escalate to the lab owner. Do not stop a server by port alone.

## 6. Acceptance worksheet

| Gate | Required evidence |
|---|---|
| Source and capacity | Approved endpoint, version, sender and slot availability, tablespaces, storage and workload limits |
| Capture | Successful exit, duration, actual bytes, source impact and temporary slot cleanup |
| Integrity | Original and transferred receipts, protected manifest digest, consistency WAL checked |
| Startup | Effective paths, isolation, logs and correct clone out of recovery |
| Workload | Marker, permissions, application checks and reconciliation |
| Recovery and cleanup | Timed retrieval through service checks, verified shutdown and retention owner |
| Later PITR | Separate archive retrieval and recovery-target test in Chapter 064 |

For each gate record the owner, timestamp, evidence reference and result. Mark missing evidence pending. A failed mandatory gate blocks acceptance. Never infer later PITR or a service recovery objective from a backup verification receipt.

[Return to Chapter 063](../chapters/063-postgresql-physical-backups-with-pg-basebackup-and-backup-verification.md) · [Course index](../README.md)
