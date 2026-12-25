# Lab 003 — Linux, Network and Storage Readiness

[Chapter 003](../chapters/003-linux-networking-and-storage-prerequisites.md)

## Objective and scope

Create a read-only readiness record for an existing PostgreSQL lab. Reference PostgreSQL 18 on Linux; record exact versions.

Use an authorized client login and, for self-managed deployment, authorized server-host access. Do not confuse client-host output with database-host output. Managed-service learners replace host-only checks with provider telemetry and record unavailable fields.

No package installation, sysctl changes, service restarts, permission changes, port scanning, storage benchmarking or database writes are required.

## 1. Prepare the evidence directory

From the repository root:

~~~bash
umask 077
mkdir -p evidence && mkdir -m 700 evidence/chapter003
~~~

Use a fresh private evidence directory; if it already exists, stop and choose a fresh path, adjusting the report location. Do not overwrite evidence from an earlier run. Use Chapter 001's connection parameters and credential handling. Record client host, database endpoint, database host/container identity and UTC time in evidence/chapter003/readiness.md.

## 2. Inspect the Linux server

On the authorized server host:

~~~bash
date -u
uname -srmo
cat /etc/os-release
nproc
free -h
vmstat 1 5
~~~

Save relevant results, excluding sensitive metadata not needed for handover.

Expected: an identified OS/kernel, visible CPU count, memory report and interval activity. Explain why these do not automatically prove PostgreSQL's effective resource limits.

Find the actual service or container. For systemd, inspect the confirmed instance unit's MainPID and limits as shown in the chapter. Read the corresponding process limits/cgroup. Never use a guessed PID or a wrapper unit as proof.

For a container, record configured CPU/memory limits, current usage and OOM/throttling events from the actual runtime or cgroup. Do not modify them.

## 3. Verify the connection path

From the lab client:

For the examples below, use Chapter 001's approved credentials and explicit connection parameters: one known `PGHOST`, `PGPORT`, `PGDATABASE` (a plain database name, not a connection URI), and `PGUSER`. Check whether `PGHOSTADDR` or `PGSERVICE` is set before proceeding: a host address can redirect the actual TCP connection even when a hostname is supplied; a service profile can add other connection parameters. The simple example assumes neither is in use. If your deployment requires one, review its approved effective configuration (including TLS) instead of discarding it or printing the environment. Never weaken TLS or change an application connection configuration for this exercise.

~~~bash
pg_isready -h "$PGHOST" -p "$PGPORT" -d "$PGDATABASE" -U "$PGUSER" -t 5
PGCONNECT_TIMEOUT=5 psql -X -w -v ON_ERROR_STOP=1 \
  -h "$PGHOST" -p "$PGPORT" -d "$PGDATABASE" -U "$PGUSER" \
  -c "SET statement_timeout = '5s'; SET lock_timeout = '1s';" \
  -c "SELECT current_database(), session_user, current_user, inet_server_addr(), inet_server_port(), pg_is_in_recovery();" \
  -c "SELECT ssl, version, cipher FROM pg_catalog.pg_stat_ssl WHERE pid = pg_backend_pid();"
~~~

Expected: readiness returns 0, authenticated SQL returns the intended database, session and effective role, address/port and expected recovery state. A null server address can represent a Unix socket. Record TLS status of this SQL connection and compare with the approved client verification policy, recognizing that server-side TLS evidence does not prove client certificate/hostname verification or protection of every proxy hop.

For a TCP hostname, inspect name resolution with `timeout 5s getent ahosts "$PGHOST"`; do not use it for a socket directory. On the server host, confirm the expected listener using ss -ltn. For socket connectivity use ss -lx and the configured socket directory.

Record each layer separately: resolution, listener/reachability, authentication and successful SQL.

## 4. Deliberate client-configuration mismatch

This optional exercise changes only one client attempt. On the disposable Linux lab client, first check for a listener on port 1. Skip the exercise if the check fails, reports any warning or lists a listener. Some restricted hosts print a netlink permission warning even when ss exits with status zero. The subshell removes inherited host-address and service-profile overrides so the deliberate probe stays on loopback. It also avoids supplying a password or password-file credential to the intentionally invalid endpoint. It does not modify the shell's original configuration or any server setting.

