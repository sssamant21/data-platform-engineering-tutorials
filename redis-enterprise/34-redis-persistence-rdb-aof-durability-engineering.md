# Chapter 34 — Redis Persistence: RDB, AOF & Durability Engineering

[← Previous · 33](33-redis-streams-reliability-retry-dlq-recovery-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 35 →](35-redis-replication-high-availability-failover-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 4 — Messaging, Persistence, HA & Geo\
**Level:** Intermediate → Production Redis Durability Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Persistence discovery, RDB snapshots, AOF behavior, fsync
policy analysis, restart recovery, durability-window testing,
persistence latency, fork/copy-on-write analysis, AOF rewrite, storage
capacity, failure injection, observability, troubleshooting, runbooks,
and production acceptance

------------------------------------------------------------------------

# 1. Objective

Redis is primarily an in-memory data platform.

Persistence determines how Redis state is represented on durable storage
and what can be recovered after a process or host restart.

A simplified durability path is:

``` text
Application
    |
    v
Redis memory
    |
    +--> RDB snapshot
    |
    +--> AOF
    |
    v
Durable storage
```

Persistence is not the same as:

``` text
replication
high availability
backup
disaster recovery
```

By the end, you should be able to:

-   Explain Redis persistence.
-   Explain RDB snapshots.
-   Explain AOF.
-   Compare RDB and AOF.
-   Understand fsync policy tradeoffs.
-   Estimate durability windows.
-   Validate restart recovery.
-   Understand persistence I/O.
-   Understand fork and copy-on-write pressure.
-   Understand AOF rewrite behavior.
-   Monitor persistence health.
-   Estimate storage capacity.
-   Distinguish persistence from backup.
-   Inject persistence failures safely.
-   Troubleshoot persistence incidents.
-   Build production runbooks and acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

Persistence is a durability mechanism.

It does not replace:

``` text
replication
high availability
backup
off-site protection
disaster recovery testing
```

A production Redis design must decide separately:

``` text
How much data loss is acceptable?
How quickly must Redis recover?
What happens if one node fails?
What happens if the entire deployment is lost?
How is historical data restored?
```

------------------------------------------------------------------------

# Part 1 --- Durability Vocabulary

## 3. Persistence

Persistence writes Redis state to durable storage so it can potentially
be recovered after restart.

------------------------------------------------------------------------

## 4. Replication

Replication copies state to other Redis nodes.

It improves availability/redundancy but can replicate logical mistakes
as well.

------------------------------------------------------------------------

## 5. High Availability

HA detects failures and restores service through topology/failover
mechanisms.

HA does not automatically provide historical recovery.

------------------------------------------------------------------------

## 6. Backup

A backup is a recoverable copy retained independently according to a
backup policy.

Backup protects against scenarios such as:

``` text
operator deletion
application corruption
logical mistakes
site loss
```

depending on architecture.

------------------------------------------------------------------------

# Part 2 --- Redis Persistence Modes

## 7. Main Mechanisms

Start with the product and database type.

| Deployment | Persistence choices to verify |
| --- | --- |
| Redis Software, standard database | None, AOF with fsync every write or every second, or snapshots every 1, 6 or 12 hours |
| Redis Software, Active-Active | AOF is the supported persistence mechanism. Snapshot persistence is unsupported. |
| Standalone Redis Open Source | RDB, AOF, both, or neither. Inspect startup configuration and runtime state. |

In Redis Software, inspect **Databases → selected database → Configuration → Durability** with read access. Record the version, database ID, replication and persistence policy. With replication, persistence normally runs on replicas. Check for dual persistence and identify the actual writing shards before investigating storage. Auto Tiering flash alone provides no restart guarantee.

All server configuration examples and background commands below target **standalone Redis Open Source**. For Redis Software use supported management views, shard telemetry and approved platform procedures.

------------------------------------------------------------------------

# Part 3 --- RDB

## 8. Snapshot Model

RDB creates a point-in-time snapshot representation of the Redis
dataset.

Conceptually:

``` text
memory state
    |
    v
snapshot operation
    |
    v
RDB file
```

------------------------------------------------------------------------

# Part 4 --- RDB Advantages

## 9. Characteristics

RDB can provide:

``` text
compact point-in-time representation
efficient restart/loading characteristics
backup-friendly snapshot artifact
lower continuous write amplification than append-every-write logging
```

Exact behavior depends on workload and version.

------------------------------------------------------------------------

# Part 5 --- RDB Durability Window

## 10. Snapshot Gap

A background RDB save captures the dataset as of the fork. Suppose the child starts at 12:00, finishes at 12:02 and Redis crashes at 12:05. If this is the newest usable artifact, five minutes of changes are exposed, including writes made while the child ran. Using completion time would suggest only three minutes.

A failed or delayed save can leave a much older recovery point. Track the age of the latest **usable capture** against the recovery objective and verify it using known writes.

------------------------------------------------------------------------

# Part 6 --- Snapshot Frequency

## 11. Tradeoff

More frequent snapshots can reduce the possible snapshot-only loss
window but increase persistence activity.

Less frequent snapshots reduce snapshot frequency but increase potential
recovery-point distance.

------------------------------------------------------------------------

# Part 7 --- RDB Triggering

## 12. Configuration

On standalone Redis Open Source, inspect `CONFIG GET save` in an authorized session. A rule such as `900 1` requires both elapsed time and at least one change. Any configured rule can trigger a save. An empty rule list disables scheduled saves. An explicit background save is still possible. Check the Redis Software database policy separately.

------------------------------------------------------------------------

# Part 8 --- `BGSAVE`

## 13. Background Snapshot

In the standalone lab, `BGSAVE` requests a background snapshot. A start reply only confirms initiation. Check operation conflicts, free memory, disk space and latency first. Follow section 59 to establish that this specific save succeeded.

------------------------------------------------------------------------

# Part 9 --- Fork

## 14. Snapshot Process

On platforms/versions using process forking for persistence, Redis can
create a child process for background persistence work.

Fork itself and subsequent memory copy-on-write behavior can affect
latency and memory.

------------------------------------------------------------------------

# Part 10 --- Copy-on-Write

## 15. COW

After fork:

``` text
parent continues serving writes
child sees snapshot view
modified memory pages may be copied
```

Heavy write workloads during persistence can increase memory pressure.

------------------------------------------------------------------------

# Part 11 --- COW Capacity

## 16. Headroom

Measure peak resident memory for the workload, available memory under the container or host limit, and additional private pages during a save. Count shared pages once. A small hot set can dirty fewer distinct pages than the same write rate spread across a large dataset. If a 16 GiB limit already covers 13 GiB in use, a measured 4 GiB incremental peak exceeds the limit by 1 GiB even before reserve.

------------------------------------------------------------------------

# Part 12 --- Fork Latency

## 17. Large Dataset Risk

Fork latency can become operationally important for large memory
footprints and host conditions.

Track persistence/fork metrics supported by the deployed Redis version.

------------------------------------------------------------------------

# Part 13 --- AOF

## 18. Append-Only File

An append-only file (AOF) records changes needed to reconstruct the dataset. Redis Open Source 7+ uses a manifest that orders the base, when present, and incremental files. The base can use RDB encoding. Preserve a consistent set through a supported backup procedure. A single segment or a live file-by-file copy during rewrite may be unusable. Rewriting also discards redundant history, so the AOF cannot serve as an audit trail.

------------------------------------------------------------------------

# Part 14 --- AOF Durability

## 19. Fsync Policy

Durability depends significantly on how AOF writes are synchronized to
durable storage.

Common policies in Redis OSS include concepts such as:

``` text
always
every second
no explicit fsync by Redis
```

Validate exact options for the deployed Redis/Redis Enterprise version.

------------------------------------------------------------------------

# Part 15 --- `appendfsync always`

## 20. Tradeoff

On standalone Redis with normal fsync behavior, Redis waits for synchronization before acknowledging writes. Multiple commands can share a sync. Measure tail latency under load and check any setting that suppresses fsync during background work. This acknowledgement alone cannot protect against losing the storage device or failing over to a stale replica.

------------------------------------------------------------------------

# Part 16 --- `appendfsync everysec`

## 21. Tradeoff

Redis schedules background synchronization roughly once per second. An acknowledged update may still be buffered. Redis Software documents possible loss of about one to two seconds under this policy. Storage stalls and failure scope matter, so avoid promising a hard one-second bound. Measure your own failure scenarios.

------------------------------------------------------------------------

# Part 17 --- `appendfsync no`

## 22. Tradeoff

Redis leaves fsync timing more to the operating system.

This can improve performance characteristics in some environments but
expands uncertainty in durability timing.

Use only with an understood recovery-point objective.

------------------------------------------------------------------------

# Part 18 --- Durability Objective

## 23. RPO

Define the Recovery Point Objective:

``` text
How much recent data can the business tolerate losing?
```

Examples:

``` text
0 seconds
1 second
5 minutes
1 hour
```

Do not choose persistence settings before defining the requirement.

------------------------------------------------------------------------

# Part 19 --- Recovery Objective

## 24. RTO

Define the Recovery Time Objective:

``` text
How long can Redis remain unavailable while recovering?
```

Persistence file size and load time can affect recovery.

------------------------------------------------------------------------

# Part 20 --- RDB vs. AOF

## 25. Simplified Comparison

| Area | RDB | AOF |
| --- | --- | --- |
| Recovery point | Latest usable snapshot capture | Latest recoverable persisted changes |
| I/O | Bursts during saves | Ongoing appends and periodic rewrite |
| Recovery | Load snapshot | Load base if present and replay increments |
| Capacity | Old and in-progress snapshots | Active set, replacement base and new increments |
| Risks | Missed saves, fork and copy-on-write | Delayed fsync, rewrite costs and storage errors |

Benchmark with the intended dataset, write mix and storage tier.

------------------------------------------------------------------------

# Part 21 --- Combined Persistence

## 26. RDB + AOF

When both are enabled at startup, standalone Redis normally loads the AOF to reconstruct the dataset. A successful restart with both enabled therefore cannot independently validate an RDB file. Use separate instances for the two tests. Redis Software dual persistence concerns where copies are persisted across primary and replica shards.

------------------------------------------------------------------------

# Part 22 --- AOF Growth

## 27. Why Rewrite Exists

If a key is updated repeatedly:

``` text
SET x 1
SET x 2
SET x 3
...
```

the historical log can contain operations no longer needed to
reconstruct current state efficiently.

AOF rewrite creates a more compact representation.

------------------------------------------------------------------------

# Part 23 --- AOF Rewrite

## 28. Background Rewrite

In the standalone lab, `BGREWRITEAOF` can start a rewrite or schedule it behind a save. Redis 7+ continues logging changes to a new incremental file while a child builds a replacement base. Redis switches manifests when the new set is ready. Check for completion and success before interpreting file sizes. A rewrite failure and an append failure require separate diagnosis.

------------------------------------------------------------------------

# Part 24 --- Rewrite Amplification

## 29. Storage

During rewrite, the system may temporarily need space for:

``` text
existing AOF
new rewritten AOF
temporary/rewrite state
```

Do not size disk only to the steady-state AOF file.

------------------------------------------------------------------------

# Part 25 --- Disk Headroom

## 30. Capacity

Plan storage for:

``` text
RDB files
AOF files
rewrite temporary capacity
logs
system files
backup staging if applicable
growth
safety margin
```

------------------------------------------------------------------------

# Part 26 --- Disk Latency

## 31. AOF Sensitivity

AOF fsync can expose Redis write latency to storage performance
depending on policy and implementation.

Monitor storage latency, not just Redis CPU.

------------------------------------------------------------------------

# Part 27 --- Slow Fsync

## 32. Symptoms

Potential symptoms can include:

``` text
write latency spikes
persistence warnings
AOF fsync delay
increased command latency
```

Correlate Redis metrics with host/storage telemetry.

------------------------------------------------------------------------

# Part 28 --- Persistence Failure

## 33. Disk Full

A full filesystem can prevent successful persistence and can create
severe operational risk.

Alert before reaching critical utilization.

------------------------------------------------------------------------

# Part 29 --- Write Error

## 34. Safety Behavior

On standalone Redis, scheduled snapshots and `stop-writes-on-bgsave-error yes` can cause writes to fail with `MISCONF` after a failed background save. Check the full error, logs and persistence status. AOF write errors can also block writes. Contain client retries, preserve evidence, repair the underlying problem and verify recovery before resuming traffic. Keep protective settings in place.

------------------------------------------------------------------------

# Part 30 --- Restart Recovery

## 35. Required Test

Persistence is not proven until restart recovery is tested.

Validate:

``` text
data before restart
successful persistence
controlled restart
load/recovery
data after restart
recovery time
```

------------------------------------------------------------------------

# Part 31 --- Crash vs. Clean Restart

## 36. Different Tests

A graceful stop can write a final RDB or flush AOF data. A process crash can leave the operating system's page cache intact. Power loss, volume loss and failover exercise different paths. Record exactly which event occurred and which storage survived.

------------------------------------------------------------------------

# Part 32 --- Corruption

## 37. Recovery Planning

Preserve the original files, logs and manifest. Isolate traffic and take a consistent copy before any repair attempt. A truncated final AOF command differs from corruption in the middle. Check startup warnings and use version-matched diagnostics on a copy. Repair may discard subsequent writes. Require explicit approval for any loss, compare with an independent restore and reconcile acknowledged operations before returning service.

------------------------------------------------------------------------

# Part 33 --- Persistence Is Not Backup

## 38. Example

If an application deletes the wrong customer record, the next snapshot can omit it and the AOF can replay the deletion. Recover the historical value from a verified, isolated restore and reconcile later valid changes before considering a production correction.

------------------------------------------------------------------------

# Part 34 --- Replication Is Not Backup

## 39. Logical Error

If deletion replicates:

``` text
primary -> replica
```

both may contain the same logical mistake.

Replication improves availability, not historical recovery.

------------------------------------------------------------------------

# Part 35 --- Backup Independence

## 40. Desired Properties

Depending on business requirements, backups may need:

``` text
independent retention
separate storage
access controls
encryption
restore validation
off-site/cross-region protection
```

Chapter 36 will cover backup/restore engineering in depth.

------------------------------------------------------------------------

# Part 36 --- Persistence and Kubernetes

## 41. Container Storage

For Redis deployed in containers, understand:

``` text
persistent volume
ephemeral filesystem
pod replacement
node replacement
storage class
IOPS
throughput
latency
```

Persistence files on ephemeral storage do not provide host-independent
durability.

------------------------------------------------------------------------

# Part 37 --- Cloud Storage

## 42. Performance

Cloud disks have:

``` text
IOPS limits
throughput limits
latency characteristics
burst behavior
capacity scaling rules
```

Persistence design must fit the actual storage tier.

------------------------------------------------------------------------

# Part 38 --- Memory vs. Disk

## 43. Different Bottlenecks

Redis command processing may be memory/CPU efficient while persistence
becomes storage-bound.

Monitor both planes.

------------------------------------------------------------------------

# Part 39 --- Write-Heavy Workloads

## 44. COW Risk

High write rates during RDB/AOF rewrite can increase copy-on-write
memory and persistence overhead.

Benchmark representative write workloads.

------------------------------------------------------------------------

# Part 40 --- Large Dataset

## 45. Recovery Time

Larger persistence files can increase:

``` text
restart load time
storage reads
recovery duration
```

Measure actual RTO rather than estimating from file size alone.

------------------------------------------------------------------------

# Part 41 --- Compression

## 46. RDB

Redis supports configuration affecting RDB encoding/compression
behavior.

Do not change it without measuring:

``` text
CPU
file size
recovery
```

Validate version-specific behavior.

------------------------------------------------------------------------

# Part 42 --- Checksums

## 47. Integrity

Persistence formats may support integrity checks.

Keep integrity protections enabled unless there is a documented,
validated reason otherwise.

------------------------------------------------------------------------

# Part 43 --- Persistence Observability

## 48. `INFO persistence`

On standalone Redis, inspect `INFO persistence` alongside `INFO server` for process identity and `INFO stats` for fork timing. Capture timestamped samples before, during and after the operation. Missing fields are unknown. For Redis Software verify policy, events and persistent storage health across all relevant shards through supported monitoring. A single endpoint reply cannot establish cluster-wide health.

------------------------------------------------------------------------

# Part 44 --- RDB Metrics

## 49. Watch

Check `rdb_bgsave_in_progress`, `rdb_last_bgsave_status`, `rdb_last_bgsave_time_sec`, `rdb_last_cow_size` and, where exposed, `rdb_saves`. The change count `rdb_changes_since_last_save` is neither bytes nor a reliable count of lost writes. `LASTSAVE` has second resolution and starts with a timestamp even on a fresh process. Use operation-specific evidence.

------------------------------------------------------------------------

# Part 45 --- AOF Metrics

## 50. Watch

Separate append health (`aof_enabled`, `aof_last_write_status`) from rewrite state (`aof_rewrite_in_progress`, `aof_rewrite_scheduled`, `aof_rewrites`, `aof_last_bgrewrite_status`). Compare `aof_current_size` to `aof_base_size`. Track increases in `aof_delayed_fsync` within a single process lifetime. An unchanged counter cannot certify a particular write.

------------------------------------------------------------------------

# Part 46 --- Host Metrics

## 51. Correlate

Monitor:

``` text
disk utilization
disk latency
IOPS
throughput
filesystem capacity
CPU
memory
page faults
```

------------------------------------------------------------------------

# Part 47 --- Alerting

## 52. Examples

Alert on:

``` text
persistence failure
AOF rewrite failure
RDB save failure
disk utilization high
disk latency high
unexpected persistence disabled
recovery duration above objective
```

------------------------------------------------------------------------

# Part 48 --- Storage Capacity Model

## 53. Inputs

Record:

``` text
dataset size
daily write volume
RDB size
AOF size
AOF growth rate
rewrite peak space
backup staging
filesystem headroom
```

------------------------------------------------------------------------

# Part 49 --- Headroom Formula

## 54. Conceptual

For one filesystem, assume 30 GiB active AOF, 18 GiB replacement base, 4 GiB concurrent increments and 8 GiB other files. Peak usage is 60 GiB. To keep 25% free at peak, provision at least 60 / 0.75 = **80 GiB**. A 70 GiB volume falls short of that reserve by 10 GiB of provisioned capacity. Include staging and future growth if applicable. Validate actual peak usage on every persistence node.

------------------------------------------------------------------------

# Part 50 --- Recovery Validation

## 55. Evidence

Record the dataset, release, policy, topology, failure scope, time of interruption, recovered source and time application checks pass. Measure elapsed time on an independent monotonic observer through reconnect, data checks and successful application operations. Compare this interval with the recovery time objective (RTO).

Keep an external ledger of unique immutable markers and acknowledgement times. Exclude TTLs, evictions and concurrent mutations. Reconcile every marker and value after recovery. A timeout leaves an uncertain outcome. Use this offline check only after verifying values and completing the inventory.

```python
def assess(acked, recovered, uncertain, elapsed_ms, target_ms):
    """Use sets of unique immutable marker IDs, with values verified."""
    if any(type(n) is not int or n < 0 for n in (elapsed_ms, target_ms)):
        raise ValueError("use nonnegative integer milliseconds")
    if not acked or acked & uncertain or recovered - (acked | uncertain):
        raise ValueError("incomplete or inconsistent marker inventory")
    missing = acked - recovered
    return {
        "missing_acks": sorted(missing),
        "unresolved_at_failure": sorted(uncertain),
        "rto_met": elapsed_ms <= target_ms,
        "all_acks_present": not missing,
    }


print(assess({1, 2, 3}, {1, 3, 4}, {4}, 4200, 5000))
```

Marker 2 is missing even though marker 3 survived. Marker 4 was recovered despite its uncertain reply. The 4.2-second recovery meets a 5-second RTO but fails a zero-loss requirement. To evaluate a time-based RPO, identify the latest continuous verified point before any gap using the external timeline. Sparse markers only bound the interval. Report insufficient evidence if the bound cannot establish compliance.

------------------------------------------------------------------------

# Part 51 --- Hands-On Lab

## 56. Safety

Use fresh, exclusive standalone Redis Open Source 7+ instances with synthetic data, persistent lab volumes, bounded resources and an approved reset procedure. Confirm identity, TLS hostname and CA, ACL user, version and volume before any operation. Keep the administrative session separate from the application writer. Use an authenticated interactive console for Redis command blocks. Stop on any unexpected reply, resource alarm, missing prerequisite or unclear target. Never inject failures on shared infrastructure.

For Redis Software, review the database configuration and monitoring only in this exercise. Record server-only exercises as deferred unless a separate platform drill is approved.

------------------------------------------------------------------------

# Part 52 --- Discover Configuration

## 57. Commands

Record the standalone baseline in the administrative session.

```redis
INFO server
INFO persistence
CONFIG GET save
CONFIG GET appendonly
CONFIG GET appendfsync
CONFIG GET no-appendfsync-on-rewrite
CONFIG GET stop-writes-on-bgsave-error
```

Record process run ID, storage identity and policy. For the manual RDB exercise provision AOF off and scheduled saves off at startup. Use an empty dedicated data directory with no other writers, replicas or save jobs.

------------------------------------------------------------------------

# Part 53 --- Create Test Data

## 58. Commands

Use only on the empty RDB lab instance. Require both writes to return OK and verify both values. Stop on collision.

```redis
SET tutorial:chapter34:rdb:1 first NX
SET tutorial:chapter34:rdb:2 second NX
MGET tutorial:chapter34:rdb:1 tutorial:chapter34:rdb:2
```

------------------------------------------------------------------------

# Part 54 --- RDB Lab

## 59. Disposable Instance

Record the baseline save count and run ID. Confirm no save or rewrite is active. Issue `BGSAVE` once. Poll `INFO persistence` once per second for up to 60 seconds for this tiny lab. Require the same process, one new save, `rdb_bgsave_in_progress=0`, `rdb_last_bgsave_status=ok` and matching completion logs. A quick save can finish between polls. If counts are unavailable, require unambiguous start and completion logs for this request. Stop on errors, ambiguous evidence or timeout. Record duration and COW bytes.

------------------------------------------------------------------------

# Part 55 --- RDB Restart Test

## 60. Procedure

Through the lab supervisor, restart using the same volume and configuration. Confirm the new process identity, RDB loading in logs, both exact values from section 58 and successful application access. Record elapsed time as in section 55. Check whether shutdown produced another snapshot. If so, record the artifact actually tested.

------------------------------------------------------------------------

# Part 56 --- Snapshot Loss Window Lab

## 61. Concept

Repeat sections 57–59 on a new instance. After successful capture, write a third marker with `SET tutorial:chapter34:rdb:3 third NX` and verify OK and the value. Confirm the save count remains unchanged. Use an approved lab process-crash mechanism that skips graceful shutdown and retains the volume. Restart and check the recovery source.

Expect the first two markers and an absent third marker. If the third survives, investigate shutdown saves, another capture, AOF or target mismatch. If either earlier marker is absent, stop and investigate the volume and startup logs. Defer this exercise when crash isolation cannot be guaranteed.

------------------------------------------------------------------------

# Part 57 --- AOF Lab

## 62. Separate Disposable Instance

Use another fresh standalone instance with AOF enabled and scheduled RDB saves disabled. Repeat the section 57 discovery. Record the actual fsync policy and verify healthy appends with no pending rewrite. Use a separate run for each policy.

------------------------------------------------------------------------

# Part 58 --- AOF Writes

## 63. Generate

In the authenticated AOF lab console, require OK and the exact value.

```redis
SET tutorial:chapter34:aof:1 first NX
GET tutorial:chapter34:aof:1
INFO persistence
```

Record the acknowledgement externally. A read confirms current visibility only.

------------------------------------------------------------------------

# Part 59 --- AOF Restart Test

## 64. Procedure

Perform a controlled lab restart with the original AOF volume and policy. Verify the startup source, exact marker value and application readiness. Measure recovery as in section 55. For a separate authorized crash drill, use a fresh instance and individually recorded unique markers. A clean restart or a process crash with zero observed loss cannot establish power-loss durability.

------------------------------------------------------------------------

# Part 60 --- AOF Rewrite Lab

## 65. Disposable Only

Use section 66 first and record the final key, expected value and persistence metrics. Confirm disk and memory headroom, no concurrent background operation and healthy appends. From the standalone administrative session request `BGREWRITEAOF` once.

Poll at one-second intervals for at most 60 seconds in this small lab. Require the same run ID, one new rewrite confirmed by counter and logs, both scheduled and active flags clear, and successful last rewrite and append statuses. Stop on ambiguity, errors or timeout. Record elapsed time, peak disk and COW usage. Small files may grow due to encoding overhead. Repeat section 64 and verify the rewrite key still contains `100`.

------------------------------------------------------------------------

# Part 61 --- Python Write Generator

## 66. Script

Save the [Chapter 11 connection helper](./11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py` alongside this script. Use its documented redis-py environment, approved TLS host, port, CA and username. Grant the writer PING and only GET and SET on the dedicated lab prefix. The script claims a random key and performs 100 replacements, checking each value. It relies on exclusive ownership for the updates. The deadline limits starting another iteration. An in-flight call can finish later.

```python
from secrets import token_hex
from time import monotonic, sleep


def generate(client, run):
    key = f"tutorial:chapter34:{run}:rewrite"
    deadline = monotonic() + 30
    for i in range(101):
        if monotonic() >= deadline:
            raise TimeoutError("write budget exhausted")
        # Claim an unused key, then update only in this exclusive lab.
        if client.set(key, str(i), nx=(i == 0), xx=(i != 0)) is not True:
            raise RuntimeError("collision or missing key")
        if client.get(key) != str(i).encode():
            raise RuntimeError("read-back mismatch")
        if i < 100:
            sleep(0.05)
    return key, 101


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE CH34 LAB")
    try:
        run = token_hex(12)
        print("run", run, flush=True)
        print("key and acknowledged writes", generate(client, run))
    finally:
        client.close()
```

On interruption or timeout, reconcile the printed run ID before another attempt. This workload demonstrates overwrites. It cannot quantify lost history or guarantee enough load to expose COW pressure.

------------------------------------------------------------------------

# Part 62 --- Observe Persistence During Writes

## 67. Monitor

Sample `INFO persistence` through the approved standalone observer session. Correlate with memory, CPU, disk latency, IOPS, throughput and filesystem usage. Capture a baseline and the peak during the operation. If sampling misses the operation, report the gap.

------------------------------------------------------------------------

# Part 63 --- COW Lab

## 68. Goal

During a write-heavy workload, trigger an allowed background persistence
operation in a disposable environment.

Compare:

``` text
memory before
memory during
memory after
latency before/during
COW/fork metrics
```

This demonstrates why persistence needs memory headroom.

------------------------------------------------------------------------

# Part 64 --- Storage Pressure Lab

## 69. Safe Simulation

Do not fill the filesystem.

Instead use:

``` text
small disposable volume
I/O throttling
test storage tier
```

to observe persistence sensitivity safely.

------------------------------------------------------------------------

# Part 65 --- Failure Injection

## 70. Failure 1 --- RDB Save Failure

In an isolated lab, simulate an unavailable/unwritable persistence
destination using a safe lab mechanism.

Observe:

``` text
persistence status
logs
application behavior
alerts
```

------------------------------------------------------------------------

## 71. Failure 2 --- Slow Storage

Throttle test storage.

Observe:

``` text
persistence duration
command latency
AOF behavior
```

------------------------------------------------------------------------

## 72. Failure 3 --- High Write Rate During Snapshot

Use the bounded writer to test instrumentation. If the workload and save do not overlap, record the case as unobserved. For high-rate testing use a separately approved workload profile with explicit rate, duration, memory and latency limits. Stop at the first limit breach and record COW bytes, latency and snapshot duration.

------------------------------------------------------------------------

## 73. Failure 4 --- High Write Rate During AOF Rewrite

Apply the same bounds as section 72 during a separate rewrite. Capture overlapping timestamps, peak disk usage, delayed fsync deltas, write status and final value. Mark the high-rate case pending if only the small writer ran.

------------------------------------------------------------------------

## 74. Failure 5 --- Restart With RDB

Validate expected recovery point and RTO.

------------------------------------------------------------------------

## 75. Failure 6 --- Restart With AOF

Validate expected recovery point and RTO.

------------------------------------------------------------------------

## 76. Failure 7 --- Persistence Disabled

On a disposable instance only, demonstrate that memory-only data does
not provide durable restart recovery.

Do not disable persistence on production to perform this test.

------------------------------------------------------------------------

## 77. Failure 8 --- Disk Headroom Too Small

Model, rather than dangerously fill, a filesystem where rewrite requires
more temporary space than available.

Document the failure risk.

------------------------------------------------------------------------

## 78. Failure 9 --- Logical Deletion

Use an independently backed-up synthetic marker on an exclusive instance. Confirm the backup by restoring to an isolated target first. Remove only that owned marker in the original lab, complete a fresh save or durable append, restart and verify absence. Compare with the earlier restored copy.

------------------------------------------------------------------------

## 79. Failure 10 --- Recovery Exceeds RTO

Use a capped dataset and an agreed test objective. Measure through application readiness. If a real breach cannot be safely reproduced, use the section 55 example with a 4,000 ms target to model a 200 ms overrun. Label that result simulated.

------------------------------------------------------------------------

# Part 66 --- Troubleshooting

## 80. RDB Save Failing

Check:

``` text
INFO persistence
Redis logs
filesystem free space
permissions
storage health
I/O errors
memory/fork headroom
```

------------------------------------------------------------------------

## 81. AOF Rewrite Failing

Check:

``` text
filesystem capacity
temporary space
permissions
storage errors
memory headroom
existing persistence operation
```

------------------------------------------------------------------------

## 82. Write Latency During Persistence

Correlate:

``` text
persistence operation
fork
COW
disk latency
fsync
CPU
memory pressure
```

------------------------------------------------------------------------

## 83. Redis Does Not Recover Expected Data

Check:

``` text
persistence mode
last successful persistence
shutdown/failure type
persistence files
startup logs
recovery source
```

Do not guess that the newest writes were durable.

------------------------------------------------------------------------

## 84. Disk Usage Growing

Check:

``` text
AOF growth
rewrite status
RDB files
old persistence artifacts
logs
backups
```

Do not delete persistence files manually without an approved recovery
procedure.

------------------------------------------------------------------------

## 85. Memory Spike During Snapshot

Check:

``` text
write rate
COW
dataset size
fork activity
memory headroom
```

------------------------------------------------------------------------

## 86. Restart Too Slow

Check:

``` text
persistence file size
storage read throughput
CPU
dataset size
persistence format
startup logs
```

Measure actual bottleneck.

------------------------------------------------------------------------

## 87. Persistence Unexpectedly Disabled

Treat as a durability configuration incident if persistence is required.

Determine:

``` text
who/what changed configuration
when
which writes occurred
whether backup/replica protection exists
```

------------------------------------------------------------------------

# Part 67 --- Production Runbooks

## 88. Runbook --- RDB Save Failure

``` text
1. Confirm persistence status.
2. Capture last successful save.
3. Check filesystem capacity.
4. Check storage errors.
5. Check permissions.
6. Check memory/fork headroom.
7. Avoid unnecessary persistence triggers.
8. Restore safe storage condition.
9. Validate successful snapshot.
10. Review durability exposure window.
```

------------------------------------------------------------------------

## 89. Runbook --- AOF Persistence Failure

``` text
1. Confirm AOF state.
2. Check append status, delayed fsync counters, rewrite status and logs.
3. Check disk capacity/latency.
4. Check Redis logs.
5. Protect available durable state.
6. Avoid unsafe manual file edits.
7. Restore storage health.
8. Validate AOF operation.
9. Test recovery if required.
10. Review RPO exposure.
```

------------------------------------------------------------------------

## 90. Runbook --- Disk Capacity Critical

``` text
1. Measure filesystem utilization.
2. Identify Redis persistence files.
3. Check active rewrite/snapshot.
4. Estimate temporary-space need.
5. Stop unrelated disk growth.
6. Expand storage if supported.
7. Do not delete active persistence blindly.
8. Verify persistence resumes.
9. Confirm alert headroom.
10. Update capacity forecast.
```

------------------------------------------------------------------------

## 91. Runbook --- Persistence-Induced Latency

``` text
1. Confirm latency window.
2. Correlate persistence operation.
3. Check fork/COW.
4. Check disk latency/IOPS.
5. Check write rate.
6. Check memory pressure.
7. Protect application SLO.
8. Correct storage/headroom issue.
9. Re-test under representative load.
10. Update persistence design.
```

------------------------------------------------------------------------

## 92. Runbook --- Restart Recovery Validation

``` text
1. Identify persistence mode.
2. Identify expected recovery point.
3. Capture pre-restart validation keys.
4. Restart through approved procedure.
5. Monitor load/startup.
6. Measure recovery time.
7. Validate expected keys/data.
8. Compare observed RPO/RTO.
9. Investigate discrepancies.
10. Record evidence.
```

------------------------------------------------------------------------

# Part 68 --- Persistence Design Template

## 93. Fields

``` text
Database:
Owner:
Dataset size:
Peak memory:
Write rate:
Persistence mode:
RDB schedule:
AOF enabled:
AOF fsync policy:
RPO:
RTO:
Last tested recovery:
Observed recovery time:
RDB size:
AOF size:
AOF growth/day:
Rewrite peak disk:
COW peak memory:
Storage type:
Storage capacity:
Storage IOPS:
Storage throughput:
Disk alert threshold:
Backup policy:
HA topology:
Runbook:
```

------------------------------------------------------------------------

# Part 69 --- RPO Decision

## 94. Questions

Ask:

``` text
Can this data be regenerated?
Is Redis authoritative?
How much recent data can be lost?
Does a source database exist?
How long would rebuild take?
```

A disposable cache may need very different persistence from an
authoritative operational dataset.

------------------------------------------------------------------------

# Part 70 --- Cache Use Case

## 95. Example

If Redis contains only rebuildable cache data:

``` text
persistence may be optional
```

depending on cold-start and source-protection requirements.

But losing the cache may still cause a source-system storm.

Durability decisions must include recovery load.

------------------------------------------------------------------------

# Part 71 --- Authoritative Data

## 96. Higher Requirement

If Redis contains data that cannot be reconstructed elsewhere,
durability, backup, replication, and restore requirements become much
stronger.

Document the source of truth explicitly.

------------------------------------------------------------------------

# Part 72 --- Production Acceptance Checklist

## 97. Persistence Engineering

-   [ ] Redis data classification documented.
-   [ ] Source of truth documented.
-   [ ] Persistence mode documented.
-   [ ] RPO defined.
-   [ ] RTO defined.
-   [ ] RDB behavior understood.
-   [ ] AOF behavior understood.
-   [ ] Fsync policy documented where applicable.
-   [ ] Persistence metrics monitored.
-   [ ] Last successful save monitored.
-   [ ] Rewrite failures alerted.
-   [ ] Disk utilization alerted.
-   [ ] Disk latency monitored.
-   [ ] Storage IOPS/throughput understood.
-   [ ] Fork/COW behavior measured.
-   [ ] Memory headroom validated.
-   [ ] Rewrite disk headroom validated.
-   [ ] Restart recovery tested.
-   [ ] Abrupt-failure behavior tested where required.
-   [ ] Recovery point validated.
-   [ ] Recovery time measured.
-   [ ] Persistence distinguished from backup.
-   [ ] Backup policy documented.
-   [ ] Logical deletion recovery understood.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 98. Questions

You should be able to answer:

1.  What is Redis persistence?
2.  How is persistence different from replication?
3.  How is persistence different from HA?
4.  How is persistence different from backup?
5.  What is RDB?
6.  What is the RDB durability window?
7.  What does `BGSAVE` do?
8.  Why can fork affect latency?
9.  What is copy-on-write?
10. Why does COW require memory headroom?
11. What is AOF?
12. What is an AOF fsync policy?
13. What is the tradeoff of `always`?
14. What is the tradeoff of `everysec`?
15. Why is `no` a different durability choice?
16. What is RPO?
17. What is RTO?
18. Why does AOF need rewriting?
19. Why does rewrite require disk headroom?
20. Why can slow storage affect Redis latency?
21. What does `INFO persistence` provide?
22. Which host metrics should be correlated?
23. Why must restart recovery be tested?
24. Why is a clean restart different from a crash test?
25. Why does persistence not protect against logical deletion?
26. Why does replication not replace backup?
27. Why can container ephemeral storage undermine persistence?
28. Why should recovery time be measured?
29. Why can a cache still benefit from persistence?
30. What must pass before Redis persistence is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 99. Lab Completion

Record passed, failed, deferred or inapplicable with evidence for each item. Keep simulated results separate from live tests.

-   [ ] Inspected persistence configuration.
-   [ ] Captured `INFO persistence`.
-   [ ] Created known lab data.
-   [ ] Ran RDB test where applicable.
-   [ ] Validated RDB restart.
-   [ ] Reviewed snapshot loss window.
-   [ ] Ran AOF test where applicable.
-   [ ] Validated AOF restart.
-   [ ] Generated repeated writes.
-   [ ] Observed AOF growth.
-   [ ] Tested AOF rewrite.
-   [ ] Monitored storage.
-   [ ] Monitored memory.
-   [ ] Observed persistence under write load.
-   [ ] Reviewed COW behavior.
-   [ ] Simulated safe storage pressure.
-   [ ] Tested persistence failure behavior.
-   [ ] Tested restart recovery.
-   [ ] Demonstrated logical deletion persistence.
-   [ ] Measured RTO.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed persistence design template.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 100. Lab Cleanup

Preserve sanitized logs, validation results and resource IDs. Verify ownership against the lab inventory, then retire only the dedicated instances and volumes through the lab supervisor. When retention is required, leave artifacts under the approved retention policy. Never delete persistence files or perform a prefix-wide cleanup. Stop if ownership is unclear.

------------------------------------------------------------------------

# 101. Key Takeaways

1.  Redis persistence supports restart recovery. Plan HA and backup separately.
2.  RDB captures point-in-time snapshots.
3.  The latest usable snapshot capture determines the RDB recovery point.
4.  AOF persists write operations in an append-oriented form.
5.  AOF durability depends heavily on fsync policy.
6.  Stronger fsync durability can increase sensitivity to storage
    latency.
7.  Define RPO and RTO before selecting persistence settings.
8.  Background persistence can introduce fork and copy-on-write
    pressure.
9.  Write-heavy workloads can increase COW memory during persistence.
10. AOF rewrite controls historical log growth but requires resources
    and temporary storage.
11. Disk capacity must include rewrite/snapshot headroom, not only
    steady-state files.
12. Storage latency, IOPS, and throughput are Redis durability
    dependencies.
13. `INFO persistence` is a core operational view.
14. Redis persistence health must be correlated with host/storage
    metrics.
15. Persistence is not proven until restart recovery is tested.
16. Clean restart and abrupt failure are different recovery scenarios.
17. Persistence can faithfully preserve an accidental deletion.
18. Replication can faithfully copy the same logical mistake.
19. Historical backup is therefore a separate requirement.
20. Containerized Redis needs genuinely persistent storage when restart
    durability is required.
21. Large datasets can increase restart/recovery time.
22. Cache workloads may still need persistence when cold-start
    rebuilding would overload source systems.
23. Authoritative Redis data requires stronger durability and
    data-protection engineering.
24. Production readiness requires measured RPO, RTO, COW, disk headroom,
    and recovery evidence.
25. Persistence, HA, backup, and disaster recovery must be designed as
    separate but coordinated layers.

------------------------------------------------------------------------

# 102. References

Match the documentation to the installed release and record any differences.

- [Redis Software database persistence and replication placement](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
- [Redis Open Source persistence, recovery and multipart AOF](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
- [INFO fields and units](https://redis.io/docs/latest/commands/info/)
- [BGSAVE](https://redis.io/docs/latest/commands/bgsave/)
- [BGREWRITEAOF](https://redis.io/docs/latest/commands/bgrewriteaof/)
- [CONFIG GET](https://redis.io/docs/latest/commands/config-get/)
- [LASTSAVE](https://redis.io/docs/latest/commands/lastsave/)
- [SHUTDOWN and final persistence](https://redis.io/docs/latest/commands/shutdown/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 35 — Redis Replication, High Availability & Failover Engineering](35-redis-replication-high-availability-failover-engineering.md)

Chapter 35 will cover:

-   primary/replica architecture
-   replication flow
-   asynchronous replication implications
-   replication lag
-   partial/full synchronization
-   failover
-   data-loss windows
-   split-brain considerations
-   replica capacity
-   read scaling caveats
-   topology health
-   planned failover
-   unplanned failure
-   recovery testing
-   failure injection
-   observability
-   troubleshooting
-   production runbooks
-   acceptance validation
