# Chapter 35 — Redis Replication, High Availability & Failover Engineering

[← Previous · 34](34-redis-persistence-rdb-aof-durability-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 36 →](36-redis-backup-restore-disaster-recovery-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 4 — Messaging, Persistence, HA & Geo\
**Level:** Advanced → Production Redis Availability Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Developers\
**Lab type:** Replication discovery, primary/replica behavior,
replication lag, partial/full synchronization, backlog analysis, planned
failover, unplanned failure, client reconnection, data-loss-window
analysis, replica capacity, failure injection, observability,
troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Chapter 34 covered persistence and restart durability. This chapter follows a write through replication and failover, then checks what the application can recover.

For a standard Redis Software database with replication enabled, clients use a database endpoint. Each primary shard has a replica on another node. A shard failure can change the role of that pair while other shards continue serving. Inspect every affected shard. This chapter covers primary/replica HA within a cluster. Active-Active conflict resolution and regional recovery need separate tests.

By the end, you should be able to measure replication progress, estimate backlog coverage, verify placement, plan a failover drill, reconcile acknowledged writes and validate recovery from the application’s perspective.

------------------------------------------------------------------------

# 2. Core Production Principle

Replication improves availability, but does not automatically guarantee
zero data loss.

``` text
client write
    |
    v
primary memory
    |
    +--> response to client
    |
    +--> replication stream --> replica
```

With asynchronous replication, a primary may acknowledge a write before
a replica has applied it. A failure in that interval can expose an
acknowledged-write loss window.

------------------------------------------------------------------------

# Part 1 --- Replication, Persistence & Backup

## 3. Separate Responsibilities

Replication keeps another copy current. A failover controller decides which copy can take over and clients must reach it. Persistence supports local restart. Independent backups support recovery of older state, including data removed by a deletion that replicated successfully.

------------------------------------------------------------------------

# Part 2 --- Primary and Replica

## 4. Primary

In a conventional primary/replica topology, writes are directed to the
primary, which propagates replication data to replicas.

## 5. Replica

A replica maintains a copy of primary state and can support failover
and, where appropriate, selected read or backup workflows.

------------------------------------------------------------------------

# Part 3 --- Asynchronous Replication

## 6. Failure Window

``` text
T0 client sends SET
T1 primary applies SET
T2 primary replies OK
T3 replica receives/applies SET
```

Failure between T2 and T3 can leave the client believing the write
succeeded while the failover target does not contain it.

## 7. RPO Implication

The recovery point objective (RPO) states how much recent data loss the business accepts. Record it separately for node loss, failover and site loss. Replication delay, the chosen target and the timing of the last acknowledged writes influence what actually survives.

Where supported on standalone Redis Open Source, `WAIT 1 1000` on the **same physical connection** as a preceding write waits up to 1,000 ms for one replica acknowledgement. Check the returned count. A shortfall leaves the original write in place if applied. Never replay it solely because the count is low. A successful count does not establish disk durability, strong consistency or which replica will be promoted. Check product support and client connection affinity first.

------------------------------------------------------------------------

# Part 4 --- Replication Discovery

## 8. `INFO replication`

On Redis Open Source, use an authorized observer session to inspect `INFO replication` and `INFO stats`. Record process identity from `INFO server`, observation time and node role. Some field names retain the legacy terms master and slave.

On Redis Software, begin with the cluster management view and `rladmin status shards` where authorized. Map the database ID to shard IDs, roles, node IDs, status and rack or zone. Use supported shard monitoring for progress. Treat unavailable fields as unknown. A database endpoint can obscure individual shard state.

------------------------------------------------------------------------

# Part 5 --- Replication Progress

## 9. Offsets

Compare offsets only for the same shard and compatible replication history. For example, primary offset 10,000,000 and reported replica offset 9,999,000 imply a gap of **1,000 replication-stream bytes**. This gives neither a command count nor a time interval. Samples collected at different times can mislead. After a promotion or restart, verify identity and history before establishing a new baseline.

## 10. Time-Based Freshness

For an approved replica read path, use a single observer with a monotonic clock. Write a unique marker to the primary, record the acknowledgement and poll the intended replica at a bounded interval. Record the first correct read and the last stale read. A first success after 80 ms with the last stale read at 60 ms bounds observed visibility between those samples, subject to request latency. A timeout provides a lower bound only if stale reads were actually observed. Record routing failures separately.

------------------------------------------------------------------------

# Part 6 --- Full Synchronization

## 11. Full Sync

A full synchronization establishes a fresh dataset on the replica. In Redis Open Source the primary produces an RDB snapshot for transfer and buffers subsequent changes. The replica loads the snapshot and applies the remaining stream. Diskless transfer can avoid staging a snapshot file on the primary. Account for fork and copy-on-write memory, transfer bandwidth, replica loading and catch-up. Protect a replica containing unique data before any resynchronization that could replace its contents.

------------------------------------------------------------------------

# Part 7 --- Partial Synchronization

## 12. Partial Resync

On reconnect, Redis Open Source uses PSYNC to request continuation from the replica’s known replication ID and stream position. The primary must recognize that history and retain the requested bytes. A promoted replica can retain a secondary ID for the previous history up to a cutoff. An incompatible ID can force a full sync even after a short disconnect.

------------------------------------------------------------------------

# Part 8 --- Replication Backlog

## 13. Purpose

The replication backlog retains recent replication history to support
partial resynchronization.

## 14. Approximate History Window

Estimate current coverage using **retained bytes ÷ peak stream bytes per second**. At 50 MiB/s, 1,024 MiB of retained history covers about 20.48 seconds. If only 200 MiB is populated, coverage is about four seconds. For a 30-second interruption at that rate, plan for at least 1,500 MiB before margin.

Use the primary offset delta divided by elapsed time within one replication history. Aggregate outbound traffic may include multiple copies and client responses. A zero measured rate gives no useful peak estimate. Include detection, reconnection and traffic bursts in the budget. Verify actual resync outcomes.

## 15. Peak Traffic Matters

A fixed backlog covers less time during high write traffic. Size and
validate against peak replication traffic, not daily average.

------------------------------------------------------------------------

# Part 9 --- Replica Capacity

## 16. Promotion Readiness

A replica intended for failover must support the production workload
after promotion.

Validate:

``` text
CPU
memory
network
storage
connections
persistence workload
```

## 17. Capacity Symmetry

Replicas do not always need mathematically identical resources, but they
must have proven capacity for primary duties.

------------------------------------------------------------------------

# Part 10 --- Memory and Network

## 18. Memory Headroom

Include:

``` text
dataset
replication buffers
client buffers
persistence/COW
failover workload
```

## 19. Network

Replication consumes bandwidth in addition to application traffic. Large
values and high write rates can make replication network-heavy.

------------------------------------------------------------------------

# Part 11 --- Replica Reads

## 20. Stale Read Risk

``` text
write to primary
immediate read from replica
```

may return older state.

Before using replica reads, answer:

``` text
Can reads be stale?
How stale?
Does read-your-write matter?
Does ordering matter?
```

Do not enable replica reads solely to reduce primary CPU.

------------------------------------------------------------------------

# Part 12 --- HA Control Plane

## 21. Responsibilities

| Deployment | Failover authority | Client recovery |
| --- | --- | --- |
| Redis Software | Cluster management promotes an eligible replica shard | Reconnect through the configured database endpoint and verify routing |
| Redis Open Source with Sentinel | Sentinels use quorum to declare objective failure and require majority authorization for election | A Sentinel-aware client rediscovers the primary |
| Redis Open Source Cluster | Eligible replicas seek votes from a majority of voting primaries | A cluster-aware client refreshes slot ownership and follows redirects |

Plain replication alone supplies no automatic promotion controller. With three Sentinels and quorum two, two must agree on failure and a majority must authorize failover. Do not add Sentinel to a Redis Software database.

------------------------------------------------------------------------

# Part 13 --- Failure Detection

## 22. Tradeoff

Detection that is too aggressive can fail over during transient network
problems. Detection that is too slow increases outage duration.

Use vendor-supported configuration and validate against real network
behavior.

------------------------------------------------------------------------

# Part 14 --- Planned Failover

## 23. Uses

Planned failover can support:

``` text
maintenance
node replacement
upgrade
HA validation
```

It should verify that the standby path actually works before an
emergency.

------------------------------------------------------------------------

# Part 15 --- Unplanned Failover

## 24. Examples

Process crashes, host loss and network isolation exercise different failure paths. An unavailable control-plane majority, an ineligible target or missing client routing can prevent recovery. Record a stalled failover as an incident and follow the platform escalation procedure.

------------------------------------------------------------------------

# Part 16 --- Failover Timeline

## 25. End-to-End Path

``` text
primary fails
    |
failure detection
    |
promotion
    |
routing/topology update
    |
client reconnect
    |
application stabilizes
```

Application-visible RTO includes the entire path.

------------------------------------------------------------------------

# Part 17 --- Client Recovery

## 26. Reconnection

Clients must tolerate:

``` text
connection reset
socket timeout
temporary errors
endpoint/topology change
```

Use bounded retries, backoff, jitter, and topology-aware client behavior
where required.

## 27. Retry Ambiguity

A connection can fail after Redis applied a write but before the client
received the response. Retrying a non-idempotent operation can duplicate
effects.

## 28. Idempotency

For a payment-like operation, record a unique business request ID and its result in an authoritative store with atomic uniqueness enforcement. After a timeout, check that record before deciding to retry. A deduplication key stored only on the failed primary can disappear alongside the write. Keep retry attempts within an overall deadline and preserve unknown outcomes for reconciliation.

------------------------------------------------------------------------

# Part 18 --- Stale Primary & Split Brain

## 29. Stale Primary

During some network failures, an old primary can become isolated while
another node is promoted.

Do not build custom failover by merely promoting a replica and changing
DNS.

## 30. Split Brain

Split brain can create divergent writes and conflicting authority.

Use supported Redis Enterprise/Redis HA mechanisms.

## 31. Fencing

When authority is uncertain, pause affected writes, preserve evidence from both sides and verify the current owner through the supported control plane. Ensure stale connections and routes cannot still write to the old primary. DNS changes alone leave existing connections open. Reconcile divergent operations before rejoining or rebuilding a former primary. Escalate if exclusive write authority cannot be proved.

------------------------------------------------------------------------

# Part 19 --- Failure Domains

## 32. Placement

Avoid placing all copies in the same failure domain.

Consider:

``` text
process
host
rack
availability zone
power/network domain
```

## 33. Cross-Zone

Cross-zone placement improves resilience but may add network latency,
cost, and failure-mode complexity.

## 34. Regional Failure

Local HA is not automatically cross-region disaster recovery. DR is a
separate design problem.

------------------------------------------------------------------------

# Part 20 --- Degraded Redundancy

## 35. Replica Loss

A healthy primary with a failed replica may continue serving, but
redundancy is reduced.

Treat prolonged loss of redundancy as an availability-risk incident.

## 36. Restore Redundancy

Replacement replicas may require synchronization. Monitor transfer
duration and resource impact until redundancy is restored.

------------------------------------------------------------------------

# Part 21 --- Repeated Full Sync

## 37. Warning Signal

Repeated full synchronization can indicate:

``` text
unstable network
replica restarts
insufficient backlog
resource pressure
misconfiguration
```

It can become self-amplifying under load.

------------------------------------------------------------------------

# Part 22 --- Replication and Persistence

## 38. Combined Pressure

Replication and persistence may overlap:

``` text
full sync
+
RDB/AOF work
+
high write rate
+
client reconnects
```

Capacity testing should include realistic combinations.

------------------------------------------------------------------------

# Part 23 --- Redis Enterprise Considerations

## 39. Product Awareness

In Redis Software, distinguish three controls.

- **Database replication** places a replica of each primary shard on another node and enables automatic promotion.
- **Rack/zone awareness** separates paired shards across configured failure domains. Verify that the labels match the underlying infrastructure.
- **Replica high availability** (`replica_ha`) allows the cluster to rebuild the second copy after promotion on an eligible node with enough free RAM and appropriate placement.

For example, when node A fails and its replica on B is promoted, node C needs room for the replacement. If C lacks capacity, clients may recover while the database still has just one copy of that shard. Record separate timestamps for restored service and restored redundancy.

------------------------------------------------------------------------

# Part 24 --- Kubernetes Considerations

## 40. Scheduling

Validate:

``` text
anti-affinity
zone placement
persistent volumes
pod disruption
node drains
termination grace
network policy
```

Do not allow all HA copies to land in one failure domain.

------------------------------------------------------------------------

# Part 25 --- Maintenance

## 41. Pre-Maintenance Checks

Before removing a node or replica:

``` text
confirm redundancy
confirm replication health
confirm lag
confirm target capacity
confirm client behavior
confirm rollback
```

Never intentionally remove the only healthy redundant copy.

------------------------------------------------------------------------

# Part 26 --- Rolling Upgrades

## 42. Principle

A rolling upgrade should preserve required redundancy throughout the
sequence.

Follow vendor-supported version compatibility and upgrade order.

------------------------------------------------------------------------

# Part 27 --- Observability

## 43. Primary Metrics

On Redis Open Source inspect `role`, `connected_slaves`, `master_replid`, `master_repl_offset` and each replica's state and reported offset. Compare `repl_backlog_active`, `repl_backlog_size`, `repl_backlog_first_byte_offset` and `repl_backlog_histlen`. For resyncs, use deltas of `sync_full`, `sync_partial_ok` and `sync_partial_err` in primary `INFO stats`. Reset the baseline after restarts or counter resets.

## 44. Replica Metrics

Check `master_link_status`, `master_sync_in_progress`, `slave_repl_offset` and `master_last_io_seconds_ago` where available. Time since last communication can be low while the replica is behind. Correlate with progress and a freshness probe. Never interpret an absent metric as a healthy zero.

## 45. Failover Metrics

Track:

``` text
failover count
failover duration
client error rate
client reconnect duration
observed data-loss window
```

## 46. Infrastructure

Correlate:

``` text
network latency
packet loss
CPU
memory
disk
node health
zone health
```

------------------------------------------------------------------------

# Part 28 --- Replication Lag SLO

## 47. Example

Example for a workload permitting bounded staleness. Target 99.9% of scheduled marker probes visible within one second over 30 days. Warn after three consecutive probes over two seconds and page for any confirmed delay above ten seconds. Track missing observations separately and alert on lost coverage. Define a safe routing fallback when freshness is unknown. A read freshness objective alone cannot establish the failover RPO.

------------------------------------------------------------------------

# Part 29 --- Availability SLO

## 48. Application View

Track:

``` text
successful operations
error rate
latency
failover outage duration
```

"Promotion complete" does not prove application recovery.

------------------------------------------------------------------------

# Part 30 --- Capacity Model

## 49. Inputs

Record:

``` text
dataset size
write ops/sec
write bytes/sec
replication bytes/sec
backlog bytes
replica count
network capacity
full-sync duration
failover workload
```

## 50. Failover Capacity

After promotion, the target may need to support:

``` text
full application workload
client reconnect storm
persistence
replication to remaining/new replicas
```

------------------------------------------------------------------------

# Part 31 --- Hands-On Lab

## 51. Safety

Use an exclusive disposable topology with synthetic data, independent observer and approved recovery procedure. Verify database identity, version, ACL scope, TLS, placement, resource limits, expected redundancy, outage budget and stop conditions. Change one variable at a time. Stop injection on unexpected topology changes, ambiguous write authority, resource alarms or an exceeded deadline. Restore and verify redundancy before the next exercise.

Use the platform's approved controls only. For Redis Software, avoid direct shard manipulation. If the intended fault cannot be isolated, use a tabletop scenario and leave the live result pending.

------------------------------------------------------------------------

# Part 32 --- Baseline Discovery

## 52. Traditional Redis

For Redis Software, capture the section 8 shard map, endpoint, placement, replication policy and spare capacity. For standalone Redis Open Source collect the following through an authorized observer session.

```redis
INFO server
INFO replication
INFO stats
```

Record both sides using sections 43–44. Select one known pair for resync attribution. Establish healthy links and baseline application latency first.

## 53. Test Data

From the authenticated application endpoint in a fresh lab, issue `SET tutorial:chapter35:baseline value1 NX` once. Require OK and confirm `GET tutorial:chapter35:baseline` returns exactly `value1`. Stop on collision. Record replication progress separately. A read through the same endpoint may go to the primary.

------------------------------------------------------------------------

# Part 33 --- Write-Load Generator

## 54. Python

Use the [Chapter 11 helper](./11-ttl-expiration-cache-freshness-engineering.md) saved as `ttl_connection.py` with its documented client environment, verified CA, host, port and ACL user. Limit data access to GET and SET under the lab prefix and permit PING. Run from a protected directory on an independent observer that survives the injected fault. Use a stable single database endpoint. For native Cluster or Sentinel, use the matching topology-aware client in a separate drill.

This probe attempts at most 100 immutable markers with 100 ms between attempts. It stops on the first error, collision or deadline. An in-flight request may finish later. Keep the ledger outside Redis. Each sent record denotes intent and an absent acknowledgement leaves the outcome uncertain.

```python
from secrets import token_hex
from time import monotonic_ns, sleep


def write_markers(client, log):
    start = monotonic_ns()
    for i in range(100):
        if monotonic_ns() - start >= 30_000_000_000:
            raise TimeoutError("write budget reached")
        key = f"tutorial:chapter35:{log.name}:{i}"
        print("sent", i, monotonic_ns(), file=log, flush=True)
        if client.set(key, str(i), nx=True) is not True:
            print("collision", i, monotonic_ns(), file=log, flush=True)
            raise RuntimeError("discard this run")
        print("ack", i, monotonic_ns(), file=log, flush=True)
        sleep(0.1)


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE CH35 LAB")
    try:
        with open(token_hex(12) + ".log", "x", encoding="ascii") as log:
            print("ledger", log.name, flush=True)
            write_markers(client, log)
    finally:
        client.close()
```

The observer must remain healthy. Flushing Python buffers does not guarantee survival of observer host loss. Discard incomplete or damaged ledgers. Do not resume the same run or enable retries. Use a separate availability probe for recovery timing.

------------------------------------------------------------------------

# Part 34 --- Short Replica Disconnect

## 55. Partial Resync Test

Record the current replication ID, offset, retained history and sync counters. In an isolated Open Source lab, briefly interrupt only the selected replication link with an approved fault that automatically expires. Keep the primary available and send bounded markers. Restore the link within the estimated coverage.

Look for an increase in `sync_partial_ok` with matching pair-specific logs and no full transfer for that pair. Check the link, offset convergence and marker visibility. Record elapsed time. Shared counters alone cannot identify which replica resynchronized.

------------------------------------------------------------------------

# Part 35 --- Long Replica Disconnect

## 56. Full Sync Test

Model the missing range first. A replica that has processed byte 10,000 needs byte 10,001 next. If retained history begins at 12,000, that request cannot be satisfied from the backlog. Time disconnected alone proves nothing on an idle system.

Use an approved small disposable fixture with a known missing range and strict resource and duration limits. Restore the link and correlate a `sync_full` increase with this replica's logs, transfer, loading and final catch-up. Record CPU, memory, network use, duration and client latency. A rejected partial request alone cannot prove a completed full sync. Defer if the fixture is unavailable.

------------------------------------------------------------------------

# Part 36 --- Planned Failover Lab

## 57. Procedure

1. Confirm the change scope, recovery authority, healthy target, spare capacity, synchronization and normal application probes. Save the original shard mapping. Abort before promotion if any prerequisite fails.
2. Start the independent observer and marker writer. For Redis Software use the supported planned failover workflow scoped to the approved primary shard. Keep synchronization checks enabled. The `immediate` option bypasses them and is excluded from this drill.
3. Record controller events and client observations. Verify the new role using `rladmin status shards` where supported. Check fresh writes and reads through the application endpoint, reconcile the ledger and confirm the old owner no longer accepts primary traffic.
4. Verify placement, persistence and synchronized redundancy. If recovery stalls, stop the drill and escalate. Avoid a second promotion or automatic failback while ownership or divergence remains unresolved.

------------------------------------------------------------------------

# Part 37 --- Unplanned Failure Lab

## 58. Procedure

Repeat the baseline on a restored lab. Use one approved, reversible primary failure with a watchdog and independent observer. Record failure onset, detection, promotion, routing, reconnection and stable service. Verify the recovered owner and all markers before releasing the old node for any manual rebuild. Record time at reduced redundancy separately. A planned switchover cannot substitute for this test.

------------------------------------------------------------------------

# Part 38 --- Data-Loss Window Lab

## 59. Sequential Writes

Stop the marker writer. Reject any collision, malformed record, duplicate ID within an event type, missing intent or mixed run. From one intact ledger, build sets of sent and acknowledged IDs. Confirm no eviction, expiry or external mutation. Read **each** sent key from the verified new primary through supported routing using the original ledger filename and numeric ID. Use one GET per key. Record a successful nil reply as Python `None`. A read error leaves the inventory incomplete and must never be recorded as nil.

```python
def reconcile(sent, acked, reads):
    # IDs are integers. Each completed GET returns bytes or None.
    if not sent or not acked <= sent or set(reads) != sent:
        raise ValueError("inconsistent or incomplete inventory")
    if any(type(i) is not int or not 0 <= i < 100 for i in sent):
        raise ValueError("invalid marker ID")
    if any(v is not None and type(v) is not bytes for v in reads.values()):
        raise ValueError("invalid GET result")
    missing = {i for i, v in reads.items() if v is None}
    wrong = {i for i, v in reads.items()
             if v is not None and v != str(i).encode()}
    return {
        "missing_acknowledged": sorted(acked & missing),
        "wrong_values": sorted(wrong),
        "uncertain_now_present": sorted((sent - acked) - missing - wrong),
        "uncertain_now_absent": sorted((sent - acked) & missing),
    }


print(reconcile({1, 2, 3, 4}, {1, 2, 3},
                {1: b"1", 2: None, 3: b"3", 4: b"4"}))
```

Both the highest acknowledged ID and highest recovered acknowledged ID are 3, yet ID 2 is absent. ID 4 survived with no recorded acknowledgement. Investigate every mismatch. A missing marker with an uncertain reply cannot establish whether it executed.

For time-based RPO, use the external timestamps and the last verified continuous sequence before the first gap. Report the sampling interval and uncertainty. If writes span shards, group evidence by affected shard and avoid assuming a global ordering. A count of missing markers cannot be converted directly to seconds or total business losses.

------------------------------------------------------------------------

# Part 39 --- Client Recovery Lab

## 60. Continuous Client

From a separate observer, issue a bounded application probe every 500 ms for up to two minutes, with at most one request in flight and a per-request timeout. Use unique keys for write/read checks and a topology-appropriate client. Log attempt start, result, latency, retry count and routing changes. Count missed samples explicitly. Keep bounded retries with jitter within the application deadline. Stop on the agreed safety limits. If the stability criterion in section 91 is never met, report recovery as unobserved.

------------------------------------------------------------------------

# Part 40 --- Retry Ambiguity Lab

## 61. Non-Idempotent Example

Model a counter starting at 7. The primary applies INCR, bringing it to 8, then the response is lost. Replaying the operation can produce 9 for a single request. If the original change disappeared during promotion, replay might instead produce 8. A timeout alone cannot distinguish these cases. Use the request record in section 28.

------------------------------------------------------------------------

# Part 41 --- Replica Read Lab

## 62. If Supported

Write sequential values to the primary and immediately read from a
replica.

Measure stale-read behavior and compare it with application consistency
requirements.

------------------------------------------------------------------------

# Part 42 --- Promotion Capacity Lab

## 63. Validate

After planned promotion, load-test within safe lab limits.

Measure:

``` text
CPU
memory
network
connections
latency
persistence
```

------------------------------------------------------------------------

# Part 43 --- Reconnect Storm Lab

## 64. Multiple Clients

Model a synchronized reconnect burst first. In the disposable lab begin with two clients and increase only within the approved connection and rate limits. Use the deadline and stop conditions in sections 51 and 60. Record concurrent attempts, accepted connections, throttling, CPU and application recovery. Compare with staggered reconnects using bounded exponential backoff and jitter.

------------------------------------------------------------------------

# Part 44 --- Failure Injection

## 65. Failure 1 --- Replica Process Failure

Verify service remains available and degraded-redundancy alerting works.

## 66. Failure 2 --- Primary Process Failure

Verify supported failover and application recovery.

## 67. Failure 3 --- Replication Link Loss

Observe lag, link-state telemetry, and reconnection.

## 68. Failure 4 --- Backlog Exhaustion

Use the missing-history fixture in section 56. Confirm full sync using logs and counters. Never extend an outage or generate unbounded traffic to exhaust a backlog.

## 69. Failure 5 --- Slow Replica

Throttle a lab replica and observe lag/resource behavior.

## 70. Failure 6 --- Client Reconnect Storm

Repeat section 64 within the agreed client budget. Preserve client errors and peak connection rate.

## 71. Failure 7 --- Writes During Failover

Generate sequential writes and measure acknowledged-write recovery.

## 72. Failure 8 --- Replica Read Staleness

Measure stale reads immediately after primary writes.

## 73. Failure 9 --- Undersized Replica

Model a target rated for 8,000 operations/s with a projected load of 12,000 operations/s at the same mix and latency target. The 4,000 operations/s shortfall blocks planned promotion. Rehearse only after resizing or validating a load-shedding plan. Keep the overloaded case classified as simulated.

## 74. Failure 10 --- Shared Failure Domain

Model/test primary and replica in one host/zone and demonstrate
correlated failure risk.

------------------------------------------------------------------------

# Part 45 --- Troubleshooting

## 75. Replica Link Down

Check:

``` text
primary health
replica health
network
DNS/addressing
TLS/authentication
firewall
resource pressure
```

## 76. Replication Lag Increasing

Check:

``` text
write rate
network throughput
replica CPU
replica memory
full/partial sync
large commands
host pressure
```

## 77. Frequent Full Sync

Check:

``` text
replica restarts
network instability
backlog capacity
high write traffic
resource exhaustion
```

## 78. Failover Slow

Break down:

``` text
failure detection
promotion
topology/routing update
client reconnect
application retry
```

## 79. Data Missing After Failover

Verify the database, shard, authoritative route and observation time. Preserve client timelines, replication IDs, logs and available copies before repair. Check expiry, eviction, logical deletes, ambiguous retries and promotion history. Reconcile against the authoritative business ledger. Escalate confirmed or possible loss before replay, restore or failback.

## 80. New Primary Overloaded

Check:

``` text
replica sizing
reconnect storm
read/write rate
replica rebuild
persistence activity
```

## 81. Stale Reads

Check read routing, replication lag, and consistency requirements.

## 82. Redundancy Not Restored

Ensure a healthy replica is rebuilt/synchronized after failover.

------------------------------------------------------------------------

# Part 46 --- Production Runbooks

## 83. Runbook --- Replica Down

``` text
1. Confirm primary health.
2. Confirm failed replica.
3. Check failure domain.
4. Check network/replication errors.
5. Protect remaining primary.
6. Preserve divergent data before an approved replica rebuild.
7. Monitor synchronization.
8. Verify replication healthy.
9. Verify redundancy restored.
10. Document degraded-duration exposure.
```

## 84. Runbook --- Planned Failover

``` text
1. Confirm topology.
2. Confirm replica health/lag.
3. Confirm target capacity.
4. Confirm application monitoring.
5. Execute approved failover only after sync and recovery plan checks.
6. Verify client recovery.
7. Verify writes/reads.
8. Verify persistence/replication health.
9. Verify redundancy.
10. Record RTO and anomalies.
```

## 85. Runbook --- Unplanned Primary Failure

``` text
1. Confirm primary failure.
2. Observe HA decision/promotion.
3. Avoid conflicting manual promotion.
4. Monitor client errors.
5. Verify exclusive write authority or pause writes and escalate.
6. Validate critical data.
7. Measure possible loss window.
8. Restore redundancy.
9. Monitor stability.
10. Complete incident evidence.
```

## 86. Runbook --- Replication Lag

``` text
1. Measure lag/freshness.
2. Measure write traffic.
3. Check replication link.
4. Check network capacity.
5. Check replica CPU/memory.
6. Identify sync/persistence activity.
7. Reduce avoidable pressure.
8. Restore healthy replication.
9. Confirm lag returns to baseline.
10. Review backlog/capacity.
```

## 87. Runbook --- Repeated Full Synchronization

``` text
1. Count sync events.
2. Identify affected replicas.
3. Check restart history.
4. Check network instability.
5. Measure peak replication traffic.
6. Evaluate backlog history window.
7. Check memory/network capacity.
8. Correct root cause.
9. Verify partial resync behavior.
10. Update HA capacity model.
```

------------------------------------------------------------------------

# Part 47 --- HA Design Template

## 88. Fields

``` text
Database:
Owner:
Topology:
Primary location:
Replica locations:
Failure domains:
Dataset size:
Peak write ops/sec:
Peak write bytes/sec:
Replication bytes/sec:
Replication backlog:
Approximate backlog window:
Normal lag:
Lag warning:
Lag critical:
Failover mechanism:
Failure detection:
Expected RPO:
Expected RTO:
Replica capacity:
Replica reads allowed:
Client topology awareness:
Client retry policy:
Reconnect backoff/jitter:
Persistence:
Backup:
Last planned failover test:
Last unplanned failure test:
Runbook:
```

------------------------------------------------------------------------

# Part 48 --- Failover Test Record

## 89. Evidence

Record the run ID, release, topology and affected shards, dataset and write rate, injected fault, observer clock, baseline and final roles, link and sync evidence, client errors, detection and promotion times, first success, stable recovery, redundancy restoration and any safety aborts. Attach sanitized ledger results for missing acknowledged IDs, uncertain outcomes, value mismatches and incomplete reads. Compare measured results with the agreed RPO and RTO and name the reviewer.

------------------------------------------------------------------------

# Part 49 --- RPO & RTO Worksheets

## 90. RPO Questions

``` text
What is normal replication lag?
What is P99 lag?
What happens during network congestion?
Which writes can be acknowledged before replica application?
What business loss is acceptable?
```

## 91. RTO Components

The recovery time objective (RTO) is the agreed target. Measure observed recovery from the defined interruption to sustained application success on a single observer clock. Detection, promotion, routing and reconnects can overlap, so adding their durations can double-count time.

For example, define stability as five consecutive successful write/read probes within the latency budget and without missed samples. At 500 ms intervals, successes at 3.0, 3.5, 4.0, 4.5 and 5.0 seconds establish stable service at 5.0 seconds. This meets a six-second objective. Report the first success separately. If the application never failed, record no observed interruption and state the sampling resolution.

------------------------------------------------------------------------

# Part 50 --- Topology Review

## 92. Questions

``` text
Can one host failure remove all copies?
Can one zone failure remove all copies?
Can the replica handle primary load?
Can clients discover the new primary?
Can replication recover after network loss?
Is backlog sufficient for expected interruptions?
```

------------------------------------------------------------------------

# Production Acceptance Checklist

## 93. Replication & HA Engineering

-   [ ] HA topology documented.
-   [ ] Primary and replicas identified.
-   [ ] Failure domains documented.
-   [ ] Replication mode understood.
-   [ ] Asynchronous-loss implications accepted.
-   [ ] Replication/product metrics monitored.
-   [ ] Replication-link alerts configured.
-   [ ] Replication lag monitored.
-   [ ] Lag thresholds tied to RPO.
-   [ ] Replication backlog understood.
-   [ ] Backlog window estimated at peak traffic.
-   [ ] Partial resynchronization tested.
-   [ ] Full synchronization tested.
-   [ ] Full-sync resource impact measured.
-   [ ] Replica capacity validated.
-   [ ] Replica memory headroom validated.
-   [ ] Replica-read consistency reviewed.
-   [ ] Client reconnect behavior tested.
-   [ ] Retry ambiguity reviewed.
-   [ ] Planned failover tested.
-   [ ] Unplanned failover tested.
-   [ ] Application-visible RTO measured.
-   [ ] Data-loss window measured.
-   [ ] Reconnect storm tested.
-   [ ] Redundancy restoration tested.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 94. Questions

1.  What problem does Redis replication solve?
2.  How is replication different from persistence?
3.  Why can asynchronous replication lose acknowledged writes?
4.  What is replication lag?
5.  What is a replication offset?
6.  Why is offset distance not directly time lag?
7.  What is full synchronization?
8.  What is partial synchronization?
9.  What is the replication backlog?
10. Why does high write traffic reduce backlog history time?
11. Why can full sync be expensive?
12. Why must failover replicas have production capacity?
13. Why can replica reads be stale?
14. What is planned failover?
15. What is unplanned failover?
16. What contributes to application-visible RTO?
17. Why must clients reconnect correctly?
18. What is retry ambiguity?
19. Why does idempotency matter during failover?
20. What is split brain?
21. What is stale-primary risk?
22. Why should replicas span failure domains?
23. Why does local HA not equal regional DR?
24. Why is replica loss an incident if service remains available?
25. What can repeated full sync indicate?
26. Why should persistence and replication be monitored separately?
27. Why test failover under write load?
28. How can an observed data-loss window be measured?
29. Why must redundancy be restored after failover?
30. What must pass before Redis HA is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 95. Lab Completion

Record live, simulated, failed, deferred or inapplicable for each exercise. Attach evidence and keep unexecuted live checks open.

-   [ ] Inspected replication topology.
-   [ ] Captured replication baseline.
-   [ ] Generated write load.
-   [ ] Observed replication progress.
-   [ ] Disconnected replica.
-   [ ] Tested short disconnect.
-   [ ] Observed partial resync where supported.
-   [ ] Tested long disconnect.
-   [ ] Observed full sync where supported.
-   [ ] Measured full-sync impact.
-   [ ] Executed planned failover.
-   [ ] Simulated unplanned primary failure.
-   [ ] Measured application RTO.
-   [ ] Ran sequential-write loss test.
-   [ ] Measured observed loss window.
-   [ ] Tested client recovery.
-   [ ] Reviewed retry ambiguity.
-   [ ] Tested replica-read staleness.
-   [ ] Validated promoted replica capacity.
-   [ ] Tested reconnect storm.
-   [ ] Tested shared failure-domain risk.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed HA design template.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 96. Lab Cleanup

End fault injection, remove test-only restrictions, stop probes and verify healthy routing and synchronized replicas. Preserve sanitized evidence outside the deployment. Match the exclusive lab resources against the approved inventory before retiring them through the lab supervisor. If ownership is unclear, stop and escalate. Avoid broad key deletion and manual topology changes.

------------------------------------------------------------------------

# 97. Key Takeaways

1.  Replication improves availability but is separate from persistence
    and backup.
2.  Redis replication is commonly asynchronous.
3.  Acknowledged writes can therefore have a failover loss window.
4.  Replication offsets show progress but are not directly elapsed-time
    lag.
5.  Full synchronization is much more expensive than partial
    synchronization.
6.  The replication backlog enables partial resynchronization when
    sufficient history remains.
7.  Backlog history shrinks in time as write traffic increases.
8.  Repeated full synchronization is an operational warning.
9.  Failover replicas must have sufficient production capacity.
10. Replica reads can violate read-after-write expectations.
11. Application RTO includes detection, promotion, routing, reconnect,
    and stabilization.
12. Client retry behavior is part of Redis HA.
13. Connection failure can make write outcome ambiguous.
14. Idempotency protects business operations from ambiguous retries.
15. Supported HA mechanisms are needed to manage stale-primary and
    split-brain risks.
16. Primary and replicas should span meaningful failure domains.
17. Replica loss reduces redundancy even when the application remains
    available.
18. Full sync, persistence, reconnects, and production traffic can
    overlap after failure.
19. HA tests must measure application behavior, not only infrastructure
    promotion.
20. Sequential-write testing can empirically measure failover loss.
21. Replica-read behavior must match application consistency
    requirements.
22. Planned failover is a valuable readiness exercise.
23. Unplanned failover must also be tested safely.
24. Redundancy must be restored after promotion.
25. Production HA is proven through measured RPO, RTO, failover, client
    recovery, and topology resilience.

------------------------------------------------------------------------

# 98. References

Verify support against the deployed product and release.

- [Redis Software database replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Redis Software replica high availability](https://redis.io/docs/latest/operate/rs/databases/configure/replica-ha/)
- [Redis Software planned shard failover](https://redis.io/docs/latest/operate/rs/references/cli-utilities/rladmin/failover/)
- [Redis Open Source replication, IDs and PSYNC](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- [Sentinel quorum and elections](https://redis.io/docs/latest/operate/oss_and_stack/management/sentinel/)
- [Redis Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [INFO replication and statistics](https://redis.io/docs/latest/commands/info/)
- [WAIT acknowledgement semantics](https://redis.io/docs/latest/commands/wait/)
- [SET conditional writes](https://redis.io/docs/latest/commands/set/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 36 — Redis Backup, Restore & Disaster Recovery Engineering](36-redis-backup-restore-disaster-recovery-engineering.md)

Chapter 36 will cover backup vs. persistence, backup objectives,
frequency, retention, restore points, backup storage, encryption, access
control, logical-deletion recovery, restore validation, restore
performance, RPO/RTO, regional/site failure, DR architecture, recovery
drills, failure injection, observability, troubleshooting, production
runbooks, and acceptance validation.
