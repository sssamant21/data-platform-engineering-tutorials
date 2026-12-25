# 003 — Linux, Networking and Storage Prerequisites

[Master plan](../MASTER-PLAN.md) · [Previous chapter](002-architecture-processes-memory-storage-and-wal.md) · [Hands-on lab](../labs/003-linux-network-storage-readiness-lab.md)

## 1. Operational problem and objectives

A database can have sensible PostgreSQL settings yet fail because its service sees a smaller memory limit than the host, its data volume did not mount, its endpoint resolves incorrectly or its storage cannot sustain WAL flushes.

DBRE and SRE teams must verify the environment PostgreSQL actually uses. This chapter teaches a read-only prerequisite review rather than prescribing universal Linux tuning values.

**Reference:** PostgreSQL 18 on Linux. Record the exact distribution, kernel, PostgreSQL version and deployment type.  
**Audience:** DBRE/SRE only.  
**Prerequisites:** Chapters 001–002, an existing lab instance and authorized host access where available.  
**Effort:** approximately 60–90 minutes including the lab.

After the lab you should be able to map a database to its host or container resource boundary, confirm paths and mounts, distinguish network failures from authentication failures and produce an owned readiness gap list.

## 2. Deployment boundaries

| Deployment | Evidence available | Responsibility |
|---|---|---|
| Linux VM or bare metal | Host tools, service unit, process limits and mounts | Review the actual service host |
| Container | Container configuration, cgroups and mounted volumes | Check both container limits and backing host/storage |
| Kubernetes | Pod resources, node, PVC and operator configuration | Coordinate with platform owners; do not change operator-managed state directly |
| Managed PostgreSQL | SQL and provider telemetry/configuration | Replace inaccessible host checks with provider evidence |

Your laptop's free memory, filesystem or clock is not evidence about a remote database host. A WSL terminal is a useful Linux client, but its measurements describe WSL unless you connect to the server host.

## 3. Host and service identity

Capture a UTC timestamp and identify the host:

~~~bash
date -u
uname -srmo
cat /etc/os-release
hostname
~~~

Verify the PostgreSQL service unit instead of assuming its name:

~~~bash
systemctl list-units --type=service --all 'postgresql*'
~~~

Package layouts can have a wrapper unit and one or more instance units. A wrapper appearing active does not prove that your particular database instance is running.

For the confirmed instance unit:

~~~bash
PG_LAB_UNIT='postgresql@18-main.service'
systemctl show "$PG_LAB_UNIT" \
  -p ActiveState -p SubState -p MainPID -p User -p ControlGroup \
  -p MemoryMax -p TasksMax -p LimitNOFILE -p LimitNOFILESoft
~~~

The name above is an example, not a portable default. If the instance is supervised by an operator or container runtime, use that runtime's identity and configuration instead. Do not start or restart a service during prerequisite collection.

## 4. CPU, memory and process limits

~~~bash
nproc
free -h
vmstat 1 5
~~~

nproc describes processing capacity visible to the command; service affinity and cgroup quota can impose additional restrictions. free describes memory available in its execution context and may not reveal a container's hard limit.

In vmstat, inspect runnable work, swap activity, CPU composition and trends. The CPU and activity rates in the first report generally cover activity since boot; memory and process fields are instantaneous. Subsequent interval reports are better for the short observation window. Load average is not CPU utilization.

Inspect the actual service process when authorized:

~~~bash
cat /proc/CONFIRMED_POSTMASTER_PID/limits
cat /proc/CONFIRMED_POSTMASTER_PID/cgroup
~~~

Replace the placeholder with the verified server PID. A shell's ulimit does not prove the already running service's limits. File descriptor limits, process/task limits and memory budgets should reflect the topology and concurrency.

For cgroup v2, the service's resolved cgroup directory can expose:

| File | Interpretation |
|---|---|
| memory.current | Current charged memory of the cgroup and its descendants; not simply PostgreSQL process RSS |
| memory.max | Configured memory ceiling; max means no limit at this level |
| memory.events | Hierarchical events including high/max boundary events and OOM/kill counters; compare deltas, not lifetime totals |
| cpu.max | CPU time quota and period in microseconds; max means unlimited at this level |
| cpu.stat | CPU usage and throttling counters |
| pids.max | Task ceiling (includes threads), not a database-connection limit |

Check the actual path and any ancestor constraints; do not assume /sys/fs/cgroup describes the server's leaf group. cgroup v1 has different interfaces. Resolve the service's cgroup in the actual host/container mount namespace using the confirmed PID or ControlGroup; verify the cgroup2 mount before interpreting files. Sample the counters at two known timestamps.

