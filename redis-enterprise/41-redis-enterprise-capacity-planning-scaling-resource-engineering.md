# Chapter 41 — Redis Enterprise Capacity Planning, Scaling & Resource Engineering

[← Previous · 40](40-redis-enterprise-performance-troubleshooting-production-incident-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 42 →](42-redis-enterprise-upgrades-maintenance-change-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 6 — Observability, Reliability, Change & Governance\
**Level:** Advanced → Production Capacity & Scaling Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Developers, Capacity Engineers\
**Lab type:** Workload characterization, dataset and working-set sizing,
memory/CPU/network modeling, connection budgeting, shard analysis,
replication/persistence overhead, failover headroom, Active-Active
regional capacity, vertical/horizontal scaling, growth forecasting, load
testing, scale-trigger validation, failure injection, troubleshooting,
runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

A capacity review should end with a decision. Can the proposed topology handle the forecast peak, a defined failure and the recovery work that follows? Which resource reaches its limit first, and when must the team act?

This chapter builds an estimate from workload measurements, translates it into per-shard and per-node requirements, then tests the estimate against latency, throughput and reliability objectives. Sections 20, 45 and 76 use one standard RAM database with four primary shards and one replica per primary. Section 86 uses a separate growth example. All figures are illustrative.

Use MiB and GiB for binary memory units (1 GiB = 1,024 MiB). Network rates in Mbit/s or Gbit/s use decimal bits. Record the deployment's actual units before comparing estimates with dashboards.

------------------------------------------------------------------------

# 2. Core Production Principle

Do not size Redis only for today's average.

Production capacity must account for:

``` text
normal load
peak load
growth
failover
maintenance
replication
persistence
recovery/catch-up
unexpected skew
```

------------------------------------------------------------------------

# Part 1 --- Workload Characterization

## 3. Start With Demand

Define the service boundary, deployment type, region and measurement window. Record offered logical requests/s, completed requests/s, Redis attempts/s, command mix, read/write split, batch sizes, pipeline depth, response and request byte distributions, active connections and pool waits. Include expiry, key families, traffic concentration, seasonality, retry policy and growth.

Document the acceptance criteria before sizing. For example, at 80,000 offered requests/s the application must complete at least 79,920 successfully per second on average with P99 at or below 10 ms over the agreed test window. Count timeouts and rejected requests explicitly. Define separate failover interruption and recovery objectives.

------------------------------------------------------------------------

# Part 2 --- Average vs. Peak

## 4. Peak Matters

Example:

``` text
average = 20k ops/sec
peak = 80k ops/sec
```

Sizing only for average leaves no safe peak capacity.

------------------------------------------------------------------------

# Part 3 --- Burst

## 5. Short Spikes

Record:

``` text
1-minute peak
5-minute peak
15-minute peak
hourly peak
```

A brief burst can still exhaust pools or CPU.

------------------------------------------------------------------------

# Part 4 --- Read/Write Mix

## 6. Why It Matters

Different operations have different:

``` text
CPU
network
replication
persistence
```

cost.

A workload with 90% reads is different from one with 90% writes.

------------------------------------------------------------------------

# Part 5 --- Command Mix

## 7. Inventory

Record major commands:

``` text
GET
SET
MGET
HGET/HSET
INCR
ZADD/ZRANGE
XADD/XREADGROUP
Lua
```

Do not size solely by generic ops/sec.

------------------------------------------------------------------------

# Part 6 --- Dataset

## 8. Definition

Separate application payload, Redis allocations and resident memory. A value length omits key names, objects, container metadata and allocator overhead. A per-key allocation estimate also omits shared process costs. Measure one logical copy across primary shards, then account for replicas and node services separately. Record whether a dashboard already includes replicas before multiplying.

------------------------------------------------------------------------

# Part 7 --- Working Set

## 9. Definition

Working set is the subset of data actively needed during the relevant
time window.

For a cache, the working set may determine whether the hit ratio remains
healthy.

------------------------------------------------------------------------

# Part 8 --- Dataset vs. Working Set

## 10. Example

A source may hold 500 GiB while applications frequently access 120 GiB. A rebuildable cache might retain only the active subset if the miss rate, refill latency and source load are acceptable. A database that must preserve all records needs room for the entire retained dataset. For Flex or Auto Tiering, model DRAM and local flash separately using the product's placement and storage guidance. A hot-set estimate alone cannot size those volumes.

------------------------------------------------------------------------

# Part 9 --- Memory Components

## 11. Model

Maintain three separate figures.

| Scope | Include | Validate against |
| --- | --- | --- |
| One logical copy | Key-family allocations and measured shared overhead attributable to primary data | Representative populated primary shards |
| Database limit | Primary and replica shard allocations plus planned database growth margin | Redis Software database memory configuration |
| Node capacity | All colocated databases, system and proxy requirements, buffers, fragmentation and measured transient work | Per-node RAM, placement limits and peak recovery measurements |

Reconcile measured totals before adding estimates. If the measured baseline already includes buffers or allocation overhead, adding the same component again inflates demand. Document what the product accounts against each limit.

------------------------------------------------------------------------

# Part 10 --- Measure, Don't Guess

## 12. Commands

Use Redis Software metrics to map each shard to its role and host. Inspect the same workload interval across nodes. In an authorized isolated fixture, where supported, compare `INFO memory`, `MEMORY STATS` and `MEMORY USAGE tutorial:chapter41:fixture SAMPLES 5`. For nested collections this samples elements and estimates allocation. Avoid an unrestricted all-element measurement on a large collection. Missing keys produce no usable size observation. Record sample coverage and the largest observed members.

------------------------------------------------------------------------

# Part 11 --- Average Key Cost

## 13. Sample

For each family, divide the sum of sampled allocations by the number of successfully measured keys. Stratify by data type, size and tenant where distributions differ. Weight each family mean by its projected population. Keep missing observations separate. A simple average of family means overweights small populations.

------------------------------------------------------------------------

# Part 12 --- Key-Family Model

## 14. Better Estimate

| Family | Projected keys | Mean bytes per key | Estimated bytes |
| --- | ---: | ---: | ---: |
| Profiles | 10,000,000 | 1,024 | 10,240,000,000 |
| Sessions | 5,000,000 | 512 | 2,560,000,000 |
| Cache | 50,000,000 | 256 | 12,800,000,000 |
| Total | 65,000,000 | | 25,600,000,000 |

The estimate is about **23.84 GiB** for one copy of the sampled key allocations. Calibrate against a populated instance before adding shared costs. The 48 GiB scenario in section 20 starts from an independent forecast of total primary demand.

------------------------------------------------------------------------

# Part 13 --- Growth

## 15. Forecast

Track:

``` text
keys/day
memory/day
traffic/week
connections/month
```

Forecast capacity exhaustion before it becomes an incident.

------------------------------------------------------------------------

# Part 14 --- Simple Memory Forecast

## 16. Formula

For steady positive growth, time to the action threshold equals (threshold − current usage) / net growth per day. Use identical units and scope for all three values. If the threshold is already reached, act now. If growth is flat or negative, the linear model gives no future crossing. Keep monitoring for step changes.

Estimate a faster-growth scenario as well. Subtract provisioning, testing, change scheduling and contingency time to find the latest safe start. Round that start down to avoid losing part of a day.

------------------------------------------------------------------------

# Part 15 --- TTL

## 17. Capacity Control

For a stable stream of distinct new keys, expected live keys ≈ creation rate × mean effective residence time. Use new key arrivals, excluding updates to existing keys. Early deletion, refresh-on-access, overwrites, eviction and persistent keys change residence time. Expired objects can occupy memory until reclaimed. Measure actual memory as well as logical counts.

------------------------------------------------------------------------

# Part 16 --- TTL Change Risk

## 18. Example

At 100 distinct keys/s, one hour of residence gives approximately 360,000 live keys. A 24-hour lifetime gives 8,640,000 after warm-up, assuming unchanged arrivals, no refresh and no early removal. At 512 allocated bytes/key this grows from about 176 MiB to 4.12 GiB for one copy. Review source load and retention requirements before shortening expiry.

------------------------------------------------------------------------

# Part 17 --- Eviction

## 19. Cache Capacity

For cache workloads, insufficient memory can manifest as:

``` text
evictions
lower hit ratio
source amplification
higher latency
```

Capacity should be evaluated by service outcome, not only whether Redis
remains running.

------------------------------------------------------------------------

# Part 18 --- Memory Headroom

## 20. Reserve

Redis Software's database memory limit covers both primary and replica shards within that cluster. Suppose primary demand at the planning horizon is 48 GiB with balanced placement. With one replica per primary, the two copies need 96 GiB. To leave 25% of the database limit free, divide by 0.75. The candidate limit is **128 GiB**, or 16 GiB per shard across eight equal allocations. Multiplying 96 by 1.25 yields 120 GiB and leaves only 20% free.

The 25% database margin is an example. Redis Software's hardware guidance separately recommends keeping 30% of RAM available on each node. Validate both limits against measured peaks. Account for all other commitments once and test transient work during recovery. The example is for standard RAM storage. Active-Active and flash-backed deployments need separate validation.

------------------------------------------------------------------------

# Part 19 --- CPU Capacity

## 21. Measure

Track:

``` text
CPU at normal load
CPU at peak
CPU by shard
ops/sec
command mix
latency
```

------------------------------------------------------------------------

# Part 20 --- CPU Scaling Curve

## 22. Load Test

For each offered-load step, record achieved application throughput, Redis command throughput, failure and timeout counts, latency distribution, queue depth, busiest shard and node CPU, and network utilization. Hold command mix and payloads constant during comparisons. Check whether the load generator can sustain the requested rate. A sequential client can slow down as latency rises and conceal overload.

Accept a step only if throughput keeps up, queues remain bounded, the service objectives hold and recovery reserves remain intact. The highest passing step is a tested lower bound on capacity for that workload. Test smaller increments near a failure before claiming a precise limit.

------------------------------------------------------------------------

# Part 21 --- Saturation Knee

## 23. Concept

A common pattern:

``` text
load increases
CPU rises gradually
latency stable
        |
        v
saturation knee
        |
        v
P99 rises rapidly
```

Capacity planning should stay below this knee with headroom.

------------------------------------------------------------------------

# Part 22 --- Shard CPU

## 24. Important

A database average can hide one saturated shard.

Capacity is constrained by the hottest shard, not only cluster average.

------------------------------------------------------------------------

# Part 23 --- Network Capacity

## 25. Approximation

Estimate inbound and outbound traffic separately by summing command rates multiplied by mean bytes in each direction. At 80,000 commands/s with 75% reads, a 4 KiB response payload on each read contributes 60,000 × 4,096 = 245,760,000 bytes/s, about 1.97 Gbit/s outbound. The remaining 20,000 writes/s with 1 KiB payloads add about 164 Mbit/s inbound.

These are payload estimates. Add measured protocol, TLS, requests, acknowledgements, replication, persistence storage traffic where network-attached, and backup transfers on the interfaces they actually use. Check both per-interface and aggregate limits.

------------------------------------------------------------------------

# Part 24 --- Read Network

## 26. Large Responses

A read-heavy workload with large values can be network-bound even when
CPU is moderate.

------------------------------------------------------------------------

# Part 25 --- Write Network

## 27. Replication

Writes can generate:

``` text
client -> Redis traffic
Redis -> replica traffic
Redis -> Active-Active region traffic
backup/persistence-related traffic
```

------------------------------------------------------------------------

# Part 26 --- Connection Capacity

## 28. Fleet Budget

For each service and destination, multiply maximum simultaneous pods including rollout overlap by independent pools per pod and the configured connection limit per pool. Sum across services and add dedicated blocking clients, subscribers, operators, automation and monitoring. Include reserve for old and new connections overlapping during failover.

Only multiply by worker count when each worker owns its own pool. Check whether a clustered client opens separate pools per endpoint. Compare this configuration ceiling with actual open and busy connections, establishment rate and application wait time.

------------------------------------------------------------------------

# Part 27 --- Example Connection Budget

## 29. Example

``` text
40 pods
× 4 workers
× 20 connections
=
3,200 application connections
```

If two services use the same database, calculate both.

------------------------------------------------------------------------

# Part 28 --- Autoscaling Multiplier

## 30. Risk

If Kubernetes HPA can scale:

``` text
20 pods -> 100 pods
```

Redis connection demand can increase 5×.

Size using maximum intended fleet, not current replicas only.

------------------------------------------------------------------------

# Part 29 --- Pool Size

## 31. Not "More Is Better"

Too small:

``` text
pool wait
timeouts
```

Too large:

``` text
excess server connections
reconnect storms
memory/FD pressure
```

Tune from concurrency and measured service time.

------------------------------------------------------------------------

# Part 30 --- Little's Law

## 32. Useful Approximation

For a stable interval, average concurrency equals throughput × mean time in the measured system. At 10,000 requests/s with an average end-to-end duration of 2 ms, about 20 requests are in flight on average. This includes any waiting inside that boundary.

For a connection pool, use successful lease acquisitions/s and mean time holding a lease. At 10,000 leases/s held for 0.8 ms each, average occupancy is eight connections. Neither mean is a safe pool maximum. Measure bursts, long-lived blocking operations, multiplexing and acquisition timeouts.

------------------------------------------------------------------------

# Part 31 --- Shards

## 33. Why Shard

Sharding distributes:

``` text
memory
CPU
network
keys
```

across execution units.

------------------------------------------------------------------------

# Part 32 --- Shard Count

## 34. Too Few

Can cause:

``` text
per-shard CPU saturation
memory concentration
limited throughput
```

## 35. Too Many

More shards consume memory, CPU, replication buffers and placement slots. Estimate candidate primary count from both memory and measured throughput, then validate the busiest shard and concurrent background activity. For example, if each primary safely sustains 25,000 commands/s under the tested mix, 80,000 commands/s needs at least four primaries under perfect balance. If one receives 40% of traffic, it faces 32,000 commands/s and fails that assumption.

The standard Redis Software clustering guide documents a minimum of two shards when clustering is enabled and increases by multiples of the current count. It also documents that clustering cannot simply be disabled or shard count reduced. Check the exact database type, release and subscription before planning a change. Never assume an in-place reversal.

------------------------------------------------------------------------

# Part 33 --- Shard Placement

## 36. Node Balance

Map every primary and replica to a node and failure domain. Redis Software keeps a primary and its replica on different nodes. The dense placement policy concentrates shards on fewer nodes, while sparse spreads them across more nodes. Verify actual placement and any rack or zone constraints. Size for fully populated allocations and reserve space for a replacement on an eligible node. A quorum-only node contributes no data slots.

------------------------------------------------------------------------

# Part 34 --- Skew

## 37. Capacity Loss

If one shard is at 95% CPU while peers are 30%, adding total cluster
capacity may not help unless the hot workload is redistributed.

------------------------------------------------------------------------

# Part 35 --- Hash Tags

## 38. Concentration

Check the database's hashing policy first. With standard hashing, `order:{42}:summary` and `order:{42}:items` share a hash tag and therefore a slot. This can preserve required multi-key locality. A single global tag can also force unrelated work to one shard. Test actual traffic distribution and command compatibility before changing key names.

------------------------------------------------------------------------

# Part 36 --- Tenant Skew

## 39. Multi-Tenant

One large tenant can dominate:

``` text
keys
memory
ops/sec
network
```

Capacity planning should include per-tenant distribution.

------------------------------------------------------------------------

# Part 37 --- Replication Overhead

## 40. Memory/Network

Replication adds:

``` text
replica dataset capacity
replication network
backlog/buffer overhead
sync/recovery cost
```

------------------------------------------------------------------------

# Part 38 --- Full Sync Capacity

## 41. Recovery

A full synchronization can temporarily require more:

``` text
network
CPU
memory
storage
```

than steady-state replication.

Test recovery, not only normal operation.

------------------------------------------------------------------------

# Part 39 --- Persistence Overhead

## 42. RDB/AOF

Where enabled, reserve capacity for:

``` text
fork/COW memory
AOF buffers
rewrite
storage throughput
temporary storage
CPU
```

Exact behavior depends on deployment/version.

------------------------------------------------------------------------

# Part 40 --- Backup Overhead

## 43. Include

For Redis Software export, allow local temporary storage on the hosting nodes as well as capacity at the destination. Check transfer bandwidth, compression CPU and overlap with background persistence. Compare peak disk occupancy and latency with the relevant release's hardware guidance. Distinguish ephemeral replication staging, persistent storage and local flash. A successful export still requires a restore test.

------------------------------------------------------------------------

# Part 41 --- Failover Capacity

## 44. N-1

A resilient design asks:

``` text
Can the system meet SLO after one relevant failure?
```

Examples:

``` text
one node unavailable
one shard/replica transition
one region unavailable
```

------------------------------------------------------------------------

# Part 42 --- N-1 Node Model

## 45. Concept

Continue the 128 GiB example from section 20. Assume four identical 64 GiB data nodes, a 30% node reserve and no other allocations outside that reserve. Each node has 44.8 GiB in this simplified planning model. Only two 16 GiB shard allocations fit per node.

| Scenario | Data nodes available | Aggregate usable GiB | Whole shard allocations that fit | Eight allocations fit? |
| --- | ---: | ---: | ---: | --- |
| Four nodes healthy | 4 | 179.2 | 8 | Yes |
| One of four lost | 3 | 134.4 | 6 | No |
| One of five lost | 4 | 179.2 | 8 | Yes, by count only |

After one of four nodes fails, 134.4 GiB exceeds the 128 GiB limit but the remaining space is fragmented across nodes. The database might still serve traffic after promotion while lacking room to restore all replicas. A fifth node clears this arithmetic check. Validate actual placement, replica HA settings, rack constraints, quorum and CPU under failure before accepting the design.

------------------------------------------------------------------------

# Part 43 --- Promotion Capacity

## 46. Replica

A replica that can copy data but cannot handle production traffic after
promotion is undersized.

Validate promoted-node performance.

------------------------------------------------------------------------

# Part 44 --- Reconnect Capacity

## 47. Failover Burst

After failover:

``` text
application traffic
+
reconnect/auth/TLS
+
replication recovery
```

may occur simultaneously.

------------------------------------------------------------------------

# Part 45 --- Maintenance Headroom

## 48. Planned Work

Capacity should support:

``` text
rolling maintenance
upgrade
node drain
certificate rotation
```

without violating SLO.

------------------------------------------------------------------------

# Part 46 --- Active-Active Capacity

## 49. Per Region

Model each participating cluster with its own local replicas, CRDT metadata, module overhead, local and geo backlogs, and a copy of the replicated dataset. Measure representative data types and update churn. Redis documents an Active-Active eviction threshold at 80% of an instance's memory limit for eviction-enabled policies. Check the release and policy. With no eviction, monitor write rejection and geo replication risk. Do not reuse the standard RAM example unchanged.

------------------------------------------------------------------------

# Part 47 --- Regional N-1

## 50. Region Failure

If Region A fails, Region B may receive more application traffic.

Test the intended traffic distribution.

------------------------------------------------------------------------

# Part 48 --- Catch-Up Capacity

## 51. Rejoin

During rejoin, account for diverted application traffic and replication together. For partial synchronization, a 12,000 MiB backlog with 65 MiB/s applied and 40 MiB/s arriving drains at 25 MiB/s, or about eight minutes. If arrival rate meets or exceeds apply rate, the backlog cannot drain at that load. A full synchronization requires a separate transfer and load model. Verify actual convergence and service latency before restoring traffic.

------------------------------------------------------------------------

# Part 49 --- Vertical Scaling

## 52. Definition

Increase resources of existing nodes/instances:

``` text
CPU
memory
network class
```

Advantages:

``` text
simpler topology
larger per-shard capacity
```

Limits:

``` text
instance ceilings
failure blast radius
maintenance implications
```

------------------------------------------------------------------------

# Part 50 --- Horizontal Scaling

## 53. Definition

Adding a node creates placement options. Verify whether existing shards moved and whether placements serve the bottleneck. Increasing the database shard count changes partitioning and can move data. Review licensing, slot distribution, network and temporary migration space separately. An indivisible hot key can remain on a single primary after either change.

------------------------------------------------------------------------

# Part 51 --- Choose by Bottleneck

## 54. Examples

``` text
single shard CPU bound -> distribution/shard strategy
all nodes CPU bound -> scale capacity
memory bound -> memory/data/sharding
network bound -> payload/network/topology
connections bound -> client/fleet design
```

------------------------------------------------------------------------

# Part 52 --- Scaling Is a Change

## 55. Plan

Before scaling, record the bottleneck, intended change, expected effect, placement map, spare capacity, recovery point and owner. Verify a tested backup and a recovery path that works even if the change is irreversible. Confirm that temporary migration load and loss of one required component remain within the agreed limits.

Set explicit stop criteria for error rate, latency, replication, migration progress and resource headroom. If a threshold is crossed, pause further steps using the supported procedure, protect critical traffic and escalate. Do not interrupt an active migration arbitrarily. Verify topology, data correctness, latency and redundancy before closing the change.

------------------------------------------------------------------------

# Part 53 --- Scale Triggers

## 56. Do Not Wait for Outage

Possible triggers:

``` text
forecasted memory threshold
sustained peak CPU
P99 degradation
connection headroom
network saturation
N-1 test failure
```

------------------------------------------------------------------------

# Part 54 --- Memory Trigger

## 57. Better Than One Threshold

Combine:

``` text
current %
growth rate
eviction behavior
forecast date
failover headroom
```

------------------------------------------------------------------------

# Part 55 --- CPU Trigger

## 58. Use Peak

Track hottest shard/node during representative peak.

Average daily CPU is not a safe scale trigger.

------------------------------------------------------------------------

# Part 56 --- Network Trigger

## 59. Headroom

Compare measured peak with known interface/product limits.

Include failover and replication traffic.

------------------------------------------------------------------------

# Part 57 --- Connection Trigger

## 60. Forecast

Use:

``` text
current fleet
maximum autoscale fleet
pool size
expected failover/reconnect
```

------------------------------------------------------------------------

# Part 58 --- Capacity Forecast

## 61. Review Cadence

Capacity review should be periodic and also triggered by:

``` text
new application
large tenant
traffic launch
TTL change
data-model change
region expansion
replica change
```

------------------------------------------------------------------------

# Part 59 --- Seasonal Traffic

## 62. Events

Model known:

``` text
end-of-month
open enrollment
holiday
batch windows
marketing event
```

using historical peak plus growth.

------------------------------------------------------------------------

# Part 60 --- Safety Factor

## 63. Context

Do not apply an arbitrary universal multiplier.

Headroom should reflect:

``` text
forecast uncertainty
failure requirement
burstiness
scale lead time
business criticality
```

------------------------------------------------------------------------

# Part 61 --- Load Testing

## 64. Goal

A capacity test should answer:

``` text
What is safe peak throughput?
Where is saturation?
What fails first?
What happens to P99?
Can N-1 meet SLO?
```

------------------------------------------------------------------------

# Part 62 --- Representative Workload

## 65. Match Production

Include:

``` text
command mix
key distribution
value sizes
TTL
connections
read/write ratio
pipelines
Lua
hot-key behavior
```

A synthetic GET-only benchmark may be misleading.

------------------------------------------------------------------------

# Part 63 --- Warm-Up

## 66. Avoid False Results

Allow:

``` text
connections
cache state
JIT/runtime
metrics
```

to stabilize before measuring.

------------------------------------------------------------------------

# Part 64 --- Step Load

## 67. Method

Define the expected peak as an offered request rate, with a fixed command and payload distribution. Begin below the approved ceiling and hold each step for a declared duration after warm-up. For an 80,000 requests/s design target, 25%, 50%, 75% and 100% represent 20k, 40k, 60k and 80k requests/s. These are planning examples. A 125% stress step requires separate capacity and safety approval. Stop as soon as section 68 requires it.

------------------------------------------------------------------------

# Part 65 --- Stop Conditions

## 68. Define Before Test

Agree on numeric limits and a watchdog before the test. For the section 3 example, halt escalation if P99 exceeds 10 ms, failures exceed 0.1%, completed throughput falls below the required fraction, queues grow persistently or the generator falls behind. Stop immediately for lost monitoring, unplanned redundancy loss, data mismatches or breached host limits. Record the last valid step and confirm recovery before resuming.

------------------------------------------------------------------------

# Part 66 --- Soak Test

## 69. Duration

A short benchmark may miss:

``` text
memory growth
connection leak
fragmentation
persistence cycles
backup overlap
```

Run a longer representative soak test.

------------------------------------------------------------------------

# Part 67 --- Failure Load Test

## 70. N-1

Screen each planned failure using the placement model first. For an approved disposable topology, use a supported, reversible fault with automatic expiry and an independent observer. Begin at a verified safe load and use the Chapter 35 failover checks. Record continuity of service and time to restore full redundancy separately. A planned traffic drain tests maintenance behavior and cannot establish abrupt failure behavior.

------------------------------------------------------------------------

# Part 68 --- Reconnect Test

## 71. Burst

Simulate failover/restart and observe client reconnect load.

------------------------------------------------------------------------

# Part 69 --- Persistence Test

## 72. Overlap

Run representative traffic during persistence/rewrite behavior where
applicable.

Measure P99 and resources.

------------------------------------------------------------------------

# Part 70 --- Backup Test

## 73. Overlap

Measure production-like backup while representative workload runs.

------------------------------------------------------------------------

# Part 71 --- Active-Active Test

## 74. Regional

Measure:

``` text
local peak
regional failover
geo replication
region rejoin catch-up
```

------------------------------------------------------------------------

# Part 72 --- Capacity Lab

## 75. Safety

Use an isolated, disposable standard database with synthetic data, verified TLS, a limited ACL user and an independent observer. Confirm workload and resource ceilings, test duration, monitoring coverage and cleanup ownership. Use one change per trial. Run the offline model first. If a fault cannot be isolated safely, simulate it and leave live acceptance open.

------------------------------------------------------------------------

# Part 73 --- Baseline Generator

## 76. Python

### Offline sizing worksheet

Save as `capacity41.py` and run with Python 3. The model uses integer MiB. Supply the projected allocation demand of all primaries combined, before database reserve and replication. It assumes equal-sized shards, one replica per primary, identical data nodes and equal additional commitments per node. The node reserve covers the designated system and transient allowance. Only put commitments outside that allowance in `other_mib`.

```python
def ceil_div(n, d):
    return (n + d - 1) // d


def plan(primary_mib, primaries, nodes, ram_mib, other_mib,
         db_free_pct=25, node_free_pct=30):
    # Standard RAM database, one replica per primary, equal allocations.
    for n in (primary_mib, primaries, nodes, ram_mib, other_mib,
              db_free_pct, node_free_pct):
        if type(n) is not int or n < 0:
            raise ValueError("use nonnegative integers")
    if not primary_mib or not primaries or nodes < 2 or not ram_mib:
        raise ValueError("invalid topology or demand")
    if max(db_free_pct, node_free_pct) >= 100:
        raise ValueError("invalid reserve")
    shard = ceil_div(primary_mib * 100, primaries * (100 - db_free_pct))
    usable = ram_mib * (100 - node_free_pct) // 100 - other_mib
    if usable < 0:
        raise ValueError("other commitments exceed node budget")
    copies = 2 * primaries
    slots = usable // shard
    return {"shard_mib": shard, "database_mib": copies * shard,
            "usable_per_node_mib": usable, "slots_per_node": slots,
            "normal_slots": nodes * slots,
            "survivor_slots": (nodes - 1) * slots,
            "n_minus_one_screen": nodes >= 3 and (nodes - 1) * slots >= copies}


def forecast(current, threshold, growth, lead_days):
    if any(type(x) is not int or x < 0
           for x in (current, threshold, lead_days)) or type(growth) is not int:
        raise ValueError("invalid forecast input")
    if current >= threshold:
        return 0, 0
    if growth <= 0:
        return None, None
    remaining = threshold - current
    return ceil_div(remaining, growth), max(0, remaining // growth - lead_days)


if __name__ == "__main__":
    print(plan(48 * 1024, 4, 4, 64 * 1024, 0))
    print(forecast(120, 180, 2, 14))
```

Expect 16,384 MiB per shard, 131,072 MiB total, eight healthy slots, six surviving slots and a failed N−1 screen. Per-node space rounds down to whole MiB. Change the node count from four to five to test the arithmetic in section 45. A passing screen establishes only that enough whole allocations fit by count and at least two data nodes survive. It cannot verify actual placement, license constraints, failover speed or service objectives. The forecast returns the first whole-day observation at or above threshold and the latest whole-day start with lead time. See section 86.

### Bounded live probe

Save the [Chapter 39 module](./39-redis-enterprise-observability-metrics-alerting-slo-engineering.md) as `observe39.py` and the [Chapter 11 helper](./11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py`. Configure the approved TLS host, port, CA and named user. Permit PING and restrict SET and GET to the disposable prefix. The helper prompts for the credential.

```python
from secrets import token_hex
from time import perf_counter_ns, sleep
from observe39 import summary


def measure(client, clock=perf_counter_ns, pause=sleep):
    prefix = "tutorial:chapter41:" + token_hex(12)
    payload = b"x" * 1024
    writes, reads = [], []
    start = clock()
    for i in range(100):
        key = f"{prefix}:{i}"
        t0 = clock()
        if t0 - start >= 30_000_000_000:
            raise TimeoutError("trial budget reached")
        if client.set(key, payload, ex=600, nx=True) is not True:
            raise RuntimeError("unconfirmed write")
        t1 = clock()
        actual = client.get(key)
        t2 = clock()
        if actual != payload:
            raise RuntimeError("missing or incorrect value")
        writes.append(t1 - t0)
        reads.append(t2 - t1)
        if i < 99:
            pause(0.1)
    elapsed = clock() - start
    if elapsed <= 0:
        raise ValueError("invalid elapsed time")
    return {"SET": summary(writes), "GET": summary(reads),
            "paced_commands_per_s": (len(reads) + len(writes)) * 1e9 / elapsed}


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE CH41 CAPACITY LAB")
    try:
        print(measure(client))
    finally:
        client.close()
```

The probe creates at most 100 unique 1 KiB payloads with ten-minute expiry. The 30-second budget limits new pairs. In-flight operations can finish later. The command rate includes deliberate pauses and excludes initial connection setup. SET and GET timings are separate client samples. Stop on a failed trial and retain sanitized evidence. This checks connectivity and instrumentation only. Use a representative load generator for saturation testing.

------------------------------------------------------------------------

# Part 74 --- Memory Sampling Lab

## 77. Representative Keys

Create a small fixed number of synthetic keys per family, covering representative strings and collections. Use an authorized observer separate from the probe identity. Record count, mean allocated bytes, upper-tail size and missing observations per family. Compare predicted growth with the before/after change on the same primary shards. Explain the difference using shared overhead, background activity and sampling uncertainty. Never extrapolate from the 1 KiB probe alone.

------------------------------------------------------------------------

# Part 75 --- TTL Capacity Lab

## 78. Compare

At 10 distinct arrivals/s, 60 seconds of residence predicts 600 keys and 600 seconds predicts 6,000. Model both first. A live trial requires a separate approved key budget, enough time to reach steady state and unchanged arrival rate. The short section 76 probe cannot measure this equilibrium. Compare live counts, expiry counts and memory over multiple windows.

------------------------------------------------------------------------

# Part 76 --- Connection Budget Lab

## 79. Calculate

Thirty pods with four independent worker pools of 15 connections each have a ceiling of 1,800 connections. If autoscaling allows 60 pods plus six rollout pods, the ceiling reaches 3,960. Add 140 dedicated and operational connections and 400 explicitly reserved for temporary overlap to obtain 4,500 planned connections. Verify each term is distinct. Compare the total with the configured limit and observed peak.

------------------------------------------------------------------------

# Part 77 --- Load Curve Lab

## 80. Steps

Use this synthetic example to practice interpreting the load curve against section 3. Failures are counted among offered requests. Assume no backlog in the first three rows.

| Offered requests/s | Successful requests/s | P99 ms | Busiest primary CPU | Failed requests |
| ---: | ---: | ---: | ---: | ---: |
| 20,000 | 20,000 | 2 | 28% | 0% |
| 40,000 | 40,000 | 3 | 49% | 0% |
| 60,000 | 59,970 | 6 | 73% | 0.05% |
| 80,000 | 79,600 | 21 | 96% | 0.50% |

The highest observed passing step is 60,000 requests/s. The 80,000 step breaches both targets. Stop escalation. After investigating the bottleneck, test smaller increments within the safe range. These synthetic points do not prove a precise saturation knee or an N−1 capacity limit.

------------------------------------------------------------------------

# Part 78 --- Value-Size Lab

## 81. Compare

Hold operation count and concurrency constant. Test 1 KiB, 10 KiB, 100 KiB and 1 MiB payloads only within the approved byte budget. Record client serialization time, throughput, bytes/s and latency. Compare compressible and representative synthetic payloads. Stop on the first resource limit and label skipped sizes untested.

------------------------------------------------------------------------

# Part 79 --- Read/Write Mix Lab

## 82. Compare

Test:

``` text
90/10 read/write
50/50
10/90
```

Observe replication/persistence differences where enabled.

------------------------------------------------------------------------

# Part 80 --- Hot-Shard Lab

## 83. Distribution

Compare the same offered load and key population under two verified placement distributions. Record per-primary traffic, memory, CPU and latency. For a 4-primary database carrying 80,000 commands/s, compare 20,000 each with the 32,000 busiest-primary scenario in section 35. Verify routing before attributing any effect to hash tags.

------------------------------------------------------------------------

# Part 81 --- N-1 Lab

## 84. Failure

Run the section 45 calculation for each candidate configuration first. Do not proceed to an intended full-redundancy test with a known placement shortfall. For a viable isolated topology, follow section 70 and Chapter 35. Record offered and completed traffic, latency, errors, placement, reconnects, promotion time, data reconciliation and replica recovery. Treat unresolved loss or missing redundancy as an open failure.

------------------------------------------------------------------------

# Part 82 --- Reconnect Lab

## 85. Client Burst

Model the rollout and reconnect burst from section 79. For live observation, use the already approved failover drill with a fixed client budget and jittered reconnects. Record establishment rate, authentication failures, TLS overhead, pool wait and time to stable service. Avoid an extra restart solely to generate traffic.

------------------------------------------------------------------------

# Part 83 --- Growth Forecast Lab

## 86. Example

At 120 GiB current usage, a 180 GiB action threshold and 2 GiB/day net growth, the crossing is 30 days away. Allowing 14 days of lead time leaves **16 days to start**. At 5 GiB/day the crossing is 12 days away, so start immediately and address the two-day shortfall with additional mitigation.

Run `forecast(120, 180, 2, 14)` from section 76. Expect `(30, 16)`. The function accepts consistent integer units. For fractional GiB, convert all usage and growth figures to MiB first. A result of `(None, None)` means no projected linear crossing under the current trend. A zero start day means act now.

------------------------------------------------------------------------

# Part 84 --- Failure Injection

## 87. Failure 1 --- Peak CPU Saturation

Use the section 80 fixture or a bounded step test. Record the last passing and first failing load. If no knee is observed before a safety limit, leave its location unknown.

## 88. Failure 2 --- Memory Growth

Generate controlled retained data and verify forecast/alerts.

## 89. Failure 3 --- Connection Growth

Increase client concurrency and validate fleet connection budget.

## 90. Failure 4 --- Large Values

Increase payload size and identify network/P99 impact.

## 91. Failure 5 --- Hot Shard

Concentrate workload and show why average capacity is misleading.

## 92. Failure 6 --- Replica Recovery

Trigger disposable replication recovery and measure temporary overhead.

## 93. Failure 7 --- Persistence Overlap

Run representative traffic during a persistence operation.

## 94. Failure 8 --- N-1 Node

Use the isolated procedure in section 84. Verify restored redundancy separately from continued service and avoid repeated faults during recovery.

## 95. Failure 9 --- Autoscale Connection Surge

Simulate additional application instances and measure connection demand.

## 96. Failure 10 --- Regional Failover

In an Active-Active lab, shift representative traffic to the surviving
region and measure N-1 regional capacity.

------------------------------------------------------------------------

# Part 85 --- Troubleshooting

## 97. CPU Capacity Exhausted

Check:

``` text
all shards or one shard?
ops/sec growth?
command mix?
hot key?
retry amplification?
```

Scale only after identifying the bottleneck.

------------------------------------------------------------------------

## 98. Memory Capacity Exhausted

Check:

``` text
dataset growth
TTL
big keys
tenant growth
eviction
replication/persistence headroom
```

------------------------------------------------------------------------

## 99. Network Capacity Exhausted

Check:

``` text
payload size
read/write mix
replication
cross-region traffic
backup
large responses
```

------------------------------------------------------------------------

## 100. Connections Near Limit

Check:

``` text
pool sizes
pod count
workers
autoscaling
leaks
reconnects
```

------------------------------------------------------------------------

## 101. Capacity Looks Fine but P99 Is High

Check:

``` text
one hot shard
hot key
client pool
network
large values
expensive command
```

Aggregate capacity can be healthy while one path is saturated.

------------------------------------------------------------------------

## 102. Scale Did Not Improve Latency

Possible reasons:

``` text
hot key unchanged
client bottleneck
network bottleneck
remote routing
bad command/data model
```

------------------------------------------------------------------------

## 103. Failover Causes Saturation

Check for uneven placement, missing spare capacity, reconnect pressure, ongoing synchronization, cold caches and a change in traffic mix. Compare the failing phase with the healthy baseline. A post-failover spike alone cannot establish that permanent capacity is insufficient.

------------------------------------------------------------------------

## 104. Forecast Was Wrong

Check:

``` text
growth not linear
new tenant
TTL change
value-size change
traffic launch
seasonality
```

Update the model.

------------------------------------------------------------------------

# Part 86 --- Production Runbooks

## 105. Runbook --- Approaching Memory Capacity

``` text
1. Confirm current memory/headroom.
2. Confirm growth rate.
3. Calculate threshold date.
4. Check TTL and key/value growth.
5. Check eviction/source impact.
6. Validate failover headroom.
7. Select approved capacity/data action.
8. Schedule before lead-time deadline.
9. Validate after change.
10. Update forecast.
```

------------------------------------------------------------------------

## 106. Runbook --- CPU Capacity Saturation

``` text
1. Confirm P99/user impact.
2. Identify hottest node/shard.
3. Compare ops/sec with baseline.
4. Check command mix/hot keys.
5. Check retry amplification.
6. Determine distribution vs aggregate capacity issue.
7. Apply lowest-risk mitigation.
8. Scale if genuine capacity shortage.
9. Validate P99/headroom.
10. Update load model.
```

------------------------------------------------------------------------

## 107. Runbook --- Connection Capacity

``` text
1. Calculate current fleet demand.
2. Check actual server connections.
3. Check pool utilization/wait.
4. Check autoscale maximum.
5. Check leaks/churn.
6. Set safe per-client pool.
7. Validate failover/reconnect headroom.
8. Load test.
9. Monitor after rollout.
10. Update connection budget.
```

------------------------------------------------------------------------

## 108. Runbook --- Scale-Out

1. Confirm the limiting resource and quantify the gap against the service objective.
2. Validate release-specific shard-count options, placement, licensing, migration space and failure reserves.
3. Verify a recovery plan that does not depend on decreasing the shard count. Assign an owner and define stop criteria.
4. Execute the approved workflow. Monitor migration progress, replication, CPU, memory, network, errors and P99.
5. On a breach, halt further changes and use the supported recovery procedure. Protect critical requests.
6. Confirm actual redistribution, data correctness, performance at matched demand and restored redundancy. Update the placement map and forecast.

------------------------------------------------------------------------

## 109. Runbook --- N-1 Capacity Failure

``` text
1. Identify failed N-1 scenario.
2. Measure bottleneck.
3. Protect critical traffic.
4. Restore failed capacity.
5. Calculate required headroom.
6. Correct topology/capacity.
7. Repeat N-1 test.
8. Validate reconnect/recovery.
9. Update alert thresholds.
10. Record acceptance evidence.
```

------------------------------------------------------------------------

# Part 87 --- Capacity Model Template

## 110. Workload

``` text
Database:
Owner:
Use case:
Peak ops/sec:
Read/write ratio:
Command mix:
Average value:
P95 value:
P99 value:
Current keys:
Key growth/day:
TTL profile:
Connections:
Maximum application replicas:
```

## 111. Resources

``` text
Current CPU:
Peak CPU:
Hottest shard CPU:
Current memory:
Peak memory:
Memory growth/day:
Network in:
Network out:
Shard count:
Node count:
Replica count:
```

## 112. Reliability Overhead

``` text
N-1 requirement:
Failover headroom:
Replication:
Persistence:
Backup:
Reconnect burst:
Active-Active regions:
Regional failover requirement:
```

------------------------------------------------------------------------

# Part 88 --- Connection Budget Template

## 113. Formula

``` text
Service A:
max pods × workers × pool =

Service B:
max pods × workers × pool =

Monitoring =
Admin =
Automation =
Failover/reconnect reserve =

Total planned connections =
```

------------------------------------------------------------------------

# Part 89 --- Growth Forecast Template

## 114. Fields

``` text
Current memory:
Threshold:
Daily growth:
Forecast threshold date:
Current keys:
Daily key growth:
Current peak ops/sec:
Traffic growth/month:
Current connections:
Connection growth:
Known launch/event:
Scale lead time:
Recommended action date:
```

------------------------------------------------------------------------

# Part 90 --- Load-Test Record

## 115. Table

| Load | Offered/s | Successful/s | P50/P95/P99 ms | Busiest CPU | Free RAM | In/out Mbit/s | Errors | Decision |
| --- | ---: | ---: | --- | --- | --- | --- | --- | --- |
| 25% | 20,000 | — | — | — | — | — | — | Pending |
| 50% | 40,000 | — | — | — | — | — | — | Pending |
| 75% | 60,000 | — | — | — | — | — | — | Pending |
| 100% | 80,000 | — | — | — | — | — | — | Pending |

Replace example targets with approved rates. Attach window length, sample counts, generator utilization, queue growth, replication status and stop reason. Leave unexecuted steps pending.

------------------------------------------------------------------------

# Part 91 --- N-1 Test Record

## 116. Evidence

``` text
test date
topology
baseline load
failed component
failover time
peak CPU
peak memory
P99
errors
connection spike
replication recovery
SLO met:
remediation:
```

------------------------------------------------------------------------

# Part 92 --- Scale Decision Matrix

## 117. Examples

| Bottleneck | Candidate action | Check before approval |
| --- | --- | --- |
| All primaries CPU-bound | Increase compute or shard count | Representative load curve and retry traffic |
| One hot primary | Rebalance or change key access | Single-key concentration and atomicity |
| Memory | Increase budget or revise retention | Per-node placement, replicas and source impact |
| Network | Reduce payload or improve routing | Inbound and outbound limits under recovery |
| Connections | Reuse and resize pools | Acquisition latency and rollout ceiling |
| Node failure | Add eligible spare capacity | Whole-shard placement and recovery performance |
| Regional failure | Adjust regional capacity or admission | Surviving throughput, data readiness and catch-up |

------------------------------------------------------------------------

# Part 93 --- Capacity Review Checklist

## 118. Periodic Review

-   [ ] Peak ops/sec updated.
-   [ ] Read/write ratio updated.
-   [ ] Value-size distribution updated.
-   [ ] Dataset size updated.
-   [ ] Working set reviewed.
-   [ ] Key growth reviewed.
-   [ ] TTL changes reviewed.
-   [ ] Memory forecast updated.
-   [ ] CPU peak reviewed.
-   [ ] Hottest shard reviewed.
-   [ ] Network peak reviewed.
-   [ ] Connection budget reviewed.
-   [ ] Autoscaling maximum reviewed.
-   [ ] Replication overhead reviewed.
-   [ ] Persistence overhead reviewed.
-   [ ] Backup overlap reviewed.
-   [ ] N-1 capacity reviewed.
-   [ ] Active-Active regional capacity reviewed.
-   [ ] Load-test results current.
-   [ ] Scale lead time reviewed.

------------------------------------------------------------------------

# Part 94 --- Production Acceptance Checklist

## 119. Capacity Engineering

-   [ ] Workload characterized.
-   [ ] Peak and burst traffic documented.
-   [ ] Command mix documented.
-   [ ] Value-size distribution measured.
-   [ ] Dataset size measured.
-   [ ] Working set understood.
-   [ ] Key-family memory model created.
-   [ ] TTL impact modeled.
-   [ ] Memory growth forecast created.
-   [ ] Memory headroom defined.
-   [ ] CPU load curve measured.
-   [ ] Saturation knee identified.
-   [ ] Hottest shard measured.
-   [ ] Network peak measured.
-   [ ] Fleet connection budget calculated.
-   [ ] Maximum autoscale connection demand calculated.
-   [ ] Shard count reviewed.
-   [ ] Shard placement reviewed.
-   [ ] Tenant/key skew reviewed.
-   [ ] Replication overhead measured.
-   [ ] Persistence overhead tested.
-   [ ] Backup overlap tested.
-   [ ] Failover/reconnect overhead tested.
-   [ ] N-1 node capacity tested.
-   [ ] Active-Active N-1 region capacity tested where applicable.
-   [ ] Vertical/horizontal scale strategy documented.
-   [ ] Scale triggers defined.
-   [ ] Scale lead time documented.
-   [ ] Representative load test completed.
-   [ ] Soak test completed.
-   [ ] Five capacity runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 120. Questions

1.  Why should Redis not be sized from average traffic alone?
2.  Why does command mix matter?
3.  What is the difference between dataset and working set?
4.  Why should actual Redis memory be measured instead of payload bytes
    alone?
5.  Why model memory by key family?
6.  How can TTL determine steady-state key count?
7.  Why is a TTL increase a capacity change?
8.  Why is memory headroom required?
9.  What is the CPU saturation knee?
10. Why does the hottest shard matter more than average CPU?
11. Why can a read-heavy workload be network-bound?
12. How do you calculate a fleet connection budget?
13. Why must HPA maximum replicas be included?
14. What does Little's Law estimate?
15. Why can too many connections be harmful?
16. What does sharding distribute?
17. Why can hash tags create capacity skew?
18. What overhead does replication add?
19. Why should full synchronization be capacity-tested?
20. What overhead can persistence add?
21. What is N-1 capacity?
22. Why must a replica be sized for promotion?
23. Why can failover create a reconnect capacity spike?
24. What additional capacity does Active-Active require?
25. When is vertical scaling appropriate?
26. When is horizontal scaling appropriate?
27. Why should scale triggers use trends and headroom?
28. Why must load tests match production command/value patterns?
29. Why are soak tests useful?
30. What must pass before Redis capacity is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 121. Lab Completion

Record synthetic, mocked, live and deferred results separately. Keep unexecuted acceptance items open.

-   [ ] Generated representative workload.
-   [ ] Sampled memory by key family.
-   [ ] Compared TTL capacity.
-   [ ] Calculated connection budget.
-   [ ] Modeled maximum autoscale connections.
-   [ ] Generated load curve.
-   [ ] Identified saturation knee.
-   [ ] Compared value sizes.
-   [ ] Compared read/write mixes.
-   [ ] Tested hot-shard behavior.
-   [ ] Tested N-1 capacity.
-   [ ] Tested reconnect burst.
-   [ ] Calculated growth forecast.
-   [ ] Tested CPU saturation.
-   [ ] Tested memory growth.
-   [ ] Tested connection growth.
-   [ ] Tested large-value network impact.
-   [ ] Tested replica recovery overhead.
-   [ ] Tested persistence overlap.
-   [ ] Tested regional failover where applicable.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five capacity runbooks.
-   [ ] Completed capacity model.
-   [ ] Completed connection budget.
-   [ ] Completed growth forecast.
-   [ ] Completed load-test record.
-   [ ] Completed N-1 record.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 122. Lab Cleanup

Stop load generators and temporary faults. Verify the original topology, replication, monitoring and client settings against the lab inventory. Let the section 76 keys expire naturally. Retire the disposable deployment through its approved lifecycle if the test changed clustering irreversibly. Avoid broad key deletion and never assume a shard increase can be undone in place. Preserve sanitized measurements and record outstanding changes.

------------------------------------------------------------------------

# 123. Key Takeaways

1.  Capacity planning starts with workload characterization, not
    instance size.
2.  Peak, burst, and growth matter more than daily averages.
3.  Command mix and value size materially affect capacity.
4.  Dataset and working set are different sizing concepts.
5.  Actual Redis memory includes overhead beyond application payload
    bytes.
6.  Memory should be modeled by representative key family.
7.  TTL changes can dramatically change capacity requirements.
8.  Memory headroom protects bursts, failover, replication, and
    persistence.
9.  CPU capacity should be measured as a load/latency curve.
10. Latency, errors and resource reserves can limit capacity before a visible knee.
11. The hottest shard can constrain the whole database.
12. Network can be the bottleneck for large-value workloads.
13. Connection demand must be calculated across the full application
    fleet.
14. Autoscaling can multiply Redis connections unexpectedly.
15. Pool sizing should reflect concurrency rather than "more is better."
16. Shard count and placement affect CPU, memory, network, and failure
    behavior.
17. Hot keys, hash tags, and tenant skew can waste aggregate capacity.
18. Replication, full sync, persistence, and backup consume capacity.
19. A production design must satisfy N-1 failure conditions.
20. Replicas must be sized for promotion, not only replication.
21. Failover adds reconnect and recovery pressure.
22. Active-Active capacity must include regional failover and catch-up.
23. Scale vertically or horizontally according to the actual bottleneck.
24. Capacity triggers should include trends, forecasts, SLOs, and lead
    time.
25. Production readiness requires representative load, soak, failover,
    recovery, and N-1 testing.

------------------------------------------------------------------------

# 124. References

Check the installed product release and database type before applying these references.

- [Redis Software database memory accounting](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
- [Shard placement policy](https://redis.io/docs/latest/operate/rs/databases/memory-performance/shard-placement-policy/)
- [Node hardware and storage requirements](https://redis.io/docs/latest/operate/rs/installing-upgrading/install/plan-deployment/hardware-requirements/)
- [Database clustering and shard count changes](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/)
- [Active-Active capacity considerations](https://redis.io/docs/latest/operate/rs/databases/active-active/planning/)
- [Replica high availability and replacement placement](https://redis.io/docs/latest/operate/rs/databases/configure/replica-ha/)
- [Database persistence policies](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
- [Export staging and destination capacity](https://redis.io/docs/latest/operate/rs/databases/import-export/export-data/)
- [MEMORY USAGE sampling](https://redis.io/docs/latest/commands/memory-usage/)
- [Redis benchmark methodology](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/benchmarks/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 42 — Redis Enterprise Upgrades, Maintenance & Change Engineering](42-redis-enterprise-upgrades-maintenance-change-engineering.md)

Chapter 42 will cover:

-   version inventory
-   release planning
-   compatibility
-   upgrade paths
-   prechecks
-   backup/recovery readiness
-   capacity headroom
-   rolling maintenance
-   node/database sequencing
-   client compatibility
-   module compatibility
-   certificate/security dependencies
-   change windows
-   rollback
-   failure injection
-   observability
-   troubleshooting
-   production upgrade runbooks
-   post-change validation
