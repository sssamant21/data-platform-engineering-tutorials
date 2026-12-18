# Chapter 06 Lab — PostgreSQL Host Operations and Persistence

**Duration:** 25–30 minutes of a 60-minute lesson. **Platform:** Windows PowerShell + Docker Desktop in Linux-container mode; PostgreSQL 18 official image. **Status:** Authored, not executed or independently reviewed.

[Chapter 06](../../chapters/06-postgresql-on-bare-metal.md) · [Course home](../../README.md)

> This is a disposable local **simulation** of host-level PostgreSQL operations. It does not validate physical storage, Linux systemd, host kernel tuning, HA, backups, PITR or disaster recovery. Never run these lifecycle commands against production.

## 0. Preflight: protect existing resources (3 minutes)

The exercise uses a dedicated container `pg18-baremetal-ch06`, volume `pg18_baremetal_ch06_data`, database `training_ch06` and loopback port `55436`. It does not touch previous chapters.

In **PowerShell**, verify Docker and that the resource names/port are unused:

~~~powershell
docker version
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker info --format '{{.OSType}}'
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker ps -a --filter "name=pg18-baremetal-ch06"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker volume ls --filter "name=pg18_baremetal_ch06_data"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
Get-NetTCPConnection -LocalPort 55436 -State Listen -ErrorAction SilentlyContinue
~~~

Expected: Docker daemon available; `OSType` = `linux`; no matching container/volume or port listener. The last command is Windows-specific; on a Linux host use read-only `ss -lnt`.

Confirm the context is your local disposable Docker Desktop engine, not a remote or shared engine. **Stop if any resource already exists.** Use a fresh PG18 volume; never attach a PG17 volume. Investigate ownership and select a new approved lab identity; do not delete or overwrite unknown resources.

## 1. Start PostgreSQL with persistent local storage (4 minutes)

The password below is deliberately a disposable **training-only** value; Docker environment metadata can expose it to administrators. Never use this pattern for production secrets.

~~~powershell
$Ch06DockerContext = docker context show
if ($LASTEXITCODE -ne 0 -or -not $Ch06DockerContext) { throw 'Cannot identify Docker context' }
$Ch06ContainerId = docker run -d `
  --name pg18-baremetal-ch06 `
  --label dbre.training.track=postgresql-enterprise `
  --label dbre.training.lab=chapter-06 `
  --publish 127.0.0.1:55436:5432 `
  --mount type=volume,source=pg18_baremetal_ch06_data,target=/var/lib/postgresql `
  --env POSTGRES_PASSWORD=LocalCh06_TrainingOnly_123 `
  --env POSTGRES_DB=training_ch06 `
  postgres:18
if ($LASTEXITCODE -ne 0 -or $Ch06ContainerId -notmatch '^[0-9a-f]{64}$') { throw 'Container creation failed or container ID invalid' }
~~~

Record the Docker context and **full immutable container ID immediately after creation** in a private, sanitized lab evidence record. The following commands must succeed; preserve their outputs before any optional stop/start:

