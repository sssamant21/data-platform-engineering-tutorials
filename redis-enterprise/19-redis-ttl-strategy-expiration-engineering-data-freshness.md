# Chapter 19 — Redis TTL Strategy, Expiration Engineering & Data Freshness

[← Previous · 18](18-redis-hot-keys-big-keys-workload-skew-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 20 →](20-redis-cache-invalidation-consistency-change-propagation.md)

Build on [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md) (TTL commands, replacement and jitter). This chapter covers freshness policy and namespace migration.

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 2 — Caching & Application Engineering\
**Level:** Intermediate → Production Cache Reliability Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** TTL design, expiration behavior, freshness contracts, TTL
jitter, synchronized-expiration reproduction, sliding vs. absolute
expiration, soft/hard TTL, refresh-ahead, stale-data analysis, failure
injection, observability, troubleshooting, runbooks, and production
acceptance

------------------------------------------------------------------------

# 1. Objective

TTL is not merely a Redis configuration value.

A Redis TTL limits key retention; application-level validation and invalidation enforce the freshness contract. Neither a TTL nor a cache hit proves that a value is current.

A cache designer must answer:

``` text
How stale may this data become?
How frequently may the source be queried?
What happens when the key expires?
Can stale data be served?
Can expiration be extended by access?
Should expiration occur at a business deadline?
What happens when thousands of keys expire together?
```

By the end, you should be able to:

-   Explain TTL and expiration semantics.
-   Distinguish TTL from eviction.
-   Define freshness by data class.
-   Choose absolute, relative, sliding, soft, and hard expiration
    strategies.
-   Apply TTL jitter.
-   Prevent synchronized expiration.
-   Understand hot-key expiration risk.
-   Integrate refresh-ahead.
-   Use stale-while-revalidate safely.
-   Design negative-cache TTLs.
-   Model source load caused by expiration.
-   Observe expiration behavior.
-   Test expiration storms.
-   Troubleshoot stale-data and miss-spike incidents.
-   Build production runbooks and acceptance criteria.

Prerequisites: [Chapter 02 (secure connections)](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 11 (TTL command fundamentals and secured lab connector)](11-ttl-expiration-cache-freshness-engineering.md), [Chapter 12 (cache-aside)](12-cache-aside-pattern.md), [Chapter 13 (invalidation and versions)](13-cache-updates-invalidation-consistency.md), [Chapter 15 (source protection)](15-cache-stampede-thundering-herd-source-protection.md), [Chapter 16 (warming and refresh)](16-cache-warming-refresh-ahead-cold-start-engineering.md), [Chapter 17 (eviction)](17-redis-eviction-policies-memory-pressure-cache-survival-engineering.md), and [Chapter 18 (hot/big keys)](18-redis-hot-keys-big-keys-workload-skew-engineering.md). Chapter 11 teaches command semantics; this chapter designs and tests policy. All numeric values below are illustrative, not production defaults.

------------------------------------------------------------------------

# 2. Core Production Principle

TTL controls two competing costs:

``` text
long TTL
 -> fewer source reads
 -> greater staleness risk
```

and:

``` text
short TTL
 -> fresher data
 -> more source reads
 -> more regeneration
 -> greater stampede risk
```

There is no universally correct TTL.

The correct value depends on:

``` text
business freshness requirement
source cost
request rate
update frequency
invalidation capability
failure behavior
hotness
```

These are tendencies, not guarantees. A source read may itself be stale (replica lag, snapshot age, invalidation delay); eviction and failed regeneration can increase loads independently of TTL. Treat TTL as a ceiling on reuse, not an obligation to serve until it expires.

------------------------------------------------------------------------

# Part 1 --- TTL Fundamentals

## 3. Relative Expiration

`SET key value EX 300` atomically sets a value and a relative expiration of 300 seconds on an isolated synthetic key. `PX` uses milliseconds. Plain successful `SET` replaces the existing TTL unless an expiration option or `KEEPTTL` is used. `EX`/`PX` require positive values. Do not execute these command forms against a shared or production key; use the scoped lab below.

------------------------------------------------------------------------

## 4. Millisecond TTL

`PTTL key` returns remaining milliseconds. `TTL key` returns remaining whole seconds (rounded); zero is not proof of absence. `EXPIRETIME` and `PEXPIRETIME` (Redis engine 7.0+) return absolute Unix deadlines in seconds/milliseconds, useful for checking unchanged deadlines. Verify deployed Redis Software command support, ACLs and topology before use.

------------------------------------------------------------------------

# Part 2 --- TTL Return Values

## 5. Interpret Carefully

| Result | TTL / PTTL meaning |
|---|---|
| `-2` | Missing key at the instant of inspection. |
| `-1` | Key exists without key-level expiration. |
| `>= 0` | Remaining lifetime in seconds / milliseconds, respectively. |

`EXPIRETIME`/`PEXPIRETIME` use the same missing/persistent sentinels. `HEXPIRE`/`HPTTL` (engine 7.4+) concern individual hash fields, return per-field results, and have separate missing-field/key semantics. A field TTL is not a whole-key TTL. An inspection result is not a subsequent-read guarantee.

------------------------------------------------------------------------

# Part 3 --- Expiration vs. Eviction

## 6. Expiration

Redis removes expired keys passively on access and actively by background sampling. An expired key can still occupy memory until physical reclamation; do not infer instantaneous reclamation or a privacy-erasure SLA from logical expiry. Expiration deadlines are absolute wall-clock timestamps internally; clock jumps and skew matter. Nonpositive `EXPIRE`/`PEXPIRE` or a past absolute deadline deletes a key, rather than scheduling normal expiration (`del` rather than `expired` event). On ordinary primary/replica deployments the primary propagates synthesized deletion; failover, restore, replication lag and geo-distribution require explicit consistency and time validation. Do not extrapolate this behavior to Active-Active without checking its product semantics.

------------------------------------------------------------------------

## 7. Eviction

Eviction is driven by memory policy and memory pressure.

A key may be evicted before its TTL.

Chapter 17 covers eviction engineering in depth.

A `noeviction` setting can reject writes under memory pressure; it does not make keys durable or guarantee availability. Time expiration still operates.

------------------------------------------------------------------------

# Part 4 --- Freshness Contract

## 8. Start With Business Semantics

Define a maximum age measured from a verified authoritative source observation, not when Redis was populated. Record object/tenant/authorization scope, source version, observation timestamp and source's consistency level; if the source is a lagging replica, budget or reject the lag. Newer writes may occur after that observation: TTL alone does not guarantee read-your-writes or strict current state. For these, use an authoritative read or proven version/invalidation protocol.

Define tolerated observation age, latest absolute business cutoff, clock-skew and response-transit margin, allowed stale interval, negative-result semantics, memory budget and source admission. Enforce eligibility again at response time including L1 caches and restored backups; fail closed when required evidence is absent. The relevant business/data owner approves the contract and failure fallback.

------------------------------------------------------------------------

# Part 5 --- Data Classes

## 9. Example Classification

``` text
Class A -> seconds-level freshness
Class B -> minutes-level freshness
Class C -> hours-level freshness
Class D -> effectively immutable/reference data
```

Different classes should not automatically share one TTL.

Examples only: strict authorization, entitlement, time-sensitive clinical or financial decisions may require authoritative current state and no stale fallback; catalog/reference data may tolerate bounded lag. A versioned immutable object differs from the mutable pointer to its latest version.

------------------------------------------------------------------------

# Part 6 --- Short TTL

## 10. Benefits

``` text
shorter permitted reuse age
faster natural correction after source changes (if refill is current)
less potential stale-data exposure
```

Short TTL reduces reuse age only if cache fills use a sufficiently current observation and do not reset an old value's deadline.

------------------------------------------------------------------------

## 11. Costs

