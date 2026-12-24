# Chapter 54 — Redis Enterprise Benchmarking, Load Testing & Performance Qualification Engineering

[← Previous · 53](53-redis-enterprise-client-sdk-compatibility-application-integration-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 55 →](55-redis-enterprise-redisjson-data-modeling-document-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 10 — Migration, Data Services & Advanced Capabilities\
**Level:** Advanced → Production Performance Engineering\
**Audience:** SREs, DBREs, Platform Engineers, Redis Administrators,
Performance Engineers, Application Owners\
**Lab type:** Workload modeling, baseline benchmarking,
application-realistic load, warm-up, step load, saturation analysis,
payload testing, pipelining, connection scaling, skew/hot-key testing,
N-1 testing, failover under load, soak testing, failure injection,
troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

A Redis benchmark that produces a large operations-per-second number
does not prove that a production workload is safe.

Production qualification must answer:

```text
Can the system meet its latency and throughput objectives
under representative workload
with production-like data
at expected peak
with required failure headroom
for the required duration?
```

This chapter builds a repeatable methodology for qualifying Redis
Enterprise performance.

By the end, you should be able to:

-   define a representative workload model;
-   distinguish microbenchmarking from production qualification;
-   establish an idle and loaded baseline;
-   warm the system correctly;
-   run step-load tests;
-   identify the saturation knee;
-   analyze P50/P95/P99/P99.9 latency;
-   test value-size and command-mix effects;
-   test connection and pipeline behavior;
-   test hot keys and shard skew;
-   validate N-1 capacity;
-   test failover under load;
-   perform soak testing;
-   define stop conditions;
-   preserve performance evidence;
-   compare test runs;
-   create production performance acceptance gates.

------------------------------------------------------------------------

# 2. Core Production Principle

Identify the highest **tested** workload that meets the approved service level objectives (SLOs) under normal, degraded and recovery conditions. Recommend an operating range below the observed limit with explicit reserves for growth and bursts. If a safety stop prevents locating the saturation knee, report the last measured point and the unresolved limit.

All numbers in this chapter are synthetic examples. Run active tests only on isolated, authorized infrastructure with synthetic data, a hard duration and request cap, a recovery operator and an independent stop mechanism. Verify the cluster, database UID and endpoint before connecting. Check section 60 before any live run.

------------------------------------------------------------------------

# Part 1 --- Benchmark vs Qualification

## 3. Microbenchmark

A microbenchmark isolates a narrow operation.

Example:

```text
SET
GET
PING
```

It is useful for:

```text
basic latency
network comparison
configuration comparison
regression detection
```

It does not automatically represent the application.

## 4. Production Qualification

Production qualification includes:

```text
real command mix
realistic key distribution
representative value sizes
TTL behavior
connection count
pipeline behavior
read/write ratio
persistence
replication
failure conditions
application SLO
```

------------------------------------------------------------------------

# Part 2 --- Test Questions

## 5. Define Before Testing

Examples:

```text
Can Redis sustain 50k ops/sec at P99 < 10 ms?
What happens at 2× normal peak?
Where is the saturation knee?
Can the cluster survive one node/failure-domain loss?
What is failover impact at peak?
How many application connections are safe?
What value size causes network saturation?
Does pipelining improve throughput without unacceptable P99?
Can the system run at peak for four hours without degradation?
```

A test without a question often produces data without a decision.

Write the unit beside every target. One logical API request can issue several Redis commands and several transport attempts. A pipeline can send many commands in one batch. Record logical requests/s, Redis commands/s, attempts/s and bytes/s separately.

------------------------------------------------------------------------

# Part 3 --- Workload Model

## 6. Record

```text
normal ops/sec
peak ops/sec
burst ops/sec
read/write ratio
command mix
key count
working set
value-size distribution
TTL distribution
connection count
pipeline size
hot-key distribution
growth rate
```

------------------------------------------------------------------------

# Part 4 --- Command Mix

## 7. Example

```text
GET      60%
SET      20%
HGET     10%
HSET      5%
INCR      3%
other     2%
```

Do not benchmark only GET if production uses hashes, writes, Streams,
scripts, or transactions.

At 10,000 commands/s the example produces 6,000 GET, 2,000 SET, 1,000 HGET, 500 HSET, 300 INCR and 200 other commands per second. Define the remaining 2% explicitly before using the mix. Use separate key families for incompatible data types and verify the actual completed mix. Do not treat a successful GET of a missing key as a cache hit.

------------------------------------------------------------------------

# Part 5 --- Read/Write Ratio

## 8. Why It Matters

Writes can create additional work through:

```text
replication
persistence
AOF
snapshot copy-on-write
Active-Active replication
backup interaction
```

A 95% read workload and a 50% write workload can have very different
capacity profiles.

------------------------------------------------------------------------

# Part 6 --- Value-Size Distribution

## 9. Measure Percentiles

Record:

```text
P50 value size
P95
P99
maximum
```

Testing only tiny values can hide:

```text
network pressure
serialization cost
memory growth
replication traffic
```

------------------------------------------------------------------------

# Part 7 --- Key Distribution

## 10. Uniform vs Realistic

A uniform random-key benchmark can hide production skew.

Real workloads may have:

```text
hot tenants
hot users
hot sessions
popular objects
time-based concentration
```

Test both uniform and representative skew.

------------------------------------------------------------------------

# Part 8 --- TTL Distribution

## 11. Include Expiration

Record:

```text
persistent keys
short TTL
medium TTL
long TTL
```

Expiration can produce background work and synchronized expiration
behavior.

Preserve the production relationship between key creation time and expiry. Equal relative TTLs on keys written over an hour do not create a single synchronized expiry. For an expiry burst, use a controlled cohort with aligned deadlines. Keep the total key count and mean lifetime comparable in the jittered run.

------------------------------------------------------------------------

# Part 9 --- Working Set

## 12. Dataset vs Working Set

The total dataset may be 500 GB while only 50 GB is frequently accessed.

Performance tests should model the active working set rather than only
total storage.

------------------------------------------------------------------------

# Part 10 --- Test Environment

## 13. Document

```text
Redis Enterprise version
node count
node type
CPU
RAM
network
storage
shards
replicas
persistence
database memory
eviction policy
TLS
client location
client CPU
```

Without environment metadata, results are difficult to reproduce.

------------------------------------------------------------------------

# Part 11 --- Environment Similarity

## 14. Production-Like

Match production where practical:

```text
software version
topology
node size
network path
TLS
persistence
replication
data distribution
client behavior
```

If the environment differs, document the difference.

------------------------------------------------------------------------

# Part 12 --- Load Generator Capacity

## 15. Critical

The load generator can become the bottleneck.

Monitor:

```text
client CPU
client memory
network
connections
event-loop/thread saturation
serialization
```

Never conclude Redis saturated if the generator cannot produce more
load.

**Choose the arrival model.** A closed-loop worker sends its next request after the previous one completes. This is useful for studying fixed concurrency. When responses slow, workers submit fewer requests. The resulting sample can miss the waiting time of arrivals that would have occurred during the stall, a bias called coordinated omission.

For demand that arrives independently of response time, schedule an open-loop run at a fixed rate. Record scheduled time, actual dispatch, completion and outcome. Track late starts, dropped arrivals and in-flight work. Bound the dispatch queue. If the generator cannot maintain the schedule, investigate the generator and repeat before attributing a limit to Redis.

------------------------------------------------------------------------

# Part 13 --- Clock Synchronization

## 16. Time

Ensure systems have reliable time synchronization.

This matters for:

```text
timeline correlation
latency analysis
failover timing
incident evidence
```

Use a monotonic timer for elapsed time within one process. Record synchronized UTC timestamps for comparison with Redis, client and infrastructure events. Do not subtract monotonic timestamps from different hosts.

------------------------------------------------------------------------

# Part 14 --- Baseline

## 17. Idle Baseline

Before load, record:

```text
CPU
memory
network
connections
latency
replication
persistence
storage
```

## 18. Normal-Load Baseline

Then run representative normal traffic and record the same metrics.

------------------------------------------------------------------------

# Part 15 --- Warm-Up

## 19. Why

The first minutes may include:

```text
cold connections
cold application caches
JIT/runtime warm-up
empty Redis cache
initial allocations
DNS/TLS setup
```

Do not mix warm-up with steady-state measurement unless cold-start
behavior is the test objective.

------------------------------------------------------------------------

# Part 16 --- Warm-Up Procedure

## 20. Example

```text
5 min low load
10 min normal load
wait for metrics to stabilize
start measurement window
```

Use workload-appropriate durations.

Define stability before starting. For example, require three consecutive one-minute windows with the intended hit rate, stable connection count and no growing queue. If warm-up exceeds its approved duration, mark the run inconclusive and investigate. Preserve cold-start measurements separately.

------------------------------------------------------------------------

# Part 17 --- Step-Load Testing

## 21. Method

Increase load gradually.

Example:

```text
10k ops/sec
20k
30k
40k
50k
60k
...
```

Hold each step long enough to observe stable behavior.

For each step, hold the key distribution, payloads, command mix, client topology and persistence settings fixed. Allow a settling interval, measure a fixed cohort and observe the drain. Repeat the last passing and first failing steps at smaller increments only if the failure was a qualification miss within safety limits. Never continue past an abort threshold.

------------------------------------------------------------------------

# Part 18 --- Why Step Load

## 22. Benefit

Step testing shows how:

```text
latency
CPU
network
connections
errors
```

change as load increases.

It helps reveal the saturation knee.

------------------------------------------------------------------------

# Part 19 --- Saturation Knee

## 23. Definition

The saturation knee is the region where additional load begins producing
disproportionate latency or errors.

Conceptually:

```text
load increases modestly
but
P99 increases sharply
```

Production capacity should retain headroom below this point.

------------------------------------------------------------------------

# Part 20 --- Throughput

## 24. Measure

Use two complementary measurements.

- **Arrival cohort.** Count requests scheduled during the window. After a bounded drain, reconcile scheduled = dropped before dispatch + successful + failed + unresolved. Timeouts are failed logical requests even if a server-side effect remains uncertain. Track retries separately.
- **Completion throughput.** Count successful completions occurring inside the measurement interval and divide by its duration. Include each operation once. Keep drain completions outside this rate.

A cohort can begin in one interval and finish in another. Report the window boundaries and pending work before comparing the two rates. Count an incorrect response as a failed outcome even if Redis returned without an error.

------------------------------------------------------------------------

# Part 21 --- Latency Percentiles

## 25. Record

At minimum:

```text
P50
P95
P99
```

For latency-sensitive workloads consider:

```text
P99.9
```

Averages can hide severe tail latency.

Report the sample count, measurement boundary and percentile method. For an exact nearest-rank percentile on sorted observations, select rank ceil(p × n / 100), counting from one. At n = 1,000, p99.9 is the 999th observation, with just one larger rank. Repeat with larger samples and inspect variability before relying on an extreme percentile.

Merge compatible histogram buckets across generators for the same period before estimating a fleet percentile. Do not average worker percentiles. Report timeouts and dropped work beside successful-request latency. A fast successful subset can conceal failed requests.

------------------------------------------------------------------------

# Part 22 --- Error Rate

## 26. Track

Classify:

```text
connect errors
TLS/auth errors
timeouts
Redis errors
pool errors
application errors
```

Do not combine every failure into one generic error counter.

------------------------------------------------------------------------

# Part 23 --- CPU

## 27. Observe Per Node / Shard

Cluster-average CPU can hide a hot shard.

Monitor:

```text
average
maximum
per-node
per-shard where available
```

------------------------------------------------------------------------

# Part 24 --- Memory

## 28. Observe

Track:

```text
used memory
headroom
fragmentation
evictions
growth
```

Load tests should not accidentally convert into uncontrolled memory-fill
tests unless intended.

------------------------------------------------------------------------

# Part 25 --- Network

## 29. Observe

Track:

```text
bytes/sec
packets/sec
errors/drops
client network
server network
```

Large values can make network the first bottleneck.

At 20,000 replies/s with 10 KiB each, payload alone is 204,800,000 bytes/s, about 1.64 Gb/s in decimal network units. Add protocol and TLS overhead, and examine the sending and receiving interfaces separately. Monitor replication and backup traffic on their actual paths.

------------------------------------------------------------------------

# Part 26 --- Connections

## 30. Observe

Record:

```text
active connections
connection creation rate
reconnects
pool wait
```

A benchmark that creates a connection per command tests connection setup
more than Redis command throughput.

------------------------------------------------------------------------

# Part 27 --- redis-benchmark Awareness

## 31. Purpose

`redis-benchmark` can be useful for controlled Redis microbenchmarks.

Use it to explore:

```text
simple commands
concurrency
payload sizes
pipeline behavior
```

Do not treat default output as production capacity certification.

The built-in test selector `-t get,set` runs separate command tests. It does not interleave requests in an application-specific ratio. The client count `-c` and pipeline depth `-P` control concurrency and batching. The request count `-n` is not a rate limit. Randomizing keys with `-r` changes the keyspace and may create misses if the read keys were not preloaded.

------------------------------------------------------------------------

# Part 28 --- Basic Lab

## 32. Disposable Environment

Check the installed tool locally before selecting authentication or TLS flags.

```bash
redis-benchmark --help
```

For a disposable benchmark database, verify that the installed build and launch method can enforce the required TLS identity, trust and authentication policy. Keep credentials out of arguments, logs and shell history. If those controls are unavailable, use a verified SDK harness instead. Built-in tests can write their own key names outside your application prefix. Keep the database separate and record its disposal plan.

**Bounded SDK exercise.** Save as `probe54.py` alongside the [Chapter 11 TLS helper](./11-ttl-expiration-cache-freshness-engineering.md). Follow that chapter’s approved redis-py setup and export REDIS_HOST, REDIS_PORT, REDIS_CA and REDIS_USER for an isolated, primary-routed endpoint. Permit PING and restrict SET and GET to `tutorial:chapter54:*`. Confirm the connection interactively. This small sequential check measures verified warm GET operations from one client. It cannot measure independent arrivals or certify capacity.

```python
from math import ceil
from secrets import token_hex
from time import perf_counter


def probe(client, clock=perf_counter):
    key = "tutorial:chapter54:" + token_hex(16)
    value = b"x" * 1024
    if client.set(key, value, nx=True, ex=120) is not True:
        raise RuntimeError("fixture creation unconfirmed")
    deadline = clock() + 15
    samples = []
    for i in range(210):
        start = clock()
        if start >= deadline:
            raise TimeoutError("dispatch budget exhausted")
        result = client.get(key)
        end = clock()
        if end > deadline or end < start:
            raise TimeoutError("invalid measurement window")
        if result != value:
            raise RuntimeError("missing or incorrect reply")
        if i >= 10:
            samples.append((end - start) * 1000)
    samples.sort()
    return {p: samples[ceil(p * len(samples) / 100) - 1]
            for p in (50, 95, 99)}


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE CH54 GET LAB")
    try:
        print("GET milliseconds", probe(client))
    finally:
        client.close()
```

Run `python3 probe54.py` only after checking scope. The probe issues one expiring write and at most 210 GETs. It excludes ten warm-up reads and rejects incomplete runs. The 15-second check stops new dispatch and rejects late replies. It cannot interrupt a blocked call. Keep socket timeouts and an external test deadline. Let the marker expire even if a run fails.

------------------------------------------------------------------------

# Part 29 --- Payload Test

## 33. Example Concept

Run the same workload with:

```text
100 B
1 KB
10 KB
100 KB
```

Compare:

```text
throughput
P99
network
CPU
memory
```

------------------------------------------------------------------------

# Part 30 --- Concurrency Test

## 34. Example

Compare:

```text
10 clients
50
100
500
```

Stop when predefined safety limits are reached.

------------------------------------------------------------------------

# Part 31 --- Pipeline Test

## 35. Compare

```text
pipeline 1
pipeline 5
pipeline 10
pipeline 50
pipeline 100
```

Measure throughput and tail latency.

Large pipelines can improve throughput while worsening burstiness or
per-request latency.

For a fair comparison declare whether you hold connections, outstanding operations or arrival rate constant. Fifty connections with depth 20 can have up to 1,000 commands outstanding in a simple one-batch-per-connection model. Measure from enqueue to each result, including the delay while the batch fills. Dividing batch p99 by depth cannot reconstruct command p99.

------------------------------------------------------------------------

# Part 32 --- Application-Realistic Generator

## 36. Better Qualification

Build or use a load generator that reproduces:

```text
actual command mix
actual key pattern
actual value sizes
actual TTL
actual connections
actual pipeline
actual serialization
```

This should be the primary qualification workload.

Use the [Chapter 53 client settings](./53-redis-enterprise-client-sdk-compatibility-application-integration-engineering.md) for TLS, pooling and retry policy. Replay synthetic operations with a recorded random seed. Track the latency of logical requests including all attempts. Verify response values, TTL semantics and write outcomes against a known fixture or an independent operation ledger.

------------------------------------------------------------------------

# Part 33 --- Synthetic Namespace

## 37. Safety

Use:

```text
tutorial:chapter54:<test>:<id>
```

Never mix performance-test keys with production business keys.

------------------------------------------------------------------------

# Part 34 --- Preload

## 38. Prepare Dataset

Before read-heavy testing, preload enough synthetic data to represent
the expected working set.

Record:

```text
key count
memory
value distribution
TTL
```

------------------------------------------------------------------------

# Part 35 --- Cache Hit Ratio

## 39. For Cache Workloads

Measure:

```text
hits
misses
source requests
```

A benchmark that produces 100% hits may not model production miss
behavior.

For 10,000 cache lookups/s, a 98% hit rate yields 200 misses/s. At 90% it yields 1,000 misses/s. If each miss generates one source read, that is five times the demand. Compare measured source requests with misses to evaluate request coalescing and retries.

------------------------------------------------------------------------

# Part 36 --- Source Protection

## 40. Cache Miss Testing

If testing cache misses, protect the backing source with:

```text
concurrency limit
rate limit
synthetic source
```

Do not overload a real production database for a Redis benchmark.

------------------------------------------------------------------------

# Part 37 --- Hot-Key Test

## 41. Method

Compare:

```text
uniform keys
10% traffic to one key family
50% traffic to one hot key
```

Observe per-shard CPU and P99.

------------------------------------------------------------------------

# Part 38 --- Tenant Skew

## 42. Multi-Tenant

Simulate:

```text
many normal tenants
one large tenant
```

Validate noisy-neighbor behavior.

------------------------------------------------------------------------

# Part 39 --- Large-Key Test

## 43. Controlled

Test representative large values or collections.

Observe:

```text
latency
network
CPU
memory
client serialization
```

Do not create unbounded objects.

------------------------------------------------------------------------

# Part 40 --- TTL Storm Test

## 44. Compare

Scenario A:

```text
many keys same TTL
```

Scenario B:

```text
TTL + jitter
```

Observe expiration behavior and source/cache impact.

------------------------------------------------------------------------

# Part 41 --- Write-Heavy Test

## 45. Include Persistence

Run representative writes while monitoring:

```text
replication
AOF
snapshot/rewrite
storage
network
```

------------------------------------------------------------------------

# Part 42 --- Persistence Interaction

## 46. Test During Background Work

Where safe, test representative load while persistence activity occurs.

Measure impact on P99 and throughput.

------------------------------------------------------------------------

# Part 43 --- Backup Interaction

## 47. Qualification

If production backups overlap traffic, test or otherwise qualify that
combination.

------------------------------------------------------------------------

# Part 44 --- Connection Scale Test

## 48. Model Fleet

Use the Chapter 53 connection budget.

Test representative:

```text
pods
workers
pool size
```

Measure connection creation and steady-state behavior.

------------------------------------------------------------------------

# Part 45 --- Startup Storm Test

## 49. Simulate

Start a small approved client cohort and increase only within the connection budget. Compare synchronized and staggered startup.

Measure:

```text
connections/sec
TLS/auth cost
P99
errors
```

------------------------------------------------------------------------

# Part 46 --- Reconnect Storm Test

## 50. Simulate

Force approved lab reconnect behavior.

Validate:

```text
backoff
jitter
connection recovery
Redis stability
```

------------------------------------------------------------------------

# Part 47 --- N-1 Capacity

## 51. Requirement

A highly available service should be evaluated when one required
capacity component is unavailable.

Conceptually:

```text
peak workload
+
one node/failure domain unavailable
```

must remain within the approved SLO if that is the service requirement.

------------------------------------------------------------------------

# Part 48 --- N-1 Test

## 52. Nonproduction / Approved Exercise

Identify the exact failure unit, expected quorum, surviving shard placement and spare capacity. Use an isolated exercise with a tested recovery path. Capture a healthy peak baseline. Through the supported maintenance procedure, simulate the approved loss. Distinguish a planned drain from abrupt node failure and a node loss from a zone outage.

Record customer errors, p99, reconnects, available CPU, memory, network and storage on each surviving node. Stop on lost visibility, unexpected replication degradation beyond the planned loss, threatened data integrity or a predeclared impact limit. Restore redundancy and validate placement before another exercise.

------------------------------------------------------------------------

# Part 49 --- Failover Under Load

## 53. Critical

Do not test failover only at idle.

Run representative load during failover and measure:

```text
error burst
latency spike
reconnects
retry amplification
recovery time
```

------------------------------------------------------------------------

# Part 50 --- Recovery Capacity

## 54. After Failure

The system may need capacity for:

```text
replication catch-up
rebalancing
reconnect
backlog processing
```

Performance qualification continues after service becomes reachable.

Record the first impairment, sustained application recovery and restoration of full redundancy separately. For example, service recovering at 90 seconds and replicas returning at 14 minutes are two distinct outcomes. Compare both with their approved limits.

------------------------------------------------------------------------

# Part 51 --- Soak Testing

## 55. Purpose

Short tests can miss:

```text
memory growth
connection leaks
fragmentation
backlog growth
periodic jobs
persistence interaction
thermal/resource drift
```

Run a representative workload for an appropriate duration.

------------------------------------------------------------------------

# Part 52 --- Soak Metrics

## 56. Trend

Track over time:

```text
P99
CPU
memory
fragmentation
connections
errors
network
replication
persistence
backlog
```

Look for drift, not just threshold breaches.

------------------------------------------------------------------------

# Part 53 --- Burst Test

## 57. Model Real Spikes

Example:

```text
normal = 20k ops/sec
burst = 60k for 30 sec
```

Measure recovery after the burst.

------------------------------------------------------------------------

# Part 54 --- Queueing

## 58. Warning

Near saturation, queues can grow rapidly.

Symptoms:

```text
P99 rises
pool wait rises
timeouts rise
throughput stops increasing
```

This is a strong signal that useful capacity is exhausted.

------------------------------------------------------------------------

# Part 55 --- Little's Law Awareness

## 59. Concept

Little’s law relates time averages in a stable system. Mean work in the system equals average completion rate multiplied by mean time in the system, using the same population and boundaries.

At 20,000 requests/s and a mean end-to-end time of 4 ms, the average in flight is 20,000 × 0.004 = 80 requests. At the same rate and 12 ms mean it becomes 240. Neither value is a connection-pool recommendation. Pipelining, multiplexing and application queueing affect the mapping. Do not substitute p99 for the mean or infer steady state during a growing backlog.

------------------------------------------------------------------------

# Part 56 --- Stop Conditions

## 60. Define Before Test

Examples:

```text
P99 > approved limit
error rate > approved limit
CPU reaches unsafe sustained level
memory headroom below minimum
evictions unexpectedly begin
replication becomes unhealthy
source dependency becomes unsafe
storage/network limit reached
```

Do not improvise safety limits during the test.

Separate the step acceptance criterion from an emergency stop. For example, a completed step may fail a 10 ms p99 objective. A severe sustained latency spike, unexpected production traffic, data mismatch or a lost monitoring feed can require immediate abort. Define the exact windows, thresholds, decision owner and recovery procedure before launch. Never wait for the end of a step when a safety condition fires.

------------------------------------------------------------------------

# Part 57 --- Abort Procedure

## 61. Required

The test operator must know how to:

```text
stop generators
reduce load
remove synthetic traffic
restore topology
validate recovery
```

------------------------------------------------------------------------

# Part 58 --- Test Isolation

## 62. Production

Avoid unapproved destructive performance tests in production.

Prefer:

```text
dedicated performance environment
staging
isolated database
approved production read-only observation
```

------------------------------------------------------------------------

# Part 59 --- Change One Variable

## 63. Comparison

When testing an optimization, change one major variable at a time where
practical.

Otherwise attribution becomes difficult.

------------------------------------------------------------------------

# Part 60 --- Repeatability

## 64. Run Multiple Times

A single run can be noisy.

Repeat important tests and compare distributions.

------------------------------------------------------------------------

# Part 61 --- Evidence Metadata

## 65. Every Run

Record:

```text
test ID
date/time
commit/config version
Redis version
topology
client version
dataset
workload
duration
operator
```

------------------------------------------------------------------------

# Part 62 --- Result Table

## 66. Example

**Offline step-load exercise.** Each row is a separate synthetic 60-second cohort. Assume one command per request, no retries, no outstanding work at either boundary and complete telemetry. The example requires zero dropped or unresolved requests, at most 0.1% failures among dispatched requests and successful p99 at most 10 ms. Incomplete evidence cannot qualify a step.

| Scheduled/s | Scheduled | Dropped | Successful | Failed | Successful p99 | Max shard CPU | Result |
|---:|---:|---:|---:|---:|---:|---:|---|
| 10,000 | 600,000 | 0 | 600,000 | 0 | 2 ms | 30% | PASS |
| 20,000 | 1,200,000 | 0 | 1,199,400 | 600 | 4 ms | 55% | PASS |
| 30,000 | 1,800,000 | 0 | 1,798,200 | 1,800 | 9 ms | 78% | PASS |
| 40,000 | 2,400,000 | 0 | 2,388,000 | 12,000 | 24 ms | 96% | FAIL |
| 40,000 repeat | 2,400,000 | 600,000 | 1,800,000 | 0 | 8 ms | 75% | INCONCLUSIVE |

At 30,000 scheduled/s, the failure fraction is exactly 0.1% and successful throughput is 29,970/s. At 40,000 scheduled/s it is 39,800 successful/s with 0.5% failures. Tail latency and failures rise sharply. Investigate the region between these two steps. The repeat dropped a quarter of its schedule and only delivered 30,000/s. Its 8 ms p99 cannot establish performance at 40,000/s.

Save as `score54.py` and run with Python 3. This evaluates a single completed step. Apply separate safety stops and all section 92 gates before a production decision.

```python
from math import isfinite


def score(scheduled, dropped, success, failed, p99_ms, *, pending=0):
    counts = (scheduled, dropped, success, failed, pending)
    if any(type(n) is not int or n < 0 for n in counts):
        raise ValueError("invalid counts")
    if scheduled != dropped + success + failed + pending:
        raise ValueError("cohort does not reconcile")
    dispatched = scheduled - dropped
    if not dispatched:
        return "INCONCLUSIVE"
    if failed * 1000 > dispatched:
        return "FAIL"
    if type(p99_ms) not in (float, int) or p99_ms < 0:
        return "INCONCLUSIVE"
    if type(p99_ms) is float and not isfinite(p99_ms):
        return "INCONCLUSIVE"
    if success and p99_ms > 10:
        return "FAIL"
    if dropped or pending or not success:
        return "INCONCLUSIVE"
    return "PASS"


if __name__ == "__main__":
    rows = [(600000, 0, 600000, 0, 2),
            (1200000, 0, 1199400, 600, 4),
            (1800000, 0, 1798200, 1800, 9),
            (2400000, 0, 2388000, 12000, 24),
            (2400000, 600000, 1800000, 0, 8)]
    for row in rows:
        print(score(*row))
```

A known breach still fails even if another signal is incomplete. Otherwise missing data, pending outcomes and dropped arrivals require a repeat. A PASS concerns only the three stated criteria.

------------------------------------------------------------------------

# Part 63 --- Capacity Curve

## 67. Plot

Useful plots include:

```text
load vs P99
load vs successful throughput
load vs max CPU
load vs errors
load vs network
```

The shape often communicates capacity better than a single number.

------------------------------------------------------------------------

# Part 64 --- Regression Comparison

## 68. Compare Versions

Use the same workload to compare:

```text
before vs after client upgrade
before vs after Redis upgrade
before vs after node change
before vs after configuration change
```

------------------------------------------------------------------------

# Part 65 --- Statistical Caution

## 69. Avoid False Precision

Performance varies.

Do not claim:

```text
exact production capacity = 53,417 ops/sec
```

when the environment and workload vary.

Use an operating envelope with safety headroom.

------------------------------------------------------------------------

# Part 66 --- Headroom

## 70. Production Capacity

If saturation occurs near:

```text
100k ops/sec
```

that does not mean 100k should be the production target.

Reserve capacity for:

```text
bursts
failures
recovery
maintenance
growth
```

------------------------------------------------------------------------

# Part 67 --- Failure Scenario 1

## 71. Generator Saturation

If the requested rate rises while actual dispatch plateaus, examine dropped arrivals, late starts, client CPU, connection acquisition and generator network limits. Check for a closed-loop generator waiting for slow replies. Repeat with additional generator capacity at the same aggregate target. If throughput changes, retain both records and investigate the bottleneck before claiming Redis saturation.

------------------------------------------------------------------------

# Part 68 --- Failure Scenario 2

## 72. Hot Shard

Concentrate keys safely.

Expected:

```text
one shard/node saturates before cluster average
```

------------------------------------------------------------------------

# Part 69 --- Failure Scenario 3

## 73. Network Saturation

Increase payload size.

Observe network throughput and latency.

------------------------------------------------------------------------

# Part 70 --- Failure Scenario 4

## 74. Pool Saturation

Limit client pool while increasing concurrency.

Observe acquisition errors for a nonblocking pool or wait time and timeouts for a blocking pool. Record application p99 and rejected requests.

------------------------------------------------------------------------

# Part 71 --- Failure Scenario 5

## 75. TTL Storm

Create synchronized synthetic expirations.

Compare with jitter.

------------------------------------------------------------------------

# Part 72 --- Failure Scenario 6

## 76. Write/Persistence Pressure

Increase writes during approved persistence activity.

Observe P99 and storage behavior.

------------------------------------------------------------------------

# Part 73 --- Failure Scenario 7

## 77. N-1

Follow the section 52 safety procedure for a simulated capacity loss.

Measure degraded-state headroom.

------------------------------------------------------------------------

# Part 74 --- Failure Scenario 8

## 78. Failover

Trigger approved failover under load.

Measure client and Redis recovery.

------------------------------------------------------------------------

# Part 75 --- Failure Scenario 9

## 79. Reconnect Storm

Reconnect many clients together.

Validate backoff/jitter.

------------------------------------------------------------------------

# Part 76 --- Failure Scenario 10

## 80. Long Soak

Run sustained load and detect memory/connection/backlog drift.

------------------------------------------------------------------------

# Part 77 --- Troubleshooting Matrix

## 81. Common Results

| Symptom | Investigate |
|---|---|
| Flat throughput with low CPU | Generator schedule, pool, network limits and command mix |
| Sharp p99 increase | Queue growth, hot shard, network and client saturation |
| Normal cluster average | Individual nodes, shard distribution and proxy load |
| Errors at high concurrency | Connections, pool limits and deadlines |
| Slower writes | Persistence, replication and storage contention |
| Slow large values | Network bandwidth, serialization and memory pressure |
| Prolonged failover impact | Reconnects, retry storms, endpoint discovery and DNS |
| Soak degradation | Leaks, fragmentation, backlog and periodic work |
| Fast benchmark but slow application | Workload mismatch, cache misses and omitted latency |
| N−1 failure | Surviving capacity, placement and recovery work |

------------------------------------------------------------------------

# Part 78 --- Runbook 1: Performance Baseline

## 82. Procedure

```text
1. Record environment.
2. Record workload.
3. Warm system.
4. Run normal load.
5. Record P50/P95/P99.
6. Record CPU/memory/network.
7. Record connections/errors.
8. Store evidence.
```

------------------------------------------------------------------------

# Part 79 --- Runbook 2: Step Load

## 83. Procedure

```text
1. Define steps.
2. Define hold duration.
3. Define stop conditions.
4. Warm system.
5. Run each step.
6. Record metrics.
7. Identify saturation knee.
8. Define safe envelope.
```

------------------------------------------------------------------------

# Part 80 --- Runbook 3: Hot-Key Test

## 84. Procedure

```text
1. Establish uniform baseline.
2. Introduce controlled skew.
3. Observe per-shard CPU.
4. Observe P99.
5. Increase skew carefully.
6. Stop at safety gate.
7. Compare results.
8. Document mitigation.
```

------------------------------------------------------------------------

# Part 81 --- Runbook 4: N-1 Test

## 85. Procedure

```text
1. Confirm approvals.
2. Run representative peak.
3. Record baseline.
4. Apply the approved isolated simulation under section 52.
5. Measure degraded state.
6. Measure recovery.
7. Restore topology.
8. Validate healthy state.
```

------------------------------------------------------------------------

# Part 82 --- Runbook 5: Failover Under Load

## 86. Procedure

```text
1. Run representative workload.
2. Record baseline.
3. Trigger approved failover.
4. Measure errors/P99.
5. Measure reconnect/retries.
6. Measure recovery time.
7. Validate redundancy.
8. Store evidence.
```

------------------------------------------------------------------------

# Part 83 --- Runbook 6: Soak Test

## 87. Procedure

```text
1. Define duration.
2. Warm system.
3. Run steady workload.
4. Trend latency.
5. Trend memory/connections.
6. Inspect persistence/backlog.
7. Inspect drift.
8. Close with health validation.
```

------------------------------------------------------------------------

# Part 84 --- Runbook 7: Performance Regression

## 88. Procedure

```text
1. Reproduce baseline workload.
2. Compare versions/config.
3. Confirm environment equality.
4. Identify changed metric.
5. Isolate one variable.
6. Repeat test.
7. Determine regression.
8. Accept, remediate, or rollback.
```

------------------------------------------------------------------------

# Part 85 --- Runbook 8: Test Abort

## 89. Procedure

```text
1. Stop load generators.
2. Stop synthetic writers.
3. Confirm traffic falling.
4. Restore topology if changed.
5. Validate Redis health.
6. Validate dependencies.
7. Preserve evidence.
8. Document trigger.
```

------------------------------------------------------------------------

# Part 86 --- Performance Test Plan Template

## 90. Record

```text
Test ID:
Owner:
Question:
Environment:
Redis version:
Topology:
Dataset:
Working set:
Command mix:
Read/write:
Value sizes:
TTL:
Connections:
Pipeline:
Normal load:
Peak load:
Burst:
Arrival model and seed:
Generator version and capacity:
Warm-up / settling / measurement / drain:
Duration:
Stop conditions:
Failure test:
Expected result:
```

------------------------------------------------------------------------

# Part 87 --- Result Template

## 91. Record

```text
Test ID:
UTC window and measurement unit:
Scheduled / dispatched / dropped / pending:
Logical requests / attempts / retries:
Successful completions per second:
Sample count and latency boundary:
P50:
P95:
P99:
P99.9:
Errors:
Max node CPU:
Max shard CPU:
Memory:
Network:
Connections:
Evictions:
Replication:
Persistence:
Generator CPU:
Deadline misses and incorrect results:
Safety stops and recovery evidence:
PASS / FAIL / INCONCLUSIVE / PENDING:
Notes:
```

------------------------------------------------------------------------

# Part 88 --- Capacity Qualification

## 92. Gate

A workload should not be approved only because it reaches the requested
throughput.

Require:

```text
latency PASS
errors PASS
capacity PASS
failure headroom PASS
recovery PASS
soak PASS
```

Record each required scenario separately. Use PENDING for unexecuted work and INCONCLUSIVE for a run without trustworthy evidence. No required FAIL, PENDING or INCONCLUSIVE result can support approval. For example, a steady-state pass at 30,000 requests/s cannot qualify a 25,000 requests/s peak if the highest tested degraded-state pass is 20,000 requests/s. Repeat after remediation and record remaining safety margin.

------------------------------------------------------------------------

# Part 89 --- Production Acceptance

## 93. Workload

-   [ ] normal/peak/burst defined;
-   [ ] command mix defined;
-   [ ] read/write ratio defined;
-   [ ] key/value distribution defined;
-   [ ] TTL defined;
-   [ ] connections defined;
-   [ ] pipeline behavior defined.

## 94. Environment

-   [ ] Redis version recorded;
-   [ ] topology recorded;
-   [ ] node resources recorded;
-   [ ] persistence/replication recorded;
-   [ ] network/storage recorded;
-   [ ] generator capacity validated.

## 95. Tests

-   [ ] idle baseline;
-   [ ] normal baseline;
-   [ ] warm-up;
-   [ ] step load;
-   [ ] saturation knee;
-   [ ] payload sizes;
-   [ ] concurrency;
-   [ ] pipeline;
-   [ ] hot key/skew;
-   [ ] TTL storm;
-   [ ] write/persistence;
-   [ ] connection scale;
-   [ ] startup/reconnect storm;
-   [ ] N-1;
-   [ ] failover under load;
-   [ ] soak;
-   [ ] burst.

## 96. Evidence

-   [ ] P50/P95/P99 recorded;
-   [ ] successful throughput recorded;
-   [ ] errors classified;
-   [ ] max node/shard CPU recorded;
-   [ ] memory/network/connections recorded;
-   [ ] capacity curves stored;
-   [ ] test metadata stored;
-   [ ] stop conditions honored.

------------------------------------------------------------------------

# 97. Knowledge Validation

1.  Why is maximum ops/sec not production capacity?
2.  What is the difference between a microbenchmark and qualification?
3.  Why define a test question first?
4.  Why model command mix?
5.  Why does read/write ratio matter?
6.  Why measure value-size distribution?
7.  Why test key skew?
8.  What is a working set?
9.  Why monitor the load generator?
10. Why warm the system?
11. What is step-load testing?
12. What is the saturation knee?
13. Why use P99 instead of only average?
14. Why record successful rather than attempted throughput?
15. Why inspect per-shard CPU?
16. Why can large values become network-bound?
17. What is `redis-benchmark` useful for?
18. Why is it insufficient by itself?
19. Why preload representative data?
20. Why test cache misses carefully?
21. Why test synchronized TTLs?
22. Why test persistence interaction?
23. Why test connection scale?
24. What is N-1 capacity?
25. Why test failover under load?
26. What can soak tests reveal?
27. Why define stop conditions before testing?
28. Why repeat important tests?
29. Why reserve production headroom below saturation?
30. What evidence is required to approve production capacity?

------------------------------------------------------------------------

# 98. Hands-On Acceptance Checklist

-   [ ] Documented performance questions.
-   [ ] Built workload model.
-   [ ] Recorded test environment.
-   [ ] Validated generator capacity.
-   [ ] Captured idle baseline.
-   [ ] Captured normal-load baseline.
-   [ ] Completed warm-up.
-   [ ] Completed step-load test.
-   [ ] Identified the knee or documented the safety-limited range.
-   [ ] Recorded P50/P95/P99.
-   [ ] Tested payload sizes.
-   [ ] Tested concurrency.
-   [ ] Tested pipeline sizes.
-   [ ] Built application-realistic workload.
-   [ ] Preloaded representative dataset.
-   [ ] Tested hit/miss behavior.
-   [ ] Tested hot-key skew.
-   [ ] Tested tenant skew.
-   [ ] Tested large values.
-   [ ] Tested TTL storm/jitter.
-   [ ] Tested write/persistence interaction.
-   [ ] Tested connection scale.
-   [ ] Tested startup/reconnect storms.
-   [ ] Completed N-1 test.
-   [ ] Completed failover-under-load test.
-   [ ] Completed soak test.
-   [ ] Completed burst test.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Stored test evidence.
-   [ ] Completed production acceptance.

------------------------------------------------------------------------

# 99. Cleanup

Stop all generators and confirm the offered traffic has fallen. Restore the approved topology, routing, synthetic dependencies and monitoring. Confirm application and replica health, backlog recovery and absence of unexpected writes.

The section 32 probe uses a random marker that expires automatically. The offline exercise creates no Redis data. For larger tests, use the run manifest and verify the target UID and ownership before removing disposable fixtures. A prefix scan cannot establish ownership. Retire dedicated databases under [Chapter 47](./47-redis-enterprise-database-lifecycle-provisioning-configuration-engineering.md) after preserving approved evidence.

------------------------------------------------------------------------

# 100. Key Takeaways

1.  Production qualification is not a contest for the largest ops/sec
    number.
2.  Test the real workload model, not only simple GET/SET.
3.  Value sizes, TTLs, key distribution, and command mix matter.
4.  The load generator must be proven capable.
5.  Warm-up and measurement windows should be separated.
6.  Step load reveals how latency changes with demand.
7.  The saturation knee is more useful than a single maximum-throughput
    number.
8.  Tail latency is critical.
9.  Successful throughput matters more than attempted throughput.
10. Per-shard metrics can reveal bottlenecks hidden by cluster averages.
11. `redis-benchmark` is useful but not sufficient for production
    certification.
12. Application-realistic load should be the primary qualification
    workload.
13. Hot-key and tenant-skew tests are essential.
14. TTL storms should be tested where expiration is significant.
15. Persistence and backup can change write performance.
16. Connection scale and reconnect behavior are part of capacity.
17. N-1 capacity must be tested for HA services.
18. Failover should be tested under representative load.
19. Recovery capacity matters after availability returns.
20. Soak tests expose time-dependent failures.
21. Burst tests should include recovery behavior.
22. Stop conditions must be defined before testing.
23. Repeatability and evidence are required for useful comparisons.
24. Production capacity should include failure, recovery, maintenance,
    burst, and growth headroom.
25. Performance acceptance requires latency, errors, capacity, failure,
    recovery, and soak results together.

------------------------------------------------------------------------

# 101. References

Validate tools, metrics, command behavior, and architecture against the
exact Redis Enterprise version and current official Redis documentation.

- [Redis benchmark guide](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/benchmarks/)
- [redis-benchmark source (development branch, check the installed release)](https://github.com/redis/redis/blob/unstable/src/redis-benchmark.c)
- [Redis pipelining](https://redis.io/docs/latest/develop/using-commands/pipelining/)
- [Grafana k6 open and closed workload models](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/open-vs-closed/)
- [Grafana k6 dropped iterations](https://grafana.com/docs/k6/latest/using-k6/scenarios/concepts/dropped-iterations/)
- [Prometheus histograms and summaries](https://prometheus.io/docs/practices/histograms/)
- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
- [Database replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [Persistence options](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
- [Hardware requirements](https://redis.io/docs/latest/operate/rs/installing-upgrading/install/plan-deployment/hardware-requirements/)
- [redis-py production guidance](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [Google SRE Workbook — Implementing SLOs](https://sre.google/workbook/implementing-slos/)

# Next Chapter

[Chapter 55 — Redis Enterprise RedisJSON Data Modeling & Document Engineering](./55-redis-enterprise-redisjson-data-modeling-document-engineering.md)