~~~powershell
if ((docker context show) -ne $Ch06DockerContext -or $LASTEXITCODE -ne 0) { throw 'Docker context changed' }
$Ch06VolumeName = 'pg18_baremetal_ch06_data'
if ($Ch06ContainerId -notmatch '^[0-9a-f]{64}
$Ch06Image = docker inspect --format '{{.Config.Image}}' $Ch06ContainerId
$Ch06Track = docker inspect --format '{{index .Config.Labels "dbre.training.track"}}' $Ch06ContainerId
$Ch06Lab = docker inspect --format '{{index .Config.Labels "dbre.training.lab"}}' $Ch06ContainerId
$Ch06Mount = docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql"}}{{.Name}}{{end}}{{end}}' $Ch06ContainerId
if ($LASTEXITCODE -ne 0 -or $Ch06Image -ne 'postgres:18' -or $Ch06Track -ne 'postgresql-enterprise' -or $Ch06Lab -ne 'chapter-06' -or $Ch06Mount -ne $Ch06VolumeName) { throw 'Chapter 06 container ownership or mount mismatch' }
~~~

**PowerShell note:** The trailing character on each continued command line is the PowerShell backtick; ensure there are no spaces after it. The container listens only on the host's loopback interface.

~~~powershell
docker ps --filter "name=pg18-baremetal-ch06"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId pg_isready -U postgres -d training_ch06
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker logs --tail 25 $Ch06ContainerId
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: running container and `accepting connections`. Initialization may take a few seconds. If readiness fails, wait briefly and recheck the logs rather than assuming the database is available.

Before every subsequent command block, verify `docker context show` still matches the saved local context; stop on mismatch or inspection failure. Keep the original full container ID throughout.

## 2. Verify identity and role (3 minutes)

~~~powershell
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT current_database(), current_user, version();"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT pg_postmaster_start_time(), pg_is_in_recovery();"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: `training_ch06`, `postgres`, PostgreSQL 18 and `pg_is_in_recovery() = false`. Record actual values; never invent a startup timestamp. Stop on any mismatch before creating the marker. Record the immutable image ID and repository digest from the local image inspection; the major tag alone is not immutable.

## 3. Discover configuration, authentication and restart requirements (4 minutes)

~~~powershell
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SHOW data_directory;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SHOW config_file;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SHOW hba_file;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SHOW ident_file;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT name, setting, unit, source, context, pending_restart FROM pg_settings WHERE name IN ('shared_buffers','max_connections','work_mem','wal_level','fsync','logging_collector') ORDER BY name;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: data directory `/var/lib/postgresql/18/docker` and file paths determined by the image; `pg_settings` shows values and whether restart is pending. A fresh lab normally has `pending_restart = false`. Native Linux package paths can differ: always discover them.

Read-only HBA syntax inspection:

~~~powershell
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT rule_number, type, address, auth_method, error FROM pg_hba_file_rules ORDER BY rule_number LIMIT 20;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: valid rules have a null `error`. Inspect every non-null error using `SELECT * FROM pg_hba_file_rules WHERE error IS NOT NULL;`; this view reflects file contents, not necessarily the loaded policy. Redact addresses before sharing logs. Do not edit `pg_hba.conf` or change authentication in this lab.

## 4. Observe OS/storage and runtime usage (3 minutes)

~~~powershell
docker exec $Ch06ContainerId sh -c 'cat /proc/1/comm; ls -ld /var/lib/postgresql/18/docker; df -h /var/lib/postgresql/18/docker'
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker stats --no-stream $Ch06ContainerId
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker inspect --format '{{.Mounts}}' $Ch06ContainerId
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: process name, directory permissions, filesystem usage, one-time CPU/memory sample and mount referencing `pg18_baremetal_ch06_data`.

**Limits of evidence:** Docker Desktop may report a virtual disk rather than physical host storage; these commands do not prove IOPS, latency, power-loss durability or NUMA behavior. Avoid committing unrestricted `docker inspect` output because it can expose the training password.

## 5. Create a synthetic marker and inspect health (4 minutes)

Execute **once** in the newly created disposable database:

~~~powershell
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "CREATE TABLE public.chapter06_marker (id integer PRIMARY KEY, note text NOT NULL);"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "INSERT INTO public.chapter06_marker(id,note) VALUES (1,'persisted');"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT id, note FROM public.chapter06_marker;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT datname, numbackends, xact_commit, xact_rollback, deadlocks FROM pg_stat_database WHERE datname='training_ch06';"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT pg_size_pretty(pg_database_size(current_database())) AS database_size;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: exactly one marker `1 | persisted`, a statistics row, and a small database size. Stats are cumulative and timing-dependent. The table creation is intentionally not idempotent: if it already exists, inspect the target identity and prior data rather than dropping it.

## 6. Optional controlled local stop/start (4 minutes)

**Only after verifying the exact disposable container identity against the saved creation record.** This is an intentionally disruptive operation on a local training instance, not an HA test. Run the preflight below in the **same PowerShell session** that captured the ID and context; otherwise restore those values from independently retained creation evidence, never from a fresh inspection of an unknown same-name container. Stop if any check fails.

~~~powershell
if (-not $Ch06ContainerId -or -not $Ch06DockerContext) { throw 'Missing original Chapter 06 creation evidence' }
if ((docker context show) -ne $Ch06DockerContext) { throw 'Docker context changed' }
if ($LASTEXITCODE -ne 0) { throw 'Docker context inspection failed' }
$actualId = docker inspect --format '{{.Id}}' pg18-baremetal-ch06
if ($LASTEXITCODE -ne 0 -or $actualId -ne $Ch06ContainerId) { throw 'Container identity mismatch' }
$image = docker inspect --format '{{.Config.Image}}' $Ch06ContainerId
$track = docker inspect --format '{{index .Config.Labels "dbre.training.track"}}' $Ch06ContainerId
$lab = docker inspect --format '{{index .Config.Labels "dbre.training.lab"}}' $Ch06ContainerId
$mount = docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql"}}{{.Name}}{{end}}{{end}}' $Ch06ContainerId
if ($LASTEXITCODE -ne 0 -or $image -ne 'postgres:18' -or $track -ne 'postgresql-enterprise' -or $lab -ne 'chapter-06' -or $mount -ne $Ch06VolumeName) { throw 'Chapter 06 ownership, image or mount mismatch' }
~~~

If all checks pass, use the captured full ID rather than a mutable name:

~~~powershell
docker stop --time 60 $Ch06ContainerId
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker ps -a --filter "name=pg18-baremetal-ch06"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker start $Ch06ContainerId
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId pg_isready -U postgres -d training_ch06
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

If the readiness check occurs during startup, wait and retry. Once ready:

~~~powershell
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT id, note FROM public.chapter06_marker;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT pg_postmaster_start_time();"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: marker remains present and the startup time is newer. If observed, this demonstrates persistence across this controlled restart, **not** backup/restore, WAL archive correctness, independent-node failover or measured RPO/RTO. Skip this step if you cannot confirm the lab identity.

## 7. Optional native Linux staging comparison (read-only)

On an **approved non-production Linux staging host only**, inspect the OS and discover the actual PostgreSQL service unit:

~~~bash
hostnamectl
systemctl list-units --type=service --all 'postgresql*'
lsblk -f
df -h
ss -lnt
~~~

If permitted, review `systemctl status <verified-unit>` and `journalctl -u <verified-unit>` for the unit discovered above. Unit names, package layouts and access policies vary. Do **not** restart services, edit kernel settings, open firewalls or guess a service name.

A Docker container cannot validate native systemd integration, physical storage guarantees, Linux limits, real network segmentation, enterprise TLS/identity, or HA/DR.

## 8. Troubleshooting

| Symptom | Check | Safe next step |
|---|---|---|
| Docker daemon unavailable | `docker version` / `docker info` | Start local Docker Engine; confirm Linux mode |
| Container/volume exists | `docker ps -a`, `docker volume ls` | Inspect ownership; never delete blindly |
| Port in use | `Get-NetTCPConnection` | Use a different loopback port consistently |
| Connection refused | `pg_isready` and scoped logs | Wait for startup; inspect initialization errors |
| Auth failure | Database identity, reused volume | Verify credentials/initialization; don't set global trust |
| Marker missing | DB name, volume mount, SQL result | Confirm correct target; avoid overwriting data |
| Config path differs | `SHOW data_directory`, `SHOW config_file` | Trust discovered values, not hard-coded assumptions |
| Unexpected resource use | `docker stats` and host workload | Record evidence; do not blindly tune settings |

## 9. Acceptance and evidence

- [ ] Docker daemon and isolated resource identity confirmed.
- [ ] PostgreSQL version, database identity and primary/standby state recorded.
- [ ] PGDATA, config, HBA and ident paths discovered.
- [ ] `pg_settings` values, source, context and pending restart captured.
- [ ] HBA parser checked without sharing sensitive network data.
- [ ] OS/process/storage and Docker metrics observed with limitations noted.
- [ ] Synthetic marker and database health queries succeeded.
- [ ] Optional restart persistence confirmed, or explicitly skipped.
- [ ] Explain which checks require a real staging Linux host and a separate HA/DR test.
- [ ] Sanitize evidence and obtain independent reviewer approval before changing validation status.

**Publication status:** expected outputs are written examples; no execution evidence has been collected.

## 10. Cleanup and rollback policy

Retain the disposable container and volume for review. Preserve the original context, full container ID, image, labels, volume mount, and post-restart marker result as sanitized evidence; do not record the password-bearing environment configuration. This lab intentionally includes **no destructive cleanup command**. Deleting a named volume destroys lab data and requires a separate manual identity check and approval. For a failed local startup, inspect logs and isolate the issue rather than deleting the volume.

## 11. Official references

- [Official PostgreSQL Docker image](https://hub.docker.com/_/postgres)
- [PostgreSQL 18: Starting the Database Server](https://www.postgresql.org/docs/18/server-start.html)
- [PostgreSQL 18: Configuration File Locations](https://www.postgresql.org/docs/18/runtime-config-file-locations.html)
- [PostgreSQL 18: pg_hba.conf](https://www.postgresql.org/docs/18/auth-pg-hba-conf.html)
- [PostgreSQL 18: pg_settings](https://www.postgresql.org/docs/18/view-pg-settings.html)
- [PostgreSQL 18: Database File Layout](https://www.postgresql.org/docs/18/storage-file-layout.html)
- [PostgreSQL 18: Monitoring Statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
) { throw 'Chapter 06 container identity capture failed' }
$Ch06Image = docker inspect --format '{{.Config.Image}}' $Ch06ContainerId
$Ch06Track = docker inspect --format '{{index .Config.Labels "dbre.training.track"}}' $Ch06ContainerId
$Ch06Lab = docker inspect --format '{{index .Config.Labels "dbre.training.lab"}}' $Ch06ContainerId
$Ch06Mount = docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql"}}{{.Name}}{{end}}{{end}}' $Ch06ContainerId
if ($LASTEXITCODE -ne 0 -or $Ch06Image -ne 'postgres:18' -or $Ch06Track -ne 'postgresql-enterprise' -or $Ch06Lab -ne 'chapter-06' -or $Ch06Mount -ne $Ch06VolumeName) { throw 'Chapter 06 container ownership or mount mismatch' }
~~~

**PowerShell note:** The trailing character on each continued command line is the PowerShell backtick; ensure there are no spaces after it. The container listens only on the host's loopback interface.

~~~powershell
docker ps --filter "name=pg18-baremetal-ch06"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId pg_isready -U postgres -d training_ch06
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker logs --tail 25 $Ch06ContainerId
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: running container and `accepting connections`. Initialization may take a few seconds. If readiness fails, wait briefly and recheck the logs rather than assuming the database is available.

Before every subsequent command block, verify `docker context show` still matches the saved local context; stop on mismatch or inspection failure. Keep the original full container ID throughout.

## 2. Verify identity and role (3 minutes)

~~~powershell
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT current_database(), current_user, version();"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT pg_postmaster_start_time(), pg_is_in_recovery();"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: `training_ch06`, `postgres`, PostgreSQL 18 and `pg_is_in_recovery() = false`. Record actual values; never invent a startup timestamp. Stop on any mismatch before creating the marker. Record the immutable image ID and repository digest from the local image inspection; the major tag alone is not immutable.

## 3. Discover configuration, authentication and restart requirements (4 minutes)

~~~powershell
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SHOW data_directory;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SHOW config_file;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SHOW hba_file;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SHOW ident_file;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT name, setting, unit, source, context, pending_restart FROM pg_settings WHERE name IN ('shared_buffers','max_connections','work_mem','wal_level','fsync','logging_collector') ORDER BY name;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: data directory `/var/lib/postgresql/18/docker` and file paths determined by the image; `pg_settings` shows values and whether restart is pending. A fresh lab normally has `pending_restart = false`. Native Linux package paths can differ: always discover them.

Read-only HBA syntax inspection:

~~~powershell
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT rule_number, type, address, auth_method, error FROM pg_hba_file_rules ORDER BY rule_number LIMIT 20;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: valid rules have a null `error`. Also inspect all rows with non-null error (without LIMIT); this view reflects file contents, not necessarily the loaded policy. Redact addresses before sharing logs. Do not edit `pg_hba.conf` or change authentication in this lab.

## 4. Observe OS/storage and runtime usage (3 minutes)

~~~powershell
docker exec $Ch06ContainerId sh -c 'cat /proc/1/comm; ls -ld /var/lib/postgresql/18/docker; df -h /var/lib/postgresql/18/docker'
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker stats --no-stream $Ch06ContainerId
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker inspect --format '{{.Mounts}}' $Ch06ContainerId
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: process name, directory permissions, filesystem usage, one-time CPU/memory sample and mount referencing `pg18_baremetal_ch06_data`.

**Limits of evidence:** Docker Desktop may report a virtual disk rather than physical host storage; these commands do not prove IOPS, latency, power-loss durability or NUMA behavior. Avoid committing unrestricted `docker inspect` output because it can expose the training password.

## 5. Create a synthetic marker and inspect health (4 minutes)

Execute **once** in the newly created disposable database:

~~~powershell
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "CREATE TABLE public.chapter06_marker (id integer PRIMARY KEY, note text NOT NULL);"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "INSERT INTO public.chapter06_marker(id,note) VALUES (1,'persisted');"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT id, note FROM public.chapter06_marker;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT datname, numbackends, xact_commit, xact_rollback, deadlocks FROM pg_stat_database WHERE datname='training_ch06';"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT pg_size_pretty(pg_database_size(current_database())) AS database_size;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: exactly one marker `1 | persisted`, a statistics row, and a small database size. Stats are cumulative and timing-dependent. The table creation is intentionally not idempotent: if it already exists, inspect the target identity and prior data rather than dropping it.

## 6. Optional controlled local stop/start (4 minutes)

**Only after verifying the exact disposable container identity against the saved creation record.** This is an intentionally disruptive operation on a local training instance, not an HA test. Run the preflight below in the **same PowerShell session** that captured the ID and context; otherwise restore those values from independently retained creation evidence, never from a fresh inspection of an unknown same-name container. Stop if any check fails.

~~~powershell
if (-not $Ch06ContainerId -or -not $Ch06DockerContext) { throw 'Missing original Chapter 06 creation evidence' }
if ((docker context show) -ne $Ch06DockerContext) { throw 'Docker context changed' }
if ($LASTEXITCODE -ne 0) { throw 'Docker context inspection failed' }
$actualId = docker inspect --format '{{.Id}}' pg18-baremetal-ch06
if ($LASTEXITCODE -ne 0 -or $actualId -ne $Ch06ContainerId) { throw 'Container identity mismatch' }
$image = docker inspect --format '{{.Config.Image}}' $Ch06ContainerId
$track = docker inspect --format '{{index .Config.Labels "dbre.training.track"}}' $Ch06ContainerId
$lab = docker inspect --format '{{index .Config.Labels "dbre.training.lab"}}' $Ch06ContainerId
$mount = docker inspect --format '{{range .Mounts}}{{if eq .Destination "/var/lib/postgresql"}}{{.Name}}{{end}}{{end}}' $Ch06ContainerId
if ($LASTEXITCODE -ne 0 -or $image -ne 'postgres:18' -or $track -ne 'postgresql-enterprise' -or $lab -ne 'chapter-06' -or $mount -ne $Ch06VolumeName) { throw 'Chapter 06 ownership, image or mount mismatch' }
~~~

If all checks pass, use the captured full ID rather than a mutable name:

~~~powershell
docker stop --time 60 $Ch06ContainerId
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker ps -a --filter "name=pg18-baremetal-ch06"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker start $Ch06ContainerId
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId pg_isready -U postgres -d training_ch06
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

If the readiness check occurs during startup, wait and retry. Once ready:

~~~powershell
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT id, note FROM public.chapter06_marker;"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
docker exec $Ch06ContainerId psql -X -v ON_ERROR_STOP=1 -U postgres -d training_ch06 -c "SELECT pg_postmaster_start_time();"
if ($LASTEXITCODE -ne 0) { throw 'Docker command failed; stop and investigate' }
~~~

Expected: marker remains present and the startup time is newer. If observed, this demonstrates persistence across this controlled restart, **not** backup/restore, WAL archive correctness, independent-node failover or measured RPO/RTO. Skip this step if you cannot confirm the lab identity.

## 7. Optional native Linux staging comparison (read-only)

On an **approved non-production Linux staging host only**, inspect the OS and discover the actual PostgreSQL service unit:

~~~bash
hostnamectl
systemctl list-units --type=service --all 'postgresql*'
lsblk -f
df -h
ss -lnt
~~~

If permitted, review `systemctl status <verified-unit>` and `journalctl -u <verified-unit>` for the unit discovered above. Unit names, package layouts and access policies vary. Do **not** restart services, edit kernel settings, open firewalls or guess a service name.

A Docker container cannot validate native systemd integration, physical storage guarantees, Linux limits, real network segmentation, enterprise TLS/identity, or HA/DR.

## 8. Troubleshooting

| Symptom | Check | Safe next step |
|---|---|---|
| Docker daemon unavailable | `docker version` / `docker info` | Start local Docker Engine; confirm Linux mode |
| Container/volume exists | `docker ps -a`, `docker volume ls` | Inspect ownership; never delete blindly |
| Port in use | `Get-NetTCPConnection` | Use a different loopback port consistently |
| Connection refused | `pg_isready` and scoped logs | Wait for startup; inspect initialization errors |
| Auth failure | Database identity, reused volume | Verify credentials/initialization; don't set global trust |
| Marker missing | DB name, volume mount, SQL result | Confirm correct target; avoid overwriting data |
| Config path differs | `SHOW data_directory`, `SHOW config_file` | Trust discovered values, not hard-coded assumptions |
| Unexpected resource use | `docker stats` and host workload | Record evidence; do not blindly tune settings |

## 9. Acceptance and evidence

- [ ] Docker daemon and isolated resource identity confirmed.
- [ ] PostgreSQL version, database identity and primary/standby state recorded.
- [ ] PGDATA, config, HBA and ident paths discovered.
- [ ] `pg_settings` values, source, context and pending restart captured.
- [ ] HBA parser checked without sharing sensitive network data.
- [ ] OS/process/storage and Docker metrics observed with limitations noted.
- [ ] Synthetic marker and database health queries succeeded.
- [ ] Optional restart persistence confirmed, or explicitly skipped.
- [ ] Explain which checks require a real staging Linux host and a separate HA/DR test.
- [ ] Sanitize evidence and obtain independent reviewer approval before changing validation status.

**Publication status:** expected outputs are written examples; no execution evidence has been collected.

## 10. Cleanup and rollback policy

Retain the disposable container and volume for review. Preserve the original context, full container ID, image, labels, volume mount, and post-restart marker result as sanitized evidence; do not record the password-bearing environment configuration. This lab intentionally includes **no destructive cleanup command**. Deleting a named volume destroys lab data and requires a separate manual identity check and approval. For a failed local startup, inspect logs and isolate the issue rather than deleting the volume.

## 11. Official references

- [Official PostgreSQL Docker image](https://hub.docker.com/_/postgres)
- [PostgreSQL 18: Starting the Database Server](https://www.postgresql.org/docs/18/server-start.html)
- [PostgreSQL 18: Configuration File Locations](https://www.postgresql.org/docs/18/runtime-config-file-locations.html)
- [PostgreSQL 18: pg_hba.conf](https://www.postgresql.org/docs/18/auth-pg-hba-conf.html)
- [PostgreSQL 18: pg_settings](https://www.postgresql.org/docs/18/view-pg-settings.html)
- [PostgreSQL 18: Database File Layout](https://www.postgresql.org/docs/18/storage-file-layout.html)
- [PostgreSQL 18: Monitoring Statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
