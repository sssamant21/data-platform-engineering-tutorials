# Chapter 16 — Cache Warming, Refresh-Ahead & Cold-Start Engineering

[← Previous · 15](15-cache-stampede-thundering-herd-source-protection.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 17 →](17-redis-eviction-policies-memory-pressure-cache-survival-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 2 — Caching & Application Engineering\
**Level:** Intermediate → Production Cache Reliability Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Cold-cache reproduction, working-set discovery, controlled
warming, TTL distribution, refresh-ahead, source concurrency protection,
deployment/failover warming, failure injection, observability,
troubleshooting, and production acceptance

------------------------------------------------------------------------

# 1. Objective

A cache performs best after the important working set is already
present.

Production systems, however, repeatedly encounter cold or partially cold
caches:

``` text
new deployment
new namespace
new Redis database
disaster recovery
regional failover
mass invalidation
cache flush
large expiration wave
new tenant
new application version
```

The engineering problem is not simply:

> How quickly can we fill Redis?

It is:

> How quickly can we restore a useful cache without overloading the
> authoritative source, Redis, the network, or the application?

By the end of this chapter, you should be able to:

-   Explain cold-start and cold-cache behavior.
-   Define the working set instead of warming every possible object.
-   Rank warming candidates by value and demand.
-   Build demand-driven and proactive warming strategies.
-   Protect source systems with concurrency and rate budgets.
-   Apply TTL jitter during warming.
-   Implement refresh-ahead.
-   Avoid synchronized refresh jobs.
-   Design deployment and failover warming.
-   Prevent cache-warming and recovery storms.
-   Measure warming effectiveness.
-   Estimate warming duration and source load.
-   Build safe rollback/abort controls.
-   Troubleshoot slow or dangerous warming.
-   Validate cold-start behavior before production.

------------------------------------------------------------------------

# 2. Core Production Principle

Cache warming is a controlled transfer of work from the source into
Redis.

Every warm operation consumes resources:

``` text
source CPU / I/O
source connections
application workers
network bandwidth
Redis operations
Redis memory
serialization CPU
```

Therefore:

``` text
maximum possible warming speed
```

is not the target.

The target is:

``` text
fastest safe warming rate
```

that preserves source and application SLOs.

**Scope:** Study [Chapter 02](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md), [Chapter 12](12-cache-aside-pattern.md), [Chapter 13](13-cache-updates-invalidation-consistency.md) and [Chapter 15](15-cache-stampede-thundering-herd-source-protection.md) first. The lab uses a bounded Python 3.10+ offline synthetic model; the optional separately approved live exercise uses Redis engine 7+, supported commands in a standard single-primary proxied Redis Software database, and the Chapter 11 TLS helper with approved redis-py 5.2+. It is not an Active-Active or production load/failover test. Data remains authoritative at the source; warming is not a backup or migration of record. Choose explicit business freshness, tenant/representation, version and authorization contracts before warming.

------------------------------------------------------------------------

# Part 1 --- Cold Cache Fundamentals

## 3. What Is a Cold Cache?

A cache is cold when important data expected by the application is
absent.

``` text
request
   |
   v
Redis
   |
 MISS
   |
   v
source
```

A completely empty Redis database is one example.

A cache can also be operationally cold when Redis contains many keys but
the high-demand working set is missing.

Measure usable, authorized, contract-valid hits under representative traffic; an existing expired-in-policy or wrong-version key is not a warm hit.

------------------------------------------------------------------------

## 4. Warm vs. Cold

Warm:

``` text
high-value requests -> mostly cache hits
```

Cold:

``` text
high-value requests -> mostly cache misses -> source load
```

The operational risk is determined by miss traffic, not merely by Redis
key count.

------------------------------------------------------------------------

# Part 2 --- Cold-Start Causes

## 5. Common Causes

``` text
new Redis deployment
new application environment
regional startup
disaster recovery
new cache-key version
application release
migration
cache database recreation
mass invalidation
large TTL wave
manual flush
```

------------------------------------------------------------------------

## 6. Namespace Change

Suppose an application moves from:

``` text
product:v1:1001
```

to:

``` text
product:v2:1001
```

Redis may still contain the entire v1 cache, yet v2 starts cold.

Logical cache availability matters more than raw key count.

Include schema, tenant and representation in key identity. A namespace is not by itself an invalidation fence: changes must reach both versions while both are readable, and rollback must not silently resume stale data.

------------------------------------------------------------------------

# Part 3 --- Why Cold Starts Are Dangerous

## 7. Source Transfer

Suppose:

``` text
application traffic = 25,000 reads/sec
warm hit ratio = 98%
```

Normal source demand is roughly:

``` text
500 reads/sec
```

At startup with a 20% hit ratio:

``` text
20,000 reads/sec
```

may reach the source.

If source sustainable capacity is 3,000 reads/sec, uncontrolled cold
start is unsafe.

These are potential miss requests/sec (25,000 × 2% = 500; × 80% = 20,000), equaling source attempts only if one call per miss with no coalescing, retries, direct traffic or refresh. Bound actually admitted attempts and account for cost by operation. The 3,000 QPS capacity is illustrative and must be measured under the intended degraded workload.

------------------------------------------------------------------------

## 8. Cascading Failure

``` text
cold cache
   |
misses increase
   |
source QPS increases
   |
source latency increases
   |
cache fills take longer
   |
miss window stays open longer
   |
application concurrency increases
   |
retries increase
```

Cold-start engineering must break this loop.

Apply independent source admission, bounded deadlines/queues, coalescing, retry limits, and load shedding before a cold start; avoid unlimited source fallback even if Redis is unavailable.

------------------------------------------------------------------------

# Part 4 --- Working-Set Discovery

## 9. Do Not Warm Everything

A database may contain millions of cacheable objects while only a
fraction are frequently requested.

Warming every possible object can:

-   overload the source;
-   consume unnecessary Redis memory;
-   evict useful objects;
-   increase network traffic;
-   lengthen recovery;
-   populate data that expires unused.

------------------------------------------------------------------------

## 10. Working Set

The working set is the subset of objects likely to provide meaningful
cache value.

Examples:

``` text
most-requested products
active tenants
frequently viewed configurations
current reference data
high-volume customer records
critical application metadata
```

Choose the authorized scoped logical object and representation; do not indiscriminately preload healthcare records or sensitive customer data. Respect tenant isolation, retention, data minimization, source access rules and audit requirements.

------------------------------------------------------------------------

## 11. Discovery Inputs

Possible inputs:

``` text
application access metrics
request logs
APM traces
cache hit/miss metrics
business priority
recent-access lists
known hot-key inventory
source query statistics
historical cache telemetry
```

Avoid using Redis `KEYS *` in production as a discovery mechanism.

Aggregate/retain only approved telemetry. Do not export raw patient/customer identifiers, cache values, tokens or unrestricted logs. Use bounded candidate pages from an approved source or access-derived manifest with deduplication, version and timestamp. Redis SCAN is incremental but not a consistent inventory or an access-frequency measurement; do not use it to discover all business objects.

------------------------------------------------------------------------

# Part 5 --- Warming Priority

## 12. Priority Tiers

Example: Tier 0 = mandatory non-sensitive startup dependencies; Tier 1 = high-demand or business-critical objects; Tier 2 = frequently used; Tier 3 = long tail (often demand-only). Define a measurable ready condition by tier, freshness at traffic cutover and representative hit SLO. Complete critical gates before promoting traffic; a best-effort lower tier cannot substitute for a failed mandatory dependency.

------------------------------------------------------------------------

## 13. Value-Based Ordering

A conceptual benefit score is expected future cache hits within usable lifetime × measured avoided source cost × business priority. Divide by estimated bytes or warm cost if memory or source work is the limiting resource; prioritize mandatory Tier 0 separately. Use the same observation horizon, normalized units/weights and tenant quotas; avoid repeatedly preloading large or expiring-unused items. The lab ranks by tier, descending synthetic demand and deterministic key tie-break, not a claim of optimal ranking.

------------------------------------------------------------------------

# Part 6 --- Warming Strategies

## 14. Demand-Driven Warming

Users populate the cache naturally:

``` text
request -> miss -> source -> Redis
```

Advantages:

-   warms only requested data;
-   simple;
-   avoids preloading unused objects.

Risk:

-   cold-start traffic directly reaches the source.

Demand misses must use the same fleet source-admission budget and per-object coalescing. A rejected, expired, or cache error request is not automatically permitted to reach the source.

------------------------------------------------------------------------

## 15. Proactive Warming

Populate selected keys before normal traffic arrives.

``` text
working-set list
     |
warming workers
     |
source
     |
Redis
```

Advantages:

-   important data is ready earlier;
-   protects first-user latency.

Risk:

-   warming itself can overload the source.

Use a bounded candidate manifest, verify identity and current eligible cache value, rate-limit actual source attempts, recheck at publication, and retain explicit success, skipped, deferred and unknown outcomes. No mass overwrite or cache flush.

------------------------------------------------------------------------

## 16. Hybrid Warming

A common production strategy:

``` text
pre-warm Tier 0 / Tier 1
+
allow demand-driven warming for the long tail
```

This balances recovery speed and source load.

Separate demand capacity reservation from a lower-priority warm/refresh allocation, both inside the aggregate source cap. Do not starve foreground demand; use per-tenant and operation quotas and controlled staged traffic.

------------------------------------------------------------------------

# Part 7 --- Source Capacity Budget

## 17. Measure Before Warming

Required inputs:

``` text
source sustainable QPS
normal non-cache source QPS
reserved safety headroom
average warm-item cost
source p95/p99 latency
maximum safe connections
```

Include worst-case concurrent replicas and worker surge, demand misses, refresh/replay/retries, actual source driver cancellation and backend in-flight, source cost by operation, memory and network bottlenecks, burst limits, timeouts and owner-approved stop conditions. Sustainable normal source throughput is not necessarily sustainable during regional recovery.

------------------------------------------------------------------------

## 18. Example Budget

Example measured source limit 4,000 attempts/sec minus 1,500 normal direct attempts/sec minus 1,000 reserved headroom = at most 1,500 attempts/sec for all cache-driven work. If demand misses reserve 800 and refresh reserves 200, warming gets at most 500 attempts/sec including its retries; subtract any replay/other work. For 10 maximum simultaneous warmer processes, an equal allocation is at most 50 attempts/sec each, before separately budgeting burst and concurrency. Recalculate dynamically as demand rises; use an independent aggregate admission controller or conservative allocations across maximum surge. Never rely on Redis throughput alone.

------------------------------------------------------------------------

# Part 8 --- Concurrency Control

## 19. Bound Workers

Bound active workers, outstanding tasks, queue size/age, candidate page size, connection pools and actual backend in-flight. At 500 source attempts/sec and 0.05 sec mean service time, steady-state in-flight is roughly 25 by Little's Law (same cohort/stationary regime); measure a safe cap independently. A p99 is not a guarantee. Submit bounded batches/pages, not millions of futures to an unbounded executor queue; cancellation does not necessarily stop a running source operation.

------------------------------------------------------------------------

## 20. Dynamic Control

Reduce rate/concurrency or latch an abort on source/connection/Redis/application SLO breaches, missing/stale health telemetry, invalid candidate identity, ambiguous publication or capacity limits. Use healthy observation windows, conservative staged increases, hysteresis and separate hard stop thresholds. Keep owner-approved abort/reset and an independent kill switch. An in-flight call may finish after stop; do not admit more work intentionally, reject late/unsafe publication and measure actual backend drain.

------------------------------------------------------------------------

# Part 9 --- Rate Limiting

## 21. Rate vs. Concurrency

Concurrency limits:

``` text
how many warm operations are active?
```

Rate limits:

``` text
how many warm operations may begin per second?
```

Production designs may need both.

Count every source attempt, including failures, retries, refresh and demand; a token bucket allows its configured initial burst and subsequent refill. A separate concurrency cap bounds active work. Per-instance pacing multiplied by fleet size is not an aggregate limit. Chapter 15's process-local Gate is a teaching primitive, not a shared distributed quota.

------------------------------------------------------------------------

# Part 10 --- TTL Distribution During Warming

## 22. The Hidden Future Incident

If 100,000 keys are warmed together with exactly:

``` text
TTL = 3600
```

they may expire in approximately the same future window.

A successful warm can therefore schedule the next incident.

------------------------------------------------------------------------

## 23. Apply Jitter

If the approved maximum age from source observation is 3,600 seconds, subtract a random 0–600 seconds: hard deadline = observation + 3,000–3,600 seconds, not 3,600–4,200. Subtract elapsed age and clock/transport margin at insertion; reject if no budget remains. If 100,000 entries had independently uniform deadlines across a 600-second interval from a common observation, the expected average expiry rate is roughly 167/sec, not a peak bound. For fixed business deadlines, jitter an earlier refresh schedule only; never extend the hard cutoff. Eviction and new fills alter the observed distribution.

------------------------------------------------------------------------

# Part 11 --- Refresh-Ahead Fundamentals

## 24. Goal

Refresh hot data proactively before its existing hard deadline. Readers may use the still-eligible observation while refresh proceeds separately; the refresh must acquire shared admission and coalesce, validate source identity/version and current generation, then conditionally publish the new observation. A successful fetch of unchanged version can establish a new observation only if the source actually reconfirmed it and the version is immutable. Never extend an old observation's deadline.

------------------------------------------------------------------------

## 25. Refresh Threshold

Example: a maximum source-observation age of 600 seconds and lead 120 seconds means schedule refresh by hard deadline minus 120 seconds, after accounting for subtractive jitter and source/queue/clock margin. Redis TTL or PTTL is remaining key lifetime, not necessarily remaining data freshness. PTTL -2 means key missing, -1 persistent; neither should be treated as a valid low-TTL refresh signal. Validate the envelope and use a bounded miss path for missing data. A refresh threshold is not permission to return stale values past hard expiry.

------------------------------------------------------------------------

# Part 12 --- Refresh-Ahead Candidate Selection

## 26. Do Not Refresh Every Key Forever

Refresh-ahead is most useful for:

``` text
predictably hot keys
expensive source lookups
business-critical data
keys with stable demand
```

Refreshing cold keys wastes resources.

Revalidate candidates against current demand over a bounded recent window and estimated time-to-next-use. A success requires observed useful hits, not simply a repeated refresh.

------------------------------------------------------------------------

## 27. Demand-Aware Refresh

Eligibility requires recent authorized demand above threshold, valid current observation, enough remaining time/source capacity, appropriate tenant quota and refresh schedule due. Skip cold candidates and missing keys (normal miss path). Bound popularity cardinality and window; the lab supplies a fixed synthetic demand score rather than a telemetry collector.

------------------------------------------------------------------------

# Part 13 --- Refresh Coordination

## 28. One Refresher

Reuse Chapter 15 request coalescing on both missing and refresh paths; local locks coordinate one process, Redis leases on asynchronous replication are best-effort. Confirm SET NX PX acquisition, recheck state and eligibility after ownership, use bounded waits, compare the token at publication/release atomically, and keep source admission independent of Redis. Expired/evicted leases, failover and ambiguous replies may permit duplicate work. For refresh overwrites, Chapter 15's NX fill only handles missing values; use an appropriate conditional refresh with version/generation fencing. Section 52 illustrates a same-slot CAS for an existing synthetic envelope; Chapter 13 describes a persistent floor/epoch protocol (not interchangeable). Its baseline deliberately returns ALREADY_PRESENT for a still-valid same version, so a production renewal extension must be separately designed and verified: same version must have identical immutable payload, a strictly newer trusted observation, current epoch/floor and lease validation. Never bypass the fence by direct SET.

------------------------------------------------------------------------

# Part 14 --- Refresh Jitter

## 29. Avoid Refresh Herds

Do not schedule every key for refresh at the same threshold or clock
time.

Use:

``` text
TTL jitter
refresh-threshold jitter
scheduler jitter
```

where appropriate.

Budget refresh lead jitter so all deadlines remain contract-valid and the available time is sufficient for source work. Randomness spreads work; the gate still limits peak starts and concurrency. Defer/drop refreshes when no budget is available; do not schedule unlimited retry timers.

------------------------------------------------------------------------

# Part 15 --- Stale-While-Refresh

## 30. Serving During Refresh

Serving an existing observation before its approved hard cutoff can avoid blocking on refresh. If the application distinguishes soft expiry from hard expiry, serving after soft expiry is an explicit stale-while-revalidate policy: default off, authorized use only, never at or after hard expiry, revalidate at return. The local lab has a proactive refresh time, not a soft staleness interval; it treats the observation as eligible until hard age. Authorization, strict-current financial/clinical state and other safety-critical paths require the authority or a separately proven current-read protocol.

------------------------------------------------------------------------

# Part 16 --- Deployment Warming

## 31. New Version

A release introducing a new cache namespace should answer:

``` text
Which keys must exist before traffic?
How many objects?
How long will warming take?
What source budget is available?
Can old cache remain readable?
What is rollback behavior?
```

Include old/new generation compatibility, source event continuity, key retirement/expiry policy, scoped rollback and maximum replica surge. Avoid bulk credential, authorization or patient cache priming unless explicitly approved.

------------------------------------------------------------------------

## 32. Pre-Traffic Warm

Possible sequence:

``` text
deploy new version
   |
warm Tier 0
   |
validate
   |
warm Tier 1
   |
validate source health
   |
shift traffic gradually
```

Require validated Tier 0 readiness, source/Redis headroom, freshness horizon at cutover and representative read-path success; the missing lower tier must not create uncontrolled demand. Ramp traffic with stop/rollback gates; old/new warmers share the aggregate budget.

------------------------------------------------------------------------

# Part 17 --- Blue/Green Cache Strategy

## 33. Namespace Coexistence

During a controlled migration:

``` text
v1 keys remain available
v2 keys warm gradually
traffic moves after acceptance
```

This can reduce cold-start risk but increases temporary memory
requirements.

Estimate overlapping datasets, replica copies and per-shard capacity, not just new logical keys. Handle invalidations in both readable namespaces. Rollback changes routing only after old namespace and authoritative version compatibility are verified; never treat an old namespace as inherently safe. Retire exact scoped generations under approved retention after rollback window.

------------------------------------------------------------------------

# Part 18 --- Failover Warming

## 34. Regional / DR Recovery

A failover target may have:

``` text
healthy Redis
+
insufficient working set
```

Failover plans must include cache readiness, not only database
availability.

Differentiate Redis availability from source recovery and cache currency. Recover source and event/checkpoint state, establish approved region/epoch and reconcile lost/regressed metadata before using recovered cache; cannot assume a replica or Active-Active target is current. Do not blindly restore stale cache from backup. Separate service, cache-readiness and protection recovery milestones.

------------------------------------------------------------------------

## 35. Recovery Priority

Typical sequence:

``` text
critical configuration
authentication/reference dependencies where appropriate
highest-volume entities
business-critical read paths
long tail
```

Exact ordering depends on application semantics.

Warm only required authorized, non-sensitive startup/reference dependencies; authentication and clinical safety data require authoritative validation. Confirm permission for regional data residency and traffic.

------------------------------------------------------------------------

# Part 19 --- Warming After Redis Recovery

## 36. Recovery Storm Risk

When Redis returns after an outage, many applications may immediately
repopulate it.

``` text
Redis restored
   |
all applications retry
   |
source + Redis receive burst
```

Restore traffic gradually.

Expire/drop obsolete backlog and use controlled half-open probes, capped retry/warm budgets, per-tenant priority and staged ramp. Keep limits independent of Redis availability. Do not replay all failed work on recovery.

------------------------------------------------------------------------

# Part 20 --- Memory Capacity

## 37. Warming Must Fit

Measure representative MEMORY USAGE samples where supported (per-key estimate, not all process overhead), payload/key/metadata and allocator overhead, module/replication/connection/persistence overhead, existing dataset, temporary old/new overlap and headroom. Redis Software database memory limits account for primary and replica shards; one replica per primary roughly doubles dataset copies before other overhead. Example: 100,000 representative 2 KiB entries ≈ 195.3 MiB primary estimate, ≈ 390.6 MiB two copies, plus other overhead/headroom. Redis Software shard-local limits can cause eviction despite lower database aggregate usage. Use measured per-shard occupancy/skew and node/cluster capacity, not raw payload bytes or a universal utilization threshold.

------------------------------------------------------------------------

## 38. Working Set vs. Cache Capacity

If:

``` text
working set > practical cache capacity
```

preloading everything is impossible.

Prioritize by value and allow natural replacement according to the
approved cache policy.

Estimate readiness by weighted hit benefit within time/age constraints. Cap cardinality and bytes separately, limit large values, and stop on memory/eviction thresholds; do not change maxmemory/eviction policy as an ad-hoc warm workaround.

------------------------------------------------------------------------

# Part 21 --- Eviction Interaction

## 39. Avoid Warming Into Thrash

Symptoms:

``` text
warming rate high
evictions high
hit ratio fails to improve
same objects repeatedly reloaded
```

This can indicate that the useful working set does not fit or warming
selection is poor.

Track per-shard evictions, memory, source calls, useful warm hits and the existing working set displaced. Noeviction can return write errors instead; treat them as failed population, not successful warm. Analyze capacity and selection before scaling or changing policy.

------------------------------------------------------------------------

# Part 22 --- Warming Duration Model

## 40. Basic Estimate

600,000 successful eligible publications at a sustained effective rate of 1,000 useful publications/sec takes 600 sec = 10 min. If measured source allocation is 500 attempts/sec, average 1.25 attempts per successful publication, and one source attempt per item per try, then even without other bottlenecks the effective rate is at most 400 successful publications/sec (25 min for 600,000). Actual duration includes skips, rate rejection, pauses, network/serialization/Redis writes, failure, retries and critical-tier checks. Count distinct eligible publications, not submitted tasks. Early-warmed objects may expire before the last page completes; plan readiness horizon, smaller critical tier or admitted refresh; never extend source age to make the plan work.

------------------------------------------------------------------------

# Part 23 --- Abort Criteria

## 41. A Warmer Must Be Stoppable

Define numerical thresholds and sampling windows with the application, source and DBRE/SRE owners: maximum aggregate source QPS/burst/in-flight and P99, errors/timeouts/connection utilization, Redis latency/per-shard memory/evictions, app latency, allowed data age, and degraded-mode acceptance. Missing health telemetry, inconsistent data or ambiguous ownership are stop conditions. A kill switch stops new background admission, records partial completion and waits/observes bounded in-flight drain; resume only after review with fresh candidate/scope checks and lower staged rates.

------------------------------------------------------------------------

# Part 24 --- Idempotency

## 42. Safe Re-Execution

Use scoped immutable candidate identity, deduplicate bounded pages, check usable cache state again after coordination, respect source versions and invalidation floor, and require a confirmed write outcome. Re-running is safe only with those preconditions: a lost reply is unknown, not successful and not permission to overwrite. Persist an appropriately scoped progress manifest/checkpoint where required, never mark unconfirmed candidates complete; revalidate current eligibility on resume. No global flush or delete-before-rewarm.

------------------------------------------------------------------------

# Part 25 --- Check Before Load

## 43. Avoid Unnecessary Source Work

Check validated source-age envelope, identity, version/epoch contract and minimum remaining readiness horizon, not mere EXISTS/TTL. If eligible, skip. A missing, expired or corrupt entry enters controlled admission (corrupt data follows explicit repair policy; no blind deletion). Recheck after coalescing; conditional publication against state/version avoids an older observation overriding newer state. For strict reads use authority. The lab skips still eligible entries; production may require a longer cutover horizon.

------------------------------------------------------------------------

# Part 26 --- Hands-On Lab

## 44. Lab Objective

The offline exercise compares demand-only cold start, bounded ordered warming, post-warm hits and repeat-run skips. It tests subtractive TTL, shared local source gate, stop/restart, refresh eligibility, version/invalidation guards and errors. Optional separate sequential live CAS demonstrates guarded refresh of a single disposable synthetic value. Neither is a live benchmark or cluster/failover experiment.

------------------------------------------------------------------------

## 45. Prerequisites

Offline requires Python 3.10+ and a temporary local directory. Copy `stampede_lab.py` (Gate, Rejected, SourceFailure and require) from [Chapter 15](15-cache-stampede-thundering-herd-source-protection.md), Section 52, beside `warming_lab.py`. No redis-py, Redis endpoint or credentials are needed offline. Optional live exercise (Sections 52–53) requires exclusive disposable standard proxied Redis Software database, Redis engine 7+, approved redis-py 5.2+, the Chapter 11 `ttl_connection.py` verified TLS helper, and `release.lua` exactly as in Chapter 15 Section 16. Confirm database/endpoint identity, supported same-slot operations and scoped ACLs with the administrator. No production or shared database, private data, unverified TLS, password in shell history, or automatic retry. Use no real source in the live example.

------------------------------------------------------------------------

## 46. Verify Connectivity

Offline has no connection. For optional live exercise, Chapter 11 helper requires operator confirmation of ticket/DB identity/scope, interactive credential prompt, verified TLS and PING, finite socket deadlines and no retry. PING is connectivity, not identity; independently verify the expected database and scoped command privileges before writing. Stop on uncertain or unexpected replies.

------------------------------------------------------------------------

# Part 27 --- Cold-Start Lab

## 47. Create `warming_lab.py`

Save as `warming_lab.py`. It reuses the Chapter 15 process-local source gate, one worker pool with bounded submission (at most workers futures per batch), fixed 128-item synthetic catalog, strict priority tiers, de-duplication, shared striped coalescing, and a local cache version floor/generation retained after invalidation/expiry. The health callback must return True or the background stop latch trips; source/cache faults latch stop conservatively in this example. The gate has no retries; rate rejection is returned/deferred, not busy-loop retried. The source honors only modeled timeout; no real driver cancellation, fleet quotas, production priority reservations, source event transport or distributed consensus are implemented. The local floor/generation is not durable or distributed. Cache publication and invalidation are local atomic operations, not a source transaction; authority changes not yet reflected in the floor can still cause stale reads. For real readiness check a minimum remaining horizon, whereas this model skips any currently eligible entry.

``` python
"""Offline, synthetic cache warming; no Redis or external source."""
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
import random
import threading
import time

from stampede_lab import Gate, Rejected, SourceFailure, require

@dataclass(frozen=True)
class Candidate:
    key: int
    tier: int
    demand: int

@dataclass(frozen=True)
class Observation:
    key: int
    version: int
    value: str
    seen: float

@dataclass(frozen=True)
class Entry:
    observation: Observation
    refresh_at: float
    hard: float

def rank(candidates):
    # Input is a deliberately bounded, preselected synthetic list/tuple.
    if not isinstance(candidates, (list, tuple)) or len(candidates) > 128:
        raise ValueError("use a bounded candidate page")
    unique = {}
    for c in candidates:
        if (not isinstance(c, Candidate) or type(c.key) is not int
                or not 1 <= c.key <= 128 or type(c.tier) is not int
                or not 0 <= c.tier <= 3 or type(c.demand) is not int
                or not 0 <= c.demand <= 1_000_000):
            raise ValueError("invalid synthetic candidate")
        if c.key in unique and unique[c.key] != c:
            raise ValueError("conflicting candidate metadata")
        unique[c.key] = c
    return sorted(unique.values(), key=lambda c: (c.tier, -c.demand, c.key))

class Source:
    def __init__(self, clock=time.monotonic, delay=0.002):
        self.clock, self.delay = clock, delay
        self.lock = threading.Lock()
        self.versions = {k: 1 for k in range(1,129)}
        self.calls = self.inflight = self.peak = 0
        self.fail = False

    def update(self, key):
        with self.lock:
            self.versions[key] += 1
            return self.versions[key]

    def __call__(self, key, *, timeout):
        with self.lock:
            self.calls += 1
            self.inflight += 1
            self.peak = max(self.peak, self.inflight)
            version, seen, fail = self.versions[key], self.clock(), self.fail
        try:
            if fail or self.delay >= timeout:
                raise SourceFailure("simulated source failure/timeout")
            time.sleep(self.delay)
            return Observation(key, version, f"synthetic-{key}-v{version}", seen)
        finally:
            with self.lock:
                self.inflight -= 1

class Cache:
    """Fixed catalog, local version floor and generation; no Redis semantics."""
    def __init__(self, clock=time.monotonic, capacity=128):
        if type(capacity) is not int or not 1 <= capacity <= 128:
            raise ValueError("capacity outside synthetic catalog")
        self.clock, self.capacity = clock, capacity
        self.lock = threading.Lock()
        self.entries = {}
        self.floor = {k: 0 for k in range(1,129)}
        self.gen = dict(self.floor)
        self.down = False

    def inspect(self, key):
        with self.lock:
            if self.down:
                raise RuntimeError("simulated cache unavailable")
            entry = self.entries.get(key)
            if entry and self.clock() >= entry.hard:
                self.entries.pop(key)
                self.gen[key] += 1
                entry = None
            return self.gen[key], entry

    def invalidate(self, key, version):
        with self.lock:
            if type(version) is not int or version < 1:
                raise ValueError("invalid version")
            if version > self.floor[key]:
                self.floor[key] = version
                self.gen[key] += 1
                self.entries.pop(key, None)

    def publish(self, key, expected_gen, entry, deadline):
        with self.lock:
            if self.down:
                raise RuntimeError("simulated population unavailable")
            obs = entry.observation
            now = self.clock()
            if (obs.key != key or type(obs.version) is not int or
                    obs.version < 1 or not isinstance(obs.value, str) or
                    len(obs.value) > 128 or
                    not obs.seen <= now < min(entry.hard, deadline) or
                    not obs.seen < entry.refresh_at < entry.hard):
                return "invalid"
            if self.gen[key] != expected_gen or obs.version < self.floor[key]:
                return "superseded"
            previous = self.entries.get(key)
            if previous and (obs.version < previous.observation.version or
                    obs.seen < previous.observation.seen or
                    (obs.version == previous.observation.version and
                     obs.value != previous.observation.value)):
                return "superseded"
            if key not in self.entries and len(self.entries) >= self.capacity:
                return "full"
            self.entries[key] = entry
            self.floor[key] = max(self.floor[key], obs.version)
            self.gen[key] += 1
            return "published"

class Warmer:
    """One process: shared source admission, limited background batch, no retries."""
    def __init__(self, cache, source, gate, *, workers=3, hard=60,
                 jitter=10, lead=12, hot_threshold=5, clock=time.monotonic,
                 healthy=lambda: True):
        if (type(workers) is not int or not 1 <= workers <= 8 or
                not 0 < lead < hard-jitter <= hard <= 300 or
                not 0 <= jitter < hard or type(hot_threshold) is not int or
                not 1 <= hot_threshold <= 1_000_000):
            raise ValueError("invalid warming policy")
        self.cache, self.source, self.gate = cache, source, gate
        self.workers, self.hard, self.jitter, self.lead = workers, hard, jitter, lead
        self.hot_threshold, self.clock, self.healthy = hot_threshold, clock, healthy
        self.stop = threading.Event()
        self.stripes = [threading.Lock() for _ in range(32)]
        self.job = threading.Lock()
        self.stats, self.stats_lock = Counter(), threading.Lock()

    def count(self, result):
        with self.stats_lock:
            self.stats[result] += 1
        return result

    def check_background(self):
        if self.stop.is_set():
            return False
        try:
            ok = self.healthy() is True
        except Exception:
            ok = False
        if not ok:
            self.stop.set()
        return ok and not self.stop.is_set()

    def item(self, candidate, mode="warm", budget=0.5):
        rank([candidate])
        if mode not in ("warm", "refresh", "demand") or not 0 < budget <= 2:
            raise ValueError("invalid mode/deadline")
        background = mode != "demand"
        end = self.clock()+budget
        if background and not self.check_background():
            return self.count("stopped")
        key = candidate.key
        lock = self.stripes[key % len(self.stripes)]
        if not lock.acquire(timeout=min(0.1, max(0, end-self.clock()))):
            return self.count("contended")
        try:
            generation, old = self.cache.inspect(key)
            now = self.clock()
            if now >= end:
                return self.count("deadline")
            if old and now < old.hard:
                if mode != "refresh":
                    return self.count("skipped")
                if candidate.demand < self.hot_threshold or now < old.refresh_at:
                    return self.count("not_due")
            if mode == "refresh" and old is None:
                # Missing keys use the normal miss path, not a refresh storm.
                return self.count("not_due")
            if background and not self.check_background():
                return self.count("stopped")
            obs = self.gate.call(self.source, key, end-self.clock())
            if not isinstance(obs, Observation) or obs.key != key:
                raise SourceFailure("invalid source observation")
            hard = obs.seen+self.hard-random.uniform(0,self.jitter)
            entry = Entry(obs, hard-self.lead, hard)
            if background and not self.check_background():
                return self.count("stopped_after_source")
            result = self.cache.publish(key, generation, entry, end)
            if result in ("full", "invalid"):
                self.stop.set()
            return self.count(result)
        except Rejected:
            return self.count("admission_rejected")
        except Exception:
            # Conservative teaching policy: stop background on first unexpected
            # source/cache error. No retry or false successful population.
            self.stop.set()
            return self.count("failed")
        finally:
            lock.release()

    def run(self, candidates, mode="warm"):
        if mode not in ("warm","refresh"):
            raise ValueError("background mode required")
        ordered = rank(candidates)
        if not self.job.acquire(blocking=False):
            raise Rejected("background job already active")
        results = []
        try:
            with ThreadPoolExecutor(max_workers=self.workers) as pool:
                for tier in range(4):
                    batch = [c for c in ordered if c.tier == tier]
                    for i in range(0,len(batch),self.workers):
                        if not self.check_background():
                            return results
                        # At most workers futures outstanding; no huge queue.
                        group = batch[i:i+self.workers]
                        futures = [(c,pool.submit(self.item,c,mode)) for c in group]
                        for candidate,future in futures:
                            results.append((candidate.key,future.result()))
                        # Do not progress to lower priority if a requested item
                        # could not be completed. Operator reviews before retry.
                        if any(result not in ("published","skipped","not_due")
                               for _,result in results[-len(group):]):
                            return results
            return results
        finally:
            self.job.release()

    def read(self, candidate):
        rank([candidate])
        _, entry = self.cache.inspect(candidate.key)
        if entry and self.clock() < entry.hard:
            return entry.observation.value, "hit"
        result = self.item(candidate, "demand")
        if result not in ("published","skipped"):
            raise Rejected("controlled demand failure: "+result)
        _, entry = self.cache.inspect(candidate.key)
        if entry and self.clock() < entry.hard:
            return entry.observation.value, "miss"
        raise Rejected("no valid observation at return")

def demo():
    # A fixed synthetic catalog, one process and a deliberately generous
    # demonstration token burst. These numbers are not production settings.
    items = [Candidate(k,0 if k <= 10 else 1 if k <= 50 else 2,101-k)
             for k in range(1,101)]
    source = Source()
    cold = Warmer(Cache(),source,Gate(3,100,128))
    misses = sum(cold.read(c)[1]=="miss" for c in items)
    require(misses==100 and source.calls==100,"cold demand comparison")
    print("Cold demand: 100 misses, 100 source calls")
    source = Source()
    app = Warmer(Cache(),source,Gate(3,100,128))
    result = app.run(items)
    require(len(result)==100 and all(r=="published" for _,r in result),"warm")
    require(source.calls==100 and source.peak<=3,"source and concurrency")
    require(all(app.read(c)[1]=="hit" for c in items),"post-warm hits")
    require(source.calls==100,"zero additional source calls")
    require(all(r=="skipped" for _,r in app.run(items)),"restart skip")
    print("Warm: 100 publications; 100 post-warm hits; 0 additional calls")
    print("Repeated run: 100 skips; bounded in-flight work")

if __name__ == "__main__":
    demo()
```

------------------------------------------------------------------------

## 48. Run

Run from the directory containing both modules:

``` bash
python warming_lab.py
```

Expected successful output:

``` text
Cold demand: 100 misses, 100 source calls
Warm: 100 publications; 100 post-warm hits; 0 additional calls
Repeated run: 100 skips; bounded in-flight work
```

The reviewer reproduced these offline. A separate new synthetic cache is used for the demand-only versus proactive workload. Warming spends 100 calls before demand; it does not save 100 total source calls for this once-read cohort, but shifts work earlier and avoids demand-path source work. The 128-token demonstration burst is intentionally generous and not a production rate setting. Results are neither Redis throughput evidence nor a production SLO.

------------------------------------------------------------------------

# Part 28 --- Verify TTL Distribution

## 49. Inspect Keys

Inspect synthetic Cache.inspect entries, their observation, refresh_at and hard fields. For maximum 60 seconds and subtractive jitter 10, deadline − observation lies in [50,60]. Compare those ages rather than raw wall-clock insertion TTLs. With jitter zero and near-simultaneous observations, deadlines cluster; with jitter>0 their distribution varies. The optional live wrapper checks PTTL of its one uniquely scoped key; no keyspace enumeration or production inspection.

------------------------------------------------------------------------

# Part 29 --- Working-Set Priority Lab

## 50. Define Tiers

The demo uses Tier 0 keys 1–10, Tier 1 keys 11–50, Tier 2 keys 51–100, sorted by descending synthetic demand within tier. rank rejects duplicate conflicting metadata and oversize input, deduplicates identical candidates. Warmer.run only submits one bounded batch, waits for results and checks health before the next batch/tier. A non-success/deferred result stops tier progression; returned results are attempted candidates only, not a complete manifest. For real warming track all page outcomes and critical validity separately before traffic.

------------------------------------------------------------------------

# Part 30 --- Rate-Limited Warmer

## 51. Simple Pacing

Source admission is shared by foreground demand, warmer and refresh via the Chapter 15 Gate: token bucket controls actual starts and burst; bounded semaphore controls in-flight; circuit blocks unhealthy paths. No automatic retry; a rejected batch stops progression for operator/scheduler review. Demonstration tests use virtual clock to check rejection, refill and resumed run. A real scheduler can resubmit an approved bounded page at a later admitted time, after revalidating demand and scope. Source reservation for foreground, multi-process fleet control and observed actual backend concurrency are required separately.

------------------------------------------------------------------------

# Part 31 --- Refresh-Ahead Lab

## 52. Refresh-Ahead Implementation and Optional Redis CAS

**Offline:** `Warmer.item(candidate, "refresh")` checks hot demand and refresh threshold, rechecks under the same local stripe lock as demand and warm work, and calls the shared source gate only when eligible. A new authoritative observation must have a valid deadline and local generation/version floor; a late response after invalidation is rejected. The review used a virtual clock and eight concurrent workers to verify one local same-key refresh and seven rechecks/not-due outcomes. This is not fleet coordination. The caller schedules bounded refresh batches independently of the foreground; no perpetual scheduler or real source is included.

**Optional isolated Redis primitive:** Save `refresh.lua`. This demonstrates a compare-and-set on one *existing*, eligible synthetic envelope with a confirmed same-slot lease token. It does not create missing values, implement the scheduler, retain a source version floor after deletion/expiry, or add an epoch/replay protocol. Use Chapter 13's retained floor/epoch design for invalidation safety; do not replace it with this demonstration. The following simple standalone wire format is incompatible with Chapter 13's protocol:

``` text
version(20 decimal digits)|observed_ms(13 digits)|hard_ms(13 digits)|payload
```

The version must be a positive monotonically allocated source version; equal versions imply an immutable payload. Compare canonical decimal strings exactly. The maximum 119-second interval represents illustrative 120 seconds minus a 1-second reserve. Source clock uncertainty, replica lag, and transit need an approved larger margin if appropriate. Require a newer independently confirmed observation with current eligibility and expected envelope, identical payload for the same version, a live token and exact same-slot keys. The server clock validates the illustrative deadlines. The script issues a single conditional SET XX PXAT mutation; on missing/changed/expired state, lost lease, invalid payload or stale observation, never blindly overwrite or serve the rejected snapshot. Validate identity, authorization, schema/version and deadline on every production read. Lease and CAS are only local primary guarantees; they cannot prove no source change since observation, prevent an ABA after state recreation, or detect failover rollback. Do not apply this synthetic script to real patient, customer or other production keys.

``` lua
-- Optional synthetic CAS refresh, Redis engine 7+, standard same-slot keys.
-- KEYS: lease, data. ARGV: token, expected entire envelope, replacement envelope.
-- Envelope: fixed 20-digit version|13-digit seen|13-digit hard|opaque payload.
local function parse(raw)
    if type(raw) ~= "string" or #raw > 8300 then return nil end
    local v,s,h,p = raw:match("^([^|]*)|([^|]*)|([^|]*)|(.*)$")
    if not v or #v ~= 20 or not v:match("^%d+$") or v == string.rep("0",20)
       or #s ~= 13 or not s:match("^%d+$") or #h ~= 13 or not h:match("^%d+$")
       or #p == 0 or #p > 8192 then return nil end
    local raw_h = h
    s,h = tonumber(s),tonumber(h)
    if h <= s or h > s+119000 then return nil end
    return {v=v, s=s, h=h, raw_h=raw_h, p=p}
end
if #KEYS ~= 2 or KEYS[1] == KEYS[2] or #ARGV ~= 3
   or #ARGV[1] ~= 32 or not ARGV[1]:match("^[0-9a-f]+$") then
    return "BAD_ARGUMENT"
end
local before, after = parse(ARGV[2]), parse(ARGV[3])
if not before or not after then return "BAD_ARGUMENT" end
if redis.call("GET",KEYS[1]) ~= ARGV[1] or redis.call("PTTL",KEYS[1]) <= 0 then
    return "LOST_LEASE"
end
local current = redis.call("GET",KEYS[2])
if not current or current ~= ARGV[2] or redis.call("PTTL",KEYS[2]) <= 0 then
    return "CHANGED_OR_MISSING"
end
local t = redis.call("TIME")
local now = tonumber(t[1])*1000 + math.floor(tonumber(t[2])/1000)
if before.s > now or before.h <= now then return "OLD_INELIGIBLE" end
if after.s > now or after.h <= now or after.s <= before.s then
    return "STALE_OBSERVATION"
end
if after.v < before.v or (after.v == before.v and after.p ~= before.p) then
    return "VERSION_CONFLICT"
end
if redis.call("SET",KEYS[2],ARGV[3],"XX","PXAT",after.raw_h) then
    return "REFRESHED"
end
return "CHANGED_OR_MISSING"
```

**Optional live wrapper:** Copy the Chapter 15 `release.lua` exactly; save as `live_refresh_lab.py` below. It uses Chapter 11 `ttl_connection.py` and Chapter 15 `stampede_lab.py`. Scope approval, sample data and confirmed ownership are mandatory. Only one disposable lease and one data key, with a fresh hash tag per run; no unbounded collection, real source, concurrent distributed load, or failover.

``` python
"""Optional sequential synthetic refresh CAS; exclusive disposable database."""
import uuid
from pathlib import Path
from ttl_connection import connect_approved
from stampede_lab import require

def run(client, refresh, release):
    run_id = uuid.uuid4().hex
    base = "tutorial:chapter16:{"+run_id+"}:"
    lock, data = base+"lease", base+"data"
    token = uuid.uuid4().hex
    owned_lock = owned_data = uncertain = False

    def now_ms():
        seconds, micros = client.time()
        return seconds*1000+micros//1000

    def envelope(version, observed):
        return f"{version:020d}|{observed:013d}|{observed+60000:013d}|synthetic"

    def confirmed_set(key, value, **options):
        result = client.set(key, value, nx=True, **options)
        require(result is True, "unique key confirmed")
        return True

    try:
        observed = now_ms()-2000
        old = envelope(1,observed)
        uncertain = True
        owned_data = confirmed_set(data,old,pxat=observed+60000)
        uncertain = False
        uncertain = True
        owned_lock = confirmed_set(lock,token,px=5000)
        uncertain = False

        fresh_seen = now_ms()
        new = envelope(1,fresh_seen)
        uncertain = True
        reply = client.eval(refresh,2,lock,data,token,old,new)
        require(reply == b"REFRESHED","successful conditional refresh")
        uncertain = False
        require(client.get(data) == new.encode(),"confirmed refreshed envelope")
        require(0 < client.pttl(data) <= 60000,"absolute freshness deadline")
        require(client.eval(refresh,2,lock,data,token,old,new) == b"CHANGED_OR_MISSING",
                "outdated expected envelope rejected")
        require(client.eval(refresh,2,lock,data,uuid.uuid4().hex,new,
                            envelope(2,fresh_seen)) == b"LOST_LEASE",
                "unowned refresh rejected")
        require(client.get(data) == new.encode(),"value preserved after rejection")
        print("Sequential refresh CAS observations passed")
    finally:
        failed = uncertain
        if owned_lock:
            try:
                if client.eval(release,1,lock,token) not in (0,1) or client.exists(lock):
                    failed = True
            except Exception:
                failed = True
        if owned_data:
            try:
                if client.unlink(data) not in (0,1) or client.exists(data):
                    failed = True
            except Exception:
                failed = True
        if failed:
            raise RuntimeError("uncertain result or cleanup; isolate disposable database")

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    client = connect_approved("DISPOSABLE REFRESH LAB")
    try:
        run(client,(root/"refresh.lua").read_text(),(root/"release.lua").read_text())
    finally:
        client.close()
```

A lost transport reply is ambiguous; the wrapper stops and cleans up only confirmed exclusive-run keys. If outcome or cleanup is uncertain, isolate the disposable database and escalate. A confirmed sequential reply does not establish production source consistency.

------------------------------------------------------------------------

## 53. Run the Refresh Lab

Offline: run the Chapter 15 prerequisite and the Chapter 16 simulation. Virtual-clock refresh tests (performed by the reviewer) demonstrate: non-due and cold candidates skipped; due hot entry refreshed on new source observation; repeated same-time attempts skip; old observed version rejected after local invalidation. Optional real Redis, only after exact disposable scope authorization:

``` bash
python live_refresh_lab.py
```

Expected output on a successful sequential run: `Sequential refresh CAS observations passed`. The wrapper checks a valid same-version new observation, unchanged result on outdated expected envelope and wrong lease, absolute deadline and exact cleanup. Reviewer ran only a mock client and Lua with mocked API; real Redis execution pending.

------------------------------------------------------------------------

# Part 32 --- Concurrent Refresh Test

## 54. Goal

The offline test synchronizes eight callers when a single synthetic entry is due. Exactly one refresh publishes; seven serialized rechecks report not-due. This proves only process-local modeled behavior. In live isolated acceptance, exercise distributed coordination, lease loss/expiry and ambiguous results with measured source caps. Do not start unbounded parallel refreshers; duplicate source work can still happen under Redis eviction or failover. Live concurrent acceptance deferred.

------------------------------------------------------------------------

# Part 33 --- Demand-Aware Refresh

## 55. Production Pattern

Refresh candidates qualify only by current demand, validated observation, due schedule, remaining deadline, authorization, current generation/representation, and admitted source work; no eligibility based on TTL alone. The local demo uses a supplied bounded demand score and virtual time; production must measure demand in a defined recent window, avoid high-cardinality telemetry, and reschedule/defer without unlimited backlog.

------------------------------------------------------------------------

# Part 34 --- Deployment Warming Lab

## 56. Simulate New Namespace

Simulate old and new namespaces using two independent bounded synthetic Cache objects with the same source Gate, not a shared real namespace wipe. Warm a selected new tier, validate usable reads plus freshness horizon and source headroom, then stage traffic conceptually. Track combined memory, source budget, old/new schema and event compatibility, rollback and retirement. Actual blue/green deployment/DR is a tabletop plan and deferred live acceptance.

------------------------------------------------------------------------

# Part 35 --- Failure Injection

## 57. Failure 1 --- Source Slowdown

The offline source accepts a timeout budget; a simulated delay above it raises a SourceFailure, which latches the warmer stop. The post-call budget in Gate is not enforcement of a real blocking driver timeout. Measure actual source latency, backend cancellation/ongoing work, queue and connection utilization in a separate staging test. Never raise concurrency to compensate automatically; live test deferred.

------------------------------------------------------------------------

## 58. Failure 2 --- Excessive Concurrency

Do not increase test concurrency arbitrarily. The offline implementation allows 1–8 workers and rejects invalid values; independent Gate caps active attempts within that. Test exhausted source slots and rate tokens with a mock, and observe rejection without starting extra calls. Any higher-concurrency live experiment needs source-owner-approved workload and abort thresholds. Deferred.

------------------------------------------------------------------------

## 59. Failure 3 --- No TTL Jitter

Compare synthetic observation deadlines when jitter=0 versus positive subtractive jitter; never extend a hard age. Keep source budgets while expiration distributions are tested. Do not create a synchronized TTL wave on real shared Redis. Exact distribution and live expiration storm testing remain deferred.

------------------------------------------------------------------------

## 60. Failure 4 --- Partial Warmer Crash

Offline: stop between bounded pages, preserve the same local cache and start a new approved run with the same validated candidate identity; confirmed valid entries skip. The demo's full repeat run skips 100 entries; partial restart and floor-retention cases are checked separately. This is not durability across a real process crash; restart using a durable progress manifest and retained authoritative version/event state where required. Live crash/restart testing deferred.

------------------------------------------------------------------------

## 61. Failure 5 --- Redis Write Failure

The local test makes cache population unavailable after the source returns. The warmer records failed, latches stop, and no entry is reported as successfully published. Real transport loss can be indeterminate: do not retry or overwrite blindly; reconcile by scope/ownership/observation or retire exclusive disposable lab. Live Redis write/connectivity failure pending.

------------------------------------------------------------------------

## 62. Failure 6 --- Source Errors

Simulated source fault or timeout latches background stop, returns failure and does not populate; no automatic retries. The Gate applies rate/concurrency/circuit budget; real retry policy must be bounded by attempts and total deadline and admit each retry. Do not cache failures as absence. Live source fault pending.

------------------------------------------------------------------------

## 63. Failure 7 --- Memory Pressure

The local cache has a bounded entry count (not byte-accurate memory); a full cache refuses a new publication and stops the background job. Live memory headroom, per-shard eviction, noeviction errors and module/replica costs require separate isolated capacity tests. Do not deliberately saturate production.

------------------------------------------------------------------------

## 64. Failure 8 --- Recovery Storm

Offline bounded batch and shared Gate tests verify local admission/rejection and refill; multi-process coordination, backlog and recovery ramp remain deferred. A recovery controller must reserve foreground/source capacity, expire old work and release only bounded pages with jittered restart and stop gates.

------------------------------------------------------------------------

## 65. Failure 9 --- Refresh Herd

The offline eight-caller single-flight test verifies one process only. The optional live sequential CAS guards an old expected value and wrong owner; no real parallel refresh or Redis fault was tested. A Redis lease may expire or fail over during source call; use atomic owner checks plus version/epoch policy, while preserving independent source limits even if duplicates occur.

------------------------------------------------------------------------

## 66. Failure 10 --- Bad Candidate List

Measure the proportion of distinct successful warm publications subsequently used before expiration/eviction, versus candidate source work and bytes displaced. Include a fixed synthetic cold list if needed; do not use real sensitive identifiers. Actual benefit and bad-candidate load profile remain deferred.

------------------------------------------------------------------------

# Part 36 --- Observability

## 67. Warmer Metrics

Record per-run/tier/cohort (bounded labels) candidate offered, attempted, admitted, confirmed published, eligible skipped, not due, rate/concurrency/circuit rejected, stopped, unknown and failed, superseded, incomplete/deferred counts, durations, active work and queue age. `Warmer.stats` is a local teaching counter and returned list can be partial, not a production telemetry exporter. Do not label raw keys or identities.

------------------------------------------------------------------------

## 68. Refresh Metrics

Track:

``` text
refresh_ahead_attempt_total
refresh_ahead_success_total
refresh_ahead_failure_total
refresh_lock_contention_total
refresh_duration_seconds
```

Report due/eligible candidates, source attempts/admissions, observation-age distribution, expiry/lease loss, contention, version/epoch conflicts, same-version revalidation, rejected/unknown publication and end-to-end latency. Separate successful refresh from mere source fetch. No raw payload, lease token, customer/patient labels.

------------------------------------------------------------------------

## 69. Cache Metrics

Track:

``` text
cache_hit_ratio
cache_miss_total
expired_keys
evictions
memory utilization
Redis latency
operations/sec
```

Distinguish fresh/approved stale/negative hits, misses, invalid/expired values, cache connection errors and rejection. Report per-shard memory/eviction, source cost and post-warm usable hit ratio; aggregate-only memory can hide shard pressure.

------------------------------------------------------------------------

## 70. Source Metrics

Track:

``` text
source QPS
source inflight
source p50/p95/p99 latency
source errors
source timeouts
source connection utilization
```

Include direct, demand, warm, refresh, retry/replay and all other source callers, actual backend in-flight (including timed-out requests), per-operation cost, burst/admission rejections, circuit state and owner thresholds. Monitor separately even if Redis is unavailable.

------------------------------------------------------------------------

# Part 37 --- Warming Effectiveness

## 71. Useful Measures

**Post-warm usable hit ratio:** contract-valid eligible hits / all eligible lookup requests (explicitly classify misses, errors, rejects and approved stale); compare matching cohorts and windows, not just key counts.

**Warm utility:** distinct confirmed warmed objects subsequently requested while still eligible / distinct confirmed warmed objects, over a stated window. Unrequested or expired-before-use objects contribute to the denominator; report unknown/incomplete estimates.

**Source cost per useful warm:** total warming source attempts or measured weighted cost / distinct useful warmed objects; include failed attempts and retries, do not divide by zero. Add demand-path latency, source headroom and displaced working-set impact, cost differences and readiness by mandatory tier. Offline 100 upfront calls replace 100 demand-path calls for one once-read cohort; total calls are unchanged.

------------------------------------------------------------------------

# Part 38 --- Alerting

## 72. Alert Conditions

Examples:

``` text
warming source QPS > budget
source p99 > threshold during warming
warming error rate > threshold
Redis memory > threshold
evictions rise during warm
warm completion stalls
post-warm hit ratio below target
refresh failures increase
```

Set threshold and observation window, separate warning from hard stop, latch on missing health evidence and hard budget breach, and document responsible source/application/DBRE owner. Avoid alerting based only on warmed key count or Redis CPU.

------------------------------------------------------------------------

# Part 39 --- Troubleshooting

## 73. Warming Is Too Slow

Check:

``` text
source latency
worker concurrency
rate limit
network
serialization
Redis latency
error/retry rate
candidate count
```

Do not immediately raise concurrency.

Check rate and admission rejection, page progress and deadline/observation validity, not just worker count. If duration exceeds freshness horizon, reduce candidate scope or redesign refresh/cutover; never extend age arbitrarily.

------------------------------------------------------------------------

## 74. Source Becomes Slow

``` text
reduce/pause warming
preserve normal application traffic
check source saturation
check connection usage
check query latency
resume gradually
```

Stop background first, retain independent foreground admission and observe actual backend drain. Resume only on verified health after reviewing partial/ambiguous results.

------------------------------------------------------------------------

## 75. Redis Memory Rises Too Quickly

Check:

``` text
candidate quality
value size
TTL
existing memory
evictions
working-set estimate
```

Reduce warming scope before simply adding more data.

Inspect per-shard skew, overlapping old/new generations, replica cost and memory overhead, not just logical payload. On full/noeviction error record failed write and abort; do not change eviction policy without planned approval.

------------------------------------------------------------------------

## 76. Hit Ratio Does Not Improve

Possible causes:

``` text
wrong objects warmed
traffic changed
key construction mismatch
namespace mismatch
keys expire too soon
evictions remove warmed keys
application bypasses expected cache path
```

Also check stale/invalid observation/epoch, source version mismatches and tenant/representation identity; probe only scoped approved keys, and validate representative read paths before routing traffic.

------------------------------------------------------------------------

## 77. Keys Expire Together Later

Cause:

``` text
warming assigned identical TTLs
```

Correct:

``` text
apply appropriate TTL jitter
```

Use subtractive jitter derived from source observation, not arbitrary TTL extension, and shared source admission; jitter does not solve one hot key or an overloaded warm rate.

------------------------------------------------------------------------

## 78. Refresh-Ahead Generates High Source Load

Check:

``` text
too many eligible keys
refresh threshold too large
no popularity filter
no coordination
scheduler synchronization
source budget absent
```

Check duplicate refresh after expiry/eviction/failover, old owner publication, foreground reserve, actual source attempts, expired backlog and read-path freshness. Scale down refresh eligibility before increasing source load.

------------------------------------------------------------------------

## 79. Warmer Restart Repeats Work

Check whether it verifies cache state before loading the source.

A restart-safe warmer should avoid unnecessary reload of valid objects.

Check confirmed progress evidence, scope/epoch, source version floor and minimum remaining freshness. A cache key's existence alone is not readiness, and uncertain prior writes cannot be counted as successes.

------------------------------------------------------------------------

# Part 40 --- Production Runbooks

## 80. Runbook --- Planned Cold Start

``` text
1. Identify required working set.
2. Rank candidates by priority.
3. Confirm Redis memory capacity.
4. Confirm source warming budget.
5. Set concurrency and rate limits.
6. Configure TTL jitter.
7. Warm Tier 0.
8. Validate source and Redis health.
9. Warm Tier 1.
10. Validate hit ratio.
11. Shift traffic gradually.
12. Continue lower-priority warming only while healthy.
13. Record completion metrics.
```

Source/app/DBRE owners approve numeric budgets and stop/rollback criteria first. Check mandatory tier validity through cutover, per-shard/headroom and bounded admission with representative traffic; pause on any hard gate and reconcile unknown outcomes.

------------------------------------------------------------------------

## 81. Runbook --- New Deployment Namespace

``` text
1. Confirm old/new key naming.
2. Estimate new working-set size.
3. Confirm temporary memory requirement.
4. Pre-warm critical new keys.
5. Validate key correctness.
6. Validate TTL distribution.
7. Validate source health.
8. Shift small traffic percentage.
9. Observe hit/miss ratio.
10. Increase traffic gradually.
11. Preserve rollback path.
12. Retire old namespace only under approved cleanup policy.
```

Keep both readable namespace generations invalidated consistently; verify rollback route/currency before shifting back. No unapproved bulk deletion, TTL extension or reuse of an old unvalidated epoch.

------------------------------------------------------------------------

## 82. Runbook --- DR / Regional Failover

``` text
1. Confirm Redis target availability.
2. Determine cache readiness.
3. Identify Tier 0/Tier 1 objects.
4. Confirm source capacity in recovery region.
5. Set conservative warming budget.
6. Warm critical objects.
7. Validate application path.
8. Introduce traffic gradually.
9. Continue demand-aware warming.
10. Monitor source and Redis.
11. Prevent retry/recovery storm.
12. Declare cache readiness only after acceptance thresholds pass.
```

Source authority, data residency and event/floor/epoch recovery must be verified before serving restored cache. Quarantine uncertain or regressed cache state; use approved authoritative fallback or reject within independent budgets; no assumption that failover preserved lease/version state.

------------------------------------------------------------------------

## 83. Runbook --- Source Degradation During Warm

``` text
1. Stop increasing warm rate.
2. Reduce concurrency/rate.
3. Measure source p95/p99.
4. Check errors/timeouts.
5. Preserve application headroom.
6. Pause warming if threshold breached.
7. Wait for stable recovery.
8. Resume at lower rate.
9. Ramp gradually.
10. document safe rate discovered.
```

Drop deadline-expired work, latch stop and wait for bounded admitted work to drain (actual backend may outlive local timeout). Review unknown outcomes and revalidate candidates; only resume with owner approval and measured headroom.

------------------------------------------------------------------------

## 84. Runbook --- Recovery Storm

``` text
1. Identify simultaneous warmers/retries.
2. Apply global source limit.
3. Jitter worker startup.
4. Prioritize critical candidates.
5. Drain backlog gradually.
6. Monitor source latency.
7. Monitor Redis latency/memory.
8. Stop ramp if source degrades.
9. Confirm stable hit-ratio recovery.
10. Correct startup coordination.
```

Use independently enforced fleet budget and foreground reserve; no synchronized retry or unlimited warm/replay backlog. Document staged rollback and stop if errors/freshness/saturation return.

------------------------------------------------------------------------

# Part 41 --- Capacity Review Template

## 85. Review Fields

``` text
Service:
Redis database:
Source:
Candidate count:
Tier 0 count:
Tier 1 count:
Estimated value size:
Expected working-set memory:
Redis available memory:
Normal source QPS:
Source sustainable QPS:
Reserved source headroom:
Approved warming QPS:
Approved warming concurrency:
Source p95:
Source p99:
Base TTL:
TTL jitter:
Refresh threshold:
Refresh candidate rule:
Expected warm duration:
Abort threshold:
Deployment warm plan:
DR warm plan:
Owner:
```

Add: source capacity by operation under degraded load, maximum instances/rolling surge, foreground/refresh/retry/replay allocations and burst; per-shard memory/replica/overlap and value-size distribution; candidate provenance/authorization, minimum ready horizon and hard deadline/clock uncertainty; checkpoint/epoch/unknown-result policy, tier gates, abort/reset owners and live acceptance evidence. Mark unavailable measurements as unknown, not defaults.

------------------------------------------------------------------------

# Part 42 --- Production Acceptance Checklist

## 86. Warming Design

-   [ ] Working set defined.
-   [ ] Candidate source documented.
-   [ ] Priority tiers defined.
-   [ ] Redis memory capacity reviewed.
-   [ ] Source sustainable capacity measured.
-   [ ] Warming QPS budget documented.
-   [ ] Warming concurrency bounded.
-   [ ] Rate limiting implemented where required.
-   [ ] TTL jitter defined.
-   [ ] Existing valid keys skipped safely.
-   [ ] Warmer restart is idempotent.
-   [ ] Failure/retry behavior bounded.
-   [ ] Abort thresholds defined.
-   [ ] Source health checked during warming.
-   [ ] Redis health checked during warming.
-   [ ] Post-warm hit-ratio target defined.
-   [ ] Deployment warming tested.
-   [ ] DR warming tested.
-   [ ] Recovery-storm controls tested.

- [ ] Fleet-wide attempts, burst, in-flight, queue depth and age verified including foreground, refresh, retries, rollout surge and source outage.
- [ ] Hard source-observation deadline and freshness horizon at cutover verified; policy for strict-authority reads and scoped identity documented.
- [ ] Mandatory Tier 0 gates, stop/reset ownership, unknown outcomes and source event/epoch reconciliation verified.
- [ ] Per-shard memory, replica/old-new overlap, useful-hit ratio and rollback tested; no offline result closes live acceptance.

------------------------------------------------------------------------

## 87. Refresh-Ahead Design

-   [ ] Refresh candidates are demand-aware.
-   [ ] Refresh threshold documented.
-   [ ] Refresh is single-flight/coordinated.
-   [ ] Refresh scheduling is not synchronized.
-   [ ] Source refresh budget documented.
-   [ ] Refresh failure behavior documented.
-   [ ] Existing value remains usable only where business semantics
    allow.
-   [ ] Refresh metrics and alerts exist.

- [ ] Same-key source load is bounded even on lease expiry, failover or eviction; owner and expected envelope checks are atomic, version/floor/epoch safeguards are separately proved.
- [ ] Same-version renewal requires a newer trusted observation and immutable payload; cold/missing keys use admitted miss path.
- [ ] Hard-deadline read/return, source cancellation, refresh rejection/ambiguous write and distributed recovery are validated with real engine/client.
- [ ] No direct SET bypass of the approved consistency protocol.

------------------------------------------------------------------------

# Knowledge Validation

## 88. Questions

You should be able to answer:

1.  What makes a cache operationally cold?
2.  Why is key count not enough to determine cache readiness?
3.  Why should you avoid warming every possible object?
4.  What is a cache working set?
5.  Which signals can identify high-value warming candidates?
6.  What is demand-driven warming?
7.  What is proactive warming?
8.  Why is a hybrid strategy often useful?
9.  How do you calculate a source warming budget?
10. What is the difference between rate and concurrency limiting?
11. Why must warmed keys use TTL distribution/jitter?
12. How can a successful warm create a future expiration incident?
13. What is refresh-ahead?
14. Why should refresh-ahead be demand-aware?
15. Why does refresh-ahead require single-flight coordination?
16. Why should refresh schedules use jitter?
17. What should be warmed before deployment traffic shifts?
18. How can blue/green namespaces reduce cold-start risk?
19. What cache concern belongs in a DR plan?
20. What is a recovery storm?
21. How can warming cause eviction thrash?
22. How do you estimate warming duration?
23. Which conditions should pause or abort warming?
24. Why should a warmer be idempotent?
25. Why check Redis before querying the source?
26. Which metrics prove warming is useful?
27. Why can hit ratio remain poor after warming?
28. How should source degradation change warming behavior?
29. Why is a huge warmed-key count not a success metric by itself?
30. What must pass before declaring cold-start readiness?

------------------------------------------------------------------------

# Part 43 --- Hands-On Acceptance

## 89. Lab Checklist

**Offline content-review evidence:** model compiled and executed (100 cold misses, 100 confirmed local publications, 100 post-warm hits with zero extra calls, 100 repeat-run skips), 84 additional Python offline/mock assertions and 77 Lua 5.4 mock Redis API assertions passed. No live engine, redis-py, TLS/ACL or real source connections were exercised. Lua mock execution is not Redis scripting runtime acceptance.

- [ ] Verify real approved disposable endpoint TLS/ACL and exact deployed engine/client compatibility.
- [ ] Complete optional sequential lease/CAS/cleanup exercise on exclusive database.
- [ ] Test actual shared source admission, distributed concurrent refresh, error/cancellation, memory and invalidation/failover/restore behavior in staging.
- [ ] Verify cold-start/blue-green/DR with measured capacity, critical readiness, stale policy and rollback.
- [ ] Complete production acceptance gates with source/app/DBRE ownership. Live gates remain open.

------------------------------------------------------------------------

# Part 44 --- Safe Cleanup

## 90. Discover Only Chapter Keys

Offline: no Redis keys were created; stop worker pool (context manager joins admitted calls), remove only the local example files you created if no longer needed. Optional live wrapper uniquely identifies its two keys with a new run hash tag; it does not discover or enumerate by prefix. Inspect only those exact keys in the exclusive approved database; do not expose values or tokens.

------------------------------------------------------------------------

## 91. Delete Exact Lab Keys

The wrapper uses compare-token release for its confirmed lease and exact UNLINK for the confirmed created data key, then verifies absence. If a response or cleanup is uncertain, isolate the exclusive disposable database, retain evidence and request administrator reconciliation or retirement. Never infer ownership from a prefix or delete unconfirmed keys. No SCAN-and-delete, KEYS *, FLUSHDB, FLUSHALL, or unscoped cleanup.

------------------------------------------------------------------------

# Part 45 --- Key Takeaways

## 92. Production Lessons

1.  Cache warming is a source-capacity exercise, not merely a Redis
    loading exercise.
2.  A cache can contain many keys and still be operationally cold.
3.  Warm the useful working set rather than the entire possible dataset.
4.  Prioritize critical and hot objects first.
5.  Bound both warming concurrency and warming rate.
6.  Preserve source headroom for normal application traffic.
7.  Add TTL jitter during warming so today's recovery does not schedule
    tomorrow's expiration storm.
8.  Refresh-ahead is most valuable for predictably hot objects.
9.  Refresh-ahead requires coordination to avoid refresh herds.
10. Demand-aware refresh avoids wasting source capacity on cold objects.
11. Deployment namespace changes require explicit cold-start planning.
12. DR readiness includes cache readiness.
13. Redis recovery can trigger a repopulation storm.
14. Warming must fit Redis memory without causing eviction thrash.
15. A warmer must be restart-safe and idempotent.
16. A warmer must have pause/abort thresholds.
17. Post-warm hit ratio matters more than total warmed-key count.
18. Source, Redis, and application metrics must be evaluated together.
19. Cold-cache and recovery behavior must be load tested before
    production.
20. The fastest safe warming rate is more important than the maximum
    possible warming rate.

21. A refresh lease and compare-and-set do not prove source currency or survive rollback: preserve version/epoch policy, hard deadline at return and independent source admission. Offline exercises establish modeled behavior only; production readiness requires separate measured live acceptance.

------------------------------------------------------------------------

# 93. References

Check the exact deployed Redis Software version, engine, database mode, client and command permissions. The listed architecture patterns are design starting points, not production acceptance. Official documentation:

- [Redis — Cache-aside](https://redis.io/docs/latest/develop/use-cases/cache-aside/)
- [Redis — Cache-aside with redis-py](https://redis.io/docs/latest/develop/use-cases/cache-aside/redis-py/)
- [Redis — Distributed locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/)
- [Redis — SET (NX, XX, PXAT)](https://redis.io/docs/latest/commands/set/)
- [Redis — GET](https://redis.io/docs/latest/commands/get/)
- [Redis — PTTL](https://redis.io/docs/latest/commands/pttl/)
- [Redis — TIME](https://redis.io/docs/latest/commands/time/)
- [Redis — Lua scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [Redis — Multi-key operations](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Redis — Key eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- [Redis — MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [Redis Software — Database memory limits](https://redis.io/docs/latest/operate/rs/databases/memory-performance/memory-limit/)
- [Redis Software — Observability](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [Redis — redis-py production usage](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [Redis — Replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- [Redis — Rate limiting](https://redis.io/docs/latest/develop/use-cases/rate-limiter/)
- [Python — concurrent.futures](https://docs.python.org/3.12/library/concurrent.futures.html)
- [Python — threading](https://docs.python.org/3.12/library/threading.html)
- [Redis — UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [Microsoft Azure Architecture Center — Cache-aside pattern](https://learn.microsoft.com/en-us/azure/architecture/patterns/cache-aside)
- [Microsoft Azure Architecture Center — Circuit Breaker](https://learn.microsoft.com/en-us/azure/architecture/patterns/circuit-breaker)
- [Redis Software — Eviction policy](https://redis.io/docs/latest/operate/rs/databases/memory-performance/eviction-policy/)

Offline tests and Lua mock results are not verification of the real Redis engine, distributed source/lease behavior, availability, capacity or recovery. Live acceptance remains pending.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 17 --- Redis Eviction Policies, Memory Pressure & Cache Survival Engineering](17-redis-eviction-policies-memory-pressure-cache-survival-engineering.md)**

Chapter 17 will cover:

-   `maxmemory`
-   eviction policy behavior
-   `noeviction`
-   `allkeys-*`
-   `volatile-*`
-   LRU/LFU concepts
-   TTL-aware eviction
-   memory headroom
-   hot vs. cold object survival
-   eviction storms
-   oversized values
-   fragmentation considerations
-   cache hit-ratio impact
-   failure injection
-   troubleshooting
-   production runbooks
-   observability
-   acceptance validation
