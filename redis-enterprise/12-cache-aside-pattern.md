# Chapter 12 — Cache-Aside Pattern

[← Previous · 11](11-ttl-expiration-cache-freshness-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 13 →](13-cache-updates-invalidation-consistency.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 2 — Caching & Application Engineering\
**Level:** Foundation → Production Cache Engineering\
**Prerequisites:** [Chapter 02 — secure connection](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 10 — foundation acceptance](10-architecture-inspection-foundation-acceptance-lab.md), [Chapter 11 — TTL and freshness](11-ttl-expiration-cache-freshness-engineering.md).\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Cache hit/miss implementation, source fallback, TTL,
invalidation, concurrency, failure injection, observability, stampede
analysis, and production runbooks

------------------------------------------------------------------------

# 1. Objective

Cache-aside, also called lazy loading, is one of the most common Redis
caching patterns.

The application owns the caching workflow.

On a read:

``` text
Application
    |
    v
Check Redis
    |
    +---- hit ----> Return cached value
    |
    +---- miss ---> Read source of truth
                       |
                       v
                   Cache result
                       |
                       v
                    Return
```

On a source update, a common pattern is:

``` text
Update source of truth
        |
        v
Invalidate cached key
```

The next read repopulates Redis.

Redis' current cache-aside guidance describes this same core model:
check Redis first, fall back to the primary store on a miss, populate
Redis with a TTL, and invalidate cached data after the underlying record
changes.

By the end, you should be able to:

-   Explain cache-aside architecture.
-   Implement hit and miss paths.
-   Select cache keys and TTLs.
-   Populate Redis safely after source reads.
-   Invalidate cache entries after source writes.
-   Explain bounded staleness.
-   Handle missing source records.
-   Understand cache stampede behavior.
-   Implement single-flight/stampede protection concepts.
-   Handle Redis failure separately from source failure.
-   Use bounded retries.
-   Design observability for hit rate and fallback load.
-   Identify stale-cache race conditions.
-   Build production cache-aside runbooks.

------------------------------------------------------------------------

# 2. When Cache-Aside Fits

Cache-aside is a strong fit when:

``` text
workload is read-heavy
many reads repeat
source reads are expensive
only part of the dataset is hot
application can tolerate bounded staleness
application can own cache logic
```

Examples:

``` text
user profiles
product records
provider/reference information
configuration lookups
API response caching
database query results
```

------------------------------------------------------------------------

# 3. When It May Not Fit

Cache-aside is not appropriate by default for strictly current or strongly consistent reads, authorization/consent checks, clinical decisions requiring current state, or workflows that cannot tolerate temporary absence or stale data. Use the authoritative system or a proven consistency protocol where required. Redis is a derived copy, not a replacement for data governance.

**Scope:** standard Redis Software database, single primary logical write path, standalone or proprietary sharded proxy with OSS Cluster API disabled. Use a Redis engine supporting SET PXAT (6.2+, chapter labs target 7.0+) and an approved Python 3.10+ / redis-py 5.2+ API combination. Verify actual command support, TLS, ACL, topology and driver version; Active-Active replication, OSS Cluster API routing and cross-region consistency require separate design. All command examples before the labs are explanatory syntax only. Never run on customer data.

------------------------------------------------------------------------

# Part 1 --- Read Path

## 4. Cache Hit

A cache hit is the fast path only after authorization, tenant/representation scope, schema, source observation and hard freshness deadline are validated. A cached negative result is a distinct valid hit only when it means confirmed absence. Return the cached object without reading the source when that policy allows. Unparseable, mismatched or expired entries are invalid cache observations, not hits.

------------------------------------------------------------------------

## 5. Example

Conceptual synthetic example:

```redis
GET cache:demo:v1:tenant01:opaque01
```

A Redis string might hold a JSON envelope with schema, tenant, opaque identity, source version, observation timestamp, hard expiry deadline, and data. Redis returns nil for an absent key. A successful GET does not prove that the contained object is valid or authorized; check those in the application. Never embed PHI, customer names, credentials or raw sensitive identifiers in keys, values, or metric labels.

------------------------------------------------------------------------

# Part 2 --- Cache Miss

## 6. Miss Flow

1. Validate the caller's authorization and derive the scoped cache key.
2. Read Redis and distinguish an eligible hit, missing key, invalid payload, and cache error.
3. On miss, recheck after bounded local coalescing and admit a source query only within the concurrency/rate budget.
4. Read the authoritative source with a real driver timeout. Distinguish confirmed absence from timeout, permission rejection or throttling.
5. Validate response identity, version and observation age. Populate with a single explicit expiration write. A create-only SET NX PXAT avoids overwriting a value already present, but cannot prevent stale repopulation if a writer deletes the key during a read.
6. Return the eligible result even after an approved transient cache-population failure; do not hide fatal data/ACL errors or permit unbounded fallback.

------------------------------------------------------------------------

## 7. Why TTL Is Required

Expiration is a safety net for a derived copy. Use the source observation time and the deadline policy from Chapter 11, including upstream lag and clock uncertainty. A late refill must not reset the freshness clock on an old source observation. TTL limits cache lifetime, not source-to-cache consistency; failed invalidation, lagging source and delayed writes can still serve stale data. Use explicit invalidation plus a hard serve deadline. A cache entry can disappear before TTL due to eviction, deletion or failover.

------------------------------------------------------------------------

# Part 3 --- Source of Truth

## 8. Redis Is Usually Not the Authoritative Store

In this pattern:

``` text
PostgreSQL / MongoDB / API / another authoritative service
```

is the source of truth.

Redis is:

``` text
performance optimization
```

This distinction drives failure handling.

If Redis loses one cache entry:

``` text
rebuild from source
```

If the source loses the authoritative record:

``` text
Redis is not automatically the recovery authority
```

------------------------------------------------------------------------

# Part 4 --- Key Design

## 9. Key Pattern

Use a deliberately versioned, scoped namespace:

```text
cache:<service>:<schema>:<tenant>:<representation>:<opaque-entity-id>
```

Include all response-affecting dimensions (tenant, product/API representation, locale, filters, permissions where appropriate). Authorization must happen independently on every request; if permissions affect returned data, either partition by the reviewed authorization scope or do not cache that response. Use opaque approved IDs or approved keyed pseudonymization; key names and logs may expose metadata. A namespace is not an ACL, security or tenancy boundary. Avoid unbounded cardinality, wildcard deletion, ambiguous delimiters and embedding secrets.

------------------------------------------------------------------------

## 10. Versioning

Schema-versioning separates incompatible serialized representations, e.g. v1 (first_name) vs v2 (name object). It does not identify the source record version or prevent invalidation races. A rolling deployment may need to invalidate every active representation, budget simultaneous working sets and gradual cold fills, and let retired keys expire. Do not mass-delete an old version as part of deployment without owner approval and source capacity.

------------------------------------------------------------------------

# Part 5 --- Basic Python Implementation

## 11. Dependencies

The offline examples require Python 3.10+ and only standard library modules. For the optional live lab, use the organization's pinned and approved redis-py release (5.2+ API), in a dedicated virtual environment. Avoid unpinned installs on production nodes. Reuse the verified Chapter 11 connection helper; it prompts for the data endpoint identity and password, validates server TLS/hostname and disables automatic retries. For application deployment, use the approved secret provider, mTLS if required, bounded pool, connect/socket deadlines and client lifecycle. Verify the actual driver and engine compatibility before a live lab.

------------------------------------------------------------------------

## 12. Simple Cache-Aside

Minimal learning algorithm (pseudocode; use the executable implementation in Section 38):

```text
authorize(request)
key = scoped_key(request)
cache_outcome = read_and_validate(key)
if eligible_hit:
    return cached_value
if cache_error and fallback_not_approved:
    fail()
with bounded_source_admission:
    result = authoritative_read_with_timeout()
    validate_identity_and_observation(result)
    if cacheable(result):
        SET key envelope NX PXAT hard_expiry_ms
    return result
```

Section 38 gives a dependency-free business layer with an explicit Redis adapter, validated envelope, negative entry handling, bounded process-local single-flight, token bucket and source semaphore. It is a bounded-staleness baseline, not a complete consistency or authorization protocol.

------------------------------------------------------------------------

# Part 6 --- Hit/Miss Metrics

## 13. Instrument the Decision

The application should distinguish:

``` text
cache_hit
cache_miss
cache_error
source_success
source_error
cache_population_success
cache_population_error
```

Without these signals, troubleshooting becomes guesswork.

------------------------------------------------------------------------

## 14. Hit Ratio

For initial cache decisions on eligible reads, define positive and negative hits separately. Hit ratio = (positive hits + negative hits) / (positive hits + negative hits + ordinary misses). Example: 900,000 hits and 100,000 misses yield 90%, excluding errors and invalid entries; report error/invalid rate and effective cache-served requests / all eligible requests separately so Redis outages cannot artificially improve this ratio. Do not count rechecks after coalescing as additional request-level decisions. For empty denominator report N/A. Redis INFO keyspace counters include other operations/clients and may not equal business hit ratio.

------------------------------------------------------------------------

# Part 7 --- Write / Update Path

## 15. Invalidate on Write

After a successful source commit, invalidate every affected cache representation (including negative entries). Example conceptual exact-key command: `UNLINK cache:demo:v1:tenant01:opaque01`. UNLINK removes the key from the keyspace and reclaims underlying memory asynchronously; DEL may free synchronously. Choose by object size and platform. Both can return zero when absent. An acknowledged source commit and successful invalidation are separate events; use a durable source transaction outbox, CDC or an equivalent replayable mechanism to close the loss window. A source-first delete does not eliminate stale repopulation.

------------------------------------------------------------------------

## 16. Why Source First?

Deleting first creates a miss before the source commit, allowing readers to reload the old value; a failed update causes unnecessary misses. Updating source first then invalidating is a common baseline because the authoritative write is committed before reload. However, an in-flight read can still write an old snapshot after the delete. Do not assume two independent systems form an atomic transaction. Track source commit/version and reliable invalidation, as Section 33 illustrates.

------------------------------------------------------------------------

# Part 8 --- Why Not Blindly Rewrite the Cache?

## 17. Update Both Systems

Pattern:

``` text
1. Update database.
2. Update Redis with same object.
```

This appears efficient but introduces more synchronization logic.

Potential problems:

``` text
database update succeeds
cache update fails

concurrent writers reorder updates

serialization differs

cache TTL accidentally changes

partial updates create inconsistent object
```

For classic cache-aside, invalidation is often simpler.

------------------------------------------------------------------------

# Part 9 --- Staleness Window

## 18. TTL-Bounded Staleness

A 300-second TTL written immediately after reading a current source snapshot limits the lifetime of that copy, not necessarily the age of data at a later request. Source lag, delayed fills, retries, and concurrent invalidation can violate the intended window. Store an observation timestamp and approved hard deadline; check both on hit and derive expiration from the observation, not cache write time. Use a source version/generation protocol or read directly from the source if a read-after-write or strict-current guarantee is required.

------------------------------------------------------------------------

# Part 10 --- Missing Records

## 19. Cache Miss for Nonexistent ID

Request:

``` text
profile:99999999
```

Redis misses.

Source returns:

``` text
not found
```

If nothing is cached, every request repeats the source query.

This can be expensive.

------------------------------------------------------------------------

## 20. Negative Caching

Store confirmed absence under the **same scoped key and schema** as a positive entry, using an explicit typed envelope (value null and valid identity/deadline, as in Section 38). Do not use a separate :missing key without coordinating both lookup and invalidation: a stale negative may mask a new record. Short negative TTL, creation-event invalidation and rate/admission controls reduce repeated nonexistent-key load. Never cache authentication/authorization failures, timeouts, critical source errors, or ambiguous absence as not found. Negative entries may also consume memory under random-ID attacks.

------------------------------------------------------------------------

# Part 11 --- Cache Stampede

## 21. Problem

Popular key:

``` text
cache:product:123
```

expires.

At that moment:

``` text
500 requests arrive
```

Each does:

``` text
Redis miss
-> source query
```

Now:

``` text
500 source queries
```

may run for one logical object.

This is a cache stampede / thundering-herd problem.

------------------------------------------------------------------------

## 22. Why It Matters

The source system can experience:

``` text
connection-pool exhaustion
CPU spike
query latency
timeouts
retry amplification
```

Caching can accidentally amplify load precisely when the cache stops
helping.

------------------------------------------------------------------------

# Part 12 --- Single-Flight Concept

## 23. Goal

Single-flight coalesces concurrent misses for one logical object. One loader queries the source; other callers wait within a short budget, then recheck the cache. If the leader does not fill (cache outage, error or negative caching disabled), waiting requests may require another source read or receive a controlled busy error. The local implementation in Section 38 uses a fixed number of striped mutexes; it bounds lock memory, can serialize unrelated keys sharing a stripe, and works only within a process. Fleet-wide coalescing and fleet-wide source quotas require a separately tested distributed design. No lock guarantees business correctness.

------------------------------------------------------------------------

# Part 13 --- Lock Acquisition

## 24. Basic Lock Pattern

For a distributed **best-effort loader lease** (conceptual syntax only):

```redis
SET cache:demo:lock:{opaque01} <unique-token> NX PX 5000
```

Acquire only if a successful reply is confirmed. Nil means a competing holder; a timeout is ambiguous, not permission to load or release another holder's lock. Use a distinct token per attempt, recheck data after acquisition and cap the total wait. Redis failover/asynchronous replication or a lease expiry can allow overlapping loaders; use it only for duplicate-work reduction, never correctness-critical exclusion. If writing the value and checking the lease atomically via Lua, route value and lease keys to the same hash slot where required and declare all keys. Avoid a common tag for every entity (hot shard).

------------------------------------------------------------------------

## 25. Unique Token

Release only with an atomic check of the unique ownership token, as shown in Section 61. A separate GET followed by DEL has a race after lease expiry; an unconditional DEL can remove a successor's lease. Even compare-and-delete cannot prevent a former owner from publishing a late source result. Use atomic conditional publish that verifies the current lease and a source generation when required; a lease token alone is not a source-version fence.

------------------------------------------------------------------------

# Part 14 --- Lock TTL

## 26. Loader Duration

A 500-ms lease is shorter than a source p99 of two seconds; some loaders will overlap. Choose a lease based on a bounded source/serialization/write deadline and safety margin, not a p99 guarantee. Avoid indefinite renewal. If the lease expires, an old loader must not assume ownership or publish unconditionally. Use source admission control even with a lease. Treat duplicate loads after failover/timeout as possible.

------------------------------------------------------------------------

# Part 15 --- Waiting Callers

## 27. Do Not Spin Aggressively

Use a bounded wait deadline with backoff/jitter or a local wait primitive, then recheck the cache. Do not spin on GET or repeatedly reacquire leases with no budget. If the leader fails or the wait expires, return a controlled overload/degraded response or enter the same source admission gate; do not fan out unlimited source queries. Track local coalescing wait, rejection and distributed lease outcome separately.

------------------------------------------------------------------------

# Part 16 --- Redis Failure

## 28. Cache Is an Optimization

Redis transport failures may be eligible for bounded bypass only if approved by the service/data owner and tested at fleet scale. Default to controlled rejection in the absence of approval. Apply source concurrency and rate budgets across normal misses, invalid payloads, and fallback; the example makes these per-process. Allocate budgets across peak replicas/autoscaling and other source consumers, or enforce a centralized quota. Use real source timeouts, circuit breakers and a bounded ingress queue. Authentication, authorization, command incompatibility and wrong types should fail fast rather than be treated as misses. Source failure is not a negative result.

------------------------------------------------------------------------

## 29. Dangerous Fail-Open

With 100,000 requests/s and 95% effective cache hits, if each miss produces one source operation, baseline cache-driven queries are 5,000/s. Full bypass would offer up to 100,000/s (20× that portion) before retries, coalescing and other source workloads. If tested additional headroom is only 2,000 QPS, reject/degrade excess rather than let every instance independently use 2,000 QPS. Budget global peak replicas, per-request source operation counts, source concurrency, retries and latency. This is an illustrative capacity model, not a universal limit.

------------------------------------------------------------------------

# Part 17 --- Source Failure

## 30. Cache Miss + Source Down

If:

``` text
Redis miss
source unavailable
```

the application cannot populate the missing value.

Possible policies:

``` text
return error
serve approved stale value from another mechanism
degrade functionality
retry within strict bounds
```

The correct behavior is workload-specific.

------------------------------------------------------------------------

# Part 18 --- Redis Write Failure After Source Read

## 31. Sequence

When source observation succeeds and remains eligible, the application may return it despite a transient cache-write error. Record population error distinct from read errors and do not retry an ambiguous write automatically. NX rejection means another value occupied the key, not transport failure; do not delete or overwrite the winner. A fatal ACL/command/schema error is surfaced for operation review. Track downstream impact until cache population recovers.

------------------------------------------------------------------------

# Part 19 --- Redis Read Failure

## 32. Distinguish Miss from Error

Only a successful GET returning nil is an ordinary miss. A transport error is a separate cache error; an invalid/expired envelope is a separate invalid observation; authentication, ACL or incompatible command errors are fatal. Negative hits count separately. Invalid data may enter bounded source fallback but must not cause a blind deletion of the previously observed key.

------------------------------------------------------------------------

# Part 20 --- Source Read Race with Update

## 33. Stale Repopulation Race

Timeline:

``` text
T1 Request A cache miss
T2 A reads old source value V1
T3 Writer updates source to V2
T4 Writer invalidates cache
T5 A writes V1 into Redis
```

Result:

``` text
stale V1 reappears after invalidation
```

TTL eventually removes it, but the race is real.

------------------------------------------------------------------------

## 34. Mitigation Options

- Source version and observation timestamp help detect stale data and enforce a time budget; they do not themselves prevent a late write.
- Durable outbox/CDC publishes commits and invalidation events with replay and lag monitoring, but a late cache fill can still follow deletion.
- Version/generation fencing requires an atomic cache-side compare-and-write against a generation that advances with invalidation, or equivalent source protocol. Store and expire generation metadata safely; lost metadata, failover, reordering and cross-slot keys must be tested. A simple NX write does not solve this race.
- A delayed second deletion is heuristic; it can race again and delete a fresh value, increasing source load. It is not a consistency guarantee.
- If the application requires latest committed state, use authoritative reads or a validated stronger protocol. Chapter 13 covers these tradeoffs in depth.

------------------------------------------------------------------------

# Part 21 --- Cache Key Collision

## 35. Shared Redis

Avoid cross-service, tenant and representation collisions by constructing keys from validated opaque segments, schema and scope. Hashing or namespacing does not grant security isolation; enforce least privilege, independent authorization, tenant-specific representations, and encryption/retention rules. A version rollout also needs active representation invalidation and capacity for overlapping caches.

------------------------------------------------------------------------

# Part 22 --- Serialization

## 36. Treat Cache Data as a Schema

Use a typed schema envelope and bounded size; validate expected tenant, identity, schema/version, payload fields, observation timestamp and deadline before returning. Decode bytes explicitly (JSON supports bytes in Python). Do not deserialize untrusted pickle or arbitrary objects. Avoid exposing sensitive key values in exceptions, traces or high-cardinality metric labels. A valid schema alone does not prove authenticity; restrict cache writers and validate authorization outside the cache.

------------------------------------------------------------------------

## 37. Corrupt Cached Value

A corrupt, stale or mismatched envelope must not be returned. Mark the invalid observation and use bounded source admission. Do not blindly UNLINK after a failed decode: another writer may have replaced the entry since GET. One conservative baseline is to leave the invalid object until expiration while bypassing it (the example does this); sustained invalid hits need alerting and an approved exact-key remediation. A stronger repair can atomically compare the exact previously read bytes then delete/replace only if unchanged; even that needs authorization, race testing, TTL/version policy and source capacity. Never log raw corrupt payloads.

------------------------------------------------------------------------

# Part 23 --- Production Python Pattern

## 38. Safer Baseline

Save as `cache_aside.py`. This is a runnable **bounded-staleness teaching baseline**, not a production-ready universal library. The cache adapter has no source access. Authorization precedes every call; this representation is common within an authorized tenant. The source adapter must return a trusted Observation (confirmed absence is None), capture the actual source snapshot/observation time including upstream lag, and enforce real database/API execution timeouts. Clock skew and transport budget must fit the configured one-second reserve; validate a real workload's reserve, TTL, queueing and source budgets instead of adopting these examples.

The process gate bounds concurrent and admitted source calls per process, and the fixed striped locks coalesce locally; size budgets across all replicas and use fleet-level rate limits/circuit breaking where necessary. The source gate has no retry or queue. Redis socket/pool deadlines and ingress queue limits must be configured outside the example; the request budget is checked between blocking calls, not a hard cancellation mechanism. If a driver ignores timeouts, it can still delay a request. Source version/identity is validated but no atomic writer generation is implemented (Chapter 13). SET NX with an absolute deadline does not solve stale reinsertion after invalidation. Only an approved owner can use this pattern where bounded staleness is acceptable.

```python
import json
import random
import re
import threading
import time
from collections import Counter
from dataclasses import dataclass

class CacheUnavailable(Exception):
    """Only an approved transient cache transport failure."""

class SourceBusy(Exception):
    """The source admission budget or local wait deadline is exhausted."""

class FreshnessError(Exception):
    """Source observation is invalid or already too old."""

def now_ms():
    return time.time_ns() // 1_000_000

def opaque(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
        raise ValueError("expected approved opaque identifier")
    return value

@dataclass(frozen=True)
class Observation:
    # None means confirmed authoritative absence, never an error.
    value: dict | None
    observed_ms: int

class SourceGate:
    """One shared gate per process; no queued source admissions."""
    def __init__(self, concurrent, rate, burst):
        if (type(concurrent) is not int or concurrent <= 0 or
                type(rate) is not int or rate <= 0 or
                type(burst) is not int or burst <= 0):
            raise ValueError("positive integer admission budgets required")
        self.slots = threading.BoundedSemaphore(concurrent)
        self.lock = threading.Lock()
        self.rate, self.burst, self.tokens = rate, burst, float(burst)
        self.last = time.monotonic()

    def call(self, source, tenant, identifier, timeout):
        if timeout <= 0 or not self.slots.acquire(blocking=False):
            raise SourceBusy("source concurrency/request budget exhausted")
        try:
            with self.lock:
                now = time.monotonic()
                self.tokens = min(self.burst, self.tokens + (now-self.last)*self.rate)
                self.last = now
                if self.tokens < 1:
                    raise SourceBusy("source rate budget exhausted")
                self.tokens -= 1
            # The source driver must enforce this real query/API timeout.
            return source(tenant, identifier, timeout=timeout)
        finally:
            self.slots.release()

class CacheAside:
    MAX_AGE = 300_000
    NEG_AGE = 15_000
    RESERVE = 1_000
    MAX_BYTES = 8192

    def __init__(self, cache, source, gate, namespace, *,
                 fallback=False, negative=True, wait=0.25):
        if not re.fullmatch(r"[A-Za-z0-9_:-]{1,100}", namespace):
            raise ValueError("invalid namespace")
        if not 0 < wait <= 1:
            raise ValueError("bounded local wait required")
        self.cache, self.source, self.gate = cache, source, gate
        self.namespace, self.fallback, self.negative = namespace, fallback, negative
        self.wait = wait
        self.stripes = [threading.Lock() for _ in range(64)]
        self.metrics, self.metric_lock = Counter(), threading.Lock()

    def count(self, name):
        with self.metric_lock:
            self.metrics[name] += 1

    def key(self, tenant, identifier):
        # This example caches one representation shared within an authorized tenant.
        return f"{self.namespace}:v1:{opaque(tenant)}:{opaque(identifier)}"

    def max_age(self, value):
        return self.NEG_AGE if value is None else self.MAX_AGE

    def validate(self, value, tenant, identifier):
        if value is None:
            return
        if (type(value) is not dict or set(value) !=
                {"tenant", "id", "name", "status", "version"} or
                value["tenant"] != tenant or value["id"] != identifier or
                not isinstance(value["name"], str) or len(value["name"]) > 128 or
                value["status"] not in ("active", "inactive") or
                type(value["version"]) is not int or value["version"] < 1):
            raise ValueError("invalid cache/source payload")

    def eligible(self, observation, tenant, identifier, at):
        if not isinstance(observation, Observation):
            raise ValueError("source contract violation")
        self.validate(observation.value, tenant, identifier)
        observed = observation.observed_ms
        hard = self.max_age(observation.value) - self.RESERVE
        if type(observed) is not int or not 0 <= at-observed < hard:
            raise FreshnessError("source observation is too old or invalid")

    def read(self, key, tenant, identifier, phase):
        try:
            raw = self.cache.get(key)
        except CacheUnavailable:
            self.count(f"{phase}_cache_error")
            if not self.fallback:
                raise
            return False, None, False
        except Exception:
            self.count(f"{phase}_fatal_error")
            raise
        if raw is None:
            self.count(f"{phase}_miss")
            return False, None, True
        try:
            if type(raw) is not bytes or len(raw) > self.MAX_BYTES:
                raise ValueError("invalid bytes")
            envelope = json.loads(raw)
            if type(envelope) is not dict or set(envelope) != {
                    "schema", "tenant", "id", "observed_ms", "expires_ms", "value"}:
                raise ValueError("invalid envelope")
            if (type(envelope["schema"]) is not int or envelope["schema"] != 1 or
                    envelope["tenant"] != tenant or envelope["id"] != identifier):
                raise ValueError("wrong schema or identity")
            obs = Observation(envelope["value"], envelope["observed_ms"])
            at = now_ms()
            self.eligible(obs, tenant, identifier, at)
            expires = envelope["expires_ms"]
            if (type(expires) is not int or
                    not at < expires <= obs.observed_ms + self.max_age(obs.value)-self.RESERVE or
                    (obs.value is None and not self.negative)):
                raise FreshnessError("invalid or expired cache deadline")
        except (ValueError, TypeError, UnicodeError, FreshnessError, RecursionError):
            self.count(f"{phase}_invalid")
            # Never unconditionally delete a value observed earlier.
            return False, None, False
        self.count(f"{phase}_negative_hit" if obs.value is None else f"{phase}_hit")
        return True, obs.value, True

    def get(self, tenant, identifier, *, budget=0.8):
        # Caller must authorize each request before calling this method.
        if not 0 < budget <= 5:
            raise ValueError("bounded request budget required")
        deadline = time.monotonic() + budget
        key = self.key(tenant, identifier)
        found, value, usable = self.read(key, tenant, identifier, "initial")
        if time.monotonic() >= deadline:
            raise SourceBusy("request budget exhausted")
        if found:
            return value

        stripe = self.stripes[hash(key) % len(self.stripes)]
        if not stripe.acquire(timeout=min(self.wait, max(0, deadline-time.monotonic()))):
            self.count("local_wait_rejected")
            raise SourceBusy("local coalescing deadline exhausted")
        try:
            # Recheck after waiting only if the cache looked usable.
            if usable:
                found, value, usable = self.read(key, tenant, identifier, "recheck")
                if time.monotonic() >= deadline:
                    raise SourceBusy("request budget exhausted")
                if found:
                    return value
            remaining = deadline-time.monotonic()
            try:
                obs = self.gate.call(self.source, tenant, identifier, remaining)
            except SourceBusy:
                self.count("source_rejected")
                raise
            except Exception:
                self.count("source_error")
                raise
            self.count("source_success")
            if time.monotonic() >= deadline:
                raise SourceBusy("source exceeded request budget")
            self.eligible(obs, tenant, identifier, now_ms())
            if usable and (obs.value is not None or self.negative):
                # Deadline anchored to source observation, never to a late SET.
                jitter = random.randint(0, 60_000) if obs.value is not None else 0
                expires = obs.observed_ms + self.max_age(obs.value)-self.RESERVE-jitter
                raw = json.dumps({"schema": 1, "tenant": tenant, "id": identifier,
                                  "observed_ms": obs.observed_ms, "expires_ms": expires,
                                  "value": obs.value}, separators=(",", ":")).encode()
                if expires > now_ms() and len(raw) <= self.MAX_BYTES:
                    try:
                        applied = self.cache.set(key, raw, nx=True, pxat=expires)
                        self.count("population_success" if applied else "population_skipped")
                    except CacheUnavailable:
                        self.count("population_error")
            if time.monotonic() >= deadline:
                raise SourceBusy("request budget exhausted")
            self.eligible(obs, tenant, identifier, now_ms())
            return obs.value
        finally:
            stripe.release()

    def invalidate_after_commit(self, tenant, identifier):
        # Caller owns the durable outbox/event and acknowledges only on success.
        removed = self.cache.unlink(self.key(tenant, identifier))
        if type(removed) is not int or removed not in (0, 1):
            raise RuntimeError("unexpected invalidation reply")
        return removed

class RedisAdapter:
    """redis-py bytes mode, verified TLS, bounded socket/pool timeouts."""
    def __init__(self, client):
        from redis import exceptions
        self.client, self.errors = client, exceptions

    def call(self, method, *args, **kwargs):
        e = self.errors
        try:
            return getattr(self.client, method)(*args, **kwargs)
        except (e.AuthenticationError, e.AuthorizationError, e.ResponseError):
            # Fail fast on identity, ACL, wrong type or incompatible command.
            raise
        except (e.ConnectionError, e.TimeoutError):
            # Do not log the raw exception or retry an ambiguous write here.
            raise CacheUnavailable("cache transport failure") from None

    def get(self, key):
        return self.call("get", key)

    def set(self, key, value, **options):
        return self.call("set", key, value, **options)

    def unlink(self, key):
        return self.call("unlink", key)
```

Capture aggregate metrics and histogram latency separately in production (e.g., initial decisions, rechecks, source rejection, source latency, fill outcome, hard age and event-delivery lag). Do not log raw payloads, credentials or exception text. An error after a source commit cannot roll back that commit.

------------------------------------------------------------------------

# Part 24 --- Invalidation Function

## 39. Source-First Update

Use one durable source transaction: update the record and persist an invalidation event/outbox entry, carrying the source version and exact affected representations. A dispatcher retries with a bounded rate and retry budget, marks events delivered only after the documented invalidation outcome (UNLINK 0 or 1), retains unresolved events for replay/alerting, and makes processing idempotent. The helper invalidate_after_commit in Section 38 deliberately does not catch and suppress failures; the calling dispatcher owns durable retry. A connection lost after dispatch leaves an ambiguous result: reconcile or replay according to the event protocol. Deletion is safe for correctness only under the approved consistency design, and repeated deletion of new entries can amplify source load. Test stale repopulation, duplicated/reordered events, lag, failover and version transitions; Chapter 13 covers generation fencing. Do not claim a source write failed simply because invalidation failed.

------------------------------------------------------------------------

# Part 25 --- Timeouts

## 40. Cache Timeout

Choose explicit connect, socket and pool-acquisition limits from remaining request budget and measured Redis p95/p99 including failover. A per-socket timeout is not a strict end-to-end deadline; DNS, retries, pool wait and sequential commands can add latency. Disable hidden retries unless deliberately budgeted. Use authenticated verified TLS, approved least-privilege identity and finite connection pool. The Chapter 11 lab helper uses two-second socket timeouts for its controlled lab; tune real application deadlines separately.

------------------------------------------------------------------------

## 41. Source Timeout

Use source driver statement/query/API timeouts with a remaining request deadline, bounded connection pool, concurrency/rate admission, and cancellation/cleanup of underlying work where supported. A Python wrapper timeout does not necessarily cancel a running database query. Reject when the budget is exhausted. Validate query timeouts and maximum concurrency during outages at fleet scale.

------------------------------------------------------------------------

# Part 26 --- Retries

## 42. Redis Retry

Distinguish safe reads, ambiguous writes and fatal errors. GET retry may be acceptable within a strict budget; SET can succeed despite timeout and replay may overwrite a newer value or reset a relative deadline. For NX/absolute TTL use reconciliation rather than treating timeout as failed. Never blindly retry identity/ACL, wrong type or incompatible-command errors. redis-py defaults vary by release; explicitly configure the Retry object, connect/socket/pool limits and retry-on-error allowlist. The example relies on a no-retry configured client.

------------------------------------------------------------------------

## 43. Source Retry

Use one retry policy across layers, not multiplicative client/service/DB retry loops. Include retries in source admissions and remaining deadline. During overload, prefer controlled rejection or verified circuit breaking over more retries. Respect source semantics: a timeout does not prove a mutation failed, and an unavailable lookup does not prove absence.

------------------------------------------------------------------------

# Part 27 --- Observability

## 44. Application Metrics

At minimum record initial eligible positive hit/negative hit/miss/invalid/transport error/fatal error as mutually distinguishable outcomes. Record rechecks separately; coalescing wait and rejection, source attempts/admission rejection/success/error/timeout, fill attempt/applied/NX skipped/error, invalidation pending/retry/delivered/error, age and hard-deadline violations. Measure the number of requests that bypass Redis and number denied by source quotas. Use bounded-cardinality service/operation/result labels, not tenant, ID, key, token or payload. The example uses an in-memory thread-safe counter for illustrative outcomes, not a metrics backend.

------------------------------------------------------------------------

## 45. Latency Metrics

Separate:

``` text
cache_read_latency
source_read_latency
cache_write_latency
request_latency
```

Do not only measure end-to-end latency.

------------------------------------------------------------------------

## 46. Redis Metrics

Correlate application data with Redis Software database/shard latency, operations, CPU, memory, connections, key expirations/evictions, proxy health and distribution. INFO counters have release/topology-specific scope; use reset-aware rates and avoid double-counting database and shard metrics. Redis keyspace hits/misses include other access patterns and may differ from application decisions. Avoid unnecessary SCAN or sensitive-key logging during incidents.

------------------------------------------------------------------------

## 47. Source Metrics

Correlate:

``` text
source QPS
source latency
connection pool
CPU
I/O
errors
timeouts
```

A caching incident spans both systems.

------------------------------------------------------------------------

# Hands-On Lab

## 48. Lab Architecture

**Offline simulation first:** copy the Section 38 module and save the following Section 49 script as `cache_lab.py`. It uses a thread-safe in-memory cache model and synthetic source only, explicitly not real Redis. Run with `python cache_lab.py`. The integrated lab tests hit/miss, source update/invalidation, negative TTL, local concurrent burst and failure cases. All assertions must pass; no external database is needed. The live sequential exercise is separate in Section 50 and is deferred in this review.

------------------------------------------------------------------------

## 49. Simulated Source

```python
import threading
import time
import uuid
from concurrent.futures import ThreadPoolExecutor
from cache_aside import (CacheAside, CacheUnavailable, Observation,
                         SourceGate, now_ms)

TENANT = "synthetic"
ID = "demo"

def require(condition, label):
    if not condition:
        raise RuntimeError("lab assertion failed: " + label)

class SimulatedSource:
    def __init__(self, delay=0):
        self.lock = threading.Lock()
        self.delay = delay
        self.reads = 0
        self.fail = False
        self.records = {(TENANT, ID): {
            "tenant": TENANT, "id": ID, "name": "Example",
            "status": "active", "version": 1}}

    def __call__(self, tenant, identifier, *, timeout):
        with self.lock:
            self.reads += 1
            if self.fail or self.delay >= timeout:
                raise TimeoutError("simulated source deadline")
            value = self.records.get((tenant, identifier))
            obs = Observation(dict(value) if value is not None else None, now_ms())
        time.sleep(self.delay)
        return obs

    def update(self, status):
        with self.lock:
            value = self.records[(TENANT, ID)]
            value["status"] = status
            value["version"] += 1

class MemoryCache:
    """Synthetic, thread-safe command model; NOT a Redis engine."""
    def __init__(self):
        self.lock = threading.Lock()
        self.data = {}
        self.fail = set()

    def _get(self, key):
        if key in self.data and self.data[key][1] <= now_ms():
            del self.data[key]
        return self.data.get(key)

    def get(self, key):
        with self.lock:
            if "get" in self.fail:
                raise CacheUnavailable("simulated read error")
            item = self._get(key)
            return item[0] if item else None

    def set(self, key, raw, *, nx, pxat):
        with self.lock:
            if "set" in self.fail:
                raise CacheUnavailable("simulated population error")
            if nx and self._get(key):
                return None
            self.data[key] = (raw, pxat)
            return True

    def unlink(self, key):
        with self.lock:
            if "unlink" in self.fail:
                raise CacheUnavailable("simulated invalidation error")
            if self._get(key):
                del self.data[key]
                return 1
            return 0

    def pttl(self, key):
        with self.lock:
            item = self._get(key)
            return max(0, item[1]-now_ms()) if item else -2

def run_demo(cache, namespace):
    source = SimulatedSource()
    app = CacheAside(cache, source, SourceGate(2, 20, 10), namespace)
    require(app.get(TENANT, ID)["version"] == 1 and source.reads == 1,
            "first miss")
    require(app.get(TENANT, ID)["version"] == 1 and source.reads == 1,
            "second hit")
    require(0 < cache.pttl(app.key(TENANT, ID)) <= 300_000, "positive TTL")
    source.update("inactive")
    require(app.get(TENANT, ID)["version"] == 1, "stale before invalidation")
    app.invalidate_after_commit(TENANT, ID)
    require(app.get(TENANT, ID)["version"] == 2 and source.reads == 2,
            "fresh refill")
    require(app.get(TENANT, "absent") is None, "confirmed missing")
    before = source.reads
    require(app.get(TENANT, "absent") is None and source.reads == before,
            "negative hit")
    require(0 < cache.pttl(app.key(TENANT, "absent")) <= 15_000,
            "bounded negative TTL")
    return dict(app.metrics)

def expect_error(action, expected):
    try:
        action()
    except expected:
        return
    raise RuntimeError("expected failure did not occur")

def run_offline():
    namespace = "tutorial:chapter12:" + uuid.uuid4().hex
    print("Sequential observations:", run_demo(MemoryCache(), namespace))

    # Compare uncoalesced miss burst with a single shared process.
    source = SimulatedSource(delay=0.05)
    cache = MemoryCache()
    barrier = threading.Barrier(8, timeout=2)
    def naive(_):
        # Controlled offline comparison only: no Redis/source network access.
        require(cache.get("offline:burst") is None, "synchronized miss")
        barrier.wait()
        return source(TENANT, ID, timeout=0.5)
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(naive, range(8)))
    require(source.reads == 8, "uncoalesced reads")
    source = SimulatedSource(delay=0.05)
    app = CacheAside(MemoryCache(), source, SourceGate(2, 20, 10), namespace)
    barrier = threading.Barrier(8, timeout=2)
    def protected(_):
        barrier.wait()
        return app.get(TENANT, ID)
    with ThreadPoolExecutor(max_workers=8) as pool:
        values = list(pool.map(protected, range(8)))
    require(len(values) == 8 and source.reads == 1, "local coalescing")
    print("Offline burst: 8 uncoalesced reads vs 1 coalesced source read")

    cache, source = MemoryCache(), SimulatedSource()
    app = CacheAside(cache, source, SourceGate(2, 20, 10), namespace)
    cache.fail.add("get")
    expect_error(lambda: app.get(TENANT, ID), CacheUnavailable)
    require(source.reads == 0, "fail closed by default")
    app = CacheAside(cache, source, SourceGate(1, 1, 1), namespace, fallback=True)
    require(app.get(TENANT, ID)["version"] == 1, "admitted fallback")
    cache.fail.clear()
    source.fail = True
    app = CacheAside(cache, source, SourceGate(2, 20, 10), namespace)
    expect_error(lambda: app.get(TENANT, ID), TimeoutError)
    require(cache.get(app.key(TENANT, ID)) is None, "no cached error")
    source.fail = False
    cache.fail.add("set")
    require(app.get(TENANT, ID)["version"] == 1, "source success despite cache write failure")
    require(app.metrics["population_error"] == 1, "population error counted")
    cache.fail.clear()
    key = app.key(TENANT, ID)
    require(cache.set(key, b"{broken", nx=True, pxat=now_ms()+60_000), "inject synthetic corrupt value")
    require(app.get(TENANT, ID)["version"] == 1, "source fallback on invalid bytes")
    require(cache.get(key) == b"{broken", "no unsafe blind deletion")
    cache.fail.add("unlink")
    expect_error(lambda: app.invalidate_after_commit(TENANT, ID), CacheUnavailable)
    require(cache.get(key) is not None, "failed invalidation remains outstanding")
    print("Offline fault scenarios passed")

if __name__ == "__main__":
    run_offline()
```

The synthetic source records the observation when it takes a snapshot, not after sleeping, and uses a lock for its call count and writes. The eight-worker comparison is deliberately small, offline and deterministic in workload; observed 8 vs 1 source reads illustrates local coalescing, not expected production throughput or cross-process performance.

------------------------------------------------------------------------

## 50. Lab Cache Function

**Optional live sequential lab (deferred).** Use a verified dedicated disposable Redis Software database with no customer data or other writers, engine 7.0+, approved scoped lab identity, TLS and database UID review. Never point at production. Use the exact Chapter 11 `ttl_connection.py` helper (Section 37), configured against the disposable endpoint; confirm command support and ACL for GET, SET, PTTL, UNLINK, EXISTS and connection commands. Copy the Section 38 module and Section 49 script, then save as `live_cache_lab.py`. It runs only the small sequential demo, not the offline fault/concurrency tests, uses unique synthetic run scope with only confirmed NX-created keys, and exact-key cleanup. A timeout/ambiguous create or cleanup uncertainty aborts; isolate the disposable DB for owner verification. The lab does not use broad pattern deletions or disabled TLS.

```python
import uuid
from cache_aside import RedisAdapter
from cache_lab import run_demo
from ttl_connection import connect_approved

class TrackedLabCache:
    """Sequential lab only, in an exclusive disposable database."""
    def __init__(self, client, prefix):
        self.client = client
        self.adapter = RedisAdapter(client)
        self.prefix = prefix + ":"
        self.owned = set()
        self.uncertain = False

    def scope(self, key):
        if not key.startswith(self.prefix):
            raise RuntimeError("key outside lab run")

    def get(self, key):
        self.scope(key)
        return self.adapter.get(key)

    def pttl(self, key):
        self.scope(key)
        return self.client.pttl(key)

    def set(self, key, raw, *, nx, pxat):
        self.scope(key)
        if nx is not True:
            raise RuntimeError("creation must use NX")
        if self.uncertain:
            raise RuntimeError("previous create uncertain; stop")
        self.uncertain = True
        try:
            reply = self.adapter.set(key, raw, nx=True, pxat=pxat)
        except Exception:
            raise RuntimeError("ambiguous lab create; stop") from None
        if reply is True:
            self.owned.add(key)
            self.uncertain = False
            return reply
        if reply is None or reply is False:
            if key in self.owned:
                self.owned.discard(key)
                # Unexpected reappearance makes ownership uncertain.
            else:
                self.uncertain = False
            raise RuntimeError("unexpected key collision; stop")
        raise RuntimeError("ambiguous SET reply")

    def unlink(self, key):
        self.scope(key)
        if key not in self.owned:
            raise RuntimeError("not a confirmed lab create")
        return self.adapter.unlink(key)

    def cleanup(self):
        failed = self.uncertain
        for key in self.owned:
            try:
                if self.adapter.unlink(key) not in (0, 1) or self.client.exists(key) != 0:
                    failed = True
            except Exception:
                failed = True
        if failed:
            raise RuntimeError("cleanup uncertain; isolate disposable DB for owner")

if __name__ == "__main__":
    client = connect_approved("DISPOSABLE CACHE-ASIDE LAB")
    namespace = "tutorial:chapter12:" + uuid.uuid4().hex
    tracked = TrackedLabCache(client, namespace)
    try:
        print("Live sequential observations:", run_demo(tracked, namespace))
    finally:
        try:
            tracked.cleanup()
        finally:
            client.close()
```

Execute only after prerequisites, via `python live_cache_lab.py`. Keep command result, endpoint/database UID (restricted record), engine/client version, observed TTL and cleanup outcome; do not log credentials or customer data. Failure/timeout is incomplete acceptance, not success. If the process stops unexpectedly, keys have bounded absolute TTL; the owner verifies isolation and retires the disposable DB through approved lifecycle.

------------------------------------------------------------------------

## 51. Lab 1 --- First Read

The integrated run_demo starts from a unique namespace and requests the synthetic ID. It expects a version-1 source response and exactly one source read. No preemptive deletion of static/shared keys is required.

------------------------------------------------------------------------

## 52. Lab 2 --- Second Read

The second read returns version 1 while the source call count stays unchanged. This is an eligible validated cache hit, not simply a non-nil GET.

------------------------------------------------------------------------

## 53. Lab 3 --- Verify Redis

The lab checks positive PTTL no greater than 300,000 ms for the exact owned key. Source-observation reserve and negative jitter mean actual TTL is normally shorter. No namespace sweep is needed.

------------------------------------------------------------------------

# Part 28 --- Update Lab

## 54. Update Source

The synthetic source updates status and increments its version under a mutex. The existing eligible cache entry still returns version 1 until invalidation or expiry. This explicitly demonstrates bounded staleness, not read-your-write consistency.

------------------------------------------------------------------------

## 55. Invalidate

run_demo invokes the exact-key invalidation helper after the simulated source update. The next read returns version 2 and increments the source read count. Real writes require durable event handling as in Section 39; do not rely on an in-memory call alone.

------------------------------------------------------------------------

# Part 29 --- Missing Record Lab

## 56. Query Missing ID

Without negative caching, repeated confirmed absent lookups enter the source gate again. A production design must distinguish true absence from errors, and consider random-ID request/cardinality abuse. The test suite can disable negative caching with negative=False.

------------------------------------------------------------------------

## 57. Add Negative Cache

run_demo requests a synthetic absent ID twice. The first stores a typed nil-value envelope under the same scoped key; the second returns a negative hit without incrementing source reads. PTTL must be positive and at most 15,000 ms (including reserve). Creation must invalidate this same key; no separate missing-key variant.

------------------------------------------------------------------------

# Part 30 --- Stampede Lab

## 58. Simulate Concurrent Misses

Run only the offline run_offline function in Section 49. Eight simulated workers synchronize on a barrier to demonstrate eight uncoalesced source reads, then use a shared CacheAside object to demonstrate one source read when all callers fit the wait budget. Synthetic source latency is controlled (50 ms). This is not a live load test; live source/proxy stress requires separate approved workload, stop criteria, and an isolated environment.

------------------------------------------------------------------------

## 59. Analyze

Compare total requests, source reads, rejected/waiting requests, latency and source admission. Single-flight reduces duplicate reads in one process when the leader succeeds in time; expired locks, missing fills, multiple instances and failures can still create concurrent work. Do not extrapolate the synthetic 8:1 ratio to a fleet. Rate limiting and concurrency budgets are still necessary.

------------------------------------------------------------------------

# Part 31 --- Single-Flight Lab Concept

## 60. Acquire Loader Lock

The executable baseline uses local striped locks, not Redis distributed leases. For a fleet-level design, the lease acquisition command in Section 24 is example syntax only. Confirm success, recheck cache, observe a hard loader deadline, and handle ambiguous acquisition or expiry without treating yourself as owner. A separate non-production distributed lease lab must validate failover, late publishers, ownership, slot routing, source budgets and release behavior.

------------------------------------------------------------------------

## 61. Safe Release Concept

Atomic token-matched single-key release (conceptual Lua; not executed by the live sequential exercise). The ownership rule is described in [Redis distributed lock safety](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/); this example expresses the rule with a separate early-return implementation:

```lua
local leaseKey = KEYS[1]
local expectedOwner = ARGV[1]
local observedOwner = redis.call("GET", leaseKey)
if observedOwner ~= expectedOwner then
    return 0
end
return redis.call("DEL", leaseKey)
```

Pass exactly the approved lease key as KEYS[1] and unique token as ARGV[1], never dynamically generate keys within the script. EVAL is atomic with respect to other Redis commands but scripts are not a rollback mechanism. Return 1 means this token was removed; 0 means absent/different token. A timeout does not establish release. A token mismatch must never trigger unconditional deletion. This is a release primitive, not distributed consistency or late-fill fencing.

------------------------------------------------------------------------

# Failure Injection

## 62. Failure 1 --- Redis Read Failure

The offline model raises a synthetic CacheUnavailable for GET. With default fallback disabled, the request fails and source reads remain zero; with explicit approval, one source admission succeeds under its gate. Do not stop or disconnect a real shared Redis database to demonstrate failure.

------------------------------------------------------------------------

## 63. Failure 2 --- Source Failure on Miss

The offline model raises a synthetic source timeout on miss. The request fails and no cache entry is written. A production driver must enforce its actual query/API deadline; a Python exception model does not demonstrate server-side cancellation.

------------------------------------------------------------------------

## 64. Failure 3 --- Cache Population Failure

The offline model raises an approved transient SET failure after a successful source read. The response remains eligible, and the population_error counter increments. Do not retry an ambiguous fill automatically or confuse invalid payload/ACL errors with transient transport failure.

------------------------------------------------------------------------

## 65. Failure 4 --- Invalidation Failure

The offline model raises a synthetic UNLINK failure. The helper propagates it instead of returning success; the durable dispatcher would retain the event and reconcile/replay within an approved budget. Source commit remains authoritative; TTL/hard serve deadlines are safety nets, not proofs of consistency.

------------------------------------------------------------------------

## 66. Failure 5 --- Stampede

Use the offline controlled eight-worker burst in Section 58. Do not generate 1,000 requests against a live environment without approved load-test scope. For production review compare source gate rejects, source concurrency, wait budget, miss distribution and peak replica count; scale testing is separate.

------------------------------------------------------------------------

## 67. Failure 6 --- Stale Repopulation Race

Tabletop/controlled regression: A reads source V1, writer commits V2 and deletes the key, A then inserts V1 with NX while key absent. NX succeeds in that timeline. The absolute observed-at deadline caps V1's lifetime but does not meet read-after-write consistency. Record this limitation, do not simply claim solved by locks, and review Chapter 13's generation/invalidation protocol.

------------------------------------------------------------------------

## 68. Failure 7 --- Corrupt Cached JSON

The offline script puts an invalid synthetic JSON value only in its isolated MemoryCache, verifies source fallback and confirms the original invalid bytes were not unconditionally removed. The absence of a blind delete protects against deleting a newer concurrent replacement. A persistent invalid observation requires alerting, scoped review and safe conditional repair.

------------------------------------------------------------------------

## 69. Failure 8 --- Retry Storm

Scenario:

``` text
Redis fails
all app instances retry Redis repeatedly
then retry source repeatedly
```

Result:

``` text
Redis recovery pressure
source overload
thread/pool exhaustion
```

Use bounded retry budgets.

------------------------------------------------------------------------

## 70. Failure 9 --- Cache Key Collision

Two services use:

``` text
profile:1001
```

with incompatible schemas.

Result:

``` text
cross-service corruption
decode errors
incorrect responses
```

Fix:

``` text
service-specific namespace
schema version
```

------------------------------------------------------------------------

## 71. Failure 10 --- TTL Too Long

Invalidation silently fails.

TTL:

``` text
24 hours
```

Business freshness:

``` text
5 minutes
```

Result:

``` text
unacceptable stale data
```

TTL must be a defensible fallback bound.

------------------------------------------------------------------------

# Troubleshooting

## 72. Hit Ratio Suddenly Drops

Check:

``` text
deployment changed key format?
TTL changed?
mass expiration?
evictions?
Redis restarted/recovered?
cache writes failing?
working set changed?
```

------------------------------------------------------------------------

## 73. Source QPS Suddenly Rises

Check:

``` text
cache hit ratio
Redis errors
expiration wave
evictions
cache population errors
new application instances
key-version rollout
```

------------------------------------------------------------------------

## 74. Stale Data Reported

Check:

``` text
source current value
cached value
TTL
last source update
invalidation logs
cache population race
schema/version
```

------------------------------------------------------------------------

## 75. Redis Healthy but Source Overloaded

Possible causes:

``` text
low hit ratio
TTL too short
stampede
negative misses
key mismatch
cache not populated
```

Redis health alone does not prove the caching layer is effective.

------------------------------------------------------------------------

## 76. High Redis Traffic but Low Hit Ratio

Check:

``` text
many one-time keys
poor cacheability
too-short TTL
key cardinality explosion
repeated misses
lock polling
```

Caching every request pattern may waste Redis capacity.

------------------------------------------------------------------------

# Production Runbooks

## 77. Runbook --- Cache Hit Ratio Drop

1. Identify service, namespace and impacted SLO. Compare request-level hit, negative hit, miss, invalid and error fractions with baseline; do not use Redis uptime alone.
2. Correlate expiry, eviction, key-schema rollout, population errors, Redis latency, source QPS and source capacity. Confirm metric scope and reset behavior.
3. Contain source load using approved admission/rate limits and retry budgets. Never force a mass refill or TTL extension.
4. Correct creation/invalidation/serialization code, canary changes, validate freshness, source saturation and latency, and document recovery.

------------------------------------------------------------------------

## 78. Runbook --- Cache Stampede

1. Identify hot logical entity/namespace without exposing sensitive identifiers; confirm synchronized expiry/eviction and source-read amplification.
2. Apply approved source protection, short bounded wait, coalescing and retry limits. Serve stale only if a hard freshness policy permits.
3. Confirm lease/local lock scope, failover and source gate behavior; avoid indefinite spin or lock renewal.
4. Gradually refill/cache warmup within source headroom; verify jitter fits freshness budget. Load-test in isolation, validate latency, source capacity and coalescing outcomes.

------------------------------------------------------------------------

## 79. Runbook --- Stale Cache

1. Confirm owner, affected tenant/representation, source version, observation age, allowed freshness and incident scope in restricted evidence. Do not dump patient/session payloads into logs.
2. Review source lag, invalidation events/outbox lag, delayed fills, source versions, TTL/absolute expiry and deployment.
3. If correctness at risk use approved authoritative fallback or fail closed. Only owner-approved exact scoped repair/invalidation with source headroom and conditional protection; do not delete wildcard keys.
4. Fix consistency protocol, test reordered concurrent writes and failover, and verify actual source freshness.

------------------------------------------------------------------------

## 80. Runbook --- Redis Cache Outage

1. Confirm endpoint/database scope, authentication, proxy/shard health and errors; distinguish transport from configuration failures.
2. Measure offered bypass demand, source headroom and fleet replica count. Enforce pre-approved source admission or fail closed; no unlimited fallback.
3. Limit retries, protect upstream services and restore Redis gradually. Never use FLUSHALL/FLUSHDB or mass preload during recovery.
4. Observe source QPS/concurrency/error rate and application latency/freshness. Verify population and invalidation recovery before expanding traffic.

------------------------------------------------------------------------

## 81. Runbook --- Invalidation Failure

1. Confirm source commit version and event ID. Inspect durable outbox/CDC delivery lag, failures and replay state.
2. Determine affected representations, including negative entries. Verify freshness impact and current source version; avoid accessing unrelated identities.
3. Use bounded, approved event replay/conditional invalidation where appropriate, within source limits. An UNLINK 0 confirms absence at execution, not future consistency; timeout is ambiguous.
4. Verify event acknowledgement/reconciliation, subsequent fresh eligible reads, and stale-repopulation regression. If strict-current data is required, route authoritative reads/fail closed until resolved.

------------------------------------------------------------------------

# Part 32 --- Production Design Template

## 82. Cache-Aside Design

``` text
Service:
Entity:
Source of truth:
Cache namespace:
Serialization:
Schema version:
Positive TTL:
TTL jitter:
Negative caching:
Negative TTL:
Invalidation trigger:
Single-flight:
Lock TTL:
Redis timeout:
Source timeout:
Redis retry:
Source retry:
Fail-open policy:
Source fallback limit:
Hit-ratio target:
Freshness requirement:
Monitoring:
Owner:
Runbook:
```

------------------------------------------------------------------------

# Part 33 --- SLO Considerations

## 83. Cache SLO Is Not Just Redis Uptime

A caching layer can be:

``` text
Redis available
```

but still fail its purpose because:

``` text
hit ratio collapsed
data is stale
cache population is broken
source is overloaded
```

Service objectives should consider:

``` text
request latency
cache effectiveness
freshness
fallback health
```

------------------------------------------------------------------------

# Production Acceptance Checklist

## 84. Cache-Aside Readiness

-   [ ] Source of truth documented.
-   [ ] Cache namespace documented.
-   [ ] Tenant and representation scope, authorization and key schema verified.
-   [ ] Serialization defined.
-   [ ] Positive TTL documented.
-   [ ] TTL jitter reviewed.
-   [ ] Freshness requirement documented.
-   [ ] Invalidation workflow documented.
-   [ ] Source-first write ordering reviewed.
-   [ ] Invalidation failure behavior and durable commit/event replay defined.
-   [ ] Stale-fill race, consistency decision, authoritative fallback and hard serve deadline validated.
-   [ ] Negative caching decision documented.
-   [ ] Negative TTL documented if used.
-   [ ] Stampede risk reviewed.
-   [ ] Single-flight strategy defined where needed.
-   [ ] Lock ownership/release safe if locking is used.
-   [ ] Redis timeout documented.
-   [ ] Source timeout documented.
-   [ ] Redis retry bounded.
-   [ ] Source retry bounded.
-   [ ] Fail-open behavior capacity-tested at fleet scale, with rate and concurrency quotas.
-   [ ] Redis errors distinguished from misses.
-   [ ] Decode errors handled.
-   [ ] Cache population errors handled.
-   [ ] Hit/miss metrics available.
-   [ ] Source fallback metrics available.
-   [ ] Cache latency available.
-   [ ] Source latency available.
-   [ ] Hit-ratio-drop runbook available.
-   [ ] Stampede runbook available.
-   [ ] Stale-cache runbook available.
-   [ ] Redis-outage runbook available.
-   [ ] Invalidation-failure runbook available.

------------------------------------------------------------------------

# Knowledge Validation

## 85. Questions

You should be able to answer:

1.  What is cache-aside?
2.  Who owns source fallback in cache-aside?
3.  What happens on a cache hit?
4.  What happens on a cache miss?
5.  Why should cached values usually have TTLs?
6.  Why is Redis not normally the source of truth in this pattern?
7.  Why should cache keys be namespaced?
8.  Why can schema versioning be useful?
9.  What is a cache hit ratio?
10. Why is hit ratio alone insufficient?
11. What is a common source-update/invalidation order?
12. Why is invalidation often simpler than rewriting the cache?
13. What does a source-observation deadline bound, and what consistency race remains?
14. What is negative caching?
15. Why should negative TTL often be short?
16. What is a cache stampede?
17. What is single-flight?
18. Why must a loader lock expire?
19. Why must lock release verify ownership?
20. Why can fail-open overload the source?
21. What is the difference between a Redis miss and Redis error?
22. What should happen if source read succeeds but cache population
    fails?
23. What is the stale-repopulation race?
24. Why do cache and source need separate latency metrics?
25. Why should cache outage recovery consider source-system capacity?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 86. Lab Completion

-   [ ] Implemented simulated source.
-   [ ] Implemented basic cache-aside function.
-   [ ] Demonstrated first-read miss.
-   [ ] Demonstrated second-read hit.
-   [ ] Verified cached value.
-   [ ] Verified TTL.
-   [ ] Updated source.
-   [ ] Demonstrated stale cached copy before invalidation.
-   [ ] Invalidated key.
-   [ ] Demonstrated fresh repopulation.
-   [ ] Demonstrated repeated missing-record source reads.
-   [ ] Implemented/reviewed negative caching.
-   [ ] Simulated concurrent misses.
-   [ ] Measured source-read amplification.
-   [ ] Reviewed single-flight lock acquisition.
-   [ ] Reviewed ownership-safe lock release.
-   [ ] Completed Redis-read-failure scenario.
-   [ ] Completed source-failure scenario.
-   [ ] Completed cache-population-failure scenario.
-   [ ] Completed invalidation-failure scenario.
-   [ ] Completed stampede scenario.
-   [ ] Reviewed stale-repopulation race.
-   [ ] Completed corrupt-cache scenario.
-   [ ] Reviewed retry storm.
-   [ ] Reviewed key collision.
-   [ ] Reviewed excessive TTL.
-   [ ] Reviewed all production runbooks.
-   [ ] Live lab exact-key cleanup and actual engine/TLS acceptance independently verified (pending).

------------------------------------------------------------------------

# 87. Lab Cleanup

The offline cache is in memory only and does not touch Redis. For the optional live sequential lab, the tracked adapter attempts UNLINK only on exact confirmed NX-created keys in its unique disposable namespace and checks EXISTS; already expired keys are valid cleanup outcomes. Ambiguous writes, unexpected collision or incomplete cleanup block acceptance; do not guess ownership. Never delete keys via wildcard/SCAN, use KEYS, FLUSHDB or FLUSHALL. Owner must confirm the disposable database remains isolated and retire it if cleanup cannot be established.

------------------------------------------------------------------------

# 88. Key Takeaways

1.  Cache-aside keeps Redis outside the authoritative data store and
    lets the application control caching.
2.  A cache hit avoids the source read.
3.  A cache miss reads the source and populates Redis.
4.  Source-observation-based hard expiry provides a time bound, not write consistency.
5.  Source updates commonly invalidate the cache rather than attempting
    dual-write synchronization.
6.  Redis misses and Redis failures are different operational events.
7.  Cache population failure does not always need to fail a successful
    source read.
8.  Fail-open behavior can overload the source and must be
    capacity-engineered.
9.  Negative caching protects sources from repeated nonexistent-key
    lookups.
10. Popular-key expiration can create a cache stampede.
11. Single-flight can reduce duplicate source reads during concurrent
    misses.
12. Lock ownership must be validated before release.
13. Read/write races can repopulate stale data even after invalidation.
14. Cache effectiveness requires application, Redis, and source
    observability together.
15. Cache-aside is simple conceptually but requires deliberate failure
    engineering in production.

------------------------------------------------------------------------

# 89. References

**Official references** (verify exact deployed version and topology):

- [Cache-aside architecture](https://redis.io/docs/latest/develop/use-cases/cache-aside/)
- [redis-py cache-aside example](https://redis.io/docs/latest/develop/use-cases/cache-aside/redis-py/)
- [redis-py production usage and retries](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [redis-py error handling](https://redis.io/docs/latest/develop/clients/redis-py/error-handling/)
- [redis-py connection configuration](https://redis.io/docs/latest/develop/clients/redis-py/connect/)
- [GET](https://redis.io/docs/latest/commands/get/)
- [SET and absolute expiration](https://redis.io/docs/latest/commands/set/)
- [DEL](https://redis.io/docs/latest/commands/del/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [TTL](https://redis.io/docs/latest/commands/ttl/)
- [EVAL](https://redis.io/docs/latest/commands/eval/)
- [Lua scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [Distributed lock safety and ownership](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/)
- [Multi-key and slot behavior](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [INFO counters](https://redis.io/docs/latest/commands/info/)
- [Eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [redis-py connection API](https://redis.readthedocs.io/en/stable/connections.html)
- [redis-py 5.2 exception hierarchy](https://redis.readthedocs.io/en/v5.2.0/exceptions.html)
- [redis-py 5.2 command API](https://redis.readthedocs.io/en/v5.2.1/commands.html)

**Validation boundary:** full documentation/static review and offline simulated tests; no live Redis Software, TLS, redis-py integration, real source query, production load, HA/failover or distributed lease execution. Live acceptance remains pending.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 13 --- Cache Updates, Invalidation & Consistency](13-cache-updates-invalidation-consistency.md)**

Chapter 13 will go deeper into:

-   invalidation strategies
-   delete vs update
-   write ordering
-   concurrent readers/writers
-   stale repopulation
-   delayed double delete
-   version-based protection
-   event-driven invalidation
-   CDC-driven invalidation
-   multi-instance applications
-   partial updates
-   failure windows
-   consistency models
-   failure injection
-   production invalidation runbooks