``` text
higher miss rate
more source QPS
more cache writes
more regeneration
more expiration-storm risk
```

Short TTL is not free.

------------------------------------------------------------------------

# Part 7 --- Long TTL

## 12. Benefits

``` text
higher hit ratio
lower source QPS
fewer regenerations
better tolerance of brief source slowness
```

These benefits assume that hit rates actually rise and that memory pressure, invalidations and failed refresh do not dominate.

------------------------------------------------------------------------

## 13. Risks

``` text
stale data
slow natural correction
greater dependence on invalidation
obsolete objects consuming memory
```

------------------------------------------------------------------------

# Part 8 --- Absolute Expiration

## 14. Business Deadline

For a business cutoff, derive a UTC Unix deadline from the approved business-calendar rule (including time zone and daylight-saving transitions). Use `SET ... EXAT`/`PXAT` (engine 6.2+) to publish value plus deadline, or `EXPIREAT`/`PEXPIREAT` for an existing key with a reviewed atomic compare/update where needed. A deadline is not a sliding duration. Never use absolute timestamps from an untrusted client; budget clock skew, source age, queue/response delay and reject a deadline already passed.

------------------------------------------------------------------------

# Part 9 --- Relative Expiration

## 15. Lifetime From Write

Relative `SET ... EX`/`PX` starts from the write, so a delayed fill can push serving past the age budget. Compute `hard = min(source_observed + allowed_age, business_deadline)` with a conservative clock/transit margin; set the absolute deadline or subtract elapsed time and reject nonpositive remaining TTL. Never reuse an old observation with a newly reset hard deadline.

------------------------------------------------------------------------

# Part 10 --- Sliding Expiration

## 16. Concept

Sliding expiration extends an idle deadline on access. `GET` alone does not renew expiration; `GETEX` (engine 6.2+) reads and mutates expiration and is treated as a write. `GET` followed by `EXPIRE` is a race with replacement/invalidation. Even atomic `GETEX` cannot evaluate embedded hard deadlines or versions. For sliding retention, atomically compare the current envelope/version/epoch and set the idle deadline no later than the source-derived hard cutoff. Reject unknown or expired values. A read must independently verify freshness.

------------------------------------------------------------------------

## 17. Risk

A frequently accessed key may never naturally expire.

If source changes are not invalidated correctly, sliding expiration can
create indefinite staleness.

Use only when the freshness model supports it.

Idle timeout and maximum observation age are independent. Renew only eligible entries; do not indefinitely keep stale data or renew negative results.

------------------------------------------------------------------------

# Part 11 --- Fixed Expiration

## 18. Contrast

Fixed expiration retains its original deadline across reads. Sliding may extend only the idle deadline, not the hard freshness deadline. `KEEPTTL` (engine 6.0+) preserves a deadline on replacement but does not prove the replacement is valid. Conditional EXPIRE options `NX`, `XX`, `GT`, `LT` require engine 7.0+; NX, GT and LT are mutually exclusive; persistent TTL is treated as infinite for GT/LT. These compare TTL, not object identity or version.

------------------------------------------------------------------------

# Part 12 --- Hard TTL

## 19. Definition

Hard deadline is the exclusive maximum serving time for that exact source observation. At `now >= hard` reject the value even if Redis, an L1 cache, or a recovered replica returns it. Physical key deadline should be at or before that boundary. Do not extend hard on a hit, timeout or unsuccessful refresh. A new authoritative observation under the source version/epoch protocol may establish a new hard deadline.

------------------------------------------------------------------------

# Part 13 --- Soft TTL

## 20. Definition

Soft deadline is the exclusive end of the fresh interval. For positive data: `observed <= now < soft` fresh; `soft <= now < hard` eligible only under explicit bounded stale policy; `now >= hard` never serve. Physical expiry/eviction can cause earlier misses. Soft and hard may coincide (no stale window). Redis has no built-in application soft TTL.

------------------------------------------------------------------------

# Part 14 --- Stale-While-Revalidate

## 21. Flow

On a fresh hit return only after scope/version/deadline checks. On soft expiry, if approved, serve the existing eligible value while one bounded refresh runs, using single-flight, backoff and source admission. Otherwise perform a bounded authoritative fetch or return the approved error. Refresh from a new verified source observation and publish with Chapter 13/16 version/epoch checks; a lease alone does not stop a delayed old writer.

------------------------------------------------------------------------

## 22. Business Safety

Stale serving is default-off. Never serve across authorization boundaries, known invalidation/version floors, deletion/privacy restrictions or hard cutoff. Source unavailability does not authorize stale beyond the approved bound. Measure actual served observation age; use conservative clocks and check again at response time. Strict-current paths must not depend on a stale-while-revalidate policy.

------------------------------------------------------------------------

# Part 15 --- Refresh-Ahead

## 23. Before Hard Expiration

Start scheduled or access-triggered refresh before soft/hard deadlines so expected queue and source latency fit the remaining budget. Add bounded rate/concurrency, deduplication, timeouts, jitter/backoff and suppression after failure. Do not consume the source budget on cold entries. On success atomically publish only a still-valid observation, comparing current version/epoch (Chapter 16); on failure preserve the old deadline and apply the approved fallback.

------------------------------------------------------------------------

# Part 16 --- TTL Jitter

## 24. Problem

If many keys are written together with:

``` text
TTL = 300 seconds
```

they may expire in the same future window.

------------------------------------------------------------------------

## 25. Formula

Let `H` be the maximum permitted observation age and `J` the jitter width. Select `age = H - U(0,J)` with `0 <= J < H`, and, if a fixed soft-age policy must be retained, `J <= H - soft_age`. The hard deadline is `min(observed + age, business_cutoff)`, adjusted conservatively for time uncertainty. E.g. maximum 120s, jitter 30s gives 90–120s, never above 120s. Positive jitter is acceptable only on a nominal base whose upper bound remains within the approved maximum; `120 + U(0,30)` violates a 120s hard cap.

------------------------------------------------------------------------

## 26. Symmetric Jitter

Symmetric jitter `B + U(-J,+J)` is valid only if **both** `B-J > 0` and `B+J <= H` (and the minimum meets the chosen soft-age policy). With a 300s cap, nominal 270 ± 30s gives 240–300s. Nominal 300 ± 60s does not fit. Clamp the absolute deadline to any earlier business cutoff; this can concentrate deadlines and requires independent source admission.

------------------------------------------------------------------------

# Part 17 --- Jitter Sizing

## 27. Too Small

If:

``` text
base TTL = 3600 sec
jitter = 1 sec
```

the distribution may not materially reduce a large synchronized
expiration wave.

For a synchronized cohort of 100,000 keys, a 60s jitter window spreads deadlines to an average of roughly 1,667 scheduled expirations/s, not an upper bound or forecast of source reads. Use observed histograms, demand, renewals and headroom to choose a feasible window.

------------------------------------------------------------------------

## 28. Too Large

If jitter is too large, some keys may remain cached longer than the
business freshness contract permits.

Jitter is constrained by semantics.

Large subtractive jitter increases early misses and may eliminate the soft window; size against minimum useful lifetime and source headroom. Do not extend the business cap to obtain more jitter.

------------------------------------------------------------------------

# Part 18 --- Expiration Storm

## 29. Definition

An expiration storm occurs when many useful keys expire in a short
period.

``` text
many expirations
 -> many misses
 -> source load
 -> cache writes
 -> application latency
```

Expiration itself does not call a source. Miss traffic, refresh and regeneration can do so; scheduled deadlines, actual expired-key counter and source QPS are different signals.

------------------------------------------------------------------------

# Part 19 --- Common Causes

## 30. Synchronized Population

``` text
deployment warm
batch import
scheduled refresh
cache rebuild
mass invalidation/repopulation
```