**Worked example:** `cpu.max` of `200000 100000` permits an aggregate average budget of two CPU cores under that quota, not necessarily two dedicated cores; a parent quota or restricted CPU affinity may reduce available CPU. A `memory.max` of `8589934592` means 8 GiB at that level, not a recommended PostgreSQL heap/buffer allocation. If the host has 64 GiB, tune and test against the actual effective service boundary, leaving room for PostgreSQL processes, cache and other charged memory. Rising `oom_kill` or throttling counts warrant correlation with the service latency window.

PostgreSQL uses shared memory and other OS resources. Consult the selected version's kernel-resource guidance if startup fails. Do not copy historical semaphore or shared-memory sysctl formulas without matching the OS and PostgreSQL memory implementation.

The Linux OOM killer can terminate PostgreSQL processes. Diagnose kernel/cgroup events and workload demand together; changing PostgreSQL memory values alone may not address the resource boundary.

## 5. Network path and connection layers

Troubleshoot in layers:

1. Client connection parameters and intended endpoint.
2. DNS resolution.
3. Route, network policy and server reachability.
4. Listener and port.
5. TLS, authentication and database access.
6. Actual application request.

From the client, using explicit lab values:

For the examples below, use Chapter 001's approved credentials and explicit connection parameters: one known `PGHOST`, `PGPORT`, `PGDATABASE` (a plain database name, not a connection URI), and `PGUSER`. Check whether `PGHOSTADDR` or `PGSERVICE` is set before proceeding: a host address can redirect the actual TCP connection even when a hostname is supplied; a service profile can add other connection parameters. The simple example assumes neither is in use. If your deployment requires one, review its approved effective configuration (including TLS) instead of discarding it or printing the environment. Never weaken TLS or change an application connection configuration for this exercise.

For a TCP hostname only, run `timeout 5s getent ahosts "$PGHOST"` and record the result (exit 124 indicates the utility exceeded the wrapper timeout). Skip this name-resolution check for a Unix-domain socket path. Run the readiness probe and authenticated SQL separately:

~~~bash
pg_isready -h "$PGHOST" -p "$PGPORT" -d "$PGDATABASE" -U "$PGUSER" -t 5
PGCONNECT_TIMEOUT=5 psql -X -w -v ON_ERROR_STOP=1 \
  -h "$PGHOST" -p "$PGPORT" -d "$PGDATABASE" -U "$PGUSER" \
  -c "SET statement_timeout = '5s'; SET lock_timeout = '1s';" \
  -c "SELECT current_database(), session_user, current_user, inet_server_addr(), inet_server_port(), pg_is_in_recovery();" \
  -c "SELECT ssl, version, cipher FROM pg_catalog.pg_stat_ssl WHERE pid = pg_backend_pid();"
~~~

The readiness check does not prove successful authentication; exit 0 means accepting, 1 rejecting, 2 no response and 3 no attempt. A refused connection and a timeout suggest different classes of problem; retain the exact error. The authenticated probe records both role identities and the recovery state; compare with the expected endpoint/topology. `-w` uses the approved existing credential mechanism and fails instead of waiting for a password prompt. If an interactive credential prompt is explicitly required, use the organization's approved authenticated workflow. Connection timeout bounds each connection attempt, not necessarily DNS resolution or an entire multi-address operation; observe the client-side time budget as well.

On the authorized server host:

~~~bash
ss -ltn
ss -lx
~~~

TCP listeners and Unix sockets are different paths. Match the expected address and port. Process identity details can require additional privileges. Check stderr even on exit 0. A netlink permission warning can leave the socket list incomplete. Confirm listeners from the authorized host namespace before concluding a port is free.

PostgreSQL listen_addresses controls the addresses on which the server accepts TCP connection attempts; pg_hba.conf controls client authentication according to connection type, database, user and address. A listening socket is not evidence that a role can authenticate or that the application can execute its workload. Firewalls, cloud rules and Kubernetes policies are separate layers. Do not widen listeners or set trust authentication as a diagnostic shortcut.

Production clients should use the approved TLS verification policy (typically `sslmode=verify-full` for TCP when server identity verification is required), trusted CA and correct hostname. Certificate validation failures are evidence about the security/identity path, not justification to disable verification. `pg_stat_ssl.ssl = true` for the diagnostic session is evidence of TLS on the connection PostgreSQL observes, not proof that the client verified the certificate/hostname or that every hop through a proxy is encrypted. A false value is not unexpected for a Unix-domain socket and does not rule out another protection mechanism such as GSS encryption. Verify the actual client configuration and each hop separately.