~~~bash
(
  listeners=$(ss -H -ltn 'sport = :1' 2>&1) || { echo 'SKIP: listener check failed' >&2; exit 3; }
  if [[ -n "$listeners" ]]; then
    echo 'SKIP: listener present or inspection incomplete' >&2
    exit 3
  fi
  unset PGHOSTADDR PGSERVICE PGSERVICEFILE PGPASSWORD
  umask 077
  empty_pass=$(mktemp) || exit 1
  trap 'rm -f -- "$empty_pass"' EXIT
  rc=0
  PGPASSFILE="$empty_pass" pg_isready -h 127.0.0.1 -p 1 -d postgres -U chapter003_probe -t 2 || rc=$?
  printf 'Readiness exit code: %s\n' "$rc"
  test "$rc" -eq 2
)
~~~

Expected on the selected lab client: no response and exit status 2. The wrapper exits 3 before probing when inspection is inconclusive. If pg_isready itself reports 3, no valid attempt was made. Neither qualifies as a successful negative test. If a listener appears, stop and record it; do not classify it as a database failure or modify it.

Run the correct endpoint probe again:

~~~bash
pg_isready -h "$PGHOST" -p "$PGPORT" -d "$PGDATABASE" -U "$PGUSER" -t 5
~~~

Expected: readiness returns 0. Repeat the authenticated probe from step 3 if needed. Explain why an incorrect client port can fail while the intended database remains available. Do not edit the server listener or firewall.

## 5. Map paths to storage

Using an authorized settings reader:

~~~sql
SELECT name, setting
FROM pg_settings
WHERE name IN ('data_directory','config_file','hba_file')
ORDER BY name;

SELECT spcname, pg_tablespace_location(oid) AS tablespace_path
FROM pg_catalog.pg_tablespace
WHERE spcname NOT IN ('pg_default', 'pg_global')
ORDER BY spcname;
~~~

On the actual self-managed host, substitute the confirmed data path into:

~~~bash
(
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
)
~~~

Require status 0 before continuing. A later successful command could otherwise hide an earlier failure. Inspect mount options only in a private session and redact sensitive values.

If the data path is verified, resolve `pg_wal` with `realpath -e -- "$PG_LAB_DATA_PATH/pg_wal"`. Resolve each authorized user tablespace path independently in the database mount namespace. Repeat the mount/capacity/ownership checks for each resolved path and compare the actual mount identity with the approved inventory. Stop and escalate on missing or unexpected mount mappings. Avoid reading full configuration files that may contain credentials.

Expected: actual mounts, byte/inode headroom and directory ownership identified. If intended separate storage maps to the root filesystem, treat this as a readiness gap. Do not mount or move files during inspection.

Optional, when already installed:

~~~bash
iostat -xz 1 5
~~~

If the output has CPU samples and device headers but no device rows, record device latency as unknown. The `-z` option suppresses idle devices. Repeat without `-z` and check whether the host exposes the relevant device counters. Do not infer zero latency from an empty table.

Record the observed interval and device mapping. An idle interval cannot certify storage performance under workload.

## 6. Produce the readiness report

| Area | Evidence | Interpretation | Owner/action |
|---|---|---|---|
| OS/kernel and PostgreSQL version | | | |
| Host versus container boundary | | | |
| Actual service/process identity | | | |
| CPU and effective limit | | | |
| Memory limit, demand and OOM evidence | | | |
| Process/file descriptor limits | | | |
| DNS/listener/authenticated SQL/TLS evidence | | | |
| Data/WAL/tablespace mount mapping | | | |
| Bytes, inodes and growth monitoring | | | |
| Storage durability/provider guarantees | | | |
| Time synchronization | | | |
| Permissions and security boundary | | | |

Use “unknown — named owner and due date” when evidence is unavailable. Capacity headroom under workload must remain unqualified until load/capacity testing is performed.

## 7. Cleanup and acceptance

Close psql sessions and clear PG_LAB_DATA_PATH if introduced only for this exercise. Restore any prior shell connection settings. No server-side changes need rollback.

Pass when:

- Evidence identifies the correct database host rather than only the client.
- CPU/memory observations are distinguished from effective service limits.
- Endpoint checks distinguish readiness from authentication.
- The deliberate wrong-port failure is explained without changing the server; if safely skipped, record the reason and explain the expected outcome.
- Storage paths map to actual mounts and include inode/WAL considerations.
- Unknowns are assigned rather than reported as healthy.
- No production resources, settings or files were modified.

**Troubleshooting:** access denied → record authorization boundary; missing command → approved alternative or owned gap; unknown service unit → runtime discovery; unexpected mount → stop and escalate; wrong-port success → unexpected listener, not a lab pass.

**Evidence:** readiness.md plus timestamped command results. Reading the lab alone is not execution verification.

[Return to Chapter 003](../chapters/003-linux-networking-and-storage-prerequisites.md) · [Course index](../README.md)