can create aligned TTLs.

The incident may happen one TTL later, not during the write event.

------------------------------------------------------------------------

# Part 20 --- Hot-Key Expiration

## 31. One Key Can Be Enough

A single key receiving 20,000 requests/sec can create a severe miss
burst when it expires.

TTL jitter does not solve the concurrency on that one key.

Use:

``` text
single-flight
refresh-ahead
stale-while-revalidate
source protection
```

Use single-flight per scoped identity plus global and per-tenant source admission; jitter across many keys does not constrain concurrent miss load for one key.

------------------------------------------------------------------------

# Part 21 --- Negative Cache TTL

## 32. Not Found Is Cacheable Sometimes

Cache authoritative, scoped absence using a typed negative envelope, not a magic value that could collide with a real result. Separate absent from permission denied, timeout, throttling and malformed/error responses. Negative entries retain observation version/epoch and a short independent hard deadline; no automatic sliding or stale serving. Use bounded admission for high-cardinality absent probes.

------------------------------------------------------------------------

## 33. Risk

If the object is created immediately afterward, clients may continue
receiving the cached negative result until invalidation or expiration.

Negative TTL should normally be shorter than ordinary positive-cache TTL
unless semantics justify otherwise.

A create/update event must invalidate or supersede the negative result using the same version/epoch protocol; short TTL is only a fallback. An old negative write racing with creation must be rejected where a newer version is known.

------------------------------------------------------------------------

# Part 22 --- Error Caching

## 34. Do Not Cache Failures Blindly

Timeout, 403, transport errors, source throttling and failed deserialization are not confirmed absence. Fail under the explicit error/fallback policy; do not write NOT_FOUND, reset a stale value's deadline or serve stale without authorization. A circuit breaker/error cache is a separate typed, bounded policy that must never masquerade as object absence.

------------------------------------------------------------------------

# Part 23 --- TTL and Source Capacity

## 35. Simple Approximation

Under an ideal fixed-TTL cache-aside model with stationary Poisson demand at rate λ requests/s for one key, instantaneous successful fill on each miss, TTL T seconds, no sliding/eviction/invalidation/retry/refresh, each cycle consists of T seconds of residence plus mean 1/λ seconds to the next request. One source fetch per cycle yields:

`source reads/s = λ / (1 + λT)`; for λ = 0 the rate is 0. At high demand (λT ≫ 1) it approaches 1/T; for sparse demand it approximates λ. Example λ = 2/s, T = 30s gives 2/61 ≈ 0.03279/s per key; 1,000 independent identical keys imply mean ~32.79/s, not a peak bound. Real source budgets include concurrent duplicate misses, refresh, retries, invalidation, hotness skew, cold starts and failures. Apply admission against measured sustainable source headroom, not this average.

------------------------------------------------------------------------

# Part 24 --- TTL and Hit Ratio

## 36. Relationship

Under the same assumptions, expected hit fraction is `λT / (1 + λT)` (60/61 ≈ 98.36% in the example; undefined for zero requests). Longer TTL can improve hits but cannot exceed freshness limits. Memory capacity, namespace churn, invalidation and workload affect realized hit ratio. Use application-level eligible hits and scope-aware metrics, not Redis hit counters alone.

------------------------------------------------------------------------

# Part 25 --- TTL and Memory

## 37. Longer Residency

Longer TTL can keep more cold objects resident.

This may:

``` text
increase memory use
increase eviction pressure
reduce space for hotter objects
```

TTL must be evaluated with Chapter 17 memory policy.

Estimate live working set with measured object sizes, age distribution and allocator/shard overhead; include replicas and growth separately. TTL is not an exact memory sizing instrument.

------------------------------------------------------------------------

# Part 26 --- TTL and Big Keys

## 38. Large Object Residency

A big key with a very long TTL can consume significant memory for a long
period.

A big key with a very short TTL can cause expensive repeated
regeneration.

Chapter 18 size analysis should influence TTL design.

------------------------------------------------------------------------

# Part 27 --- TTL and Hot Keys

## 39. Hot Data Strategy

For hot keys:

``` text
hard expiration only
```

may be less resilient than:

``` text
refresh-ahead
+
single-flight
+
bounded stale serving
```

when business semantics allow it.

------------------------------------------------------------------------

# Part 28 --- TTL and Deployment

## 40. Namespace Migration

A new cache namespace often starts with many writes close together.

If every key receives the same TTL:

``` text
deployment time + TTL
```

may become the next expiration storm.

Apply TTL distribution during warming.

Namespace version changes can invalidate the entire working set. Require gradual admission, version-aware rollback and old-generation retention boundaries; never reset stale deadlines when copying data.

------------------------------------------------------------------------

# Part 29 --- TTL and DR

## 41. Recovery Population

Disaster-recovery warming can also create synchronized future
expiration.

A recovery procedure must avoid scheduling another load spike.

After restore, preserve source-observation deadlines and reject expired or obsolete versions; do not re-age restored data. Verify clock health, invalidation catch-up, source admission and staged warm-up.

------------------------------------------------------------------------

# Part 30 --- Observability

## 42. Key Metrics

Track:

``` text
expired_keys
cache hits
cache misses
cache hit ratio
source QPS
source latency
cache writes
refresh attempts
refresh failures
stale responses
negative-cache hits
```

------------------------------------------------------------------------

## 43. Expiration Rate

`expired_keys` in `INFO stats` is cumulative for the reported identity/scope. Compute `(counter2-counter1)/elapsed_seconds` only with matching instance/shard/role and time window, valid nondecreasing counters, and no reset/restart/failover. Treat reset or missing samples as unknown; avoid double-counting proxy/database/node aggregation. Correlate with application eligible misses, eviction, source reads and refresh. Active expiration/reclamation may lag scheduled deadlines.

------------------------------------------------------------------------

## 44. Application TTL Metrics

Useful application-level metrics:

``` text
cache_write_ttl_seconds
cache_refresh_total
cache_refresh_error_total
cache_stale_served_total
cache_negative_hit_total
cache_miss_total
```

Consider histograms for TTL values rather than high-cardinality labels.

Add observation-age-at-serve (including hard-bound violations), version-floor rejection, negative-hit, refresh queue age/lag, source admission rejections, and requested vs remaining TTL histograms. Avoid tenant/object IDs or sensitive payloads in labels; aggregate approved dimensions. No stale-bound violation is acceptable for hard safety requirements.

------------------------------------------------------------------------

# Part 31 --- TTL Distribution

## 45. What to Measure

For an approved bounded read-only sample, report TTL positive/zero histogram, missing (`-2`) and persistent (`-1`) counts separately, sample size, scope, completeness, observation time and errors. Chapter 11 provides a bounded audit; SCAN is not a snapshot, COUNT is advisory, and a shard/proxy view may not cover the entire database. Do not scan production by default. A planned absolute-deadline cohort histogram is different from sampled remaining TTL or actual expiration rate.

------------------------------------------------------------------------

# Part 32 --- No-TTL Keys

## 46. Persistent Cache Entries

A cache key without expiration may remain until:

``` text
explicit deletion
eviction
database cleanup
```

If the design requires freshness, no-TTL cache entries need explicit
invalidation guarantees.

Persistent cache entries are not necessarily bugs (e.g., immutable/versioned data under a separate lifecycle); investigate unexpected -1 against the data-class policy. Do not mass-EXPIRE or delete them; repair through scoped, version-aware rollout.

------------------------------------------------------------------------

# Part 33 --- Hands-On Lab

## 47. Objectives

The required offline lab uses a deterministic single-process policy model, synthetic observation timestamps, two deadline cohorts and source-rate math. No Redis, cloud credential or production access is required. The optional isolated live lab verifies fixed and bounded sliding expiration on two synthetic keys. It does not generate expiration storms or execute failure injection against an actual source.