## 6. Storage paths, capacity and durability

An authorized settings reader can collect paths:

~~~sql
SELECT name, setting
FROM pg_settings
WHERE name IN ('data_directory','config_file','hba_file')
ORDER BY name;

-- User-defined tablespaces: confirm authorization and protect path metadata.
SELECT spcname, pg_tablespace_location(oid) AS tablespace_path
FROM pg_catalog.pg_tablespace
WHERE spcname NOT IN ('pg_default', 'pg_global')
ORDER BY spcname;
~~~

Confirm the server path and namespace before inspecting it. PostgreSQL configuration may live outside the data directory.

Use a dedicated Bash shell on a self-managed lab host. Compare the reported mount target and source with the expected volume **before declaring storage ready**. A missing data mount can leave an ordinary directory on the root filesystem, so a successful `findmnt -T` can report the wrong backing device. Inspect mount options privately when needed and redact sensitive values.

~~~bash
PG_LAB_DATA_PATH='/actual/server/data/path'
# Resolve on the database host/in the database mount namespace.
if PG_LAB_DATA_PATH=$(realpath -e -- "$PG_LAB_DATA_PATH") &&
   [ -d "$PG_LAB_DATA_PATH" ]; then
  findmnt -T "$PG_LAB_DATA_PATH" -o TARGET,SOURCE,FSTYPE || exit $?
  df -hT -- "$PG_LAB_DATA_PATH" || exit $?
  df -i -- "$PG_LAB_DATA_PATH" || exit $?
  ls -ld -- "$PG_LAB_DATA_PATH" || exit $?
else
  printf '%s\n' 'Data path missing or inaccessible; stop and escalate.' >&2
  exit 1
fi
~~~

Replace the path before running and stop on any missing/inaccessible path or unsuccessful mount check. Resolve `pg_wal` beneath the confirmed data directory with `realpath -e -- "$PG_LAB_DATA_PATH/pg_wal"`; resolve each approved user tablespace path in the same mount namespace. Repeat the mount and capacity commands for each resolved path. Compare actual mount target, source, filesystem and volume identity with the deployment inventory: an intended separate volume can silently appear on the parent filesystem when its mount is missing. A successful `df` alone does not confirm the expected volume.

Review byte capacity, inode availability (where the filesystem exposes meaningful inode statistics), mount options, ownership and the storage class's latency/IOPS/throughput characteristics. A volume with enough free bytes can still constrain throughput. Database size functions do not measure free storage.

If available, collect interval I/O:

~~~bash
iostat -xz 1 5
~~~

Ignore the initial since-boot report when interpreting interval behavior. Device mapping, queueing, await, IOPS and throughput must be correlated with PostgreSQL and provider telemetry. Percent utilization alone is not a universal saturation test for modern devices.

Storage must honor durability operations and the required power-loss guarantees. Do not disable fsync or weaken storage flush behavior to improve a benchmark. Backups require their own destination and failure-domain review; a directory on the same failing volume is not isolation.

Synthetic write benchmarks are outside this read-only check. Run them only on disposable test storage with an explicit workload and cleanup plan.

## 7. Time and security prerequisites

Collect clock evidence on the server and client:

~~~bash
date -u
~~~

On a system using systemd time services, timedatectl status provides additional information. Other platforms may use chrony or provider-managed time synchronization. Record the actual time source and observed synchronization evidence.

Clock consistency supports incident correlation, certificate validity and authentication workflows. It does not itself prove database recovery correctness.

The PostgreSQL OS account, database roles and automation identities have different scopes. Validate data-directory ownership and service identity without recursively changing permissions. Review SELinux/AppArmor or provider access failures with the platform/security owner rather than disabling enforcement.

## 8. Production procedure, monitoring and recovery

**Prechecks:** confirm the database target, host identity, authorized access, resource boundary and maintenance restrictions.

**Collection:** bounded read-only commands, no recursive filesystem scans, no benchmark writes and no credential exports. Save only necessary evidence in a private directory (umask 077); redact sensitive endpoints, paths and account details before sharing. If a tool is absent, record the gap; do not install packages during incident collection without the normal change procedure.

**Stop conditions:** wrong host, missing mount, wrong data path, unsupported namespace or access failure. Record evidence and escalate to the responsible owner.

**Verification:** compare SQL identity with host/container identity and attach timestamps. Persistent settings are not changed by this chapter, so closing sessions is sufficient rollback.

