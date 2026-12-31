# Chapter 15 — Cache Stampede, Thundering Herd & Source Protection

[← Previous · 14](14-write-through-write-behind-read-through-patterns.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 16 →](16-cache-warming-refresh-ahead-cold-start-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 2 — Caching & Application Engineering\
**Level:** Intermediate → Production Cache Reliability Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Stampede reproduction, concurrent-load simulation,
synchronized-expiration analysis, TTL jitter, single-flight loader
locks, ownership-safe release, stale-while-revalidate, refresh-ahead,
source protection, failure injection, recovery storms, load testing,
troubleshooting, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Caching is not production-safe merely because normal requests are fast.

A production design must remain stable when:

``` text
a hot key expires
many keys expire together
the cache is cold
Redis is impaired
the source becomes slow
clients retry
a deployment changes the key namespace
traffic returns after an outage
```

The central engineering question is:

> When Redis cannot immediately satisfy a request, how much work is
> allowed to reach the authoritative source?

Chapter 14 introduced stampede risk while comparing read-through and
write patterns. This chapter makes source protection the primary
subject.

By the end, you should be able to:

-   Explain cache stampede and thundering-herd mechanics.
-   Quantify source amplification.
-   Identify synchronized-expiration risk.
-   Recognize hot-key regeneration risk.
-   Apply TTL jitter correctly.
-   Implement single-flight/request coalescing.
-   Design ownership-safe Redis loader locks.
-   Size lock TTLs against refresh latency.
-   Use bounded waiter behavior.
-   Design refresh-ahead.
-   Use stale-while-revalidate where business semantics permit it.
-   Apply negative caching carefully.
-   Prevent retry amplification.
-   Apply backoff and jitter.
-   Bound source concurrency.
-   Use rate limiting and circuit breaking as source-protection
    controls.
-   Plan cold-cache recovery and cache warming.
-   Prevent recovery storms.
-   Define observability and alerting.
-   Load-test cache-loss scenarios.
-   Troubleshoot and recover from stampede incidents.

------------------------------------------------------------------------

# 2. Core Production Principle

Redis reduces source traffic only while requests are actually absorbed
by the cache.

A design that normally produces:

``` text
20,000 application reads/sec
99% cache hit ratio
~200 source reads/sec
```

may expose the source to thousands of reads per second when the cache
becomes cold.

Therefore:

``` text
cache capacity
```

and:

``` text
source fallback capacity
```

are separate engineering concerns.

The source must be protected even when Redis is healthy but data is
missing.

**Scope and prerequisites:** This chapter uses synthetic data only. Read [Chapter 02](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md), [Chapter 12](12-cache-aside-pattern.md), [Chapter 13](13-cache-updates-invalidation-consistency.md) and [Chapter 14](14-write-through-write-behind-read-through-patterns.md). The offline lab is standard Python 3.10+; the optional separate live example targets an explicitly approved exclusive disposable standard Redis Software database (Redis engine 7+, approved redis-py 5.2+ with the Chapter 11 connection helper, verified TLS, scoped ACL and supported commands). It is not an Active-Active, cross-region, distributed fencing or source-consistency demonstration. No commands against production. The 200 QPS example assumes one source attempt per miss, no refresh/retry or negative-cache correction; it is not a capacity guarantee.

------------------------------------------------------------------------

# Part 1 --- Stampede Mechanics

## 3. Normal Cache-Aside Path

``` text
Application
   |
   v
Redis
   |
 hit
   |
   v
Return
```

On a miss:

``` text
Application
   |
   v
Redis
   |
 miss
   |
   v
Source
   |
   v
Populate Redis
   |
   v
Return
```

The danger appears when many callers enter the miss path together.

------------------------------------------------------------------------

## 4. Stampede Window

Suppose:

``` text
request rate = 5,000/sec
source latency = 500 ms
```

If a hot key expires, approximately 2,500 requests can arrive during one
500 ms regeneration window.

Without coordination, many may perform identical source work.

The 5,000 QPS must be for that same key; 2,500 is an arrival estimate assuming a roughly constant arrival rate and one 500 ms window, not a measured concurrent worker count. Queuing and source saturation may extend the window.

------------------------------------------------------------------------

## 5. Source Amplification

Normal:

``` text
1,000 callers
999 cache hits
1 source lookup
```

Stampede:

``` text
1,000 callers
many simultaneous misses
hundreds of source lookups
```

The additional source work is not new business demand.

It is duplicate regeneration work.

------------------------------------------------------------------------

# Part 2 --- Thundering Herd

## 6. Broader Meaning

A thundering herd occurs when many workers become runnable or retry the
same dependency at approximately the same time.

Examples:

``` text
cache expiration
service recovery
lock release
fixed-delay retries
connection restoration
scheduled refresh
batch start
```

A cache stampede is one important thundering-herd pattern.

------------------------------------------------------------------------

# Part 3 --- Synchronized Expiration

## 7. Identical TTL Population

If 100,000 keys are loaded together with:

``` redis
EX 300
```

they may become eligible for expiration in the same time region.

The resulting miss wave can transfer traffic to the source.

------------------------------------------------------------------------

## 8. Why Batch Population Is Risky

Common triggers:

``` text
cache warm job
deployment startup
nightly refresh
bulk import
namespace migration
mass invalidation
```

The write operation may look harmless.

The failure occurs one TTL later.

------------------------------------------------------------------------

# Part 4 --- Hot Keys

## 9. Hot-Key Regeneration

One key can create a stampede even when every other key has
well-distributed TTLs.

Examples:

``` text
global configuration
popular product
homepage payload
tenant metadata
shared reference data
```

------------------------------------------------------------------------

## 10. TTL Jitter Is Not Enough for One Hot Key

Jitter changes *when* the hot key expires.

It does not change how many requests arrive after it expires.

A hot key normally requires request coalescing, stale serving,
refresh-ahead, or another regeneration-control strategy.

------------------------------------------------------------------------

# Part 5 --- TTL Jitter

## 11. Formula

Start with the maximum allowed age from **source observation**, not the time of cache insertion. For a hard age of 300 seconds, subtract a uniform random amount between 0 and 60 seconds: the effective deadline is observation time + 240–300 seconds. At insertion, subtract elapsed observation age and leave margin for clock uncertainty and transport. If no budget remains, reject the fill. If refreshing before a hard deadline, keep the soft threshold no later than the jittered hard deadline.

Use bounded randomness per object/observation; spreading expiration is not a rate limiter. A uniform spread of 100,000 independent keys across 60 seconds is about 1,667 expirations/sec on average, not a peak guarantee.

------------------------------------------------------------------------

## 12. Design Guidance

Choose jitter using the freshness contract, key access distribution, expected fill cost, and measured source headroom. Never extend the hard age to spread expirations. For values that must expire at a fixed business instant, jitter only the earlier refresh schedule (if allowed); do not extend that instant. Distinguish a scheduled TTL from eviction and logical source-age validation on reads.

------------------------------------------------------------------------

# Part 6 --- Single Flight / Request Coalescing

## 13. Goal

Coalesce concurrent callers for the identical authorized logical object, tenant, and representation. A local single-flight lock only coordinates callers within one process; fleet-wide coordination needs an appropriate distributed lease or another shared mechanism. Even a distributed lease on asynchronously replicated Redis can admit duplicate work during expiry, eviction, pause or failover. Keep source admission independent of it.

------------------------------------------------------------------------

## 14. Desired Flow

Read and validate cache; on miss, enter bounded coalescing, recheck cache, then acquire/confirm the scoped lease if needed. The owner rechecks again after acquisition, admits a bounded source attempt, validates the observation and conditionally publishes only while ownership is valid. Waiters recheck the cache with a bounded jittered wait or return an approved stale value/controlled error. Do not let each timed-out waiter become a new unrestricted source loader.

------------------------------------------------------------------------

# Part 7 --- Loader Lock Design

## 15. Acquisition

Use one cryptographically random token per attempt, e.g. Python uuid.uuid4().hex, a scoped key and an atomic SET with NX and PX. The command is schematic (do not type placeholders into a real endpoint).

``` redis
SET <lease-key> <unique-32-hex-token> NX PX <lease-ms>
```

Only a confirmed OK grants permission to proceed. A null reply means contention; a transport error or timeout is ambiguous, not permission to load. Disable blind retries on ambiguous writes, stop/reconcile or let the lease expire. TTL ensures eventual escape from a dead owner, not guaranteed exclusivity during failover. Use the same entity/run hash tag for its data and lease in a standard single-primary database, not one shared global tag. Validate supported engine and endpoint semantics.

------------------------------------------------------------------------

## 16. Ownership-Safe Release

An old owner must never issue unconditional DEL on a lease that may have expired and been acquired by a successor. Save as `release.lua` for the optional sequential lab. See [Redis distributed lock safety](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/) for the ownership rule; this version uses explicit token validation and early return.

``` lua
if #KEYS ~= 1 or #ARGV ~= 1 or #ARGV[1] ~= 32
   or not ARGV[1]:match("^[0-9a-f]+$") then
    return redis.error_reply("invalid lease release")
end
local leaseKey = KEYS[1]
local expectedOwner = ARGV[1]
local observedOwner = redis.call("GET", leaseKey)
if observedOwner ~= expectedOwner then
    return 0
end
return redis.call("DEL", leaseKey)
```

A return of 1 means the matching lease was removed; 0 means absent or no longer owned. A timeout is indeterminate; do not assume success or delete another token. Redis scripts execute atomically on the executing server, not as a rollback transaction or a cross-system durability guarantee.

------------------------------------------------------------------------

## 17. Double Check

After acquisition, recheck the cache and skip loading if a valid value is already present. Validate remaining request/lease budgets before source admission. An expired loader may still finish source work; compare ownership and publish in one atomic script, not a separate GET and SET. Below is a **miss-fill only** example (save as `publish.lua`); it refuses to overwrite existing data. Both keys must be explicitly passed in the same hash slot. The synthetic maximum age is 120 seconds with a 1-second reserve, not a universal TTL.

``` lua
-- Only for an authorized, validated miss-fill. Redis engine 7+ teaching model.
-- KEYS: lease key, data key, same scoped hash slot
-- ARGV: token, observed_ms, absolute_deadline_ms, bounded validated payload
local function ms(s)
    return type(s) == "string" and #s == 13 and s:match("^%d+$")
end
if #KEYS ~= 2 or KEYS[1] == KEYS[2] or #ARGV ~= 4
   or #ARGV[1] ~= 32 or not ARGV[1]:match("^[0-9a-f]+$")
   or not ms(ARGV[2]) or not ms(ARGV[3]) or #ARGV[4] == 0 or #ARGV[4] > 8192 then
    return "BAD_ARGUMENT"
end
if redis.call("GET", KEYS[1]) ~= ARGV[1] or redis.call("PTTL", KEYS[1]) <= 0 then
    return "LOST_LEASE"
end
local t = redis.call("TIME")
local now = tonumber(t[1])*1000 + math.floor(tonumber(t[2])/1000)
local observed, deadline = tonumber(ARGV[2]), tonumber(ARGV[3])
if observed > now or deadline <= now or deadline <= observed
   or deadline > observed + 119000 then
    return "STALE_OBSERVATION"
end
if redis.call("SET", KEYS[2], ARGV[4], "NX", "PXAT", ARGV[3]) then
    return "FILLED"
end
return "ALREADY_PRESENT"
```

The caller validates the payload and its source observation separately before execution. Use server-compatible epoch milliseconds, measured clock uncertainty and conservative deadlines; the live example uses Redis TIME only for synthetic observation. Production readers also validate an absolute source-age envelope, authorization, representation and version before returning. A successful fill is not proof of source currency. This script does not implement refresh overwrites, source-generation fencing, eviction/failover recovery or authorization. See Chapter 13 for version/epoch concerns; if strict currency is required, consult the authority. A lost lease, rejected fill, or ambiguous script response must not be treated as success; reconsider the remaining request budget and reconcile via a valid read or controlled rejection.

------------------------------------------------------------------------

# Part 8 --- Lock TTL Engineering

## 18. Inputs

Measure source and serialization latency, network/cache-write time, scheduler pauses and deadline margin under peak load. Choose a finite lease aligned with the bounded request/source timeout and measured end-to-end regeneration; check remaining validity before starting expensive work. A p99 measurement is not a bound. A lease's remaining lifetime can change between commands; the publishing script checks it again.

------------------------------------------------------------------------

## 19. Too Short

If the lock expires before regeneration completes:

``` text
worker A still loading
lock expires
worker B obtains lock
worker B also loads
```

Duplicate source work returns.

Ownership-checked publishing prevents a superseded token from overwriting data on the executing primary in the demonstrated case. It cannot undo an already-issued source call or establish distributed consensus, so duplicate source work must remain within the shared budget.

------------------------------------------------------------------------

## 20. Too Long

A very long TTL delays recovery when the owner dies.

Treat the lock as a bounded lease, not permanent ownership.

Avoid indefinite renewal. Any justified renewal needs atomic token comparison, finite maximum lifetime and explicit handling of ambiguous replies; the lab does not renew leases.

------------------------------------------------------------------------

# Part 9 --- Waiter Behavior

## 21. Do Not Wait Forever

Bound the total end-to-end deadline, waiter count and poll attempts; use small jittered waits limited by remaining time. Return permitted stale data or controlled overload/error when the budget expires. Avoid open-ended queues, sequential retry multiplication and source bypass on timeout. Local waiters may also be rejected immediately to protect threads.

------------------------------------------------------------------------

# Part 10 --- Refresh-Ahead

## 22. Concept

Refresh a hot object before hard expiration.

``` text
fresh
 |
refresh threshold reached
 |
one worker refreshes
 |
old value remains available
```

Refresh-ahead reduces the probability that user requests encounter a
fully missing hot key.

Separate refresh-ahead admission from demand, but charge both against the same total source budget. Publish a validated refresh using version/epoch checks where required; the miss-fill NX script in Section 17 does not overwrite an existing entry.

------------------------------------------------------------------------

## 23. Candidate Selection

Refresh-ahead is useful when:

``` text
key is predictably hot
source regeneration is expensive
freshness window is known
refresh cost is acceptable
```

Do not continuously refresh cold data merely because it exists.

------------------------------------------------------------------------

# Part 11 --- Stale-While-Revalidate

## 24. Soft and Hard Expiration

Define soft and hard deadlines from source observation. Before soft: fresh; from soft until strictly before hard: stale only if explicitly permitted and refresh is admitted asynchronously (old value does not block on refresh). At or beyond hard: never serve that value, even when Redis still stores it or the dependency is unavailable. Revalidate at the point of return. Redis TTL alone cannot certify source currency. Chapter 15's offline lab uses a shared local monotonic clock; distributed implementations require a trustworthy observation clock and skew allowance.

------------------------------------------------------------------------

## 25. Business Constraint

Stale serving is a business-data decision, not merely a Redis
optimization.

Do not serve stale values when current state is required for
authorization, safety, financial correctness, or another strict
contract.

Default stale serving off. In healthcare, permissions, clinician-critical state, or sensitive patient-facing decisions require a documented authoritative-read contract; 'read heavy' alone is not a stale-serving approval.

------------------------------------------------------------------------

# Part 12 --- Negative Caching

## 26. Repeated Not-Found Requests

Cache a typed not-found result only when the authorized source positively confirms absence for that scope. Use an explicit negative representation and short observation-based deadline; don't cache timeouts, authentication/authorization failures, malformed data or transient dependency errors as not-found.

------------------------------------------------------------------------

## 27. Risk

A long negative TTL can hide a newly created object.

Use shorter TTLs and explicit invalidation where required.

Account for create/restore events, tenant and authorization scope, and cardinality of arbitrary missing keys. Bound negative entry volume; apply source and ingress limits.

------------------------------------------------------------------------

# Part 13 --- Retry Amplification

## 28. Failure Multiplier

1,000 initial source attempts plus three immediate retries per failed attempt can reach 4,000 attempts total. Multiple retrying tiers multiply (e.g., four attempts at each of two layers can produce sixteen downstream attempts per original call). Count original attempts and retries separately; admission applies to all attempts.

------------------------------------------------------------------------

## 29. Backoff and Jitter

Use one responsible retry layer, finite total deadline and attempt budget, exponential capped full jitter (random delay between zero and the capped exponential value), only retry eligible transient outcomes, and charge every retry against the same source admission budget. Do not retry ambiguous mutations without idempotency/reconciliation. The teaching simulation intentionally makes no automatic retries.

------------------------------------------------------------------------

# Part 14 --- Source Concurrency Protection

## 30. Per-Key Lock Limitation

A per-key lock reduces same-key duplication under its assumptions, but does not control many unique misses, duplicate loaders on lease loss or refresh/warm traffic. Shared source admission must remain effective even if Redis is unavailable.

------------------------------------------------------------------------

## 31. Global/Per-Service Limits

Combine nonblocking/bounded concurrency admission, a rate limiter with explicit burst size, and a breaker. Separate priority/tenant quotas within the total source budget. A local gate only bounds one process: budget against maximum simultaneous replicas including rolling surge, warm jobs and other callers or use an independent fleet-level admission mechanism. Bound queues and deadlines; rejection is preferable to creating an unlimited waiting backlog.

------------------------------------------------------------------------

# Part 15 --- Rate Limiting

## 32. Purpose

Rate limiting answers:

> How much fallback traffic may enter the source during a degraded cache
> state?

Limits can be:

``` text
per service
per tenant
per source
per operation
per priority class
```

Rate (attempts/sec) and concurrency (in-flight attempts) are different limits. A token bucket permits its configured initial burst and refill; choose burst using measured source capacity. A source attempt that times out may still execute on the backend; driver cancellation/timeout behavior and actual source in-flight metrics must be verified.

------------------------------------------------------------------------

# Part 16 --- Circuit Breakers

## 33. Purpose

When the source is already failing, repeatedly sending regeneration
traffic can worsen recovery.

A circuit breaker can temporarily stop or sharply reduce calls after a
failure threshold.

------------------------------------------------------------------------

## 34. States

Closed admits calls within rate/concurrency limits. After failure threshold, open rejects calls for a finite cooldown. Half-open admits a bounded probe (one in the process-local example); success closes, failure reopens. Ignore old in-flight completion for a newer circuit generation. Calibrate failures, probe budget, cooldown, admission/failure telemetry and manual recovery procedures. The lab is a consecutive-completion failure-count model, not a general-purpose production breaker.

------------------------------------------------------------------------

# Part 17 --- Redis Failure Fallback

## 35. Dangerous Design

``` text
Redis error
   |
   v
unlimited source fallback
```

A Redis incident can become a database incident.

------------------------------------------------------------------------

## 36. Controlled Degradation

Depending on workload semantics:

``` text
bounded source fallback
local cache
bounded stale data
rate limiting
circuit breaking
optional-feature disablement
controlled error
```

Fail closed by default for cache errors; allow bounded fallback only behind explicit policy and the same source gate that covers misses, background refresh and warmers. Do not implement a Redis-dependent sole protection control for Redis failure.

------------------------------------------------------------------------

# Part 18 --- Cold Cache

## 37. Causes

``` text
new deployment namespace
cache flush
database recreation
migration
major invalidation
new region
disaster recovery
```

Cold-cache behavior must be capacity-tested.

------------------------------------------------------------------------

# Part 19 --- Cache Warming

## 38. Controlled Warming

Prefer:

``` text
prioritize hottest objects
limit source concurrency
measure source latency
ramp gradually
stop when source degrades
```

Do not warm the entire keyspace at unlimited speed.

Use admitted, measurable work with a kill switch, separate low-priority quota within the aggregate budget, gradual ramps, freshness-preserving subtractive jitter and stop criteria. See Chapter 16.

------------------------------------------------------------------------

# Part 20 --- Recovery Storm

## 39. Failure Pattern

``` text
Redis/source unavailable
requests accumulate/retry
dependency returns
all callers retry
dependency fails again
```

Recovery traffic can be more dangerous than the original failure.

------------------------------------------------------------------------

## 40. Recovery Controls

Use:

``` text
jitter
rate limits
gradual concurrency ramp
circuit-breaker half-open probes
priority
bounded backlog drain
```

Drop expired work instead of replaying it, cap queue depth and age and gradually allocate spare capacity. A successful probe is not approval to reopen all traffic instantly.

------------------------------------------------------------------------

# Part 21 --- Source Capacity Model

## 41. Required Inputs

``` text
peak application reads/sec
normal cache hit ratio
degraded cache hit ratio
source sustainable reads/sec
source burst capacity
source p95/p99 latency
maximum cache-fill concurrency
retry policy
number of application instances
```

Also account for traffic per key/tenant, distinct cold misses, retry and background rate, source cost by operation, maximum deployment surge, burst tolerance, capacity under source degradation and in-flight work that survives client timeout.

------------------------------------------------------------------------

## 42. Fallback Calculation

For a first approximation, 20,000 app reads/sec × 1% misses = 200 miss requests/sec; at 50% misses = 10,000. With one source attempt per miss and no other load, these are potential fallback QPS, not actual admitted attempts. More generally estimate foreground distinct regeneration demand after coalescing, multiply by mean attempts per regeneration, add direct/refresh/warming/replay attempts, then constrain aggregate admissions. If 2,000 QPS is measured sustainable source capacity, 10,000 miss requests/sec cannot all be sent through. For approximate steady-state in-flight work use QPS × mean service time (Little's Law, same cohort), not p99 × QPS as a guaranteed concurrency bound.

------------------------------------------------------------------------

# Part 22 --- Protection Budget

## 43. Define It Explicitly

Illustrative measured budget: 2,000 source QPS sustainable − 500 direct QPS − 500 QPS reserved headroom = 1,000 cache-fill attempts/sec (including retries, refresh and warming). With 20 maximum simultaneous app replicas, an equal local allocation is at most 50 attempts/sec each **before** subtracting any non-app worker share; burst limits must be budgeted separately. If mean source service time is 0.1 sec, 1,000 attempts/sec implies roughly 100 in-flight cache attempts in steady state; use an independently measured safe concurrency limit and load-test under degraded latency. Set numerical stop conditions, owners, priority/tenant allocations, deadlines and rollback/kill switch; revise when source capacity changes.

------------------------------------------------------------------------

# Part 23 --- Observability Model

## 44. Cache Metrics

Track total eligible cache lookups with mutually distinguished fresh hit, approved stale hit, confirmed negative hit, missing, invalid/expired, and Redis error; report fresh/usable hit ratios with explicit denominator. Track fill attempts/results, hard-age rejects, observation age, refresh admitted/rejected/error, evictions and expiry. Treat error and miss differently; do not label raw keys, tokens, values or patient/tenant identifiers as metrics.

------------------------------------------------------------------------

## 45. Coordination Metrics

``` text
loader_lock_acquired_total
loader_lock_contended_total
loader_wait_seconds
loader_wait_timeout_total
refresh_inflight
```

Include ambiguous acquisition/fill/release, expired lease, lost ownership, coalesced waiters and rejection counts. Distinguish local and distributed coordination; alert on wait latency relative to request deadlines, not lock contention alone.

------------------------------------------------------------------------

## 46. Source Metrics

``` text
source_request_total
source_latency
source_error_total
source_timeout_total
source_inflight
source_rate_limited_total
circuit_breaker_state
```

Record attempted/admitted/rejected operations and retries by bounded category, actual backend in-flight, timeout/cancellation, refresh/warm traffic, token-bucket budget and breaker transitions. Report rates, latency distributions and saturation with same time windows.

------------------------------------------------------------------------

# Part 24 --- Alerting

## 47. Useful Correlations

Alerting should detect combinations such as:

``` text
cache hit ratio down
+
source QPS up
+
source latency up
```

or:

``` text
lock contention up
+
refresh latency up
```

Do not alert only on Redis CPU.

------------------------------------------------------------------------

# Part 25 --- Source Amplification Ratio

## 48. Concept

For one defined cohort, compare actual foreground source attempts attributable to initial miss requests / number of initial eligible miss requests; exclude refresh/warming or report these separately, include retries in the numerator. If all 100 initial misses are admitted and complete a same-key burst, 100 attempts versus 1 attempt gives 1.0 versus 0.01. A low ratio may instead mean rejection, so report successful callers, errors, deadline violations and stale responses with it. Compare like-for-like workload/time windows; do not divide by zero.

------------------------------------------------------------------------

# Part 26 --- Hands-On Lab --- Reproduce and Prevent a Cache Stampede

## 49. Lab Objectives

Reproduce same-key miss amplification without network traffic, compare process-local single-flight, exercise absolute freshness, rate/concurrency and breaker admission. Understand async refresh, degraded fallback and lease loss. There are two separate exercises: executable offline simulation, and optional sequential live lease example. Neither constitutes a production benchmark or distributed source-consistency proof.

## 50. Prerequisites

Offline: Python 3.10+ standard library, local temporary directory. No network, Redis, source credentials, third-party dependency or real business data. Save the files from Sections 16, 17, 52 and 61 in one directory if performing both exercises. For the optional live exercise, use the verified TLS and disposable-scope `ttl_connection.py` helper from [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md); do not relax authentication, CA/hostname checks or scope approval. Confirm Redis engine 7+, approved redis-py 5.2+ (same helper requirements), supported commands, ACL for the exact namespace and single-slot script behavior with the administrator. Use an exclusive disposable standard proxied database, no customer data or concurrent users. No actual production failover or cluster changes.

## 51. Verify Connectivity

Offline needs no connectivity. For live exercise the helper performs authenticated verified-TLS PING/connectivity checks with operator identity confirmation and requires the operator's exact scope confirmation. Verify expected database identity independently before mutation. Do not use password-bearing shell commands, default localhost, unverified TLS, admin credentials or automatic failover/retry. Stop on any unexpected reply, scope, connection or ACL failure.

## 52. Create the Stampede Lab

Save this dependency-free simulation as `stampede_lab.py`. It contains an intentionally unprotected **local-only** baseline and a protected model. The gate shares process-local admission across demand and refresh; striped locks use finite waits; refresh slots and cache size are bounded. The source honors a simulated timeout; a post-call elapsed-time check cannot enforce a real driver timeout or cancel backend work. No source version/epoch, distributed lease or actual Redis client is implemented by this file.

``` python
"""Offline model only: no Redis, network, customer data or production load."""
import random
import re
import threading
import time
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

class Rejected(Exception): pass
class SourceFailure(Exception): pass
class CacheUnavailable(Exception): pass

def require(ok, label):
    if not ok:
        raise RuntimeError("lab check failed: " + label)

class Gate:
    """Shared process-local source admission; no queue or automatic retry."""
    def __init__(self, concurrency, rate, burst, threshold=2, cooldown=1.0,
                 clock=time.monotonic):
        if any(type(n) is not int or n <= 0 for n in
               (concurrency, rate, burst, threshold)) or not 0 < cooldown <= 60:
            raise ValueError("positive bounded gate parameters required")
        self.slots = threading.BoundedSemaphore(concurrency)
        self.lock, self.metrics = threading.Lock(), Counter()
        self.rate, self.burst, self.tokens = rate, burst, float(burst)
        self.clock, self.last = clock, clock()
        self.threshold, self.cooldown = threshold, cooldown
        self.state, self.failures = "CLOSED", 0
        self.generation, self.until = 0, 0.0

    def admit(self):
        if not self.slots.acquire(blocking=False):
            with self.lock:
                self.metrics["concurrency_rejected"] += 1
            raise Rejected("source concurrency budget")
        try:
            with self.lock:
                now = self.clock()
                if self.state == "HALF_OPEN" or (self.state == "OPEN" and now < self.until):
                    self.metrics["circuit_rejected"] += 1
                    raise Rejected("source circuit")
                self.tokens = min(self.burst, self.tokens + max(0, now-self.last)*self.rate)
                self.last = now
                if self.tokens < 1:
                    self.metrics["rate_rejected"] += 1
                    raise Rejected("source rate budget")
                self.tokens -= 1
                probe = self.state == "OPEN"
                if probe:
                    self.state = "HALF_OPEN"
                self.metrics["admitted"] += 1
                return self.generation, probe
        except BaseException:
            self.slots.release()
            raise

    def finish(self, ticket, success):
        try:
            with self.lock:
                self.metrics["source_success" if success else "source_error"] += 1
                generation, probe = ticket
                if generation != self.generation:
                    return  # old completion cannot close a newer open circuit
                if success:
                    self.failures = 0
                    if probe:
                        self.state = "CLOSED"
                else:
                    self.failures += 1
                    if probe or self.failures >= self.threshold:
                        self.state = "OPEN"
                        self.until = self.clock() + self.cooldown
                        self.generation += 1
        finally:
            self.slots.release()

    def call(self, source, key, timeout):
        if not 0 < timeout <= 5:
            raise Rejected("source request deadline")
        ticket = self.admit()
        success = False
        start = self.clock()
        try:
            result = source(key, timeout=timeout)
            if self.clock()-start >= timeout:
                raise SourceFailure("source exceeded timeout budget")
            success = True
            return result
        finally:
            self.finish(ticket, success)

@dataclass(frozen=True)
class Snapshot:
    key: str
    value: str
    observed: float  # shared local monotonic clock in this simulation

@dataclass(frozen=True)
class Entry:
    snapshot: Snapshot
    soft: float
    hard: float

class MemoryCache:
    """Thread-safe, bounded synthetic entries, not Redis."""
    def __init__(self, clock=time.monotonic, max_entries=128):
        self.clock, self.max_entries = clock, max_entries
        self.data, self.lock = {}, threading.Lock()
        self.down = False

    def get(self, key):
        with self.lock:
            if self.down:
                raise CacheUnavailable("simulated cache unavailable")
            item = self.data.get(key)
            if item and self.clock() >= item.hard:
                self.data.pop(key, None)
                return None
            return item

    def put(self, key, item):
        with self.lock:
            if self.down:
                raise CacheUnavailable("simulated population error")
            if self.clock() >= item.hard:
                raise SourceFailure("expired observation")
            if key not in self.data and len(self.data) >= self.max_entries:
                raise CacheUnavailable("synthetic cache full")
            self.data[key] = item

class Protected:
    """One process, fixed striped locks, bounded async refresh admission."""
    def __init__(self, cache, source, gate, *, soft=0.2, hard=1.0, jitter=0.05,
                 workers=2, fallback=False, clock=time.monotonic, cooldown=0.1):
        if not 0 < soft <= hard-jitter <= hard <= 120 or not 0 <= jitter < hard:
            raise ValueError("invalid soft/hard/jitter policy")
        if type(workers) is not int or not 1 <= workers <= 8 or not 0 < cooldown <= 10:
            raise ValueError("invalid refresh bounds")
        self.cache, self.source, self.gate, self.clock = cache, source, gate, clock
        self.soft, self.hard, self.jitter = soft, hard, jitter
        self.fallback, self.cooldown = fallback, cooldown
        self.stripes = [threading.Lock() for _ in range(64)]
        self.control = threading.Lock()
        self.inflight = set()
        self.next_refresh = [0.0]*64
        self.metrics = Counter()
        self.background_slots = threading.BoundedSemaphore(workers)
        self.pool = ThreadPoolExecutor(max_workers=workers)

    def count(self, label):
        with self.control:
            self.metrics[label] += 1

    def state(self, key, item):
        if item is None:
            return "missing"
        if not isinstance(item, Entry) or not isinstance(item.snapshot, Snapshot):
            return "invalid"
        seen, now = item.snapshot.observed, self.clock()
        if (item.snapshot.key != key or not isinstance(item.snapshot.value, str)
            or not 0 <= now-seen or not seen < item.soft <= item.hard <= seen+self.hard
            or now >= item.hard):
            return "invalid"
        return "fresh" if now < item.soft else "stale"

    def load(self, key, deadline, fill=True):
        remaining = deadline-self.clock()
        snap = self.gate.call(self.source, key, remaining)
        if (not isinstance(snap, Snapshot) or snap.key != key
                or not isinstance(snap.value, str) or len(snap.value) > 256):
            raise SourceFailure("invalid source snapshot")
        now = self.clock()
        hard = snap.observed+self.hard-random.uniform(0, self.jitter)
        soft = min(snap.observed+self.soft, hard)
        if not snap.observed <= now < soft or now >= deadline:
            raise SourceFailure("expired source observation/request")
        entry = Entry(snap, soft, hard)
        if fill:
            try:
                self.cache.put(key, entry)
            except CacheUnavailable:
                self.count("population_error")
        if self.clock() >= min(soft, deadline):
            raise Rejected("observation/request deadline")
        return snap.value

    def schedule(self, key):
        idx = hash(key) % len(self.stripes)
        with self.control:
            if (key in self.inflight or self.clock() < self.next_refresh[idx]
                    or not self.background_slots.acquire(blocking=False)):
                self.metrics["refresh_not_admitted"] += 1
                return
            self.inflight.add(key)
        def refresh():
            stripe = self.stripes[idx]
            locked = False
            try:
                locked = stripe.acquire(blocking=False)
                if not locked:
                    self.count("refresh_contended")
                    return
                item = self.cache.get(key)
                if self.state(key, item) == "stale":
                    self.load(key, self.clock()+0.5)
                    self.count("refresh_success")
            except Exception:
                self.count("refresh_failed")
            finally:
                if locked:
                    stripe.release()
                with self.control:
                    self.inflight.discard(key)
                    self.next_refresh[idx] = self.clock()+self.cooldown
                self.background_slots.release()
        try:
            self.pool.submit(refresh)
        except RuntimeError:
            with self.control:
                self.inflight.discard(key)
                self.next_refresh[idx] = self.clock()+self.cooldown
            self.background_slots.release()
            self.count("refresh_failed")

    def get(self, key, *, allow_stale=False, budget=0.8):
        if not isinstance(key, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", key):
            raise ValueError("expected synthetic opaque key")
        if not 0 < budget <= 5:
            raise ValueError("bounded request budget required")
        end = self.clock()+budget
        try:
            item = self.cache.get(key)
        except CacheUnavailable:
            self.count("initial_cache_error")
            if not self.fallback:
                raise
            return self.load(key, end, fill=False)
        state = self.state(key, item)
        self.count("initial_" + state)
        if state == "fresh" and self.clock() < min(item.soft, end):
            return item.snapshot.value
        if state == "stale" and allow_stale:
            self.schedule(key)
            if self.clock() < min(item.hard, end):
                self.count("stale_served")
                return item.snapshot.value
        stripe = self.stripes[hash(key) % len(self.stripes)]
        if not stripe.acquire(timeout=min(0.25, max(0, end-self.clock()))):
            self.count("wait_rejected")
            raise Rejected("bounded stripe wait")
        try:
            if self.clock() >= end:
                raise Rejected("request deadline")
            try:
                item = self.cache.get(key)
            except CacheUnavailable:
                self.count("recheck_cache_error")
                if not self.fallback:
                    raise
                return self.load(key, end, fill=False)
            if self.state(key, item) == "fresh" and self.clock() < min(item.soft, end):
                self.count("recheck_hit")
                return item.snapshot.value
            return self.load(key, end)
        finally:
            stripe.release()

    def close(self):
        self.pool.shutdown(wait=True)

class SimulatedSource:
    def __init__(self, delay=0.05, clock=time.monotonic):
        self.delay, self.clock = delay, clock
        self.lock, self.calls, self.inflight, self.peak = threading.Lock(), 0, 0, 0
        self.fail = False

    def __call__(self, key, *, timeout):
        with self.lock:
            self.calls += 1
            self.inflight += 1
            self.peak = max(self.peak, self.inflight)
            seen, fail = self.clock(), self.fail
        try:
            if fail or self.delay >= timeout:
                raise SourceFailure("simulated source failure/timeout")
            time.sleep(self.delay)
            return Snapshot(key, "synthetic-value", seen)
        finally:
            with self.lock:
                self.inflight -= 1

def offline_demo():
    workers = 8
    source = SimulatedSource()
    barrier = threading.Barrier(workers, timeout=2)
    cache = MemoryCache()
    def naive(_):
        require(cache.get("hot") is None, "synchronized cold miss")
        barrier.wait()
        return source("hot", timeout=0.5)  # offline comparison only
    with ThreadPoolExecutor(max_workers=workers) as pool:
        list(pool.map(naive, range(workers)))
    require(source.calls == workers, "naive source amplification")
    source = SimulatedSource()
    app = Protected(MemoryCache(), source, Gate(2, 100, 8), soft=0.8, hard=2)
    barrier = threading.Barrier(workers, timeout=2)
    try:
        def protected(_):
            barrier.wait()
            return app.get("hot")
        with ThreadPoolExecutor(max_workers=workers) as pool:
            results = list(pool.map(protected, range(workers)))
        require(len(results) == workers and source.calls == 1, "local single-flight")
        print("Hot-key burst: 8 naive source calls vs 1 coalesced call")
    finally:
        app.close()

    tick = [100.0]
    clock = lambda: tick[0]
    cache = MemoryCache(clock)
    source = SimulatedSource(delay=0, clock=clock)
    gate = Gate(1, 2, 1, threshold=1, cooldown=1, clock=clock)
    app = Protected(cache, source, gate, soft=1, hard=3, jitter=0.5, clock=clock)
    try:
        app.get("item")
        item = cache.get("item")
        require(102.5 <= item.hard <= 103.0, "hard deadline with subtractive jitter")
        tick[0] = item.hard
        require(cache.get("item") is None, "hard expiry not eligible")
        source.fail = True
        try:
            app.get("item", allow_stale=True)
        except SourceFailure:
            pass
        else:
            raise RuntimeError("expected source failure after hard expiry")
        require(gate.state == "OPEN", "breaker open")
        calls = source.calls
        try:
            app.get("other")
        except Rejected:
            pass
        else:
            raise RuntimeError("expected open circuit rejection")
        require(source.calls == calls, "no source call while open")
        tick[0] += 1.1
        source.fail = False
        require(app.get("other") == "synthetic-value" and gate.state == "CLOSED",
                "single half-open probe recovers")
        print("Hard deadline, jitter, circuit and recovery model checks passed")
    finally:
        app.close()

if __name__ == "__main__":
    offline_demo()
```

## 53. Run the Baseline

Run:
``` bash
python stampede_lab.py
```
Expected successful output:
``` text
Hot-key burst: 8 naive source calls vs 1 coalesced call
Hard deadline, jitter, circuit and recovery model checks passed
```
Eight synthetic misses are synchronized before the unprotected source calls. The protected comparison synchronizes eight callers, not eight proven initial misses; some may already observe a filled entry. All eight complete and one source call is required in this model. Do not extrapolate this result to distributed processes or to production latency/QPS. The reviewer reproduced these outputs offline.

## 54. Increase Concurrency

The supplied script caps the demonstration at eight threads. For an approved isolated load test, first define source capacity and rejection thresholds, then ramp in small stages with a kill switch and a fixed request deadline. Do not copy the unprotected local baseline to a real source or scale it blindly. Separate per-process from aggregate admissions and measure successful responses, not just generated load.

## 55. Inspect the Hot Key

In the offline model inspect cache entry state and observation, soft and hard deadlines. In the optional live exercise use only its exact run-scoped keys and confirmed results; PTTL is remaining key lifetime, not source age. Do not enumerate or print real hot-key values, tokens, or sensitive identifiers.

## 56. Force the Hot-Key Miss

The baseline starts with a fresh empty synthetic MemoryCache and uses a thread barrier. Hard expiry is exercised by setting the virtual clock to the entry's hard deadline. No deletion or flush on shared Redis is needed. In a dedicated live test allow a disposable key to expire naturally; do not invalidate a production hot key to trigger traffic.

## 57. TTL Jitter Experiment

The virtual-clock test uses observation 100 seconds, a 3-second hard maximum and 0.5-second subtractive jitter, so the hard deadline lies in [102.5, 103.0]. At the hard deadline the cached item is ineligible. In a separate synthetic population simulation compare the expiration histogram before and after bounded jitter. Distribution smoothness is not a proof of source capacity.

------------------------------------------------------------------------

# Part 27 --- Stale-While-Revalidate Lab

## 58. Stale-While-Revalidate Behavior

The same Protected model exposes allow_stale=False by default. With explicit opt-in, a soft-expired entry before the hard deadline may be returned while a bounded thread-pool refresh runs asynchronously. Its per-stripe cooldown and background slots avoid unbounded scheduling; a busy stripe skips that refresh. The refresh itself rechecks state, obtains admission from the same source gate, validates the new observation and never extends the old observation's hard deadline. A hard-expired object must not be returned, even during failure. This local model is not a version-aware distributed refresh implementation. Synthetic verification used a controllable clock and events to check nonblocking stale return and strict hard deadline; live behavior pending.

------------------------------------------------------------------------

# Part 28 --- Initial Failure Injection

## 59. Slow Source Test

SimulatedSource accepts timeout and rejects a delay greater than or equal to that budget. In an isolated driver test use actual connect/read/statement deadlines, measure latency, cancellation and still-running backend work, and verify waiters reject within their contract. A Python elapsed-time check alone cannot interrupt a blocking driver; never claim production SLO from this model.

## 60. Source Failure Test

The virtual-clock demo injects a synthetic source error after expiry, opens the circuit, confirms another call is rejected without reaching the source, then admits a probe after the cooldown. No stale return at or beyond hard, no retry and no cache poisoning. Fault cases with actual Redis/client/source remain deferred.

## 61. Lock Owner Failure

Optional live sequential lease test: save as `live_lease_lab.py`. It uses the two Lua files from Sections 16–17 and the Chapter 11 helper, not the synthetic source. It demonstrates ownership validation, NX fill, absolute expiration, old-owner rejection after lease expiry and token-safe release. It does not crash a process or inject failover; it waits for natural expiry. If an outcome or cleanup is uncertain, isolate the disposable database and escalate, never guess ownership. The reviewer executed a mock client only; real Redis execution remains pending.

``` python
"""Optional sequential Redis lease demonstration, exclusive disposable DB."""
import time
import uuid
from pathlib import Path
from stampede_lab import require
from ttl_connection import connect_approved

def run(client, publish, release):
    run_id = uuid.uuid4().hex
    prefix = "tutorial:chapter15:" + run_id
    # Hash tag per entity/run; no global tag shared across all keys.
    lease = prefix + ":{"+run_id+"-one}:lease"
    data = prefix + ":{"+run_id+"-one}:data"
    lease2 = prefix + ":{"+run_id+"-two}:lease"
    data2 = prefix + ":{"+run_id+"-two}:data"
    owners, fills = [], set()
    uncertain = False

    def acquire(key, duration):
        nonlocal uncertain
        token = uuid.uuid4().hex
        uncertain = True
        result = client.set(key, token, nx=True, px=duration)
        if result is False or result is None:
            uncertain = False
            raise RuntimeError("unexpected lease collision; stop")
        require(result is True, "confirmed lease acquire")
        owners.append((key, token))
        uncertain = False
        return token

    def clock():
        sec, micro = client.time()
        return sec*1000+micro//1000

    def fill(key, dest, token, observed):
        nonlocal uncertain
        uncertain = True
        reply = client.eval(publish, 2, key, dest, token,
                            str(observed), str(observed+60_000), "synthetic-value")
        if reply == b"FILLED":
            fills.add(dest)
        require(reply in (b"FILLED", b"ALREADY_PRESENT", b"LOST_LEASE",
                          b"STALE_OBSERVATION", b"BAD_ARGUMENT"), "recognized publication reply")
        uncertain = False
        return reply

    try:
        owner = acquire(lease, 5_000)
        observed = clock()
        require(fill(lease, data, owner, observed) == b"FILLED", "owner fill")
        require(0 < client.pttl(data) <= 60_000, "absolute cache deadline")
        require(fill(lease, data, owner, observed) == b"ALREADY_PRESENT", "no overwrite")
        require(client.eval(release, 1, lease, owner) == 1, "owner release")

        # No actual crash: stop using a short-lived lease and wait for expiry.
        previous = acquire(lease2, 100)
        end = time.monotonic()+3
        while client.get(lease2) is not None:
            require(time.monotonic() < end, "bounded lease expiry wait")
            time.sleep(0.025)
        successor = acquire(lease2, 5_000)
        require(fill(lease2, data2, previous, clock()) == b"LOST_LEASE",
                "expired owner cannot publish")
        require(client.exists(data2) == 0, "old fill did not create value")
        require(client.eval(release, 1, lease2, previous) == 0, "old release rejected")
        require(client.get(lease2) == successor.encode(), "successor protected")
        require(fill(lease2, data2, successor, clock()) == b"FILLED", "successor fill")
        print("Sequential lease/fill/release observations passed")
    finally:
        failed = uncertain
        for key, token in owners:
            try:
                if client.eval(release, 1, key, token) not in (0, 1):
                    failed = True
            except Exception:
                failed = True
        for key, _ in owners:
            try:
                if client.exists(key) != 0:
                    failed = True
            except Exception:
                failed = True
        for key in fills:
            try:
                if client.unlink(key) not in (0, 1) or client.exists(key) != 0:
                    failed = True
            except Exception:
                failed = True
        if failed:
            raise RuntimeError("lease/fill outcome or cleanup uncertain; isolate disposable DB")

if __name__ == "__main__":
    root = Path(__file__).resolve().parent
    client = connect_approved("DISPOSABLE LEASE LAB")
    try:
        run(client, (root/"publish.lua").read_text(), (root/"release.lua").read_text())
    finally:
        client.close()
```

Run only after explicitly approving the exclusive disposable scope:
``` bash
python live_lease_lab.py
```
Expected, if all sequential assertions pass: `Sequential lease/fill/release observations passed`. The unique run ID is deliberately not reusable. An unexpected collision or expired successor lease means stop the run and investigate, not retry with higher traffic.

------------------------------------------------------------------------

# Part 29 --- Lab Observability

## 62. Application Metrics

Capture outcome counts from the local model (initial fresh/stale/missing/invalid, cache error, recheck hit, wait rejected, stale served, refresh success/failure/not admitted and population error). Sample counters after threads finish. These are educational counters, not a Prometheus exporter or a complete metrics implementation.

## 63. Source Metrics

Compare source.calls, peak in-flight, gate admitted, rate/concurrency/circuit rejections, successes/errors and circuit transitions. A rejected request may have no source attempt. Background refresh shares the same gate; backend cancellation is not measured by the synthetic model.

## 64. Redis Metrics

For approved live staging follow Redis Software observability and endpoint version documentation. Correlate cache command errors/latency, expired/evicted keys, memory, proxy connections and source metrics. The optional sequential wrapper only checks exact lease/data replies and PTTL; it is not a metrics collection or live load experiment.

## 65. Source Amplification

The offline result is eight naive calls versus one protected call for eight successful synthetic callers. Count per initial miss only when instrumentation proves the same cohort; do not infer an eightfold production improvement or report a 0.125 miss amplification ratio if some protected callers were already hits.

------------------------------------------------------------------------

# Part 30 --- Initial Troubleshooting

## 66. Database/API Load Suddenly Increased

Check, in order:

1.  application cache hit ratio;
2.  cache miss rate;
3.  recent key expiration or invalidation events;
4.  Redis connectivity errors/timeouts;
5.  source QPS and latency;
6.  retry rate;
7.  hot-key traffic;
8.  refresh/lock contention;
9.  source concurrency.

A cache-hit-ratio drop aligned with a source-QPS spike is a strong
signal.

Use the fleet admission controller and source metrics first; do not increase source concurrency or flush Redis as a diagnostic.

## 67. One Hot Key Overloads the Source

Validate:

``` text
request rate
cache TTL
source latency
lock behavior
```

Preferred pattern:

``` text
single-flight regeneration
+
stale-while-revalidate where safe
```

TTL jitter alone cannot prevent a stampede on one hot key.

Check publication ownership, cache population errors, stale eligibility and version consistency in addition to lease duration.

## 68. Redis Failure Overloads the Database

Look for:

``` text
Redis error -> unlimited source fallback
```

Replace it with bounded behavior:

``` text
Redis error
   |
   +-- stale/local cache where safe
   +-- source concurrency limit
   +-- rate limiting
   +-- circuit breaker
   +-- controlled degradation
```

Disable unbounded bypass at the application, protect source admission independently of Redis, and shed noncritical work.

## 69. Lock Contention Is High

High contention may indicate:

-   extremely hot key;
-   slow source;
-   expensive regeneration;
-   cache TTL too short;
-   lock TTL too short;
-   failed cache writes;
-   repeated refresh failure.

Check refresh latency before treating lock contention as a Redis
performance problem.

## 70. Multiple Workers Still Reach the Source

Possible causes:

-   lock TTL expires before refresh completes;
-   workers use different lock-key names;
-   lock acquisition result is ignored;
-   lock is deleted without ownership verification;
-   cache is not double-checked after lock acquisition;
-   Redis errors bypass coordination;
-   multiple application layers use inconsistent cache logic.

A lease is not exactly-once. Check TTL expiry, eviction/failover, unknown NX results, stale owner publishing and local-versus-fleet scope.

------------------------------------------------------------------------

# Production Safety

## 71. Avoid Broad Cache Flushes

Do not use these as routine production troubleshooting actions:

`FLUSHDB` and `FLUSHALL`

A warm cache can become cold instantly, transferring traffic to the
source.

## 72. Avoid Mass Synchronized Invalidation

Deleting a very large key population at once can produce the same
cold-cache effect.

Use controlled invalidation and staged warming where practical.

## 73. Avoid Synchronized Refresh Schedules

If every worker refreshes at exactly midnight, the refresh system itself
can become a thundering herd.

Use scheduling jitter where appropriate.

## 74. Cold-Cache Testing

Test in isolated staging using representative synthetic traffic and a source owner-approved load ceiling, separate from the local demo. Reset only exclusively owned test data or use a new unique namespace; no shared DB flush. Establish a safe initial rate, stop conditions and ramp plan in advance.

------------------------------------------------------------------------

# Part 31 --- Load-Test Methodology

## 75. Test Profiles

Run steady-state warm comparison, isolated single-key miss, synchronized multi-key expiration, distinct-key cold start, synthetic source slowness/failure, cache impairment, bounded recovery, mixed tenant/priority and maximum app replica surge. Use realistic operation mix, size, skew, TTL distribution and cold history; document test data, engine/client versions and topology. All live profiles are deferred; no real fault injection.

------------------------------------------------------------------------

## 76. Measurements

Measure offered and admitted traffic, successful and rejected responses, p50/p95/p99 end-to-end and source latency with sample counts, actual backend inflight, errors/timeouts, retry/refresh/warm attempts, hard deadline violations, lock ambiguity/expiry, duplicate fills and recovery time. Monitor the source independent of Redis. Define a comparable warm baseline and time windows.

------------------------------------------------------------------------

## 77. Pass Condition

Agree numerical source QPS/burst/concurrency ceilings, error/latency budgets, rejection policy, maximum data age, no unauthorized stale result, recovery time and stop thresholds with source/app owners before a run. Require hard safety gates regardless of average hit ratio. Stop if source saturation, latency, errors, data freshness, unexpected scope or cleanup uncertainty breach the gate; keep pressure limited during recovery. The offline tests are evidence only of modeled behavior, not live acceptance.

------------------------------------------------------------------------

# Failure Injection

## 78. Failure 1 --- Hot-Key Expiration

Offline: eight synchronized unprotected cold misses versus one coalesced source call; hard expiration tested separately with virtual time. For live acceptance, let a dedicated hot object expire under bounded approved traffic and instrument same-key miss cohort, admitted calls, success/rejections and source load. Deferred.

------------------------------------------------------------------------

## 79. Failure 2 --- Synchronized Expiration

Review the bounded uniform jitter calculation in Section 11; build a synthetic expiration distribution if desired. A real multi-key expiration profile needs bounded source admission; do not create synchronized expirations on a shared DB. Live acceptance deferred.

------------------------------------------------------------------------

## 80. Failure 3 --- Slow Source

Offline model rejects an excessive simulated delay. Actual driver timeouts, cancellation, queue and lease behavior under slow source must be tested separately in staging. No unbounded wait or increased source caps.

------------------------------------------------------------------------

## 81. Failure 4 --- Lock Owner Crash

The optional sequential wrapper models abandoned lease by waiting for expiry, not killing a worker. Old token cannot fill or release successor on the executing primary. Staging process crash, eviction and failover remain separate deferred tests.

------------------------------------------------------------------------

## 82. Failure 5 --- Lock TTL Too Short

Lease expiry allows a successor, so duplicate source work is possible. The optional sequential wrapper uses a short lease and validates old token rejection after expiry; mock validation is not engine execution. An end-to-end overlapping source load test is deferred.

------------------------------------------------------------------------

## 83. Failure 6 --- Source Error

Offline source failure opens circuit and prevents additional calls, then permits one probe after cooldown. Confirm that failures are not cached as absence and no hard-expired value is served. Actual driver/error-path tests pending.

------------------------------------------------------------------------

## 84. Failure 7 --- Redis Unavailable

Offline mock cache error and explicitly enabled bounded fallback were checked, including default fail-closed behavior. For staging verify backend capacity and independent rate/concurrency controls while cache is unavailable. Do not interrupt production Redis.

------------------------------------------------------------------------

## 85. Failure 8 --- Retry Storm

Calculate retry multiplication as in Section 28; the offline model intentionally does not retry. A separate staged retry-capable client test must verify total deadline, attempt count, jitter distribution and aggregate rate/burst bounds. Deferred.

------------------------------------------------------------------------

## 86. Failure 9 --- Cold Cache

Use empty synthetic cache or new isolated run namespace. Local gate bounds modeled admissions across distinct keys. Actual source cold-cache behavior and surge load are deferred.

------------------------------------------------------------------------

## 87. Failure 10 --- Recovery Storm

The offline breaker tests verify a single half-open probe and rejection of old completion for a newer generation. Actual fleet recovery ramp and backlog drain with source telemetry remain deferred.

------------------------------------------------------------------------

# Troubleshooting

## 88. Source QPS Suddenly High

Check:

``` text
cache hit ratio
recent invalidation
expired-key behavior
deployment/key namespace
Redis errors
retry volume
hot keys
```

------------------------------------------------------------------------

## 89. Redis Healthy but Database Slow

Do not stop at Redis infrastructure metrics.

Check:

``` text
cache misses
source fallback
loader concurrency
lock contention
source latency
```

Redis can be healthy while application cache behavior overloads the
source.

------------------------------------------------------------------------

## 90. Lock Contention High

Check:

``` text
key request rate
refresh duration
source latency
cache TTL
lock TTL
cache-write success
```

High contention may be evidence of a hot key, not Redis saturation.

------------------------------------------------------------------------

## 91. Multiple Loaders Still Reach Source

Check:

``` text
same lock-key construction
NX result handling
lock TTL
ownership-safe release
double-check after acquisition
Redis error bypass path
```

Check token-matched atomic publish and ambiguous acquisition; failover/eviction may permit duplicates even when the normal path is correct.

------------------------------------------------------------------------

## 92. Waiter Timeouts High

Check:

``` text
refresh latency
source health
lock owner health
poll interval
wait timeout
cache population errors
```

Do not compensate for expired wait budgets with unbounded retries; use admission/rejection or contract-approved stale response.

------------------------------------------------------------------------

## 93. Source Recovers then Fails Again

Suspect a recovery storm.

Check:

``` text
retry synchronization
backlog
cache warming
concurrency ramp
circuit breaker
rate limiter
```

------------------------------------------------------------------------

# Production Runbooks

## 94. Runbook --- Active Cache Stampede

``` text
1. Confirm cache-hit-ratio drop.
2. Confirm source-QPS increase.
3. Identify hot/missing keys or synchronized-expiration population.
4. Measure source latency and saturation.
5. Reduce uncontrolled retries.
6. Apply source concurrency/rate limits.
7. Serve bounded stale data only where approved.
8. Prevent broad cache invalidation.
9. Warm critical keys gradually.
10. Monitor source recovery.
11. Confirm cache hit ratio recovers.
12. Confirm application latency recovers.
13. Preserve incident metrics.
14. Correct TTL/coalescing design.
```

Incident commander and source/app owners should confirm ceilings and authorize changes. Stop background warming/replay first if source exceeds budget. Never mass-delete data or bypass a safety gate. Confirm recovery against freshness and source headroom as well as cache hit rate.

------------------------------------------------------------------------

## 95. Runbook --- Hot-Key Stampede

``` text
1. Identify the hot key.
2. Measure requests/sec.
3. Measure regeneration duration.
4. Confirm single-flight behavior.
5. Check lock TTL.
6. Check ownership-safe release.
7. Check double-read after acquisition.
8. Enable/repair stale or refresh-ahead policy if approved.
9. Validate source-call count.
10. Validate request latency.
```

Check late-owner publication and source version/epoch conflicts; do not blindly extend lease/TTL or enable stale reads without contractual approval.

------------------------------------------------------------------------

## 96. Runbook --- Cold Cache Recovery

``` text
1. Estimate hot working set.
2. Measure source sustainable capacity.
3. Set cache-fill concurrency budget.
4. Prioritize hottest/critical objects.
5. Warm gradually.
6. Monitor source p95/p99 latency.
7. Pause/rate-reduce if source degrades.
8. Add jittered TTLs.
9. Validate hit-ratio recovery.
10. Confirm no synchronized future expiry was created.
```

Ensure warming is lower priority than foreground, share total source admission, reject expired backlog and establish a tested abort threshold before ramp.

------------------------------------------------------------------------

## 97. Runbook --- Redis Failure With Source Fallback

``` text
1. Confirm Redis impairment.
2. Measure fallback source QPS.
3. Activate source protection.
4. Disable unlimited retries.
5. Apply controlled degradation.
6. Use stale/local cache only where approved.
7. Restore Redis connectivity.
8. Ramp normal traffic.
9. Validate source recovers.
10. Validate cache repopulation does not create a new storm.
```

Keep independent source admission active even when Redis is inaccessible. Restore reconnect traffic and refresh progressively, reconcile uncertain writes before reuse.

------------------------------------------------------------------------

## 98. Runbook --- Recovery Storm

``` text
1. Confirm dependency has recovered.
2. Keep concurrency bounded.
3. Keep jittered retries enabled.
4. Probe health gradually.
5. Ramp cache fills in stages.
6. Monitor source latency/errors.
7. Stop ramp if saturation returns.
8. Drain waiting work within capacity.
9. Confirm stable steady state.
10. Review recovery thresholds.
```

Drop deadline-expired backlog; verify source headroom at each stage, rollback to prior safe stage or pause if saturation recurs.

------------------------------------------------------------------------

# Part 32 --- Capacity Review Template

## 99. Workload Review

``` text
Service:
Cache database:
Source:
Peak application QPS:
Normal hit ratio:
Expected degraded hit ratio:
Source normal QPS:
Source sustainable QPS:
Source burst QPS:
Source p95 latency:
Source p99 latency:
Hot keys:
Base TTL:
TTL jitter:
Soft TTL:
Hard TTL:
Refresh-ahead threshold:
Max loader concurrency:
Rate limit:
Retry attempts:
Backoff:
Circuit-breaker threshold:
Cold-cache warming plan:
Recovery ramp:
Owner:
```

Add maximum deployment surge/worker count, aggregate budgets and allocations, burst/concurrency, queue age/depth, observation clock/skew allowance, owner/probe/rollback controls, strict-currency contract and measured source capacity by operation. Label all unmeasured inputs as unknown, not defaults.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 100. Stampede Protection

-   [ ] Hot keys identified.
-   [ ] Synchronized-expiration risk reviewed.
-   [ ] TTL jitter defined where appropriate.
-   [ ] Single-flight behavior implemented for expensive hot misses.
-   [ ] Loader locks use unique owner tokens.
-   [ ] Lock release validates ownership.
-   [ ] Lock TTL is based on measured refresh latency.
-   [ ] Cache is rechecked after lock acquisition.
-   [ ] Waiter timeout is bounded.
-   [ ] Waiter polling uses jitter.
-   [ ] Refresh-ahead reviewed.
-   [ ] Stale-serving policy documented.
-   [ ] Negative-cache policy documented.
-   [ ] Retry count bounded.
-   [ ] Retry backoff/jitter implemented.
-   [ ] Source concurrency bounded.
-   [ ] Source rate limit documented.
-   [ ] Circuit-breaker behavior reviewed.
-   [ ] Redis-failure fallback bounded.
-   [ ] Cold-cache behavior load tested.
-   [ ] Cache warming rate limited.
-   [ ] Recovery storm tested.
-   [ ] Source-capacity model documented.
-   [ ] Dashboards correlate cache and source behavior.
-   [ ] Incident runbooks available.

- [ ] Ownership is checked atomically when publishing, with loss/ambiguity handled and source consistency/version contract validated separately.
- [ ] Source clock uncertainty, strict hard deadline at return, scoped tenants/representation and negative-cache correctness verified.
- [ ] Fleet-wide limits include deployment surge, refresh/warm/retry, direct load and source outages.
- [ ] Driver cancellation and actual backend in-flight verified; mandatory safety gates cannot be waived by a good average hit ratio.
- [ ] Evidence, thresholds, sign-off and cleanup verification attached; offline model results do not close live gates.

------------------------------------------------------------------------

# Knowledge Validation

## 101. Questions

You should be able to answer:

1.  What is a cache stampede?
2.  How is it related to a thundering herd?
3.  Why can Redis remain healthy during a stampede?
4.  How does source amplification occur?
5.  Why are synchronized TTLs dangerous?
6.  What problem does TTL jitter solve?
7.  Why does TTL jitter not fully protect one hot key?
8.  What is single-flight/request coalescing?
9.  Why must a loader lock have an expiration?
10. Why must lock release verify ownership?
11. Why should the cache be checked again after lock acquisition?
12. What happens when lock TTL is shorter than refresh duration?
13. Why must waiter behavior be bounded?
14. What is refresh-ahead?
15. What is stale-while-revalidate?
16. What is the difference between soft and hard TTL?
17. When is stale serving inappropriate?
18. Why use negative caching?
19. How can retries amplify an incident?
20. Why is jitter important for retries?
21. Why is per-key locking insufficient during a fully cold cache?
22. What is a source concurrency budget?
23. How does a circuit breaker protect a failing source?
24. Why can Redis failure overload a database?
25. What is a recovery storm?
26. How should cache warming be rate limited?
27. Which metrics prove single-flight is working?
28. Why should cold-cache behavior be load tested?
29. What determines safe fallback QPS?
30. What conditions must be met before declaring stampede protection
    production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 102. Lab Completion

**Content-review evidence (offline only):** executable eight-caller simulation and hard-deadline/jitter/breaker checks passed; 84 further Python offline/mock assertions and 64 Lua 5.4 assertions with a mocked Redis API passed. The Lua mock is not the Redis Lua engine. The optional wrapper was exercised against a mock, not a real redis-py connection. Keep per-environment acceptance open:

- [ ] Real verified TLS/ACL and deployed engine/command compatibility.
- [ ] Sequential lease/fill/expiry/ownership and exact cleanup on exclusive disposable database.
- [ ] Real concurrent distributed miss/refresh, source timeout/cancellation, cold-cache/recovery load and failover behavior.
- [ ] Business freshness/version contracts, tenant isolation, fleet budget and source SLO approval.
- [ ] Approved runbook and signed production readiness. All live acceptance remains pending; the offline evidence is not an SLO or durability certificate.

------------------------------------------------------------------------

# 103. Lab Cleanup

Offline: close the worker pool and remove only local files you created in your temporary directory if no longer needed. The live wrapper records confirmed lease tokens and successful fills under its unique run namespace; token-matched release removes owned leases and exact UNLINK removes confirmed data only, checking absence. No pattern deletion, shared cleanup, FLUSHDB or FLUSHALL. If a mutation or cleanup is uncertain, stop and isolate the exclusive disposable database, retain evidence and ask the lab administrator to reconcile or retire it. Never infer ownership from a prefix or failed response.

------------------------------------------------------------------------

# 104. Key Takeaways

1.  A cache stampede is a source-protection failure, not necessarily a
    Redis infrastructure failure.
2.  Synchronized expiration can transfer large request bursts to the
    source.
3.  TTL jitter spreads expiration but does not by itself protect one hot
    key.
4.  Single-flight/request coalescing reduces duplicate regeneration for
    the same object.
5.  Loader locks require unique ownership tokens, bounded TTLs, and
    ownership-safe release and publication. Expiry/failover can still permit duplicates.
6.  Refresh latency must drive lock-TTL engineering.
7.  Waiters must have bounded behavior.
8.  Refresh-ahead can prevent predictable hot keys from becoming fully
    missing.
9.  Stale-while-revalidate can protect latency and source capacity when
    bounded staleness is acceptable.
10. Negative caching can absorb repeated requests for missing entities.
11. Retries can multiply load and must use bounds, backoff, and jitter.
12. Per-key locking does not protect against many unique misses.
13. Source concurrency and rate limits must reflect measured source
    capacity.
14. Circuit breakers can reduce pressure on an already failing source.
15. Redis failure must not automatically become unlimited database
    fallback.
16. Cold-cache and recovery behavior must be load tested.
17. Cache warming must be gradual and source-aware.
18. Recovery storms can cause a second outage after the original
    dependency recovers.
19. Cache, application, and source metrics must be correlated.
20. Production acceptance requires proving the source stays within
    capacity during degraded cache conditions.

------------------------------------------------------------------------

# 105. References

Validate the exact deployed Redis Software version, database mode, engine, client and configuration against primary documentation. Architecture guidance describes patterns, not proof of suitability for a particular workload.

- [Redis — Cache-aside pattern](https://redis.io/docs/latest/develop/use-cases/cache-aside/)
- [Redis — Cache-aside with redis-py](https://redis.io/docs/latest/develop/use-cases/cache-aside/redis-py/)
- [Redis — Distributed locks and lease limitations](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/)
- [Redis — SET (NX, PX, PXAT)](https://redis.io/docs/latest/commands/set/)
- [Redis — GET](https://redis.io/docs/latest/commands/get/)
- [Redis — PTTL](https://redis.io/docs/latest/commands/pttl/)
- [Redis — TIME](https://redis.io/docs/latest/commands/time/)
- [Redis — EVAL](https://redis.io/docs/latest/commands/eval/)
- [Redis — Lua scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [Redis — Multi-key operations](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Redis — Keyspace](https://redis.io/docs/latest/develop/using-commands/keyspace/)
- [Redis — Eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- [Redis — Replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- [Redis Software — Command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Redis — redis-py production usage](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [Redis Software — Observability](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [Redis — Rate limiting](https://redis.io/docs/latest/develop/use-cases/rate-limiter/)
- [Microsoft Azure Architecture Center — Circuit Breaker](https://learn.microsoft.com/en-us/azure/architecture/patterns/circuit-breaker)
- [Microsoft Azure Architecture Center — Transient fault handling](https://learn.microsoft.com/en-us/azure/architecture/best-practices/transient-faults)
- [AWS Builder Center — Timeouts, retries and backoff with jitter](https://builder.aws.com/content/3EumjoZascWd1oZiEgL8ORlv3qE/timeouts-retries-and-backoff-with-jitter)
- [Python — concurrent.futures](https://docs.python.org/3/library/concurrent.futures.html)
- [Redis — UNLINK](https://redis.io/docs/latest/commands/unlink/)

Offline model and Lua mock results are evidence of the supplied examples only. Redis engine, distribution, real source, load and failures were not exercised.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 16 --- Cache Warming, Refresh-Ahead & Cold-Start Engineering](16-cache-warming-refresh-ahead-cold-start-engineering.md)**

Chapter 16 will go deeply into:

-   cold-cache mechanics
-   working-set discovery
-   cache preloading
-   demand-driven warming
-   refresh-ahead scheduling
-   hot-key prioritization
-   source-aware warm rates
-   deployment warming
-   failover warming
-   regional recovery
-   TTL distribution
-   warming observability
-   failure injection
-   production runbooks
