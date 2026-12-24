# Chapter 69 — Redis Enterprise Advanced Memory Forensics, Fragmentation & Allocator Engineering

[← Previous · 68](68-redis-enterprise-multi-cluster-multi-environment-platform-standards.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 70 →](70-redis-enterprise-command-complexity-slowlog-latency-forensics.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 12 — Advanced Operations, FinOps & Resilience\
**Level:** Advanced → Memory Internals, Incident Forensics & Capacity
Engineering\
**Audience:** SREs, DBREs, Redis Administrators, Platform Engineers,
Kubernetes Administrators, Performance Engineers\
**Lab type:** Redis memory anatomy, allocator/RSS analysis,
fragmentation, keyspace forensics, expiration/deletion behavior, fork
and copy-on-write pressure, Kubernetes/container OOM analysis, active
defragmentation, controlled memory experiments, troubleshooting,
runbooks, and production acceptance

---

# 1. Objective

[Chapter 68](68-redis-enterprise-multi-cluster-multi-environment-platform-standards.md) defines capacity guardrails.
This chapter investigates a common incident. A batch expires, allocated
memory falls, yet resident memory stays high. Before changing limits,
determine which layer is under pressure and whether service is at risk.

By the end of this chapter, you should be able to:

-   explain Redis memory layers.
-   interpret `INFO MEMORY`.
-   distinguish logical usage from RSS.
-   understand allocator behavior.
-   interpret fragmentation metrics carefully.
-   investigate big keys and large values.
-   understand deletion and expiration effects.
-   understand copy-on-write and fork-related pressure.
-   analyze persistence/backup memory interaction.
-   identify Kubernetes/container OOM risk.
-   reason about eviction and memory limits.
-   evaluate active defragmentation.
-   build memory incident evidence.
-   run controlled memory experiments.
-   execute production runbooks and acceptance gates.

---

# 2. Core Production Principle

Do not diagnose Redis memory from one number.

Always correlate:

``` text
Redis logical memory
allocator statistics
RSS
container/cgroup memory
host memory
dataset/key distribution
workload
persistence activity
recent changes
```

---

# Part 1 — Memory Layers

## 3. Conceptual Stack

``` text
Application data
    |
Redis objects/data structures
    |
Allocator-managed memory
    |
Process virtual/RSS memory
    |
Container/cgroup
    |
Operating system / node
```

---

# Part 2 — Logical Dataset

## 4. Meaning

Select the database, shard, role, process lifetime and observation window
before comparing values. Redis Software database endpoints can present a
different scope from an individual Redis process. Identify that scope
using the deployed product documentation and shard telemetry. Record
missing fields as unavailable. Never divide a process RSS by a database
total or aggregate ratios by averaging unlike shards.

---

# Part 3 — INFO MEMORY

## 5. Lab

Use an approved read-only Redis client session on a disposable database.
Verify its destination, certificate chain and hostname, use a scoped ACL
identity and keep credentials out of commands and logs. The following
are Redis protocol commands for that session. Check support in the
installed software and client first.

```text
INFO MEMORY
INFO PERSISTENCE
INFO STATS
INFO KEYSPACE
```

Record the software build and capture aligned samples before, during and
after the workload. If the endpoint omits allocator details, use supported
shard monitoring instead of bypassing the proxy. Redis Software Prometheus
v2 examples include `redis_server_mem_fragmentation_ratio` and
`redis_server_active_defrag_running`. Verify scrape labels, units and
per-shard coverage before using them.

---

# Part 4 — used_memory

## 6. Concept

`used_memory` represents memory allocated by Redis through its allocator
for Redis-managed purposes.

It is not identical to operating-system RSS.

---

# Part 5 — used_memory_rss

## 7. Concept

RSS represents memory pages resident for the Redis process from the
operating system's perspective.

Conceptually:

``` text
RSS != logical Redis memory
```

---

# Part 6 — Why RSS Can Be Higher

## 8. Causes

RSS can include partly occupied allocator pages, allocator-resident
pages retained for reuse, executable code, stacks and other mappings.
Separate these components using section 33. Investigate fork-related
memory at the container or host level as well as the process level.

---

# Part 7 — Why RSS Can Be Lower

## 9. Interpretation

Check sampling times, host paging and process identity first. A negative RSS gap alone cannot establish swapping. Compare swap activity, major page faults and application latency over the same interval.

Under some conditions, not every allocated page is resident.

A low RSS relative to logical allocation can also require investigation.

Do not use one universal fragmentation rule.

---

# Part 8 — Peak Memory

## 10. Importance

Record uptime and restart history. Redis `used_memory_peak` measures peak allocation. Record peak RSS and peak container charge independently. Their maxima can occur at different times.

Track historical peak.

A database currently using 20 GB may have recently reached 45 GB.

Peak explains:

``` text
allocator growth
capacity risk
previous workload burst
```

---

# Part 9 — Dataset vs Overhead

## 11. Distinguish

For the same INFO snapshot, `used_memory_dataset` is `used_memory` minus `used_memory_overhead`. This accounting estimate differs from the serialized payload. Do not add the overhead to `used_memory` a second time.

Memory can be consumed by:

``` text
actual values
keys
data-structure metadata
client buffers
replication
allocator overhead
other Redis internals
```

Dataset size alone does not equal total memory requirement.

---

# Part 10 — Per-Key Overhead

## 12. Small Keys

Millions of tiny keys can have substantial metadata overhead.

Example:

``` text
10 million tiny values
```

can consume far more than raw payload bytes.

Measure rather than estimating only from source-data size.

---

# Part 11 — MEMORY USAGE

## 13. Lab

For a known disposable key, replace RUN_ID with the current unique
identifier from section 83.

```text
MEMORY USAGE tutorial:chapter69:RUN_ID:key1 SAMPLES 5
```

The reply estimates bytes for the key and value including management
overhead. A missing key returns nil. Nested structures use sampling.
`SAMPLES 0` examines all nested values and can be expensive. Restrict
full inspection to known small fixtures. Per-key estimates cannot
reconstruct process RSS.

---

# Part 12 — Key Size Distribution

## 14. Need Distribution

Do not report only:

``` text
average value = 2 KB
```

Track:

``` text
P50
P95
P99
max
```

Large tails matter.

---

# Part 13 — Big Keys

## 15. Risk

A big key can create:

``` text
memory concentration
latency
network payload
deletion cost
replication cost
backup/persistence impact
```

---

# Part 14 — redis-cli Big Keys

## 16. Awareness

`--bigkeys` focuses on length or cardinality by type. `--memkeys` samples memory use. Where available, `--keystats` combines both. These modes can walk the entire keyspace. Confirm version, command support and coverage before interpreting results.

Redis CLI provides diagnostic modes for key analysis in some versions.

Use production-safe procedures and understand scan cost before running
against a large shared database.

Prefer controlled sampling and supported Redis Enterprise tooling where
available.

---

# Part 15 — Never KEYS \* in Production

## 17. Guardrail

Avoid `KEYS *` on a large database. In the disposable session, start
an incremental scan with the run-specific pattern.

```text
SCAN 0 MATCH tutorial:chapter69:RUN_ID:* COUNT 50
```

Use the returned cursor for the next call until it returns zero or
the diagnostic budget is reached. An empty page with a nonzero cursor
is not completion. COUNT is a work hint. Deduplicate keys, allow for
concurrent changes and verify coverage under the deployed cluster API.
Stop on latency or CPU impact. Never feed scan output directly to deletion.

---

# Part 16 — Memory Sampling

## 18. Safer Pattern

A prefix filter limits returned names but may still examine unrelated keys. A partial cursor walk is not a uniform random sample. Record the number sampled, duplicates, missing keys, shard coverage and sampling window. Report sample percentiles as estimates. Never log unredacted customer keys.

Conceptually:

``` text
SCAN subset
 -> MEMORY USAGE
 -> classify key prefix/type
 -> aggregate distribution
```

Throttle diagnostic tooling.

---

# Part 17 — Key Type Distribution

## 19. Record

Measure:

``` text
string
hash
list
set
sorted set
stream
JSON
other supported structures
```

Different structures have different memory characteristics.

---

# Part 18 — Cardinality

## 20. Collections

Check `TYPE` first and choose the matching command for an existing
fixture. These examples return counts, not byte sizes.

| Type | Command |
| --- | --- |
| Hash | `HLEN tutorial:chapter69:RUN_ID:hash` |
| List | `LLEN tutorial:chapter69:RUN_ID:list` |
| Set | `SCARD tutorial:chapter69:RUN_ID:set` |
| Sorted set | `ZCARD tutorial:chapter69:RUN_ID:zset` |
| Stream | `XLEN tutorial:chapter69:RUN_ID:stream` |

---

# Part 19 — Unbounded Structures

## 21. Common Cause

Memory incidents often originate from:

``` text
list never trimmed
stream never trimmed
set grows forever
hash grows forever
no TTL
```

Treat boundedness as an application contract.

---

# Part 20 — TTL Distribution

## 22. Investigate

For `TTL`, classify −1 as present without expiry and −2 as absent at read time. A result of zero means less than roughly one second remains. Keep disappeared keys out of the persistent-key count.

Classify:

``` text
no TTL
< 1 hour
1-24 hours
1-7 days
> 7 days
```

using safe sampling.

---

# Part 21 — Missing TTL

## 23. Cache Risk

For cache databases, unexpected persistent keys may cause slow memory
growth.

Identify which prefixes are expected to have TTL.

---

# Part 22 — TTL Storm

## 24. Pattern

If millions of keys receive nearly identical expiration:

``` text
large expiration wave
```

can create CPU/load effects.

Use TTL jitter where application semantics permit.

---

# Part 23 — Expiration Is Not Instant Physical Reclamation

## 25. Concept

Redis expiration mechanisms and allocator/OS behavior mean logical
deletion and OS-level RSS reduction are not the same event.

Do not expect:

``` text
expired 10 GB
=> RSS immediately drops 10 GB
```

---

# Part 24 — Delete Behavior

## 26. DEL vs UNLINK

On standard Redis, `DEL` can perform expensive synchronous work.
Lazy-free settings can change that behavior. `UNLINK` removes the key
from the keyspace and can defer expensive freeing to a background thread.
Monitor latency and `lazyfree_pending_objects` where available. Object
counts do not represent bytes.

**Active-Active exception.** Redis documents blocking `UNLINK` behavior
for all key types on Active-Active databases. Do not assume asynchronous
cleanup there. A logical deletion may also leave replication metadata.

---

# Part 25 — Safe Tutorial Cleanup

## 27. Pattern

Keep a manifest of exact test keys whose creation was confirmed. Prefer
bounded expiration. Stop writers before cleanup, recheck ownership and
remove only confirmed disposable keys under the supported procedure.
Never flush a shared database or use a prefix alone as proof of ownership.

---

# Part 26 — Allocator

## 28. Role

Redis commonly uses an allocator such as jemalloc depending on
build/version.

The allocator manages memory blocks between Redis and the operating
system.

---

# Part 27 — Allocator Arenas

## 29. Concept

Allocators can retain free memory for future reuse rather than
immediately returning pages to the operating system.

This can make:

``` text
RSS > current logical dataset
```

after large deletions.

---

# Part 28 — Fragmentation

## 30. Definition

Fragmentation broadly describes inefficiency between memory
requested/used and memory reserved/resident.

There are multiple layers:

``` text
internal allocator fragmentation
external allocator fragmentation
RSS overhead
```

Do not treat one ratio as a complete diagnosis.

---

# Part 29 — mem_fragmentation_ratio

## 31. Caution

For a single Redis process, `mem_fragmentation_ratio` compares RSS with `used_memory`. A value of 1.5 indicates RSS about 50% above allocated memory. It cannot establish how much memory defragmentation could recover. A zero denominator makes the ratio undefined.

This metric can be useful but can be misleading when:

``` text
dataset is small
RSS includes other overhead
temporary fork/COW activity exists
```

Always inspect absolute bytes.

---

# Part 30 — Ratio Example

## 32. Why Absolute Values Matter

Case A:

``` text
used = 100 MB
RSS = 200 MB
ratio ~2
```

Difference:

``` text
100 MB
```

Case B:

``` text
used = 100 GB
RSS = 150 GB
ratio ~1.5
```

Difference:

``` text
50 GB
```

Case B is operationally much more important despite the lower ratio.

---

# Part 31 — Fragmentation Bytes

## 33. Track

Use byte fields for one process at one timestamp. Let U be
`used_memory`, A be `allocator_allocated`, P be `allocator_active`,
R be `allocator_resident` and S be `used_memory_rss`.

| Difference | Interpretation | Example in MiB |
| --- | --- | --- |
| A − U | Accounting difference | 1,010 − 1,000 = 10 |
| P − A | External fragmentation, `allocator_frag_bytes` | 1,160 − 1,010 = 150 |
| R − P | Allocator resident gap, `allocator_rss_bytes` | 1,340 − 1,160 = 180 |
| S − R | Process RSS beyond allocator residency, `rss_overhead_bytes` | 1,500 − 1,340 = 160 |
| S − U | Overall RSS gap, `mem_fragmentation_bytes` | 500 |

The overall ratio is 1.50, while `allocator_frag_ratio` is P/A, about
1.15. Only 150 MiB of the 500 MiB gap is the external fragmentation
estimate. Even that amount is not guaranteed reclaimable. Preserve signed
differences and investigate inconsistent sampling or unavailable counters.

### Offline memory worksheet

Use byte counts from a coherent snapshot. The optional allocator breakdown
requires all three counters. A missing counter is not a zero measurement.

```python
def memory_gaps(used, rss, allocated=None, active=None, resident=None):
    def check(value):
        if type(value) is not int or value < 0:
            raise ValueError("Expected nonnegative integer bytes")

    check(used)
    check(rss)
    result = {"rss_gap": rss - used, "rss_ratio": rss / used if used else None}
    counters = (allocated, active, resident)
    if all(value is None for value in counters):
        return result
    for value in counters:
        check(value)
    result.update(
        accounting=allocated - used,
        external=active - allocated,
        retained_gap=resident - active,
        other_rss=rss - resident,
        allocator_ratio=active / allocated if allocated else None,
    )
    return result


mib = 1024 ** 2
sample = memory_gaps(*(n * mib for n in (1000, 1500, 1010, 1160, 1340)))
print(sample["rss_gap"] // mib, sample["external"] // mib)  # 500 150
```

The components sum to the total gap by construction. This arithmetic
check cannot validate the collection scope or establish a root cause.

---

# Part 32 — Fragmentation Pattern

## 34. Typical Trigger

A workload can:

``` text
allocate many objects
delete many objects
allocate different-sized objects
```

leaving allocator space difficult to reuse efficiently.

---

# Part 33 — Churn

## 35. High-Churn Workload

Examples:

``` text
short-lived cache keys
rapidly changing JSON documents
large value replacement
frequent collection resizing
```

Measure fragmentation over time.

---

# Part 34 — Active Defragmentation

## 36. Concept

Check `mem_allocator`, allocator statistics and the product management interface first. Active defragmentation relocates eligible allocations to improve page utilization. It cannot reduce the live dataset or guarantee an RSS drop. `active_defrag_running` reports current activity and intended CPU effort where available.

Redis can support active defragmentation depending on
version/build/configuration.

It attempts to reorganize allocator memory.

It consumes CPU.

---

# Part 35 — Do Not Enable Blindly

## 37. Qualification

Redis Software documents `activedefrag` and related controls on the database object. Confirm support and ownership in this installation before changing anything. For Operator-managed resources, follow the supported configuration workflow. Avoid direct shard changes.

Before changing defragmentation settings:

``` text
verify product support
measure fragmentation bytes
measure CPU headroom
benchmark workload
test in nonproduction
```

---

# Part 36 — Defrag Tradeoff

## 38. Goal

``` text
lower memory fragmentation
```

cost:

``` text
additional CPU / work
```

Evaluate SLO impact.

---

# Part 37 — Defrag Experiment

## 39. Lab

Use the isolation and stop rules in section 83. Compare matched runs with the same seed, sizes, traffic and settling time. Track `allocator_frag_bytes`, CPU, p99 and container usage. Restore the original setting after the trial.

In isolated nonproduction:

1.  load varied-size keys.
2.  measure logical memory/RSS.
3.  delete a controlled subset.
4.  measure again.
5.  observe allocator behavior.
6.  if supported, test approved defrag configuration.
7.  compare CPU/P99/RSS.

---

# Part 38 — Memory Purge

## 40. Awareness

Some Redis/allocator versions expose mechanisms that can request
allocator memory release.

Do not run memory purge commands in production without product support,
testing, and understanding latency/CPU impact.

---

# Part 39 — Fork

## 41. Persistence/Background Work

Some Redis persistence/background operations can involve process forking
depending on version/configuration.

Fork introduces copy-on-write considerations.

---

# Part 40 — Copy-on-Write

## 42. Concept

Shared pages can appear in both parent and child RSS. Summing their RSS double counts shared memory. New private copies can increase cgroup consumption while parent RSS barely changes. Measure the whole workload at the enforced boundary.

After fork:

``` text
parent and child initially share pages
```

When the parent modifies a shared page:

``` text
copy created
```

Memory pressure can temporarily rise.

---

# Part 41 — Write-Heavy Fork Risk

## 43. Pattern

Large dataset + high write rate + background persistence can increase
copy-on-write overhead.

Monitor during:

``` text
snapshot
backup/persistence operations
```

as applicable to the deployed architecture.

---

# Part 42 — COW Capacity

## 44. Headroom

Do not size Redis to:

``` text
99-100% physical/container memory
```

and assume persistence operations have no temporary overhead.

Maintain operational headroom.

---

# Part 43 — Fork Latency

## 45. Large Memory

Where exposed, `latest_fork_usec` measures the last fork duration in microseconds. Compare `current_cow_size`, `current_cow_peak`, `rdb_last_cow_size` and `aof_last_cow_size` with the matching operation. A previous job’s COW value cannot establish current usage.

Large memory processes can make fork-related operations operationally
significant.

Measure in representative environments.

---

# Part 44 — Persistence Interaction

## 46. Correlate

During memory incident, ask:

``` text
Did persistence start?
Did backup start?
Did write rate increase?
Did RSS jump?
Did latency change?
```

---

# Part 45 — Replication Buffers

## 47. Memory Consumer

Where exposed, `mem_not_counted_for_evict` identifies memory excluded from eviction accounting, such as some replication and persistence buffers. This memory can still consume physical capacity. Avoid adding already-accounted buffers to a measured process total.

Replication and client buffering can consume memory beyond raw dataset.

Inspect supported metrics when diagnosing unexplained growth.

---

# Part 46 — Client Output Buffers

## 48. Slow Consumers

Slow clients can accumulate output buffers.

Investigate:

``` text
large result sets
Pub/Sub consumers
blocked/slow network clients
```

using supported client diagnostics.

---

# Part 47 — Connection Count

## 49. Overhead

Each connection has memory overhead.

A connection storm can increase memory and CPU even if dataset size is
unchanged.

---

# Part 48 — Query Result Size

## 50. Risk

Commands returning very large results can create transient
memory/network pressure.

Bound:

``` text
page size
collection scans
search results
```

---

# Part 49 — Lua / Server-Side Logic

## 51. Risk

Server-side scripts/functions can create temporary allocations and long
execution.

Include them in incident review.

---

# Part 50 — Search Index Memory

## 52. Additional

Redis Search/vector capabilities can consume substantial memory beyond
source values.

Capacity models must include indexes.

---

# Part 51 — Vector Memory

## 53. Example

For one million 768-dimensional FLOAT32 vectors, the raw payload is 3,072,000,000 bytes, about 2.86 GiB. Measure index structures, stored documents and replicas separately before assigning headroom.

Raw FLOAT32 vector payload:

``` text
vector_count * dimension * 4 bytes
```

before index/metadata/replication overhead.

Chapter 58 provides deeper vector capacity engineering.

---

# Part 52 — JSON Memory

## 54. Document Model

JSON documents have representation/index overhead beyond raw serialized
payload.

Measure real memory usage.

---

# Part 53 — Streams

## 55. Retention

Untrimmed Streams can grow indefinitely.

Monitor:

``` text
length
retention
consumer state
```

---

# Part 54 — Consumer Groups

## 56. Pending State

Durable messaging structures have operational metadata.

Do not capacity-plan Streams from message payload alone.

---

# Part 55 — maxmemory

## 57. Concept

Separate the managed database limit, shard-level accounting, process RSS and container limit. Compare the busiest shard with peers in the same role. For tiered deployments separate RAM and flash first. The Redis Software v2 metric `redis_server_used_memory` can include flash. Never treat it as a universal RSS measurement.

Redis memory limits and Redis Enterprise database memory configuration
should align with the product's supported architecture.

Do not change low-level settings outside supported management
procedures.

---

# Part 56 — Eviction

## 58. When Limit Reached

Depending on configured policy and workload, Redis may:

``` text
evict keys
reject writes
```

or behave according to product/database configuration.

Understand before incident.

---

# Part 57 — Eviction Is Not Capacity Planning

## 59. Principle

For cache:

``` text
eviction may be expected
```

For durable/non-cache data:

``` text
eviction may be unacceptable
```

Classify semantics.

---

# Part 58 — Eviction Rate

## 60. Monitor

Sudden increase in evictions can indicate:

``` text
working set > capacity
traffic change
TTL problem
key growth
```

---

# Part 59 — Hit Ratio

## 61. Cache Impact

Use interval deltas for a consistent set of shards. With 9,000 hits and 1,000 misses, hit ratio is 90%. Report no traffic as unavailable. Detect restarts before subtracting cumulative counters. Correlate `evicted_keys` separately from `expired_keys`.

If capacity pressure increases eviction:

``` text
cache hit ratio can fall
source-system load can rise
```

Memory incidents can propagate downstream.

---

# Part 60 — Kubernetes Memory

## 62. Layers

In Kubernetes:

``` text
Redis memory
process RSS
container usage
pod limit
node memory
```

must all be considered.

---

# Part 61 — Container Limit

## 63. OOM Risk

On cgroup v2, inspect the affected container’s `memory.current`, `memory.max`, `memory.stat` and changes in `memory.events` where authorized. The literal `max` means no limit at that level. Ancestors can still constrain the workload. Distinguish anonymous memory, file cache and kernel charges. A working-set chart can differ from the charge used for enforcement.

If process/container memory exceeds the cgroup limit, the container can
be terminated.

A Redis-level memory limit alone does not guarantee container safety if
other memory overhead is ignored.

---

# Part 62 — OOMKilled

## 64. Diagnose

Use one read-only Bash session. Set CTX, NS and POD from approved
inventory. Verify the context, server and namespace before running.
Descriptions and events can contain sensitive data. Keep output private
and redact identifying details before sharing.

```bash
: "${CTX:?approved context}" "${NS:?Redis namespace}" "${POD:?Redis pod}"
k() { kubectl --context="${CTX:?}" --request-timeout=20s "$@"; }
k get pod "$POD" -n "$NS" -o 'jsonpath={.metadata.uid}{"\n"}{range .status.containerStatuses[*]}{.name}{" current="}{.state.terminated.reason}{" previous="}{.lastState.terminated.reason}{" restarts="}{.restartCount}{"\n"}{end}'
k describe pod "$POD" -n "$NS"
k get events -n "$NS" --sort-by=.metadata.creationTimestamp
```

Match the affected container, pod UID, termination time and limit to
historical usage and kernel evidence. A previous state can disappear
when the pod is replaced. Events may aggregate or expire. Exit code 137
alone does not prove an OOM kill. Distinguish a container limit hit,
a system-wide OOM and kubelet eviction before choosing a remedy.

---

# Part 63 — Node Memory Pressure

## 65. Host

Continue from section 64. Use the worker hosting the affected pod at
incident time, which may differ from the replacement pod’s worker.
Node reads require cluster-scoped access.

```bash
k describe node "${NODE:?incident worker}"
```

Compare historical MemoryPressure, allocatable memory, workload requests,
actual consumption and eviction events. A healthy replacement worker
cannot rule out earlier pressure on the original node.

---

# Part 64 — Requests vs Limits

## 66. Scheduling

Kubernetes schedules primarily from requests, while limits constrain
runtime.

Incorrect requests can overpack nodes.

Incorrect limits can create OOM risk.

---

# Part 65 — Guaranteed/Burstable Awareness

## 67. QoS

Inspect the actual pod QoS class. Under node pressure, Kubernetes considers whether usage exceeds requests, pod priority and usage relative to requests. Even a Guaranteed pod can fail when a container exhausts its own memory limit.

Kubernetes QoS behavior can influence eviction priority.

Use platform standards appropriate to Redis Enterprise.

---

# Part 66 — Swap

## 68. Caution

Redis latency is highly sensitive to memory paging.

Follow Redis Enterprise and Kubernetes platform guidance for swap/memory
configuration.

---

# Part 67 — Node Overcommit

## 69. Risk

A node can appear to have enough requested memory while runtime usage
creates pressure.

Stateful Redis workloads need conservative capacity engineering.

---

# Part 68 — Memory Headroom

## 70. Components

Reserve for:

``` text
dataset growth
allocator overhead
RSS fragmentation
COW
connections/buffers
replication
indexes
recovery
OS/container overhead
```

---

# Part 69 — Capacity Formula

## 71. Conceptual

Choose one accounting boundary. For a container, start with measured
steady cgroup usage at representative load. Add only incremental growth
and concurrent bursts absent from that baseline. Apply a safety reserve
once. Never sum dataset, used memory, RSS and container usage together.

Example: a 20 GiB baseline already includes normal indexes, allocator
pages and connections. Allow 3 GiB of growth, 4 GiB of incremental
copy-on-write pressure and 1 GiB of extra connection buffers. The modeled
peak is 28 GiB. To leave 20% of the limit free, provision at least
28 / 0.80 = 35 GiB at that boundary. A 32 GiB limit passes the simple
peak comparison but misses the reserve. Recheck replica placement and
node capacity under failure independently.

---

# Part 70 — Growth Forecast

## 72. Track

``` text
GB/day
keys/day
peak write rate
TTL/no-TTL ratio
index growth
```

Forecast threshold dates.

---

# Part 71 — Memory Slope

## 73. Diagnostic

A useful question:

``` text
Is memory flat, stepwise, cyclical, or continuously rising?
```

Patterns suggest different causes.

---

# Part 72 — Flat High Memory

## 74. Interpretation

Possible:

``` text
stable large dataset
allocator retained memory
healthy steady state
```

Need headroom assessment.

---

# Part 73 — Continuous Growth

## 75. Investigate

Possible:

``` text
missing TTL
unbounded collection
traffic growth
new key prefix
index growth
memory leak/bug
```

---

# Part 74 — Sawtooth

## 76. Pattern

Can correspond to:

``` text
batch load
expiration
periodic cleanup
persistence
```

Correlate workload.

---

# Part 75 — Step Change

## 77. Investigate

Ask:

``` text
deployment?
data migration?
new feature?
bulk load?
index creation?
traffic event?
```

---

# Part 76 — Prefix Forensics

## 78. Classify

Group sampled keys by prefix:

``` text
session:
cache:
profile:
search:
job:
```

Find which namespace drives growth.

---

# Part 77 — Owner Mapping

## 79. Important

Every major key prefix should have:

``` text
application
team
TTL expectation
data semantics
```

---

# Part 78 — Memory Incident Timeline

## 80. Build

``` text
T0 baseline
T1 memory slope changes
T2 deployment/job
T3 eviction/latency
T4 intervention
T5 recovery
```

---

# Part 79 — Evidence Before Restart

## 81. Preserve

A restart may remove useful allocator/RSS evidence.

Capture:

``` text
INFO MEMORY
keyspace stats
evictions
pod/container memory
node memory
events
recent changes
```

before restart if service safety allows.

---

# Part 80 — Restart Is Not Root Cause

## 82. Principle

Restart may reduce RSS temporarily.

If the workload/data model is unchanged:

``` text
problem can return
```

Find the cause.

---

# Part 81 — Controlled Lab Dataset

## 83. Namespace

Use a dedicated disposable database. Replace RUN_ID in every example
with a fresh random identifier under `tutorial:chapter69:RUN_ID:`.
Verify absence and keep an exact creation log. Use bounded TTLs except
for the dedicated missing-TTL exercise. Keep diagnostic and write access
separate.

For sections 84–103, approve limits for keys, bytes, clients, rate and
duration before starting. Establish baseline CPU, p99, errors, evictions,
container charge and available headroom. Stop on an unexpected threshold
breach or lost telemetry. Remove load, restore the baseline and verify
cleanup before proceeding. Record simulated outcomes separately from
executed trials. Keep OOM scenarios on paper.

---

# Part 82 — Lab 1: Small Keys

## 84. Test

Example fixture: 1,000 keys containing 64 bytes each give 64,000 value bytes. Include one named key1 for section 13. Create under the fresh run prefix using conditional creation and a finite TTL. Record the keys that actually succeeded.

Create many small keys.

Measure:

``` text
raw payload estimate
MEMORY USAGE samples
used_memory change
RSS change
```

Observe metadata overhead.

---

# Part 83 — Lab 2: Large Values

## 85. Test

Create a bounded set of large values.

Measure:

``` text
per-key memory
network
latency
deletion behavior
```

---

# Part 84 — Lab 3: Mixed Sizes

## 86. Test

Create variable-sized keys, delete a subset, then create different-sized
keys.

Observe allocator/RSS behavior.

---

# Part 85 — Lab 4: TTL Expiration

## 87. Test

Create keys with short TTL.

Measure before and after:

``` text
key count
used_memory
RSS
```

Observe that the layers need not fall identically.

---

# Part 86 — Lab 5: DEL vs UNLINK

## 88. Test

Use separate matched fixtures and apply section 26. Measure command duration, background freeing and subsequent RSS separately. Skip the asynchronous comparison where unsupported.

On disposable large keys compare:

``` text
DEL
UNLINK
```

Measure latency and cleanup behavior.

---

# Part 87 — Lab 6: Connection Growth

## 89. Test

Increase test client connections within safe limits.

Measure:

``` text
connection count
memory
CPU
```

---

# Part 88 — Lab 7: Persistence/COW

## 90. High Risk

Only in approved nonproduction.

Run supported persistence/backup activity while generating controlled
writes.

Observe:

``` text
RSS
COW metrics if available
CPU
P99
```

---

# Part 89 — Lab 8: Fragmentation

## 91. Test

Use churn:

``` text
allocate
delete
replace different sizes
```

Measure:

``` text
used_memory
RSS
fragmentation ratio
absolute gap
```

---

# Part 90 — Lab 9: Active Defrag

## 92. Conditional

Only if supported/configurable in your environment.

Compare:

``` text
before fragmentation
after fragmentation
CPU
P99
RSS
```

---

# Part 91 — Lab 10: OOM Tabletop

## 93. Do Not Crash Shared Redis

Start with the section 71 baseline. Replace the expected 4 GiB
copy-on-write burst with 9 GiB. The resulting 33 GiB modeled demand
exceeds a 32 GiB limit by 1 GiB. Flag the configuration for review.
Memory reclaim, timing and other workloads affect the actual result.
The model cannot predict a precise kill threshold. Do not exhaust memory
to validate this calculation.

---

# Part 92 — Failure Scenario 1: Missing TTL Growth

## 94. Test

Override the expiry default only for this small fixture. Pre-register its exact keys and cleanup deadline before writing. Skip it if independent cleanup cannot be guaranteed.

Create a bounded lab prefix without TTL.

Confirm memory slope monitoring detects persistent growth.

---

# Part 93 — Failure Scenario 2: Big Key

## 95. Test

Create one large disposable collection/value.

Validate detection and safe removal.

---

# Part 94 — Failure Scenario 3: Fragmentation After Churn

## 96. Test

Create/delete mixed-size keys.

Validate ratio plus absolute-byte interpretation.

---

# Part 95 — Failure Scenario 4: Expiration Wave

## 97. Test

Create many lab keys with similar TTL.

Observe CPU/expiration behavior.

---

# Part 96 — Failure Scenario 5: Connection Storm

## 98. Test

Increase test connections.

Observe memory and CPU.

---

# Part 97 — Failure Scenario 6: Slow Consumer Buffer

## 99. Test

In isolated nonproduction, create a bounded slow-consumer scenario using
an appropriate workload.

Observe client/buffer metrics.

---

# Part 98 — Failure Scenario 7: Persistence Memory Spike

## 100. Test

Under approved lab conditions, combine write activity with
persistence/backup.

Measure RSS/COW.

---

# Part 99 — Failure Scenario 8: Container Limit Too Tight

## 101. Tabletop/Lab

Model a container limit that leaves insufficient overhead above Redis
logical memory.

Validate preflight catches OOM risk.

---

# Part 100 — Failure Scenario 9: Eviction Surge

## 102. Test

In an isolated cache database, safely approach configured memory
capacity.

Observe:

``` text
evictions
hit ratio
source fallback
```

Do not perform this on durable/shared data.

---

# Part 101 — Failure Scenario 10: Memory Growth After Deployment

## 103. Test/Tabletop

Correlate a simulated deployment with:

``` text
new key prefix
missing TTL
larger values
```

Practice evidence-based diagnosis.

---

# Part 102 — Troubleshooting Matrix

## 104. Common Problems

| Symptom | First investigation |
| --- | --- |
| Allocations rise continuously | Prefix growth, TTL mix, cardinality and indexes |
| RSS greatly exceeds allocated bytes | Section 33 breakdown and peak history |
| Usage falls while RSS stays high | Retained pages and pending lazy frees |
| Container killed below database limit | Cgroup charge, other processes, COW and node OOM |
| Evictions surge | Working set, effective policy and shard imbalance |
| Hit ratio drops | Expiry, evictions, request mix and downstream impact |
| Backup coincides with pressure | Child process, writes, COW and buffer changes |
| One prefix dominates the sample | Sampling bias, ownership and data lifecycle |
| Connection count and usage rise | Pool overlap, output buffers and slow clients |
| Restart helps briefly | Compare equivalent load and process age before attributing cause |

---

# Part 103 — Runbook 1: High Redis Memory

## 105. Procedure

``` text
1. capture INFO MEMORY/product metrics.
2. compare logical memory and RSS.
3. inspect growth slope.
4. inspect key/prefix/type distribution.
5. inspect TTL.
6. inspect evictions/connections/buffers.
7. correlate recent changes/jobs.
8. remediate cause and validate headroom.
```

---

# Part 104 — Runbook 2: High Fragmentation

## 106. Procedure

``` text
1. capture used memory/RSS.
2. calculate absolute gap.
3. inspect dataset size.
4. inspect recent delete/churn.
5. inspect persistence/COW.
6. verify allocator metrics.
7. evaluate supported defrag/purge/restart options.
8. validate CPU/P99 after remediation.
```

---

# Part 105 — Runbook 3: OOMKilled Redis Pod

## 107. Procedure

``` text
1. inspect pod termination reason.
2. inspect container limit/usage.
3. inspect node memory pressure.
4. capture Redis memory evidence if available.
5. inspect COW/persistence/connection event.
6. restore service through supported procedure.
7. correct sizing/headroom/root cause.
8. validate recurrence prevention.
```

---

# Part 106 — Runbook 4: Big Key Incident

## 108. Procedure

Verify disposition with the data owner before any trim or deletion. A large key may be authoritative. Prefer a bounded migration and client cutover when removal would violate the data contract.

``` text
1. identify key safely.
2. identify type/cardinality/size.
3. identify owner/workflow.
4. assess latency/replication risk.
5. stop uncontrolled growth.
6. remove/trim using safe supported method.
7. redesign bounded data model.
8. add size monitoring.
```

---

# Part 107 — Runbook 5: Missing TTL Growth

## 109. Procedure

Check data ownership and retention before retrofitting expiry. Stage any approved change in small batches to avoid simultaneous expiration and a source-system traffic surge.

``` text
1. identify growing prefix.
2. sample TTL distribution.
3. confirm expected TTL contract.
4. identify deployment/code path.
5. stop new persistent growth.
6. expire/remove old data safely.
7. monitor memory slope.
8. add regression/alert.
```

---

# Part 108 — Runbook 6: Eviction Surge

## 110. Procedure

``` text
1. confirm eviction rate.
2. inspect memory/capacity.
3. inspect hit ratio.
4. identify growth/workload change.
5. protect source system.
6. scale or reduce working set.
7. validate eviction policy.
8. update capacity forecast.
```

---

# Part 109 — Runbook 7: Persistence/COW Pressure

## 111. Procedure

``` text
1. correlate memory spike with background operation.
2. inspect write rate.
3. inspect RSS/COW evidence.
4. inspect container/node headroom.
5. reduce competing workload if approved.
6. allow supported operation to complete/recover.
7. resize/tune through supported guidance.
8. update maintenance/capacity model.
```

---

# Part 110 — Runbook 8: Memory Regression After Release

## 112. Procedure

``` text
1. compare pre/post memory slope.
2. identify new prefixes/data types.
3. compare TTL.
4. compare value-size distribution.
5. compare connections/buffers.
6. rollback/mitigate application change if appropriate.
7. clean leaked/unbounded data safely.
8. add release memory regression test.
```

---

# Part 111 — Memory Forensics Template

## 113. Record

``` text
Database, shard and role:
Build and allocator:
Process uptime and pod UID:
Time (UTC):
used_memory:
RSS:
Peak:
Fragmentation ratio:
Absolute RSS gap:
Key count:
Evictions:
Connections:
TTL distribution:
Largest prefixes:
Largest keys:
Persistence activity:
COW:
Container usage/limit:
Node memory:
Recent changes:
```

---

# Part 112 — Capacity Worksheet

## 114. Record

``` text
Accounting boundary and measured baseline:
Already included components:
Incremental dataset growth:
Incremental Redis overhead:
Index/module overhead:
Connections/buffers:
Replication:
Persistence/COW allowance:
Fragmentation allowance:
Growth:
Safety headroom:
Required total:
Current allocation:
Scale trigger:
```

---

# Part 113 — Keyspace Review Template

## 115. Record

``` text
Prefix:
Owner:
Type:
Key count:
P50 size:
P95 size:
P99 size:
Max size:
TTL expectation:
Observed TTL:
Growth/day:
Bounded?:
Action:
```

---

# Part 114 — Memory Incident Timeline Template

## 116. Record

``` text
Baseline:
Growth start:
Deployment/job:
Peak memory:
Eviction:
Latency:
OOM/restart:
Mitigation:
Recovery:
Root cause:
Corrective action:
```

---

# Part 115 — Production Acceptance

## 117. Observability

-   [ ] logical Redis memory monitored.
-   [ ] RSS monitored.
-   [ ] container memory monitored.
-   [ ] node memory monitored.
-   [ ] peak tracked.
-   [ ] eviction monitored.
-   [ ] connections monitored.
-   [ ] key growth monitored.
-   [ ] capacity forecast implemented.

## 118. Data Model

-   [ ] key prefixes owned.
-   [ ] TTL expectations documented.
-   [ ] large-key review implemented.
-   [ ] unbounded collections identified.
-   [ ] value-size distribution measured.
-   [ ] Streams/JSON/Search/vector overhead included where used.

## 119. Capacity

-   [ ] fragmentation allowance considered.
-   [ ] COW/persistence headroom considered.
-   [ ] connection/buffer overhead considered.
-   [ ] container limit safely above expected runtime requirement.
-   [ ] node capacity sufficient.
-   [ ] failure/maintenance headroom validated.

## 120. Operations

-   [ ] fragmentation runbook tested.
-   [ ] OOM runbook tested.
-   [ ] big-key runbook tested.
-   [ ] missing-TTL runbook tested.
-   [ ] eviction runbook tested.
-   [ ] persistence/COW runbook tested.
-   [ ] ten failure scenarios completed.
-   [ ] production acceptance completed.

---

# 121. Knowledge Validation

1.  Why is `used_memory` insufficient by itself?
2.  What is RSS?
3.  Why can RSS exceed Redis logical memory?
4.  Why is peak memory useful?
5.  Why can millions of small keys consume significant overhead?
6.  What does `MEMORY USAGE` help investigate?
7.  Why should key-size distributions include P95/P99/max?
8.  Why are big keys risky?
9.  Why should `KEYS *` be avoided on large production databases?
10. Why should TTL distribution be sampled?
11. Why might RSS not fall immediately after expiration/deletion?
12. When does `UNLINK` defer work, and how does Active-Active differ?
13. What role does the memory allocator play?
14. Why can allocators retain memory?
15. Why is fragmentation ratio alone insufficient?
16. Why should fragmentation be measured in absolute bytes too?
17. What tradeoff does active defragmentation introduce?
18. What is copy-on-write?
19. Why can write-heavy persistence increase memory pressure?
20. Why must replication/client buffers be included in memory analysis?
21. How can a connection storm affect memory?
22. Why must Search/vector/JSON overhead be included?
23. Why is eviction not a substitute for capacity planning?
24. Why can eviction pressure affect source systems?
25. Why can Kubernetes OOM occur even if Redis logical memory looks
    below the container limit?
26. Why do requests and limits both matter?
27. What should memory headroom include?
28. Why should evidence be captured before restart when safe?
29. Why is restart not a root-cause fix?
30. What must pass before Redis memory engineering is production-ready?

---

# 122. Hands-On Acceptance Checklist

-   [ ] Captured `INFO MEMORY` in lab.
-   [ ] Compared used memory and RSS.
-   [ ] Recorded peak memory.
-   [ ] Sampled `MEMORY USAGE`.
-   [ ] Built key-size distribution.
-   [ ] Identified key types.
-   [ ] Reviewed collection cardinality.
-   [ ] Sampled TTL distribution.
-   [ ] Tested many small keys.
-   [ ] Tested large values.
-   [ ] Tested mixed-size churn.
-   [ ] Tested TTL expiration.
-   [ ] Compared DEL and UNLINK.
-   [ ] Tested connection growth.
-   [ ] Tested persistence/COW in approved lab.
-   [ ] Measured fragmentation ratio and bytes.
-   [ ] Evaluated active defrag only if supported.
-   [ ] Modeled container OOM.
-   [ ] Tested missing-TTL detection.
-   [ ] Tested big-key detection.
-   [ ] Tested expiration wave.
-   [ ] Tested connection storm.
-   [ ] Tested slow-consumer scenario.
-   [ ] Tested eviction in isolated cache database.
-   [ ] Built memory capacity worksheet.
-   [ ] Built keyspace ownership review.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 123. Cleanup

Stop the test clients and remove only the exact run-owned fixtures
described in section 27. Confirm missing-TTL fixtures are gone. Restore
approved settings, verify no background test remains and compare memory,
latency and source load with baseline. Record any residual RSS separately.
Do not initiate a restart merely to match an earlier RSS value.

---

# 124. Key Takeaways

1.  Redis memory troubleshooting requires logical memory, allocator,
    RSS, container, and node views together.
2.  `used_memory` and RSS represent different layers.
3.  RSS can remain high after logical deletion because allocator/OS
    reclamation is not instantaneous.
4.  Peak memory explains historical allocator/capacity behavior.
5.  Small-key metadata can be a major capacity component.
6.  Key-size distributions are more useful than averages alone.
7.  Big keys create memory, latency, replication, and deletion risk.
8.  Production keyspace analysis should use safe incremental sampling
    rather than blocking enumeration.
9.  Missing TTL and unbounded collections are common causes of sustained
    memory growth.
10. Logical expiration and physical RSS reduction are different events.
11. Active-Active documents blocking `UNLINK` behavior.
12. Allocator behavior is central to fragmentation analysis.
13. Fragmentation ratios must be paired with absolute byte differences.
14. Active defragmentation trades CPU for memory compaction and must be
    qualified.
15. Persistence/background operations can introduce copy-on-write
    pressure.
16. Redis should retain headroom for COW, buffers, fragmentation,
    growth, and recovery.
17. Client/replication buffers and connection counts can materially
    affect memory.
18. Search, vector, JSON, and Streams require additional memory
    modeling.
19. Eviction policy must match data semantics.
20. Eviction pressure can reduce cache hit ratio and overload source
    systems.
21. Kubernetes container limits must include RSS and transient overhead,
    not only logical dataset.
22. Node memory pressure and pod OOM are different but related failure
    modes.
23. Memory slope shape is useful forensic evidence.
24. Capture evidence before restarting when service safety allows.
25. Production memory readiness requires data-model controls,
    observability, empirical capacity, fragmentation/COW headroom,
    Kubernetes sizing, and tested runbooks together.

---

# 125. References

Validate memory fields, allocator behavior, active defragmentation
support/configuration, persistence behavior, copy-on-write metrics,
Redis Enterprise memory limits, and Kubernetes deployment guidance
against the exact deployed Redis/Redis Enterprise version and current
official documentation.

- [Redis INFO fields](https://redis.io/docs/latest/commands/info/)
- [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [SCAN cursor semantics](https://redis.io/docs/latest/commands/scan/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [TTL return values](https://redis.io/docs/latest/commands/ttl/)
- [MEMORY PURGE](https://redis.io/docs/latest/commands/memory-purge/)
- [Redis CLI diagnostics](https://redis.io/docs/latest/develop/tools/cli/)
- [Redis Software Prometheus v2 metrics](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v2/)
- [Active-Active limitations](https://redis.io/docs/latest/operate/rs/databases/active-active/planning/)
- [Eviction accounting](https://redis.io/docs/latest/develop/reference/eviction/)
- [Persistence and fork behavior](https://redis.io/docs/latest/operate/oss_and_stack/management/persistence/)
- [Kubernetes resource management](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Node-pressure eviction](https://kubernetes.io/docs/concepts/scheduling-eviction/node-pressure-eviction/)
- [Linux cgroup v2 memory accounting](https://docs.kernel.org/admin-guide/cgroup-v2.html)
- [Redis Software database configuration](https://redis.io/docs/latest/operate/rs/references/rest-api/objects/bdb/)
- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/get-started/)

---

# Next Chapter

[Chapter 70 — Redis Enterprise Command Complexity, SLOWLOG & Latency Forensics](70-redis-enterprise-command-complexity-slowlog-latency-forensics.md)

Chapter 70 will move from memory forensics into command-level
performance forensics: command complexity, event-loop impact, SLOWLOG
interpretation, latency monitoring, large-result commands, blocking
operations, Lua/functions, big-key correlation, client/network latency
separation, CPU saturation, commandstats, controlled reproduction,
troubleshooting, runbooks, and production acceptance.