------------------------------------------------------------------------

## 48. Prerequisites

Use Python 3.10+ for the dependency-free model. Optional live work requires an explicitly approved exclusive disposable Redis Software database, isolated credentials with only necessary key/command permissions (PING, TIME, SET, GET, TTL/PTTL, PEXPIRETIME, EVAL including PEXPIREAT, UNLINK and EXISTS), verified TLS hostname and CA, redis-py supporting PXAT and the Chapter 11 connector, and engine 7.0+ with deployed command/script support. Confirm endpoint identity, primary routing and maintenance authorization; do not use localhost guesses, plaintext or shared DBs. Save Chapter 11's `ttl_connection.py` unchanged; its interactive prompt requires approved host, port, user and CA and securely prompts for the password. Stop on any command/ACL or time uncertainty. No retry on ambiguous writes.

------------------------------------------------------------------------

# Part 34 --- Basic TTL Lab

## 49. Create Key

The optional runner in section 52 uses one random-prefix synthetic key with `SET NX PXAT` and Redis server time for a synthetic observation; checks seconds, milliseconds, and exact absolute deadline. For real source data do not substitute Redis TIME for an authoritative source observation. Run no standalone commands on shared keys.

------------------------------------------------------------------------

# Part 35 --- Persistent-Key Lab

## 50. No Expiration

Compare `-1` (persistent) versus `-2` (missing) and nonnegative values in section 5 and Chapter 11's separately approved lab. This chapter creates no persistent live keys. The optional runner checks a unique never-created key for `-2`; unexpected results stop the lab.

------------------------------------------------------------------------

# Part 36 --- Fixed vs. Sliding Lab

## 51. Fixed Key

The runner checks whether `GET` leaves its absolute expiration unchanged. The model's hard deadline applies regardless of idle retention. If the live test expires early or a reply is ambiguous, the run is incomplete; do not retry automatically or recreate under the same prefix.

------------------------------------------------------------------------

## 52. Sliding Example

Optional isolated lab only. Save the following as `slide.lua`. This bounded single-key script compares the exact synthetic envelope before renewing, rejects unknown/persistent/invalid deadlines and caps the idle deadline. It does not prove current source version, tenant identity, ABA protection, soft-age eligibility, or distributed failure semantics. Use only with its synthetic runner, not as a production cache middleware. A production application must compare an authenticated scoped version/epoch and enforce soft/hard eligibility at response time. The Lua runtime guarantees atomic command execution with respect to other commands, not rollback on errors or cross-system atomicity. Only one mutation occurs after validation.

```lua
-- Disposable synthetic lab only; Redis engine >= 7.0.
-- Key value: 13-digit observation ms | 13-digit hard ms | synthetic payload.
if #KEYS ~= 1 or #ARGV ~= 2 then return "BAD_ARGS" end
if #ARGV[1] > 256 or #ARGV[2] > 5 or
   not string.match(ARGV[2], "^%d+$") then return "BAD_ARGS" end
local idle = tonumber(ARGV[2])
if idle < 1 or idle > 60000 then return "BAD_ARGS" end
local old = redis.call("GET", KEYS[1])
if not old then return "MISSING" end
if old ~= ARGV[1] then return "CHANGED" end
local obs_s, hard_s = string.match(old, "^(%d+)|(%d+)|synthetic$")
if not obs_s or #obs_s ~= 13 or #hard_s ~= 13 then return "BAD_VALUE" end
local obs, hard = tonumber(obs_s), tonumber(hard_s)
local t = redis.call("TIME")
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
if obs > now or hard <= obs or hard - obs > 60000 or now >= hard then
    return "BAD_DEADLINE"
end
local current = redis.call("PEXPIRETIME", KEYS[1])
if current <= now or current > hard then return "BAD_EXPIRY" end
local desired = math.min(now + idle, hard)
if desired <= current then return "UNCHANGED" end
if redis.call("PEXPIREAT", KEYS[1], string.format("%.0f", desired)) ~= 1 then
    return "NOT_TOUCHED"
end
return "TOUCHED"
```

Save as `live_ttl_lab.py` in the same directory as `slide.lua` and the Chapter 11 verified-TLS connector. The runner uses two uniquely named bounded keys, server TIME solely for synthetic timestamps, confirmed NX writes, and exact-key cleanup. It does not reuse an unverified key or scan. On unknown create/cleanup, isolate the disposable database for its owner. A timeout during touch stops the exercise, not a reason to reissue the write.

```python
"""Optional: exclusive approved disposable DB; engine 7.0+; no retries."""
from pathlib import Path
from uuid import uuid4


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(client, script):
    prefix = f"tutorial:chapter19:{uuid4().hex}:".encode()
    owned = []
    pending = None

    def server_ms():
        seconds, micros = client.time()
        return seconds * 1000 + micros // 1000

    def create(suffix, value, deadline):
        nonlocal pending
        key = prefix + suffix
        pending = key
        reply = client.set(key, value, nx=True, pxat=deadline)
        if reply is None or reply is False:
            pending = None
            raise RuntimeError("SET NX rejected; stop without deleting collision")
        require(reply is True, "unexpected SET response")
        owned.append(key)
        pending = None
        return key

    def expiry(key):
        return client.execute_command("PEXPIRETIME", key)

    def touch(key, raw):
        return client.eval(script, 1, key, raw, b"60000")

    try:
        observed = server_ms()
        hard = observed + 60000
        fixed = create(b"fixed", b"synthetic", hard)
        require(expiry(fixed) == hard, "fixed deadline")
        require(0 <= client.ttl(fixed) <= 60, "TTL seconds")
        require(0 < client.pttl(fixed) <= 60000, "PTTL milliseconds")
        require(client.get(fixed) == b"synthetic", "GET existing value")
        require(expiry(fixed) == hard, "GET changed expiry")
        require(client.pttl(prefix + b"never-created") == -2, "missing check")

        observed = server_ms()
        hard = observed + 60000
        raw = f"{observed}|{hard}|synthetic".encode()
        sliding = create(b"sliding", raw, observed + 15000)
        require(expiry(sliding) == observed + 15000, "initial idle deadline")
        require(touch(sliding, raw) == b"TOUCHED", "bounded touch")
        require(expiry(sliding) == hard, "hard cap")
        require(touch(sliding, raw) == b"UNCHANGED", "no further extension")
        require(touch(sliding, b"wrong") == b"CHANGED", "compare mismatch")
        require(expiry(sliding) == hard, "mismatch changed expiry")
    finally:
        failures = 0
        for key in owned:
            try:
                if client.unlink(key) not in (0, 1) or client.exists(key) != 0:
                    failures += 1
            except Exception:
                failures += 1
        if pending is not None or failures:
            raise RuntimeError("uncertain create/cleanup; isolate DB for owner")
    return "fixed and bounded-sliding observations confirmed; cleanup verified"


if __name__ == "__main__":
    from ttl_connection import connect_approved
    script = Path(__file__).with_name("slide.lua").read_text(encoding="utf-8")
    client = connect_approved("DISPOSABLE TTL LAB")
    try:
        print(run(client, script))
    finally:
        client.close()
```

Only after meeting section 48 prerequisites, run:

```bash
python live_ttl_lab.py
```

Expected success: fixed and bounded-sliding observations confirmed; cleanup verified. This is an acceptance procedure, not a claim of actual engine execution.

------------------------------------------------------------------------

# Part 37 --- TTL Jitter Lab

## 53. Create `chapter19_ttl_lab.py`

