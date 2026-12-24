# Chapter 18 — Redis Hot Keys, Big Keys & Workload Skew Engineering

[← Previous · 17](17-redis-eviction-policies-memory-pressure-cache-survival-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 19 →](19-redis-ttl-strategy-expiration-engineering-data-freshness.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 2 — Caching & Application Engineering\
**Level:** Intermediate → Production Redis Workload Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Hot-key generation, big-key generation, access-skew
analysis, memory sizing, command-cost analysis, shard-concentration
reasoning, safe detection, mitigation experiments, failure injection,
observability, troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Two Redis problems are frequently confused:

``` text
hot key
```

and:

``` text
big key
```

They are not the same.

A hot key receives disproportionate traffic.

A big key consumes disproportionate memory or contains a large
collection/value.

A key can be:

``` text
hot but small
big but cold
hot and big
neither
```

The most dangerous case is often:

``` text
hot + big + expensive command
```

because traffic, CPU, memory, network, and latency can concentrate on
the same workload.

By the end, you should be able to:

-   Define hot keys and big keys precisely.
-   Distinguish traffic skew from size skew.
-   Explain why one key can dominate a Redis workload.
-   Understand shard-level concentration.
-   Identify network amplification.
-   Identify expensive operations on large collections.
-   Use safe key-size inspection techniques.
-   Use Redis diagnostic tooling carefully.
-   Build application-level hot-key telemetry.
-   Recognize hot-key cache stampedes.
-   Redesign problematic keys.
-   Split or aggregate data only when semantics permit.
-   Protect source systems when hot keys disappear.
-   Build observability and alerting.
-   Troubleshoot hot/big-key incidents.
-   Validate workload distribution before production.

------------------------------------------------------------------------

# 2. Core Production Principle

Average Redis metrics can hide severe workload concentration.

A cluster may appear healthy at the database level while:

``` text
one key
one shard
one operation
one client
```

receives a disproportionate share of work.

Always ask:

> Is the workload evenly distributed, or is a small portion of the
> keyspace dominating CPU, memory, network, or source regeneration?

**Scope:** Read [Chapter 02](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 07](07-hash-slots-key-distribution-sharding-internals.md) (slot placement), [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md), [Chapter 13](13-cache-updates-invalidation-consistency.md), [Chapter 15](15-cache-stampede-thundering-herd-source-protection.md), [Chapter 16](16-cache-warming-refresh-ahead-cold-start-engineering.md) and [Chapter 17](17-redis-eviction-policies-memory-pressure-cache-survival-engineering.md). The offline model uses standard OSS 16K CRC16 slot hashing and hypothetical equal slot ranges, not measured Redis Software shard placement. Validate actual database mode/hash policy, topology and metrics. The optional separate tiny live sample requires an exclusive disposable standard proxied Redis Software database, Redis engine 7+, an approved compatible redis-py 5.2+ client and verified TLS via Chapter 11. No actual live load, source or failover experiment; never create hot or oversized training keys on production.

------------------------------------------------------------------------

# Part 1 --- Hot Key Fundamentals

## 3. Definition

A key is hot relative to a declared time window, key-touch cohort and capacity: e.g. 40,000 touches/sec out of 100,000 one-key requests/sec = 40% share. One key may also dominate CPU time or response bytes without the highest request count. Distinguish app request, Redis command, key touch (multi-key commands can touch multiple keys), retries and actual source calls. Use rates and shares with comparable denominators; no universal hot-key QPS threshold.

------------------------------------------------------------------------

## 4. Hot Does Not Mean Large

This can be hot:

``` redis
GET config:global
```

even if the value is only:

``` text
500 bytes
```

The problem is request concentration.

A small global read-only value may be CPU/network hot; one shared write counter, lock or queue can be serialization hot. The mitigation differs by read/write semantics and command mix.

------------------------------------------------------------------------

# Part 2 --- Big Key Fundamentals

## 5. Definition

A big key is unusually large in allocated memory, logical bytes, element count, nested structure or command response cost relative to capacity and workload. Measure each separately: a million tiny fields can be a large collection; one field can also contain a large payload. Thresholds derive from per-shard memory, operation complexity, network, response limits, client processing and latency SLO, not one universal MB threshold.

------------------------------------------------------------------------

## 6. Big Does Not Mean Hot

A 50 MB object requested once per day may be big but cold.

Its risks differ from a 1 KB key requested 50,000 times/sec.

Quantify both storage and response cost over observed traffic, accounting for one-off delete/expiration/recovery effects; a cold big object can still produce a large transient latency or memory burst.

------------------------------------------------------------------------

# Part 3 --- Four Workload Classes

## 7. Classification

``` text
                 SMALL              BIG
             +----------------+----------------+
COLD         | normal         | big/cold       |
             +----------------+----------------+
HOT          | hot/small      | hot/big        |
             +----------------+----------------+
```

Each quadrant requires different mitigation.

Hot/small: coalesce and reduce request concentration. Big/cold: evaluate retention, memory and safe deletion. Hot/big: reduce transfer and command cost, then address skew. All mitigation requires authorization/freshness and consistency review.

------------------------------------------------------------------------

# Part 4 --- Why Hot Keys Matter

## 8. Resource Concentration

A hot key can concentrate:

``` text
Redis command processing
network bandwidth
client connections
shard traffic
serialization/deserialization
application synchronization
source regeneration
```

Request frequency and work per request are separate. Measure bytes/sec and CPU/latency per command and shard as well as QPS, including retries, connection/proxy and client-side bottlenecks.

------------------------------------------------------------------------

## 9. Sharded Systems

In standard sharded Redis, a single key is assigned to a hash slot/owning primary shard at a time (apart from migration/transient routing); a replica can serve reads only under explicitly supported routing/consistency contracts. Replication is not independent write scaling. Redis Software proxy versus OSS Cluster API, legacy/custom hashing and Active-Active differ; consult Chapter 07, actual slot/key placement and supported modes. Adding shards can move an overloaded key or distribute other keys, but does not partition one logical value's primary operations. A shard can have high CPU/network/latency while database average is low.

------------------------------------------------------------------------

# Part 5 --- Why Big Keys Matter

## 10. Memory Concentration

One big value can consume the memory of thousands of ordinary cache
entries.

Big keys can contribute to:

``` text
memory pressure
evictions
network bursts
longer transfers
higher serialization cost
slow delete behavior
replication/recovery cost
```

MEMORY USAGE is a per-key allocation estimate, not total RSS, replicated quota or response bytes. Replication, fragmentation, persistence/COW, lazy frees and per-shard limits add costs; see Chapter 17.

------------------------------------------------------------------------

## 11. Collection Command Cost

Command time complexity is not the entire latency or byte cost. For example, GET/HGET typically have O(1) lookup complexity but may return large values; HGETALL and SMEMBERS are O(N) in full collection cardinality; LRANGE is O(S+N) (start offset distance plus elements returned); ZRANGE is generally O(log N + M) with M returned (large LIMIT offsets may cost more); XRANGE cost grows with returned entries. Prefer targeted fields, bounded ranges and application-side byte/cardinality limits. HSCAN/SSCAN/ZSCAN iteratively traverse collections, but COUNT is a hint, may return many items/duplicates, and no snapshot/order/strict pagination guarantee. Limit work, response bytes, time and pages; a single large item can still exceed a byte budget. Do not use complexity notation alone to approve a command under load.

------------------------------------------------------------------------

# Part 6 --- Hot + Big

## 12. Dangerous Combination

If each successful GET returns 5 MB (decimal = 5,000,000 bytes) at 2,000 reads/sec, response payload alone is 10,000 MB/s = 10 GB/s = 80 Gbit/s. If 5 MiB was intended, the number is 10,000 MiB/s (~9.77 GiB/s, ~83.89 Gbit/s). This is a demand estimate, not a measured feasible throughput. RESP/TLS/TCP, requests, retries, client/proxy work and compression affect wire cost. Primary reads are not replicated as data writes; replication/persistence traffic is an additional separate workload, especially for writes and invalidations. Measure each path and cap realistic response size/QPS.

------------------------------------------------------------------------

# Part 7 --- Workload Skew

## 13. Uniform vs. Skewed

Uniform:

``` text
many keys receive similar traffic
```

Skewed:

``` text
small number of keys receive most traffic
```

Real application traffic is frequently skewed.

Capacity planning based only on:

``` text
total operations/sec / number of shards
```

can therefore be misleading.

Compare per-shard load normalized by actual capacity/roles, max-to-mean ratio and weighted operation/byte/CPU distributions. Equal key counts or slots do not imply equal workload. Avoid mixing primary and replica metrics or different windows.

------------------------------------------------------------------------

# Part 8 --- Zipf-Like Access

## 14. Popularity Distribution

A Zipf-like popularity curve often has a small high-demand head and long tail; it is a useful model, not an assumed distribution or universal exponent. Measure stable and burst windows, tenant/hot-set changes, skew and bytes/CPU cost. A uniform synthetic key distribution can still have a single dominant request key.

------------------------------------------------------------------------

# Part 9 --- Hot-Key Causes

## 15. Common Causes

``` text
global configuration key
shared feature flag
homepage payload
popular product/entity
tenant metadata
leaderboard
rate-limit counter
shared lock
central queue
single session/state object
poor key design
```

Distinguish hot reads from expensive shared writes (counters/locks/queues): replicas/local cache cannot safely distribute changing authority without a redesigned consistency/ordering contract.

------------------------------------------------------------------------

# Part 10 --- Accidental Hot Keys

## 16. Design Errors

Examples:

``` text
all users share one cache key
tenant ID omitted
date partition omitted
single global counter
all work pushed to one list
one lock protects unrelated entities
```

Always verify key cardinality against intended business dimensions.

A missing tenant or authorization dimension is also a potential data-isolation incident, not merely a performance issue. Stop unsafe serving, follow security/incident process and invalidate/rebuild approved scoped representations; never print raw sensitive identifiers to diagnose cardinality.

------------------------------------------------------------------------

# Part 11 --- Big-Key Causes

## 17. Common Causes

``` text
unbounded list
unbounded stream
ever-growing set
large JSON document
whole result set cached as one string
large hash
large sorted-set leaderboard
missing retention
missing pagination
aggregation into one object
```

Apply independent maximum payload bytes, maximum field/element count, growth rate and lifetime/retention limits; measure actual encoded allocation and compressed/uncompressed response cost for representative records.

------------------------------------------------------------------------

# Part 12 --- Unbounded Collections

## 18. Growth Risk

Unbounded append to lists, sets, hashes, sorted sets or Streams can grow one key indefinitely; setting key TTL only once does not enforce per-item retention, and continually refreshing TTL can keep all accumulated entries. For a disposable bounded list, design an append-plus-trim operation with appropriate atomicity; LTRIM removes items and cost grows with removed elements, so bound work. Streams support XADD MAXLEN/MINID and XTRIM, with approximate (~) trimming potentially retaining extra entries and version-dependent LIMIT/consumer-group reference behavior. Never trim durable queue/history just to reduce memory: respect policy, consumer checkpoints/PENDING, replay, audit and ordering, and validate the exact version. Use paging/time partitions with lifecycle ownership and safe expiry, not a blanket deletion/TTL rule.

------------------------------------------------------------------------

# Part 13 --- Safe Size Inspection

## 19. `MEMORY USAGE`

MEMORY USAGE on an explicitly approved known key returns an estimate including key/value administrative allocation; nested types are sampled (default SAMPLES 5, SAMPLES 0 examines all nested elements and can be expensive). A nil response is missing, not zero. Estimate across a bounded representative population; label type, version, encoding and scope. CRDB overhead can differ; do not infer node/replica memory or raw response size from a single key. The optional size-only lab in Section 45 measures only its known synthetic keys.

------------------------------------------------------------------------

## 20. Data-Type Cardinality

| Type | Logical inspection | Meaning |
|---|---|---|
| String | STRLEN | Bytes, not Unicode characters |
| Hash | HLEN | Field count |
| List | LLEN | Element count |
| Set | SCARD | Member count |
| Sorted set | ZCARD | Member count |
| Stream | XLEN | Currently retained entries, not pending count or all-time additions |

These commands do not retrieve values. Missing keys can return zero; zero is not proof a key exists, and wrong type can error. Identity/type/existence and size may change between commands; a diagnostic sample is not a snapshot. Do not read entire values for sizing; use bounded MEMORY USAGE. Modules/JSON require separately supported inspection.

------------------------------------------------------------------------

# Part 14 --- Avoid Dangerous Discovery

## 21. `KEYS *`

Do not use KEYS * for large or production discovery. SCAN is incremental, not zero-cost: COUNT is a hint; a page may return zero or many items, duplicates are possible, and changing keys/resharding prevent a fixed snapshot. Scope to an approved literal namespace and relevant shard/endpoint per actual proxy/Cluster API; cursor completion applies to that scope only. Use finite key/page/time budgets and delays, deduplication bounded by scope, sample cost and stop conditions. Chapter 11's read-only bounded aggregate audit is a starting point; never use a scan result as deletion authority.

------------------------------------------------------------------------

# Part 15 --- Redis CLI Big-Key Analysis

## 22. Diagnostic Tooling

Check local redis-cli --version and --help and the deployed endpoint/ACL support before planning diagnostics. CLI modes use incremental SCAN plus inspections, may traverse the entire reachable keyspace, affect latency/heat and expose key names. --bigkeys compares logical length/cardinality by type, --memkeys estimates memory, and newer --keystats combines both with distribution details (check local CLI availability; --*-samples controls nested MEMORY USAGE sampling where supported). --pattern narrows returned matches, not necessarily server work; --count is a hint; -i pacing and a hard external stop budget are different controls. Do not run full discovery on shared production by default. Use approved secure TLS, scope/role, per-shard sampling plan, limited pages/time/commands and stop on SLO impact; restrict and redact output (no raw identities in shared logs). No CLI scan performed here.

------------------------------------------------------------------------

# Part 16 --- Hot-Key Detection

## 23. Application Telemetry

Use application/client telemetry at the actual call site: allowed pattern/operation, request/key-touch count, latency, outcome, bounded response/request bytes and safe source/regeneration reason; separate offered/admitted/successful and retries. Count all touches with a clear denominator for multi-key operations. Map to actual shard where supported, do not assume static topology. For exceptional investigation use a tightly controlled keyed HMAC of canonical scoped identity with rotating secret, limited retention/access and bounded candidate counts. Plain hash of predictable IDs can be reversed by guessing; even HMAC is pseudonymization, not anonymization. Do not log values, tokens or raw patient/customer identifiers. Keep identity-level output out of metric labels; aggregate only and prefer sampled/heavy-hitter diagnostics.

------------------------------------------------------------------------

## 24. Pattern-Level Metrics

Use a fixed allowlist of low-cardinality pattern, operation and outcome labels, e.g. product-summary, tenant-config (pattern category only, no tenant ID), read and hit/miss. Cap cardinality/window and avoid raw keys, hashed IDs or per-tenant free-text metric labels. To discover heavy hitters use bounded candidate structures (e.g. Misra-Gries as Section 45 demonstrates) with documented error bounds and a controlled second-pass count on the same bounded trace if available; approximate results are not exact QPS or a comprehensive key inventory.

------------------------------------------------------------------------

# Part 17 --- Redis Hot-Key Diagnostics

## 25. Server-Side Tools

Three different signals:

- redis-cli --hotkeys scans keys and uses OBJECT FREQ; available only with an LFU eviction policy, giving a decaying logarithmic access-frequency estimate, not exact recent request count. Do not switch eviction policy for diagnosis.
- Redis Open Source 8.6+ documentation introduces HOTKEYS START/GET/STOP for CPU and network-byte heavy hitters (not generic request-rate ranking). Confirm exact Redis Software engine/mode, server and permission support. It starts a server-side tracking session; obtain admin approval, use a finite DURATION, bounded COUNT and appropriate SAMPLE ratio, scope to the relevant actual server/slots when supported, and ensure stop/review of the session. Sampling/slot coverage and attribution affect results, and output contains raw key names; never enable or collect on production without controlled data handling and impact monitoring. Avoid taking over or stopping someone else's session. Not executed here.
- INFO commandstats and scoped SLOWLOG can identify command-level cost, not complete key hotness. SLOWLOG measures command execution time rather than network/client latency and entries may expose keys/arguments. Avoid broad MONITOR (streams commands, high overhead/exposure) and unbounded diagnostic dumps. Application metrics remain the primary source of request shares.

------------------------------------------------------------------------

# Part 18 --- Shard Concentration

## 26. One Key, One Placement

Resolve actual owning shard and primary/replica/endpoint path from approved topology data; standard 16K slot uses CRC16-XMODEM and the first opening brace and first following closing brace (hash the enclosed bytes only if non-empty; otherwise hash the whole key) (Chapter 07). The lab's equal contiguous slot ranges are hypothetical only; Redis Software placement/legacy/custom hashing can differ. One shard can be overloaded while other shards remain healthy; compare per-shard operations, bytes, CPU, latency, memory, eviction and proxy/client connection health.

------------------------------------------------------------------------

## 27. More Shards May Not Fix One Hot Key

More shards can distribute different keys or move a hotspot to a better-resourced placement, but do not divide one logical key's primary operations. Replicas/follower reads may help eligible, stale-tolerant reads with supported routing, not hot writes; confirm lag/consistency contract. Avoid resharding solely on database-wide average; capacity and topology changes require approved staged validation.

------------------------------------------------------------------------

# Part 19 --- Network Amplification

## 28. Large Reads

For successful full-value reads, payload bytes/sec ≈ response payload bytes × reads/sec. Example 2 MB (decimal) × 500/sec = 1 GB/s = 8 Gbit/s; 2 MiB × 500/sec = 1,000 MiB/s (1,048,576,000 bytes/s ≈ 8.39 Gbit/s). Sum actual response sizes for variable values, weighted by the same request cohort; track request, replication/write, compression and protocol/TLS overhead separately. Model numbers are demand estimates, not achievable network/link throughput.

------------------------------------------------------------------------

# Part 20 --- Client Impact

## 29. Redis Is Only Part of the Path

Large values also affect:

``` text
client network
client memory
deserialization
garbage collection
application CPU
response latency
```

A Redis server can appear acceptable while clients struggle.

Measure end-to-end client queue time, serialization/compression CPU, allocation/GC, network and output-buffer pressure. A server SLOWLOG with no slow entries does not rule out client/network delays. Keep payload and response-byte ceilings independent of command count.

------------------------------------------------------------------------

# Part 21 --- Big Deletes

## 30. Prefer Non-Blocking Deletion Where Appropriate

UNLINK removes keys from the logical keyspace and defers heavy reclamation work where applicable; command removal is O(1) per key, background allocation reclamation can still be O(N), with CPU/memory and lazyfree backlog. Not instantaneous RSS reduction, zero-cost operation or atomic across arbitrary slots. DEL on large collections can perform synchronous expensive reclamation depending on config/type. Do not delete a hot key as diagnosis or infer ownership from a prefix. For approved disposable/retired exact keys check owner, source load/TTL/version/replay impact, topology, finite batch, response and absence; protect source before removal and monitor async reclaim. No shared-system deletion in the lab.

------------------------------------------------------------------------

# Part 22 --- Big-Key Redesign

## 31. Split Only When Semantics Permit

Decompose by natural independent access/authorization and retention units (tenant, entity, date, page/component). Maintain source version, immutable manifest or approved generation/cutover, all-or-nothing or partial-result contract and rollback. More keys add metadata and round-trips; multi-key atomicity generally requires same-slot keys, which may concentrate load, while cross-slot proxy operations need documented semantics (not an atomic distributed transaction). Hash tags used for same-entity consistency must not place unrelated tenants/hot partitions into one global slot. Evaluate fan-out, read/write amplification, per-shard/capacity and source-cost trade-offs before migration.

------------------------------------------------------------------------

# Part 23 --- Avoid Over-Aggregation

## 32. One Giant Cached Response

Instead of:

``` text
tenant:1001:all-data
```

consider whether the application naturally accesses smaller independent
components.

Cache the unit that matches access semantics.

Project only needed fields, use bounded page sizes and stable source/manifest semantics; splitting data is not merely truncating responses. Validate business output and authorization parity, expiry/invalidation for every representation, cache-miss source budgets and rollback. Do not publish stale or incomplete composite as current.

------------------------------------------------------------------------

# Part 24 --- Hot-Key Replication at Application Layer

## 33. Advanced Pattern

For immutable/versioned data or safely replicated disposable representations only, distribute reads across several logical key copies with distinct independent hash inputs, verify actual separate slot/shard placement and traffic routing. A common tag such as {entity} on every copy places them in the same slot and defeats spreading. Distinct tags/keys do not guarantee distinct shards. The offline example deliberately finds four keys in four hypothetical ranges; real placement and failover routing must be verified. Extra copies multiply memory/writes/warming/invalidation; one fleet source-admission budget must cover duplicate copy misses. Publish versioned immutable objects/manifest, use approved hard-age/epoch/invalidation policy and cutover, never replicate changing authorization, lock/counter/queue authority by naïve random routing. Local/replica routing and application copies are different mechanisms. Do not assume load will distribute evenly or read-your-writes.

------------------------------------------------------------------------

# Part 25 --- Local Cache

## 34. Two-Level Caching

Use bounded L1 local caches only when data and business semantics permit. Track per-instance byte/count limits, hard deadlines from source observation, tenant/representation identity, invalidation/version continuity and fleet cold-start budget. Redis client-side tracking can notify clients about invalidations when supported but disconnect/reconnect and failed notification handling require clearing/blocking/rebuilding appropriately; do not treat a cache hit as authoritative. Strict-current authorization/clinical/financial decisions need authoritative reads or a separately proven consistency protocol. L1 is not fallback permission to exceed hard age.

------------------------------------------------------------------------

# Part 26 --- Hot-Key Expiration

## 35. Stampede Risk

A single hot object's expiry can cause many simultaneous misses even with TTL jitter; jitter spreads independent deadlines, not one key. Reuse Chapter 15's bounded local/distributed single-flight, owner-checked publication, independent fleet source rate/concurrency budgets, finite waiter/deadline, bounded retry and explicitly permitted stale-while-revalidate/refresh-ahead. No guarantee of exactly one source load across lease expiry, eviction/failover or lost replies; protect source independently. At/after hard source-age deadline the old value cannot be returned.

------------------------------------------------------------------------

# Part 27 --- Hot-Key Eviction

## 36. Same Regeneration Problem

A hot key may disappear because of memory pressure rather than TTL.

The source does not care why Redis missed.

Stampede protection must work for both expiration and eviction.

Eviction may also remove lease/fence state. Lost/ambiguous lease or missing/rolled-back epoch requires reconciliation/approved authoritative fallback or fail closed; do not blindly refill or recreate consistency state. Distinguish misses from cache errors and invalid observations.

------------------------------------------------------------------------

# Part 28 --- Hot-Key Warming

## 37. Priority

Chapter 16 introduced warming tiers.

Known hot keys normally belong near the highest warming priority because
their absence produces disproportionate source load.

Prioritize measured future utility and source cost within Chapter 16's independent aggregate budget, per-shard headroom and approved freshness. Pause warming if churn/pressure; not all hot keys should be proactively cached or replicated (especially strict-current/sensitive state).

------------------------------------------------------------------------

# Part 29 --- Observability

## 38. Key/Pattern Metrics

Capture bounded-pattern request/operation/key-touch counts, exact or estimated top-1/top-N share with sample denominator and confidence/error bound, payload bytes/latency, fresh/approved stale/negative/missing/invalid/cache-error/rejected outcomes, source regeneration attempts including retries and warm/refresh. Limits on labels/telemetry memory/retention are mandatory. No raw IDs, tokens or per-key labels.

------------------------------------------------------------------------

## 39. Shard Metrics

Use documented Redis Software per-shard/database/node/proxy metrics for deployed version and role, including CPU, operations, bytes, memory/evictions and latency where available. Confirm topology and counter/reset window; normalize by role/capacity, preserve max and distributions as well as aggregates. No arbitrary metric names or assuming endpoint INFO gives each shard. Track source and app telemetry independently.

------------------------------------------------------------------------

## 40. Big-Key Metrics

Useful signals:

``` text
value size distribution
collection cardinality
largest sampled keys
growth rate
large-response latency
large-delete activity
```

Differentiate bytes allocated from bytes returned, cardinality, max item size and byte-weighted TTL coverage; use bounded sampling and growth slope/retention windows. Account for missed/changed keys, module types and asynchronous deletion. Do not expose individual large key IDs in metrics.

------------------------------------------------------------------------

# Part 30 --- Skew Metrics

## 41. Top-Key Share

Define a comparable window. Top-1 share = maximum count of key touches / total key touches. If all 100,000 requests each touch exactly one key and 25,000 touch the same key, share = 25%. If commands touch multiple keys, either report per-touch denominator or explicitly assign per-command weight (not mixed). Track distinct observed keys, actual shard load, bytes/CPU share and source outcomes; no zero denominator or universal incident threshold.

------------------------------------------------------------------------

## 42. Top-N Share

Top-N share uses sum of counts for N distinct most-touched keys / all comparable touches (for N greater than distinct count, sum all). Top-1 and top-10 separate concentration from a broad hot set; zero observations = unavailable. Do not sum per-shard or per-worker top-N shares; overlapping identities and missing candidates bias the result. Merge comparable counts/sketches with documented error and scope, or use a controlled exact bounded trace. Report estimated bounds and total denominator, not exact percentages for sampled/unobserved events. For cost skew calculate analogous byte/CPU-weighted shares.

------------------------------------------------------------------------

# Part 31 --- Hands-On Lab

## 43. Objectives

The default lab analyzes a bounded synthetic one-key successful-read trace, slot mapping, request and byte skew, a hypothetical independent-copy distribution, and bounded heavy-hitter candidate estimates. It does not send any Redis or source requests. Optional separate sequential size-only exercise demonstrates two small strings and a small list with unique ownership, bounded access and cleanup. Large production payload, real client performance, memory pressure and live concurrent failover/load are not exercised.

------------------------------------------------------------------------

## 44. Prerequisites

Offline: Python 3.10+ standard library and temporary local directory. No network, installed Redis, real customer data or credentials. Optional size sample uses `ttl_connection.py` from [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md), approved redis-py 5.2+, verified TLS, secure interactive credential entry, bounded connect/socket timeout and no automatic retries. Confirm exact scope/ticket, database UID, endpoint, engine 7+, exclusive disposable standard proxied DB and measured spare capacity independently (PING verifies connectivity, not database identity). Use least-privilege scoped ACL allowing required SET, EXISTS, EVAL, RPUSH, PEXPIRE, STRLEN, LLEN, MEMORY USAGE, PTTL, LRANGE, UNLINK and PING on the allowed lab scope only; confirm supported commands including redis.acl_check_cmd. No production key discovery or admin settings, no default localhost, unverified TLS or passwords in script/command history.

------------------------------------------------------------------------

# Part 32 --- Generate Workload

## 45. Create `skew_lab.py` and optional disposable size example

**Default offline model:** save `skew_lab.py`. It uses the standard 16K CRC16-XMODEM first-brace-pair rule (hash enclosed nonempty bytes, otherwise the whole key), a hypothetical equal contiguous slot partition, at most 10,000 synthetic events and 128 catalog keys, and logical successful-response payload bytes. This is not an actual Redis Software slot map, actual network or latency, or a measured QPS test. No big payload is allocated; the model simply counts weights. Copies are independently mapped and chosen round-robin solely to illustrate a conditional read distribution, not a real replication, invalidation or consistency implementation.

The bounded Misra-Gries demonstration holds at most K counters. Each all-full decrement round cancels K+1 events. The retained count is a lower bound and its upper bound is retained count plus decrement rounds; an absent key has count at most the number of rounds. All identities above N/(K+1) occur in the retained candidates, but this is not necessarily the exact top-K. A second pass verifies counts only for retained candidates on the **same bounded synthetic trace**, not an unbounded log or production exact inventory. Do not print or persist raw real identities. Sampling windows, merging, privacy and cost-weighted telemetry need independent design.

``` python
"""Offline synthetic request/byte skew, NOT a Redis load generator."""
from binascii import crc_hqx
from collections import Counter
import math

MAX_EVENTS = 10_000
MAX_KEYS = 128
MAX_VALUE = 16 * 1024 * 1024

def require(ok, label):
    if not ok:
        raise RuntimeError(label)

def slot(key):
    """Standard OSS 16K CRC16-XMODEM hash-tag rule, binary keys."""
    if not isinstance(key, bytes) or not 1 <= len(key) <= 256:
        raise ValueError("bounded synthetic byte key required")
    start = key.find(b"{")
    end = key.find(b"}",start+1) if start >= 0 else -1
    tag = key[start+1:end] if 0 <= start and end > start+1 else key
    return crc_hqx(tag,0) % 16384

def shard(key, count=4):
    # Hypothetical equal contiguous slot ranges only, NOT actual placement.
    if type(count) is not int or count not in (1,2,4,8,16):
        raise ValueError("synthetic shard count")
    return slot(key)*count//16384

def payload_rate(value_bytes, reads_per_second):
    if (type(value_bytes) is not int or not 0 <= value_bytes <= MAX_VALUE
            or type(reads_per_second) not in (float,int)
            or not 0 <= reads_per_second <= 10_000_000
            or not math.isfinite(reads_per_second)):
        raise ValueError("invalid bounded example")
    return value_bytes*reads_per_second

def analyze(events, sizes, count=4):
    """Exact finite one-key successful-read trace; logical payload bytes."""
    if not isinstance(events,(tuple,list)) or len(events)>MAX_EVENTS:
        raise ValueError("bounded trace required")
    if not isinstance(sizes,dict) or len(sizes)>MAX_KEYS:
        raise ValueError("bounded synthetic catalog required")
    if type(count) is not int or count not in (1,2,4,8,16):
        raise ValueError("synthetic shard count")
    per_shard=[0]*count
    byte_shard=[0]*count
    by_key=Counter()
    total_bytes=0
    for k,n in sizes.items():
        slot(k)
        if type(n) is not int or not 0 <= n <= MAX_VALUE:
            raise ValueError("invalid synthetic value size")
    for key in events:
        if not isinstance(key,bytes) or key not in sizes:
            raise ValueError("unknown synthetic event")
        i=shard(key,count)
        n=sizes[key]
        by_key[key]+=1
        per_shard[i]+=1
        byte_shard[i]+=n
        total_bytes+=n
    top=sorted(by_key.values(),reverse=True)
    n=len(events)
    return {
        "requests":n,"active_keys":len(by_key),
        "top1":top[0]/n if n else None,
        "top10":sum(top[:10])/n if n else None,
        "shard_requests":per_shard,"shard_payload_bytes":byte_shard,
        "payload_bytes":total_bytes,
        "max_to_mean":max(per_shard)/(n/count) if n else None,
    }

def candidates(prefix, count=4, per_shard=1):
    """Find independent synthetic keys in each *modeled* shard."""
    if (not isinstance(prefix,bytes) or not 1 <= len(prefix)<=32
            or b"{" in prefix or b"}" in prefix
            or type(count) is not int or count not in (1,2,4,8,16)
            or type(per_shard) is not int or not 1 <= per_shard <= 8):
        raise ValueError("bounded independent-key request")
    groups=[[] for _ in range(count)]
    for i in range(4096):
        key=prefix+b":"+str(i).encode()
        bucket=groups[shard(key,count)]
        if len(bucket)<per_shard:
            bucket.append(key)
        if all(len(g)==per_shard for g in groups):
            return groups
    raise RuntimeError("bounded synthetic placement search exhausted")

def workload(hot_percent=80, replicate=False, hot_bytes=1024):
    if type(hot_percent) is not int or not 0 <= hot_percent <= 100:
        raise ValueError("integer percent required")
    if type(replicate) is not bool:
        raise ValueError("boolean replication model required")
    hot=[g[0] for g in candidates(b"hot")]
    cold=[k for group in candidates(b"cold",per_shard=5) for k in group]
    selected=hot if replicate else hot[:1]
    sizes={k:hot_bytes for k in selected}
    sizes.update({k:1024 for k in cold})
    h=10*hot_percent
    # Exactly 1000 successful one-key reads; event counts, NOT QPS.
    trace=[selected[i%len(selected)] for i in range(h)]
    trace.extend(cold[i%len(cold)] for i in range(1000-h))
    return analyze(trace,sizes)

def heavy_candidates(events, capacity=8):
    """Misra-Gries candidate counters: bounded, not exact heavy-hitter counts."""
    if (type(capacity) is not int or not 1 <= capacity <= 64
            or not isinstance(events,(tuple,list)) or len(events)>MAX_EVENTS):
        raise ValueError("bounded input")
    counters={}
    rounds=0
    for key in events:
        slot(key)
        if key in counters:
            counters[key]+=1
        elif len(counters)<capacity:
            counters[key]=1
        else:
            rounds+=1
            counters={k:v-1 for k,v in counters.items() if v>1}
    # Retained count is a lower bound; missing key count <= rounds.
    # Exact counts for retained candidates only, using the *same* finite trace.
    verified=Counter(k for k in events if k in counters)
    return counters,rounds,dict(verified)

def demo():
    base=workload()
    distributed=workload(replicate=True)
    extreme=workload(hot_percent=99)
    big=workload(hot_bytes=2*1024*1024)
    require(base["shard_requests"]==[850,50,50,50],"baseline shard skew")
    require(base["top1"]==.8 and base["top10"]==.89,"top shares")
    require(distributed["shard_requests"]==[250]*4,"copy placement model")
    require(base["payload_bytes"]==distributed["payload_bytes"],"byte equality")
    require(extreme["top1"]==.99,"extreme skew")
    require(big["payload_bytes"]==800*2*1024**2+200*1024,"byte skew")
    require(payload_rate(2*1024**2,500)==1000*1024**2,"payload rate")
    require(slot(b"a{shared}0")==slot(b"b{shared}1"),"same tag")
    lower,rounds,exact=heavy_candidates([b"hot"]*800+[b"cold"+str(i).encode()
                      for i in range(200)])
    require(lower[b"hot"]<=800<=lower[b"hot"]+rounds and exact[b"hot"]==800,
            "bounded candidate estimate")
    print("Single hot key:",base["shard_requests"],"top share",base["top1"])
    print("Four independently placed copies:",distributed["shard_requests"])
    print("Hot + big payload bytes per trace:",big["payload_bytes"])
    print("2 MiB x 500 reads/s:",payload_rate(2*1024**2,500)//1024**2,"MiB/s")
    print("Bounded heavy-hitter candidate, slot and extreme-skew checks passed")

if __name__=="__main__":
    demo()
```

**Optional tiny live sample only:** Two strings (1 KiB and 16 KiB) plus one list of 16 fixed 32-byte elements (total supplied payload 17.5 KiB, excluding allocations/protocol) in an exclusive disposable database; no load or pressure. Save `create_list.lua`. Unlike append-then-expire over separate commands, the isolated script checks absence and ACLs before bounded RPUSH/PEXPIRE in one same-server invocation. No overwrite of an existing key, no user-supplied elements. Redis scripts run atomically with respect to other commands but do not roll back on error. A known created-without-TTL result is explicitly tracked and prompts exact cleanup; timeout/unknown response requires isolation and administrator reconciliation. No live use on a shared namespace.

``` lua
-- Standard engine 7+ teaching initializer. No supplied payload or wildcard.
if #KEYS ~= 1 or #ARGV ~= 0 then return "BAD_ARGUMENT" end
local key = KEYS[1]
if #key ~= 56 or not key:match("^tutorial:chapter18:[0-9a-f]+:list$") then
    return "BAD_ARGUMENT"
end
if not redis.acl_check_cmd("EXISTS", key) then return "DENIED" end
if redis.call("EXISTS", key) ~= 0 then return "COLLISION" end
local values = {}
for i=1,16 do values[i] = string.rep("e",32) end
if not redis.acl_check_cmd("RPUSH", key, unpack(values))
   or not redis.acl_check_cmd("PEXPIRE", key, "120000") then
    return "DENIED"
end
if redis.call("RPUSH",key,unpack(values)) ~= 16 then
    return redis.error_reply("unexpected list creation")
end
-- Scripts are atomic wrt other commands, not rollback transactions.
local ttl = redis.pcall("PEXPIRE",key,"120000")
if ttl ~= 1 then return "CREATED_NO_TTL" end
return "CREATED"
```

Save `live_size_lab.py` beside the Lua file and Chapter 11 helper. It uses a new run ID, SET NX EX for strings, confirmed creation tracking, bounded first-four list range and exact UNLINK/absence cleanup. No whole-collection read, no real traffic, no pattern deletion. Unknown writes are not adopted as owned; the exclusive disposable database must be isolated after ambiguous creation/cleanup.

``` python
"""Optional sample, no live pressure or hot-key traffic."""
from pathlib import Path
import uuid
from ttl_connection import connect_approved

def require(ok, label):
    if not ok:
        raise RuntimeError(label)

def run(client, script):
    base="tutorial:chapter18:"+uuid.uuid4().hex+":"
    owned=[]
    uncertain=False

    def inspect(key):
        size=client.memory_usage(key,samples=5)
        ttl=client.pttl(key)
        require(type(size) is int and size>0,"positive sample bytes")
        require(type(ttl) is int and 0<ttl<=120000,"expected finite TTL")
        return size

    try:
        for label,n in (("small",1024),("larger",16384)):
            key=base+label
            uncertain=True
            reply=client.set(key,b"x"*n,nx=True,ex=120)
            if reply is False or reply is None:
                uncertain=False
                raise RuntimeError("unexpected collision; stop")
            require(reply is True,"confirmed creation")
            owned.append(key)
            uncertain=False
            require(client.strlen(key)==n,"synthetic string length")
            print(label,"payload bytes",n,"allocation sample",inspect(key))

        key=base+"list"
        uncertain=True
        reply=client.eval(script,1,key)
        if reply in (b"DENIED",b"BAD_ARGUMENT",b"COLLISION"):
            uncertain=False
            raise RuntimeError("list not created; stop")
        require(reply in (b"CREATED",b"CREATED_NO_TTL"),"known list outcome")
        owned.append(key)
        uncertain=False
        require(reply==b"CREATED","list created without confirmed TTL")
        require(client.llen(key)==16,"synthetic list length")
        print("list elements",16,"allocation sample",inspect(key))
        page=client.lrange(key,0,3)
        require(isinstance(page,list) and len(page)==4
                and all(x==b"e"*32 for x in page),"bounded synthetic page")
        print("Bounded page elements:",len(page))
    finally:
        failed=uncertain
        for key in owned:
            try:
                if client.unlink(key) not in (0,1) or client.exists(key)!=0:
                    failed=True
            except Exception:
                failed=True
        if failed:
            raise RuntimeError("unknown creation/cleanup; isolate disposable DB")

if __name__=="__main__":
    root=Path(__file__).resolve().parent
    client=connect_approved("DISPOSABLE KEY SIZE LAB")
    try:
        run(client,(root/"create_list.lua").read_text())
    finally:
        client.close()
```

------------------------------------------------------------------------

## 46. Run

Run the offline script:

``` bash
python skew_lab.py
```

Verified output:

``` text
Single hot key: [850, 50, 50, 50] top share 0.8
Four independently placed copies: [250, 250, 250, 250]
Hot + big payload bytes per trace: 1677926400
2 MiB x 500 reads/s: 1000 MiB/s
Bounded heavy-hitter candidate, slot and extreme-skew checks passed
```

Exactly 1,000 synthetic single-key successful-read events: 800 hot, 200 cold. The single-key max-to-mean request ratio is 3.4, versus 1.0 for the idealized copy distribution; total logical bytes do not fall merely because copies are spread. The hot-plus-big trace counts 800 × 2 MiB plus 200 × 1 KiB without allocating or transmitting those values.

Optional (separate explicit disposable-purpose approval):
``` bash
python live_size_lab.py
```
Expected: logical string lengths 1,024 and 16,384 bytes; list 16 elements; first page 4 elements; positive MEMORY USAGE sample and finite TTL for each. Exact memory allocations vary. This is a sequential size comparison, not a big-key or hot-key load test. Reviewer executed only Python offline/mocked client and Lua mock API, no real Redis.

------------------------------------------------------------------------

# Part 33 --- Interpret the Lab

## 47. Hot but Small

In the synthetic base trace one 1 KiB response key accounts for 800/1,000 requests even though its bytes per response equal cold keys. The key's owning hypothetical shard receives 850 requests (including background), versus 250 mean. It illustrates request skew, not real CPU or latency.

------------------------------------------------------------------------

## 48. Big but Not Necessarily Hot

The big-response scenario changes only the hot response weight to 2 MiB (no actual big allocation); traffic count stays 80% but bytes become 1,677,926,400 per trace. An unrequested big value would be cold yet still consume memory if materialized. The optional live size sample compares small values only; real oversized-value behavior remains unmeasured.

------------------------------------------------------------------------

## 49. Large Collection

Cardinality and allocated memory are distinct. Optional live script creates only 16 fixed 32-byte list elements using the guarded initializer, checks LLEN/MEMORY USAGE/PTTL and reads a four-element page. It never creates a 50,000-entry list or grows an unbounded collection. Actual large-list costs require separate controlled staging tests.

------------------------------------------------------------------------

# Part 34 --- Safe Collection Access

## 50. Avoid Whole-Collection Reads

Use a bounded, authorized page and byte/element ceiling. For the known tiny isolated list, LRANGE key 0 3 returns up to four elements (stop index inclusive). Avoid LRANGE key 0 -1, HGETALL/SMEMBERS or other entire large collection reads in shared systems. LRANGE near a far offset may be costly even with few returned items; pagination over a changing list can duplicate/omit data, so use stable manifest/cursor semantics where required. SCAN-family COUNT is a hint, not a hard byte/element limit; bounded response design begins with bounded stored items.

------------------------------------------------------------------------

# Part 35 --- Network Calculation Lab

## 51. Formula

A successful response with a 2 MiB string at 500 reads/sec demands 1,000 MiB/s = 1,048,576,000 bytes/sec (~8.39 Gbit/s) before overhead. A trace payload total is not a rate until divided by the actual elapsed interval. The offline payload_rate function checks arithmetic only, not a benchmark. Measure actual request/response and network direction/overhead, compression and retries separately.

------------------------------------------------------------------------

# Part 36 --- Hot-Key Expiration Lab

## 52. Hot-Key Expiration Scenario

Do not DEL a real hot key to induce a miss storm. Tabletop: 10,000 callers at expiry can generate up to 10,000 initial source attempts if every caller misses and independently falls back; retries can multiply that. Chapter 15 demonstrates eight synthetic callers with eight naive source calls vs one local coalesced call. Distributed lease expiry/failover may allow duplicates; bounded total source admission, hard freshness and finite wait are mandatory. Chapter 18's trace does not simulate concurrent expiration or source calls; live failure acceptance deferred.

------------------------------------------------------------------------

# Part 37 --- Big-Key Delete Lab

## 53. Use `UNLINK`

The optional size sample uses exact UNLINK for its confirmed exclusive-run keys and then EXISTS to verify logical absence, not actual reclamation/RSS. No manual delete-before-rerun or unscoped namespace cleanup. Large deletion behavior and background CPU/memory reclamation require separate approved staged testing; no live big delete performed.

------------------------------------------------------------------------

# Part 38 --- Application Telemetry Lab

## 54. Count Key Patterns

Use allowlisted low-cardinality pattern and operation labels, separate outcome and byte metrics, safe aggregate heavy-hitter estimate with a documented denominator and window; never raw/hashes of customer/patient IDs as label values. The synthetic heavy_candidates function bounds memory and verifies candidate counts only against its same finite trace. Its counter estimate is not a rate or complete ranked top-N; verify production algorithm error bounds, sampling and privacy controls independently.

------------------------------------------------------------------------

# Part 39 --- Failure Injection

## 55. Failure 1 --- Extreme Hot Key

Offline workload(hot_percent=99) produces a 99% top-key request share in the 1,000-event trace, not actual Redis QPS. Compare modeled normalized shard concentration, payload bytes and the independently placed copy scenario. Real hot-key load must be approved, rate/byte/time-bounded and isolated, with per-shard/source/client stop criteria; deferred.

------------------------------------------------------------------------

## 56. Failure 2 --- Hot-Key Expiration

Tabletop use Chapter 15's synthetic concurrent cold-miss/coalescing tests. Do not expire/delete a production hot key. Stage a bounded natural-expiration and lease-ownership/recovery test on exclusive disposable data, record actual source admissions, waiter outcomes and strict freshness. Deferred.

------------------------------------------------------------------------

## 57. Failure 3 --- Hot-Key Source Slowdown

Tabletop: a longer regeneration window can increase outstanding misses/queue delay even at constant demand. Apply real driver timeouts/cancellation, fleet source admission, bounded wait and circuit/retry controls from Chapter 15. No actual source latency measurements here.

------------------------------------------------------------------------

## 58. Failure 4 --- Large String

The model changes byte weights only; optional small sample measures logical lengths and allocation if approved. Do not increase real payload arbitrarily: separately approve maximum bytes/operation, aggregate payload, rate and duration, monitor client/proxy/network and per-shard memory, stop early. Large string load deferred.

------------------------------------------------------------------------

## 59. Failure 5 --- Unbounded List

The optional list is bounded to 16 entries and finite TTL; no unbounded append or real oversized list. Review retention/consumer semantics, per-item byte ceilings and trim cost before staging a finite cardinality-growth profile. Durable state must not be discarded just to fit cache. Live deferred.

------------------------------------------------------------------------

## 60. Failure 6 --- Whole-Collection Read

Compare response size arithmetically using bounded synthetic page versus full list (4 × 32 = 128 payload bytes vs 16 × 32 = 512 before overhead); optional exercise only reads first four of its tiny list. Never full-read a large shared collection. Real command latency, offset and result costs deferred.

------------------------------------------------------------------------

## 61. Failure 7 --- Hot + Big

The synthetic hot-plus-big trace counts logical bytes without network or client allocation. In actual staging use measured realistic response bytes, client and link caps, bounded request rate and abort thresholds; do not create multi-Gbit/s traffic merely to match arithmetic. Live deferred.

------------------------------------------------------------------------

## 62. Failure 8 --- Hot-Key Eviction

Use Chapter 17's synthetic eviction model conceptually; a hot eviction can trigger the same source miss risk and can also remove coordination/version state. No real pressure or hot key deletion here. Controlled eviction/recovery test deferred.

------------------------------------------------------------------------

## 63. Failure 9 --- One-Shard Skew

Offline: one hot key places 850 of 1,000 requests on one modeled shard; four independently mapped copies produce 250 each under idealized round-robin and balanced background. Common hash tags map to one slot. Verify real Redis Software placement and read routing, per-shard capacity, CPU/byte skew and consistency before drawing operational conclusions. No real shard load tested.

------------------------------------------------------------------------

## 64. Failure 10 --- Recovery Storm

Tabletop use Chapter 15 breaker/gate and Chapter 16 warm/recovery controls: stop low-priority warming, expire old backlog, bound source attempts and actual in-flight across fleet surge, jitter retries and staged restore while checking version/epoch and hard deadline. No live recovery/failover execution.

------------------------------------------------------------------------

# Part 40 --- Troubleshooting

## 65. One Shard Has High CPU

Check:

``` text
operations/sec by shard
hot keys
command mix
large payloads
large collections
client distribution
```

Do not conclude that the whole database needs scaling before checking
skew.

Verify actual per-shard roles/topology and sampling windows; compare normalized CPU/operations/bytes and max/mean, then commandstats, restricted SLOWLOG and application patterns. A high count is not necessarily the most expensive key; avoid MONITOR or unbounded scans.

------------------------------------------------------------------------

## 66. Network High but CPU Moderate

Check:

``` text
large GET responses
large collection responses
hot + big keys
replication traffic
client response sizes
```

Payload volume can dominate without extreme command CPU.

Separate client-facing payload direction, protocol/TLS/compression, source/warm/refresh writes and replication traffic. Check slow clients/output buffers and application processing; server execution latency alone can hide transfer/timeouts. Cap response bytes/rate.

------------------------------------------------------------------------

## 67. Memory Concentrated

Check:

``` text
big values
large collections
retention
TTL coverage
namespace growth
duplicate cache versions
```

Assess per-shard replica-inclusive capacity, value/element distribution, TTL coverage and growth, modules/encoding and RSS/lazyfree/persistence overhead. Do not jump to unapproved memory or eviction policy changes.

------------------------------------------------------------------------

## 68. Latency Spikes on One Endpoint

Map:

``` text
endpoint
 -> cache key pattern
 -> Redis command
 -> payload size
 -> shard
```

Application tracing is extremely valuable here.

Trace only approved pattern/operation and safe aggregate timings/bytes; never raw key/PHI dumps. Distinguish frontend endpoint queue, proxy, shard execution, source and client deserialization. Correlate topology and request cohorts; do not infer shard from a fixed hash model.

------------------------------------------------------------------------

## 69. Source QPS Spikes When One Key Disappears

This strongly suggests hot-key regeneration amplification.

Apply Chapter 15 stampede controls.

Validate timing and miss/source causal evidence; expiration, eviction, cache error, invalid version or namespace change can look similar. Protect source independently, avoid repeated refills and ambiguous/expired lease use.

------------------------------------------------------------------------

## 70. Big-Key Analysis Finds a Large Key

Do not immediately delete it.

First determine:

``` text
owner
business purpose
traffic
TTL
regeneration cost
downstream impact
safe migration plan
```

Confirm owner, consistency/retention/consumer checkpoints, source regeneration capacity, impact of missing/partial data, scoped deletion approval, rollback/migration and actual per-shard headroom. No guessing ownership from prefix.

------------------------------------------------------------------------

## 71. Hot-Key Mitigation Did Not Help

Check whether the true hotspot is:

``` text
key
key pattern
shared lock
queue
large payload
source query
client-side serialization
```

The apparent Redis hot key may be only one part of the path.

Check if proposed copies accidentally share a hash tag/shard, actual routing/traffic weighting, cache errors and stale/invalid versions, write/invalidation fan-out, source admission and cross-key request amplification. Roll back only to a verified compatible epoch/representation.

------------------------------------------------------------------------

# Part 41 --- Production Runbooks

## 72. Runbook --- Hot Key

``` text
1. Confirm traffic concentration.
2. Identify key/pattern safely.
3. Identify owning application.
4. Identify command mix.
5. Measure payload size.
6. Check owning shard metrics.
7. Check TTL/eviction behavior.
8. Check source regeneration cost.
9. Enable/validate single-flight.
10. Review refresh-ahead/local-cache options.
11. Redesign key distribution only if semantics permit.
12. Validate shard and application recovery.
```

Incident owner approves thresholds and changes, protect source/foreground first, use scoped safe telemetry and actual topology; validate freshness/authorization, version/epoch and response/latency before/after. Never trigger an unbounded miss storm or use unapproved copy routing.

------------------------------------------------------------------------

## 73. Runbook --- Big Key

``` text
1. Identify key safely.
2. Identify Redis data type.
3. Measure logical cardinality/length.
4. Measure memory usage.
5. Identify access pattern.
6. Identify command cost.
7. Identify owner.
8. Check TTL/retention.
9. Avoid unsafe full reads/deletes.
10. Design bounded migration or decomposition if justified.
11. Validate application behavior.
12. Add size guardrails.
```

Sample allocations with finite SAMPLES and byte/cardinality bounds; review source ownership/retention and safe exact retirement, not deletion by pattern. Capture baseline and stop/rollback gates; validate semantics and source budget through migration.

------------------------------------------------------------------------

## 74. Runbook --- Hot + Big Key

``` text
1. Measure requests/sec.
2. Measure value/cardinality.
3. Estimate network throughput.
4. Measure shard CPU/network.
5. Measure client latency/CPU.
6. Protect regeneration.
7. Reduce full-object transfer where possible.
8. Evaluate decomposition/local caching/replication strategy.
9. Roll out gradually.
10. Confirm distribution and latency improve.
```

Separate bytes and operations, compare measured command execution vs network/client cost, enforce hard age and consistency. Test versioned decomposition/copies/manifest and staged routing; monitor extra writes, memory replicas and invalidation fan-out. No guarantee of linear scaling.

------------------------------------------------------------------------

## 75. Runbook --- Shard Skew

``` text
1. Compare per-shard operations.
2. Compare per-shard CPU.
3. Compare per-shard network.
4. Identify dominant keys/patterns.
5. Identify command mix.
6. Determine whether skew is expected.
7. Avoid scaling-only remediation for one-key hotspots.
8. Correct key/application architecture if needed.
9. Load test.
10. Validate post-change distribution.
```

Use actual slot assignment/role, capacity-weighted skew and independent source metrics. Same-slot requirements versus fan-out must be reviewed before rekeying; changing shard count cannot split a logical key. Approved capacity/topology changes only; no live acceptance closed by model.

------------------------------------------------------------------------

## 76. Runbook --- Growing Collection

``` text
1. Identify data type.
2. Measure cardinality.
3. Measure growth rate.
4. Identify producer.
5. Identify retention requirement.
6. Check consumer access pattern.
7. Define safe trim/retention design.
8. Test in non-production.
9. Roll out with monitoring.
10. Confirm bounded growth.
```

Data/consumer owners decide retention, replay, ordering and PENDING/checkpoint requirements before trim. Measure bounded operation cost, per-element bytes and correctness; avoid truncating durable queues or synchronously removing huge ranges. Implement hard value/cardinality guardrails and monitor growth, stop and rollback.

------------------------------------------------------------------------

# Part 42 --- Capacity Review Template

## 77. Fields

``` text
Service:
Redis database:
Key pattern:
Data type:
Average value size:
P95 value size:
Largest expected value:
Requests/sec:
Peak requests/sec:
Top-key share:
Top-10 share:
Owning shard:
Command mix:
Response bytes/sec:
TTL:
Growth rate:
Collection cardinality:
Source regeneration latency:
Source regeneration QPS limit:
Single-flight enabled?:
Refresh-ahead enabled?:
Local cache used?:
Mitigation:
Owner:
```

Add exact engine/mode/placement/hash policy, peak per-shard touches/op/bytes/CPU and capacity, scope/window and heavy-hitter estimate uncertainty, network direction/overhead/client cost, max element and response bytes, replica and namespace overlap, source shared budget/lease/epoch, hard observation deadline/authorization, telemetry retention, numerical stop criteria and owner. Unknown inputs remain unknown.

------------------------------------------------------------------------

# Part 43 --- Key Design Review

## 78. Template

``` text
Business object:
Current key:
Cardinality:
Tenant dimension included?:
Time dimension needed?:
Expected requests/key/sec:
Expected value size:
Maximum value size:
Expected collection growth:
TTL:
Retention:
Cross-key atomicity needed?:
Potential hot-key risk:
Potential big-key risk:
Shard-skew risk:
Proposed guardrail:
Owner:
```

Include canonical tenant/representation identity without sensitive telemetry, expected read/write semantics, source version/epoch and manifest, slot/tag scope vs cross-key atomicity, per-shard placement, fan-out/byte/cost estimates, bounded pagination/retention and source freshness admission; explicit owner-approved migration/rollback/cleanup plan and live evidence.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 79. Hot-Key Engineering

-   [ ] Top key/pattern traffic measured.
-   [ ] Top-N traffic share measured.
-   [ ] Per-shard metrics available.
-   [ ] Known hot keys documented.
-   [ ] Hot-key expiration tested.
-   [ ] Hot-key eviction behavior tested.
-   [ ] Single-flight/source protection validated.
-   [ ] Refresh-ahead reviewed.
-   [ ] Local caching reviewed where appropriate.
-   [ ] Retry amplification controlled.
-   [ ] Recovery storm tested.

- [ ] Request/touch/byte/CPU denominators, window, estimated error and actual per-shard role/placement verified; no raw identity or unbounded telemetry labels.
- [ ] Copy/L1/replica routing, tenant/representation, versions and hard age/lease/failover semantics validated independently of cache hit rate.
- [ ] Actual source fleet limits, timeouts, waiter/rate/retry/refresh controls and recovery stop criteria tested with representative load; offline model alone cannot close these gates.

------------------------------------------------------------------------

## 80. Big-Key Engineering

-   [ ] Value-size distribution measured.
-   [ ] Collection cardinality monitored.
-   [ ] Growth/retention defined.
-   [ ] Large response paths identified.
-   [ ] Full-collection operations reviewed.
-   [ ] Large-delete behavior reviewed.
-   [ ] Memory impact measured.
-   [ ] Network impact measured.
-   [ ] Client deserialization impact reviewed.
-   [ ] Size guardrails documented.
-   [ ] Safe migration/decomposition plan available where needed.

- [ ] Approved per-value/element/response byte and command-work limits; bounded scans/pages with no snapshot assumptions.
- [ ] Per-shard allocated memory, replica/overlap, asynchronous delete/RSS, network/client cost and per-item retention/consumer correctness measured.
- [ ] Safe exact ownership cleanup, uncertain outcome and rollback plan approved; real pressure/large-value/collection tests done in isolation, not inferred from tiny sample.

------------------------------------------------------------------------

# Knowledge Validation

## 81. Questions

You should be able to answer:

1.  What is a hot key?
2.  What is a big key?
3.  Can a small key be hot?
4.  Can a big key be cold?
5.  Why is hot + big especially risky?
6.  What is workload skew?
7.  Why can averages hide shard hotspots?
8.  Why does adding shards not automatically solve one hot key?
9.  How can large values amplify network traffic?
10. Why can clients suffer even when Redis CPU looks normal?
11. What causes accidental hot keys?
12. What causes unbounded big collections?
13. Which commands measure string/list/hash/set/zset/stream logical
    size?
14. What does `MEMORY USAGE` provide?
15. Why avoid `KEYS *`?
16. Why should production diagnostic scans be planned?
17. Why is application telemetry valuable for hot-key detection?
18. Why should raw keys generally not become metric labels?
19. What is top-key share?
20. What is top-N share?
21. How can a hot key cause a stampede?
22. Why does hot-key eviction have the same regeneration risk as
    expiration?
23. Why should known hot keys receive warming priority?
24. When might a local cache help?
25. What complexity does application-level key replication introduce?
26. Why can whole-collection reads be dangerous?
27. Why should a big key not be immediately deleted during an incident?
28. What should a shard-skew runbook verify?
29. How do you control growing collections?
30. What must pass before declaring hot/big-key readiness?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 82. Lab Completion

**Review evidence (offline only):** deterministic skew and payload arithmetic, slot mapping, idealized copy placement, extreme skew and bounded candidate checks passed. 8,713 additional Python offline/mock assertions (including 200 deterministic randomized traces and heavy-hitter bounds/conservation), plus 137 Lua 5.4 mocked Redis API assertions passed. Python and Lua examples are not validated on a real Redis engine, redis-py, TLS/ACL, actual placement or concurrent load. Optional scope wrapper ran only with a mock client; no actual allocation or response latency was measured.

- [ ] Verify deployed Redis Software mode, commands, topology/metrics, TLS and scoped ACL.
- [ ] Perform optional sequential tiny string/list sample and confirmed cleanup on exclusive disposable DB.
- [ ] Run separately approved capped real hot/big/skew/load/expiry/eviction, source and recovery tests with actual shard/network/client telemetry and freshness/consistency checks.
- [ ] Verify representative capacity and key design, source protection and migration/rollback; approve production runbooks. All live gates remain open.

------------------------------------------------------------------------

# 83. Lab Cleanup

Offline traces create no real keys. Remove only local files created in your temporary lab directory if desired. The optional size wrapper tracks unique confirmed NX/list creations, exact UNLINK and EXISTS absence; keys with ambiguous creation replies are not guessed/adopted. In case of uncertain outcome or cleanup, stop, isolate the exclusive disposable database and ask its administrator to reconcile/retire under normal process. Confirm logical absence is not proof of synchronous physical reclamation. Never use a prefix scan as deletion authority, pattern deletes, KEYS *, FLUSHDB or FLUSHALL in shared/production scope.

------------------------------------------------------------------------

# 84. Key Takeaways

1.  Hot keys are traffic problems; big keys are size/cardinality
    problems.
2.  A key can be hot, big, both, or neither.
3.  Hot + big keys can concentrate CPU, memory, network, and client
    cost.
4.  Database averages can hide severe per-shard skew.
5.  One key maps to one owning shard at a time; more shards do not
    automatically split one key's traffic.
6.  Workload popularity is often naturally skewed.
7.  Accidental key-design errors can create artificial hotspots.
8.  Unbounded collections become big keys over time.
9.  Logical cardinality and memory usage are different measurements.
10. Diagnostic scans and big-key tooling must be used deliberately in
    production.
11. Application telemetry is often the best source of hot-key
    visibility.
12. Avoid raw high-cardinality key identities in metrics.
13. Large values amplify network and client-side costs.
14. Full reads of huge collections should be avoided.
15. `UNLINK` can be preferable for large disposable-key deletion where
    supported and appropriate.
16. Splitting a big key introduces additional consistency and
    application complexity.
17. Local caching can reduce Redis traffic for suitable hot, slowly
    changing data.
18. Hot-key expiration and eviction both require source-protection
    controls.
19. Known hot keys should influence warming priority.
20. Production readiness requires key/pattern telemetry, shard
    visibility, size guardrails, source protection, failure testing, and
    runbooks.

21. LFU-based CLI inspection and newer CPU/NET HOTKEYS tracking provide different signals, have version/ACL and privacy constraints, and are not exact application request counts.
22. Equal request counts can conceal byte/CPU skew; hash tags and actual shard placement determine whether logical copies distribute load. Version/authority, retention and source protection remain mandatory.
23. Offline trace, mocked API and small disposable sample evidence cannot establish live throughput, latency, memory or failover readiness.

------------------------------------------------------------------------

# 85. References

Validate exact deployed Redis Software release, engine, database mode, client/CLI version, supported commands and metric scope. Newer generic Redis features are not implied on an older deployed Software engine. Official documentation:

- [Redis CLI diagnostic modes](https://redis.io/docs/latest/develop/tools/cli/)
- [HOTKEYS START (engine 8.6+)](https://redis.io/docs/latest/commands/hotkeys-start/)
- [HOTKEYS GET (engine 8.6+)](https://redis.io/docs/latest/commands/hotkeys-get/)
- [HOTKEYS STOP (engine 8.6+)](https://redis.io/docs/latest/commands/hotkeys-stop/)
- [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [SCAN](https://redis.io/docs/latest/commands/scan/)
- [OBJECT FREQ](https://redis.io/docs/latest/commands/object-freq/)
- [Key eviction and LFU](https://redis.io/docs/latest/develop/reference/eviction/)
- [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/)
- [INFO](https://redis.io/docs/latest/commands/info/)
- [MONITOR](https://redis.io/docs/latest/commands/monitor/)
- [Redis Software observability](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [Redis Software metrics](https://redis.io/docs/latest/operate/rs/references/metrics/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Redis Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [Multi-key operations](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [DEL](https://redis.io/docs/latest/commands/del/)
- [LRANGE](https://redis.io/docs/latest/commands/lrange/)
- [HGETALL](https://redis.io/docs/latest/commands/hgetall/)
- [SSCAN](https://redis.io/docs/latest/commands/sscan/)
- [ZRANGE](https://redis.io/docs/latest/commands/zrange/)
- [XTRIM](https://redis.io/docs/latest/commands/xtrim/)
- [XADD](https://redis.io/docs/latest/commands/xadd/)
- [LTRIM](https://redis.io/docs/latest/commands/ltrim/)
- [STRLEN](https://redis.io/docs/latest/commands/strlen/)
- [LLEN](https://redis.io/docs/latest/commands/llen/)
- [HLEN](https://redis.io/docs/latest/commands/hlen/)
- [SCARD](https://redis.io/docs/latest/commands/scard/)
- [ZCARD](https://redis.io/docs/latest/commands/zcard/)
- [XLEN](https://redis.io/docs/latest/commands/xlen/)
- [Client-side caching](https://redis.io/docs/latest/develop/reference/client-side-caching/)
- [EXPIRE](https://redis.io/docs/latest/commands/expire/)
- [Redis Lua API](https://redis.io/docs/latest/develop/programmability/lua-api/)
- [PEXPIRE](https://redis.io/docs/latest/commands/pexpire/)
- [RPUSH](https://redis.io/docs/latest/commands/rpush/)
- [SET](https://redis.io/docs/latest/commands/set/)
- [PTTL](https://redis.io/docs/latest/commands/pttl/)
- [EXISTS](https://redis.io/docs/latest/commands/exists/)
- [GET](https://redis.io/docs/latest/commands/get/)
- [HGET](https://redis.io/docs/latest/commands/hget/)
- [SMEMBERS](https://redis.io/docs/latest/commands/smembers/)
- [HSCAN](https://redis.io/docs/latest/commands/hscan/)
- [ZSCAN](https://redis.io/docs/latest/commands/zscan/)
- [XRANGE](https://redis.io/docs/latest/commands/xrange/)
- [Redis Software shard placement](https://redis.io/docs/latest/operate/rs/databases/memory-performance/shard-placement-policy/)

Model and mock checks are evidence of the supplied examples only. Actual key placement/traffic, load, memory allocations, diagnostic overhead, distributed consistency and recovery remain deferred.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 19 --- Redis TTL Strategy, Expiration Engineering & Data Freshness](19-redis-ttl-strategy-expiration-engineering-data-freshness.md)**

Chapter 19 will go deeply into:

-   TTL design
-   freshness contracts
-   hard vs. soft expiration
-   TTL jitter
-   synchronized expiration
-   sliding expiration
-   absolute expiration
-   TTL selection by data class
-   expiration observability
-   stale-data risk
-   source load
-   expiration storms
-   refresh-ahead interaction
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
