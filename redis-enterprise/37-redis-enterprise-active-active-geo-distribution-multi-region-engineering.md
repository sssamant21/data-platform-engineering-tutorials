# Chapter 37 — Redis Enterprise Active-Active, Geo-Distribution & Multi-Region Engineering

[← Previous · 36](36-redis-backup-restore-disaster-recovery-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 38 →](38-redis-enterprise-security-authentication-authorization-tls-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 4 — Messaging, Persistence, HA & Geo\
**Level:** Advanced → Production Multi-Region Redis Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Application Architects, Developers\
**Lab type:** Active-Active topology discovery, local-region writes,
CRDT behavior, geo-replication, conflict testing, network-partition
simulation, region-loss testing, region rejoin, application routing,
latency/capacity measurement, observability, troubleshooting, runbooks,
and production acceptance

------------------------------------------------------------------------

# 1. Objective

Chapters 35 and 36 covered local high availability and historical recovery. Here, one Redis Software Active-Active database spans at least two participating clusters. Each cluster hosts an instance with its own endpoint. An application can write locally while another region updates the same logical data. Syncer processes exchange changes asynchronously.

This chapter explains how to predict the outcome of conflicting updates, measure remote visibility, size a surviving region, and decide when to return traffic after a disruption. The examples assume two distinct regional instances of the same database. Two unrelated databases behind a global load balancer have no shared replication history.

------------------------------------------------------------------------

# 2. Core Production Principle

Redis Active-Active provides **strong eventual consistency**. Instances that have received the same updates converge according to the data type's conflict rules. While updates are in transit, local results can differ. A successful local write gives no proof that a remote region has received it.

Keep three questions separate. Did the local operation succeed? Has the remote application observed it? Does the converged state satisfy the business rule? Each question needs its own evidence.

------------------------------------------------------------------------

# Part 1 --- Why Multi-Region?

## 3. Goals

Common goals include:

``` text
low-latency local access
regional availability
regional write capability
reduced dependence on one region
global application architecture
```

------------------------------------------------------------------------

# Part 2 --- Single-Region HA vs. Active-Active

## 4. Single-Region HA

Typical local HA:

``` text
primary
+
replica
+
failover
```

One node/shard is authoritative for writes at a time.

## 5. Active-Active

Active-Active permits supported writes in multiple participating regions
and reconciles state through geo-distributed semantics.

These are different architectures.

------------------------------------------------------------------------

# Part 3 --- Why Simple Dual-Primary Is Unsafe

## 6. Concurrent Writes

Suppose Region A applies `SET user:1:tier gold` and Region B applies `SET user:1:tier platinum`. Both commands are valid string assignments. With independent databases, the two values can remain different indefinitely. With Active-Active, the instances converge on one assignment, but the result may conflict with a business rule that the highest tier must prevail. Decide who owns tier changes before choosing this model.

------------------------------------------------------------------------

# Part 4 --- CRDT Concept

## 7. Conflict-Free Replicated Data Types

CRDTs are data structures designed so replicas can process updates
independently and later converge according to defined rules.

Conceptually:

``` text
Region A updates state
Region B updates state
        |
        v
updates exchanged
        |
        v
deterministic merge
        |
        v
converged state
```

Exact Redis Enterprise Active-Active behavior depends on supported
commands, data types, and product version.

------------------------------------------------------------------------

# Part 5 --- Convergence

## 8. Meaning

Consider two writes concurrent when neither writer's local instance has observed the other's update. Similar client timestamps alone cannot prove concurrency. After writes stop, allow outstanding updates to arrive and compare the expected values at every participating instance. For ongoing traffic use immutable markers and a defined observation window. Optional causal consistency can preserve dependencies during synchronization. It does not provide immediate global visibility or a single global transaction order.

------------------------------------------------------------------------

# Part 6 --- Local Write Latency

## 9. Benefit

An application can often write to its local Active-Active region without
waiting for a full cross-region round trip.

This can improve application latency.

------------------------------------------------------------------------

# Part 7 --- Remote Visibility

## 10. Replication Delay

A write accepted in Region A needs time to reach Region B.

Delay depends on:

``` text
network RTT
network congestion
replication backlog
write volume
region health
product processing
```

------------------------------------------------------------------------

# Part 8 --- Application Consistency

## 11. Read-After-Write

If an application writes in Region A and immediately reads in Region B,
the new state may not yet be visible.

Applications must define whether this is acceptable.

------------------------------------------------------------------------

# Part 9 --- Session Affinity

## 12. Routing Strategy

Where appropriate, keeping a user's immediate read/write path in one
region can reduce cross-region visibility surprises.

Do not treat affinity as a substitute for correct distributed semantics.

------------------------------------------------------------------------

# Part 10 --- Global Routing

## 13. Possible Inputs

Routing may consider:

``` text
user geography
region health
latency
capacity
compliance
maintenance
```

Routing logic must understand Redis regional availability.

------------------------------------------------------------------------

# Part 11 --- Region-Local Dependency

## 14. Preferred Path

A common architecture is:

``` text
regional application
    |
    v
regional Redis endpoint
```

rather than forcing every operation across regions.

------------------------------------------------------------------------

# Part 12 --- Network RTT

## 15. Geo Distance

Inter-region latency can be tens or hundreds of milliseconds depending
on geography and network.

Measure real RTT.

Do not use same-AZ latency assumptions for geo replication.

------------------------------------------------------------------------

# Part 13 --- Replication Bandwidth

## 16. Capacity

Geo replication consumes network bandwidth.

Capacity planning must include:

``` text
write rate
value size
metadata/replication overhead
number of participating regions
recovery/catch-up traffic
```

------------------------------------------------------------------------

# Part 14 --- Write Amplification

## 17. Multiple Regions

A write may need to propagate to multiple remote regions.

Increasing region count can increase replication traffic and operational
complexity.

------------------------------------------------------------------------

# Part 15 --- Data-Type Semantics

## 18. Critical Requirement

Conflict behavior can differ by Redis data type and operation.

Do not generalize:

``` text
"CRDT automatically merges everything exactly how the business wants."
```

Validate each application's commands and data types against official
Redis Enterprise Active-Active support and semantics.

------------------------------------------------------------------------

# Part 16 --- String-Like State

## 19. Concurrent Assignment

For ordinary strings, Redis uses last-write-wins conflict resolution. When the replication mechanism cannot establish operation order, it uses the wall-clock timestamps attached to operations. Monitor server clock skew. A client request timestamp cannot identify the winner reliably. If two regions independently replace a JSON document stored as one string, one complete assignment survives. There is no field-by-field reconciliation of that string.

------------------------------------------------------------------------

# Part 17 --- Counters

## 20. Concurrent Increments

On a fresh key, an INCRBY of 7 in A and an independent INCRBY of 3 in B converge to 10 when both are applied once. Redis documents 59-bit Active-Active counters. Validate ranges at the application boundary. Keep the counter workload separate from SET, resets, expiry and delete operations. If a client loses a reply and repeats an increment, both executions may contribute to the total.

------------------------------------------------------------------------

# Part 18 --- Sets

## 21. Concurrent Membership

Sets use observed-remove semantics. A region can remove only additions it has seen. If B adds a new member while A removes that unseen member, the addition survives synchronization. A later removal after the addition is observed can remove it. This matters for access revocation. Use an authoritative authorization check if revocation must immediately take effect everywhere.

------------------------------------------------------------------------

# Part 19 --- Hashes

## 22. Field-Level Behavior

A hash tracks field membership using observed-remove semantics. Independent writes to different fields can both survive. Concurrent assignments of ordinary strings to the same field follow string conflict rules. Field updates can survive a removal that did not observe them. Review counter fields separately. Even if each field resolves correctly, the combination of fields might violate a business invariant.

------------------------------------------------------------------------

# Part 20 --- Lists / Ordered Data

## 23. Ordering Complexity

Concurrent insertions can converge to a consistent list order. Two regions can also both pop the same locally visible item before exchanging updates. A converged list cannot undo duplicate shipments or payments. Before using a list as a work queue, require a unique business event ID and a durable downstream duplicate check.

------------------------------------------------------------------------

# Part 21 --- Streams

## 24. Event Semantics

Prefer server-generated IDs with `XADD ... *`. Concurrent producers supplying the same explicit ID in different regions can produce duplicate IDs after synchronization. A remote entry arriving behind a reader's cursor can be skipped by XREAD.

Redis documents replication of group creation and destruction and consecutive XACK operations. Consumers are local. Do not assume that all pending-entry and delivery metadata follows a regional move. Test consumer recovery, reconcile against business event IDs and make downstream effects idempotent.

------------------------------------------------------------------------

# Part 22 --- Modules

## 25. Compatibility

Redis modules/features may have specific Active-Active support
constraints.

Validate:

``` text
module
version
data type
command
conflict behavior
```

before production use.

------------------------------------------------------------------------

# Part 23 --- Unsupported Commands

## 26. Design Review

Some commands or patterns may not be supported or may have special
semantics in Active-Active databases.

Create an application command inventory and validate it against current
Redis Enterprise documentation.

------------------------------------------------------------------------

# Part 24 --- Command Inventory

## 27. Template

``` text
Application:
Key pattern:
Redis type:
Commands:
Write region:
Read region:
Concurrent writers:
Conflict expectation:
Active-Active support validated:
```

------------------------------------------------------------------------

# Part 25 --- Network Partition

## 28. Scenario

Suppose:

``` text
Region A <X> Region B
```

but both regional Redis deployments remain available locally.

Each region may continue processing supported local operations according
to Active-Active behavior.

When connectivity returns, updates must converge.

------------------------------------------------------------------------

# Part 26 --- Partition Tradeoff

## 29. Availability vs. Immediate Consistency

Multi-region writable systems intentionally make tradeoffs.

Applications must tolerate temporary regional differences if they want
continued regional writes during network separation.

------------------------------------------------------------------------

# Part 27 --- Partition Duration

## 30. Backlog

Redis Software has separate backlogs for local shard replication and cross-cluster synchronization. If the required history is retained, the syncer can transfer missing operations. A gap outside retained history can require a full synchronization with an RDB transfer followed by incremental changes. Long outages at high write rates raise that risk. Check actual synchronization mode and traffic before forecasting recovery.

------------------------------------------------------------------------

# Part 28 --- Region Loss

## 31. Scenario

If A is unreachable, B may still serve local requests. Determine whether A is isolated, temporarily unavailable or permanently lost. Writes acknowledged only in A may be absent from B. If A is destroyed before replication, waiting for convergence cannot recover those writes. Preserve independent operation records, check the application's tolerance for stale data and suspend unsafe operations until reconciled.

------------------------------------------------------------------------

# Part 29 --- Regional Application Failover

## 32. Dependencies

Failing application traffic to another region may require:

``` text
DNS/global load balancing
application capacity
Redis endpoint configuration
secrets
TLS
downstream services
```

------------------------------------------------------------------------

# Part 30 --- Rejoining a Region

## 33. Recovery

Distinguish a returning participant with intact state from a permanently lost cluster. Verify the Active-Active database identity and membership before allowing the existing participant to catch up. A replacement or membership change needs the supported recovery workflow for that release. Preserve any surviving local state and review unreplicated writes before rebuilding. Avoid ad hoc imports into a live participant.

------------------------------------------------------------------------

# Part 31 --- Rejoin Capacity

## 34. Catch-Up Load

A returning region may need to process substantial accumulated changes.

Plan:

``` text
network headroom
CPU
memory
replication capacity
application routing
```

------------------------------------------------------------------------

# Part 32 --- Regional Maintenance

## 35. Controlled Drain

Before maintenance:

``` text
confirm other regions healthy
confirm application routing
confirm capacity
reduce/drain traffic if required
perform maintenance
verify convergence
restore traffic
```

------------------------------------------------------------------------

# Part 33 --- Region Count

## 36. Complexity

More regions can improve locality/resilience but increase:

``` text
network traffic
failure combinations
routing complexity
operational testing
cost
```

Use only the regions required by business objectives.

------------------------------------------------------------------------

# Part 34 --- Placement

## 37. Failure Independence

Participating regions should represent meaningful independent failure
domains.

Do not call two zones in one region "multi-region."

------------------------------------------------------------------------

# Part 35 --- Capacity Planning

## 38. Each Region

A region may need enough capacity for:

``` text
normal local traffic
failover traffic from another region
replication catch-up
maintenance
```

------------------------------------------------------------------------

# Part 36 --- N-1 Capacity

## 39. Region Failure

N−1 means maintaining the required service after losing one region. If A handles 6,000 requests/s and B handles 4,000, B must handle 10,000 requests/s when all of A moves to B. A measured safe limit of 9,000 leaves a shortfall of 1,000 requests/s. Test both directions with the actual command mix, connection churn, background synchronization and latency target.

------------------------------------------------------------------------

# Part 37 --- Catch-Up Plus Failover

## 40. Combined Pressure

For one direction of partial synchronization, estimate catch-up time from the outstanding work and the **net** rate at which it drains. Use consistent byte units measured at the same processing stage. The application rate in requests/s is not a substitute for incoming replication MiB/s.

```python
def estimate(pending_mib, incoming_mib_s, applied_mib_s):
    if any(type(x) is not int or x < 0
           for x in (pending_mib, incoming_mib_s, applied_mib_s)):
        raise ValueError("use nonnegative integers")
    if pending_mib == 0:
        return 0
    spare = applied_mib_s - incoming_mib_s
    if spare <= 0:
        return None
    return (pending_mib + spare - 1) // spare


print(estimate(12000, 40, 65))
```

The result is 480 seconds. At 65 MiB/s applied and 40 MiB/s arriving, the backlog shrinks by 25 MiB/s. A result of `None` means that these steady rates cannot drain a nonempty backlog. Recalculate after a workload change. This model excludes full synchronization, variable throughput and application validation.

------------------------------------------------------------------------

# Part 38 --- Memory Capacity

## 41. Data Footprint

Budget for local primary and replica data, CRDT metadata, modules, both replication backlogs, client buffers and persistence overhead. Measure on each cluster under representative writes and deletes. The Redis Software planning guide documents an 80% memory threshold for Active-Active eviction when eviction is enabled. Verify the deployed release and policy and alert before the applicable threshold. With no eviction, plan for rejected writes under memory pressure.

------------------------------------------------------------------------

# Part 39 --- Network Capacity Model

## 42. Inputs

Record:

``` text
peak writes/sec
average write bytes
peak write bytes
regions
geo replication throughput
RTT
catch-up throughput
```

------------------------------------------------------------------------

# Part 40 --- Latency Model

## 43. Separate Paths

Measure:

``` text
application -> local Redis
region A -> region B network
write -> remote visibility
partition recovery -> convergence
```

These are different latency metrics.

------------------------------------------------------------------------

# Part 41 --- Conflict Rate

## 44. Application Metric

Track how often the same logical entities are concurrently updated in
different regions.

High conflict frequency can indicate that the data model or routing
strategy needs redesign.

------------------------------------------------------------------------

# Part 42 --- Ownership Strategy

## 45. Reduce Conflicts

Some applications reduce conflict frequency by assigning a logical "home
region" for particular entities while retaining Active-Active
resilience.

This is an application architecture choice, not a Redis requirement.

------------------------------------------------------------------------

# Part 43 --- Hot Global Keys

## 46. Risk

A globally hot key can create:

``` text
local CPU pressure
replication traffic
conflict frequency
cross-region churn
```

Avoid unnecessary global coordination through one key.

------------------------------------------------------------------------

# Part 44 --- Rate Limiting

## 47. Global Limits

Suppose the global allowance is 100 requests and each isolated region sees 90 used. If both admit another 10, the converged count can reach 110. Correct counting cannot retract accepted requests. Use explicit regional quotas whose sum fits the global limit, or coordinate strict admission through an authoritative service. Define what happens when that service is unavailable.

------------------------------------------------------------------------

# Part 45 --- Distributed Locks

## 48. Caution

Two isolated instances may both accept a conditional create such as SET NX for the same absent key. A later winning value cannot undo work performed by both callers. For exclusive ownership, require a coordination service with appropriate consistency and an enforceable fencing token at the protected resource.

------------------------------------------------------------------------

# Part 46 --- Uniqueness

## 49. Global Uniqueness

Requirements such as:

``` text
username must be globally unique
order number allocated exactly once
inventory must never oversell
```

may require stronger coordination or an authoritative system designed
for those invariants.

Do not rely on eventual convergence alone for strict global invariants.

------------------------------------------------------------------------

# Part 47 --- Source of Truth

## 50. Define

For every Active-Active use case document:

``` text
Is Redis authoritative?
Is Redis derived?
Can data be rebuilt?
What consistency is required?
```

------------------------------------------------------------------------

# Part 48 --- Backup

## 51. Still Required Where Applicable

Active-Active protects regional availability.

It does not replace historical backup.

A logical mistake can propagate across regions.

------------------------------------------------------------------------

# Part 49 --- Security

## 52. Regional Controls

Verify client TLS and ACLs, inter-cluster connectivity and encryption, secrets, audit controls and backup access in each region. Active-Active replicates data. Manage configuration and Lua scripts separately. Compare deployed versions, permissions and script availability before admitting failover traffic.

------------------------------------------------------------------------

# Part 50 --- Compliance

## 53. Data Residency

Multi-region replication may copy data across geographic or regulatory
boundaries.

Confirm data residency and compliance requirements before enabling geo
distribution.

------------------------------------------------------------------------

# Part 51 --- Observability

## 54. Regional Dashboard

For every region track:

``` text
availability
CPU
memory
latency
connections
ops/sec
network
database health
```

------------------------------------------------------------------------

## 55. Geo Dashboard

Inspect each source-to-destination path using the labels present in the deployed monitoring endpoint. Examples from Redis Software Prometheus metrics v2 follow.

| Metric | Interpretation |
| --- | --- |
| `database_syncer_current_status` | 0 in sync. Investigate nonzero values using the deployed mapping below. |
| `database_syncer_dst_connectivity_state` | 1 connected, 0 disconnected |
| `database_syncer_lag_ms` | Source-to-destination lag in milliseconds |
| `database_syncer_dst_repl_offset` | Last acknowledged replication position in bytes |
| `database_syncer_rdb_transferred` and `database_syncer_rdb_size` | Full-sync bytes transferred and source RDB size |

The [v2 metric table](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v2/) labels 1 as out of sync. The [migration guide](https://redis.io/docs/latest/operate/rs/monitoring/metrics_stream_engine/prometheus-metrics-v1-to-v2/) assigns 1 to syncing and 2 to out of sync. Both use 0 for in sync. Before paging on a specific code, check the exporter HELP text and observe a controlled transition on the installed release. Treat missing series as unknown. Compare lag and a client visibility probe for the affected direction.

A connected path may still be catching up. Check each direction separately and compare with section 63. A successful marker read covers one key and path.

------------------------------------------------------------------------

## 56. Application Dashboard

Track:

``` text
request region
Redis region
local latency
remote visibility delay
conflict-related business errors
failover routing
```

------------------------------------------------------------------------

# Part 52 --- Alerting

## 57. Examples

Alert on:

``` text
region disconnected
geo replication unhealthy
replication delay above SLO
catch-up not progressing
regional database unhealthy
network RTT abnormal
regional capacity exhausted
```

------------------------------------------------------------------------

# Part 53 --- SLOs

## 58. Define Separately

Define local success rate and latency, syncer lag, end-to-end remote visibility, routing recovery and time to verified convergence separately. For example, require 99% of scheduled A-to-B probes to observe the marker within one second of local acknowledgement over seven days. Repeat independently for B-to-A. Count errors and missed probes explicitly, track observer outages, and report deadline misses alongside successful sample percentiles. This example is a teaching target, not a vendor guarantee.

------------------------------------------------------------------------

# Part 54 --- Hands-On Lab

## 59. Safety

Use an exclusive disposable two-cluster Active-Active database with synthetic data. Verify both regional identities, authenticated TLS connections, approved network scope, recovery owner, workload limits and automatic fault expiry. Keep production routes and shared infrastructure outside the drill. Use one fault at a time. Stop on unexpected routing, resource alarms, uncertain write outcomes or exceeded deadlines. Restore connectivity and verify health before the next exercise.

For sections 64–67, first read section 68. Use a short approved separation to demonstrate concurrent updates, or model them offline. Without evidence that neither side saw the other operation, record concurrency as unverified. Keep simulated and live results separate.

------------------------------------------------------------------------

# Part 55 --- Lab Topology

## 60. Two Regions

Follow the Redis Software creation workflow for the deployed release. Record the common Active-Active database ID, two participating cluster IDs, instance endpoints, shard layout, product version, supported commands and security settings. Verify regional routing independently. Two DNS names can resolve to the same instance.

Start with healthy synchronization in both directions, no other writers and absent fixture keys at both endpoints. Use the exact keys below only once on this fresh topology. On repetition, provision fresh fixtures. Record write acknowledgements and final reads outside Redis. For manual checks poll at most once a second for 60 seconds after connectivity is restored. Mark unresolved results inconclusive and investigate.

------------------------------------------------------------------------

# Part 56 --- Baseline

## 61. Region A

In the authenticated Region A console, use the fresh fixture.

```redis
SET tutorial:chapter37:region-a hello-from-a NX
INCR tutorial:chapter37:counter
```

Require OK and 1. Verify both values locally and then through B using GET. Wait for both reads to match before continuing. A nil SET reply, unexpected count or lost acknowledgement invalidates the trial. Never retry an uncertain increment.

------------------------------------------------------------------------

# Part 57 --- Region B

## 62. Local Write

After B sees counter 1, issue these commands in B.

```redis
SET tutorial:chapter37:region-b hello-from-b NX
INCR tutorial:chapter37:counter
```

Expect OK and 2. From both endpoints read the two greeting keys and counter. Require both greetings and counter 2. This is a sequential baseline. Section 64 tests concurrency independently.

------------------------------------------------------------------------

# Part 58 --- Visibility Timer

## 63. Python Concept

Use the [Chapter 11 helper](./11-ttl-expiration-cache-freshness-engineering.md) saved as `ttl_connection.py` with its documented redis-py environment. Set `A_REDIS_HOST`, `A_REDIS_PORT`, `A_REDIS_CA` and `A_REDIS_USER`, plus the corresponding B variables. Grant PING and scope GET and SET to the visibility prefix. Confirm the correct instance at each interactive password prompt. Run in a dedicated single-threaded process because the adapter temporarily changes environment variables.

One observer uses a monotonic clock for both endpoints. The timer starts after the local write reply and stops when an exact remote read completes. A unique key avoids interference between samples. NX is a local collision check only.

```python
import os
from secrets import token_hex
from time import monotonic_ns, sleep
from unittest.mock import patch


def region(side):
    from ttl_connection import connect_approved
    names = ("REDIS_HOST", "REDIS_PORT", "REDIS_CA", "REDIS_USER")
    settings = {name: os.environ[side + "_" + name] for name in names}
    with patch.dict(os.environ, settings):
        return connect_approved("DISPOSABLE CH37 " + side)


def probe(source, remote, clock=monotonic_ns, pause=sleep):
    key = "tutorial:chapter37:visibility:" + token_hex(16)
    marker = token_hex(16).encode()
    print("probe", key, flush=True)
    if source.get(key) is not None or remote.get(key) is not None:
        raise ValueError("unexpected existing marker")
    sent = clock()
    if source.set(key, marker, nx=True) is not True:
        raise RuntimeError("write not confirmed")
    ack = clock()
    deadline = ack + 5_000_000_000
    polls = 0
    while clock() < deadline and polls < 100:
        value = remote.get(key)
        polls += 1
        observed = clock()
        if observed > deadline:
            break
        if value == marker:
            return {"write_ms": (ack - sent) / 1e6,
                    "ack_to_read_ms": (observed - ack) / 1e6,
                    "polls": polls}
        if value is not None:
            raise ValueError("unexpected remote value")
        pause(0.05)
    raise TimeoutError("marker not confirmed within observation budget")


if __name__ == "__main__":
    endpoints = {(os.environ[s + "_REDIS_HOST"].lower().rstrip("."),
                  int(os.environ[s + "_REDIS_PORT"])) for s in ("A", "B")}
    if len(endpoints) != 2:
        raise ValueError("distinct regional endpoints required")
    a = region("A")
    try:
        b = region("B")
        try:
            print("A to B", probe(a, b))
            print("B to A", probe(b, a))
        finally:
            b.close()
    finally:
        a.close()
```

The observation includes polling and observer-to-endpoint latency. The remote copy could already be visible by the time the write reply arrives. Report the observer location, direction, local write latency, poll count and measured interval. A five-second observation budget limits accepted results. An in-flight socket operation can finish later. Stop on an error, preserve the run key and record the failed direction. The reverse path remains untested if the first probe aborts. Never infer pure replication time or a database-wide guarantee from this probe.

------------------------------------------------------------------------

# Part 59 --- Concurrent Counter Lab

## 64. Procedure

On a fresh key during the section 68 separation, run `INCRBY tutorial:chapter37:total 7` once in A and `INCRBY tutorial:chapter37:total 3` once in B. Require local replies 7 and 3. After reconnection, GET must eventually return 10 in both regions. If a reply was lost, record an uncertain result instead of reissuing the increment. Exclude resets, eviction and unrelated writers.

------------------------------------------------------------------------

# Part 60 --- Concurrent Assignment Lab

## 65. Procedure

During separation issue `SET tutorial:chapter37:tier gold` in A and `SET tutorial:chapter37:tier platinum` in B. Require OK and check each local value. After healing, both GET replies must agree on one submitted value. Compare with section 19. Without authoritative operation ordering or server timestamps, the trial demonstrates agreement only. Do not declare a specific region the expected winner.

------------------------------------------------------------------------

# Part 61 --- Hash Conflict Lab

## 66. Separate Fields

During separation, A runs `HSET tutorial:chapter37:profile city Boston` and B runs `HSET tutorial:chapter37:profile color blue`. After healing, HGET for each field must return the corresponding value in both regions. In a separate trial, assign the same field `color` to red in A and green in B. Expect a common submitted color after synchronization and the unchanged city. Record any missing field as a failure.

------------------------------------------------------------------------

# Part 62 --- Set Conflict Lab

## 67. Membership

Start with `SADD tutorial:chapter37:members base` in A and wait for B to see base. During separation, B adds new using `SADD tutorial:chapter37:members new`. A issues `SREM tutorial:chapter37:members new` before observing the addition and should receive 0. After healing, both regions must contain base and new. Once A has seen new, repeat the removal in A. Require 1 and verify both regions eventually contain only base. Compare membership without relying on output order.

------------------------------------------------------------------------

# Part 63 --- Network Partition Lab

## 68. Disposable Environment

1. Verify healthy links and approved baseline readings. Set an automatic expiry within the lab outage budget and confirm an independent recovery path.
2. Use a supported lab control to isolate only the intended geo link. Confirm local service and separation in both directions. Never disable shared routing or management access.
3. Execute one bounded fixture from sections 64–67. Save the command, region, response and local read for each operation.
4. Restore the link immediately after the fixture, including on error. Confirm restoration independently of the timer.
5. Record time to reconnect, synchronization mode, catch-up progress and time to matching expected state. Require healthy telemetry and three consecutive matching checks one second apart within the section 60 budget. A matching sample alone cannot certify all shards.

------------------------------------------------------------------------

# Part 64 --- Partition Duration Test

## 69. Compare

Test:

``` text
short partition
longer partition
```

Measure:

``` text
pending changes
catch-up time
network throughput
CPU
application latency
```

------------------------------------------------------------------------

# Part 65 --- Region Loss Lab

## 70. Simulate

Start with a reversible routing simulation that withdraws only the disposable application path to A. Verify client reconnection to B, capacity, critical business checks and acknowledged-write reconciliation. Label this a routing test. A true regional outage requires a separately isolated, approved fault. Measure from disruption to stable validated application service, and distinguish unknown write outcomes from confirmed losses.

------------------------------------------------------------------------

# Part 66 --- Region Rejoin Lab

## 71. Restore

Keep returning traffic gated until the participant identity, local HA, security settings, both replication directions and test fixtures are verified. Check unresolved writes against independent evidence. Route a small canary workload, then increase gradually under the defined latency and error limits. Roll back the routing increment on regression. Avoid deleting or recreating a participant to clear lag.

------------------------------------------------------------------------

# Part 67 --- Failover Capacity Lab

## 72. N-1 Load

Route representative Region A workload to Region B in the lab.

Measure:

``` text
CPU
memory
network
connections
latency
geo replication
```

------------------------------------------------------------------------

# Part 68 --- Hot-Key Lab

## 73. Global Hot Key

Start with a maximum of ten synthetic increments per region at one per second on a fresh shared counter. Compare with the same traffic on two fresh region-owned counters. Record acknowledged operations, final totals, CPU, latency and replication traffic. Stop on the first uncertain write or safety limit. This small exercise checks instrumentation. Higher-rate testing requires a separate approved load profile.

------------------------------------------------------------------------

# Part 69 --- Application Routing Lab

## 74. Test

Validate:

``` text
normal regional routing
Region A unavailable
Region B unavailable
region restored
```

Measure client recovery and endpoint behavior.

------------------------------------------------------------------------

# Part 70 --- Failure Injection

## 75. Failure 1 --- Geo Link Loss

Disconnect Region A from Region B while preserving local service.

Validate local availability and eventual convergence.

## 76. Failure 2 --- Region A Loss

Verify Region B application and Redis capacity.

## 77. Failure 3 --- Region B Loss

Verify Region A application and Redis capacity.

## 78. Failure 4 --- Long Partition

Model section 40 first. Only extend an isolated trial within its preapproved automatic expiry and resource budget. Record partial versus full synchronization and leave unobserved modes pending.

## 79. Failure 5 --- Concurrent Same-Key Writes

Write conflicting values from both regions and validate documented
semantics.

## 80. Failure 6 --- Hot Global Key

Generate high cross-region churn and observe impact.

## 81. Failure 7 --- Application Misrouting

Send Region A application traffic to remote Redis unnecessarily and
measure latency impact.

## 82. Failure 8 --- Region Rejoin Under Load

Restore a region while failover traffic remains high.

Measure combined catch-up and application pressure.

## 83. Failure 9 --- Insufficient N-1 Capacity

Use section 39 to model a capacity shortfall. Check whether the routing policy would shed or defer enough traffic. Block a live load increase that would exceed the safe limit.

## 84. Failure 10 --- Logical Corruption

Write a bad logical value and demonstrate that geo replication can
propagate it.

Confirm why Active-Active does not replace backup.

------------------------------------------------------------------------

# Part 71 --- Troubleshooting

## 85. Geo Replication Delay Increasing

Check:

``` text
inter-region RTT
packet loss
network throughput
write rate
value size
regional CPU
regional memory
catch-up state
```

------------------------------------------------------------------------

## 86. Regions Not Converging

Check:

``` text
regional database health
geo connectivity
supported command/data type
replication state
product logs
version compatibility
```

Escalate according to Redis Enterprise support guidance if product-level
convergence is unhealthy.

------------------------------------------------------------------------

## 87. Remote Reads Are Stale

Determine:

``` text
which region accepted the write
which region served the read
geo replication delay
application routing
required consistency
```

This may be expected architecture behavior rather than a Redis fault.

------------------------------------------------------------------------

## 88. Region Rejoin Slow

Check:

``` text
partition duration
change volume
network bandwidth
CPU
memory
catch-up backlog
current application load
```

------------------------------------------------------------------------

## 89. Surviving Region Overloaded

Check:

``` text
N-1 capacity
global routing
connections
read/write traffic
hot keys
catch-up work
```

------------------------------------------------------------------------

## 90. Unexpected Final Value

Check:

``` text
all regional writes
timestamps
Redis type
commands used
official Active-Active conflict semantics
application assumptions
```

Do not label convergence behavior as data corruption until semantics are
verified.

------------------------------------------------------------------------

## 91. High Cross-Region Traffic

Check:

``` text
write volume
value sizes
hot keys
region count
unnecessary global writes
application data model
```

------------------------------------------------------------------------

## 92. Application Latency High in One Region

Check whether the application is using a remote Redis endpoint instead
of its intended local endpoint.

------------------------------------------------------------------------

# Part 72 --- Production Runbooks

## 93. Runbook --- Geo Replication Degraded

``` text
1. Confirm affected regions.
2. Confirm local Redis availability.
3. Measure replication delay.
4. Check inter-region network.
5. Check regional capacity.
6. Reduce avoidable pressure.
7. Protect local application service.
8. Monitor catch-up.
9. Verify convergence.
10. Record duration and RPO/consistency impact.
```

------------------------------------------------------------------------

## 94. Runbook --- Region Failure

``` text
1. Confirm regional failure.
2. Verify surviving capacity, data readiness and routing eligibility.
3. Activate approved global routing.
4. Monitor application errors.
5. Monitor surviving Redis capacity.
6. Validate critical reads/writes.
7. Confirm backup/DR posture.
8. Prepare region recovery.
9. Maintain incident communication.
10. Record application-visible RTO.
```

------------------------------------------------------------------------

## 95. Runbook --- Region Rejoin

``` text
1. Restore regional infrastructure.
2. Confirm Redis Enterprise health.
3. Confirm geo connectivity.
4. Monitor catch-up/convergence.
5. Keep traffic controlled during recovery.
6. Validate regional data/application.
7. Confirm capacity.
8. Gradually restore routing.
9. Monitor errors/latency.
10. Close only after steady state.
```

------------------------------------------------------------------------

## 96. Runbook --- Unexpected Conflict Result

``` text
1. Identify key/data type.
2. Capture operations from all regions.
3. Capture timestamps and commands.
4. Confirm product version.
5. Check documented Active-Active semantics.
6. Determine whether application assumption was invalid.
7. Reconcile with the owner before any approved conditional correction.
8. Redesign data model/routing if needed.
9. Add regression test.
10. Update command inventory.
```

------------------------------------------------------------------------

## 97. Runbook --- Surviving Region Capacity Pressure

``` text
1. Confirm failed/degraded region.
2. Measure redirected traffic.
3. Check Redis CPU/memory/network.
4. Check application connections.
5. Reduce noncritical workload if approved.
6. Scale supported infrastructure if possible.
7. Protect critical traffic.
8. Restore failed region.
9. Rebalance traffic gradually.
10. Update N-1 capacity plan.
```

------------------------------------------------------------------------

# Part 73 --- Active-Active Design Template

## 98. Fields

``` text
Database:
Owner:
Business use case:
Authoritative/derived:
Regions:
Regional endpoints:
Application regions:
Normal routing:
Failover routing:
Redis data types:
Redis commands:
Concurrent writers:
Conflict semantics validated:
Read-after-write requirement:
Remote visibility SLO:
Geo replication SLO:
Peak writes/sec:
Average value size:
Peak replication throughput:
N-1 capacity:
Backup policy:
Data residency:
Security controls:
Last partition test:
Last region-loss test:
Last rejoin test:
Runbook:
```

------------------------------------------------------------------------

# Part 74 --- Command Compatibility Review

## 99. Table

| Key pattern | Commands | Expected behavior under concurrent writes | Live evidence |
| --- | --- | --- | --- |
| `profile:*` | HSET, HGET | Distinct fields survive. Conflicting string assignments resolve per field. | Pending |
| `counter:*` | INCRBY, GET | Independent deltas accumulate. Retries can duplicate effects. | Pending |
| `cache:*` | SET, GET | One string assignment survives. | Pending |
| `members:*` | SADD, SREM | An unseen addition survives removal. | Pending |
| `events:*` | XADD, XREADGROUP, XACK | Verify generated IDs, local consumers and recovery of pending work. | Pending |

For each row record the exact release, command options, regions, invariant, documentation link, test evidence and owner. A documented behavior still needs live verification for the intended workload.

------------------------------------------------------------------------

# Part 75 --- Capacity Worksheet

## 100. Per Region

Record:

``` text
normal local requests/sec
normal CPU
normal memory
normal network
failover requests/sec
failover CPU
failover memory
geo replication throughput
catch-up throughput
safe maximum
```

------------------------------------------------------------------------

# Part 76 --- Regional Failure Test Record

## 101. Evidence

``` text
test date
regions
dataset size
normal traffic
failed region
routing change time
surviving region peak CPU
surviving region peak memory
application errors
application RTO
region restore time
convergence time
issues
remediation owner
```

------------------------------------------------------------------------

# Part 77 --- Partition Test Record

## 102. Evidence

``` text
partition start
partition end
writes in Region A
writes in Region B
local availability
replication backlog
reconnect time
convergence time
final validation
conflict observations
```

------------------------------------------------------------------------

# Part 78 --- Production Acceptance Checklist

## 103. Active-Active Engineering

-   [ ] Business reason for Active-Active documented.
-   [ ] Participating regions documented.
-   [ ] Regional endpoints documented.
-   [ ] Application routing documented.
-   [ ] Failover routing tested.
-   [ ] Data residency reviewed.
-   [ ] Redis data types inventoried.
-   [ ] Redis commands inventoried.
-   [ ] Active-Active command support validated.
-   [ ] Conflict semantics validated.
-   [ ] Concurrent-write tests completed.
-   [ ] Read-after-write requirements documented.
-   [ ] Remote visibility behavior measured.
-   [ ] Geo replication delay monitored.
-   [ ] Inter-region RTT monitored.
-   [ ] Regional capacity monitored.
-   [ ] N-1 capacity tested.
-   [ ] Hot global keys reviewed.
-   [ ] Strict global invariants reviewed.
-   [ ] Global lock assumptions reviewed.
-   [ ] Backup retained independently.
-   [ ] Network partition tested.
-   [ ] Region A failure tested.
-   [ ] Region B failure tested.
-   [ ] Region rejoin tested.
-   [ ] Catch-up under load tested.
-   [ ] Application routing recovery tested.
-   [ ] Regional RTO measured.
-   [ ] Convergence time measured.
-   [ ] Five production runbooks validated.
-   [ ] Active-Active design template completed.

------------------------------------------------------------------------

# Knowledge Validation

## 104. Questions

1.  What problem does Active-Active Redis solve?
2.  How is Active-Active different from local HA?
3.  Why is simple dual-primary Redis unsafe?
4.  What is a CRDT?
5.  What does convergence mean?
6.  Why can local writes be low latency?
7.  Why may remote reads be stale?
8.  What determines remote visibility delay?
9.  Why must conflict semantics be reviewed per data type?
10. Why does data modeling affect conflict granularity?
11. Why should application commands be inventoried?
12. What happens conceptually during a network partition?
13. Why can local service remain available during geo-link failure?
14. What happens when connectivity returns?
15. Why does partition duration affect catch-up?
16. What is N-1 regional capacity?
17. Why can region rejoin create heavy load?
18. Why are hot global keys risky?
19. Why are strict global rate limits difficult?
20. Why should single-primary lock assumptions not be blindly reused?
21. Why can global uniqueness require stronger coordination?
22. Why does Active-Active not replace backup?
23. Why is data residency important?
24. Which geo metrics should be monitored?
25. Why should local latency and geo replication delay be separate SLOs?
26. How do you test conflict behavior?
27. How do you test regional loss?
28. Why should routing be tested independently from Redis?
29. What must happen before returning traffic to a recovered region?
30. What must pass before Active-Active is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 105. Lab Completion

Attach evidence for each live result. Record simulations, deferred checks and unsupported commands separately.

-   [ ] Created disposable two-region Active-Active topology.
-   [ ] Recorded regional endpoints.
-   [ ] Performed local Region A writes.
-   [ ] Measured visibility in Region B.
-   [ ] Performed local Region B writes.
-   [ ] Measured visibility in Region A.
-   [ ] Tested concurrent counter updates.
-   [ ] Tested concurrent assignment.
-   [ ] Tested hash conflict behavior where supported.
-   [ ] Tested set conflict behavior where supported.
-   [ ] Simulated network partition.
-   [ ] Verified local regional availability.
-   [ ] Restored geo connectivity.
-   [ ] Measured convergence.
-   [ ] Tested longer partition.
-   [ ] Simulated Region A loss.
-   [ ] Simulated Region B loss.
-   [ ] Tested region rejoin.
-   [ ] Tested N-1 capacity.
-   [ ] Tested hot global key.
-   [ ] Tested application routing.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed command compatibility review.
-   [ ] Completed capacity worksheet.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 106. Lab Cleanup

End fault injection, restore regional paths and stop all test clients. Confirm bidirectional health, save sanitized logs and reconcile probe keys against the run inventory. Verify ownership before retiring the dedicated topology through the supported lab procedure. Keep resources intact for investigation if identities or outcomes are unclear. Avoid prefix-wide deletion or direct shard changes.

------------------------------------------------------------------------

# 107. Key Takeaways

1.  Redis Enterprise Active-Active is a multi-region writable
    architecture, not simple dual-primary Redis.
2.  CRDT technology provides deterministic convergence semantics for
    supported distributed operations.
3.  Local-region writes can reduce application latency.
4.  Remote regions may not observe a local write immediately.
5.  Applications must explicitly define read-after-write and consistency
    requirements.
6.  Conflict semantics must be validated for every Redis type and
    command pattern used.
7.  Data modeling affects the granularity and meaning of concurrent
    updates.
8.  Network partitions can leave regions temporarily different while
    local service continues.
9.  Reconnection requires catch-up and convergence.
10. Writes during longer partitions can increase catch-up work.
11. Region failure requires application routing and surviving-region
    capacity, not only Redis availability.
12. N-1 regional capacity should be tested.
13. Region rejoin can create significant replication pressure.
14. Hot global keys increase replication and conflict pressure.
15. Strict global invariants may require stronger coordination than
    eventual convergence.
16. Single-primary distributed-lock assumptions should not be blindly
    applied to Active-Active.
17. Active-Active does not replace historical backup.
18. Multi-region replication can have data-residency implications.
19. Monitor local availability and geo replication separately.
20. Monitor inter-region RTT, replication delay, catch-up, and
    convergence.
21. Application telemetry should record which region served each
    operation.
22. Network-partition testing is essential.
23. Region-loss testing is essential.
24. A recovered region should not receive full traffic until health and
    convergence are validated.
25. Production readiness requires validated semantics, N-1 capacity,
    routing, partitions, region loss, rejoin, observability, and
    runbooks.

------------------------------------------------------------------------

# 108. References

Check the release selector before applying these Redis Software references.

- [Active-Active architecture and consistency](https://redis.io/docs/latest/operate/rs/databases/active-active/)
- [Capacity and memory planning](https://redis.io/docs/latest/operate/rs/databases/active-active/planning/)
- [Syncer and resynchronization](https://redis.io/docs/latest/operate/rs/databases/active-active/syncer/)
- [Create a geo-replicated database](https://redis.io/docs/latest/operate/rs/databases/active-active/create/)
- [Strings and counters](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/strings/)
- [Sets and observed removal](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/sets/)
- [Hash fields](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/hashes/)
- [Lists and concurrent pops](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/lists/)
- [Streams and consumer groups](https://redis.io/docs/latest/operate/rs/databases/active-active/develop/data-types/streams/)
- [Prometheus v2 syncer metrics](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v2/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 38 — Redis Enterprise Security, Authentication, Authorization & TLS Engineering](38-redis-enterprise-security-authentication-authorization-tls-engineering.md)

Chapter 38 will cover:

-   authentication
-   ACL/RBAC concepts
-   users and roles
-   least privilege
-   database access
-   TLS
-   certificates
-   certificate rotation
-   secret management
-   network controls
-   administrative access
-   audit considerations
-   credential rotation
-   application identity
-   failure injection
-   observability
-   troubleshooting
-   security runbooks
-   production acceptance validation
