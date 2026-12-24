# Chapter 30 — Redis Multi-Tenancy, Isolation & Noisy-Neighbor Engineering

[← Previous · 29](29-redis-key-naming-namespaces-keyspace-design.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 31 →](31-redis-pubsub-messaging-real-time-event-delivery.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 3 — Application Reliability & Command Engineering\
**Level:** Intermediate → Production Multi-Tenant Redis Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Tenant keyspaces, shared and dedicated isolation models,
per-tenant workload generation, memory/CPU/network fairness, hot-tenant
detection, tenant quotas, rate limiting, concurrency control, shard-skew
analysis, migration, blast-radius testing, failure injection,
observability, troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Multi-tenant Redis systems allow multiple customers, applications,
business units, or workloads to share some Redis infrastructure.

Sharing can improve utilization and reduce operational cost, but it also
introduces contention and blast-radius risk.

A single tenant can consume disproportionate:

``` text
memory
CPU
network
connections
operations/sec
large values
hot keys
pipeline capacity
source-load capacity
```

and degrade other tenants.

By the end, you should be able to:

-   Define Redis multi-tenancy models.
-   Distinguish namespace isolation from security isolation.
-   Decide when workloads can safely share a database.
-   Identify when dedicated Redis databases are appropriate.
-   Define per-tenant resource budgets.
-   Detect noisy neighbors.
-   Detect hot tenants.
-   Detect tenant-driven shard skew.
-   Control tenant request rate and concurrency.
-   Protect memory capacity.
-   Protect connection pools.
-   Protect downstream sources.
-   Design tenant-aware observability.
-   Migrate tenants safely.
-   Reduce blast radius.
-   Inject noisy-neighbor failures.
-   Troubleshoot tenant incidents.
-   Build production runbooks and acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

Start with three questions. Who may access each record? How much work can one tenant submit? Which other tenants lose service if that work exhausts a dependency? Answer each separately. A namespace addresses identity, access controls govern permissions, and admission controls bound demand. Test isolation by measuring the impact on other tenants.

------------------------------------------------------------------------

# Part 1 --- Tenant Definition

## 3. What Is a Tenant?

A tenant may represent:

``` text
customer
hospital
business unit
application
service
team
environment
workload class
```

Define the tenant unit explicitly before designing controls.

------------------------------------------------------------------------

# Part 2 --- Shared Database Model

## 4. Architecture

Tenants A, B and C use the same database endpoint and keyspace. The service authenticates each request, checks resource access and builds a scoped key. Shared capacity can improve utilization, but an active tenant can consume slots in a common worker pool or cause another tenant's cached data to be evicted. Define how to detect and limit each shared resource before onboarding tenants.

------------------------------------------------------------------------

# Part 3 --- Dedicated Database Model

## 5. Architecture

Provision a separate Redis Software database with its own endpoint, credentials, memory limit and policies for each tenant requiring that boundary. A numbered logical database selected with SELECT does not provide this isolation. Redis Open Source Cluster supports only database zero.

Separate databases on the same cluster can still share hosts, proxies, network links, maintenance events and failure domains. Review physical placement and failover capacity. Where those dependencies violate the isolation requirement, evaluate separate infrastructure. Include the cost of extra shards, replicas, monitoring and operational ownership.

------------------------------------------------------------------------

# Part 4 --- Hybrid Model

## 6. Practical Pattern

| Requirement | Candidate design | Evidence to collect |
|---|---|---|
| Compatible access, durability and latency needs | Shared database | Authorization tests and bounded spillover under peak demand |
| Independent memory, eviction or persistence policies | Separate database | Effective policies, endpoint access and shared-node headroom |
| Independent infrastructure failure domains | Separate deployment | Placement and dependency failure tests |

Use the strictest applicable requirement. A small tenant with a strict access boundary may require more isolation than a large read-heavy tenant.

------------------------------------------------------------------------

# Part 5 --- Namespace Isolation

## 7. Key Pattern

Example:

``` text
service:tenant:1001:profile:v1:5001
service:tenant:1002:profile:v1:5001
```

This prevents accidental key-name collisions when implemented correctly.

------------------------------------------------------------------------

# Part 6 --- Namespace Is Not Authorization

## 8. Security Warning

A shared Redis credential capable of reading every tenant prefix cannot distinguish application users. The application must enforce authorization on every read, write, invalidation, batch and background job. Where practical, further restrict each service identity by database, commands and key patterns. A key prefix alone grants no protection against a client that can issue arbitrary commands.

------------------------------------------------------------------------

# Part 7 --- Application Authorization

## 9. Tenant Context

Resolve tenant membership from a verified session or service identity. Authorize the requested object before reading cache data. Include permission scope or policy revision in the cache identity if the response varies by access rights. Reject missing, malformed or unauthorized tenant context before accessing a connection pool. Apply the same rules during fallback and migration.

------------------------------------------------------------------------

# Part 8 --- Resource Isolation

## 10. Shared Resources

Even with perfect key naming, tenants may still share:

``` text
CPU
memory
network
connections
shards
```

Resource fairness needs explicit engineering.

------------------------------------------------------------------------

# Part 9 --- Tenant Budget

## 11. Define Limits

Document each budget with units, measurement window, enforcement point, owner and action on breach. A threshold that only alerts cannot reserve resources.

| Resource | Example control | Check |
|---|---|---|
| Request rate | Tenant and service admission limits | Attempts, admissions and denials per second |
| Slow work | Tenant and aggregate concurrency caps | Occupied slots, wait time and rejected work |
| Network | Payload limits and byte budgets | Encoded request and reply bytes per second |
| Memory | Enforce size and lifetime at creation, track growth | Estimated working set and observed eviction |
| Source | Coalesced cache fills with independent limits | Fills, latency and queue depth |

For strict reservations verify the platform controls available at the required scope. A shared database memory limit cannot reserve bytes for an individual prefix.

------------------------------------------------------------------------

# Part 10 --- Tenant Classes

## 12. Example

``` text
small
medium
large
critical
```

Each class can have different:

``` text
capacity assumptions
rate limits
isolation model
monitoring thresholds
```

------------------------------------------------------------------------

# Part 11 --- Memory Fairness

## 13. Problem

Tenant A can create:

``` text
millions of keys
large values
long TTLs
persistent keys
```

and consume memory needed by Tenant B.

------------------------------------------------------------------------

# Part 12 --- TTL Governance

## 14. Tenant-Aware TTL

Define TTL policy by workload.

Example:

``` text
session cache: 30 minutes
search result: 5 minutes
reference cache: 6 hours
```

Do not let individual tenants silently create unlimited persistent cache
data.

------------------------------------------------------------------------

# Part 13 --- Cardinality Budget

## 15. Estimate

Estimate peak live keys by summing the active objects, variants and simultaneous versions for each tenant. For 2,000 users with 20 distinct cached objects and two live versions, the upper estimate is 80,000 keys before shared objects or additional variants. Avoid multiplying objects already shared by all users.

------------------------------------------------------------------------

# Part 14 --- Value-Size Budget

## 16. Chapter 28 Connection

Track:

``` text
average
P95
P99
max
```

value sizes per tenant or tenant class where feasible.

One tenant with unusually large values can dominate network and memory.

------------------------------------------------------------------------

# Part 15 --- CPU Fairness

## 17. Sources of CPU

A tenant can consume excessive Redis CPU through:

``` text
high command rate
expensive commands
large collections
Lua scripts
hot keys
large pipelines
```

------------------------------------------------------------------------

# Part 16 --- Network Fairness

## 18. Byte Volume

Track:

``` text
requests/sec
×
request bytes
+
responses/sec
×
response bytes
```

A tenant with modest QPS but huge values can be a major network
consumer.

------------------------------------------------------------------------

# Part 17 --- Connection Fairness

## 19. Client Fleet

For shared pools, attribute checkouts and occupancy to requests. A socket can serve several tenants over time. For separate pools include every process, endpoint and overlapping deployment. Ten pods with four workers and eight slots each can open 320 connections for one pool per worker. Repeating the configuration for ten tenant-specific pools can raise the cap to 3,200. Preconfigure a bounded set of clients and avoid creating pools per request.

------------------------------------------------------------------------

# Part 18 --- Rate Limiting

## 20. Purpose

Per-tenant rate limits can protect:

``` text
Redis
other tenants
downstream sources
```

Possible dimensions:

``` text
requests/sec
writes/sec
expensive operations/sec
```

------------------------------------------------------------------------

# Part 19 --- Concurrency Limiting

## 21. Why Rate Alone Is Not Enough

A tenant may remain within requests/sec but issue many slow operations
concurrently.

Bound:

``` text
in-flight operations
pipelines
source loads
refresh jobs
```

------------------------------------------------------------------------

# Part 20 --- Token Bucket Concept

## 22. Model

A token bucket refills at rate r up to capacity B. Deduct the request cost only when enough tokens remain. A full bucket can admit B units immediately. Include retry attempts in the appropriate protection budget. Reject, briefly queue within a deadline or degrade according to policy. The lab uses aligned fixed windows so learners can see how their behavior differs from a token bucket.

------------------------------------------------------------------------

# Part 21 --- Rate-Limit Key

## 23. Example

``` text
ratelimit:tenant:{1001}:api
```

If atomic multi-key logic is needed, design hash tags carefully.

A rate-limit key can itself become hot.

------------------------------------------------------------------------

# Part 22 --- Noisy Neighbor

## 24. Definition

A tenant becomes a noisy neighbor when its workload degrades another tenant through a shared dependency. High traffic alone establishes only a candidate cause.

Hold the unaffected tenants' offered load and payloads constant. Compare their success, rejection, timeout and latency distributions before the spike, during it and after applying limits. Correlate the change with saturation at the same worker pool, shard, network or source. If requests are rejected before execution, a low p99 of successful calls can conceal the outage.

------------------------------------------------------------------------

# Part 23 --- Hot Tenant

## 25. Definition

A hot tenant generates disproportionate traffic.

It may be legitimate growth, not a fault.

The engineering question is whether the shared design still provides
acceptable isolation.

------------------------------------------------------------------------

# Part 24 --- Hot Key Within Hot Tenant

## 26. Combined Risk

``` text
one tenant
+
one extremely popular key
```

can create:

``` text
hot key
hot shard
network spike
source stampede after expiry
```

Apply Chapters 15, 18, and 19.

------------------------------------------------------------------------

# Part 25 --- Shard Skew

## 27. Tenant Placement

If tenant keys are concentrated through hash tags:

``` text
service:{tenant-1001}:...
```

one large tenant may concentrate traffic on one slot/shard.

Review whether full tenant co-location is actually required.

------------------------------------------------------------------------

# Part 26 --- Memory Balance vs. Traffic Balance

## 28. Different Metrics

A shard may hold only:

``` text
20% of memory
```

but process:

``` text
70% of operations
```

Monitor both storage and traffic distribution.

------------------------------------------------------------------------

# Part 27 --- Per-Tenant Metrics

## 29. Useful Dimensions

Use bounded dimensions such as service, workload class, operation and outcome. Count original requests, retries, admissions, explicit denials, timeouts, hits and misses separately. Do not put keys, tokens, personal data or arbitrary tenant IDs into metric labels. Aggregate latency histograms across workers before computing percentiles.

------------------------------------------------------------------------

# Part 28 --- Top-N Reporting

## 30. Safer Observability

Produce time-bounded top-N reports by requests, bytes, error contribution and estimated memory. Include a remainder category and sample coverage. Store opaque tenant references in restricted diagnostic reports. Emitting a changing list of top tenants as permanent labels still creates long-term cardinality growth.

------------------------------------------------------------------------

# Part 29 --- Tenant Memory Measurement

## 31. Approximation

Estimate each tenant's allocation by summing key count × mean sampled MEMORY USAGE within each value family. Stratify by size and version. One sample cannot represent a heterogeneous tenant. TTL expiry, eviction, overwrite and retries can cause application estimates to drift. Reconcile against database metrics and report uncertainty.

Follow [Chapter 29's discovery controls](29-redis-key-naming-namespaces-keyspace-design.md) for scoped inventory. SCAN can return duplicates and provides no transactional snapshot. Avoid frequent full scans. Redis Software database memory limits include shards and replicas. Account for the actual topology before comparing a primary-only estimate with that limit.

------------------------------------------------------------------------

# Part 30 --- Tenant Traffic Accounting

## 32. Best Location

Application/service telemetry often knows tenant identity better than
Redis.

Measure at the application boundary:

``` text
tenant requests
Redis commands
bytes
latency
errors
```

------------------------------------------------------------------------

# Part 31 --- Source Protection

## 33. Cache Misses

At 2,000 lookups/s, a drop from 95% hits to 70% raises misses from 100 to 600/s. That is a sixfold increase before coalescing or retries. Limit source requests and concurrency separately from Redis access. Coalesce by tenant, resource and visibility scope. A permission denial or malformed cache response must never trigger an unauthorized fallback.

------------------------------------------------------------------------

# Part 32 --- Warming Fairness

## 34. Chapter 16 Connection

Do not let one tenant's cache warming consume all:

``` text
source QPS
Redis write capacity
network
workers
```

Schedule or rate-limit warming by tenant.

------------------------------------------------------------------------

# Part 33 --- Eviction Fairness

## 35. Shared Eviction Domain

Check the actual database eviction policy and the shard under pressure. Under allkeys policies another tenant's data can be a candidate. Under volatile policies only expiring entries are eligible, so a tenant with persistent keys can shift eviction pressure to other tenants. With no eligible keys or noeviction, writes requiring additional memory can fail. Monitor rejected writes as well as evictions. Keep data requiring incompatible lifecycle guarantees in separate databases.

------------------------------------------------------------------------

# Part 34 --- Dedicated Database Trigger

## 36. Candidate Criteria

Consider dedicated isolation when a tenant has:

``` text
large memory share
high QPS
high byte volume
strict SLO
different persistence requirements
different security requirements
different maintenance needs
frequent noisy-neighbor impact
```

------------------------------------------------------------------------

# Part 35 --- Promotion Threshold

## 37. Example Policy

An illustrative trigger is a tenant exceeding 25% of estimated primary memory or 30% of admitted command volume for three consecutive 15-minute windows. Use consistent measurement scopes and minimum sample counts. Check shard saturation and peer service objectives even below these thresholds. A promoted tenant still needs downstream budgets. Treat regulatory or contractual boundaries as independent design inputs.

------------------------------------------------------------------------

# Part 36 --- Blast Radius

## 38. Design Question

Ask:

``` text
If Tenant A behaves badly, what can Tenant B lose?
```

Possible effects:

``` text
latency
cache residency
connection availability
source capacity
Redis availability
```

------------------------------------------------------------------------

# Part 37 --- Tenant Migration

## 39. Goal

Move:

``` text
Tenant A
from shared Redis
to dedicated Redis
```

without incorrect reads or uncontrolled load.

------------------------------------------------------------------------

# Part 38 --- Migration Phases

## 40. Pattern

1. Classify state, identify every reader, writer and background job, and agree on recovery objectives and stop conditions.
2. Verify target capacity, access restrictions, networking, TLS, expiry, persistence and recovery. Test rollback before changing traffic.
3. Deploy versioned routing support everywhere. Confirm that each worker can reject stale configurations safely.
4. Select the cache or authoritative procedure below. Validate identities, versions, deletions and remaining lifetimes before cutover.
5. Drain or fence old writers. Activate the new route and measure traffic on both endpoints, including source load and unaffected tenants.
6. Halt on access errors, divergent state or budget breaches. Reconcile any target-only changes before rollback. Retire old data only after the recovery window closes and old traffic has stopped.

------------------------------------------------------------------------

# Part 39 --- Cache Migration

## 41. Derived Cache

For rebuildable data, prewarm high-value records under a byte and source budget or start cold with controlled fills. Propagate invalidations and deletions to every readable copy. A stale fallback can resurrect deleted records. If freshness cannot be verified, bypass the old copy and use the authorized source path. Preserve remaining freshness if copying and never restart the full TTL blindly.

------------------------------------------------------------------------

# Part 40 --- Authoritative Redis Data

## 42. Different Standard

Use a supported, tested transfer procedure with an explicit recovery point and recovery time. Capture ongoing updates, expirations and deletions. Establish a final synchronization boundary, prevent competing writes and verify records and business invariants. Counts alone cannot establish equivalence.

After accepting writes on the target, a routing reversal can lose data. Require verified reverse synchronization or a reconciled recovery plan before returning traffic. Treat sessions, locks, quota counters and streams according to their own correctness requirements.

------------------------------------------------------------------------

# Part 41 --- Routing Layer

## 43. Tenant Routing

Map an authorized tenant to an approved endpoint and a routing generation. Never take an endpoint from request parameters or silently send an unknown tenant to the shared database. Reuse clients scoped to the intended endpoint and credential. Include the generation in diagnostic events.

------------------------------------------------------------------------

# Part 42 --- Configuration Drift

## 44. Risk

During rollout, confirm the active routing generation across web workers, background tasks and retry queues. A local generation check cannot recall an in-flight write. Drain old work or enforce fencing at the authoritative writer. Confirm the old endpoint has stopped receiving the tenant's writes before retiring it.

------------------------------------------------------------------------

# Part 43 --- Failure Isolation

## 45. Tenant-Specific Failure

A malformed tenant payload or abusive request should not crash shared
workers handling all tenants.

Use:

``` text
validation
timeouts
bounded retries
per-tenant limits
bulkheads
```

------------------------------------------------------------------------

# Part 44 --- Bulkhead Pattern

## 46. Concept

Limit admission before a tenant fills the shared worker queue. Bound tenant queues, total queue depth and wait time. Use a fair scheduler or reserve capacity when a class needs guaranteed service. Two independent caps can still allow several tenants together to monopolize global slots.

------------------------------------------------------------------------

# Part 45 --- Retry Fairness

## 47. Retry Storm

A failing tenant can generate:

``` text
request
retry
retry
retry
```

and steal capacity from healthy tenants.

Use:

``` text
bounded retries
backoff
jitter
tenant-aware retry budgets
```

------------------------------------------------------------------------

# Part 46 --- Circuit Breaking

## 48. Tenant Scope

If one tenant's dependency path is failing, a tenant-scoped circuit
breaker can prevent repeated expensive attempts while preserving other
tenants.

------------------------------------------------------------------------

# Part 47 --- Security and ACLs

## 49. Validate Deployment Controls

In Redis Software review which user, role, database and Redis ACL are bound together. Check the effective default-user access path. A broad alternative credential can bypass a narrow service policy. Review Pub/Sub channel permissions separately from key patterns.

| Controlled test | Expected result |
|---|---|
| Authorized user reads an allowed synthetic object | Exact expected value |
| User requests another tenant's object | Application rejects before issuing Redis work |
| Tenant-scoped Redis identity reads a disallowed synthetic key | Explicit permission denial |
| Request mixes authorized and unauthorized objects | Reject before dispatch |
| Unknown tenant or stale routing generation | No default endpoint fallback |

Use isolated fixtures and approved identities. A cache miss does not prove access was denied. If the service intentionally shares a broad credential, record that the tenant boundary is enforced in application code and evaluate the residual risk.

------------------------------------------------------------------------

# Part 48 --- Administrative Commands

## 50. Restriction

Allow only required operations. Keep administrative, discovery and destructive privileges away from ordinary request paths. Review scripts, multi-key operations, channel subscriptions and command categories against the deployed version. Use separate, time-limited diagnostic access for inventory or memory measurements.

------------------------------------------------------------------------

# Part 49 --- Observability

## 51. Tenant Metrics

Recommended application metrics:

``` text
tenant_redis_requests_total
tenant_redis_errors_total
tenant_redis_duration_seconds
tenant_redis_request_bytes
tenant_redis_response_bytes
tenant_cache_hits_total
tenant_cache_misses_total
```

Use controlled-cardinality dimensions.

------------------------------------------------------------------------

## 52. Protection Metrics

Track:

``` text
tenant_rate_limit_rejections
tenant_concurrency_rejections
tenant_retry_exhausted
tenant_source_loads
tenant_warming_jobs
```

------------------------------------------------------------------------

## 53. Redis Metrics

Correlate:

``` text
CPU/shard
memory/shard
network/shard
ops/sec/shard
evictions
latency
connections
```

------------------------------------------------------------------------

# Part 50 --- Tenant Health Score

## 54. Concept

A tenant health view may combine:

``` text
QPS
P99
error rate
cache hit ratio
bytes/sec
rate-limit events
source-load rate
```

Use it for diagnosis, not as an opaque correctness decision.

------------------------------------------------------------------------

# Part 51 --- Hands-On Lab

## 55. Objectives

The offline exercise compares a baseline, shared contention and bounded admission using the same low-volume arrivals. It also checks key scope, local concurrency and migration routing. The optional Redis exercise samples three synthetic strings. Neither exercise establishes real tenant isolation, server latency or sustained capacity.

------------------------------------------------------------------------

## 56. Prerequisites

Use Python 3 with assertions enabled for the two offline files. No Redis installation is required. For the optional §60 test use [Chapter 11's verified TLS helper](11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py`. Confirm a disposable database, scoped credentials, binary replies, finite timeouts and disabled retries. Allow only required connection setup, PING, SET, GET, MEMORY USAGE and PTTL for the synthetic namespace where applicable. Skip live work if these controls are unavailable.

------------------------------------------------------------------------

# Part 52 --- Tenant Key Pattern

## 57. Lab Convention

The synthetic pattern is `tutorial:chapter30:tenant:<id>:item:v1:<item>`. The optional exercise appends a unique run suffix. IDs are deliberately restricted to three test tenants. The mock assumes one verified tenant per principal. Real services must verify membership, object permissions and visibility before constructing keys.

------------------------------------------------------------------------

# Part 53 --- Workload Generator

## 58. Create `chapter30_multitenancy_lab.py`

Each tick represents 100 ms. Four slots are available and all accepted work completes at the end of that tick. Tenant 1003 arrives first to expose sensitivity to scheduling. The limited case adds two simultaneous slots per tenant and 16 admissions per tenant per aligned second. Rejected requests are dropped. No retries or queues are simulated.

```python
from collections import Counter
from threading import BoundedSemaphore

TENANTS = (1001, 1002, 1003)


def key(principal, requested, item):
    # principal comes from the trusted session in this single-tenant model.
    if (type(principal) is not int or principal not in TENANTS
            or type(requested) is not int or requested != principal):
        raise PermissionError("tenant denied")
    if type(item) is not int or not 1 <= item <= 100:
        raise ValueError("invalid item")
    return f"tutorial:chapter30:tenant:{principal}:item:v1:{item}".encode()


def simulate(mode):
    if mode not in ("baseline", "shared", "limited"):
        raise ValueError("unknown mode")
    stats = {t: Counter() for t in TENANTS}
    # Four one-tick slots. Each tick is 100 ms. Slots reset after completion.
    for tick in range(20):
        if tick % 10 == 0:
            spent = Counter()
        active = Counter()
        arrivals = ([] if mode == "baseline" else [1003] * 6) + [1001, 1002]
        for t in arrivals:
            row = stats[t]
            row["offered"] += 1
            if mode == "limited" and spent[t] >= 16:
                row["rate"] += 1
            elif mode == "limited" and active[t] >= 2:
                row["tenant_busy"] += 1
            elif sum(active.values()) >= 4:
                row["global_busy"] += 1
            else:
                active[t] += 1
                spent[t] += 1
                row["admitted"] += 1
                row["bytes"] += 8192 if t == 1003 else 256
    return stats


class Guard:
    def __init__(self):
        self.total = BoundedSemaphore(4)
        self.local = {t: BoundedSemaphore(2) for t in TENANTS}

    def read(self, client, principal, requested, item):
        name = key(principal, requested, item)
        gate = self.local[principal]
        if not gate.acquire(blocking=False):
            return "tenant_busy", None
        try:
            if not self.total.acquire(blocking=False):
                return "global_busy", None
            try:
                value = client.get(name)
                return ("miss", None) if value is None else ("hit", value)
            finally:
                self.total.release()
        finally:
            gate.release()


def route(tenant, local_epoch, active_epoch):
    if type(tenant) is not int or tenant not in TENANTS:
        raise PermissionError("unknown tenant")
    if (type(local_epoch) is not int or type(active_epoch) is not int
            or active_epoch not in (1, 2) or local_epoch != active_epoch):
        raise RuntimeError("stale or invalid route")
    return "dedicated" if tenant == 1003 and active_epoch == 2 else "shared"


if __name__ == "__main__":
    for mode in ("baseline", "shared", "limited"):
        for tenant, row in simulate(mode).items():
            print(mode, tenant, dict(row))
```

------------------------------------------------------------------------

# Part 54 --- Run Workload

## 59. Execute

Run `python chapter30_multitenancy_lab.py`. The two-second trace produces the following results. Each cell shows admissions divided by offered requests.

| Scenario | Tenant 1001 | Tenant 1002 | Tenant 1003 |
|---|---:|---:|---:|
| Baseline | 20/20 | 20/20 | No arrivals |
| Shared, four slots | 0/20 | 0/20 | 80/120 |
| Shared with tenant caps | 20/20 | 20/20 | 32/120 |

The third tenant loses 56 requests to its concurrency cap and 32 to its rate cap. The rate check runs first. It still generates 262,144 of 272,384 admitted payload bytes, about 96.2%. Adding a response-byte budget is the next experiment. The model assumes equal service time and deliberately unfavorable ordering. It predicts no Redis throughput or latency.

------------------------------------------------------------------------

# Part 55 --- Memory Skew Lab

## 60. Compare three bounded fixtures

Save as `live30.py`. On the approved target only, run `python live30.py`. The lab uses one diagnostic identity across all three synthetic namespaces. It checks stored values and allocations. It cannot test separate tenant ACLs.

```python
from secrets import token_hex
from chapter30_multitenancy_lab import TENANTS, Guard, key


def smoke(client):
    guard = Guard()
    item = 1
    run = token_hex(16).encode()
    # Reserve a new run inside each synthetic tenant namespace.
    class Scoped:
        def name(self, base):
            return base + b":run:" + run

        def get(self, base):
            return client.get(self.name(base))

    scoped = Scoped()
    print("Synthetic run", run.decode())
    for t in TENANTS:
        name = scoped.name(key(t, t, item))
        value = bytes([t - 1000]) * (8192 if t == 1003 else 256)
        if client.set(name, value, nx=True, ex=60) is not True:
            raise RuntimeError("creation unconfirmed")
        if guard.read(scoped, t, t, item) != ("hit", value):
            raise RuntimeError("unexpected result")
        used = client.memory_usage(name)
        if type(used) is not int or used <= 0 or client.pttl(name) <= 0:
            raise RuntimeError("invalid sample")
        print(t, len(value), used)


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE TENANT LAB")
    try:
        smoke(client)
    except Exception:
        raise SystemExit("Inconclusive. Stop and allow expiry.") from None
    finally:
        client.close()
```

Expect payload sizes of 256, 256 and 8,192 bytes. Record allocation separately. Compare with the estimates in §31. This sample does not measure eviction or establish a per-tenant memory guarantee.

------------------------------------------------------------------------

# Part 56 --- Rate-Limit Lab

## 61. Fixed-Window Learning Example

The simulator resets its admitted counts every ten ticks. Both caps must pass before a request consumes budget. The last tick of one window and the first tick of the next can admit a burst around the boundary. Change the arrival order and observe how a global first-come policy changes which tenants are denied.

------------------------------------------------------------------------

# Part 57 --- Atomic Rate-Limit Improvement

## 62. Shared admission decisions

The simulation serializes admissions inside one process. For a shared rate limit, avoid separate client-side INCR and EXPIRE calls. A crash between them can leave a persistent counter. Use [Chapter 25's bounded atomic example](25-redis-rate-limiting-quotas-traffic-protection.md) and verify a common clock, key placement, loss of replies and failover behavior. Two sequential tenant and global debits can partially charge rejected work. Decide whether to count attempts or enforce one admission decision.

------------------------------------------------------------------------

# Part 58 --- Concurrency Limit Lab

## 63. Application Semaphore

Guard.read uses nonblocking permits for each tenant and the whole process. A denial, a missing value and an empty byte string have different outcomes. Exceptions propagate after both permits are returned. Reuse one guard across workers in the same process. Eight processes configured with two slots per tenant can permit 16 simultaneous operations for that tenant.

Save as `check30.py` and run `python check30.py`. Expect “Admission, guard and routing checks passed”.

```python
from chapter30_multitenancy_lab import Guard, TENANTS, key, route, simulate


def rejects(error, fn, *args):
    try:
        fn(*args)
    except error:
        return
    raise AssertionError("operation unexpectedly succeeded")


for mode, expected in (("baseline", [20, 20, 0]), ("shared", [0, 0, 80]),
                       ("limited", [20, 20, 32])):
    rows = simulate(mode)
    assert [rows[t]["admitted"] for t in TENANTS] == expected
    for row in rows.values():
        assert row["offered"] == sum(row[k] for k in
            ("admitted", "rate", "tenant_busy", "global_busy"))
assert rows[1003]["bytes"] == 262144
assert rows[1003]["rate"] == 32 and rows[1003]["tenant_busy"] == 56


class Fake:
    calls = 0
    def get(self, name):
        self.calls += 1
        if name.endswith(b":3"):
            raise TimeoutError
        return b"" if name.endswith(b":1") else None


g, client = Guard(), Fake()
assert key(1001, 1001, 1) != key(1002, 1002, 1)
rejects(PermissionError, g.read, client, 1001, 1002, 1)
rejects(ValueError, g.read, client, 1001, 1001, "*")
assert client.calls == 0
for gate, reason in ((g.local[1001], "tenant_busy"), (g.total, "global_busy")):
    slots = 2 if reason == "tenant_busy" else 4
    for _ in range(slots):
        assert gate.acquire(False)
    assert g.read(client, 1001, 1001, 1) == (reason, None)
    for _ in range(slots):
        gate.release()
assert client.calls == 0
for _ in range(5):
    rejects(TimeoutError, g.read, client, 1001, 1001, 3)
assert client.calls == 5
assert g.read(client, 1001, 1001, 1) == ("hit", b"")
assert g.read(client, 1001, 1001, 2) == ("miss", None)
assert route(1003, 1, 1) == "shared"
assert route(1003, 2, 2) == "dedicated"
assert route(1001, 2, 2) == "shared"
rejects(RuntimeError, route, 1003, 1, 2)
rejects(PermissionError, route, 9999, 2, 2)
print("Admission, guard and routing checks passed")
```

------------------------------------------------------------------------

# Part 59 --- Global + Tenant Limits

## 64. Layered Protection

A local guard limits only the operations that pass through it. Include refresh jobs, retries and background work. Apply fleet-level admission or partition a fixed budget across the maximum number of workers. Test the design during scaling and failure. Do not report a capacity refusal as a cache miss.

------------------------------------------------------------------------

# Part 60 --- Hot-Tag Lab

## 65. Key Pattern

Use Chapter 29's offline slot function to compare keys containing `{tenant-1003}` with independent item keys. One common tag concentrates the tagged keys under standard Cluster hashing. Verify the actual database policy. Use a smaller co-location group only when the operation permits it.

------------------------------------------------------------------------

# Part 61 --- Tenant Migration Lab

## 66. Simulated Routing

The route function moves tenant 1003 from shared at generation 1 to dedicated at generation 2. A worker with generation 1 must stop when the authority requires 2. The test covers routing decisions only. Production still needs a trusted generation source, cutover coordination and protection against stale in-flight writes.

------------------------------------------------------------------------

# Part 62 --- Cold Migration Protection

## 67. Cache Use Case

If Tenant `1003` moves to an empty dedicated cache:

``` text
all first reads may miss
```

Protect source using:

``` text
warming
single-flight
source concurrency limits
rate limiting
```

------------------------------------------------------------------------

# Part 63 --- Failure Injection

## 68. Failure 1 --- Traffic Flood

Use offline scenarios for §§68–77. Compare peer admission rates in §59. Reverse the arrival order and check whether the same traffic still causes starvation. Measure real latency only under an approved isolated load plan.

------------------------------------------------------------------------

## 69. Failure 2 --- Memory Flood

Model 10,000 entries at 8 KiB each. Expect 78.125 MiB of payload before overhead. Compare the estimate with the tenant's budget and record the expected response to pressure.

------------------------------------------------------------------------

## 70. Failure 3 --- Connection Flood

Repeat §19 with twice as many pods. Confirm the configured connection ceiling doubles and check server and client headroom without forcing live connections open.

------------------------------------------------------------------------

## 71. Failure 4 --- Hot Tenant Hash Tag

Use §65 to count distinct reference slots. Explain why this cannot establish real shard CPU utilization.

------------------------------------------------------------------------

## 72. Failure 5 --- Retry Storm

Model 100 failed requests with two additional attempts each. Expect at most 300 attempts from that layer. Apply a separate retry budget of 20 extra attempts and compare the resulting maximum of 120. Retry only operations safe to repeat.

------------------------------------------------------------------------

## 73. Failure 6 --- Warming Storm

A simulated warm-up of 1,000 objects at 25 fills/s needs at least 40 seconds. Cap source concurrency and bytes independently. Pause if interactive work breaches its objective.

------------------------------------------------------------------------

## 74. Failure 7 --- Expiration Storm

Model 1,000 entries reaching expiry at once. Compare a staggered schedule within their freshness bounds. Expiration alone cannot predict source QPS. Include arrival timing and request coalescing.

------------------------------------------------------------------------

## 75. Failure 8 --- Large-Value Tenant

At 100 replies/s compare 256-byte and 8,192-byte values. The latter sends 32 times as many payload bytes. Measure protocol overhead separately.

------------------------------------------------------------------------

## 76. Failure 9 --- Partial Migration

Model an active generation of 2 with two workers still using 1. Check that both stale workers reject dispatch and that only the current generation selects the target.

------------------------------------------------------------------------

## 77. Failure 10 --- Missing Tenant Boundary

Use the same item ID under two synthetic principals. Require distinct names and confirm an unauthorized lookup makes zero calls to the fake Redis client. Verify actual platform permissions separately under §49.

------------------------------------------------------------------------

# Part 64 --- Troubleshooting

## 78. One Tenant Slow

Check:

``` text
tenant QPS
tenant bytes
tenant hit ratio
tenant source loads
hot keys
rate-limit events
shard placement
```

Determine whether the issue is tenant-local or shared-resource
saturation.

------------------------------------------------------------------------

## 79. All Tenants Slow After One Tenant Spike

Check:

``` text
Redis CPU
network
memory
evictions
connections
hot shard
source capacity
```

Then identify the tenant contribution.

------------------------------------------------------------------------

## 80. Memory Pressure

Check:

``` text
top tenant key counts
value sizes
TTL coverage
persistent keys
migration duplicates
```

------------------------------------------------------------------------

## 81. One Shard Hot

Check:

``` text
tenant hash tags
hot keys
tenant traffic
slot distribution
```

------------------------------------------------------------------------

## 82. Rate Limit Rejections High

Determine whether:

``` text
tenant traffic legitimately increased
limit is too low
retry loop is amplifying traffic
application is batching incorrectly
```

Do not simply raise the limit before checking capacity.

------------------------------------------------------------------------

## 83. Source Overloaded

Check:

``` text
tenant miss rate
expiration
invalidation
warming
cold migration
single-flight
source concurrency limits
```

------------------------------------------------------------------------

## 84. Dedicated Tenant Still Impacts Shared System

Check shared dependencies:

``` text
application worker pool
source database
network
Kubernetes nodes
connection management
```

Redis isolation alone may not isolate the entire request path.

------------------------------------------------------------------------

# Part 65 --- Production Runbooks

## 85. Runbook --- Noisy Tenant

``` text
1. Confirm shared SLO impact.
2. Identify top tenant by QPS/bytes/errors.
3. Check Redis CPU/network/memory.
4. Check shard skew.
5. Apply bounded tenant rate/concurrency controls.
6. Protect source dependencies.
7. Verify healthy tenants recover.
8. Determine root workload change.
9. Evaluate dedicated isolation.
10. Document capacity adjustment.
```

------------------------------------------------------------------------

## 86. Runbook --- Tenant Memory Runaway

``` text
1. Identify growing tenant namespace.
2. Measure key creation rate.
3. Check TTL coverage.
4. Sample value size/MEMORY USAGE.
5. Estimate tenant memory share.
6. Stop runaway creation if needed.
7. Correct lifecycle.
8. Clean confirmed derived keys in bounded batches if safe.
9. Monitor memory/evictions.
10. Add tenant budget alert.
```

------------------------------------------------------------------------

## 87. Runbook --- Tenant Hot Shard

``` text
1. Identify hot shard.
2. Identify tenant contribution.
3. Inspect hash tags.
4. Identify hot keys.
5. Confirm co-location requirement.
6. Redesign placement if safe.
7. Migrate gradually.
8. Load-test.
9. Monitor shard P99/CPU/network.
10. Document placement policy.
```

------------------------------------------------------------------------

## 88. Runbook --- Promote Tenant to Dedicated Redis

1. Agree on the security boundary, service objectives, recovery plan and migration owner.
2. Size the target and verify access, monitoring and shared dependencies.
3. Rehearse cutover and rollback using the correct data-role procedure from §§40–42.
4. Deploy generation-aware routing to all producers and consumers.
5. Warm or synchronize within the agreed budget. Validate target state and deletions.
6. Drain or fence old writers and activate the approved cutover.
7. Verify generation convergence, read correctness, source capacity and peer service levels.
8. Stop and reconcile divergent writes before rollback if a gate fails.
9. Preserve the old recovery path until the rollback window closes.
10. Retire obsolete access and data under the approved lifecycle procedure.

------------------------------------------------------------------------

## 89. Runbook --- Tenant Retry Storm

``` text
1. Identify tenant/error source.
2. Measure retries vs. original requests.
3. Cap tenant concurrency.
4. Stop unbounded retries.
5. Add backoff/jitter.
6. Apply circuit breaker if appropriate.
7. Protect Redis/source.
8. Verify other tenants recover.
9. Correct failure handling.
10. Add retry amplification alert.
```

------------------------------------------------------------------------

# Part 66 --- Tenant Design Template

## 90. Fields

``` text
Tenant definition:
Tenant count:
Tenant classes:
Shared/dedicated model:
Key namespace:
Authorization model:
Expected keys/tenant:
Expected memory/tenant:
Expected QPS/tenant:
Expected bytes/sec/tenant:
Connection budget:
Concurrency budget:
Rate limit:
TTL policy:
Large-value limit:
Hot-key risk:
Hash-tag policy:
Source-load budget:
Warming policy:
Retry budget:
Migration trigger:
Dedicated-DB trigger:
Metrics:
Owner:
```

------------------------------------------------------------------------

# Part 67 --- Tenant Capacity Table

## 91. Example

| Tenant | Offered requests/s | Admitted/s with caps | Payload bytes/s | Tenant slot cap |
|---|---:|---:|---:|---:|
| 1001 | 10 | 10 | 2,560 | 2 |
| 1002 | 10 | 10 | 2,560 | 2 |
| 1003 | 60 | 16 | 131,072 | 2 |
| Aggregate | 80 | 36 | 136,192 | 4 shared |

These are two-second simulation averages. The aggregate ceiling of four slots overrides the sum of tenant caps. For deployment add measured resident keys, allocation, peak operations, source demand and isolation requirements.

------------------------------------------------------------------------

# Part 68 --- Promotion Decision

## 92. Questions

Evaluate:

``` text
What percentage of memory?
What percentage of operations?
What percentage of network?
Does tenant create shard skew?
Does tenant have stricter SLO?
Does tenant need different security?
Does tenant need different persistence?
Has tenant caused repeated incidents?
```

------------------------------------------------------------------------

# Part 69 --- Blast-Radius Review

## 93. Questions

For one tenant failure:

``` text
Can it exhaust memory?
Can it exhaust connections?
Can it saturate CPU?
Can it saturate network?
Can it overload the source?
Can it trigger evictions for others?
Can it consume all workers?
Can it trigger retry storms?
```

Every "yes" requires an explicit mitigation or accepted risk.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 94. Multi-Tenant Engineering

-   [ ] Tenant definition documented.
-   [ ] Shared/dedicated model documented.
-   [ ] Namespace convention documented.
-   [ ] Tenant authorization reviewed.
-   [ ] Namespace not treated as security boundary.
-   [ ] Key-count budget defined.
-   [ ] Memory budget defined.
-   [ ] QPS budget defined.
-   [ ] Network budget defined.
-   [ ] Connection budget defined.
-   [ ] Concurrency budget defined.
-   [ ] TTL policy defined.
-   [ ] Persistent-key policy defined.
-   [ ] Large-value risk measured.
-   [ ] Hot-key risk measured.
-   [ ] Hash-tag policy reviewed.
-   [ ] Hot-shard risk tested.
-   [ ] Tenant rate limiting tested where needed.
-   [ ] Tenant concurrency limiting tested.
-   [ ] Global capacity limit retained.
-   [ ] Retry budget defined.
-   [ ] Source protection tested.
-   [ ] Warming fairness tested.
-   [ ] Tenant observability available.
-   [ ] Promotion criteria defined.
-   [ ] Migration tested.
-   [ ] Blast-radius review completed.
-   [ ] Cross-tenant access and stale-route denial verified.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 95. Questions

You should be able to answer:

1.  What is Redis multi-tenancy?
2.  What are the benefits of a shared database?
3.  What are the risks of a shared database?
4.  What are the benefits of dedicated databases?
5.  What is a hybrid tenant model?
6.  Why is a key namespace not a security boundary?
7.  Why must tenant identity come from trusted context?
8.  Which Redis resources can tenants contend for?
9.  What should a tenant budget include?
10. Why classify tenants?
11. How can one tenant create memory pressure?
12. Why track tenant value sizes?
13. How can a tenant consume excessive CPU?
14. Why measure bytes as well as QPS?
15. Why use both rate and concurrency limits?
16. What is a noisy neighbor?
17. What is a hot tenant?
18. How can tenant hash tags create shard skew?
19. Why can memory balance differ from traffic balance?
20. Why use controlled-cardinality tenant metrics?
21. Why is application telemetry useful for tenant accounting?
22. How can cache misses make one tenant overload the source?
23. Why must warming be tenant-aware?
24. How can shared eviction reduce isolation?
25. When should a tenant be considered for dedicated Redis?
26. Why is cache migration different from authoritative-state migration?
27. What is a tenant routing layer?
28. Why are retry budgets important in multi-tenant systems?
29. What is a bulkhead?
30. What must pass before a multi-tenant Redis design is
    production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 96. Lab Completion

-   [ ] Created tenant-aware key patterns.
-   [ ] Verified three expiring fixtures on the approved endpoint.
-   [ ] Generated normal tenant traffic.
-   [ ] Generated noisy tenant traffic.
-   [ ] Compared per-tenant requests.
-   [ ] Tested tenant memory skew.
-   [ ] Reviewed value-size skew.
-   [ ] Implemented learning rate limit.
-   [ ] Reviewed atomic rate-limit requirement.
-   [ ] Implemented tenant concurrency guard.
-   [ ] Implemented global + tenant limit concept.
-   [ ] Tested hot hash-tag behavior.
-   [ ] Reviewed tenant routing.
-   [ ] Reviewed cold migration protection.
-   [ ] Modeled traffic flood.
-   [ ] Modeled memory flood.
-   [ ] Modeled connection flood.
-   [ ] Modeled hot-shard behavior.
-   [ ] Modeled retry storm.
-   [ ] Modeled warming storm.
-   [ ] Modeled expiration storm.
-   [ ] Modeled large-value tenant.
-   [ ] Modeled partial migration.
-   [ ] Modeled missing tenant boundary.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed tenant design template.
-   [ ] Completed blast-radius review.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 97. Lab Cleanup

The offline exercises never contact Redis. The optional smoke test closes its client and creates at most three strings with 60-second lifetimes. Keep the synthetic run ID for verification. After the last possible write plus the expiry interval, check PTTL on only the exact three names constructed in §60. Expect -2 for each. If a collision, ambiguous write or persistent key occurs, stop and reconcile with the disposable database owner. Never sweep a tenant prefix.

For a production migration, follow the ownership and generation checks in Chapter 29 and preserve rollback state until the migration owner releases it.

------------------------------------------------------------------------

# 98. Key Takeaways

1.  Multi-tenancy shares infrastructure but also shares failure and
    resource pressure.
2.  Tenant prefixes prevent key collisions but are not security
    boundaries.
3.  Tenant authorization must be enforced through trusted application
    and platform controls.
4.  Tenant budgets should cover memory, CPU-driving traffic, network,
    connections, and concurrency.
5.  QPS alone is insufficient; byte volume and command cost matter.
6.  TTL governance prevents tenants from silently creating permanent
    cache growth.
7.  Large values can make a moderate-QPS tenant a major resource
    consumer.
8.  Rate limits protect throughput; concurrency limits protect in-flight
    capacity.
9.  Use both tenant-specific and global limits.
10. A noisy neighbor is a shared-resource isolation problem, not merely
    a high-QPS tenant.
11. Hash tags can concentrate a large tenant on one slot/shard.
12. Monitor per-shard traffic as well as memory.
13. Application telemetry is often the best source of tenant-aware
    request accounting.
14. Tenant cache misses, warming, and retries can overload authoritative
    sources.
15. Shared eviction domains can allow one tenant's memory growth to
    affect another.
16. Large, hot, critical, or differently regulated tenants may justify
    dedicated Redis.
17. Tenant migrations require controlled routing and source protection.
18. Retry budgets and bulkheads prevent failing tenants from consuming
    all capacity.
19. Blast-radius analysis should be performed before production, not
    only after an incident.
20. Production multi-tenancy requires explicit isolation, fairness,
    observability, migration, and incident-response design.

------------------------------------------------------------------------

# 99. References

- [Redis Software access control](https://redis.io/docs/latest/operate/rs/security/access-control/)
- [Redis Software ACL overview](https://redis.io/docs/latest/operate/rs/security/access-control/redis-acl-overview/)
- [Redis Open Source ACLs](https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/)
- [Redis Software clustering](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/)
- [Eviction policies](https://redis.io/docs/latest/develop/reference/eviction/)
- [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [SCAN](https://redis.io/docs/latest/commands/scan/)
- [SELECT and deployment compatibility](https://redis.io/docs/latest/commands/select/)
- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
- [Database settings and memory limits](https://redis.io/docs/latest/operate/rs/databases/configure/)
- [Redis Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [SET options](https://redis.io/docs/latest/commands/set/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 31 — Redis Pub/Sub, Messaging & Real-Time Event Delivery](31-redis-pubsub-messaging-real-time-event-delivery.md) begins Part 4. Review channel scope, subscriber disconnects, delivery guarantees and slow consumers.
