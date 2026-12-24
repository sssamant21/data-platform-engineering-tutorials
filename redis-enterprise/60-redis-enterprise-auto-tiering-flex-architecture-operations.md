# Chapter 60 — Redis Enterprise Auto Tiering / Flex Architecture & Operations

[← Previous · 59](59-redis-enterprise-modules-capabilities-lifecycle-compatibility-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 61 →](61-redis-enterprise-kubernetes-operator-architecture-reconciliation.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 10 — Migration, Data Services & Advanced Capabilities\
**Level:** Advanced → Production Infrastructure & Capacity Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Cloud Engineers, Performance Engineers, Application Architects\
**Lab type:** RAM/flash tiering architecture, working-set sizing, flash
qualification, latency benchmarking, capacity modeling, HA/failure
testing, scaling, observability, troubleshooting, runbooks, and
production acceptance

------------------------------------------------------------------------

# 1. Objective

A tiered database uses DRAM for fast access and locally attached flash to expand capacity. Redis Software has two implementations. Auto Tiering, previously called Redis on Flash, retains key names in RAM and can move values to flash. Its successor, Flex, can move both keys and values. Redis promotes data when it is accessed and uses recency to select colder objects under pressure.

| Design choice | Auto Tiering | Flex |
| --- | --- | --- |
| Key placement | All names stay in RAM | Names can move to flash with values |
| Storage engine | RocksDB or Speedb | Speedb |
| RAM use | Fills available RAM before offloading | Adjusts placement with database utilization |
| Sizing risk | Many keys can exhaust RAM | Underestimating flash space or a changing hot set |

By the end of this chapter you should be able to identify the implementation, measure the working set, estimate per-node RAM and flash needs, compare latency under different access patterns and verify recovery after a failure.

------------------------------------------------------------------------

# 2. Core Production Principle

Choose a design that meets the application's throughput, latency, cost and recovery targets. Begin by recording the Redis Software cluster build, Redis database version and configured implementation separately.

The [implementation comparison](https://redis.io/docs/latest/operate/rs/flex/) lists Auto Tiering for Redis database versions through 7.2, both implementations for 7.4 and Flex for 8.x. The [current Flex deployment guide](https://redis.io/docs/latest/operate/rs/flex/plan/) specifies Redis Software 8.0.2-17 or later and Redis database 8.2 or later for new deployments. For an older installation, verify the exact release documentation and upgrade path before planning a migration. The engine name alone cannot distinguish the two implementations.

------------------------------------------------------------------------

# Part 1 --- Why Tiering Exists

## 3. DRAM Economics

Suppose a dataset is:

``` text
2 TB
```

Keeping all data in DRAM may require substantial infrastructure.

If only a smaller fraction is frequently accessed, tiering can
potentially improve the cost/capacity profile.

------------------------------------------------------------------------

# Part 2 --- Hot and Cold Data

## 4. Concept

Example:

``` text
100 GB frequently accessed
900 GB infrequently accessed
```

A workload with a stable hot working set may be a stronger candidate
than a workload that uniformly accesses every key.

------------------------------------------------------------------------

# Part 3 --- Working Set

## 5. Definition

The working set is the portion of data actively accessed over the
relevant time window.

Examples:

``` text
last 5 minutes
last hour
business day
batch window
```

Working-set definition must match application behavior.

------------------------------------------------------------------------

# Part 4 --- Working-Set Ratio

## 6. Formula

Measure unique bytes accessed during the chosen window divided by total logical bytes in the same snapshot. Using decimal units, 100 GB / 1,000 GB = 10%. Count a repeatedly read object once for footprint and every time for traffic. Keep the fraction of distinct keys, fraction of bytes and fraction of requests separate. A small set of large objects can dominate bytes. Track both per shard and across the database.

------------------------------------------------------------------------

# Part 5 --- Access Distribution

## 7. Measure

Common patterns:

``` text
80/20
95/5
uniform
time-based hotness
tenant skew
batch-driven scans
```

Tiering benefits depend heavily on access distribution.

Use sanitized application traces with stable opaque IDs, sizes and access timestamps. Aggregate by time window and tenant. A full key scan cannot establish which objects clients read. Report sampling gaps and changes in object size.

------------------------------------------------------------------------

# Part 6 --- Suitable Workload

## 8. Candidate

A workload may be suitable when:

``` text
dataset is large
working set is meaningfully smaller
latency SLO tolerates tiering behavior
flash devices meet requirements
cost benefit is meaningful
```

------------------------------------------------------------------------

# Part 7 --- Less Suitable Workload

## 9. Caution

Potentially poor candidates include workloads with:

``` text
nearly uniform access to all data
extreme ultra-low-latency requirements for every request
large unpredictable scans
insufficient flash performance
rapidly shifting working set
```

Qualification is required.

------------------------------------------------------------------------

# Part 8 --- Architecture Boundary

## 10. Not Generic Swap

Redis manages tier placement inside the database. A movement to flash keeps the object available through its key. At the total database memory limit, the configured eviction policy can remove keys or reject writes. Track actual key evictions and failed writes separately from tier movement. Keep OS swap out of the design.

------------------------------------------------------------------------

# Part 9 --- Flash Device

## 11. Critical Dependency

Flash becomes part of the database performance path.

Therefore device characteristics matter:

``` text
latency
IOPS
throughput
endurance
failure behavior
```

------------------------------------------------------------------------

# Part 10 --- Storage Class

## 12. Validate

For self-managed Flex, use locally attached SSDs dedicated to the flash tier. Redis recommends NVMe. NAS, SAN and AWS EBS are unsupported as the Flex data tier. Keep persistence, binaries and backup destinations separate. Confirm the instance exposes the expected local devices and document what happens to them during host replacement.

------------------------------------------------------------------------

# Part 11 --- Latency

## 13. Device

Measure:

``` text
read latency
write latency
P95
P99
```

under representative queue depth.

Average device latency is insufficient.

------------------------------------------------------------------------

# Part 12 --- IOPS

## 14. Requirement

Estimate initial demand from a measured workload. At 20,000 reads/s and a measured 95% RAM hit rate for those reads, roughly 1,000 reads/s require work beyond RAM. Device IOPS can differ because of caching, batching, read amplification, compaction and background writes. Measure actual device operations alongside application requests.

------------------------------------------------------------------------

# Part 13 --- Throughput

## 15. Requirement

For larger values, storage throughput may matter in addition to IOPS.

Measure both.

------------------------------------------------------------------------

# Part 14 --- Endurance

## 16. Writes

Flash has finite write endurance characteristics.

High-write workloads require an endurance review.

Use provider/device specifications and Redis guidance.

Compare the device’s rated write endurance with observed physical writes. For example, 3 TB of device writes per day on a 2 TB drive equals 1.5 drive writes per day. Include maintenance and compaction. If device counters already include amplification, avoid multiplying by it again.

------------------------------------------------------------------------

# Part 15 --- Local vs Network Storage

## 17. Architecture

Record the mapping from each Redis node to its flash device, filesystem, controller and physical failure domain. Check available space, device health and sustained latency before placing shards. Run destructive media benchmarks only on empty, separately reserved test devices. Never run raw write tests against a database volume.

------------------------------------------------------------------------

# Part 16 --- Dataset Model

## 18. Record

``` text
logical dataset size
key count
average value
P95 value
P99 value
maximum value
working-set size
read/write ratio
TTL distribution
growth/day
```

------------------------------------------------------------------------

# Part 17 --- RAM Model

## 19. More Than Hot Values

Budget hot values, resident keys and metadata, indexes, replication buffers, allocator overhead and host reserves. For Auto Tiering, budget every key name even if its value is cold. For Flex, measure memory at realistic fill levels. Below 50% database utilization, Flex can use up to half of configured RAM for hot data. Above that level it populates the tiers in proportion to the configured split. A lightly populated test can misrepresent full-database latency.

------------------------------------------------------------------------

# Part 18 --- Flash Model

## 20. More Than Cold Values

The configured flash share describes logical placement. The physical device also needs room for writes and storage-engine amplification.

| Implementation | Redis Software flash planning guidance |
| --- | --- |
| Auto Tiering | Provide at least the full database size, including its RAM share. |
| Flex | Plan approximately three times the sum of peak Flex memory limits attributed to the node. |

Use [database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/) and confirm the actual shard placement. Evaluate both normal and recovery layouts. Never apply the Flex multiplier only to the cold bytes.

------------------------------------------------------------------------

# Part 19 --- Replication

## 21. Physical Capacity

One full replica creates a second copy. Include both primary and replica placements when calculating each node’s assigned limits. If a database metric already includes replication, avoid multiplying it again. Measure replication backlog, recovery buffers and network traffic separately.

------------------------------------------------------------------------

# Part 20 --- Persistence

## 22. Separate Concept

Tiering controls active data placement. A local Flex device can be lost with the host. Choose a supported persistence policy for restart recovery, replication for availability and independent backups for recovery from loss or logical corruption. Test each path against the required recovery point and time. Replication can propagate accidental deletions.

------------------------------------------------------------------------

# Part 21 --- Backup

## 23. Still Required

If the data requires backup/recovery, Auto Tiering does not eliminate
that requirement.

Validate backup/restore for the exact deployment.

------------------------------------------------------------------------

# Part 22 --- Lab Safety

## 24. Environment

Use an approved, isolated Redis Software lab. Verify cluster and database IDs, endpoint, TLS trust, authenticated identity, storage mapping, replication health and a recovery owner. Reserve an exclusive, unused prefix such as `tutorial:chapter60:r001:` and log every key created. Use synthetic data and a bounded generator with client timeouts. Stop on conflicts. Record the original topology and section 72 limits before traffic begins. The offline calculation below requires no Redis connection.

------------------------------------------------------------------------

# Part 23 --- Baseline

## 25. All-Memory Comparison

Where practical, establish a comparable baseline:

``` text
same dataset
same workload
same application
```

without tiering.

Record:

``` text
P50
P95
P99
throughput
CPU
memory
```

------------------------------------------------------------------------

# Part 24 --- Tiered Baseline

## 26. Compare

Provision a separate supported tiered target and match the baseline’s logical dataset, shard count where feasible, replication, persistence, client placement and offered load. Record unavoidable differences. Check that flash usage is measurable before interpreting a run. Hold the access sequence fixed and vary one parameter at a time. Record successful throughput, dropped arrivals, errors, timeout counts, P50/P95/P99, RAM hit ratio, CPU and device I/O. Use a consistent warm-up and measurement window across repeated runs.

------------------------------------------------------------------------

# Part 25 --- Hot-Key Test

## 27. Scenario

Use one million equal-size synthetic keys numbered 1 through 1,000,000. For each block of 1,000 reads, sample 900 uniformly from keys 1–100,000 and 100 from the remainder. Shuffle with a recorded seed and reuse the trace for both targets. Report P99 separately for each group and overall. Size the dataset to exercise both tiers within the approved limits. If it fits entirely in RAM, record that limitation.

------------------------------------------------------------------------

# Part 26 --- Uniform Test

## 28. Scenario

Distribute reads uniformly across the entire synthetic dataset.

Compare against hot-key distribution.

This can expose the cost of a large active working set.

------------------------------------------------------------------------

# Part 27 --- Working-Set Shift

## 29. Scenario

Switch the 90% traffic group from keys 1–100,000 to 900,001–1,000,000, inclusive. Each group contains exactly 100,000 keys. Draw remaining traffic from its complement. Keep the request rate constant. Capture the worst one-minute P99, minimum RAM hit ratio and time to recover to the agreed steady range.

------------------------------------------------------------------------

# Part 28 --- Cold Read

## 30. Measure

Measure access to data that has not been recently used.

Record:

``` text
P50
P95
P99
device I/O
```

Label these reads cold candidates until tier metrics confirm flash activity. A key’s age alone cannot prove residency. Avoid forcing a cache flush to manufacture the test.

------------------------------------------------------------------------

# Part 29 --- Warm Read

## 31. Measure

Repeatedly access the same subset.

Compare latency after the workload stabilizes.

------------------------------------------------------------------------

# Part 30 --- Value Size

## 32. Test

Compare:

``` text
1 KB
10 KB
100 KB
```

or application-representative value sizes.

Larger values can increase flash/network throughput requirements.

Redis advises keeping Flex objects small, preferably no larger than 10 KB, because a whole value can move between tiers. Use 100 KB as an intentional stress case. Compare fixed key count with fixed total bytes to separate object-size effects from capacity pressure.

------------------------------------------------------------------------

# Part 31 --- Read/Write Mix

## 33. Test

Example:

``` text
100% reads
90/10 read/write
50/50
write-heavy
```

Use the application's real mix.

------------------------------------------------------------------------

# Part 32 --- TTL Workload

## 34. Test

Expiration can create churn.

Use representative TTL distributions.

Measure:

``` text
CPU
flash writes
memory
latency
```

------------------------------------------------------------------------

# Part 33 --- Batch Scan Risk

## 35. Example

A job touching most keys can temporarily expand the working set.

This can change tiering performance dramatically.

Include known batch jobs in qualification.

------------------------------------------------------------------------

# Part 34 --- Analytics / Scan Workloads

## 36. Caution

Redis should not be treated as a data warehouse merely because flash
increases capacity.

Large scans can disrupt latency-sensitive workloads.

------------------------------------------------------------------------

# Part 35 --- Multi-Tenant Skew

## 37. Test

Tenant A:

``` text
small/hot
```

Tenant B:

``` text
large/cold
```

Tenant C:

``` text
large/batch-heavy
```

Measure cross-tenant effects.

------------------------------------------------------------------------

# Part 36 --- Hot Tenant

## 38. Scenario

One tenant suddenly accesses a much larger share of its dataset.

Observe:

``` text
P99
flash reads
CPU
other tenant latency
```

------------------------------------------------------------------------

# Part 37 --- Capacity Formula

## 39. Concept

**Worked Flex example** — use decimal GB throughout. Assume the placement plan assigns four 50 GB shard copies to one node, including any replicas already placed there. Use a 20% RAM split as a starting experiment.

| Quantity | Normal layout | Recovery layout |
| --- | ---: | ---: |
| Shard copies on this node | 4 | 6 |
| Assigned peak limits | 200 GB | 300 GB |
| Configured RAM share | 40 GB | 60 GB |
| Logical flash share | 160 GB | 240 GB |
| Approximate physical flash plan | 600 GB | 900 GB |
| Initial shard CPU budget | 4 vCPUs | 6 vCPUs |

The recovery layout assumes two extra copies move here. Verify feasibility against actual placement constraints. Redis uses 50 GB per shard and at least one vCPU per 50 GB shard as Flex planning units. Account separately for system services, additional CPU under load, non-Flex workloads and free RAM for recovery. A device with 700 GB usable would cover the normal estimate and fall short by 200 GB during recovery.

```python
def flex_node(copies, ram_percent):
    """Illustrative 50 GB shard copies using decimal GB."""
    if type(copies) is not int or copies < 1:
        raise ValueError("positive integer copy count required")
    if type(ram_percent) is not int or not 0 < ram_percent < 100:
        raise ValueError("expected a whole percentage between 0 and 100")
    peak = copies * 50
    ram = peak * ram_percent / 100
    return ram, peak - ram, 3 * peak

assert flex_node(4, 20) == (40, 160, 600)
assert flex_node(6, 20) == (60, 240, 900)
```

The function checks arithmetic inputs only. Confirm allowable settings and physical requirements for the release before provisioning.

------------------------------------------------------------------------

# Part 38 --- Growth Forecast

## 40. Formula

Project logical data with `current bytes + net bytes per day × days`. For example, 1,000 GB plus 4 GB/day for 90 days reaches 1,360 GB. Convert this forecast to peak provisioned limits with measured overhead and growth reserve. Repeat section 39 for the resulting per-node placement. Recalculate the hot footprint independently.

------------------------------------------------------------------------

# Part 39 --- Working-Set Growth

## 41. Separate

Total data may grow 10% while working set grows 50%.

Track working-set growth independently.

------------------------------------------------------------------------

# Part 40 --- Capacity Trigger

## 42. Define

Review/scale before:

``` text
RAM headroom too low
flash headroom too low
P99 degrades
device utilization saturates
N-1 fails
forecasted exhaustion
```

------------------------------------------------------------------------

# Part 41 --- Flash Utilization

## 43. Monitor

Collect synchronized database, shard, node and device measurements. At the database and shard levels, capture RAM hit ratio, used RAM, used flash and operation latency. At the node level, track free flash and memory reserve. From device telemetry, collect read/write IOPS, bytes/s, queue depth, latency percentiles, errors and wear. Record metric units, collection interval and whether replicas are included.

------------------------------------------------------------------------

# Part 42 --- Device Saturation

## 44. Symptoms

Possible signs:

``` text
P99 rises
device latency rises
queue depth rises
throughput plateaus
CPU may not be saturated
```

Do not assume Redis CPU is always the bottleneck.

------------------------------------------------------------------------

# Part 43 --- RAM Pressure

## 45. Symptoms

RAM hit ratio describes the share of requests served from RAM. Values in RAM describes object residency. For example, 10% of values can account for 90% of requests. Compare both measures at the same scope. Redis Software’s Used RAM metric includes replication when enabled. For Auto Tiering, rising RAM overhead with very few values resident can indicate key-name pressure.

------------------------------------------------------------------------

# Part 44 --- CPU

## 46. Correlate

Tiering can change CPU behavior due to:

``` text
data movement
serialization
index/data-structure work
I/O processing
```

Measure per-node CPU.

------------------------------------------------------------------------

# Part 45 --- Network

## 47. Include

Track:

``` text
client traffic
replication
backup
rebalance
```

Large datasets can make recovery/rebalancing network-intensive.

------------------------------------------------------------------------

# Part 46 --- Shard Placement

## 48. Balance

Uneven shard/data placement can create:

``` text
RAM imbalance
flash imbalance
I/O hot spots
```

Use supported placement/rebalancing procedures.

------------------------------------------------------------------------

# Part 47 --- Rebalancing

## 49. Operational Load

Moving large tiered datasets can consume:

``` text
network
flash I/O
CPU
```

Qualify rebalance impact.

------------------------------------------------------------------------

# Part 48 --- Scale Out

## 50. Plan

Adding nodes can provide:

``` text
RAM
flash
CPU
network
```

but data movement is required.

Plan:

``` text
change window
headroom
rebalance duration
application SLO
```

------------------------------------------------------------------------

# Part 49 --- Scale Up

## 51. Plan

Changing node size/device capacity may require infrastructure operations
and data movement.

Use supported Redis Enterprise procedures.

------------------------------------------------------------------------

# Part 50 --- Scale Decision

## 52. Ask

Is the bottleneck:

``` text
RAM
flash capacity
flash IOPS
flash latency
CPU
network
shard skew
```

Scale the constrained resource rather than guessing.

If CPU and flash capacity allow, test a higher RAM share when misses dominate latency. Add shards or nodes when throughput, placement or CPU constrain growth. Lowering the RAM share can accommodate more data while increasing P99. Recheck working-set shifts, peak limits and N-1 after the change.

------------------------------------------------------------------------

# Part 51 --- N-1 Capacity

## 53. Requirement

For HA:

``` text
remaining capacity after approved failure
```

must meet the service's degraded-state requirements.

Include both RAM and flash.

------------------------------------------------------------------------

# Part 52 --- N-1 Test

## 54. Nonproduction

In an approved nonproduction drill, confirm quorum, replica separation, device health and a tested restoration procedure. Map the worst credible single failure and verify the projected post-failure resources before starting. Use the supported platform procedure for that failure only. Record errors, reconnects, P99, RAM, flash, CPU and network through promotion and resynchronization. Restore capacity, confirm replica health and validate known keys before declaring recovery.

------------------------------------------------------------------------

# Part 53 --- Node Failure

## 55. Observe

A node loss can trigger:

``` text
failover
traffic redistribution
recovery
data movement
```

Tiered workloads must be tested through the full event.

------------------------------------------------------------------------

# Part 54 --- Flash Device Failure

## 56. High Stakes

Use supported failure-injection procedures only.

Validate Redis Enterprise's documented behavior for the exact
architecture.

Do not manually corrupt or detach production devices.

------------------------------------------------------------------------

# Part 55 --- Device Degradation

## 57. Scenario

A device can become slow before it fails.

Monitor latency and error indicators.

Slow storage can cause application symptoms without an obvious hard
failure.

------------------------------------------------------------------------

# Part 56 --- Recovery

## 58. Measure

After failure:

``` text
time to restore redundancy
P99 during recovery
flash/network utilization
application errors
```

------------------------------------------------------------------------

# Part 57 --- Maintenance

## 59. Capacity

Before node maintenance, confirm remaining nodes have enough:

``` text
RAM
flash
CPU
network
```

for the expected temporary topology.

------------------------------------------------------------------------

# Part 58 --- Upgrade

## 60. Qualification

Before Redis Enterprise upgrades:

``` text
review tiering-specific release notes
validate device support
run regression tests
validate failover
validate recovery
```

------------------------------------------------------------------------

# Part 59 --- Backup Window

## 61. Interaction

Backups may consume:

``` text
CPU
network
storage I/O
```

Measure impact on tiered query latency.

------------------------------------------------------------------------

# Part 60 --- Persistence Window

## 62. Interaction

Persistence operations may interact with system resources.

Include persistence behavior in production-like benchmarks.

For legacy Auto Tiering, account for persistence activity on both primary and replica when configured. Review the Redis Software replication guidance for sequential synchronization during recovery. Bound concurrent rebuilds to available memory and I/O. Verify a restore in a separate compatible database before accepting the backup policy.

------------------------------------------------------------------------

# Part 61 --- Query/Search Workloads

## 63. Advanced Capabilities

Check the [Flex feature matrix](https://redis.io/docs/latest/operate/rs/flex/plan/) before planning a combined workload. It lists standard data types, JSON and probabilistic structures as supported. Active-Active and time series are excluded. Redis Search on Flex is documented as a preview. Treat preview eligibility and production approval as separate decisions.

The [Search on Flex guide](https://redis.io/docs/latest/operate/rs/flex/search/) specifies Redis Software 8.2.6 or later, Redis database 8.8 or later and a new Flex database with Search enabled at creation. It cannot be toggled on an existing database. The guide calls for a RAM share of at least 20%. Recheck the exact release before use. The preview restricts import and Replica Of sources to Flex databases and excludes cold restart for flash-resident keys. Require replication and a verified recovery design.

------------------------------------------------------------------------

# Part 62 --- Vector Search

## 64. Capacity

The documented Search on Flex preview supports HNSW with FLOAT32 or FLOAT16. Specify `M`, `EF_CONSTRUCTION`, `EF_RUNTIME` and `RERANK` explicitly. FLAT and SVS-VAMANA are unsupported there. Keep the [Chapter 57](57-redis-enterprise-vector-search-embeddings-semantic-retrieval-engineering.md) exact reference on a separate in-memory target. Compare identical authorized queries and snapshots. Include index RAM use, flash I/O, build time, recall and P99 in the result.

------------------------------------------------------------------------

# Part 63 --- Large JSON

## 65. Test

Large JSON documents can create larger value transfers.

Measure path-level vs whole-document behavior under the tiered
configuration.

------------------------------------------------------------------------

# Part 64 --- Streams

## 66. Validate

If Streams are used, qualify:

``` text
append
read
consumer groups
pending recovery
retention
```

under the exact supported tiering configuration.

------------------------------------------------------------------------

# Part 65 --- Benchmark Harness

## 67. Requirements

Record:

``` text
dataset
key distribution
value distribution
read/write ratio
TTL
concurrency
working-set ratio
test duration
```

------------------------------------------------------------------------

# Part 66 --- Warm-Up

## 68. Important

A tiered workload may behave differently during:

``` text
cold start
warming
steady state
```

Record each phase separately.

------------------------------------------------------------------------

# Part 67 --- Cold-Start Test

## 69. Procedure

Begin from a supported recovery or initialization state. Exclude unsupported cold restart paths, particularly the Search preview restriction in section 63. Use the same bounded trace and report time until P99, RAM hit ratio and device activity stabilize for the agreed observation window. Check application correctness throughout.

------------------------------------------------------------------------

# Part 68 --- Soak Test

## 70. Long Duration

Run representative workload long enough to capture:

``` text
working-set shifts
TTL churn
batch jobs
backup
persistence
periodic application traffic
```

------------------------------------------------------------------------

# Part 69 --- Burst Test

## 71. Example

``` text
normal = 20k ops/sec
burst = 50k ops/sec
```

Measure:

``` text
P99
device latency
errors
recovery time
```

Use approved workload values.

------------------------------------------------------------------------

# Part 70 --- Stop Conditions

## 72. Define Before Test

Examples:

``` text
P99 > safety threshold
error rate > threshold
flash latency > threshold
RAM headroom < threshold
device queueing unsafe
replication unhealthy
```

Assign numeric limits, a maximum run duration, a sampling window and a stop owner. Stop immediately on unexpected eviction, failed correctness checks, device errors or unexpected replication loss. Halt load and fault injection, restore topology and verify the baseline. Do not increase traffic to find saturation after a stop condition.

------------------------------------------------------------------------

# Part 71 --- SLO

## 73. Multi-Dimensional

A tiered service SLO may include:

``` text
availability
P99 latency
error rate
recovery time
```

Capacity alerts support the SLO but are not the SLO itself.

------------------------------------------------------------------------

# Part 72 --- Baseline Table

## 74. Example

Illustrative results only. Assume 20,000 offered reads/s and a 10 ms P99 ceiling in every one-minute window. The table shows the worst window for each test.

| Access pattern | RAM hit ratio | P99 ms | Successful reads/s | Read IOPS | Device P99 ms | Latency decision |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| Stable hot set | 95% | 4 | 20,000 | 1,200 | 1.1 | Pass |
| Uniform | 24% | 18 | 20,000 | 16,000 | 6.0 | Fail |
| Shifted hot set | 62% | 13 | 20,000 | 8,100 | 4.2 | Fail |

The same throughput hides two latency failures. If the shifted workload is required, repeat with more RAM or a different layout before approval. Report timing, errors and recovery intervals alongside this table.

------------------------------------------------------------------------

# Part 73 --- Cost Model

## 75. Compare

Estimate:

``` text
all-DRAM architecture cost
vs
tiered RAM + flash architecture cost
```

Then compare against:

``` text
latency
throughput
operational complexity
```

Cost savings that violate SLO are not savings.

------------------------------------------------------------------------

# Part 74 --- Failure Scenario 1

## 76. Uniform Access

Change from hot-set access to uniform synthetic access.

Observe flash I/O and P99.

------------------------------------------------------------------------

# Part 75 --- Failure Scenario 2

## 77. Working-Set Shift

Move the hot set rapidly.

Measure transient latency.

------------------------------------------------------------------------

# Part 76 --- Failure Scenario 3

## 78. Large Values

Increase synthetic value size.

Measure flash throughput and response latency.

------------------------------------------------------------------------

# Part 77 --- Failure Scenario 4

## 79. Batch Scan

Use a rate-limited manifest of synthetic IDs. Compare a key enumeration phase with a separate bounded value-read phase. Listing keys alone does not reproduce the cost of fetching their values. Stop at the section 72 limits.

------------------------------------------------------------------------

# Part 78 --- Failure Scenario 5

## 80. Hot Tenant

Increase one synthetic tenant's active dataset and QPS.

Measure cross-tenant impact.

------------------------------------------------------------------------

# Part 79 --- Failure Scenario 6

## 81. Flash Pressure

Increase workload only to the approved device utilization threshold.

Validate alerting and stop conditions.

------------------------------------------------------------------------

# Part 80 --- Failure Scenario 7

## 82. N-1

Remove approved capacity under representative load.

Validate degraded-state SLO.

------------------------------------------------------------------------

# Part 81 --- Failure Scenario 8

## 83. Slow Device

Use approved infrastructure fault simulation where available.

Validate detection of elevated storage latency.

------------------------------------------------------------------------

# Part 82 --- Failure Scenario 9

## 84. Rebalance

Trigger an approved nonproduction rebalance.

Measure application P99 and device/network load.

------------------------------------------------------------------------

# Part 83 --- Failure Scenario 10

## 85. Backup Under Load

Run an approved backup while representative traffic is active.

Measure performance impact.

------------------------------------------------------------------------

# Part 84 --- Troubleshooting Matrix

## 86. Common Problems

| Symptom | Investigate |
| --- | --- |
| P99 suddenly high | working-set shift, flash latency, CPU |
| average OK/P99 bad | cold reads, device tail latency |
| flash IOPS high | active set, scans, tenant skew |
| flash latency high | device saturation, queueing |
| RAM pressure | working set, metadata, shard placement |
| one node slow | shard skew, device health |
| batch hurts API | scan workload, working-set disruption |
| failover misses SLO | N-1 capacity, recovery load |
| rebalance hurts traffic | network/I/O/headroom |
| cost high | RAM ratio, dataset growth, architecture fit |

------------------------------------------------------------------------

# Part 85 --- Runbook 1: Auto Tiering Suitability

## 87. Procedure

``` text
1. measure dataset.
2. measure working set.
3. classify access distribution.
4. record latency SLO.
5. qualify flash.
6. estimate cost.
7. benchmark representative workload.
8. approve/reject.
```

------------------------------------------------------------------------

# Part 86 --- Runbook 2: High Tiered P99

## 88. Procedure

``` text
1. confirm application impact.
2. compare hot/cold latency.
3. inspect working-set change.
4. inspect flash latency/IOPS.
5. inspect RAM/CPU.
6. inspect shard placement.
7. reduce disruptive workload if needed.
8. benchmark remediation.
```

------------------------------------------------------------------------

# Part 87 --- Runbook 3: Flash Saturation

## 89. Procedure

``` text
1. measure device latency.
2. measure IOPS/throughput.
3. identify workload source.
4. inspect value sizes.
5. inspect scans/batch jobs.
6. throttle disruptive work.
7. scale/change storage if required.
8. validate headroom.
```

------------------------------------------------------------------------

# Part 88 --- Runbook 4: Capacity Forecast

## 90. Procedure

``` text
1. record current dataset.
2. record RAM/flash use.
3. measure working set.
4. calculate net growth.
5. project exhaustion.
6. validate N-1.
7. define scale date.
8. review monthly.
```

------------------------------------------------------------------------

# Part 89 --- Runbook 5: Node Maintenance

## 91. Procedure

``` text
1. validate cluster health.
2. validate N-1 RAM/flash.
3. validate backups.
4. start monitoring.
5. perform supported maintenance.
6. monitor P99/I/O.
7. restore redundancy.
8. validate steady state.
```

------------------------------------------------------------------------

# Part 90 --- Runbook 6: Scale Out

## 92. Procedure

``` text
1. identify bottleneck.
2. calculate target capacity.
3. add supported nodes/storage.
4. validate health.
5. rebalance using supported procedure.
6. monitor P99/network/I/O.
7. validate placement.
8. update capacity baseline.
```

------------------------------------------------------------------------

# Part 91 --- Runbook 7: Flash Device Incident

## 93. Procedure

``` text
1. identify affected node/device.
2. inspect Redis Enterprise health.
3. inspect infrastructure metrics.
4. protect application SLO.
5. follow supported replacement/recovery.
6. monitor rebuild.
7. validate redundancy.
8. document RCA.
```

------------------------------------------------------------------------

# Part 92 --- Runbook 8: Tiering Regression

## 94. Procedure

``` text
1. record changed component.
2. restore representative dataset.
3. run previous baseline.
4. run changed configuration.
5. compare P99/throughput/I/O.
6. compare working-set behavior.
7. repeat to confirm.
8. accept, tune, or rollback.
```

------------------------------------------------------------------------

# Part 93 --- Capacity Worksheet

## 95. Record

``` text
Logical dataset:
Key count:
Average value:
P95/P99 value:
Working-set size:
Working-set ratio:
RAM:
Flash:
Replication:
Growth/day:
RAM headroom:
Flash headroom:
N-1 result:
Projected scale date:
```

------------------------------------------------------------------------

# Part 94 --- Device Qualification Worksheet

## 96. Record

``` text
Device/storage class:
Supported:
Capacity:
Read IOPS:
Write IOPS:
Read throughput:
Write throughput:
P95 latency:
P99 latency:
Endurance:
Failure model:
Monitoring:
```

------------------------------------------------------------------------

# Part 95 --- Performance Worksheet

## 97. Record

``` text
Test:
Dataset:
Working-set ratio:
Distribution:
Value size:
Read/write:
TTL:
Concurrency:
Ops/sec:
P50:
P95:
P99:
CPU:
RAM:
Flash IOPS:
Flash throughput:
Flash latency:
Errors:
```

------------------------------------------------------------------------

# Part 96 --- Production Acceptance

## 98. Architecture

-   [ ] Auto Tiering use case justified.
-   [ ] workload suitability reviewed.
-   [ ] working set measured.
-   [ ] access distribution measured.
-   [ ] unsupported OS-swap design avoided.
-   [ ] product/version support verified.

## 99. Capacity

-   [ ] logical dataset measured.
-   [ ] RAM requirement sized using supported guidance.
-   [ ] flash requirement sized.
-   [ ] replication included.
-   [ ] growth forecasted.
-   [ ] working-set growth forecasted.
-   [ ] maintenance/rebalance headroom included.
-   [ ] N-1 validated.

## 100. Flash

-   [ ] storage class supported.
-   [ ] IOPS qualified.
-   [ ] throughput qualified.
-   [ ] P95/P99 latency qualified.
-   [ ] endurance reviewed.
-   [ ] device monitoring enabled.
-   [ ] failure procedure documented.

## 101. Performance

-   [ ] all-memory/reference baseline captured where practical.
-   [ ] tiered baseline captured.
-   [ ] hot-set test completed.
-   [ ] uniform-access test completed.
-   [ ] working-set-shift test completed.
-   [ ] cold/warm access compared.
-   [ ] value-size test completed.
-   [ ] read/write mixes tested.
-   [ ] batch workload tested.
-   [ ] soak/burst tests completed.

## 102. Resilience / Operations

-   [ ] persistence interaction tested.
-   [ ] backup impact tested.
-   [ ] failover tested.
-   [ ] N-1 tested.
-   [ ] recovery measured.
-   [ ] rebalance tested.
-   [ ] maintenance runbook reviewed.
-   [ ] scale runbook reviewed.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.

------------------------------------------------------------------------

# 103. Knowledge Validation

1.  Why does Auto Tiering exist?
2.  What is a working set?
3.  How do you calculate working-set ratio?
4.  Why does access distribution matter?
5.  Which workloads may be poor tiering candidates?
6.  Why is Auto Tiering different from OS swap?
7.  Why is flash a performance dependency?
8.  Which flash characteristics should be measured?
9.  Why does endurance matter?
10. Why is logical dataset size different from RAM requirement?
11. Why should flash not be sized to raw data exactly?
12. How does replication affect tiered capacity?
13. Why is tiering not the same as persistence?
14. Why are backups still required?
15. Why compare all-memory and tiered baselines?
16. Why test uniform access?
17. Why test a working-set shift?
18. Why test different value sizes?
19. How can a batch scan affect tiering?
20. Why track working-set growth separately from dataset growth?
21. What can indicate flash saturation?
22. Why inspect per-node behavior?
23. Why can rebalancing affect application latency?
24. Why must N-1 include flash as well as RAM?
25. Why should slow-device behavior be monitored?
26. Why test backup under load?
27. What should a tiering SLO include?
28. Why define benchmark stop conditions?
29. Why compare cost and SLO together?
30. What must pass before Auto Tiering is production-ready?

------------------------------------------------------------------------

# 104. Hands-On Acceptance Checklist

-   [ ] Documented tiering use case.
-   [ ] Measured logical dataset.
-   [ ] Measured working set.
-   [ ] Calculated working-set ratio.
-   [ ] Classified access distribution.
-   [ ] Qualified supported flash class.
-   [ ] Measured flash latency/IOPS/throughput.
-   [ ] Reviewed endurance.
-   [ ] Built RAM/flash capacity worksheet.
-   [ ] Included replication.
-   [ ] Forecasted dataset growth.
-   [ ] Forecasted working-set growth.
-   [ ] Captured reference baseline.
-   [ ] Captured tiered baseline.
-   [ ] Tested hot distribution.
-   [ ] Tested uniform distribution.
-   [ ] Tested working-set shift.
-   [ ] Tested cold/warm reads.
-   [ ] Tested value sizes.
-   [ ] Tested read/write mixes.
-   [ ] Tested TTL churn.
-   [ ] Tested batch scan.
-   [ ] Tested multi-tenant skew.
-   [ ] Tested hot tenant.
-   [ ] Tested backup/persistence interaction.
-   [ ] Tested Search/JSON/Vector workloads where used.
-   [ ] Tested cold start.
-   [ ] Completed soak/burst.
-   [ ] Tested N-1.
-   [ ] Tested failover/recovery.
-   [ ] Tested rebalance.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

------------------------------------------------------------------------

# 105. Cleanup

Stop load and scheduled batch jobs. Remove fault simulations through the approved procedure and restore the original node and shard layout. Verify cluster health, redundancy and storage health. Reconfirm the lab database ID and exclusive ownership. Remove only unchanged synthetic objects from the creation manifest, using bounded individual `UNLINK` operations where supported. Stop on unexpected replies. Monitor pending reclamation and device activity before comparing capacity with the baseline.

Verify ordinary reads, P99, replication and device latency after cleanup. Remove temporary credentials, alerts, dashboards and test resources once the owner confirms recovery. Preserve sanitized run evidence.

------------------------------------------------------------------------

# 106. Key Takeaways

1.  Auto Tiering is a deliberate RAM/flash capacity architecture.
2.  Its value depends strongly on the application's working set.
3.  Access distribution matters as much as total dataset size.
4.  Uniform or rapidly shifting access can reduce tiering benefits.
5.  Auto Tiering is not OS swap.
6.  Flash becomes part of the database performance path.
7.  Flash latency, IOPS, throughput, and endurance must be qualified.
8.  Use only supported storage configurations.
9.  RAM requirements include more than hot values.
10. Flash requirements include more than raw cold bytes.
11. Replication affects both RAM and flash capacity.
12. Tiering does not replace persistence or backup.
13. Compare reference and tiered baselines with the same workload.
14. Test hot, uniform, cold, and shifting working sets.
15. Test realistic value sizes and read/write ratios.
16. Batch scans can disrupt the working set and P99.
17. Track working-set growth separately from total data growth.
18. Device saturation can cause high P99 even when CPU is healthy.
19. Per-node/shard imbalance can create localized flash pressure.
20. Scaling and rebalancing can themselves consume substantial
    I/O/network.
21. N-1 qualification must include RAM, flash, CPU, and network.
22. Slow storage devices are operational incidents even before hard
    failure.
23. Backup, persistence, Search, JSON, Vector, and Streams interactions
    should be tested when used.
24. Cost savings are meaningful only if the required SLO remains
    achievable.
25. Production readiness requires workload fit, capacity, device
    qualification, performance, resilience, recovery, and operational
    evidence together.

------------------------------------------------------------------------

# 107. References

Confirm the exact cluster and database release before using these references.

- [Flex architecture and implementation comparison](https://redis.io/docs/latest/operate/rs/flex/)
- [Flex and Auto Tiering](https://redis.io/docs/latest/operate/rs/databases/flash/)
- [Flex deployment planning](https://redis.io/docs/latest/operate/rs/flex/plan/)
- [Database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
- [Tiering metrics](https://redis.io/docs/latest/operate/rs/references/metrics/auto-tiering/)
- [Search on Flex preview](https://redis.io/docs/latest/operate/rs/flex/search/)
- [Benchmarking Auto Tiering](https://redis.io/docs/latest/operate/rs/references/memtier-benchmark/)
- [Hardware requirements](https://redis.io/docs/latest/operate/rs/installing-upgrading/install/plan-deployment/hardware-requirements/)
- [Scaling Flex](https://redis.io/docs/latest/operate/rs/flex/scale/)
- [Replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Persistence](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
- [Backups](https://redis.io/docs/latest/operate/rs/databases/import-export/schedule-backups/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 61 — Redis Enterprise Kubernetes Operator Architecture & Reconciliation](61-redis-enterprise-kubernetes-operator-architecture-reconciliation.md)

Chapter 61 will begin Part 11 and cover the Redis Enterprise Kubernetes
Operator control loop, CRDs, REC/REDB resource relationships,
reconciliation, namespaces, RBAC, admission and status behavior,
scheduling, storage/network dependencies, upgrades, GitOps interaction,
observability, failure scenarios, troubleshooting, runbooks, and
production acceptance.