Save as `ttl_strategy_lab.py`. The virtual-time model assumes trustworthy integer milliseconds and a supplied authoritative observation/floor; it deliberately does not implement source reads, distributed versions, Redis expiry, replication, clock skew, or strict-current consistency. A verified floor is an input (not a proof of freshness). In production use real observation provenance, conservative margins, atomic publish and scoped epoch/version enforcement. The model chooses subtractive jitter and refuses already-ineligible fills. Idle touch never advances the observation or hard cutoff; negative results cannot slide or serve stale.

```python
"""Synthetic, single-process model: integer milliseconds, no Redis or source."""
from dataclasses import dataclass, replace
from random import Random
from collections import Counter
from typing import Literal


@dataclass(frozen=True)
class Policy:
    soft_ms: int
    hard_ms: int
    jitter_ms: int
    idle_ms: int
    negative_ms: int

    def __post_init__(self):
        if not (0 < self.soft_ms < self.hard_ms
                and 0 <= self.jitter_ms <= self.hard_ms - self.soft_ms
                and 0 < self.idle_ms <= self.hard_ms
                and 0 < self.negative_ms <= self.soft_ms):
            raise ValueError("invalid age policy")


@dataclass(frozen=True)
class Entry:
    scope: str
    version: int
    observed: int
    soft: int
    hard: int
    expires: int
    kind: Literal["positive", "absent"]
    payload: str | None


def fill(p: Policy, *, scope: str, version: int, observed: int, now: int,
         kind: str, payload: str | None, authoritative: bool,
         jitter: int, business_deadline: int | None = None) -> Entry:
    if (not authoritative or not scope or version < 0
            or not 0 <= observed <= now
            or not 0 <= jitter <= p.jitter_ms
            or kind not in ("positive", "absent")
            or (kind == "positive" and not isinstance(payload, str))
            or (kind == "absent" and payload is not None)):
        raise ValueError("invalid or unverified source observation")
    hard = observed + (p.negative_ms if kind == "absent"
                       else p.hard_ms - jitter)
    if business_deadline is not None:
        hard = min(hard, business_deadline)
    if now >= hard:
        raise ValueError("already ineligible")
    soft = hard if kind == "absent" else min(observed + p.soft_ms, hard)
    expires = hard if kind == "absent" else min(now + p.idle_ms, hard)
    return Entry(scope, version, observed, soft, hard, expires, kind, payload)


def read(e: Entry, *, scope: str, now: int, floor: int,
         allow_stale: bool = False) -> str:
    if (not scope or e.scope != scope or e.version < floor
            or not 0 <= e.observed <= now
            or not e.observed < e.soft <= e.hard
            or not e.observed < e.expires <= e.hard
            or now >= min(e.hard, e.expires)):
        return "MISS"
    if e.kind == "absent" and e.payload is None and e.soft == e.hard:
        return "ABSENT"
    if e.kind != "positive" or not isinstance(e.payload, str):
        return "MISS"
    if now < e.soft:
        return "FRESH"
    return "STALE" if allow_stale else "MISS"


def touch(e: Entry, p: Policy, *, scope: str, now: int, floor: int) -> Entry:
    # A real implementation must atomically compare the current value and
    # update only its expiration. This model receives a single snapshot.
    if read(e, scope=scope, now=now, floor=floor) != "FRESH":
        return e
    return replace(e, expires=max(e.expires, min(now + p.idle_ms, e.hard)))


def cohort(n: int, hard_ms: int, jitter_ms: int, seed: int):
    if n <= 0 or not 0 <= jitter_ms < hard_ms:
        raise ValueError("invalid cohort")
    rng = Random(seed)
    deadlines = [hard_ms - rng.randint(0, jitter_ms) for _ in range(n)]
    buckets = Counter(t // 1000 for t in deadlines)
    return min(deadlines), max(deadlines), max(buckets.values())


def miss_rate(rate: float, ttl_seconds: float) -> float:
    if rate < 0 or ttl_seconds <= 0:
        raise ValueError("invalid rate or TTL")
    return rate / (1 + rate * ttl_seconds)


if __name__ == "__main__":
    print("fixed: min/max ms, peak count/s:", cohort(1000, 120000, 0, 19))
    print("jittered: min/max ms, peak count/s:", cohort(1000, 120000, 30000, 19))
    print(f"fixed-TTL source rate: {miss_rate(2, 30):.5f}/s")
```

------------------------------------------------------------------------

## 54. Run

Run the model:

```bash
python ttl_strategy_lab.py
```

Verified offline output with Python 3.12:

```text
fixed: min/max ms, peak count/s: (120000, 120000, 1000)
jittered: min/max ms, peak count/s: (90021, 119935, 49)
fixed-TTL source rate: 0.03279/s
```

All 1,000 synthetic observations occur at virtual time zero. These are scheduled one-second deadline buckets, not measured Redis expirations or source requests.

------------------------------------------------------------------------

# Part 38 --- Visualize Expiration Buckets

## 55. Bucket TTLs

The cohort function counts `deadline_ms // 1000` for every scheduled deadline, rather than measuring each key at different wall-clock times. The fixed cohort concentrates 1,000 events in one bucket, whereas the seeded 90–120s range peaks at 49. A seed makes this demonstration repeatable but is not a guarantee about production peaks. Track scheduled deadlines separately from TTL samples, active expiry and actual source traffic.

------------------------------------------------------------------------

# Part 39 --- Soft/Hard TTL Lab

## 56. Store Freshness Metadata

An application envelope should include explicit scope, object version/epoch, verified observation time, soft and hard deadlines, result kind and validated payload. Store the value and expiry atomically; if business policy allows idle retention, the physical idle deadline is capped by hard. `loaded_at` is not source observation time. Validate scope, version floor and observation age when reading, including stale and negative paths. All timestamps in this lab are Unix-style integer milliseconds (virtual in the offline model).

------------------------------------------------------------------------

## 57. Example

Using the model, select a policy `Policy(30000, 120000, 30000, 60000, 5000)`: fresh for 30s, hard at 90–120s from observation, idle at most 60s and negative at most 5s. With `observed=1000`, `now=2000`, `jitter=30000`, the positive hard deadline is 91000 and initial idle expiry 62000; fresh ends at 31000. The entry is stale at 31000 only if explicitly allowed, unavailable at 62000 unless renewed while fresh, and ineligible at 91000 regardless of physical retention. A known higher floor makes it ineligible immediately. This model is not a production middleware.

------------------------------------------------------------------------

# Part 40 --- Refresh-Ahead Lab

## 58. Threshold

Schedule a bounded refresh before the soft deadline, using time budget for queue and source latency. For the example, at 25s observation age a refresh has 5s before soft expiry; it may still fail, and a successful publish must pass version/epoch and source-age checks. The model deliberately does not simulate source traffic; record the expected control-flow behavior, not a claimed measured refresh success.

------------------------------------------------------------------------

# Part 41 --- Negative Cache Lab

## 59. Missing Object

Use a confirmed scoped absence with `kind='absent'`, `payload=None`, authoritative observation, version, negative TTL and no idle/stale renewal. In the example, observation 1000 gives hard expiry 6000 (or earlier business cutoff). At a known newer version or at 6000, return a miss, not absence. Timeout and permission errors are rejected by the model.

------------------------------------------------------------------------

# Part 42 --- Expiration Storm Lab

## 60. Controlled Test

Compare the two offline cohorts in sections 53–55. No network load is generated. A separate staging load test requires a ticket, capped keys/traffic, observed source admission, stop thresholds for queue/latency/error/memory pressure and verified cleanup; don't create a production storm to demonstrate the concept.

------------------------------------------------------------------------

# Part 43 --- Failure Injection

## 61. Failure 1 --- TTL Too Short

Offline: compare `miss_rate(2, 1)` (~0.667/s) with `miss_rate(2, 30)` (~0.03279/s). A shorter TTL increases model source fetches; validate actual cache writes/QPS in separate staging.

------------------------------------------------------------------------

