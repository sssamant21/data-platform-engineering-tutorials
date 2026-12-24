# Chapter 40 — Redis Enterprise Performance Troubleshooting & Production Incident Engineering

[← Previous · 39](39-redis-enterprise-observability-metrics-alerting-slo-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 41 →](41-redis-enterprise-capacity-planning-scaling-resource-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 6 — Observability, Reliability, Change & Governance\
**Level:** Advanced → Production Incident & Performance Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Developers, Incident Responders\
**Lab type:** Symptom-first triage, client/server isolation, latency
diagnosis, CPU/memory/eviction incidents, connection saturation,
hot/big-key analysis, shard skew, network pressure,
replication/persistence impact, safe evidence collection, mitigation
drills, failure injection, RCA evidence, troubleshooting runbooks, and
production acceptance

------------------------------------------------------------------------

# 1. Objective

This chapter turns the telemetry from Chapter 39 into a production incident workflow. Start with a user-visible symptom, identify the affected requests, compare client and server evidence, and test a reversible mitigation. Record what would disprove the leading explanation before making a change.

The worked incident in sections 66 and 79 follows requests that time out while waiting for a client connection. The ten runbooks in sections 103–112 cover latency, CPU, memory, connections, shard skew, replication, retries, failover, routing and lost telemetry. Apply the recovery checks in section 73 to every runbook.

------------------------------------------------------------------------

# 2. Core Production Principle

Do not start with:

``` text
Redis is slow.
```

Start with evidence:

``` text
Which users?
Which service?
Which operation?
Which database?
Which shard/node?
When did it start?
What changed?
What resource changed at the same time?
```

------------------------------------------------------------------------

# Part 1 --- Incident Priorities

## 3. Order

During an incident:

``` text
1. Protect users.
2. Stabilize the system.
3. Preserve evidence.
4. Diagnose root cause.
5. Prevent recurrence.
```

Root-cause investigation should not delay a safe mitigation when user
impact is severe.

------------------------------------------------------------------------

# Part 2 --- First Five Minutes

## 4. Confirm Impact

Record the earliest known impact and detection times in UTC, service, region, database ID, affected operations and current owner. Compare the eligible request count, failures, timeouts and latency distribution with an equivalent healthy window. Include requests that timed out before sending a command. Treat timeouts as a subset of failures when appropriate to avoid double counting.

For example, 200 failed requests out of 10,000 eligible requests gives a 2% failure rate. If 150 of those failures were timeouts, the timeout rate is 1.5%. Report both rates with the interval and sample count. Assign an incident lead, an investigator and a communications owner for a sustained material impact.

## 5. Check Scope

Determine:

``` text
one client?
one service?
one database?
one shard?
one node?
one region?
all Redis workloads?
```

Scope dramatically reduces the search space.

------------------------------------------------------------------------

# Part 3 --- Build the Timeline

## 6. Correlate

Capture:

``` text
first alert
first user impact
deployment
configuration change
traffic spike
failover
backup
persistence event
node event
network event
```

Do not rely on memory after the incident.

------------------------------------------------------------------------

# Part 4 --- Client vs. Redis

## 7. Critical Split

High application Redis latency can come from:

``` text
application
connection pool
DNS
TLS
network
Redis
retry behavior
```

Before tuning Redis, determine whether requests are actually reaching
Redis slowly.

------------------------------------------------------------------------

# Part 5 --- Latency Decomposition

## 8. Model

Trace a single logical operation from application entry to final outcome. Record pool acquisition, DNS and TLS for new connections, command attempts, response transfer, decoding and backoff. Attribute overlapping phases only once. A pool timeout can end the request before the first Redis command.

For one sequential trace, 77 ms waiting for a connection plus 3 ms issuing and receiving a GET gives 80 ms total. Do not subtract endpoint P99 from application P99 to estimate pool wait. Different requests may determine each percentile. Compare matched traces and count failures separately.

------------------------------------------------------------------------

# Part 6 --- Application Evidence

## 9. Capture

``` text
Redis operation
P50/P95/P99
timeouts
connection errors
pool wait
retry count
payload size
fallback/source latency
```

Avoid logging raw sensitive keys.

------------------------------------------------------------------------

# Part 7 --- Redis Baseline

## 10. Compare With Normal

Capture:

``` text
ops/sec
CPU
memory
connections
network
evictions/sec
expirations/sec
replication
persistence
per-shard metrics
```

Compare with known normal and peak baselines.

------------------------------------------------------------------------

# Part 8 --- Safe Redis Inspection

## 11. Useful Commands

Start with Redis Software database, proxy, shard and node views. Confirm the database ID, shard roles and incident window. For the v2 endpoint described in Chapter 39, endpoint latency histogram buckets use microseconds. Compare with client milliseconds only after unit conversion. Confirm a single cluster-wide scrape per collector to avoid duplicated totals.

Where supported, an authorized observer can request a relevant INFO section such as `INFO memory`, `INFO stats`, `INFO clients`, `INFO replication` or `INFO persistence`. Record scope, server identity and time for each sample. A proxied response might omit or aggregate fields. Never extrapolate one shard's response to the entire cluster. Missing fields mean unknown. Avoid collecting unfiltered dumps.

------------------------------------------------------------------------

# Part 9 --- Avoid Dangerous Diagnostics

## 12. Production Safety

Prefer existing telemetry and owner-supplied synthetic examples. Avoid KEYS, continuous command tracing and full keyspace sweeps during an incident. SCAN requires a cursor. In the isolated lab, a single example request is `SCAN 0 MATCH tutorial:chapter40:* COUNT 50`.

COUNT is a work hint. A page may be empty with a nonzero cursor, contain duplicates across iterations or return more entries than requested. MATCH does not eliminate scanning work. For a bounded sample, stop after five calls, two seconds, a zero cursor or any resource alarm, whichever comes first. Check the budget before each call and use finite socket timeouts. Reuse the returned cursor only in the same supported context. Record a partial sample as incomplete. Avoid retaining raw keys.

------------------------------------------------------------------------

# Part 10 --- High Latency Decision Tree

## 13. Flow

| Observation | First comparison | Next action |
| --- | --- | --- |
| Application latency rises and pool wait rises | Pool leases, queue depth, timeouts before send | Inspect worker concurrency and lease duration in section 32 |
| Endpoint latency rises on one shard | Same-role peers, request distribution, background work | Check sections 17–20 |
| Endpoint latency rises broadly | Attempt rate, CPU, response bytes and storage | Separate increased demand from increased cost per command |
| Client latency rises but endpoint timing stays flat | Matched traces, DNS, TLS, route and decoding | Check sections 35–39 and 58–60 |
| Metrics vanish | Target inventory, last sample time and independent probes | Start section 112 in parallel |

Several branches may apply at once. For example, a slow dependency can lengthen leases, exhaust a pool and trigger retries.

------------------------------------------------------------------------

# Part 11 --- High CPU

## 14. Questions

When CPU rises:

``` text
Did ops/sec rise?
Did command mix change?
Did one shard rise?
Did value size rise?
Did a hot key appear?
Did background work begin?
```

CPU is a symptom, not a root cause.

------------------------------------------------------------------------

# Part 12 --- CPU With Higher Traffic

## 15. Capacity

If:

``` text
CPU ↑
ops/sec ↑
latency ↑
```

the workload may have exceeded safe capacity.

Confirm whether traffic growth is legitimate or retry-amplified.

------------------------------------------------------------------------

# Part 13 --- CPU Without Higher Traffic

## 16. Investigate

If:

``` text
CPU ↑
ops/sec flat
```

look for:

``` text
more expensive commands
larger values
hot-key concentration
background operations
changed data structures
```

------------------------------------------------------------------------

# Part 14 --- Single Hot Shard

## 17. Pattern

Compare per-shard CPU, commands, bytes and latency with peers in the same role and on similar hardware. One busy primary can reflect a hot key, many distinct keys sharing a hash tag, a large response, a migration or background persistence. Verify the database's routing policy before assuming a hash tag controls placement. A hot shard alone cannot identify a particular key.

------------------------------------------------------------------------

# Part 15 --- Hot Key

## 18. Evidence

Use:

``` text
application top-key-family telemetry
per-shard traffic
per-shard CPU
request distribution
```

Do not depend solely on production-wide key scans.

------------------------------------------------------------------------

# Part 16 --- Hot-Key Mitigation

## 19. Options

Depending on semantics:

``` text
local/application cache
request coalescing
refresh-ahead
replicated logical copies
key decomposition
rate limiting
source protection
```

Do not split a key if doing so breaks required atomicity.

------------------------------------------------------------------------

# Part 17 --- Big Key

## 20. Symptoms

Start with one approved key from a known workload and determine its type. For a string, STRLEN reports bytes. HLEN, LLEN, SCARD, ZCARD and XLEN report collection counts. A small hash can still contain a huge field. A missing key may return zero for length commands, so distinguish disappearance from an empty value.

Where supported, `MEMORY USAGE tutorial:chapter40:fixture SAMPLES 5` estimates allocated bytes, including overhead. For nested types the default sample covers five elements. Avoid SAMPLES 0 on an unknown collection because it inspects all elements. Compare the estimate with encoded response bytes and client decoding time. Never dump the full value to identify its size.

------------------------------------------------------------------------

# Part 18 --- Big-Key Mitigation

## 21. Options

Cap response sizes, fetch only needed fields or paginate when the application contract permits it. Test compression against CPU and latency. Keep atomicity and consistency requirements explicit before splitting an object.

UNLINK removes the key from the namespace immediately and can defer expensive reclamation. It still deletes data and can cause refill traffic. Use an approved data-change procedure only after confirming ownership, recoverability and source capacity. Monitor reclamation and client impact before any further batch.

------------------------------------------------------------------------

# Part 19 --- Memory Pressure

## 22. Evidence

Check:

``` text
used memory
memory limit
headroom
key growth
value growth
TTL coverage
evictions
fragmentation/RSS where relevant
```

------------------------------------------------------------------------

# Part 20 --- Memory Growth

## 23. Questions

``` text
Are keys increasing?
Are values larger?
Did TTL disappear?
Did persistent keys increase?
Did a new namespace appear?
Did traffic/data ingestion change?
```

------------------------------------------------------------------------

# Part 21 --- Eviction Storm

## 24. Pattern

``` text
memory near limit
evictions/sec rises
hit ratio falls
source QPS rises
source latency rises
Redis misses increase
```

This can create a feedback loop.

------------------------------------------------------------------------

# Part 22 --- Eviction Feedback Loop

## 25. Flow

At 10,000 lookups/s, a hit ratio drop from 99% to 90% raises misses from 100/s to 1,000/s. With one source request per miss, this adds 900 requests/s. Measure actual source traffic because coalescing, retries and negative caching can change that relationship.

First protect the source with approved concurrency limits or request coalescing. Check whether evictions, scheduled expiration or a new key format caused the misses. Restore capacity or revert the validated regression gradually, then verify both Redis and source latency.

------------------------------------------------------------------------

# Part 23 --- OOM / Write Rejection

## 26. Check

Separate a Redis command rejection from a host or container out-of-memory kill. Capture the sanitized error class, affected command, eviction policy, eligible keys, shard memory and host pressure. Under noeviction, memory-growing commands can be rejected while reads continue. A volatile policy can also run out of keys eligible for eviction. Avoid replaying rejected writes in a tight loop. Changing eviction policy can discard required data and needs a separate review.

------------------------------------------------------------------------

# Part 24 --- TTL Problems

## 27. Missing TTL

A cache namespace unexpectedly containing persistent keys can cause
steady memory growth.

Sample safely and use application ownership/telemetry to validate TTL
policy.

------------------------------------------------------------------------

# Part 25 --- Expiration Storm

## 28. Pattern

Many keys populated together with identical TTL can expire together.

Symptoms:

``` text
expiration spike
miss spike
source spike
latency spike
```

Mitigations include TTL jitter, refresh-ahead, and source protection.

------------------------------------------------------------------------

# Part 26 --- Connection Exhaustion

## 29. Symptoms

``` text
pool wait
pool timeout
connection errors
high connection count
new-connection spike
```

Determine whether exhaustion is client-side, server-side, or both.

------------------------------------------------------------------------

# Part 27 --- Connection Leak

## 30. Pattern

``` text
connections steadily rise
traffic stable
connections do not return
```

Investigate client lifecycle and connection ownership.

------------------------------------------------------------------------

# Part 28 --- Connection-Per-Request

## 31. Anti-Pattern

Repeatedly creating connections adds:

``` text
TCP
TLS
authentication
socket setup
```

and can cause avoidable latency and server pressure.

Use correctly sized pools.

------------------------------------------------------------------------

# Part 29 --- Pool Too Small

## 32. Pattern

When pool occupancy is high, compare acquisition wait, lease duration, worker count, connection creation and whether leases are returned on errors. Normal server CPU is consistent with requests waiting in the application. A slow server can also cause longer leases, so inspect matched traces. Test a bounded concurrency reduction or revert a recent pool change on one canary. Increase the pool only when the fleet budget and downstream capacity allow it.

------------------------------------------------------------------------

# Part 30 --- Pool Too Large

## 33. Risk

For 30 pods with four independent worker pools per pod and 20 connections per pool, the configured upper bound is 2,400 connections. During a rollout with six additional pods, the bound rises to 2,880. Add monitoring, other services, dedicated blocking consumers and failover demand. Count shared pools only once. Compare the projected peak with actual endpoint capacity and reserve before resizing.

------------------------------------------------------------------------

# Part 31 --- Reconnect Storm

## 34. Trigger

Often follows:

``` text
failover
network interruption
certificate rotation
Redis restart
```

Use bounded reconnects with backoff/jitter.

------------------------------------------------------------------------

# Part 32 --- Network Saturation

## 35. Evidence

Check:

``` text
bytes/sec
packet loss
RTT
retransmission where available
large values
cross-zone/region routing
```

Equal ops/sec does not imply equal network load.

------------------------------------------------------------------------

# Part 33 --- Client CPU

## 36. Often Missed

Large payloads, serialization, compression, TLS, and response processing
can saturate application CPU while Redis remains healthy.

Correlate client CPU with Redis call latency.

------------------------------------------------------------------------

# Part 34 --- Serialization Regression

## 37. Pattern

A deployment changes:

``` text
payload schema
serialization format
compression
object size
```

and Redis latency appears to rise.

Measure encoded bytes and client encode/decode time.

------------------------------------------------------------------------

# Part 35 --- Retry Storm

## 38. Pattern

Define an attempt at one instrumentation boundary. If 1,000 eligible reads each issue one command and 200 require two additional attempts, the client issues 1,400 attempts. That is 1.4 attempts per operation, or 40% extra traffic. Server-side counts may differ when attempts fail before delivery. Keep operations that never acquire a connection visible in the application denominator.

------------------------------------------------------------------------

# Part 36 --- Retry Mitigation

## 39. Use

Use one overall deadline, a small attempt cap, backoff with jitter and a retry budget shared across layers. A client library, middleware and application can otherwise multiply attempts. Retry only operations whose semantics permit it. If the response to an increment or queue mutation is lost, reconcile the business operation before replay. Reducing retries can expose errors, so monitor final application outcomes alongside traffic.

------------------------------------------------------------------------

# Part 37 --- Pipeline Problems

## 40. Oversized Pipeline

A very large pipeline can create:

``` text
buffering
large responses
tail latency
client memory pressure
unfairness
```

Tune batch size by measurement.

------------------------------------------------------------------------

# Part 38 --- No Pipelining

## 41. RTT-Bound Workload

Many tiny sequential commands can be dominated by round trips.

Consider bounded pipelining or appropriate multi-key commands when
semantics allow.

------------------------------------------------------------------------

# Part 39 --- Expensive Command Pattern

## 42. Investigate

Compare command mix and payload distributions with the healthy window. Where supported and authorized, inspect a small bounded slow log sample such as `SLOWLOG GET 5`. Its execution duration is in microseconds and excludes client communication. Check the capture threshold, retention and shard scope. A quiet slow log cannot rule out queueing, slow transfers or commands below the threshold. Protect arguments and client details. Retain only redacted command families and timings.

------------------------------------------------------------------------

# Part 40 --- Lua Script Incident

## 43. Risks

Long/unbounded Lua logic can block useful Redis work.

Check:

``` text
recent script deployment
script execution pattern
input size
loop bounds
hot key
```

Keep production scripts small and bounded.

------------------------------------------------------------------------

# Part 41 --- Transaction Contention

## 44. WATCH Retries

High contention can create repeated optimistic transaction conflicts.

Track application retry counts and hot entities.

Lua or different data modeling may be more appropriate for some atomic
updates.

------------------------------------------------------------------------

# Part 42 --- Distributed Lock Incident

## 45. Symptoms

``` text
lock acquisition latency
lock timeout
retry storm
hot lock key
expired lease
duplicate work
```

Check lease sizing and ownership semantics.

------------------------------------------------------------------------

# Part 43 --- Rate-Limiter Incident

## 46. Hot Limiter

A global rate-limit key can become a hot coordination point.

Check:

``` text
limiter key distribution
request rate
Lua execution
regional behavior
```

------------------------------------------------------------------------

# Part 44 --- Pub/Sub Incident

## 47. Symptoms

``` text
subscriber disconnect
missed events
slow subscriber
large messages
fan-out pressure
```

Remember: plain Pub/Sub is not durable replay.

------------------------------------------------------------------------

# Part 45 --- Streams Incident

## 48. Signals

Separate undelivered group lag from delivered but unacknowledged work in the pending entries list (PEL). For a known lab stream with an existing group, inspect `XINFO GROUPS tutorial:chapter40:events` and `XPENDING tutorial:chapter40:events workers - + 10` where supported. These are separate fixtures from section 78.

Lag can be unavailable. Treat null as unknown. Extended XPENDING reports idle time since delivery and delivery count for the sampled entries. The first ten IDs need not have the longest idle times. Check consumer progress, processing deadlines, acknowledgements and retries before claiming any work. A pending entry may still be in progress.

------------------------------------------------------------------------

# Part 46 --- Stream Backlog

## 49. Capacity

For one group with 60,000 undelivered entries, arrivals at 800/s and sustained delivery capacity of 1,000/s, net catch-up is 200/s. At steady rates the undelivered queue drains in about 300 seconds. If delivery capacity is at or below arrivals, the queue cannot drain under that load. Check successful processing, PEL growth and downstream effects separately. Fast delivery can hide a growing acknowledgement backlog.

------------------------------------------------------------------------

# Part 47 --- Replication Lag

## 50. Causes

Check:

``` text
write rate
network
replica CPU
replica memory
full sync
persistence activity
large writes
```

------------------------------------------------------------------------

# Part 48 --- Repeated Full Sync

## 51. Investigate

``` text
replica restart
network instability
backlog too small
peak replication traffic
resource pressure
```

Repeated full sync can itself increase load.

------------------------------------------------------------------------

# Part 49 --- Failover Degradation

## 52. Timeline

Record failure onset, detection, promotion, routing change, reconnect and sustained application recovery on a common timeline. Overlapping phases can run in parallel. Compare elapsed disruption with the recovery time objective (RTO). Separately record time to restored redundancy. Use Chapter 35's per-operation evidence to reconcile missing acknowledgements and uncertain writes before declaring the data safe.

------------------------------------------------------------------------

# Part 50 --- Persistence Pressure

## 53. Correlate

When RDB/AOF activity overlaps with high traffic, monitor:

``` text
CPU
memory/COW
storage latency
network
application latency
```

Do not disable durability impulsively during an incident without
understanding RPO impact.

------------------------------------------------------------------------

# Part 51 --- Backup Pressure

## 54. Check

If performance degradation overlaps backup:

``` text
backup start/end
network
storage
CPU
memory
dataset size
```

Use product-specific evidence before concluding causation.

------------------------------------------------------------------------

# Part 52 --- Active-Active Incident

## 55. Geo Diagnosis

Check:

``` text
local Redis health
inter-region network
geo replication delay
catch-up
regional capacity
application routing
```

Remote staleness can be a consistency-model effect rather than local
Redis slowness.

------------------------------------------------------------------------

# Part 53 --- Region Misrouting

## 56. Pattern

A regional application accidentally uses a remote Redis endpoint.

Symptoms:

``` text
higher RTT
higher application Redis latency
local Redis underused
```

Validate endpoint/configuration.

------------------------------------------------------------------------

# Part 54 --- Kubernetes Incident

## 57. Check

``` text
pod restarts
node pressure
CPU throttling
memory limits
network policy
DNS
secret rotation
autoscaling
```

Redis client problems can originate from the application platform.

------------------------------------------------------------------------

# Part 55 --- DNS

## 58. Symptoms

``` text
connection setup slow
intermittent resolution
only new connections affected
existing connections healthy
```

Measure DNS separately.

------------------------------------------------------------------------

# Part 56 --- TLS

## 59. Symptoms

``` text
handshake errors
certificate errors
new connections fail
existing pooled connections survive
```

Check certificate rotation and trust chain.

------------------------------------------------------------------------

# Part 57 --- Authentication

## 60. Distinguish

Authentication failures can look like availability failures to an
application.

Check secret version and rotation timing before blaming Redis
performance.

------------------------------------------------------------------------

# Part 58 --- Monitoring Blind Spot

## 61. Missing Evidence

If Redis metrics disappear during the incident, investigate the
monitoring pipeline independently.

Use:

``` text
application metrics
logs
host telemetry
Redis Enterprise UI/API
```

as alternate evidence where available.

------------------------------------------------------------------------

# Part 59 --- Change Correlation

## 62. Ask

``` text
What changed in the previous 5/15/60 minutes?
```

Check:

``` text
application deploy
Redis config
ACL/certificate
traffic source
data sync
batch job
maintenance
infrastructure
```

------------------------------------------------------------------------

# Part 60 --- Known Workload Windows

## 63. Baseline Separately

If batch/data-sync jobs are known to increase Redis load, establish
separate baselines for:

``` text
steady state
batch window
maintenance window
```

Do not confuse known workload effects with unrelated incidents.

------------------------------------------------------------------------

# Part 61 --- Evidence Collection Template

## 64. Minimum Set

``` text
UTC/local timestamp
application error rate
application Redis P95/P99
timeouts
pool wait
retries
Redis ops/sec
CPU
memory
evictions/sec
connections
network
per-shard metrics
replication
persistence
recent changes
```

------------------------------------------------------------------------

# Part 62 --- Before/After Windows

## 65. Compare

Collect:

``` text
15-30 min before incident
incident window
15-30 min after recovery
```

This supports RCA.

------------------------------------------------------------------------

# Part 63 --- Hypothesis Table

## 66. Use

Worked example using the synthetic request records in section 79. In the incident window, 90 of 100 requests finish in 4 ms, eight take 80 ms and two time out after 100 ms without sending a command. The two failed requests spend the entire interval waiting for the pool.

| Hypothesis | Supporting evidence | Evidence that would weaken it | Next test |
| --- | --- | --- | --- |
| Pool contention | Long acquisition spans and two pre-send timeouts | Free leases and negligible wait on affected requests | Compare outstanding leases, hold time and worker concurrency |
| Hot shard | A primary has higher CPU and endpoint latency than peers | Matched shard timings remain normal and workload is balanced | Check per-shard request and byte distributions |
| Eviction pressure | Memory near limit, rising evictions and more source reads | Stable headroom, no evictions and stable misses | Compare growth, expiry and source traffic |

Only the pool symptoms are supplied by the synthetic records. The other rows describe evidence to seek. Investigate why leases became scarce before attributing the incident to pool size.

------------------------------------------------------------------------

# Part 64 --- Mitigation Selection

## 67. Prefer Reversible Actions

For each candidate, identify the owner, scope, expected improvement, observation window, reversal procedure and abort condition. For the section 66 example, return a canary to its last known good concurrency setting while keeping a comparable control. Compare offered load, completed work, queue depth, errors and wait. Reverse the change if backlog or user errors worsen. Falling P99 with collapsed throughput is insufficient evidence of recovery.

------------------------------------------------------------------------

# Part 65 --- Change One Thing

## 68. During Diagnosis

When possible, make one controlled mitigation at a time and record:

``` text
timestamp
change
expected effect
actual effect
```

This preserves causal evidence.

------------------------------------------------------------------------

# Part 66 --- Scaling

## 69. Not Always the Fix

Adding capacity can help genuine saturation.

It may not fix:

``` text
single hot key
bad client pool
remote-region routing
retry storm
large object
incorrect TTL
```

Scale based on bottleneck evidence.

------------------------------------------------------------------------

# Part 67 --- Restart

## 70. Caution

Before a restart, verify the affected component, persistence and restore path, healthy redundancy, target capacity and reconnection risk. Record volatile evidence where safe. Escalate when authority, redundancy or durability is uncertain. Use the approved Redis Software maintenance workflow and verify one component at a time. A restart can erase evidence and trigger synchronization or reconnect pressure.

------------------------------------------------------------------------

# Part 68 --- Flush

## 71. Never as Generic Fix

Never flush a database as a generic performance intervention. Even a rebuildable cache can overwhelm its source when every client misses at once. If a specific cache entry is invalid, follow the owner's targeted invalidation and refill procedure.

------------------------------------------------------------------------

# Part 69 --- Forcing Expiration/Deletion

## 72. Caution

Mass deletion can cause:

``` text
CPU
memory churn
source misses
network
latency
```

Use bounded deletion and understand downstream effects.

------------------------------------------------------------------------

# Part 70 --- Recovery Verification

## 73. Do Not Stop at Green

Agree on a recovery window and target before acting. For example, require three consecutive five-minute windows at representative demand with error rate and application P99 within their objectives. Verify completed throughput, pool wait, retries, source load and queue depth. Confirm no new write rejections, data discrepancies or monitoring gaps.

Record application recovery separately from replica rebuild, persistence recovery and backlog clearance. Keep residual risks assigned to an owner. Reopen or escalate if symptoms return, writes remain uncertain or the mitigation compromises a protection requirement.

------------------------------------------------------------------------

# Part 71 --- Root Cause

## 74. Separate

Document:

``` text
trigger
root cause
contributing factors
impact
detection gap
mitigation
prevention
```

Avoid attributing root cause solely from correlation.

------------------------------------------------------------------------

# Part 72 --- Blameless RCA

## 75. Focus

Use language centered on:

``` text
system conditions
controls
design assumptions
monitoring gaps
process improvements
```

rather than individual blame.

------------------------------------------------------------------------

# Part 73 --- Corrective Actions

## 76. Categories

``` text
application
Redis configuration
capacity
data model
client behavior
observability
runbook
testing
deployment guardrail
```

Assign owner and due date outside the tutorial workflow.

------------------------------------------------------------------------

# Part 74 --- Hands-On Lab

## 77. Safety

Use an exclusive disposable database, synthetic data and an isolated test receiver. Confirm identity, TLS, ACLs, topology, telemetry, workload ceilings, rollback owner and stop conditions. Introduce one change at a time. Stop on a resource alarm, unexpected reply, uncertain write, lost observability or an exceeded budget. Restore and verify the healthy baseline between trials.

Model faults offline when safe isolation is unavailable. Record an unobserved effect as inconclusive. A bounded workload may finish without measurable pressure. Never escalate traffic just to obtain the expected graph.

------------------------------------------------------------------------

# Part 75 --- Baseline Generator

## 78. Python

Save the [Chapter 39 baseline module](./39-redis-enterprise-observability-metrics-alerting-slo-engineering.md) as `observe39.py` for its nearest-rank summary function and the [Chapter 11 helper](./11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py`. Use the verified CA, DNS name, explicit port and named ACL identity. Permit PING and scope GET and SET to the disposable prefix.

Each trial creates ten fresh keys with five-minute expiry, then times 100 GETs with 100 ms pauses. The first trial reads each key ten times. The second reads one key 91 times and the remaining nine once each. Each trial checks its 30-second budget before starting another operation. In-flight calls can complete later.

```python
from secrets import token_hex
from time import perf_counter_ns, sleep
from observe39 import summary


def probe(client, hot=False, clock=perf_counter_ns, pause=sleep):
    prefix = "tutorial:chapter40:" + token_hex(12)
    start = clock()

    def check_time():
        if clock() - start >= 30_000_000_000:
            raise TimeoutError("trial budget reached")

    for i in range(10):
        check_time()
        if client.set(f"{prefix}:{i}", str(i).encode(), nx=True, ex=300) is not True:
            raise RuntimeError("unconfirmed fixture write")
    samples = []
    for j in range(100):
        check_time()
        i = 0 if hot and j < 90 else j % 10
        key = f"{prefix}:{i}"
        t0 = clock()
        result = client.get(key)
        elapsed = clock() - t0
        if result != str(i).encode():
            raise RuntimeError("missing or unexpected fixture")
        samples.append(elapsed)
        if j < 99:
            pause(0.1)
    return summary(samples)


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE CH40 INCIDENT LAB")
    try:
        print("uniform GET", probe(client))
        print("concentrated GET", probe(client, hot=True))
    finally:
        client.close()
```

Capture client, endpoint and shard telemetry before and after. The script excludes setup writes from GET timing and aborts on an unexpected result. Preserve failed trials separately. Different fresh key sets may land on different shards. Verify placement before attributing differences to skew. This is a small diagnostic probe, not a capacity benchmark.

------------------------------------------------------------------------

# Part 76 --- Latency Lab

## 79. Percentiles

Run this offline with the same `observe39.py`. Each row represents one completed logical operation, including timed-out calls. The example assumes each successful request sends at least one Redis command and there is no fallback. Measure pool time as the total non-overlapping acquisition wait within that operation.

```python
from observe39 import summary


def compare(rows):
    # One row per completed logical request, including failures.
    elapsed, waits = [], []
    failures = attempts = 0
    for total_ms, wait_ms, sent, success in rows:
        if any(type(x) is not int or x < 0 for x in (total_ms, wait_ms, sent)):
            raise ValueError("expected nonnegative integer observations")
        if wait_ms > total_ms or type(success) is not bool or (success and sent == 0):
            raise ValueError("inconsistent observation")
        elapsed.append(total_ms * 1_000_000)
        waits.append(wait_ms * 1_000_000)
        failures += int(not success)
        attempts += sent
    if not elapsed:
        raise ValueError("no observations")
    return (summary(elapsed)["p99_ms"], summary(waits)["p99_ms"],
            failures / len(elapsed), attempts / len(elapsed))


normal = [(4, 1, 1, True)] * 100
incident = normal[:90] + [(80, 77, 1, True)] * 8 + [(100, 100, 0, False)] * 2
print(compare(normal))
print(compare(incident))
```

| Sample | Application P99 | Pool wait P99 | Failure fraction | Commands sent per operation |
| --- | ---: | ---: | ---: | ---: |
| Normal | 4 ms | 1 ms | 0 | 1.00 |
| Incident | 100 ms | 100 ms | 0.02 | 0.98 |

Both failed requests stopped before sending a command. Excluding them would hide the deadline failures. The eight slow successes each spent 77 ms waiting and 3 ms elsewhere. Check the paired observations before drawing conclusions from the equal P99 values. A hundred requests illustrate the method but give limited evidence about sustained tail behavior.

------------------------------------------------------------------------

# Part 77 --- Pool Exhaustion Lab

## 80. Small Pool

First reproduce the offline timeline in section 79. For an isolated live trial use a two-connection blocking pool and three workers. Arrange a finite acquisition timeout and guaranteed release in a finally block. Hold both leases briefly under a test harness and observe the third worker. Record whether it acquired a lease or timed out, whether Redis saw a command and whether the next control request succeeded. End the trial if any lease remains checked out beyond the safety budget.

------------------------------------------------------------------------

# Part 78 --- Connection Churn Lab

## 81. Bounded

Compare ten sequential PINGs over a reused connection with ten sequential fresh TLS connections using the same verified identity. Close each new client after its single test. Measure handshake and authentication separately from PING. Use one client at a time, finite timeouts and no automatic retries. Reconcile with the change in endpoint connection counts over the surrounding scrape windows.

------------------------------------------------------------------------

# Part 79 --- Hot-Key Lab

## 82. Workload

Use the two section 78 trials. Check that the observed client distribution matches the intended one. Compare primary-shard request deltas over equivalent windows and record the placement of the busiest key if available. A hot key need not create CPU saturation at this low rate. Do not infer absence of skew from a quiet CPU graph.

------------------------------------------------------------------------

# Part 80 --- Big-Value Lab

## 83. Controlled

With a preapproved byte limit, compare one synthetic string each at 1 KiB, 100 KiB and 1 MiB. Use fresh keys with NX and five-minute expiry. Read each at most ten times sequentially and compare response bytes, latency and client CPU. Skip any size outside the budget. Record the distribution as a small sample and avoid drawing tail SLO conclusions.

------------------------------------------------------------------------

# Part 81 --- Memory Pressure Lab

## 84. Disposable Instance

Model a shard with a 4 GiB limit and 3.5 GiB in use. Remaining nominal headroom is 0.5 GiB. A projected 0.75 GiB increase exceeds that margin by 0.25 GiB. Compare eviction and noeviction policies using synthetic signals. For live observation use a pre-sized disposable fixture with a fixed allocation budget. Stop at the agreed threshold before inducing host pressure.

------------------------------------------------------------------------

# Part 82 --- Expiration Storm Lab

## 85. Same TTL

Compare a synthetic cohort of 100 simultaneous inserts with 60-second expiry against the same cohort spread across 45–75 seconds of lifetime. Plot expiration counts, cache misses and simulated source calls. Expiry alone does not generate reads. Apply the same lookup schedule in each trial and record the scrape resolution.

------------------------------------------------------------------------

# Part 83 --- Retry Storm Lab

## 86. Controlled

Replay section 38's attempt counts offline. Compare 1,000 initial reads plus two retries on each of 200 failures with a policy permitting just one retry per failed request. Expect 1,400 versus 1,200 attempts when all permitted retries occur. Backoff affects timing while the attempt cap limits total work. Use a simulated clock and record final outcomes under a shared deadline.

------------------------------------------------------------------------

# Part 84 --- Network Latency Lab

## 87. Disposable Network

Use a disposable client test double to add a fixed 25 ms delay outside the Redis call. An otherwise 4 ms operation then takes about 29 ms. Record the injected delay separately from execution. Label this simulated client delay. For an actual network test require an isolated lab path, automatic fault expiry and a verified independent recovery route.

------------------------------------------------------------------------

# Part 85 --- Replication Lag Lab

## 88. HA Environment

Start with the missing-replica and link-state fixtures from Chapter 39. For a live drill use Chapter 35's approved isolated HA workflow. Record initial redundancy, progress, sync mode, load during catch-up and final freshness. Stop before any second disruption if redundancy is degraded.

------------------------------------------------------------------------

# Part 86 --- Failover Lab

## 89. Measure

Use the Chapter 35 lab controls, including an independent observer and bounded marker writer. Capture the milestones in section 52, reconnect volume, stable application service, acknowledged-write reconciliation and the time redundancy returns. Label routing-only simulations separately from an actual promotion.

------------------------------------------------------------------------

# Part 87 --- Persistence Correlation Lab

## 90. Where Supported

Use the Chapter 34 workflow for the applicable product. Compare a matched workload before, during and after an approved persistence event. Record actual overlap, storage latency, memory and client P99. If the event finished between samples, report insufficient evidence. Do not issue standalone administrative commands against a managed database.

------------------------------------------------------------------------

# Part 88 --- Shard-Skew Lab

## 91. Clustered Lab

Confirm the intended hash policy and primary placement before using a shared hash tag. Use equal request counts and value sizes for concentrated and distributed trials. Compare actual per-shard command deltas on the same topology. Unverified routing or a single primary makes this comparison inconclusive.

------------------------------------------------------------------------

# Part 89 --- Failure Injection

## 92. Failure 1 --- Client Pool Exhaustion

Verify high application latency with healthy Redis server metrics.

## 93. Failure 2 --- Hot Key

Verify traffic/CPU concentration.

## 94. Failure 3 --- Big Value

Verify network and tail-latency increase.

## 95. Failure 4 --- Memory Pressure

Verify headroom and eviction/OOM signals.

## 96. Failure 5 --- Expiration Storm

Verify miss/source amplification.

## 97. Failure 6 --- Retry Storm

Verify request amplification.

## 98. Failure 7 --- Network Delay

Verify server/client latency divergence.

## 99. Failure 8 --- Replication Degradation

Verify lag and redundancy signals.

## 100. Failure 9 --- Failover/Reconnect Storm

Verify application recovery timeline.

## 101. Failure 10 --- Hot Shard

Compare the database average with the busiest primary and record any hidden skew.

------------------------------------------------------------------------

# Part 90 --- Troubleshooting Matrix

## 102. Symptoms

| Symptom | First check | Discriminating evidence |
| --- | --- | --- |
| High application P99 | Matched spans | Time waiting for a lease versus time after sending |
| High CPU | Command and byte rates | Increase across peers versus one primary |
| Memory growth | Key count and sizes | Persistent keys, payload growth or buffer pressure |
| Evictions | Policy and rate | Falling hit ratio and increasing source requests |
| Timeouts | Delivery stage | Before send, in flight or after an ambiguous write |
| High connections | Pool inventory | Fleet growth, leaked leases or reconnect churn |
| One busy shard | Placement and key families | Single hot key, shared slot or background work |
| Replication lag | Link and progress | New writes outpacing apply rate or a full sync |
| Remote staleness | Regional route | Local acknowledgement versus remote visibility |
| Missing telemetry | Target inventory and freshness | Failed scrape versus missing series or backend outage |

------------------------------------------------------------------------

# Part 91 --- Runbook: High Latency

## 103. Procedure

``` text
1. Confirm user impact and time window.
2. Capture application P95/P99 and errors.
3. Check pool wait/timeouts.
4. Compare Redis-side latency.
5. Check ops/sec and command mix.
6. Check per-shard CPU/latency.
7. Check memory/evictions.
8. Check network and value sizes.
9. Correlate recent changes.
10. Apply lowest-risk mitigation and verify.
```

------------------------------------------------------------------------

# Part 92 --- Runbook: High CPU

## 104. Procedure

``` text
1. Confirm affected database/node/shard.
2. Compare ops/sec with baseline.
3. Check one-shard vs all-shard impact.
4. Check hot-key/key-family telemetry.
5. Check value sizes/command mix.
6. Check retries.
7. Check background operations.
8. Reduce avoidable workload.
9. Scale only if saturation is genuine.
10. Verify CPU and P99 recovery.
```

------------------------------------------------------------------------

# Part 93 --- Runbook: Memory / Eviction

## 105. Procedure

``` text
1. Confirm memory/headroom.
2. Measure eviction rate.
3. Check key/value growth.
4. Check TTL coverage.
5. Identify big keys/key families.
6. Check hit ratio/source load.
7. Protect source systems.
8. Apply approved capacity/data fix.
9. Verify eviction/source recovery.
10. Update capacity forecast.
```

------------------------------------------------------------------------

# Part 94 --- Runbook: Connection Exhaustion

## 106. Procedure

``` text
1. Check application pool.
2. Check server connections.
3. Check pool wait/timeouts.
4. Check connection creation rate.
5. Check deployment/autoscaling/failover.
6. Identify leaks or connection-per-request.
7. Add bounded backpressure/reuse.
8. Validate fleet connection budget.
9. Confirm recovery.
10. Add/adjust alerting.
```

------------------------------------------------------------------------

# Part 95 --- Runbook: Hot Key / Hot Shard

## 107. Procedure

``` text
1. Identify hot shard.
2. Compare peers.
3. Identify hot key/key family.
4. Check hash tags/tenant skew.
5. Confirm business semantics.
6. Reduce abusive traffic if necessary.
7. Apply safe caching/coalescing/distribution.
8. Verify shard balance.
9. Verify P99.
10. Update data-model guardrails.
```

------------------------------------------------------------------------

# Part 96 --- Runbook: Replication Lag

## 108. Procedure

``` text
1. Measure lag/freshness.
2. Check write rate.
3. Check network.
4. Check replica CPU/memory.
5. Check full/partial sync.
6. Check persistence overlap.
7. Reduce avoidable pressure.
8. Restore healthy replication.
9. Confirm redundancy.
10. Review RPO/capacity.
```

------------------------------------------------------------------------

# Part 97 --- Runbook: Retry Storm

## 109. Procedure

``` text
1. Confirm original failure.
2. Measure retry ratio.
3. Identify retrying services.
4. Reduce retry attempts.
5. Add/verify backoff and jitter.
6. Enforce deadlines.
7. Protect Redis/source dependencies.
8. Recover underlying dependency.
9. Confirm traffic normalizes.
10. Correct retry policy.
```

------------------------------------------------------------------------

# Part 98 --- Runbook: Failover Degradation

## 110. Procedure

``` text
1. Confirm failover timeline.
2. Confirm new primary/database health.
3. Measure client reconnects.
4. Check connection pool recovery.
5. Check new-primary capacity.
6. Check replication restoration.
7. Check application errors/P99.
8. Stabilize traffic.
9. Restore redundancy.
10. Record application RTO and loss evidence.
```

------------------------------------------------------------------------

# Part 99 --- Runbook: Network / Remote Endpoint

## 111. Procedure

``` text
1. Compare client vs Redis-side latency.
2. Check DNS.
3. Check RTT/packet loss.
4. Check endpoint/region.
5. Check TLS handshake failures.
6. Check bytes/sec/value size.
7. Correct routing/network issue.
8. Verify reconnect.
9. Confirm application P99.
10. Add route/network monitoring.
```

------------------------------------------------------------------------

# Part 100 --- Runbook: Monitoring Blind Spot

## 112. Procedure

``` text
1. Confirm telemetry gap.
2. Identify missing source.
3. Use alternate evidence.
4. Check metrics endpoint/exporter.
5. Check auth/TLS/network.
6. Restore collection.
7. Validate dashboards.
8. Validate alert delivery.
9. Document blind period.
10. Add meta-monitoring.
```

------------------------------------------------------------------------

# Part 101 --- Incident Worksheet

## 113. Header

``` text
Incident:
Date:
Environment:
Redis database:
Services:
Incident commander:
Redis owner:
Start:
Detection:
Mitigation:
Recovery:
```

## 114. Impact

``` text
User impact:
Error rate:
P95:
P99:
Timeout rate:
Business impact:
```

## 115. Redis Evidence

``` text
Ops/sec:
CPU:
Memory:
Evictions/sec:
Expirations/sec:
Connections:
Network:
Hot shard:
Replication:
Persistence:
```

## 116. Client Evidence

``` text
Pool utilization:
Pool wait:
Reconnects:
Retries:
Client CPU:
Payload size:
```

## 117. Change Evidence

``` text
Deployments:
Configuration:
Traffic:
Batch/data sync:
Failover:
Maintenance:
Network:
```

------------------------------------------------------------------------

# Part 102 --- RCA Template

## 118. Fields

``` text
Summary:
Customer/user impact:
Start/end:
Detection:
Trigger:
Root cause:
Contributing factors:
Why safeguards did not prevent it:
Mitigation:
Recovery validation:
Corrective actions:
Monitoring improvements:
Runbook improvements:
```

------------------------------------------------------------------------

# Part 103 --- Performance Baseline Template

## 119. Record

| Signal | Normal | Peak | Incident | After mitigation |
| --- | --- | --- | --- | --- |
| Application P99, ms | 4 | Unknown | 100 | Pending |
| Pool wait P99, ms | 1 | Unknown | 100 | Pending |
| Failed operations | 0% | Unknown | 2% | Pending |
| Commands sent per operation | 1.00 | Unknown | 0.98 | Pending |
| Endpoint requests/s | Unknown | Unknown | Unknown | Pending |
| Busiest primary CPU and memory | Unknown | Unknown | Unknown | Pending |
| Evictions/s and network bytes/s | Unknown | Unknown | Unknown | Pending |
| Connections and retry attempts | Unknown | Unknown | Unknown | Pending |

Only the first four rows use section 79's synthetic evidence. Replace all values with matched measurements for an actual investigation.

------------------------------------------------------------------------

# Part 104 --- Mitigation Decision Table

## 120. Examples

| Evidence | Reversible first action | Check or rollback signal |
| --- | --- | --- |
| Retry amplification | Cap retries on a canary | Final failures and request volume |
| Pool contention | Revert recent concurrency change | Queue growth, acquisition wait and completed work |
| Hot cache key | Coalesce duplicate reads | Freshness and source load |
| Memory pressure | Pause noncritical cache population | Rejections, misses and source saturation |
| Remote endpoint | Test the verified local route | Correctness, readiness and latency |
| One overloaded shard | Limit nonessential work for that key family | Peer load and affected requests |
| Broad saturation | Shed approved low-priority work | Critical throughput and backlog |
| Deployment regression | Revert a compatible canary | Error rate and schema compatibility |

Set numeric abort thresholds with the service owner before acting. Avoid automatic reversal after an irreversible state change.

------------------------------------------------------------------------

# Part 105 --- Escalation Package

## 121. Vendor/Platform Support

Prepare:

``` text
exact timestamps/time zone
Redis Enterprise version
database/topology
affected endpoints
impact
metrics
logs
recent changes
reproduction
actions already taken
```

Redact secrets.

------------------------------------------------------------------------

# Part 106 --- Production Acceptance Checklist

## 122. Incident Readiness

-   [ ] Application Redis P95/P99 available.
-   [ ] Client pool metrics available.
-   [ ] Retry metrics available.
-   [ ] Database ops/sec available.
-   [ ] CPU/memory/network available.
-   [ ] Per-shard metrics available where supported.
-   [ ] Eviction/expiration rates available.
-   [ ] Replication metrics available.
-   [ ] Persistence metrics available.
-   [ ] Backup health available.
-   [ ] Hot-key/key-family telemetry strategy defined.
-   [ ] Big-key investigation procedure defined.
-   [ ] Connection budget documented.
-   [ ] Memory headroom target documented.
-   [ ] Normal/peak baseline documented.
-   [ ] Change/deployment markers available.
-   [ ] Incident worksheet available.
-   [ ] RCA template available.
-   [ ] High-latency runbook tested.
-   [ ] High-CPU runbook tested.
-   [ ] Memory/eviction runbook tested.
-   [ ] Connection runbook tested.
-   [ ] Hot-key/shard runbook tested.
-   [ ] Replication runbook tested.
-   [ ] Retry-storm runbook tested.
-   [ ] Failover runbook tested.
-   [ ] Network runbook tested.
-   [ ] Monitoring-blind-spot runbook tested.
-   [ ] Failure drills completed.
-   [ ] Escalation package template ready.
-   [ ] Post-recovery validation defined.

------------------------------------------------------------------------

# Knowledge Validation

## 123. Questions

1.  What should be established before saying "Redis is slow"?
2.  Why is incident scope important?
3.  What components make up application Redis latency?
4.  Why can Redis be healthy while application latency is high?
5.  Why should P99 be compared with baseline?
6.  Why can average database CPU hide an incident?
7.  What evidence suggests a hot key?
8.  What evidence suggests a big value?
9.  Why can memory eviction amplify source load?
10. What causes an expiration storm?
11. How does a small client pool cause apparent Redis latency?
12. Why is an oversized pool also dangerous?
13. What causes reconnect storms?
14. Why should network bytes/sec be inspected?
15. How can client CPU cause apparent Redis slowness?
16. What is retry amplification?
17. Why can an oversized pipeline hurt latency?
18. Why can long Lua scripts be dangerous?
19. Which signals indicate a Streams backlog?
20. What can cause replication lag?
21. Why can repeated full sync worsen an incident?
22. Why is application RTO longer than promotion time?
23. Why should persistence impact be measured rather than assumed?
24. How can Active-Active remote staleness differ from local latency?
25. Why should recent changes be placed on the incident timeline?
26. Why should mitigations be reversible where possible?
27. Why does adding capacity not solve every Redis problem?
28. Why should evidence be captured before restart when possible?
29. What should post-recovery validation include?
30. What must exist before a team is production incident-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 124. Lab Completion

Record live, simulated, inconclusive and deferred exercises separately. Attach evidence before checking off a live acceptance item.

-   [ ] Generated baseline workload.
-   [ ] Captured normal P50/P95/P99.
-   [ ] Captured Redis resource baseline.
-   [ ] Tested client pool exhaustion.
-   [ ] Tested connection churn.
-   [ ] Tested hot key.
-   [ ] Tested big value.
-   [ ] Tested memory pressure.
-   [ ] Tested expiration storm.
-   [ ] Compared TTL jitter.
-   [ ] Tested retry storm.
-   [ ] Tested network delay.
-   [ ] Tested replication lag.
-   [ ] Tested failover/reconnect.
-   [ ] Observed persistence correlation.
-   [ ] Tested shard skew.
-   [ ] Completed ten failure scenarios.
-   [ ] Used troubleshooting matrix.
-   [ ] Reviewed ten incident runbooks.
-   [ ] Completed incident worksheet.
-   [ ] Completed RCA template.
-   [ ] Completed baseline table.
-   [ ] Completed mitigation decision table.
-   [ ] Completed escalation package.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 125. Lab Cleanup

Stop clients, remove temporary impairments and confirm that network, redundancy, monitoring and resource settings match the approved baseline. Allow the section 78 keys to expire naturally. Retire only resources recorded in the disposable lab inventory. Preserve sanitized observations and disclose any changes still awaiting reversal.

------------------------------------------------------------------------

# 126. Key Takeaways

1.  Start Redis incidents with user impact, scope, time, and evidence.
2.  Application Redis latency includes much more than Redis execution
    time.
3.  Client pool wait, DNS, TLS, network, and retries can mimic Redis
    slowness.
4.  P95/P99 are essential for tail-latency incidents.
5.  Correlate high CPU with traffic, commands, values and shard distribution.
6.  Cluster averages can hide one saturated shard.
7.  Hot keys and big keys create different failure modes and require
    different fixes.
8.  Memory pressure can trigger eviction and source-amplification
    feedback loops.
9.  Missing TTLs and synchronized TTLs are common cache reliability
    risks.
10. Connection pools can be both too small and too large.
11. Reconnect storms often appear after failover or network events.
12. Network throughput matters as much as command count for large-value
    workloads.
13. Client serialization and CPU can cause apparent Redis latency.
14. Aggressive retries can turn a small failure into a larger outage.
15. Pipeline size must be bounded and measured.
16. Long server-side scripts and high-contention coordination can create
    latency.
17. Streams incidents require lag, PEL, retry, and DLQ evidence.
18. Replication lag should be correlated with network, write rate, sync,
    and replica capacity.
19. Failover analysis must include client reconnect and application
    stabilization.
20. Persistence and backup correlation should be measured rather than
    assumed.
21. Active-Active incidents require regional routing and geo-replication
    evidence.
22. Recent changes belong on every incident timeline.
23. Prefer low-risk, reversible mitigations.
24. Verify full application recovery before closing the incident.
25. A strong RCA separates trigger, root cause, contributing factors,
    detection gaps, mitigation, and prevention.

------------------------------------------------------------------------

# 127. References

Verify command availability, telemetry scope and version compatibility against the installed release.

- [Redis Software monitoring v2](https://redis.io/docs/latest/operate/rs/monitoring/metrics_stream_engine/)
- [Redis Software metrics and units](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v2/)
- [SCAN cursor and COUNT semantics](https://redis.io/docs/latest/commands/scan/)
- [MEMORY USAGE and sampling](https://redis.io/docs/latest/commands/memory-usage/)
- [Slow log execution timing](https://redis.io/docs/latest/commands/slowlog-get/)
- [INFO sections](https://redis.io/docs/latest/commands/info/)
- [XINFO GROUPS and lag](https://redis.io/docs/latest/commands/xinfo-groups/)
- [XPENDING and delivery evidence](https://redis.io/docs/latest/commands/xpending/)
- [Pipelining and batching](https://redis.io/docs/latest/develop/using-commands/pipelining/)
- [Memory limits and eviction policies](https://redis.io/docs/latest/develop/reference/eviction/)
- [UNLINK behavior](https://redis.io/docs/latest/commands/unlink/)
- [Redis latency diagnosis](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/latency/)
- [Google SRE Workbook incident response](https://sre.google/workbook/incident-response/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 41 — Redis Enterprise Capacity Planning, Scaling & Resource Engineering](41-redis-enterprise-capacity-planning-scaling-resource-engineering.md)

Chapter 41 will cover:

-   workload characterization
-   memory sizing
-   CPU sizing
-   network sizing
-   connection budgets
-   shard count
-   shard placement
-   dataset growth
-   headroom
-   replication overhead
-   persistence overhead
-   failover capacity
-   Active-Active capacity
-   vertical vs. horizontal scaling
-   scale triggers
-   forecasting
-   load testing
-   capacity failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