| Signal | Operational action |
|---|---|
| Shrinking free space or inodes | Forecast exhaustion time and respond before capacity is reached |
| OOM events or sustained memory pressure | Correlate workload, service limits and headroom |
| CPU throttling with service latency | Check quota, concurrency and workload |
| Storage latency/queue growth | Correlate database waits and device/provider limits |
| Endpoint failures | Separate DNS, listener, policy, TLS and authentication |
| Clock drift or sync loss | Engage platform owner and preserve time-window context |

Choose alert windows and thresholds from the service objective and measured environment. Do not label prerequisites “passed” from one idle sample.

## 9. Troubleshooting and acceptance

| Symptom | Safe next step |
|---|---|
| Host has memory; container OOMs | Inspect effective cgroup limits and events |
| Service active; SQL unavailable | Verify instance unit, listener and logs |
| Intended data disk looks unused | Map the actual data path to its mount |
| Free bytes available; writes fail | Check inodes, quotas, permissions and exact database error |
| Local socket works; remote TCP fails | Check listener, route/policy and authentication layers |
| Tools missing | Use approved equivalent telemetry and record limitation |
| Provider hides host resources | Attach provider configuration/metrics and responsibility boundary |

Complete the [readiness lab](../labs/003-linux-network-storage-readiness-lab.md). Passing requires an evidence-backed inventory and assigned gaps; full load qualification comes later.



## 10. Official references

- [PostgreSQL password-file permissions and selection](https://www.postgresql.org/docs/18/libpq-pgpass.html)

- [PostgreSQL 18 kernel resources](https://www.postgresql.org/docs/18/kernel-resources.html)
- [Connections and authentication settings](https://www.postgresql.org/docs/18/runtime-config-connection.html)
- [Cluster creation and ownership](https://www.postgresql.org/docs/18/creating-cluster.html)
- [Storage reliability](https://www.postgresql.org/docs/18/wal-reliability.html)
- [Monitoring disk usage](https://www.postgresql.org/docs/18/diskusage.html)
- [Linux cgroup v2](https://www.kernel.org/doc/html/latest/admin-guide/cgroup-v2.html)
- [PostgreSQL 18 libpq connection parameters](https://www.postgresql.org/docs/18/libpq-connect.html)
- [PostgreSQL 18 connection environment variables](https://www.postgresql.org/docs/18/libpq-envars.html)
- [PostgreSQL 18 readiness probe](https://www.postgresql.org/docs/18/app-pg-isready.html)
- [PostgreSQL 18 activity and TLS statistics](https://www.postgresql.org/docs/18/monitoring-stats.html)
- [PostgreSQL 18 tablespace and system information functions](https://www.postgresql.org/docs/18/functions-info.html)
- [systemd resource controls](https://www.freedesktop.org/software/systemd/man/latest/systemd.resource-control.html)
- [Linux ss manual](https://manpages.debian.org/trixie/iproute2/ss.8.en.html)
- [Linux findmnt manual](https://manpages.debian.org/trixie/util-linux/findmnt.8.en.html)

### Additional primary sources

- [PostgreSQL 18 · pg_is_in_recovery](https://www.postgresql.org/docs/18/functions-admin.html)
- [PostgreSQL 18 · pg_default, pg_global](https://www.postgresql.org/docs/18/storage-file-layout.html)
- [PostgreSQL 18 · `config_file`, `data_directory`](https://www.postgresql.org/docs/18/runtime-config-file-locations.html#GUC-CONFIG-FILE)
- [PostgreSQL 18 · `lock_timeout`, `statement_timeout`](https://www.postgresql.org/docs/18/runtime-config-client.html#GUC-LOCK-TIMEOUT)
- [PostgreSQL 18 · `ON_ERROR_STOP`](https://www.postgresql.org/docs/18/app-psql.html)
- [vmstat sampling](https://manpages.debian.org/trixie/procps/vmstat.8.en.html)
- [iostat sampling and device statistics](https://manpages.debian.org/trixie/sysstat/iostat.1.en.html)
- [free and available memory](https://manpages.debian.org/trixie/procps/free.1.en.html)
- [Host resolution through NSS](https://manpages.debian.org/trixie/manpages/getent.1.en.html)
- [nproc and available processing units](https://manpages.debian.org/trixie/coreutils/nproc.1.en.html)

[Previous · 002](002-architecture-processes-memory-storage-and-wal.md) · [Course index](../README.md) · [Lab 003](../labs/003-linux-network-storage-readiness-lab.md) · [Next · 004 — Build a Reproducible PostgreSQL Operations Lab](004-build-a-reproducible-postgresql-operations-lab.md)