## 62. Failure 2 --- TTL Too Long

Offline: with a known newer version floor, the previously fresh value must miss even before its hard deadline. Without that floor, bounded age alone cannot detect a source write. Prove invalidation lag, read-your-writes and source freshness separately.

------------------------------------------------------------------------

## 63. Failure 3 --- Synchronized Expiration

Offline: compare the fixed cohort with 1,000 events in one bucket to the jittered cohort. This is a scheduled-deadline concentration demonstration, not an observed miss wave.

------------------------------------------------------------------------

## 64. Failure 4 --- Insufficient Jitter

Offline: compare `cohort(1000,120000,1000,19)` with the 30,000ms jitter window. Short jitter concentrates scheduled deadlines; size against measured load and deadline constraints.

------------------------------------------------------------------------

## 65. Failure 5 --- Excessive Jitter

Offline: attempt a jitter value beyond the policy maximum; expect `ValueError`. Check both lower and upper bounds in any policy. No real key writes are needed.

------------------------------------------------------------------------

## 66. Failure 6 --- Sliding Expiration Staleness

Offline: repeated `touch` calls on fresh model entries must preserve original hard, observation and version. A hit at soft cannot renew under this policy, and at hard cannot serve at all. Verify version-floor change and scope mismatch as well. A real race against replacement needs separate deployed-engine testing.

------------------------------------------------------------------------

## 67. Failure 7 --- Hot-Key Expiration

Tabletop: assume a hot key loses its value. Set a source budget, single-flight per scoped identity, finite wait and rejection/backoff. Use Chapter 15's bounded source-protection approach. Real concurrency, lease failure and amplification remain a staging gate.

------------------------------------------------------------------------

## 68. Failure 8 --- Refresh Failure

Offline: request at soft with stale permission false and true; expect MISS and STALE respectively if physically retained. At hard both must miss. Tabletop: failed refresh retains the old deadlines; use approved fallback and bounded retries. No real source failure is injected.

------------------------------------------------------------------------

## 69. Failure 9 --- Negative Cache Too Long

Offline: generate a negative result and test a higher known version floor immediately after simulated creation. Expect MISS; at hard expect MISS even without the higher floor. Actual creation/invalidation ordering and propagation remain a staging gate.

------------------------------------------------------------------------

## 70. Failure 10 --- DR/Warming Expiration Wave

Tabletop: copy the same scheduled cohort into a proposed DR warming wave. Distribute deadlines within original freshness bounds, stage warming and enforce global/tenant admission. Never re-age restored data without fresh authoritative observation. Actual DR restore, traffic and recovery are deferred.

------------------------------------------------------------------------

# Part 44 --- Troubleshooting

## 71. Sudden Miss Spike

Check:

``` text
expired_keys rate
evicted_keys rate
deployment time
warming history
TTL distribution
namespace changes
Redis errors
```

Do not assume expiration until eviction and application changes are
ruled out.

Align counter scope and timestamps; distinguish source errors, refresh amplification and missing samples. Apply source protection first if headroom is threatened.

------------------------------------------------------------------------

## 72. Source QPS Spikes Periodically

Look for:

``` text
synchronized TTL
scheduled warming
batch refresh
fixed cron behavior
hour/day boundaries
```

Periodic source spikes often reveal time alignment.

Use planned deadline and source admission telemetry instead of executing mass production key scans. Confirm correlation by workload and rollout time; periodic timing alone is not causation.

------------------------------------------------------------------------

## 73. Data Is Too Stale

Check:

``` text
TTL
sliding expiration
invalidation
refresh failures
soft/hard TTL
source update frequency
```

Also measure verified observation age (including source lag and transit), known version floor, scope, clock skew, L1 behavior and restore history. If a hard violation is possible, stop serving affected class immediately via approved safe fallback or error, escalate to owner and preserve sanitized evidence.

------------------------------------------------------------------------

## 74. Hit Ratio Too Low

Check:

``` text
TTL too short
working-set size
eviction
traffic pattern
cache-key mismatch
invalidation frequency
```

Do not simply increase TTL before reviewing freshness requirements.

------------------------------------------------------------------------

## 75. Refresh Traffic Too High

Check:

``` text
refresh threshold too early
too many refresh candidates
no hotness filter
scheduler synchronization
failed refresh retries
```

Inspect queues and in-flight budgets; stop/reduce refresh via approved controls, not blind retry or extension of the old deadline.

------------------------------------------------------------------------

## 76. Keys Never Expire

Check:

``` text
TTL return value
application EXPIRE calls
sliding expiration logic
writes replacing TTL semantics
persistent-key creation
```

Check `PEXPIRETIME` where supported. Distinguish persistent -1 from missing -2 and monitor writer behavior. Do not mass-modify deadlines.

------------------------------------------------------------------------

## 77. Negative Results Persist

Check:

``` text
negative TTL
invalidation after create
key construction
cached error vs. authoritative not-found
```

Check scoped version floor and creation propagation. If authorization or freshness cannot be verified, use the approved fail-closed path, not a permanent negative result.

------------------------------------------------------------------------

# Part 45 --- Production Runbooks

## 78. Runbook --- Expiration Storm

``` text
1. Confirm expired-keys rate.
2. Confirm cache-miss rate.
3. Confirm source QPS/latency.
4. Identify affected key patterns.
5. Check TTL distribution.
6. Protect source with concurrency/rate controls.
7. Apply single-flight for hot misses.
8. Avoid mass immediate repopulation.
9. Restore cache gradually.
10. Add appropriate TTL jitter.
11. Validate future expiration distribution.
12. Monitor next TTL window.
```

Incident owner: application on-call with DBRE/SRE and source owner. Stop scheduled warming/refresh if approved source budgets are exceeded; preserve scoped evidence and avoid broad deletion or unconstrained bypass. Recovery requires source latency/errors/queue and cache miss rate within agreed thresholds over at least the relevant expiry window. Roll back the configuration rollout, not the hard safety limit; keep source admission active.

------------------------------------------------------------------------

## 79. Runbook --- Stale Data

``` text
1. Identify key/pattern.
2. Identify source truth.
3. Measure cached age.
4. Check TTL.
5. Check soft/hard expiration.
6. Check sliding behavior.
7. Check invalidation path.
8. Check refresh failures.
9. Correct cache safely.
10. Validate future freshness contract.
```

If the hard limit, scope or authorization is violated, stop affected cache serving before investigation. Escalate to application/data owner, and security/privacy when appropriate. Repair through approved version-aware invalidation/replacement, canary, and verified authoritative reads; avoid indiscriminate cache flush or fallback that overloads the source. Recovery requires no hard violations during agreed monitoring interval and accepted source health.

------------------------------------------------------------------------

## 80. Runbook --- Excessive Source Load From TTL

``` text
1. Measure misses/sec.
2. Measure expiration rate.
3. Identify short-TTL patterns.
4. Confirm business freshness requirement.
5. Check refresh-ahead.
6. Check negative caching.
7. Check single-flight.
8. Increase TTL only if semantics permit.
9. Add jitter where appropriate.
10. Validate source QPS and staleness.
```

Source QPS cap and freshness bounds are independent. If there is no feasible TTL, use admission, deduplicated reads, efficient source queries or redesign, not a relaxed unapproved age. Canary changes with stop thresholds and rollback of policy deployment; never extend deadlines of existing observations blindly.

------------------------------------------------------------------------

## 81. Runbook --- Sliding TTL Problem

``` text
1. Confirm TTL is being extended.
2. Identify access frequency.
3. Compare cache with source.
4. Determine maximum acceptable staleness.
5. Enforce an explicit maximum observation age before allowing sliding.
6. Repair version-aware invalidation; do not renew obsolete values.
7. Test continuously hot key.
8. Validate correction after source update.
```

