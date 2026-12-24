# Chapter 25 — Redis Rate Limiting, Quotas & Traffic Protection

[← Previous · 24](24-redis-distributed-locks-leases-coordination-patterns.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 26 →](26-redis-connection-management-pooling-client-reliability.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 3 — Application Reliability & Command Engineering\
**Level:** Intermediate → Production Traffic Protection Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Fixed-window limiting, atomic counters, TTL-safe
initialization, sliding-window limiting, token-bucket limiting, burst
control, per-user/per-tenant quotas, distributed concurrency, hot-key
analysis, fail-open/fail-closed policy, failure injection,
observability, troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Rate limiting protects systems from workloads that arrive faster than
they can safely process.

Examples:

``` text
API requests per user
requests per tenant
login attempts per identity
expensive search requests
source-database calls
cache-miss regeneration
background-job submissions
```

Redis is often used because it provides fast atomic operations, TTLs,
server-side scripting, and shared state across application instances.

By the end, you should be able to:

-   Explain rate limiting and quotas.
-   Distinguish rate, concurrency, and capacity limits.
-   Implement fixed-window counters.
-   Avoid counter/TTL races.
-   Explain boundary bursts.
-   Implement a sliding-window limiter.
-   Understand token-bucket behavior.
-   Configure sustained rate and burst capacity.
-   Apply per-user and per-tenant limits.
-   Understand hierarchical limits.
-   Make limiter decisions atomically.
-   Control hot-key pressure.
-   Define fail-open vs. fail-closed behavior.
-   Protect downstream dependencies.
-   Observe allowed, rejected, and error decisions.
-   Inject limiter failures.
-   Troubleshoot production incidents.
-   Build production runbooks and acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

Start with a measurable constraint. If the database can serve 2,000 queries/s, existing traffic consumes 1,100 and recovery needs 300, the new service has 600 queries/s. With three queries per request that leaves 200 requests/s before retries. At 400 ms mean request duration, steady traffic at that rate averages 80 in flight. Set a separate concurrency ceiling and test slow responses and bursts.

Specify who shares the budget, whether attempts or admissions consume it, the reset rule, the allowed burst and the response to uncertain decisions. All three examples charge admissions. Use a separate attempt policy where rejected traffic itself needs limiting.

------------------------------------------------------------------------

# Part 1 --- Rate vs. Concurrency

## 3. Rate

Rate answers:

``` text
How many operations may begin over time?
```

Example:

``` text
100 requests / second
```

------------------------------------------------------------------------

## 4. Concurrency

Concurrency answers:

``` text
How many operations may be in flight simultaneously?
```

Example:

``` text
maximum 20 source queries at once
```

A rate limiter does not automatically enforce concurrency.

For slow downstream systems, both may be needed.

------------------------------------------------------------------------

# Part 2 --- Quotas

## 5. Quota

A quota usually controls consumption over a larger period.

Examples:

``` text
10,000 requests/day
1,000 exports/hour
100 expensive jobs/tenant/day
```

Quota semantics may differ from short-term traffic shaping.

------------------------------------------------------------------------

# Part 3 --- Limiter Identity

## 6. Choose the Dimension

Derive the tenant and user from authenticated context. Normalize the route to a bounded identifier. Trust forwarded IP data only from configured proxies. Never put credentials or raw personal data in keys. Use stable opaque identifiers and encode delimiters so two identities cannot collide or inject a hash tag.

Include policy version, dimension and algorithm in the key. Keep that mapping identical across workers. A version change can grant a fresh budget. Plan migration and rollback before switching.

------------------------------------------------------------------------

# Part 4 --- Fixed Window

## 7. Concept

For a limit of 100 admissions per minute, map each timestamp to a UTC interval starting at an exact minute and ending just before the next. Admit the first 100 and reject further requests in that interval. A new interval starts with a fresh budget regardless of when the first request arrived.

------------------------------------------------------------------------

# Part 5 --- Fixed-Window Boundary Burst

## 8. Weakness

A client can send:

``` text
100 requests at 12:00:59
+
100 requests at 12:01:00
```

Although each window respects 100/minute, 200 requests can arrive within
roughly one second around the boundary.

This may be unacceptable for downstream protection.

------------------------------------------------------------------------

# Part 6 --- Counter + TTL

## 9. Cleanup

Expiry reclaims idle state. If the key itself defines the active period, resetting its TTL on every request can extend the block indefinitely. In the fixed-window lab, the stored interval start determines the reset and TTL only removes old state.

------------------------------------------------------------------------

# Part 7 --- TTL Race

## 10. Failure

If:

``` text
INCR succeeds
client crashes
EXPIRE never executes
```

the limiter key may remain indefinitely.

Use an atomic pattern for counter initialization and expiration.

------------------------------------------------------------------------

# Part 8 --- Atomic Fixed Window

## 11. Lua Pattern

Section 51 stores the aligned window start and admitted count together. One SET with PX writes both state and expiry. Lua serializes the read, decision and update on the serving primary. A script error can leave earlier writes in place. Validate inputs before mutation and treat errors as unknown decisions.

------------------------------------------------------------------------

# Part 9 --- Fixed-Window Key Design

## 12. Time Bucket

Compute `start_ms = now_ms - (now_ms % window_ms)`. With a 10,000 ms period, 19,999 belongs to the interval starting at 10,000 and 20,000 starts the next. Storing the start in a stable key lets the script choose the interval from Redis TIME without constructing undeclared keys.

------------------------------------------------------------------------

# Part 10 --- Server vs. Client Time

## 13. Clock Consideration

Use a single writable authority for each budget. Redis TIME gives seconds and microseconds. Convert to integer milliseconds inside the script. This removes client clock disagreement. Server time can still jump or change on promotion. The lab rejects detectable regressions against stored timestamps. It cannot detect every clock change, especially after expiry. Monitor clock offsets and test recovery.

------------------------------------------------------------------------

# Part 11 --- Sliding Window

## 14. Goal

A sliding-window limiter considers a moving interval rather than a fixed
calendar bucket.

Example:

``` text
at most 100 requests during the previous 60 seconds
```

This reduces boundary-burst behavior.

------------------------------------------------------------------------

# Part 12 --- Sliding Log

## 15. Sorted-Set Concept

For a window W at time t, retain accepted events in `(t − W, t]`. Remove scores up to and including the cutoff with ZREMRANGEBYSCORE. Count survivors, then insert one distinct member only when below the cap. Score ties are valid. Five requests can still arrive together under a five-per-window policy.

------------------------------------------------------------------------

# Part 13 --- Sliding-Window Cost

## 16. Tradeoff

Compared with a simple counter, sliding logs require more:

``` text
memory
commands/work
per-request state
cleanup
```

Use when the improved accuracy justifies the cost.

------------------------------------------------------------------------

# Part 14 --- Unique Members

## 17. Avoid Collisions

If sorted-set member is only:

``` text
timestamp
```

two requests at the same timestamp may collide.

Use a unique request identifier where the algorithm requires distinct
events.

------------------------------------------------------------------------

# Part 15 --- Sliding-Window Lua

## 18. Atomic Flow

Check cardinality before pruning to bound work on unexpected data. Removing M events from N entries costs O(log N + M). A time limit alone cannot cap M. The lab caps each log at five short members, uses ZADD NX to detect collisions and refreshes expiry only on admission. A collision is never a second admission. A new random ID on retry cannot deduplicate an earlier charge.

------------------------------------------------------------------------

# Part 16 --- Token Bucket

## 19. Concept

A token bucket models:

``` text
tokens refill over time
request consumes token(s)
bucket has maximum capacity
```

This supports:

``` text
sustained rate
+
controlled burst
```

------------------------------------------------------------------------

# Part 17 --- Token Bucket Parameters

## 20. Fields

For capacity B, refill rate r per second and positive cost c, compute `available = min(B, previous + r × elapsed_seconds)`. Admit if available covers c and deduct c. A full bucket can admit up to B units immediately and at most B + r × T units over T seconds.

The lab uses 1,000 units per token, two units per millisecond and capacity 5,000 units. An empty bucket needs 2,500 ms to fill. A 5,000 ms idle expiry therefore cannot grant an early refill under stable time. Rejections leave the previous timestamp and balance intact so fractional credit accumulates correctly.

------------------------------------------------------------------------

# Part 18 --- Burst Capacity

## 21. Explicit Policy

Burst is not an accident.

If:

``` text
rate = 10/sec
capacity = 50
```

the system intentionally permits a short burst larger than the sustained
rate.

Set capacity based on downstream tolerance.

------------------------------------------------------------------------

# Part 19 --- Weighted Requests

## 22. Request Cost

Map trusted operation types to positive costs. A five-token report consumes the entire lab bucket. Reject invalid costs and operations that exceed capacity as configuration errors. Waiting can never make a six-token request fit a five-token bucket.

------------------------------------------------------------------------

# Part 20 --- Leaky-Bucket Concept

## 23. Traffic Smoothing

A leaky-bucket-style model aims to release work at a controlled pace.

It is useful conceptually when:

``` text
bursty arrivals
must become smoother downstream work
```

Queueing and worker systems may be more natural than a pure request
rejection limiter for some use cases.

------------------------------------------------------------------------

# Part 21 --- Per-User Limits

## 24. Example

A 20 requests/s limit per user bounds an individual share. Fifty active users can still offer 1,000 requests/s in aggregate. Add a tenant or dependency budget where the combined load matters.

------------------------------------------------------------------------

# Part 22 --- Per-Tenant Limits

## 25. Shared Budget

A tenant may contain many users.

Example:

``` text
user limit   = 20/sec
tenant limit = 500/sec
```

Both can apply.

------------------------------------------------------------------------

# Part 23 --- Hierarchical Limiting

## 26. Layers

If a user check spends a token and a later tenant check rejects, the first charge remains. Decide whether this is an intentional attempt charge. For all-or-nothing admission, read and validate every budget before charging. Prefer one bounded state update or an authoritative transaction with rollback where partial debits are unacceptable. A script that writes multiple keys can fail after its first mutation.

------------------------------------------------------------------------

# Part 24 --- Global Limit

## 27. Hot-Key Risk

A global counter such as:

``` text
ratelimit:global
```

can become a hot key at high request volume.

The limiter itself must not become the bottleneck it is trying to
prevent.

------------------------------------------------------------------------

# Part 25 --- Sharded Redis

## 28. Distribution

Per-user or per-tenant keys naturally distribute better than one global
key.

However, multi-key atomic hierarchical limits may require compatible
placement.

Review Redis Enterprise topology and cluster slot requirements.

------------------------------------------------------------------------

# Part 26 --- Hash Tags

## 29. Co-Location

Where required:

``` text
rate:{tenant-1001}:tenant
rate:{tenant-1001}:user:2001
```

can place related keys together in Redis Cluster-style slotting.

Use only when atomic co-location is required.

Avoid creating unnecessary hot slots.

------------------------------------------------------------------------

# Part 27 --- Limit Rejection

## 30. Response

For an explicit policy denial, return HTTP 429 with an explanation and optional Retry-After. A 429 response must not be cached. A temporary inability to check the policy can warrant HTTP 503. Track unavailable, denied and degraded outcomes separately.

------------------------------------------------------------------------

# Part 28 --- Retry-After

## 31. Useful Signal

Use delay seconds rounded up. For fixed windows use the time to the next aligned boundary. For a full sliding log use the oldest retained score plus the window minus now. For a bucket use the positive token deficit divided by the refill rate. A 1,200 ms wait becomes `Retry-After: 2`. This estimate reserves no capacity. Calculate it inside the decision if needed. The lab returns remaining units only.

------------------------------------------------------------------------

# Part 29 --- Retry Amplification

## 32. Danger

If rejected clients immediately retry:

``` text
limit reached
 -> reject
 -> retry
 -> reject
 -> retry
```

traffic can increase.

Clients need:

``` text
backoff
jitter
retry cap
```

------------------------------------------------------------------------

# Part 30 --- Fail-Open

## 33. Policy

If Redis is unavailable:

``` text
allow request
```

This preserves application availability but removes protection.

Appropriate only when overload/abuse risk is acceptable.

------------------------------------------------------------------------

# Part 31 --- Fail-Closed

## 34. Policy

If Redis is unavailable:

``` text
reject request
```

This preserves the control boundary but reduces availability.

Appropriate when exceeding the limit is more dangerous than rejecting
traffic.

------------------------------------------------------------------------

# Part 32 --- Fail-Open vs. Fail-Closed

## 35. Must Be Explicit

A lost reply can follow a committed charge. Disable automatic replay of mutating decisions. Apply an end-to-end deadline, bounded socket timeouts and a defined response to an unknown result. If exact billing matters, record a unique operation ID and the debit atomically in an authoritative ledger. Redis state alone cannot settle disputed charges.

Separate transient transport faults from ACL, TLS, policy, corrupt state and script errors. Escalate configuration faults. Never turn every client exception into permission to proceed.

------------------------------------------------------------------------

# Part 33 --- Local Emergency Limiter

## 36. Degraded Mode

Ten processes each permitting 20 requests/s can admit 200 requests/s in fallback. Autoscaling can increase that total. Bound aggregate exposure using the maximum fleet size, reserve downstream capacity and expire the emergency policy. Where excess admissions are unacceptable, stop instead.

------------------------------------------------------------------------

# Part 34 --- Dependency Protection

## 37. Source Capacity

Suppose database safely handles:

``` text
2,000 expensive queries/sec
```

A service-level limiter can help keep offered load below that capacity.

Leave headroom for:

``` text
other services
background jobs
recovery traffic
operational variance
```

------------------------------------------------------------------------

# Part 35 --- Cache Miss Protection

## 38. Combine Controls

During a cache incident:

``` text
misses -> source
```

Use Chapter 15 controls:

``` text
single-flight
source concurrency limit
rate limit
circuit breaker
stale serving where safe
```

Rate limiting is one layer, not the entire protection strategy.

------------------------------------------------------------------------

# Part 36 --- Quota Reset

## 39. Calendar Semantics

Daily/monthly quotas require precise definitions:

``` text
timezone
reset boundary
DST behavior
billing period
late events
```

Do not assume "day" is universally unambiguous.

------------------------------------------------------------------------

# Part 37 --- Cardinality

## 40. Key Count

A limiter may create one key per:

``` text
user
tenant
endpoint
window
```

Estimate:

``` text
active identities × active windows
```

TTL cleanup is essential.

------------------------------------------------------------------------

# Part 38 --- Memory Capacity

## 41. Estimate

For sliding logs, memory roughly grows with:

``` text
active identities
×
requests retained per window
```

This can be much larger than fixed-window counters.

Benchmark representative cardinality.

------------------------------------------------------------------------

# Part 39 --- Eviction

## 42. Limiter State Must Be Protected

Eviction, restore or a failover that loses an acknowledged debit can grant a fresh budget. Isolate critical state from evictable cache data. With noeviction, plan for write errors when memory is exhausted. Test the deployed replication and routing model. Independent writable regions can each admit against local state. For a hard global budget use one authority or explicitly allocate bounded regional shares.

------------------------------------------------------------------------

# Part 40 --- TTL Expiration

## 43. Expiration Storm

Millions of limiter keys with identical expiration patterns can
concentrate cleanup work.

Key/window design and workload distribution matter.

------------------------------------------------------------------------

# Part 41 --- Observability

## 44. Decision Metrics

Track:

``` text
rate_limit_requests_total
rate_limit_allowed_total
rate_limit_rejected_total
rate_limit_errors_total
```

------------------------------------------------------------------------

## 45. Policy Metrics

Track bounded labels such as:

``` text
limiter_name
algorithm
decision
service
```

Avoid high-cardinality user IDs or raw keys as metric labels.

------------------------------------------------------------------------

## 46. Latency Metrics

Track:

``` text
rate_limit_check_duration_seconds
Redis command/script latency
```

A limiter on every request is part of the request latency path.

------------------------------------------------------------------------

## 47. Saturation Metrics

Useful:

``` text
rejection ratio
remaining budget distribution
hot limiter keys
Redis CPU
Redis ops/sec
network
memory
```

------------------------------------------------------------------------

# Part 42 --- Alerting

## 48. Conditions

Alert on sustained:

``` text
unexpected rejection spike
limiter error spike
Redis latency
fail-open activation
fail-closed activation
memory pressure
hot-key concentration
```

A normal policy rejection is not automatically an infrastructure
incident.

------------------------------------------------------------------------

# Part 43 --- Hands-On Lab

## 49. Objectives

Run the offline client checks first. The optional Redis exercise uses three isolated keys and 21 decisions. Sections 54–72 describe additional tests. Record the evidence for each as simulated, observed live or pending.

------------------------------------------------------------------------

## 50. Prerequisites

Save the next three files together. The offline checks require Python 3 with assertions enabled. The live exercise requires an approved disposable single-writer endpoint supporting Redis 7+ script effects replication and TIME inside write scripts. Verify compatibility with your Redis Software version.

Use the [Chapter 11 connection helper](11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py`. Confirm the database, approved redis-py version, CA and hostname verification, bounded timeouts and disabled retries. Scope the lab user to `tutorial:chapter25:*` and the required commands including helper checks, EVAL, TIME, PTTL, STRLEN, GET, SET, ZCARD, ZRANGE, ZREMRANGEBYSCORE, ZADD and PEXPIRE. Check command permissions before running to avoid partial writes.

------------------------------------------------------------------------

# Part 44 --- Fixed-Window Lab

## 51. Lua Script

Save as `limiter25.lua`. Pass one key, a mode and an argument. Use a dedicated namespace per mode with trusted writers. The fixed and log policies admit five per ten seconds. Bucket capacity is five tokens with two tokens/s refill. The result contains a 0 or 1 decision followed by remaining requests or thousandths of a token.

```lua
-- One dedicated key per algorithm and identity. Redis 7+ lab.
local function invalid() return redis.error_reply("ERR invalid limiter state or input") end
if #KEYS ~= 1 or #ARGV ~= 2 then return invalid() end
local key, mode, arg = KEYS[1], ARGV[1], ARGV[2]
local t = redis.call("TIME")
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local ttl = redis.call("PTTL", key)
if ttl == -1 or ttl == 0 then return invalid() end

if mode == "log" then
    if #arg ~= 32 or not string.match(arg, "^[a-f0-9]+$") then return invalid() end
    if ttl > 10000 or redis.call("ZCARD", key) > 5 then return invalid() end
    local newest = redis.call("ZRANGE", key, -1, -1, "WITHSCORES")
    if #newest > 0 and tonumber(newest[2]) > now then return invalid() end
    redis.call("ZREMRANGEBYSCORE", key, "-inf", now - 10000)
    local n = redis.call("ZCARD", key)
    if n >= 5 then return {0, 0} end
    if redis.call("ZADD", key, "NX", now, arg) ~= 1 then return invalid() end
    if redis.call("PEXPIRE", key, 10000) ~= 1 then return invalid() end
    return {1, 5 - n - 1}
end

local function save(stamp, units, life)
    redis.call("SET", key, string.format("%.0f:%d", stamp, units), "PX", life)
end
local stamp, units
if ttl ~= -2 then
    if redis.call("STRLEN", key) > 20 then return invalid() end
    local s, u = string.match(redis.call("GET", key), "^(%d+):(%d+)$")
    if not s or #s > 13 or #u > 4 then return invalid() end
    stamp, units = tonumber(s), tonumber(u)
    if stamp > now then return invalid() end
end
if mode == "fixed" and arg == "1" then
    local start = now - now % 10000
    if stamp and (stamp % 10000 ~= 0 or units > 5 or ttl > 20000) then
        return invalid()
    end
    if stamp ~= start then units = 0 end
    if units == 5 then return {0, 0} end
    save(start, units + 1, 20000)
    return {1, 4 - units}
end
if mode ~= "bucket" or not string.match(arg, "^[1-5]$") then return invalid() end
if stamp and (units > 5000 or ttl > 5000) then return invalid() end
local cost = tonumber(arg) * 1000
local balance = math.min(5000, (units or 5000) + 2 * (now - (stamp or now)))
if balance < cost then return {0, balance} end
save(now, balance - cost, 5000)
return {1, balance - cost}
```

The fixed state lives for 20 seconds so it spans the interval boundary. A missing key initializes fresh state. A persistent key or zero remaining milliseconds triggers a conservative error, including at the expiry edge. The log uses several writes. If insertion succeeds and expiry fails, investigate the exact key before resuming. Do not infer rollback from an error.

------------------------------------------------------------------------

# Part 45 --- Python Lab

## 52. Create `chapter25_rate_limit_lab.py`

The driver creates a synthetic run prefix. Always unpack the result and test the decision field. Python considers both `[0, 500]` and `(False, 500)` truthy.

```python
from pathlib import Path
from secrets import token_hex

SCRIPT = Path(__file__).with_name("limiter25.lua").read_text(encoding="utf-8")


def decide(client, prefix, mode, cost=1):
    if mode not in ("fixed", "log", "bucket"):
        raise ValueError("unknown algorithm")
    maximum = 5 if mode == "bucket" else 1
    if type(cost) is not int or not 1 <= cost <= maximum:
        raise ValueError("invalid cost")
    arg = token_hex(16) if mode == "log" else str(cost)
    result = client.eval(SCRIPT, 1, prefix + mode, mode, arg)
    if (type(result) is not list or len(result) != 2
            or any(type(x) is not int for x in result)
            or result[0] not in (0, 1)
            or not 0 <= result[1] <= (5000 if mode == "bucket" else 5)):
        raise RuntimeError("invalid decision")
    return result[0] == 1, result[1]


def run(client):
    prefix = "tutorial:chapter25:" + token_hex(16) + ":"
    print("Synthetic run prefix", prefix)
    for mode in ("fixed", "log", "bucket"):
        for _ in range(7):
            allowed, remaining = decide(client, prefix, mode)
            print(mode, "allow" if allowed else "deny", remaining)
        if mode == "log":
            print("Retained scores", [score for _, score in
                  client.zrange(prefix + mode, 0, 4, withscores=True)])


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE LIMITER LAB")
    try:
        run(client)
    except Exception:
        raise SystemExit("Stop. Decision unknown. Do not replay.") from None
    finally:
        client.close()
```

------------------------------------------------------------------------

# Part 46 --- Run Lab

## 53. Execute

Save the offline checks as `check25.py` and run `python check25.py`. Expect “Decision and fallback checks passed”. These checks simulate replies and do not execute Lua.

```python
from chapter25_rate_limit_lab import decide


class Fake:
    def __init__(self, reply):
        self.reply = reply
        self.calls = 0

    def eval(self, *args):
        self.calls += 1
        if isinstance(self.reply, Exception):
            raise self.reply
        return self.reply


def route(client, *, emergency_slot=False):
    try:
        allowed, _ = decide(client, "demo:", "bucket")
    except TimeoutError:  # Injected transport fault in this offline model only.
        return "degraded" if emergency_slot else "unavailable"
    return "admit" if allowed else "limited"


assert route(Fake([1, 0])) == "admit"
assert route(Fake([0, 500]), emergency_slot=True) == "limited"
lost = Fake(TimeoutError())
assert route(lost) == "unavailable" and lost.calls == 1
assert route(Fake(TimeoutError()), emergency_slot=True) == "degraded"
for bad in (None, [], [1], [2, 0], [1, -1], [1, 5001], ["0", 0]):
    try:
        route(Fake(bad), emergency_slot=True)
    except RuntimeError:
        continue
    raise AssertionError("malformed reply accepted")
print("Decision and fallback checks passed")
```

Only on the approved lab endpoint run `python chapter25_rate_limit_lab.py`. Expect five admissions then two denials for each mode if the calls stay in one aligned interval, no log event ages out and the bucket earns less than one token during its seven calls. Record actual timing before interpreting a different result.

------------------------------------------------------------------------

# Part 47 --- Fixed-Window Boundary Lab

## 54. Test

In a simulated Redis clock, issue six fixed requests at 9,999 ms and six at 10,000 ms to the same key. Expect five admissions in each group and ten across the boundary. The remaining TTL is unrelated to the reset.

------------------------------------------------------------------------

# Part 48 --- Sliding-Window Lab

## 55. Inspect State

Check the bounded score list printed by §52. Five distinct members may share a timestamp. With one event at 0 ms and four at 1 ms, an arrival at 10,000 ms removes only the first event and can enter. Cardinality stays at five. Reusing an active member with room available should fail the NX check.

------------------------------------------------------------------------

# Part 49 --- Token-Bucket Burst Lab

## 56. Capacity

At the same simulated time spend all five tokens. A cost-one attempt at +499 ms is denied with 998 units. At +500 ms it succeeds with zero remaining. After another 2,500 ms of inactivity the bucket is full.

------------------------------------------------------------------------

# Part 50 --- Weighted Request Lab

## 57. Cost

On a fresh synthetic bucket call `decide(client, prefix, "bucket", cost=5)`. Expect `(True, 0)`. A cost of six must fail before network access. Use a separate approved run prefix and the same cleanup rules for extra live checks.

------------------------------------------------------------------------

# Part 51 --- Per-User and Per-Tenant Lab

## 58. Two Layers

Model a user with one token and a tenant with none. Sequentially charging the user before checking the tenant wastes the user token. For admission-only accounting, expect denial with both balances unchanged. Then give the tenant one token and repeat. Expect one admission and both balances at zero. The single-key lab does not implement distributed transactions.

------------------------------------------------------------------------

# Part 52 --- Fail-Open Lab

## 59. Wrapper

In §53 the injected timeout with an emergency slot yields degraded service. This models a preapproved fallback for low-risk traffic. A real emergency slot must already have been reserved under a separate capacity cap. A confirmed denial stays denied.

------------------------------------------------------------------------

# Part 53 --- Fail-Closed Lab

## 60. Wrapper

With no slot the same fault yields unavailable after one call. Malformed replies propagate as errors. Map actual redis-py exceptions explicitly in the service boundary. The built-in TimeoutError in the fake is only a test signal.

------------------------------------------------------------------------

# Part 54 --- Concurrency Test

## 61. Distributed Clients

For an approved concurrency test, coordinate two clients using the same synthetic run prefix and log key. Have each submit four distinct events within ten seconds to a fresh key. Require five admissions and three denials in aggregate with no errors or expiry. Independent runs of §52 generate different prefixes and cannot prove this property.

------------------------------------------------------------------------

# Part 55 --- Hot-Key Test

## 62. Global Key

Simulate four workers making five checks each. Compare 20 calls on one key with five calls on each of four keys. The latter increases aggregate budget unless explicitly partitioned. Measure server CPU and latency separately under an approved load plan.

------------------------------------------------------------------------

# Part 56 --- Failure Injection

## 63. Failure 1 --- Counter Without TTL

Use a local simulator for all ten failures. Keep live fault injection separate. Model a counter created without expiry. PTTL returns -1. Verify the script refuses this state and a fresh key receives a positive TTL.

------------------------------------------------------------------------

## 64. Failure 2 --- Boundary Burst

Repeat §54. Compare ten fixed-window admissions with five log admissions across the same timestamps.

------------------------------------------------------------------------

## 65. Failure 3 --- Sliding-Window Cardinality

Offer ten distinct events at the same time. Verify that five remain. Seed six members separately and expect an error before pruning.

------------------------------------------------------------------------

## 66. Failure 4 --- Token-Bucket Burst Too Large

Compare two simulated buckets with capacities five and fifty and identical refill rates. From full, a simultaneous burst of fifty unit requests can admit five versus fifty.

------------------------------------------------------------------------

## 67. Failure 5 --- Retry Storm

Model five rejected callers with three immediate retries each. Count 20 attempts. Compare a single delayed retry per caller with jitter and an overall deadline. Expect at most ten attempts.

------------------------------------------------------------------------

## 68. Failure 6 --- Redis Unavailable / Fail-Open

Use the injected timeout in §53. Confirm only a separately reserved emergency slot permits degraded work. Record the maximum aggregate fallback load.

------------------------------------------------------------------------

## 69. Failure 7 --- Redis Unavailable / Fail-Closed

Repeat without a slot and expect unavailable. Confirm zero downstream calls and no automatic retry.

------------------------------------------------------------------------

## 70. Failure 8 --- Hot Global Limiter

Use the comparison in §62. Explain why four independent counters with the original global allowance could permit four times the intended volume.

------------------------------------------------------------------------

## 71. Failure 9 --- Limiter State Eviction

Discard a depleted bucket in the simulator. The next request sees full capacity. Record the extra admissions possible and the isolation or durable enforcement needed.

------------------------------------------------------------------------

## 72. Failure 10 --- Clock Skew

Spend five tokens, advance 500 ms and spend one. Move the simulated server clock back 100 ms. Expect an error. At the original spend time retry a fresh request. It must have zero available units. Separately test forward jumps that can reset state early.

------------------------------------------------------------------------

# Part 57 --- Troubleshooting

## 73. Too Many Requests Allowed

Check:

``` text
algorithm
limit
burst capacity
window boundary
key identity
TTL
eviction
multiple Redis databases
clock source
```

------------------------------------------------------------------------

## 74. Too Many Requests Rejected

Check:

``` text
wrong identity mapping
limit too low
token refill calculation
stale state
TTL
weighted request cost
clock issue
```

------------------------------------------------------------------------

## 75. Counter Never Resets

Check:

``` text
TTL exists
atomic initialization
key naming
window calculation
```

------------------------------------------------------------------------

## 76. Redis CPU High

Check:

``` text
limiter calls/sec
hot global key
sliding-window sorted sets
script complexity
hierarchical checks
```

------------------------------------------------------------------------

## 77. Memory High

Check:

``` text
active identities
TTL
sliding-window cardinality
quota retention
orphaned keys
```

------------------------------------------------------------------------

## 78. Latency High

Check:

``` text
Redis latency
script duration
network
hot keys
large sorted sets
multiple limiter layers
```

------------------------------------------------------------------------

## 79. Fail-Open Activated Unexpectedly

Check:

``` text
Redis timeout
connection pool
DNS/network
script errors
client fallback code
```

Fail-open events should be observable.

------------------------------------------------------------------------

## 80. Tenant Limit Incorrect

Check whether all tenant traffic maps to the same intended identity and
Redis state.

Watch for:

``` text
tenant aliases
region-specific keys
multiple databases
hashing differences
```

------------------------------------------------------------------------

# Part 58 --- Production Runbooks

## 81. Runbook --- Rejection Spike

``` text
1. Identify limiter/policy.
2. Measure rejection ratio.
3. Confirm traffic volume.
4. Confirm configured limit.
5. Check downstream health.
6. Check Redis latency/errors.
7. Check key identity mapping.
8. Check algorithm state.
9. Adjust only with capacity evidence.
10. Confirm rejection rate normalizes.
```

------------------------------------------------------------------------

## 82. Runbook --- Limiter Allows Excess Traffic

``` text
1. Confirm actual allowed rate.
2. Identify algorithm.
3. Check fixed-window boundary effect.
4. Check burst capacity.
5. Check TTL.
6. Check eviction.
7. Check clock source.
8. Check distributed clients share state.
9. Protect downstream immediately if needed.
10. Correct policy and retest.
```

------------------------------------------------------------------------

## 83. Runbook --- Redis Limiter Failure

``` text
1. Confirm Redis error.
2. Identify affected limiter.
3. Apply documented fail-open/fail-closed policy.
4. Protect downstream capacity.
5. Stop uncontrolled retries.
6. Restore Redis/client connectivity.
7. Validate limiter state.
8. Monitor recovery burst.
9. Confirm policy enforcement.
10. Review degraded-mode behavior.
```

------------------------------------------------------------------------

## 84. Runbook --- Hot Limiter Key

``` text
1. Identify hot key/policy.
2. Measure operations/sec.
3. Measure Redis CPU/latency.
4. Determine why key is global.
5. Review per-tenant/per-resource partitioning.
6. Preserve required global protection.
7. Avoid unsafe approximate bypass.
8. Load-test redesigned policy.
9. Monitor shard distribution.
10. Document capacity.
```

------------------------------------------------------------------------

## 85. Runbook --- Limiter Memory Growth

``` text
1. Measure limiter key count.
2. Measure TTL coverage.
3. Identify algorithm.
4. Measure sorted-set cardinality.
5. Check quota retention.
6. Check orphaned keys.
7. Correct expiration.
8. Bound window/cardinality.
9. Recalculate capacity.
10. Confirm memory stabilizes.
```

------------------------------------------------------------------------

# Part 59 --- Rate-Limit Design Template

## 86. Fields

``` text
Service:
Limiter name:
Protected dependency:
Identity:
Algorithm:
Sustained rate:
Burst capacity:
Window:
Request cost:
Per-user limit:
Per-tenant limit:
Global limit:
TTL:
Time source:
Expected identities:
Expected calls/sec:
Expected Redis ops/sec:
Fail-open or fail-closed:
Retry-after behavior:
Unknown decision and replay policy:
Client backoff:
Eviction protection:
Cluster placement:
Metrics:
Owner:
```

------------------------------------------------------------------------

# Part 60 --- Capacity Worksheet

## 87. Record

``` text
Downstream safe capacity:
Existing baseline load:
Reserved headroom:
Limiter target:
Expected peak clients:
Expected identities:
Redis checks/request:
Peak limiter checks/sec:
Expected state/key count:
Expected memory:
Redis CPU headroom:
Network headroom:
```

Document the capacity measurements and headroom behind the limit.

------------------------------------------------------------------------

# Part 61 --- Algorithm Decision Guide

## 88. Fixed Window

Choose when:

``` text
simple policy
boundary burst acceptable
low state cost desired
```

------------------------------------------------------------------------

## 89. Sliding Window

Choose when:

``` text
moving-window accuracy matters
boundary burst is undesirable
higher state/CPU cost is acceptable
```

------------------------------------------------------------------------

## 90. Token Bucket

Choose when:

``` text
sustained rate + explicit burst capacity
```

are natural policy requirements.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 91. Traffic Protection

-   [ ] Protected resource documented.
-   [ ] Limiter identity documented.
-   [ ] Rate vs. concurrency requirement separated.
-   [ ] Algorithm selected intentionally.
-   [ ] Limit derived from capacity/policy.
-   [ ] Burst behavior documented.
-   [ ] Fixed-window boundary behavior tested where applicable.
-   [ ] Counter + TTL atomicity tested.
-   [ ] Sliding-window cardinality tested where applicable.
-   [ ] Token refill tested where applicable.
-   [ ] Weighted request behavior tested where applicable.
-   [ ] Per-user limit tested.
-   [ ] Per-tenant limit tested.
-   [ ] Global/hierarchical design reviewed.
-   [ ] Hot-key risk tested.
-   [ ] Time source documented.
-   [ ] Fail-open/fail-closed policy documented.
-   [ ] Redis outage behavior tested.
-   [ ] Retry/backoff behavior tested.
-   [ ] Limiter state eviction risk reviewed.
-   [ ] Memory capacity reviewed.
-   [ ] Rejection metrics available.
-   [ ] Limiter errors observable.
-   [ ] Lost replies, clock jumps and failover tested.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 92. Questions

You should be able to answer:

1.  What is rate limiting?
2.  How does rate differ from concurrency?
3.  What is a quota?
4.  What determines limiter identity?
5.  How does a fixed-window limiter work?
6.  What is the fixed-window boundary-burst problem?
7.  Why must counter initialization and TTL be atomic?
8.  What is a sliding-window limiter?
9.  Why can sliding windows consume more memory?
10. Why should sorted-set members be unique?
11. What is a token bucket?
12. What is refill rate?
13. What is bucket capacity?
14. How does bucket capacity control bursts?
15. What are weighted requests?
16. What is hierarchical limiting?
17. Why can a global limiter become a hot key?
18. Why can immediate retries amplify traffic?
19. What is fail-open?
20. What is fail-closed?
21. Why must failure policy be explicit?
22. How can rate limiting protect a database?
23. Why is rate limiting only one part of cache-miss source protection?
24. Why do quota reset semantics require timezone decisions?
25. Why does limiter cardinality matter?
26. What happens if limiter state is evicted?
27. Why does clock consistency matter?
28. Which metrics should be monitored?
29. Why should limits be based on downstream capacity?
30. What must pass before a limiter is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 93. Lab Completion

-   [ ] Implemented fixed-window limiter.
-   [ ] Used atomic counter + TTL.
-   [ ] Tested allow/reject behavior.
-   [ ] Reproduced fixed-window boundary burst.
-   [ ] Implemented sliding-window limiter.
-   [ ] Inspected sorted-set state.
-   [ ] Implemented token bucket.
-   [ ] Tested token refill.
-   [ ] Tested burst capacity.
-   [ ] Tested weighted request cost.
-   [ ] Reviewed per-user limiting.
-   [ ] Reviewed per-tenant limiting.
-   [ ] Reviewed hierarchical atomicity.
-   [ ] Simulated controlled degraded admission.
-   [ ] Simulated fail-closed behavior.
-   [ ] Tested distributed clients.
-   [ ] Tested hot-key pressure.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed rate-limit design template.
-   [ ] Completed capacity worksheet.
-   [ ] Completed algorithm decision guide.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 94. Lab Cleanup

Offline checks create no Redis keys. After live calls stop, retain only the synthetic prefix and sanitized outcomes. Once the last possible write has finished, allow more than 20 seconds for expiration. Check PTTL on exactly the three run keys ending in `fixed`, `log` and `bucket`. Expect -2 for each. Investigate a persistent key (-1) or unexpected renewal with the lab owner. Isolate and dispose of the approved environment if ownership is uncertain. Never sweep a shared namespace.

------------------------------------------------------------------------

# 95. Key Takeaways

1.  Rate limiting controls operations over time; concurrency limiting
    controls simultaneous work.
2.  Quotas and short-term traffic shaping are related but distinct
    controls.
3.  Limiter identity must match the resource or consumer being
    controlled.
4.  Fixed-window counters are simple but permit boundary bursts.
5.  Counter creation and TTL assignment should be atomic.
6.  Sliding windows improve moving-window accuracy at higher state and
    processing cost.
7.  Token buckets naturally represent sustained rate plus explicit burst
    capacity.
8.  Weighted requests can model different operation costs.
9.  Per-user and per-tenant controls can protect fairness and shared
    capacity.
10. Hierarchical limiting requires careful atomicity and topology
    design.
11. Global limiter keys can become hot keys.
12. Rejected clients need backoff and jitter to avoid retry
    amplification.
13. Fail-open preserves availability but removes protection.
14. Fail-closed preserves the control boundary but rejects traffic
    during limiter failure.
15. Failure policy must be an explicit business/reliability decision.
16. Limiter state requires TTL, memory capacity, and eviction
    protection.
17. Time-sensitive algorithms require a defined time source.
18. A limiter on every request must itself meet latency and availability
    objectives.
19. Limits should be based on downstream capacity or explicit product
    policy.
20. Production readiness requires atomic decisions, realistic load
    testing, failure-mode testing, observability, and runbooks.

------------------------------------------------------------------------

# 96. References

- [SET](https://redis.io/docs/latest/commands/set/)
- [TIME](https://redis.io/docs/latest/commands/time/)
- [PTTL](https://redis.io/docs/latest/commands/pttl/)
- [ZADD](https://redis.io/docs/latest/commands/zadd/)
- [ZREMRANGEBYSCORE](https://redis.io/docs/latest/commands/zremrangebyscore/)
- [ZCARD](https://redis.io/docs/latest/commands/zcard/)
- [PEXPIRE](https://redis.io/docs/latest/commands/pexpire/)
- [Redis Lua scripting and replication](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [Redis Cluster key placement](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [Key eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- [Redis Software database replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [RFC 6585 §4 — HTTP 429](https://www.rfc-editor.org/rfc/rfc6585.html)
- [RFC 9110 §10.2.3 — Retry-After](https://www.rfc-editor.org/rfc/rfc9110.html)
- [ZRANGE](https://redis.io/docs/latest/commands/zrange/)
- [STRLEN](https://redis.io/docs/latest/commands/strlen/)
- [GET](https://redis.io/docs/latest/commands/get/)

Continue to [Chapter 26 — Redis Connection Management, Pooling & Client Reliability](26-redis-connection-management-pooling-client-reliability.md).

------------------------------------------------------------------------

# Next Chapter

[Chapter 26 — Redis Connection Management, Pooling & Client Reliability](26-redis-connection-management-pooling-client-reliability.md)

Chapter 26 will cover:

-   connection lifecycle
-   connection pooling
-   pool sizing
-   connection reuse
-   connect/read/write timeouts
-   retry behavior
-   TCP/TLS overhead
-   connection storms
-   idle connections
-   health checks
-   DNS/topology changes
-   Redis Enterprise endpoints
-   client-side backpressure
-   failover behavior
-   observability
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
