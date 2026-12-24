# Chapter 17 — Redis Eviction Policies, Memory Pressure & Cache Survival Engineering

[← Previous · 16](16-cache-warming-refresh-ahead-cold-start-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 18 →](18-redis-hot-keys-big-keys-workload-skew-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 2 — Caching & Application Engineering\
**Level:** Intermediate → Production Cache Reliability Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Memory-limit analysis, eviction-policy comparison,
LRU/LFU/TTL behavior, hot/cold survival testing, oversized-value
analysis, memory-pressure failure injection, observability,
troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

A Redis cache is useful only while the right data survives in memory.

When memory approaches the configured limit, Redis must either evict
eligible data or reject memory-growing writes depending on policy and
workload.

By the end, you should be able to:

-   Explain Redis memory pressure and `maxmemory`.
-   Compare `noeviction`, `allkeys-*`, and `volatile-*`.
-   Explain LRU, LFU, random, and TTL-oriented eviction.
-   Distinguish expiration from eviction.
-   Identify cache churn, thrashing, and eviction storms.
-   Analyze oversized values and memory headroom.
-   Correlate evictions with misses and source load.
-   Test memory pressure safely.
-   Troubleshoot write failures and falling hit ratios.
-   Build production runbooks and acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

Memory pressure is not only a Redis problem:

``` text
Redis memory pressure
 -> evictions
 -> cache misses
 -> source traffic
 -> source latency
 -> slower regeneration
 -> more concurrent misses
```

Memory policy must be engineered together with cache semantics, TTL
strategy, source capacity, warming, and stampede protection.

**Scope and prerequisites:** [Chapter 02](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md) for verified TLS, [Chapter 05](05-redis-enterprise-databases-endpoints-configuration.md) for approved administration, [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md) for TTL and the connection helper, [Chapter 15](15-cache-stampede-thundering-herd-source-protection.md) for source protection, and [Chapter 16](16-cache-warming-refresh-ahead-cold-start-engineering.md) for warming. Distinguish self-managed Redis engine memory from Redis Software cluster/database/shard memory limits. The offline model is Python 3.10+ and uses synthetic weights only. Optional live read-only and small disposable-key samples require approved endpoint/role, Redis engine 7+ and redis-py 5.2+ compatible with Chapter 11, verified TLS and supported commands. No shared or production pressure experiments, configuration changes, real source faults, or failover. Active-Active, Flash/Auto Tiering/Flex and newer features have distinct version/topology constraints; do not apply the standard RAM-only model to them.

------------------------------------------------------------------------

# Part 1 --- Memory Boundary

## 3. `maxmemory`

On a self-managed Redis engine, maxmemory is the configured limit used for eviction/admission; maxmemory=0 on a typical 64-bit self-managed engine means no explicit engine maxmemory limit, not zero capacity or unlimited physical RAM. Eviction can run when a command requires memory and large operations can temporarily overshoot; not a hard RSS/container cap. Some buffers (see mem_not_counted_for_evict) are excluded from eviction accounting. With a replication/failover topology the primary handles eviction decisions and resulting deletions propagate, not independent global eviction across all copies.

For Redis Software, use the Cluster Manager UI or approved GET-only management helper from Chapter 05 to verify the database UID, configured memory size and policy, then correlate per-shard limits/usage. The database memory limit covers primary AND replica shards. Each shard independently reaches its own memory limit and can evict while the aggregate appears healthy. Engine INFO or CONFIG GET, if supported and permitted, are diagnostic observations, not substitutes for management configuration; Redis Software exposes only a subset of CONFIG settings and different INFO fields. Do not change CONFIG SET or configuration at the data plane, use arbitrary CONFIG GET *, or grant admin privilege to app accounts.

------------------------------------------------------------------------

## 4. Operational Headroom

Measure working-set footprint and headroom under normal traffic, bursts, namespace overlap, warm/recovery, persistence fork/copy-on-write, replication buffers, allocator/process overhead, large operations, maintenance and failure-domain relocation. Use independent thresholds for per-shard eviction accounting, database quota and cluster/node/container RAM; no single universal target. Example four primaries with equal illustrative 1,000 MiB per-shard limits and 700/990/300/300 MiB usage have mean utilization 57.25% yet one shard at 99%, before considering replicas or node pressure. Use actual shard limits and node placement, not average key count; measured source capacity must tolerate miss scenarios.

------------------------------------------------------------------------

# Part 2 --- Expiration vs. Eviction

## 5. Expiration

Expiration is driven by a key's expiration deadline, including active and passive expiration; physical removal can lag, but an expired key is ineligible for normal reads. PTTL reports remaining milliseconds, -1 persistent, -2 missing. Expiration is not a guarantee of source freshness, which must be measured from authoritative observation (Chapter 11). A successful SET with EX/PX or absolute deadline sets expiration; replacement SET without expiry normally clears existing TTL unless KEEPTTL is used. Commands modifying a value in place may retain TTL. Inspect only approved known synthetic keys, never create training keys in production.

------------------------------------------------------------------------

## 6. Eviction

Eviction is memory-pressure/policy driven.

An eligible cache key can disappear before its TTL expires.

TTL therefore does not guarantee residency until expiration.

Eviction is removal under the configured capacity policy; both expiration and eviction can create misses, but their counters/reasons differ. Neither TTL nor an eviction policy guarantees availability, strict freshness, or durability.

------------------------------------------------------------------------

# Part 3 --- Policy Families

## 7. Common Policies

Baseline policies (Redis engine/version compatibility must be verified):

| Policy | Candidate population | Selection signal |
|---|---|---|
| noeviction | None | Reject eligible memory-growing/allocating commands under pressure |
| allkeys-lru | All eligible keys | Approximate least recently used |
| allkeys-lfu | All eligible keys | Approximate least frequently used |
| allkeys-random | All eligible keys | Random |
| volatile-lru | Expiring eligible keys | Approximate least recently used |
| volatile-lfu | Expiring eligible keys | Approximate least frequently used |
| volatile-random | Expiring eligible keys | Random |
| volatile-ttl | Expiring eligible keys | Sampled preference for shortest remaining TTL |

Newer engine documentation adds allkeys-lrm and volatile-lrm starting with Redis 8.6 (least recently modified, not read recency). Verify the actual Redis Software release/database engine and supported policies; do not assume availability from the latest generic docs. The model includes both LRM variants for conceptual comparison only. Newer Redis Open Source 8.12 documentation also describes BLESS SET NO-EVICT/related commands for per-key protection (which alters candidate eligibility and allows version-specific overshoot tolerance); these are NOT assumed in the baseline or exercised in this tutorial. Confirm product/mode support and approval before any use. Protected keys still are not durable or immune to expiry/explicit deletion/failure. Redis Software documentation describes volatile-lru as the default for most databases and noeviction for Active-Active; check actual configuration instead of relying on defaults.

------------------------------------------------------------------------

# Part 4 --- `noeviction`

## 8. Behavior

noeviction does not evict existing keys to free room for a command. When the engine is over its applicable memory limit, commands flagged as potentially allocating memory (including some logically small or non-growing updates) may return an OOM error. Reads and many non-allocating operations can still work, but behavior depends on command, topology and platform pressure; do not infer success from a value's small size. Expiration, explicit deletion and failure can still remove keys. This is not data durability, a reservation, or a hard process memory cap.

------------------------------------------------------------------------

## 9. Production Consequence

Handle OOM/error responses distinctly from successful writes and from timeouts/unknown replies. Cache population failure after a successful source read is not a source write rollback; return only a still-valid authorized source result if permitted, with the failure recorded. Avoid automatic retry or repeated loads from all callers. For durable/coordination state, fail explicitly and use a separately engineered durable source/queue/fence; noeviction does not make Redis lossless.

------------------------------------------------------------------------

# Part 5 --- `allkeys-*`

## 10. Candidate Population

allkeys policies admit any eligible key in the policy domain regardless of TTL, except version-specific supported protection mechanisms if configured. Scope is the executing shard, not a perfect global ranking. They are appropriate candidates for a fully disposable cache with explicit source protection. Keys that implement locks, durable receipts, version floors, sessions or queues cannot automatically be treated as disposable simply because they live in Redis; isolate different semantics and budget failure.

------------------------------------------------------------------------

# Part 6 --- `volatile-*`

## 11. Candidate Population

volatile policies consider only eligible keys with a key-level expiration; do not equate hash-field expiration with a whole-key TTL. Non-expiring keys are excluded from that policy's candidate set, but can still be lost for other reasons. If no eligible expiring keys remain, volatile policies behave like noeviction for lack of candidates; when candidates are insufficient a write can still fail after evictions. An overwrite that drops TTL changes candidate coverage, so measure by shard.

------------------------------------------------------------------------

## 12. TTL Coverage Risk

Example 80% non-expiring keys and 20% TTL keys under volatile-lru: the latter is only 20% by key count, not necessarily 20% by allocated bytes. Track TTL coverage by count AND sampled bytes, by shard and workload, intended vs accidental persistence, and whether remaining evictable bytes suffice for admitted writes. Never fix coverage by blindly adding TTL to stateful keys: obtain the data owner's retention/consistency decision and repair the application or isolate the workload.

------------------------------------------------------------------------

# Part 7 --- LRU

## 13. Concept

LRU uses approximate last-access recency. The Redis algorithm samples candidates (with a candidate pool in supported versions) rather than maintaining an exact global queue. `maxmemory-samples`, when available for the deployment, affects the approximation/CPU trade-off; do not tune through unsupported data-plane CONFIG. Recent use is not synonymous with high long-term frequency, and reads/diagnostics can affect heat. `OBJECT IDLETIME` is available only for non-LFU policy, subject to product/version; it is not a precise popularity measure. Newer LRM policy distinguishes modification from access (Section 15).

------------------------------------------------------------------------

# Part 8 --- LFU

## 14. Concept

LFU uses a compact probabilistic logarithmic counter (not total access count) plus decay, and samples candidates similarly to LRU. The documented `lfu-log-factor` and `lfu-decay-time` affect the estimate; default/availability can vary; 0 decay time in the generic engine means no decay. `OBJECT FREQ` returns the logarithmic counter only when an LFU policy is active, nil if missing; it is not raw QPS. Decay adapts to workload changes, but a newly hot key or a burst may not dominate instantly. The lab uses exact synthetic hit counts with a sampled ranking; it is not the Redis logarithmic/decaying algorithm.

------------------------------------------------------------------------

## 15. LRU vs. LFU

| Policy signal | Useful when | Caution |
|---|---|---|
| LRU | Recent access predicts future use | Scans or recency bursts can displace frequently used entries |
| LFU | Repeated accesses predict useful long-lived demand | Frequency adaptation/decay and approximation affect survival |
| LRM (Redis 8.6+ when supported) | Modification recency, rather than reads, indicates desired retention | Frequent reads alone do not protect an old modified value |

Test representative trace, sizes, TTL, source regeneration cost and topology. Hot-key survival is probabilistic for approximate policies; none guarantees a critical key's presence. In an LRM trace with read-heavy hot objects inserted earlier and never updated, hot survival can be worse than LRU; validate workload semantics before choosing.

------------------------------------------------------------------------

# Part 9 --- Random and TTL-Oriented Policies

## 16. Random

Random eviction does not intentionally preserve hot data.

It may fit some workloads, but usefulness is not part of candidate
ranking.

Random chooses candidates without using access frequency or recency; volatile random is restricted to expiring keys. Compare with the same trace, value sizes and seed repetitions instead of one sample. It does not enforce equal byte cost or tenant fairness.

------------------------------------------------------------------------

## 17. `volatile-ttl`

volatile-ttl biases eviction toward shorter remaining TTL among eligible expiring keys; Redis's selection is not a global deterministic earliest-deadline heap. A short TTL may reflect a strict freshness contract rather than low business value, so do not prioritize shorter TTL merely for eviction if that would violate semantics. A missing or persistent key is not an expiring candidate.

------------------------------------------------------------------------

# Part 10 --- Policy Selection

## 18. Questions

``` text
Is the database purely cache?
Are all keys disposable?
Do all cache keys have TTL?
Does recency predict reuse?
Does frequency predict reuse?
Can cache writes fail safely?
How expensive is source regeneration?
What happens if a hot key disappears?
```

Also verify Redis Software engine/policy support, mode, replica/copy and per-shard capacity, measured hit benefit/bytes and tenant isolation, critical source-age contracts, fallback/queue budgets and OOM behavior. Choose policy by workload and failure semantics, not a global default.

------------------------------------------------------------------------

# Part 11 --- Mixed Workloads

## 19. Avoid Conflicting Semantics

Isolate disposable cache from queues, Streams data that is not replayable, write-behind buffers, source receipts, leases, authorization/session state, invalidation/version floors and other non-disposable state with appropriate capacity, durability and failure contracts. A volatile policy is not a hard partition, fairness or a durable guarantee for persistent keys. Even if TTL excludes a key, platform OOM, expiry, deletion, state rollback or failover can lose/regress it; Chapter 13 fences and Chapter 15 leases assume that risk must be handled. Newer per-key eviction protection, if supported, similarly does not replace independent isolation or recovery.

------------------------------------------------------------------------

# Part 12 --- Oversized Values

## 20. Why They Matter

Large values can disproportionately affect:

``` text
memory
network transfer
serialization
regeneration cost
latency
eviction pressure
```

A single large insertion may need multiple victims and generate latency/eviction spikes while reducing useful hit ratio. Use payload-size/collection cardinality guardrails and source-cost/benefit allocation before caching. Compression/decomposition must preserve data contracts and account for CPU/network costs; measure bytes rather than counting keys.

------------------------------------------------------------------------

## 21. Inspect a Known Key

For a known approved key only, use MEMORY USAGE with bounded sampling (default 5 nested values; SAMPLES 0 visits all nested values and may be expensive). The reported RAM includes key/value administrative overhead and allocations under the engine's encoding; it is not total database/node overhead or replicated size. Nil means missing, not zero usage. Active-Active may include CRDB overhead. Use representative distribution, not single samples. Optional Section 39 uses two synthetic values in an exclusive disposable database; don't expose real key names, values or tenant identifiers.

------------------------------------------------------------------------

# Part 13 --- Cache Churn

## 22. Definition

``` text
load object
evict object
request object again
reload object
evict another useful object
repeat
```

Symptoms include high evictions, high misses, high cache writes, and
poor hit ratio.

Track repeated regeneration of same authorized logical cohort, cache writes/evictions, useful hit rate and source cost. High evictions without harmful miss/source effects may be expected for a bounded cache; do not declare incident solely on a lifetime counter.

------------------------------------------------------------------------

# Part 14 --- Thrashing

## 23. Working Set Exceeds Capacity

Compare effective capacity in bytes by shard (after realistic overhead and replicas) with the active workload over an observation horizon, including size skew and namespace overlap. Example 300,000 representative entries × 2 KiB ≈ 585.94 MiB primary footprint estimate; one replica per primary ≈ 1,171.88 MiB of two copies before additional overhead/headroom. Consider hot/shard skew, modules, replication and node capacity. Optimize candidate usefulness, avoid low-value population, reduce oversized values, redesign keys/shards or right-size after measured validation; changing policy alone cannot make an oversized working set fit. See Section 48 for the bounded synthetic cycling case.

------------------------------------------------------------------------

# Part 15 --- Eviction Storm

## 24. Feedback Loop

``` text
memory pressure
 -> evictions
 -> misses
 -> source loads
 -> cache writes
 -> more pressure
```

This is an application/source incident as well as a Redis incident.

Model feedback with actual source attempts (foreground, retry, warm, refresh), end-to-end errors/latency and admitted concurrency; stop low-value background load, preserve source reserve and investigate per-shard pressure.

------------------------------------------------------------------------

# Part 16 --- Source Protection

## 25. Hot-Key Eviction

Treat evicted keys as ordinary misses, not a reason to bypass source controls. Coalesce requests as in Chapter 15, enforce independent fleet rate/concurrency and deadlines, bound retries and use stale only under an approved hard-age contract. Leases/fences can themselves be evicted or rolled back, so lost/ambiguous ownership and missing version state must be handled conservatively; no guarantee of one source load under faults. Avoid caching strict-current clinical or authorization decisions without validated authority.

------------------------------------------------------------------------

# Part 17 --- Warming Under Pressure

## 26. Avoid Blind Warming

Chapter 16 warming can worsen a cache already experiencing eviction
pressure.

Monitor:

``` text
memory
evictions/sec
hit ratio
source load
Redis latency
```

Pause warming if it merely creates churn.

Use Chapter 16's bounded candidate batches, observed health and abort/reset conditions; do not generate unconditional writes/TTL extensions merely to suppress eviction. Keep refresh/warm traffic inside total source budget and pause on shard-level risk.

------------------------------------------------------------------------

# Part 18 --- Observability

## 27. `INFO memory`

**Engine diagnostic commands** (only approved, scoped endpoints with supported fields): INFO memory, INFO stats and optionally MEMORY STATS. Useful engine metrics: used_memory (allocator-reported), used_memory_rss (OS resident), used_memory_peak, maxmemory, maxmemory_policy, mem_not_counted_for_evict, allocator_allocated/active/resident, allocator_frag_ratio/bytes and lazyfree_pending_objects. For a positive self-managed engine maxmemory, an illustrative eviction-accounted fraction is (used_memory − mem_not_counted_for_evict) / maxmemory when both fields are coherent. This is not a database-quota percentage, a memory-cap proof or host utilization. maxmemory=0/unknown and absent/inconsistent metrics mean the fraction is unavailable. Redis Software INFO fields/multiplexing differ; prefer database/shard/host monitoring and approved management configuration. Never dump all INFO sections or raw config into shared tickets.

------------------------------------------------------------------------

## 28. `INFO stats`

Counters evicted_keys, expired_keys, keyspace_hits and keyspace_misses are useful engine signals. Establish exact scope and primary/shard identity, version and reset handling. Redis Software Cluster Manager and Prometheus metrics have database/shard/node/role scope and version-specific names; use the documented collector queries, not invented metric names. Do not sum primary and replica processes indiscriminately or mix incompatible aggregation and reset boundaries. Pair with errors (including OOM), write attempts vs confirmed population and request outcomes.

------------------------------------------------------------------------

## 29. Hit Ratio

For a comparable engine interval, hit ratio = Δhits / (Δhits + Δmisses) when denominator > 0. A zero denominator is unavailable, not 100% or 0%. Aggregate sums of comparable counter deltas before calculating ratios; never average percentages without weights. Engine keyspace counters include operations other than application cache lookups, e.g. missing EXISTS; distinct application outcomes include eligible fresh/approved stale/negative hit, miss, invalid/expired, cache error and admission reject. Track source attempts/cost and freshness separately; no raw key/tenant labels. Hit ratio alone may hide rejected work or expensive misses.

------------------------------------------------------------------------

# Part 19 --- Eviction Rate

## 30. Convert Counters to Rates

Compute rates as nonnegative counter delta / actual elapsed seconds for the same scope/identity. Example 300 additional evictions in 60 seconds = 5/sec. If restart/reset/failover, decreasing counters, missing telemetry or changed scope/config invalidates an interval, discard it or use the documented reset-aware time-series method on stable labels; an unnoticed reset can be hidden by later increases. Never take absolute differences or report missing counters as zero. Correlate per-shard eviction rate and source QPS/latency with expiration, retries, load, write errors and hit ratio.

------------------------------------------------------------------------

# Part 20 --- Fragmentation and RSS

## 31. Different Concepts

Process RSS includes allocator resident pages and non-allocator overhead; `mem_fragmentation_ratio` is RSS/used_memory, not pure allocator fragmentation. For allocator context compare active vs allocated and their byte difference, resident vs active, RSS overhead, peak and recent deletes, persistence/COW, container/host memory and swapping. A high ratio on a small dataset is not automatically problematic. UNLINK removes names quickly but reclaim can be asynchronous; inspect pending lazy frees and RSS trends. Do not run MEMORY PURGE, active-defrag toggles, process restarts, host changes, or large deletes as blanket fixes without incident-specific approval.

------------------------------------------------------------------------

# Part 21 --- Platform Memory

## 32. Redis Is Not the Only Boundary

Separate engine eviction limit, Redis Software database quota (replica inclusive), per-shard allocation, physical node/container limits and overall cluster/failure-domain capacity. Redis Software UI used memory includes replicas and flash where enabled; documented exclusions include fragmentation, some replication buffers, Lua and COW overhead; some metrics missing during migration. Check node free RAM, replication buffer, persistence fork, agents, maintenance/relocation and actual OOM events. Platform pressure can cause rejection, migration, replica/process termination and availability risk independent of normal eviction. Active-Active has additional CRDT/backlog overhead: current Redis Software docs describe eviction starting around 80% of a shard limit with heuristics that may defer it until limit, and propagation/reclamation issues under partition; not a universal alarm threshold or guaranteed trigger. Active-Active with Auto Tiering does not support data eviction policies per current docs. Review exact version/mode; the lab models standard single-primary RAM behavior only.

------------------------------------------------------------------------

# Part 22 --- Hands-On Lab

## 33. Safety

Three distinct scopes: (1) the default executable offline pressure simulation, with no real memory pressure, network or Redis; (2) optional read-only engine diagnostic on an explicitly approved, supported stable endpoint and (3) optional small size comparison only on an exclusive disposable database with measured headroom and administrator approval. No live pressure script is supplied. Live pressure/eviction acceptance requires a separate isolated instance or dedicated training cluster with no shared resource exposure, a reviewed bounded workload and abort/cleanup plan. Never reduce a production limit or change eviction policy to reproduce the incident. No real failover, Redis source calls, shared key enumeration or credentials in scripts.

------------------------------------------------------------------------

## 34. Prerequisites

Offline: Python 3.10+ standard library; save `eviction_lab.py` in a temporary local directory. No dependencies or Redis connection. The optional live examples use `ttl_connection.py` from [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md): an approved redis-py 5.2+ version, interactive credential prompt, CA and hostname validation, finite connect/socket timeouts and no retries. Use an explicitly approved read-only diagnostic account and a separate least-privilege disposable write account (only exact approved lab namespace, SET, MEMORY USAGE, PTTL, UNLINK, EXISTS and PING as applicable). Independently verify database UID, endpoint, mode, version and scope; PING alone is not identity. No default localhost/password exposure or disabled TLS. If INFO fields/commands are unsupported, stop the optional example and use version-appropriate authorized management metrics; do not grant broad administrative access. No actual live verification was performed.

------------------------------------------------------------------------

# Part 23 --- Baseline

## 35. Inspect

For Redis Software record exact database identity/mode/engine, configured quota/policy via Cluster Manager or Chapter 05 approved projected GET-only management helper; capture per-shard limit/usage and placement, primary/replica roles, host/node RAM, source headroom, baseline Redis/app/source latency/errors and telemetry window. Do not infer quota or configuration from proxy INFO. On a stable self-managed/single-engine-compatible diagnostic endpoint, optional Section 41 samples compatible INFO server, memory and stats; if the endpoint cannot prove stable single-process metric scope or fields are unavailable, use approved platform monitoring. All diagnostics are read-only; no CONFIG SET or RESETSTAT.

------------------------------------------------------------------------

# Part 24 --- Create Hot and Cold Data

## 36. Create `eviction_lab.py`

The dependency-free model uses bounded virtual bytes and time, no payload allocation, 128-item catalog, seeded random candidate sampling, simplified raw hit counts for LFU (no probabilistic log counter/decay), and modification time for version-gated LRM comparison. A fixed catalog bound is a separate teaching limit. Expiration removes eligible logical entries before modeled writes, and byte preflight rejects attempts with insufficient eligible bytes without partial eviction (real Redis may evict before a failing operation and can overshoot). Writes use synthetic weights rather than encoding/allocation, not actual Redis MEMORY USAGE. TTL uses virtual ticks, not real seconds or source timestamps. No server policy config, protected-key feature, actual replicas/shards, asynchronous reclamation, hardware or source are simulated. Use this to reason about policy families and pressure, not to predict exact engine outcomes.

``` python
"""Offline teaching model of policy trade-offs, not the Redis engine."""
from dataclasses import dataclass
from collections import Counter
import random
import re

POLICIES = (
    "noeviction", "allkeys-lru", "allkeys-lfu", "allkeys-random",
    "volatile-lru", "volatile-lfu", "volatile-random", "volatile-ttl",
    "allkeys-lrm", "volatile-lrm",
)

def require(ok, label):
    if not ok:
        raise RuntimeError(label)

@dataclass
class Item:
    weight: int
    deadline: int | None
    access: int
    modified: int
    hits: int = 0

class Cache:
    """Virtual time; exact integer weights, sampled rank, simplified LFU."""
    def __init__(self, budget, policy, seed=0, samples=5):
        if (type(budget) is not int or not 1 <= budget <= 1_048_576
                or policy not in POLICIES or type(samples) is not int
                or not 1 <= samples <= 128):
            raise ValueError("invalid bounded model parameters")
        self.budget, self.policy, self.samples = budget, policy, samples
        self.rng = random.Random(seed)
        self.time = 0
        self.items = {}
        self.used = 0
        self.stats = Counter()

    @staticmethod
    def key_ok(key):
        if not isinstance(key, str) or not re.fullmatch(r"[a-z0-9_-]{1,32}",key):
            raise ValueError("synthetic key required")

    def advance(self, ticks=1):
        if type(ticks) is not int or not 0 <= ticks <= 1_000_000:
            raise ValueError("invalid virtual time increment")
        self.time += ticks
        self.expire()

    def remove(self, key, reason):
        self.used -= self.items.pop(key).weight
        self.stats[reason] += 1

    def expire(self):
        for key in list(self.items):
            deadline = self.items[key].deadline
            if deadline is not None and deadline <= self.time:
                self.remove(key, "expired")

    def get(self, key):
        self.key_ok(key)
        self.advance()
        if key not in self.items:
            self.stats["misses"] += 1
            return False
        item = self.items[key]
        item.access = self.time
        item.hits += 1
        self.stats["hits"] += 1
        return True

    def contains(self, key):
        # Observational probe for the synthetic model; no access update.
        self.key_ok(key)
        self.expire()
        return key in self.items

    def eligible(self, key, protected_key):
        return (key != protected_key and self.policy != "noeviction"
                and (not self.policy.startswith("volatile-")
                     or self.items[key].deadline is not None))

    def choose(self, candidates):
        if self.policy.endswith("-random"):
            return self.rng.choice(candidates)
        sample = self.rng.sample(candidates, min(self.samples,len(candidates)))
        if self.policy.endswith("-lru"):
            score = lambda k: (self.items[k].access,k)
        elif self.policy.endswith("-lrm"):
            score = lambda k: (self.items[k].modified,k)
        elif self.policy.endswith("-lfu"):
            score = lambda k: (self.items[k].hits,self.items[k].access,k)
        elif self.policy == "volatile-ttl":
            score = lambda k: (self.items[k].deadline,k)
        else:
            raise RuntimeError("no eligible eviction policy")
        return min(sample,key=score)

    def put(self, key, weight, ttl=None):
        """Replace entry, or admit new weight; return explicit modeled result."""
        self.key_ok(key)
        if (type(weight) is not int or not 1 <= weight <= 1_048_576
                or (ttl is not None and
                    (type(ttl) is not int or not 1 <= ttl <= 1_000_000))):
            raise ValueError("invalid weight/TTL")
        self.advance()
        old = self.items.get(key)
        need = max(0,self.used-(old.weight if old else 0)+weight-self.budget)
        self.stats["write_attempts"] += 1
        if weight > self.budget or (old is None and len(self.items) >= 128):
            self.stats["rejected"] += 1
            return "rejected"
        candidates = [k for k in self.items if self.eligible(k,key)]
        # Deliberate teaching simplification: preflight available bytes to
        # avoid partial eviction on rejected writes. Real Redis can evict
        # keys even when a subsequent allocation/write fails.
        if need > sum(self.items[k].weight for k in candidates):
            self.stats["rejected"] += 1
            return "rejected"
        while need > 0:
            victim = self.choose(candidates)
            candidates.remove(victim)
            need -= self.items[victim].weight
            self.remove(victim,"evicted")
        if old is not None:
            self.used -= old.weight
        deadline = None if ttl is None else self.time+ttl
        self.items[key] = Item(weight,deadline,self.time,self.time,
                               old.hits if old else 0)
        self.used += weight
        self.stats["published"] += 1
        require(0 <= self.used <= self.budget,"weight accounting")
        return "published"

    def invariant(self):
        return (0 <= self.used <= self.budget
                and self.used == sum(x.weight for x in self.items.values())
                and len(self.items) <= 128)

def trial(policy,seed):
    # 10 hot + 30 cold + 20 new keys, equal byte weights.
    # No expiration within trial. Identical trace, seeded victim selection.
    cache = Cache(40*1024,policy,seed)
    hot = [f"hot{i}" for i in range(10)]
    cold = [f"cold{i}" for i in range(30)]
    for k in hot+cold:
        require(cache.put(k,1024,10000)=="published","initial fill")
    for _ in range(5):
        for k in hot:
            require(cache.get(k),"warm hot")
    for i in range(20):
        cache.put(f"new{i}",1024,10000)
    hot_survive = sum(cache.contains(k) for k in hot)
    cold_survive = sum(cache.contains(k) for k in cold)
    return hot_survive,cold_survive,cache.stats["evicted"],cache.stats["rejected"]

def churn(budget):
    # Repeated cycle, deliberately exact ranking by sampling whole population.
    c = Cache(budget,"allkeys-lru",samples=128)
    source = 0
    for _ in range(3):
        for i in range(12):
            key = f"k{i}"
            if not c.get(key):
                source += 1  # synthetic source attempt, no real source
                c.put(key,1024,10000)
    return source,c.stats["evicted"],c.stats["hits"]

def demo():
    print("Policy                 hot/10  cold/30  evict  reject")
    # Repeat to show expected population trends, not per-key guarantees.
    for policy in POLICIES:
        trials = [trial(policy,seed) for seed in range(20)]
        means = [sum(row[i] for row in trials)/len(trials) for i in range(4)]
        print(f"{policy:22} {means[0]:6.2f} {means[1]:8.2f} {means[2]:6.1f} {means[3]:7.1f}")
    c = Cache(2048,"volatile-lru",samples=128)
    require(c.put("persistent",1024)=="published","persistent fill")
    require(c.put("ttl",1024,100)=="published","TTL fill")
    require(c.put("new",1024)=="published","evict only TTL candidate")
    require(c.contains("persistent") and not c.contains("ttl"),"candidate scope")
    require(c.put("blocked",1024,100)=="rejected","candidate exhaustion")
    require(c.invariant(),"volatile invariant")
    c = Cache(1024,"noeviction")
    require(c.put("ttl",1024,2)=="published","expiring fill")
    require(c.put("other",1024,20)=="rejected","full cache")
    c.advance(1)
    require(c.stats["expired"]==1 and c.stats["evicted"]==0,"expiration distinct")
    require(c.put("other",1024,20)=="published","expired space available")
    tight,roomy = churn(8*1024),churn(12*1024)
    require(tight==(36,28,0) and roomy==(12,0,24),"working set model")
    print("Volatile exhaustion, expiration and noeviction checks passed")
    print(f"12-key cycle: tight source/evict/hit={tight}; fitting={roomy}")

if __name__ == "__main__":
    demo()
```

------------------------------------------------------------------------

## 37. Run

Run the offline simulation:

``` bash
python eviction_lab.py
```

It prints population survival averaged over 20 seeded trials per policy (10 hot, 30 cold, 20 new), modeled evictions and rejected writes. Representative verified results from the supplied run:

| Modeled policy | Hot survivors / 10 | Cold survivors / 30 | Evicted | Rejected |
|---|---:|---:|---:|---:|
| noeviction | 10.00 | 30.00 | 0 | 20 |
| allkeys-lru | 9.05 | 11.05 | 20 | 0 |
| allkeys-lfu | 10.00 | 11.05 | 20 | 0 |
| allkeys-random | 6.05 | 17.70 | 20 | 0 |
| volatile-ttl | 1.30 | 18.80 | 20 | 0 |
| allkeys-lrm | 1.30 | 18.80 | 20 | 0 |

All seed entries have TTL during this comparison, so allkeys and corresponding volatile results coincide in the model. Earlier-inserted hot objects are read repeatedly but not modified; shorter remaining TTL and old modification time are poor proxies for hotness in this trace. These are **synthetic model means**, not engine statistics or a recommended policy ranking. Python random implementation/version may affect exact results; do not treat equality to the rounded table as a real engine acceptance criterion. The model separately asserts volatile exhaustion, expiration/noeviction and the cycling workload: 36 source attempts, 28 evictions, 0 hits with capacity for 8 versus 12 attempts, 0 evictions, 24 hits with capacity for 12 equal-size objects.

------------------------------------------------------------------------

# Part 25 --- Inspect Namespace

## 38. Use `SCAN`

Offline inspection uses Cache.contains, an explicit non-touching synthetic helper, not a Redis command. Real Redis SCAN is not a consistent snapshot, COUNT is a hint, duplicates may occur, and multi-shard/proxy scope must be verified; never infer missing keys or exact cardinality from a partial scan. For any approved read-only production audit use the bounded aggregate-only Chapter 11 approach, not unscoped SCAN/KEYS or raw identifier logging. The optional live demo uses known exact run-owned keys only and does not scan.

------------------------------------------------------------------------

# Part 26 --- Oversized Value Lab

## 39. Create Large Samples

For the optional size-only experiment, use the separate Section 41 script `--size-demo` mode. It attempts at most two NX EX creations in a fresh run namespace: 1 KiB and 16 KiB payload (17 KiB total payload, not total physical overhead), measures their MEMORY USAGE with SAMPLES 5 and PTTL, and only cleans up confirmed keys. No pressure or policy changes. Compare measured allocations, not a predefined 16× memory ratio; encoding and overhead can differ. Requires exclusive disposable DB, approved headroom and write scope. The reviewer executed only a mock client; actual memory measurements pending.

------------------------------------------------------------------------

# Part 27 --- Pressure-Test Instance

## 40. Dedicated Configuration

No live pressure configuration is included. A later acceptance exercise requires a separate approved disposable training environment with explicit isolation and independently verified physical headroom; administrator creates the dedicated database/engine using supported product controls and preselects one policy/limit. Record exact quota, per-shard limits, replica overhead, memory baseline, total permitted payload/bytes/operations/duration, maximum value size, worker count, rate, timeout, stage-specific stop/abort thresholds and cleanup procedure. Verify no customers, real source, shared state or concurrent writers. Start with low traffic, one bounded page of unique synthetic entries; never size the pressure workload from a guessed small limit such as 64 MiB. Stop on unexpected OOM/eviction scope, errors, host risk, unconfirmed writes or missing telemetry. Re-provision fresh isolated cohort for each policy; no in-place changes to production or shared DB. If the approved finite budget cannot reach the boundary, report inconclusive; do not keep increasing it.

------------------------------------------------------------------------

# Part 28 --- Pressure Generator

## 41. Optional `live_memory_lab.py` — Read-only inspection and tiny size sample

Save the following optional script alongside the Chapter 11 `ttl_connection.py` helper. The default invocation requires an explicit mode. The read-only mode makes two bounded samples of server, memory and stats with a one-second pause. It refuses missing/invalid required fields, unknown policy, unstable run identity, counter decrease or changed limits; missing optional fields/zero denominators remain null. It uses stable engine scope, not arbitrary Redis Software proxy aggregation. A run_id check cannot itself prove that a proxy's fields came from the same engine; verify topology and metric provenance first. Counters may reset and then exceed prior values, so checks are not exhaustive. INFO fields vary with version/mode. Do not use this script to set alerts from a one-second sample; use version-aware platform telemetry on labeled stable series. No raw identity or configuration payload is logged.

The separate size-demo mode requires a different disposable-purpose confirmation and independently approved spare capacity; it makes at most 2 writes with NX and 120-second TTL, checks positive allocations/remaining TTL, and cleans confirmed exact keys only. It is not a pressure generator. Unknown write/cleanup outcomes require isolation and administrator reconciliation; no retry, delete-by-pattern, or global flush.

``` python
"""Optional read-only INFO sample or tiny exclusive-disposable size demo."""
import math
import re
import sys
import time
import uuid

from ttl_connection import connect_approved

MEMORY = ("used_memory","used_memory_rss","used_memory_peak","maxmemory")
OPTIONAL = ("mem_not_counted_for_evict","allocator_allocated",
            "allocator_active","allocator_resident","lazyfree_pending_objects")
COUNTERS = ("evicted_keys","expired_keys","keyspace_hits","keyspace_misses")
POLICIES = ("noeviction","allkeys-lru","allkeys-lfu","allkeys-random",
            "volatile-lru","volatile-lfu","volatile-random","volatile-ttl",
            "allkeys-lrm","volatile-lrm")

def integer(value, label):
    if type(value) is not int or value < 0:
        raise RuntimeError("missing or invalid numeric field: "+label)
    return value

def identity(server):
    value = server.get("run_id")
    if (not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{40}",value)):
        raise RuntimeError("unsupported or missing INFO server identity")
    return value,integer(server.get("uptime_in_seconds"),"uptime_in_seconds")

def project(client, clock=time.monotonic):
    start = clock()
    first = identity(client.info("server"))
    mem,stats = client.info("memory"),client.info("stats")
    second = identity(client.info("server"))
    end = clock()
    if first[0] != second[0] or second[1] < first[1] or not 0 <= end-start <= 3:
        raise RuntimeError("identity changed or sample exceeded 3-second window")
    values = {k:integer(mem.get(k),k) for k in MEMORY}
    for k in OPTIONAL:
        values[k] = integer(mem[k],k) if k in mem else None
    policy = mem.get("maxmemory_policy")
    if policy not in POLICIES:
        raise RuntimeError("missing or unrecognized policy")
    values["maxmemory_policy"] = policy
    counts = {k:integer(stats.get(k),k) for k in COUNTERS}
    return second,end,values,counts

def compare(before,after):
    ident0,t0,mem0,c0 = before
    ident1,t1,mem1,c1 = after
    dt = t1-t0
    if (ident0[0] != ident1[0] or ident1[1] < ident0[1]
            or not math.isfinite(dt) or not 0 < dt <= 30):
        raise RuntimeError("identity/time discontinuity; discard interval")
    if any(mem0[k] != mem1[k] for k in ("maxmemory","maxmemory_policy")):
        raise RuntimeError("memory configuration changed; discard interval")
    if any(c1[k] < c0[k] for k in COUNTERS):
        raise RuntimeError("counter decreased; discard interval")
    delta = {k:c1[k]-c0[k] for k in COUNTERS}
    total = delta["keyspace_hits"]+delta["keyspace_misses"]
    result = {"interval_seconds":dt,
              "hit_ratio":delta["keyspace_hits"]/total if total else None,
              "rates_per_second":{k:delta[k]/dt for k in COUNTERS},
              "memory_bytes_and_policy":mem1}
    # Illustrative standalone engine eviction accounting, not Enterprise
    # database quota or physical memory. Do not infer from missing fields.
    excluded = mem1["mem_not_counted_for_evict"]
    limit = mem1["maxmemory"]
    result["engine_eviction_accounted_fraction"] = (
        (mem1["used_memory"]-excluded)/limit
        if limit>0 and excluded is not None and excluded <= mem1["used_memory"]
        else None)
    return result

def read_only(client):
    before = project(client)
    time.sleep(1)
    after = project(client)
    import json
    print(json.dumps(compare(before,after),indent=2,allow_nan=False))
    # A zero denominator or unavailable field remains null, not zero.

def size_demo(client):
    # No pressure generation: 2 SET attempts, <=17 KiB payload in total.
    # Exclusive disposable DB and approved headroom are prerequisites.
    run_id = uuid.uuid4().hex
    base = "tutorial:chapter17:"+run_id+":"
    created = []
    uncertain = False
    try:
        for label,n in (("small",1024),("large",16384)):
            key = base+label
            uncertain = True
            reply = client.set(key,b"x"*n,nx=True,ex=120)
            if reply is None or reply is False:
                uncertain = False
                raise RuntimeError("unexpected key collision; stop")
            if reply is not True:
                raise RuntimeError("unexpected creation reply; stop")
            created.append(key)
            uncertain = False
            size = integer(client.memory_usage(key,samples=5),"MEMORY USAGE")
            ttl = client.pttl(key)
            if size <= 0 or type(ttl) is not int or not 0 < ttl <= 120_000:
                raise RuntimeError("sample missing, invalid TTL or size; stop")
            print(label,"payload_bytes",n,"sample_memory_bytes",size)
    finally:
        failed = uncertain
        for key in created:
            try:
                if client.unlink(key) not in (0,1) or client.exists(key) != 0:
                    failed = True
            except Exception:
                failed = True
        if failed:
            raise RuntimeError("creation/cleanup uncertain; isolate disposable database")

if __name__ == "__main__":
    if sys.argv[1:] == ["--size-demo"]:
        purpose,action = "DISPOSABLE SIZE LAB",size_demo
    elif sys.argv[1:] == ["--read-only"]:
        purpose,action = "READ ONLY MEMORY LAB",read_only
    else:
        raise SystemExit("use --read-only or --size-demo (separate approval)")
    client = connect_approved(purpose)
    try:
        action(client)
    finally:
        client.close()
```

Run only in the approved environment:

``` bash
python live_memory_lab.py --read-only
```

Separately, only for the exclusive disposable database:

``` bash
python live_memory_lab.py --size-demo
```

The reviewer used mock INFO replies and a mock key/value client, not redis-py or real Redis. The sample script neither changes policy nor deliberately approaches limits; the pressure proof is offline and live pressure acceptance remains deferred.

------------------------------------------------------------------------

# Part 29 --- `noeviction` Experiment

## 42. Expected Behavior

Offline: noeviction seeded with 40 entries and 20 additional equal-size writes retains the initial 40 and rejects all 20 in the simplified model. The separate TTL case shows a rejected write followed by successful admission after expiration; expiry count increases but eviction count doesn't. This is a modeled OOM-like refusal, not actual Redis error behavior. Approved live staging must capture exact response type (OOM vs timeout, ACL/network, other), policy, scope, latency, rejected/unknown writes and source fallback; stop at planned rejection threshold. No live pressure performed.

------------------------------------------------------------------------

# Part 30 --- Eviction Experiment

## 43. Expected Behavior

Offline: all eviction-policy trials accept the 20 new equal-size modeled entries by displacing 20; population survival varies by policy. For actual staged acceptance verify confirmed write, eviction counter delta, exact eligible cohort survival, source-cost/latency and per-shard memory. A successful write may have evicted other keys; a rejected write may still have evicted some. Never treat a flat memory curve or successful command as proof of good cache utility. Live deferred.

------------------------------------------------------------------------

# Part 31 --- Hot/Cold Survival

## 44. Experiment

The model fills 10 hot and 30 cold entries, reads hot entries five times, then inserts 20 more. Across 20 seeds compare distinct surviving hot/cold proportions (use denominator 10 or 30, not total keys). Cache.contains in the model does not modify heat; actual diagnostic GET/readback can influence ranking and must use consistent controlled measurement. Source-weighted hit ratio under an identical later access trace is different from residency. Live staged comparison is deferred.

------------------------------------------------------------------------

# Part 32 --- LFU Experiment

## 45. Frequency Difference

The simplified LFU score is raw modeled hit count with recency tie-break; it does not implement Redis 8-bit probabilistic frequency counter, decay or eviction pool. In a separately approved live experiment use repeated controlled population accesses, repeat multiple cohorts and measure subsequent demand and OBJECT FREQ if supported under LFU, not exact QPS. Compare time-shifting hot populations to test decay. The script does not change policy; only administrator-provisioned separate environments. Live deferred.

------------------------------------------------------------------------

# Part 33 --- Volatile Policy Experiment

## 46. TTL Coverage

In the offline volatile-lru case, a 2 KiB model contains one persistent and one expiring 1 KiB object. A new persistent entry evicts the TTL object; another insertion is rejected because no TTL candidates remain. Tests exercise every modeled volatile variant. Real candidate selection can evict entries and still refuse a write; measure count and estimated bytes per shard, not just percentage TTL. Do not convert production keys to persistent/expiring for testing. Live deferred.

------------------------------------------------------------------------

# Part 34 --- Failure Injection

## 47. Failure 1 --- Memory Boundary

Offline fill model and noeviction/volatile/allkeys outcomes exercised with fixed byte budget. For live acceptance follow the separately approved staged procedure in Section 40; no actual boundary test has been performed.

------------------------------------------------------------------------

## 48. Failure 2 --- Eviction Storm

The synthetic 12-object cyclic trace uses exact LRU ranking in the model by sampling the entire small candidate population. Three cycles: with capacity for 8, every read misses (36 simulated source attempts and 28 evictions); with capacity for 12, first cycle misses and later cycles hit (12 attempts, zero evictions, 24 hits). This counts source attempts, not QPS, with one synthetic call per miss and no retries/coalescing. It illustrates potential thrash and is not a recommended production workload or real engine eviction prediction. Live trace deferred.

------------------------------------------------------------------------

## 49. Failure 3 --- Oversized Values

Observe a modeled large weight displacing multiple smaller entries; tests also reject a single weight larger than the budget. The tiny size-only optional example compares actual allocated bytes for 1/16 KiB sample payloads if executed; no deliberate large production writes or actual pressure. For live staging independently approve max object size and finite write/byte/rate caps, stop on latency or memory threshold. Deferred.

------------------------------------------------------------------------

## 50. Failure 4 --- Hot-Key Eviction

A hot key can be evicted even with LRU/LFU. Use Chapter 15 offline same-key single-flight and independent source gate to reason about regeneration, and verify version/lease loss/ambiguity in a separate staging test. A lease reduces duplicate work but eviction/failover can allow duplicates; do not claim guaranteed prevention. Concurrent eviction/load test deferred.

------------------------------------------------------------------------

## 51. Failure 5 --- Warming During Pressure

Tabletop: compare effective capacity and warm candidate utility; pause Chapter 16 warm/refill background work when it creates churn or source pressure, protect foreground budget and admit only high-value candidates after safe headroom. The cycling model demonstrates poor fit, not actual concurrent warmer behavior. Live deferred.

------------------------------------------------------------------------

## 52. Failure 6 --- Volatile Policy With Poor TTL Coverage

The model's persistent/TTL case demonstrates exhausted candidate population. In a separate isolated staging profile vary only synthetic TTL coverage, compare count AND bytes and capture eviction/rejection. No production TTL churn or mutation. Live deferred.

------------------------------------------------------------------------

## 53. Failure 7 --- Slow Source During Eviction

Tabletop: if source service time rises while admission stays constant, mean in-flight increases (Little's Law for stable comparable workload), and slower fills can increase repeated misses. Protect both rate and actual in-flight, enforce real driver timeouts/cancellation and finite wait budgets. Chapter 15 contains a synthetic source slowdown model; no live source slowdown tested here.

------------------------------------------------------------------------

## 54. Failure 8 --- Retry Amplification

Tabletop: three retries after each of 1,000 failed initial attempts can create 4,000 total attempts; multiple retry tiers multiply. Chapter 15's policy bounds each attempt and total deadline with jitter, gate and explicit ambiguous mutation reconciliation. The eviction model intentionally does not retry; real retry-capable client behavior deferred.

------------------------------------------------------------------------

## 55. Failure 9 --- Headroom Exhaustion

Use Section 4 headroom and per-shard example. Offline bounded weight tests vary requested sizes and reject impossible allocations. Live burst exercise requires pre-agreed physical and logical thresholds, isolation and stage-specific kill switch; never deliberately exhaust platform RAM. Deferred.

------------------------------------------------------------------------

## 56. Failure 10 --- Recovery

Offline cycling comparison shows improvement with a sufficient fitting budget; not an actual recovery-ramp experiment. After a real incident preserve independent source admission, shed expired backlog, restore validated capacity/epoch and gradually warm approved critical objects, verify source and app headroom before scaling. Live recovery deferred.

------------------------------------------------------------------------

# Part 35 --- Troubleshooting

## 57. Evictions Suddenly Increased

Check:

``` text
memory utilization
configured limit
policy
key count
value sizes
traffic growth
deployment changes
TTL changes
warming jobs
```

Compare per-shard quotas/occupancy and primary metrics, recent maintenance/redistribution/replication and node pressure, TTL coverage/byte distribution, source and app outcomes. Avoid unscoped scans or abrupt policy changes.

------------------------------------------------------------------------

## 58. Hit Ratio Falling

Correlate:

``` text
evictions
expirations
misses
working-set growth
namespace changes
policy
hot-key survival
```

Check semantic misses (expired observation, source version/epoch), unauthorized/stale outcomes, admission rejects, cache connectivity and request mix; compare weighted cohorts rather than averaging ratios. No guarantee of hot-key retention under any policy.

------------------------------------------------------------------------

## 59. Cache Writes Failing

Check:

``` text
exact Redis/client error
policy
memory limit
used memory
value size
platform memory
Redis health
```

Distinguish recognized OOM from key collision, ACL, timeout/ambiguous replies, application validation or platform health. Stop repeated writes, preserve source budget and reconcile unknown outcomes. Do not blindly retry or disable eviction/noeviction policy.

------------------------------------------------------------------------

## 60. Evictions High but Memory Flat

This can be expected:

``` text
new data enters
old data leaves
memory remains near boundary
```

The important question is whether the retained cache remains useful.

Also investigate churn across shard/tenant, write amplification and source cost; flat total memory can mask a shard at its limit and host RAM pressure. Evaluate whether writes evicted high-value state.

------------------------------------------------------------------------

## 61. Source Load High

Check:

``` text
evictions/sec
misses/sec
single-flight
retry policy
source concurrency
warming
hot-key churn
```

Apply independent source protection immediately; cap attempts including retries and warm/refresh, enforce driver deadlines, shed noncritical work and ensure no mandatory state/fence lost under pressure.

------------------------------------------------------------------------

## 62. RSS Appears High

Investigate logical memory, RSS, allocator metrics, recent peak,
delete/eviction history, persistence activity where applicable, and
container/host memory.

Do not equate RSS with dataset size.

Correlate bytes and trends, allocator active/allocated/resident, COW, swapping, node/container/cgroup limits and lazyfree backlog. Escalate platform OOM separately from normal eviction; never assume RSS decreases immediately after UNLINK.

------------------------------------------------------------------------

# Part 36 --- Production Runbooks

## 63. Runbook --- High Eviction Rate

``` text
1. Confirm evictions/sec.
2. Confirm memory and configured limit.
3. Confirm active policy.
4. Measure hit/miss ratio.
5. Measure source QPS/latency.
6. Identify recent workload/config changes.
7. Inspect value-size distribution safely.
8. Check warming/bulk population.
9. Protect source from miss amplification.
10. Reduce low-value cache population if needed.
11. Evaluate capacity/policy/TTL changes.
12. Validate hit ratio after remediation.
```

Record owner/ticket, approved quotas and measured per-shard/source thresholds, stop condition and rollback. Pause warm/refresh and protect source before remedial bulk work. Any capacity, policy, topology or TTL change needs isolated evidence, explicit approval and scoped rollout; no forced flush or broad deletion. Validate mandatory freshness/version state and per-shard/source/app health, not just lower eviction counter.

------------------------------------------------------------------------

## 64. Runbook --- Cache Write Rejection

``` text
1. Capture exact error.
2. Check memory configuration.
3. Check policy.
4. Check current memory.
5. Check oversized writes.
6. Confirm application fallback.
7. Prevent retry storm.
8. Reduce nonessential cache writes.
9. Restore safe headroom.
10. Validate population succeeds.
```

Reject or shed unsafe cache population, do not auto-retry OOM or treat ambiguous timeout as known failed. Validate app outcome and source eligibility; never make an unapproved policy change to turn hard errors into loss of durable/coordination state. Monitor host OOM risk separately.

------------------------------------------------------------------------

## 65. Runbook --- Eviction Storm

``` text
1. Measure evictions/sec.
2. Measure misses/sec.
3. Measure source QPS.
4. Measure source latency/errors.
5. Stop unnecessary warming.
6. Bound source fallback.
7. Identify working-set/capacity mismatch.
8. Identify oversized/low-value objects.
9. Review policy.
10. Restore stable capacity.
11. Warm critical data gradually.
12. Confirm recovery.
```

Stop nonessential background admission, protect actual source in-flight even on Redis failure, investigate shard skew and eviction of locks/fences. Missing/rolled-back epoch/floor must be reconciled with authority before serving strict data. Gradual restart within measured source headroom.

------------------------------------------------------------------------

## 66. Runbook --- Memory Pressure After Deployment

``` text
1. Identify deployment time.
2. Compare key count.
3. Compare value sizes.
4. Check namespace duplication.
5. Check TTL changes.
6. Check population rate.
7. Check eviction rate.
8. Pause unnecessary warming.
9. Roll back unsafe cache behavior if required.
10. Validate memory/source recovery.
```

Check temporary blue/green overlap (including replica copies), changed value-size/TTL and hot shard, traffic/rollback compatibility and source invalidation continuity. Route back only to validated data/epoch; do not delete an old namespace blindly.

------------------------------------------------------------------------

## 67. Runbook --- Oversized Values

``` text
1. Identify suspected key pattern.
2. Sample memory safely.
3. Identify application owner.
4. Review serialization/compression.
5. Determine whether full object must be cached.
6. Evaluate decomposition only when semantics permit.
7. Repair through approved application-safe process.
8. Monitor memory and latency.
9. Add value-size guardrails.
```

Use bounded representative sampling and metrics (no unbounded full-size scans), measure encoding/compression CPU/latency trade-offs and source-cost/benefit. Enforce app-side byte/cardinality guards; require data/owner approval for semantics-changing decomposition or TTL. Retire only exact approved state, not pattern deletes.

------------------------------------------------------------------------

# Part 37 --- Capacity Review Template

## 68. Fields

``` text
Service:
Redis database:
Purpose:
Configured memory:
Policy:
Used memory:
Peak memory:
Operational headroom:
Key count:
Average value size:
P95 value size:
Largest expected value:
TTL coverage:
Working-set estimate:
Warm hit ratio:
Peak QPS:
Normal source QPS:
Source sustainable QPS:
Normal evictions/sec:
Eviction alert:
Normal misses/sec:
Hit-ratio target:
Growth rate:
Warming behavior:
Stampede protection:
Owner:
```

Add: engine/Redis Software version/mode, database UID, primary/replica count, per-shard limits/observations, node/cluster/free RAM and failure-domain headroom, memory-accounting field definitions/exclusions, byte-weighted TTL coverage, p50/p95/p99/max footprint, source allocation including warm/refresh/retries/surge, scope and reset-aware telemetry, OOM and ambiguous-result policy, numerical stop/rollback gates and owners. Mark unknown measurements unknown; no universal thresholds.

------------------------------------------------------------------------

# Part 38 --- Policy Decision Template

## 69. Decision Record

``` text
Database:
Pure cache?:
All keys disposable?:
All keys have TTL?:
Recency predicts reuse?:
Frequency predicts reuse?:
Write rejection acceptable?:
Hot-key regeneration cost:
Source fallback capacity:
Selected policy:
Reason:
Alternatives rejected:
Test performed:
Rollback plan:
Owner:
```

Include supported policy/feature version, all eligible key types and protections, why any non-disposable state is isolated, TTL/source-age/version/epoch behavior, per-shard skew, source budget/error handling, representative trace and cohort denominator, acceptance evidence/unknowns, preapproved change/rollback owner and expected effect of candidate/capacity changes on existing keys. Do not choose policy by synthetic score alone.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 70. Memory Engineering

-   [ ] Memory limit documented.
-   [ ] Eviction policy documented.
-   [ ] Policy rationale documented.
-   [ ] TTL coverage measured.
-   [ ] Working-set size estimated.
-   [ ] Memory headroom defined.
-   [ ] Value-size distribution measured.
-   [ ] Oversized-value guardrails reviewed.
-   [ ] Evictions/sec monitored.
-   [ ] Expirations/sec monitored.
-   [ ] Hit/miss ratio monitored.
-   [ ] Source QPS correlated with misses.
-   [ ] Source protection exists.
-   [ ] Warming under pressure tested.
-   [ ] Cold-cache recovery tested.
-   [ ] Write-rejection behavior tested where relevant.
-   [ ] Platform memory boundary understood.
-   [ ] Recovery runbook validated.

- [ ] Replica-inclusive database quota, per-shard memory/eviction and physical node headroom verified, including failover, COW, allocator and migration metrics.
- [ ] TTL coverage by count and estimated bytes, scoped authorization/version-fence loss and exact error/unknown-result handling verified.
- [ ] Source fleet attempts/rate/burst/inflight/timeout and warming abort independent of Redis verified; hard freshness gates retained.
- [ ] Actual pressure/restore and rollback approved and demonstrated in isolation; offline evidence does not close live gates.

------------------------------------------------------------------------

## 71. Policy Validation

-   [ ] Policy tested in isolation.
-   [ ] Hot/cold workload represented.
-   [ ] Value-size distribution represented.
-   [ ] TTL/non-TTL populations represented.
-   [ ] Memory pressure tested.
-   [ ] Hit-ratio effect measured.
-   [ ] Source-load effect measured.
-   [ ] Application error handling validated.
-   [ ] Rollback procedure documented.

- [ ] Compare policy on identical representative workload and time horizon with multiple repetitions; record statistical variability, byte/shard skew and source outcomes, not just hot count.
- [ ] Version-gated LRM/protection, Active-Active/Auto Tiering constraints and compatibility documented if applicable.
- [ ] Mandatory data semantics, actual Redis/client behavior, source budgets and operational stop gates independently signed off.

------------------------------------------------------------------------

# Knowledge Validation

## 72. Questions

You should be able to answer:

1.  What is the difference between expiration and eviction?
2.  What role does `maxmemory` play?
3.  What does `noeviction` change operationally?
4.  How do `allkeys-*` and `volatile-*` differ?
5.  Why does TTL coverage matter?
6.  What does LRU attempt to preserve?
7.  What does LFU attempt to preserve?
8.  Why are Redis LRU/LFU behaviors approximate?
9.  When might random eviction fit?
10. What signal does `volatile-ttl` use?
11. Why are mixed eviction semantics risky?
12. Why is memory headroom necessary?
13. How can oversized values destabilize a cache?
14. What is cache churn?
15. What is cache thrashing?
16. What is an eviction storm?
17. How can eviction trigger stampede?
18. Why can warming worsen pressure?
19. Which Redis metrics help investigate?
20. Why view `evicted_keys` as a rate?
21. How is hit ratio calculated?
22. Why distinguish RSS from logical used memory?
23. How can platform OOM differ from eviction?
24. Why isolate pressure testing?
25. What happens to memory-growing writes under `noeviction`?
26. Why can memory stay flat while evictions rise?
27. Why monitor source QPS?
28. What should be checked after deployment memory growth?
29. What belongs in a policy decision record?
30. What must pass before production readiness?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 73. Lab Completion

**Content-review evidence:** executable synthetic comparisons across ten policy variants (including two version-gated LRM variants), 20 seeds each; modeled volatile exhaustion, noeviction/expiration and cyclic working-set checks passed. 2,869 additional offline and mock-client assertions passed (including 2,500 randomized model invariants). Optional INFO and tiny size example were mock-tested only; no real Redis engine, redis-py, TLS or ACL, actual eviction, memory size or source load was measured.

- [ ] Verify deployed mode/version/commands and management quota/per-shard/physical telemetry scope.
- [ ] Real approved read-only sample and isolated tiny size comparison, exact confirmed cleanup.
- [ ] Separate approved live pressure/eviction, volatile/noeviction, hot/cold and memory-headroom tests with actual telemetry and scoped data.
- [ ] Real source admission, slow source/retry, failover and recovery under representative load; validate hard freshness/version semantics and ownership.
- [ ] Signed production acceptance and operational runbook. No live gate closed by offline results.

------------------------------------------------------------------------

# 74. Lab Cleanup

Offline model creates no Redis keys; remove only local files you created in the temporary lab directory if desired. The optional read-only mode creates no keys. The separately approved size-demo records confirmed NX creations under its unique random scope, UNLINKs only those exact names and verifies absence (logical deletion, not synchronous RSS recovery). Unknown creation or cleanup outcomes require stopping and isolating the disposable database for administrator reconciliation/retirement; do not guess ownership or delete by prefix. Never use CONFIG SET, KEYS *, SCAN-and-delete, FLUSHDB or FLUSHALL on a shared/production database. Decommission an approved pressure-test environment only through normal scoped lifecycle procedures.

------------------------------------------------------------------------

# 75. Key Takeaways

1.  Redis memory policy determines behavior under memory constraint.
2.  Expiration and eviction are different mechanisms.
3.  `noeviction` can turn memory pressure into write failures.
4.  `allkeys-*` and `volatile-*` have different candidate populations.
5.  Volatile policies require known TTL coverage.
6.  LRU uses recency; LFU uses frequency.
7.  Eviction behavior should be evaluated statistically.
8.  Operational memory headroom matters.
9.  Oversized values can create disproportionate impact.
10. Working-set/capacity mismatch causes churn and thrashing.
11. Eviction storms amplify misses and source load.
12. Hot-key eviction needs stampede protection.
13. Warming during pressure can worsen churn.
14. Eviction counters should be analyzed as rates.
15. Hit ratio matters more than memory utilization alone.
16. Logical memory and RSS are different.
17. Platform OOM is not normal Redis eviction.
18. Policy changes require isolated representative testing.
19. Source capacity must be protected during pressure.
20. Production readiness requires policy, capacity, observability,
    failure testing, and runbooks.

21. Redis Software quota includes replicas; shard-local eviction and host memory pressure can occur before aggregate utilization indicates a problem.
22. Latest generic policies/features are version-gated; verify supported Software engine/mode, and never treat policy protection as durability or source consistency.
23. A safe pressure lab has finite admission/byte/time caps; synthetic simulation and mocked diagnostic results are not live Redis acceptance.

------------------------------------------------------------------------

# 76. References

Validate exact deployed Redis Software release, engine, database mode, client, metric scope and configuration against official documentation. Generic Redis documentation may describe newer capabilities not present in a deployed Software mode/version.

- [Redis — Key eviction (policy versions, algorithms and eviction accounting)](https://redis.io/docs/latest/develop/reference/eviction/)
- [Redis Software — Eviction policy](https://redis.io/docs/latest/operate/rs/databases/memory-performance/eviction-policy/)
- [Redis Software — Database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
- [Redis — INFO](https://redis.io/docs/latest/commands/info/)
- [Redis — MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [Redis — MEMORY STATS](https://redis.io/docs/latest/commands/memory-stats/)
- [Redis — CONFIG GET and compatibility](https://redis.io/docs/latest/commands/config-get/)
- [Redis Software — Command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Redis — EXPIRE](https://redis.io/docs/latest/commands/expire/)
- [Redis — PTTL](https://redis.io/docs/latest/commands/pttl/)
- [Redis — SET](https://redis.io/docs/latest/commands/set/)
- [Redis — GET](https://redis.io/docs/latest/commands/get/)
- [Redis — SCAN](https://redis.io/docs/latest/commands/scan/)
- [Redis — UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [Redis Software — Observability](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [Redis Software — Resource usage metrics](https://redis.io/docs/latest/operate/rs/references/metrics/resource-usage/)
- [Redis Software — Real-time metrics](https://redis.io/docs/latest/operate/rs/references/metrics/)
- [Redis Software — Memory and performance](https://redis.io/docs/latest/operate/rs/databases/memory-performance/)
- [Redis — redis-py production usage](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [Redis — Cache-aside](https://redis.io/docs/latest/develop/use-cases/cache-aside/)
- [Redis — Memory optimization](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/memory-optimization/)
- [Redis — Replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- [Redis — OBJECT FREQ](https://redis.io/docs/latest/commands/object-freq/)
- [Redis — OBJECT IDLETIME](https://redis.io/docs/latest/commands/object-idletime/)
- [Redis — BLESS SET (newer engine, version-specific)](https://redis.io/docs/latest/commands/bless-set/)
- [Redis — BLESS GET (newer engine, version-specific)](https://redis.io/docs/latest/commands/bless-get/)

Model/mocked-client checks are evidence of the supplied synthetic exercises only. Real product memory pressure, actual eviction behavior, replicated/Active-Active and tiered memory, source load and recovery remain deferred.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 18 --- Redis Hot Keys, Big Keys & Workload Skew Engineering](18-redis-hot-keys-big-keys-workload-skew-engineering.md)**

Chapter 18 will go deeply into:

-   hot-key mechanics
-   workload skew
-   hot-key detection
-   big-key detection
-   value-size analysis
-   command-cost implications
-   network amplification
-   shard concentration
-   source regeneration cost
-   key redesign
-   splitting/aggregation tradeoffs
-   observability
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