Application owner should disable unsafe renewal until scope, identity and deadline checks are deployed; validate replacement races and hard-cutoff rejects under concurrency in staging. Rollback must not reinstate indefinite sliding.

------------------------------------------------------------------------

## 82. Runbook --- Refresh-Ahead Failure

``` text
1. Measure refresh failures.
2. Check source health.
3. Check refresh lock contention.
4. Check refresh threshold.
5. Check stale-serving policy.
6. Protect source from retries.
7. Restore refresh gradually.
8. Confirm hard-expiration risk is controlled.
```

If refresh fails, keep the hard deadline immutable; reject ineligible data, never promote an error into absence. Stop/reduce refresh on source saturation and resume via canary after source health and queue age recover. Review stale budget with business/data owner.

------------------------------------------------------------------------

# Part 46 --- TTL Design Template

## 83. Per Data Class

``` text
Service:
Key pattern:
Business object:
Source:
Request rate:
Update frequency:
Maximum acceptable staleness:
Base TTL:
Jitter:
Absolute or relative?:
Sliding?:
Maximum hard lifetime:
Soft TTL:
Hard TTL:
Refresh-ahead threshold:
Stale serving allowed?:
Negative cache TTL:
Invalidation mechanism:
Source regeneration latency:
Single-flight?:
Source QPS budget:
Owner:
```

Also record: scope/authorization, source consistency and observation provenance, version/epoch floor, clock/transit uncertainty budget, exclusive deadline definition, stale-negative prohibition, refresh concurrency + timeout/backoff, physical retention vs deletion requirements, source budget and headroom, stop/rollback triggers, telemetry/evidence, application/data/SRE owners.

------------------------------------------------------------------------

# Part 47 --- TTL Capacity Review

## 84. Questions

``` text
How many keys can expire per second safely?
How much source QPS can regeneration consume?
What happens when a hot key expires?
What happens when refresh fails?
Can stale data be served?
Can the source tolerate cold-cache recovery?
Are warming TTLs distributed?
Are DR TTLs distributed?
```

Use per-key or per-class demand and hotness plus actual source reads and regeneration (including retries, invalidations and refresh). Budget mean and burst separately, with per-shard capacity, admitted source concurrency, source latency/error limits, cold/DR headroom and a verified stop threshold. If no policy fits both freshness and capacity, escalate engineering/design rather than violating a business limit.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 85. TTL Engineering

-   [ ] Freshness contract defined by data class.
-   [ ] Base TTL justified.
-   [ ] Absolute vs. relative semantics documented.
-   [ ] Sliding behavior explicitly approved or disabled.
-   [ ] Hard lifetime defined where required.
-   [ ] Soft TTL defined where stale serving is allowed.
-   [ ] Hard TTL defined.
-   [ ] TTL jitter configured where appropriate.
-   [ ] Jitter stays within freshness limits.
-   [ ] Hot-key expiration tested.
-   [ ] Single-flight/source protection validated.
-   [ ] Refresh-ahead reviewed.
-   [ ] Refresh failure behavior documented.
-   [ ] Negative-cache TTL documented.
-   [ ] Transient errors are not blindly cached as NOT_FOUND.
-   [ ] Expiration rate monitored.
-   [ ] Hit/miss ratio monitored.
-   [ ] Source QPS correlated with expiration.
-   [ ] Deployment warming TTL distribution tested.
-   [ ] DR warming TTL distribution tested.
-   [ ] Expiration-storm runbook validated.

-   [ ] Verified authoritative observation, clock/transit margins and response-time enforcement.
-   [ ] Scope and version/epoch checked; stale and negative default-off/unrenewable respectively.
-   [ ] Actual version/command/ACL/TLS, atomic replace/touch races, replication/failover, source headroom and live behavior accepted in isolated staging with recorded evidence.
-   [ ] Owners approve fallback, canary/rollback and incident stop thresholds.

These are acceptance gates, not marked complete by a documentation/model review.

------------------------------------------------------------------------

# Knowledge Validation

## 86. Questions

You should be able to answer:

1.  Why is TTL a retention bound rather than a complete freshness guarantee?
2.  What is the difference between expiration and eviction?
3.  What are the tradeoffs of short TTL?
4.  What are the tradeoffs of long TTL?
5.  What is absolute expiration?
6.  What is relative expiration?
7.  What is sliding expiration?
8.  Why can sliding expiration create indefinite staleness?
9.  What is a hard TTL?
10. What is a soft TTL?
11. What is stale-while-revalidate?
12. When is stale serving inappropriate?
13. What is refresh-ahead?
14. What is TTL jitter?
15. Why does synchronized population create future risk?
16. How can jitter be too small?
17. How can jitter be too large?
18. What is an expiration storm?
19. Why does jitter not solve one hot key's miss concurrency?
20. Why use negative caching?
21. Why should negative TTL often be short?
22. Why should transient source errors not automatically become
    NOT_FOUND?
23. How does TTL influence source QPS?
24. How does TTL influence memory residency?
25. Why should big-key size affect TTL design?
26. Why should deployment warming use distributed TTLs?
27. Why should DR warming use distributed TTLs?
28. Which metrics identify expiration incidents?
29. Why should `expired_keys` be viewed as a rate?
30. What must pass before TTL strategy is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 87. Lab Completion

-   [ ] Run the offline model and record fixed/jittered bucket outputs and analytical source rate.
-   [ ] Save `test_ttl.py` below alongside the two Python examples and Lua script, and run the offline/model tests. Do not use Python's optimized mode (assertions must execute).
-   [ ] Explain the difference between scheduled expiration, actual expiration and miss/source traffic.
-   [ ] Demonstrate fixed, sliding, soft/hard, negative, version-floor and scope boundaries in the model.
-   [ ] Walk through the ten offline/tabletop failure scenarios.
-   [ ] Complete the TTL design/capacity review and runbook walkthrough.
-   [ ] Separately complete the optional approved disposable-database live check and all deployment-specific gates if required.

```python
from ttl_strategy_lab import *
from live_ttl_lab import run
from pathlib import Path
from math import isclose

checks = 0
def check(x):
    global checks
    assert x
    checks += 1

p = Policy(30_000, 120_000, 30_000, 60_000, 5_000)
def make(**changes):
    args = dict(scope="tenant:a", version=8, observed=1000, now=2000,
                kind="positive", payload="x", authoritative=True, jitter=0)
    args.update(changes)
    return fill(p, **args)

def status(e, n, **kwargs):
    return read(e, scope=kwargs.pop("scope", "tenant:a"), now=n,
                floor=kwargs.pop("floor", 8), **kwargs)

e = make()
check(status(e, 30999) == "FRESH")
check(status(e, 31000) == "MISS")
check(status(e, 31000, allow_stale=True) == "STALE")
check(status(e, e.expires, allow_stale=True) == "MISS")
check(status(e, 2001, floor=9) == "MISS")
check(status(e, 2001, scope="tenant:b") == "MISS")
check(status(e, 999) == "MISS")
check(touch(e,p,scope=e.scope,now=e.soft,floor=8) == e)
n = make(kind="absent", payload=None)
check(status(n, 5999) == "ABSENT")
check(status(n, 6000, allow_stale=True) == "MISS")
check(touch(n,p,scope=n.scope,now=3000,floor=8) == n)
check(make(business_deadline=3000).hard == 3000)
check(make(jitter=30000).hard == 91000)
check(isclose(miss_rate(2,30), 2/61))
check(cohort(1000,120000,0,19) == (120000,120000,1000))
check(cohort(1000,120000,30000,19) == (90021,119935,49))
for bad in [dict(authoritative=False),dict(kind="timeout"),dict(kind="forbidden"),
            dict(kind="absent"),dict(jitter=30001),dict(now=121000),
            dict(observed=3000),dict(business_deadline=2000)]:
    try: make(**bad)
    except ValueError: check(True)
    else: raise AssertionError(bad)
rng = Random(19)
for _ in range(2000):
    j=rng.randint(0,30000)
    now=rng.randint(2000,30999)
    x=make(jitter=j)
    y=touch(x,p,scope=x.scope,now=now,floor=8)
    check(x.expires <= y.expires <= x.hard <= x.observed+p.hard_ms)
    check(y.hard==x.hard and y.observed==x.observed and y.version==x.version)
    check(status(y,y.hard,allow_stale=True)=="MISS")
    check(status(y,now,floor=9)=="MISS")

class Fake:
    def __init__(self, mode="ok"):
        self.now=1700000000000
        self.keys={}
        self.mode=mode
        self.deleted=[]
    def time(self): return divmod(self.now,1000)[0], self.now%1000*1000
    def set(self,k,v,nx,pxat):
        if self.mode=="collision": return None
        if self.mode=="unknown": self.keys[k]=(v,pxat); raise TimeoutError()
        self.keys[k]=(v,pxat); return True
    def execute_command(self, cmd, k): return self.keys[k][1]
    def ttl(self,k): return self.pttl(k)//1000
    def pttl(self,k): return self.keys[k][1]-self.now if k in self.keys else -2
    def get(self,k): return self.keys[k][0]
    def eval(self,script,n,k,raw,idle):
        if self.mode=="touch-error": raise TimeoutError()
        v,d=self.keys[k]
        if raw!=v: return b"CHANGED"
        hard=int(raw.split(b"|")[1])
        if hard==d: return b"UNCHANGED"
        self.keys[k]=(v,hard); return b"TOUCHED"
    def unlink(self,k):
        if self.mode=="cleanup-error": raise TimeoutError()
        self.deleted.append(k)
        return int(self.keys.pop(k,None) is not None)
    def exists(self,k): return int(k in self.keys)

script=Path("slide.lua").read_text()
f=Fake()
check("cleanup verified" in run(f,script))
check(not f.keys and len(f.deleted)==2)
for mode,remaining,deletes in [("collision",0,0),("unknown",1,0),
                               ("touch-error",0,2),("cleanup-error",2,0)]:
    f=Fake(mode)
    try: run(f,script)
    except (RuntimeError, TimeoutError): check(True)
    else: raise AssertionError(mode)
    check(len(f.keys)==remaining and len(f.deleted)==deletes)
print(f"{checks} offline/model and mocked client assertions passed")
```

```bash
python test_ttl.py
```

Static validation evidence (2026-12-22): Python 3.12 compilation/execution, 8,034 model/mocked-client assertions (2,000 randomized traces), and 342 assertions in a separate Lua 5.4 mock Redis API harness passed. The deterministic cohort outputs above matched. Mock APIs do not reproduce Redis's actual Lua version, command support, ACLs, timing, wire protocol or cluster behavior. No live Redis/client/TLS, actual expiration timing/pressure, source concurrency, replication, DR or refresh-failure acceptance was performed. Record those as pending until separately verified.

------------------------------------------------------------------------

# 88. Lab Cleanup

The offline model creates no Redis keys. The optional runner cleans only its two confirmed NX-created exact keys in its exclusive disposable DB using UNLINK and verification of absence. A confirmed missing result is allowed after natural expiration; uncertain create/cleanup is failure and the owner isolates the disposable database for reviewed disposal. No broad scans, prefix deletion, FLUSHDB/FLUSHALL, credential dumps or anonymous endpoint defaults. Do not infer deletion from a timeout, nor physical erasure from UNLINK/expiry.

------------------------------------------------------------------------

# 89. Key Takeaways

1.  TTL is a retention and source-capacity decision, not proof of data freshness.
2.  Short TTL reduces reuse age but does not establish source freshness; it can increase regeneration.
3.  Long TTL reduces source load but increases stale-data risk.
4.  Absolute and relative expiration solve different requirements.
5.  Sliding expiration can keep hot data alive indefinitely and
    therefore needs explicit freshness controls.
6.  Soft TTL enables controlled refresh before hard expiration.
7.  An independently enforced source-observation hard deadline defines the maximum serving lifetime.
8.  Stale-while-revalidate is safe only where bounded staleness is
    acceptable.
9.  Refresh-ahead protects predictably hot data.
10. TTL jitter spreads future expiration load.
11. Jitter must remain within the freshness contract.
12. Synchronized cache population can schedule a future expiration
    storm.
13. A single hot-key expiration can overload the source even when other
    TTLs are well distributed.
14. Negative caching protects sources from repeated absent-object
    lookups.
15. Transient failures should not be confused with authoritative
    absence.
16. TTL affects hit ratio, source QPS, cache writes, and memory
    residency.
17. Big-key regeneration cost should influence TTL design.
18. Deployment and DR warming must distribute future expiration.
19. Expiration counters should be analyzed as rates and correlated with
    misses/source load.
20. Production readiness requires a documented freshness contract,
    source protection, failure testing, observability, and runbooks.

------------------------------------------------------------------------

# 90. References

Official Redis command/version and engineering references (reviewed 2026-12-22; verify exact deployed Redis Software capabilities):

- [SET](https://redis.io/docs/latest/commands/set/)
- [EXPIRE](https://redis.io/docs/latest/commands/expire/)
- [EXPIREAT](https://redis.io/docs/latest/commands/expireat/)
- [PEXPIRE](https://redis.io/docs/latest/commands/pexpire/)
- [PEXPIREAT](https://redis.io/docs/latest/commands/pexpireat/)
- [TTL](https://redis.io/docs/latest/commands/ttl/)
- [PTTL](https://redis.io/docs/latest/commands/pttl/)
- [PERSIST](https://redis.io/docs/latest/commands/persist/)
- [EXPIRETIME](https://redis.io/docs/latest/commands/expiretime/)
- [PEXPIRETIME](https://redis.io/docs/latest/commands/pexpiretime/)
- [GET](https://redis.io/docs/latest/commands/get/)
- [GETEX](https://redis.io/docs/latest/commands/getex/)
- [TIME](https://redis.io/docs/latest/commands/time/)
- [SCAN](https://redis.io/docs/latest/commands/scan/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [Key eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- [Cache-aside](https://redis.io/docs/latest/develop/use-cases/cache-aside/)
- [Cache-aside with redis-py](https://redis.io/docs/latest/develop/use-cases/cache-aside/redis-py/)
- [Lua scripting introduction](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [Lua API](https://redis.io/docs/latest/develop/programmability/lua-api/)
- [Replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Redis Software observability](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [INFO](https://redis.io/docs/latest/commands/info/)
- [redis-py production usage](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [HEXPIRE](https://redis.io/docs/latest/commands/hexpire/)
- [HPTTL](https://redis.io/docs/latest/commands/hpttl/)
- [Distributed locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/)
- [Multi-key operations](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)

The soft/hard policies, stale serving, negative caching, jitter and ideal Poisson model are application design examples, not built-in Redis guarantees. The model derives the expected fixed TTL cycle from the stated arrival assumptions. For consistency, see [Chapter 20](20-redis-cache-invalidation-consistency-change-propagation.md).

------------------------------------------------------------------------

# Next Chapter

**[Chapter 20 --- Redis Cache Invalidation, Consistency & Change Propagation](20-redis-cache-invalidation-consistency-change-propagation.md)**

Chapter 20 will go deeply into:

-   cache invalidation
-   write/update/delete propagation
-   cache-aside consistency
-   invalidation ordering
-   race conditions
-   stale-write hazards
-   versioned keys
-   event-driven invalidation
-   CDC-based invalidation
-   pub/sub considerations
-   source-of-truth ownership
-   idempotency
-   failure recovery
-   observability
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
