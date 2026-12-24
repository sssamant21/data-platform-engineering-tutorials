# Chapter 70 — Redis Enterprise Command Complexity, SLOWLOG & Latency Forensics

[← Previous · 69](69-redis-enterprise-advanced-memory-forensics-fragmentation-allocator-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 71 →](71-redis-enterprise-proxy-endpoint-network-path-troubleshooting-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 12 — Advanced Operations, FinOps & Resilience\
**Level:** Advanced → Command-Level Performance & Incident Forensics\
**Audience:** SREs, DBREs, Redis Administrators, Platform Engineers,
Application Engineers, Performance Engineers\
**Lab type:** Command complexity, SLOWLOG, commandstats, latency
separation, CPU/event-loop pressure, big-key correlation, blocking
operations, Lua/functions, network/client diagnosis, controlled
reproduction, troubleshooting, runbooks, and production acceptance

---

# 1. Objective

Redis is fast when operations are bounded and the workload matches the
data model.

A latency incident often starts with:

``` text
Redis is slow
```

That statement is too broad.

Observed application latency can include:

``` text
client pool wait
DNS
TCP/TLS
network
proxy
Redis queue/execution
serialization
application processing
```

Inside Redis, command cost depends on:

``` text
command complexity
key size/cardinality
result size
CPU
concurrency
scripts/functions
background activity
```

By the end of this chapter, you should be able to:

-   separate client, network, proxy, and server latency.
-   understand command complexity.
-   use `SLOWLOG` safely.
-   interpret `INFO commandstats`.
-   use latency evidence appropriate to the deployed version.
-   correlate slow commands with big keys.
-   identify large-result and blocking patterns.
-   analyze Lua/server-side logic.
-   investigate CPU/event-loop pressure.
-   detect command mix regressions.
-   reproduce latency safely.
-   build production command guardrails.
-   execute incident runbooks and acceptance gates.

---

# 2. Core Production Principle

Do not start by increasing timeouts.

First determine:

``` text
where the time is spent
```

Then fix the responsible layer.

---

# Part 1 — End-to-End Latency

## 3. Path

Trace one request and distinguish reused connections from new connections. DNS and TLS are normally setup costs. Instrument acquisition, send, first byte, final byte and decode with a monotonic clock. Include retry backoff in the request budget. Avoid adding overlapping spans.

``` text
application
  |
client pool
  |
DNS/TCP/TLS
  |
network
  |
Redis Enterprise endpoint/proxy
  |
Redis shard
  |
command execution
  |
response path
```

---

# Part 2 — Application Latency

## 4. Measure

Application telemetry should include:

``` text
request latency
Redis call latency
pool wait
timeouts
retries
errors
```

---

# Part 3 — Client Pool Wait

## 5. Hidden Latency

A request can spend 200 ms waiting for a connection and 1 ms executing
in Redis.

Without pool metrics:

``` text
Redis call = 201 ms
```

may be misdiagnosed as server slowness.

---

# Part 4 — DNS

## 6. Diagnose

Intermittent connection setup latency may originate from:

``` text
DNS lookup
resolver failure
cache expiry
```

Separate connection establishment from command execution.

---

# Part 5 — TCP / TLS

## 7. Handshake

New connections require network setup and, when enabled, TLS
negotiation.

Connection reuse is important.

---

# Part 6 — Network RTT

## 8. Baseline

For one request on an established connection, 12 ms of pool wait,
36 ms of combined transit and queueing, 1 ms of execution and 1 ms of
decoding add up to 50 ms. These are non-overlapping example measurements.
Compare with a baseline from the same client network. A Redis PING
includes endpoint processing and scheduling, so it is an application
round trip rather than a pure network measurement.

---

# Part 7 — Redis Enterprise Proxy / Endpoint

## 9. Layer

For a fan-out operation, inspect routing and the slowest participating shard. Parallel shard durations can overlap. Summing them will usually overstate elapsed client time.

Redis Enterprise can introduce routing/proxy components depending on
architecture.

Include endpoint/proxy health in the path analysis.

---

# Part 8 — Server Execution

## 10. Evidence

Use server-side metrics such as:

``` text
SLOWLOG
commandstats
CPU
latency metrics/events
database throughput
```

according to supported version/tooling.

---

# Part 9 — Command Complexity

## 11. Big-O

Redis documentation describes command complexity using notation such as:

``` text
O(1)
O(N)
O(log N)
O(N + M)
```

Complexity describes scaling behavior, not guaranteed wall-clock
latency.

---

# Part 10 — O(1) Does Not Mean Free

## 12. Important

An operation described as O(1) can still be expensive when:

``` text
value is huge
network payload is huge
serialization is expensive
CPU is saturated
```

---

# Part 11 — O(N)

## 13. Risk

For commands whose work grows with collection/keyspace size:

``` text
N = 10
```

may be trivial.

``` text
N = 10,000,000
```

may be dangerous.

---

# Part 12 — Complexity Review

## 14. Production

Use the command-specific meaning of each variable.

| Command | Documented work | What to bound |
| --- | --- | --- |
| GET | O(1) lookup | Value bytes and call rate |
| MGET | O(N) for N keys | Keys, slot compatibility and total bytes |
| HMGET | O(N) for N requested fields | Field count and returned bytes |
| HGETALL | O(N) for N hash fields | Full hash cardinality and values |
| SMEMBERS | O(N) for N members | Set size and response bytes |
| LRANGE | O(S + N) for traversal distance S and N results | Start distance and page size |
| ZRANGE | O(log N + M) for N members and M results | Returned members and extra traversal from deep offsets |
| SCAN | O(1) per call under normal fixed-work assumptions, O(N) per full iteration | Work hint, rate and total duration |

These are command-level costs. Test the actual database configuration,
including proxy routing, sharding, command availability and payloads.

For high-volume application commands, document:

``` text
command
complexity
expected N
maximum N
result size
frequency
```

---

# Part 13 — Command Guardrail

## 15. Example

``` text
bounded collection size
bounded page size
bounded batch size
bounded result count
```

Application architecture should keep expensive operations bounded.

---

# Part 14 — SLOWLOG

## 16. Purpose

A long command can delay requests waiting behind it. Those requests may execute quickly once scheduled and never appear in the slow log. Capture the affected shard or database scope and the observation interval before drawing conclusions.

Redis SLOWLOG records commands whose server execution exceeds the
configured threshold.

It focuses on server-side execution time, not full client round-trip
time.

---

# Part 15 — SLOWLOG GET

## 17. Lab

Use a scoped, authenticated client session on an approved disposable
database with TLS, trusted CA and hostname verification. Confirm the
database identity and permissions before continuing. The text blocks
below are Redis commands entered in that session, not shell commands.
If a command is unavailable, use supported Redis Software monitoring
and document the missing coverage.

```text
SLOWLOG GET 20
```

Keep output restricted. Entries can contain keys, argument values,
addresses and client names. Share redacted summaries only. Redis Software
also provides a database Slowlog view in the Cluster Manager UI.

---

# Part 16 — SLOWLOG LEN

## 18. Check

```text
SLOWLOG LEN
```

This counts retained entries, not all slow commands since startup.
When the buffer is full, new entries can replace old ones without
changing the length. Do not use length differences as a rate.

---

# Part 17 — SLOWLOG RESET

## 19. Caution

`SLOWLOG RESET` removes diagnostic history. Exclude it from routine capture and cleanup. Avoid `CONFIG RESETSTAT` as well, because it invalidates cumulative comparisons. Never substitute unrestricted `MONITOR` capture for targeted sampling. It can expose sensitive data and add substantial load.

---

# Part 18 — SLOWLOG Entry

## 20. Interpret

An illustrative entry at Unix time 1,700,000,000 with duration 12,500 µs records 12.5 ms of execution. Record the entry ID together with the source process and its lifetime. A client address can represent a proxy. Use application traces to establish ownership.

A SLOWLOG entry can contain concepts such as:

``` text
entry ID
timestamp
execution duration
command/arguments
client information
```

Exact format varies by Redis version.

---

# Part 19 — Execution Duration

## 21. Important

SLOWLOG duration generally represents time spent executing the command
on the Redis server.

It does not directly include:

``` text
client pool wait
network RTT
response transfer
application deserialization
```

---

# Part 20 — SLOWLOG Threshold

## 22. Configuration

Redis Software documents a default 10,000 µs threshold and 128 retained entries. Verify the effective configuration for this database. Where authorized, inspect `CONFIG GET slowlog-log-slower-than` and `CONFIG GET slowlog-max-len` through the approved interface. A change affects evidence volume and can expose arguments. Keep thresholds unchanged for this lab.

Threshold configuration should balance:

``` text
signal
volume
overhead
```

Use Redis Enterprise-supported configuration procedures.

Do not change low-level settings blindly.

---

# Part 21 — Threshold Too High

## 23. Problem

If threshold is:

``` text
100 ms
```

but application SLO is:

``` text
P99 < 20 ms
```

SLOWLOG may miss commands relevant to the SLO.

---

# Part 22 — Threshold Too Low

## 24. Problem

An extremely low threshold can create excessive entries/noise.

Qualify in nonproduction.

---

# Part 23 — SLOWLOG Retention

## 25. Ring Buffer

At a steady 64 qualifying commands per second, a 128-entry buffer covers roughly two seconds. A later empty or quiet sample cannot exclude a prior spike. Treat restarts, resets and missing shard coverage as gaps.

SLOWLOG has bounded retention.

During a high-volume event, useful entries can roll out.

Capture evidence promptly.

---

# Part 24 — Commandstats

## 26. INFO

```text
INFO commandstats
```

In a command row, `calls` counts calls reaching execution, `usec` is
the cumulative command time in microseconds and `usec_per_call` is
the cumulative mean. Track `rejected_calls` and `failed_calls`
separately where available. Rejected calls did not reach execution.
Executed failures are already represented in calls. Never add all three
as if they were disjoint request counts.

---

# Part 25 — Commandstats Is Cumulative

## 27. Important

Capture exact elapsed seconds and process or shard identity at both endpoints. Discard a window spanning a restart, statistics reset, role change or membership change, even if counters appear monotonic. A missing command row is unknown unless its baseline is independently established.

Counters may be cumulative since process/stat reset.

For incident analysis use deltas:

``` text
snapshot T1
snapshot T2
difference
```

---

# Part 26 — Calls Delta

## 28. Calculate

``` text
calls/sec
=
(calls_T2 - calls_T1) / interval
```

---

# Part 27 — CPU-Time Delta

## 29. Concept

For one stable command row, divide the change in `usec` by elapsed
seconds to obtain microseconds of command time per second. Divide that
result by 1,000,000 for seconds of command time per elapsed second.
This accounting measure is not host CPU utilization. Confirm saturation
with process CPU, throttling and queueing evidence.

Divide the change in `usec` by the change in `calls` for the interval
mean in microseconds per call. If no calls ran, the mean is undefined.
Subtracting the two cumulative means gives the wrong answer.

---

# Part 28 — Average Is Not Tail

## 30. Caution

Consider 1,000 executions. Of these, 980 take 100 µs and 20 take
20,000 µs. The mean is 498 µs. The nearest-rank p99 is the 990th sorted
sample, which takes 20 ms. Both results describe the same population.
A cumulative mean cannot reveal the distribution.

---

# Part 29 — Command Mix

## 31. Baseline

Record normal:

``` text
GET %
SET %
MGET %
HGET %
HSET %
Z* %
SCAN %
EVAL %
Search %
```

as appropriate.

A command mix change can explain a latency regression.

---

# Part 30 — Command Mix Regression

## 32. Example

Before deployment:

``` text
95% GET
5% SET
```

After:

``` text
70% GET
10% SET
20% expensive collection/query operations
```

CPU may rise even at similar total ops/sec.

---

# Part 31 — CPU Saturation

## 33. Correlate

Look for:

``` text
CPU high
P99 high
SLOWLOG entries
command time increase
throughput plateau
```

---

# Part 32 — Event-Loop / Execution Serialization

## 34. Concept

Analyze serialization at the affected shard. A long command can occupy the execution path even when other shards and network threads remain available. Cluster-wide spare CPU can hide one busy shard.

Redis command processing has execution paths where long-running work can
delay other commands.

Do not interpret high aggregate throughput as proof that no command is
blocking latency-sensitive work.

---

# Part 33 — Long Command Effect

## 35. Example

``` text
fast GET
fast GET
very expensive command
fast GET waits
fast GET waits
```

One expensive operation can create tail latency for unrelated requests
on the affected execution path.

---

# Part 34 — Big Key Correlation

## 36. Investigate

Use existing synthetic fixtures from section 93. Replace RUN_ID with
the same unique identifier throughout. Inspect type before selecting
a cardinality command. A missing key may have expired since capture.

```text
TYPE tutorial:chapter70:RUN_ID:hash
MEMORY USAGE tutorial:chapter70:RUN_ID:hash SAMPLES 5
```

Sampling nested structures estimates bytes. Record type, cardinality
and payload separately. See [Chapter 69](69-redis-enterprise-advanced-memory-forensics-fragmentation-allocator-engineering.md) for memory accounting.

---

# Part 35 — Hash

## 37. Example

```text
HLEN tutorial:chapter70:RUN_ID:hash
```

Large field count can make some operations expensive.

---

# Part 36 — List

## 38. Example

```text
LLEN tutorial:chapter70:RUN_ID:list
```

Avoid unbounded range retrieval.

---

# Part 37 — Set

## 39. Example

```text
SCARD tutorial:chapter70:RUN_ID:set
```

Large set operations can be costly.

---

# Part 38 — Sorted Set

## 40. Example

```text
ZCARD tutorial:chapter70:RUN_ID:zset
```

Bound range/result size.

---

# Part 39 — Stream

## 41. Example

```text
XLEN tutorial:chapter70:RUN_ID:stream
```

Review trimming/retention and consumer behavior.

---

# Part 40 — Large Result Sets

## 42. Two Costs

A command may be fast to locate data but expensive to:

``` text
construct response
send response
deserialize response
```

End-to-end latency can therefore exceed SLOWLOG duration.

---

# Part 41 — MGET

## 43. Bounded Batching

Validate key placement and multi-key support first. In a configuration requiring co-located keys, group by slot or use a supported cluster-aware client. A client that splits a request into several operations changes latency and atomicity. Redis documents cross-slot multi-key limitations for Active-Active.

`MGET` can reduce network round trips but an enormous batch can create:

``` text
large response
network burst
client memory pressure
```

Benchmark batch size.

---

# Part 42 — HMGET / Multi-Field Reads

## 44. Same Principle

Batching is useful until response size becomes excessive.

Bound it.

---

# Part 43 — LRANGE

## 45. Risk

`LRANGE key 0 9` returns at most ten elements because the end index is inclusive. A short page deep in a large list can still require substantial traversal.

Avoid requesting an entire huge list when the application needs a page.

Use bounded ranges.

---

# Part 44 — SMEMBERS

## 46. Risk

Returning all members of a huge set can produce large
server/network/client cost.

Design bounded alternatives when needed.

---

# Part 45 — HGETALL

## 47. Risk

For very large hashes:

``` text
HGETALL
```

can produce large results.

Retrieve only needed fields where practical.

---

# Part 46 — ZRANGE

## 48. Bound

For a rank-based first page, `ZRANGE key 0 19` returns at most 20 members. A large `LIMIT` offset in a score range can add linear traversal. Prefer a tested continuation scheme and handle tied scores.

Use bounded ranges.

Review options and complexity for the deployed Redis version.

---

# Part 47 — SCAN

## 49. Incremental

Start at cursor zero and continue with each returned cursor until zero is returned. Empty pages can precede completion. COUNT is a hint, MATCH can still examine nonmatching keys, and duplicates are possible. Enforce time and request budgets. Small encoded collections may be returned in a single call.

`SCAN` is preferable to blocking keyspace enumeration, but it is not
free.

A full scan over millions of keys still consumes work.

Throttle operational scans.

---

# Part 48 — KEYS

## 50. Production Guardrail

Avoid blocking full keyspace enumeration. In the disposable lab use
a single incremental page first, then follow section 49.

```text
SCAN 0 MATCH tutorial:chapter70:RUN_ID:* COUNT 50
```

Restrict the results and verify whether the endpoint covers all shards.

---

# Part 49 — Collection Iteration

## 51. HSCAN / SSCAN / ZSCAN

Incremental iteration helps bound each call.

Still monitor cumulative workload.

---

# Part 50 — Delete Large Key

## 52. DEL

Synchronous deletion of a large collection can occupy the execution path. Where supported, `UNLINK` can defer expensive reclamation. Redis documents blocking `UNLINK` behavior for Active-Active databases. Verify the database type and ownership before considering deletion. Deleting a large key is a data change, not a diagnostic step.

---

# Part 51 — Expiration Work

## 53. Correlate

Large expiration waves can contribute to CPU/latency.

Review TTL distribution.

---

# Part 52 — Lua / EVAL

## 54. Risk

Atomic script execution can prevent other clients on the affected server from progressing. A busy-script threshold does not safely undo changes. Never assume a client timeout canceled the script. Use the approved incident procedure for the deployed version.

Lua scripts execute server-side.

A long-running script can delay other operations.

---

# Part 53 — Script Complexity

## 55. Review

Document:

``` text
keys accessed
loops
collection cardinality
maximum runtime
result size
```

---

# Part 54 — Script Safety

## 56. Guardrail

Do not allow arbitrary unreviewed production scripts.

Treat server-side logic as production code.

---

# Part 55 — Redis Functions

## 57. Same Principle

Where Redis Functions are supported/used, apply:

``` text
code review
bounded work
testing
observability
version control
```

---

# Part 56 — Transactions

## 58. MULTI/EXEC

Measure the work inside EXEC. Network batching does not reduce the complexity of the queued commands. Verify key placement and transaction support. Execution-time errors do not provide automatic rollback of preceding successful commands.

A large transaction can create a burst of queued operations.

Keep transaction scope bounded.

---

# Part 57 — WATCH Retry

## 59. Contention

High contention can cause optimistic transaction retries.

Application latency may rise even if each Redis command is fast.

---

# Part 58 — Blocking Commands

## 60. Intentional Blocking

For example, a client waiting on `BLPOP` can spend seconds waiting for a producer while the server continues handling other clients. Contrast this with a CPU-heavy script occupying the execution path. Separate expected wait duration from command execution and pool contention.

Some commands intentionally wait for data/events.

Do not classify expected blocking time as server slowness without
understanding semantics.

---

# Part 59 — Blocking Connection Design

## 61. Separate

Use appropriate dedicated connections for blocking workloads rather than
starving general request pools.

---

# Part 60 — Pub/Sub

## 62. Slow Subscribers

A slow subscriber can create output-buffer/network concerns.

Review client buffer behavior and consumer health.

---

# Part 61 — Streams

## 63. Consumer Lag

Streams latency can arise from:

``` text
consumer lag
pending entries
application processing
```

not only Redis command execution.

---

# Part 62 — Search

## 64. Query Cost

Redis Search latency depends on:

``` text
query selectivity
filters
sorting
aggregation
result count
index size
```

Use Chapter 56/58 principles.

---

# Part 63 — Vector Search

## 65. Query Cost

Vector latency depends on:

``` text
index type
dimension
K
filters
search effort
concurrency
```

Do not diagnose vector queries from generic GET/SET assumptions.

---

# Part 64 — Pipelining

## 66. Benefit

A pipeline of 100 replies at 64 KiB each carries about 6.25 MiB of payload before protocol overhead. Multiply by concurrent connections to estimate a burst. Limit both command count and total bytes. Pipelining alone does not make a sequence atomic.

Pipelining reduces network round trips.

But excessive pipeline depth can create:

``` text
server burst
large response
client memory
tail latency
```

Benchmark.

---

# Part 65 — Pipeline Depth

## 67. Test

Compare:

``` text
1
10
50
100
500
```

or workload-appropriate depths in nonproduction.

Find the throughput/latency knee.

---

# Part 66 — Batch Size

## 68. Same Tradeoff

Larger batch:

``` text
fewer RTTs
```

but:

``` text
larger burst
larger response
more queueing
```

---

# Part 67 — Retry Storm

## 69. Incident Amplifier

After a timeout the original write may have committed. Retry only when the operation is safe to repeat or protected by a tested deduplication mechanism. Track attempts per logical request and enforce one end-to-end deadline.

Latency causes timeout.

Timeout causes retry.

Retry increases load.

Load increases latency.

``` text
latency -> retry -> load -> more latency
```

Use bounded retries/backoff/jitter.

---

# Part 68 — Timeout Tuning

## 70. Principle

Timeout should reflect:

``` text
normal P99
network
request budget
failure detection goal
```

Increasing timeout does not fix expensive commands.

---

# Part 69 — Client Serialization

## 71. Separate

Large JSON/protobuf/etc. encoding/decoding can dominate
application-observed Redis latency.

Measure client-side CPU.

---

# Part 70 — Compression

## 72. Tradeoff

Compression can reduce:

``` text
network bytes
memory
```

while increasing:

``` text
client CPU
latency
```

Benchmark end-to-end.

---

# Part 71 — Network Packet Loss

## 73. Symptom

Server SLOWLOG may be clean while client P99 is high.

Check:

``` text
packet loss
retransmission
RTT
```

---

# Part 72 — Cross-Region Clients

## 74. Geography

If application and Redis are in different regions, network RTT may
dominate command latency.

Prefer locality when architecture allows.

---

# Part 73 — TLS CPU

## 75. Connection Churn

Frequent new TLS connections can increase CPU/latency.

Reuse connections.

---

# Part 74 — Proxy Saturation

## 76. Redis Enterprise

Compare proxy and shard metrics over the same window. Check CPU, connections, network demand and request distribution by endpoint. Confirm exporter units and aggregation scope before comparing a database-wide mean with client p99.

If endpoint/proxy resources are constrained, application latency can
rise even when shard command execution is healthy.

Monitor product-specific proxy metrics.

---

# Part 75 — Shard Skew

## 77. Hot Shard

A database can have:

``` text
average CPU healthy
one shard saturated
```

because of hot keys or uneven workload.

Inspect per-node/per-shard evidence where available.

---

# Part 76 — Hot Key

## 78. Correlate

A single heavily accessed key can concentrate command execution.

Use Chapter 18 techniques.

---

# Part 77 — Hot Tenant

## 79. Multi-Tenant

One tenant may dominate:

``` text
ops/sec
CPU
large queries
```

while platform averages appear acceptable.

Tag application telemetry by tenant where appropriate.

---

# Part 78 — Background Work

## 80. Correlate

Latency can coincide with:

``` text
persistence
backup
defrag
rebalancing
recovery
migration
```

Build a timeline.

---

# Part 79 — Latency Monitoring

## 81. Redis Tools

Where supported, distinguish event monitoring from command distributions.

| Diagnostic | Interpretation |
| --- | --- |
| SLOWLOG GET | Selected execution durations in microseconds |
| LATENCY LATEST | Latest and historical maximum event spikes in milliseconds |
| LATENCY DOCTOR | Interpretation of recorded latency events |
| INFO latencystats | Command percentiles in microseconds when tracking is enabled |
| LATENCY HISTOGRAM GET | Cumulative GET distribution with microsecond bucket labels where supported from Redis 7 |

The event monitor uses a millisecond threshold. Its configuration is
separate from slow logging and command latency tracking. An empty
response can indicate disabled monitoring or lack of qualifying samples.
Verify support on the deployed Redis Software endpoint before use.
Do not enable monitoring or clear history during this read-only exercise.

---

# Part 80 — Latency Event Correlation

## 82. Goal

Correlate:

``` text
application P99
Redis latency event
SLOWLOG
CPU
commandstats
background event
```

---

# Part 81 — Latency Percentiles

## 83. Always Prefer Distribution

For a fleet percentile, combine compatible histogram bucket counts over the same time window before calculating the quantile. Never average shard p99s, subtract unrelated percentiles or use the slow log as a sample of all requests. Record timeouts separately and report sample size.

Track:

``` text
P50
P95
P99
P99.9
```

when available.

Average latency hides tail incidents.

---

# Part 82 — Throughput vs Latency

## 84. Saturation Curve

As load increases:

``` text
throughput rises
latency stable
```

then near saturation:

``` text
latency rises sharply
throughput plateaus
```

Find the knee before production.

---

# Part 83 — Queueing

## 85. Concept

Near saturation, small additional load can create disproportionate
latency.

Maintain headroom.

---

# Part 84 — Baseline Command Profile

## 86. Record

For normal production:

``` text
commands/sec
top commands by calls
top commands by server time
SLOWLOG rate
CPU
P99
```

---

# Part 85 — Delta Analysis

## 87. Incident

Compare:

``` text
healthy window
vs
slow window
```

Look for:

``` text
new command
call-rate increase
time-per-call increase
big-key growth
CPU change
```

---

# Part 86 — Command Cost Ranking

## 88. Useful

For unequal windows compare command microseconds per elapsed second. When combining compatible process intervals, sum the time and call deltas before dividing for a weighted mean. Keep per-shard results to detect skew.

Rank commands by:

``` text
delta total server microseconds
```

not only call count.

A rare expensive command may matter more than millions of cheap GETs.

---

# Part 87 — Per-Call Regression

## 89. Useful

If:

``` text
HGETALL average time
```

increases 20x while call count stays constant, investigate key
growth/cardinality.

---

# Part 88 — Call-Rate Regression

## 90. Useful

If per-call cost is stable but calls increase 10x:

``` text
application traffic/retry/change
```

is likely.

---

# Part 89 — Result-Size Regression

## 91. Useful

Server execution may remain similar while network/application latency
rises because result payload became larger.

Measure bytes.

---

# Part 90 — Safe Reproduction

## 92. Nonproduction

For sections 93–113 use an isolated, disposable nonproduction database and synthetic clients. Agree on a ceiling for key count, bytes, request rate, concurrency, retries and duration. Set latency, error and capacity stop thresholds. Remove faults immediately on scope drift, lost telemetry or a threshold breach. Keep an independent recovery path. Confirm baseline recovery between exercises.

Reproduce:

``` text
same command
same key cardinality
same value size
same concurrency
same pipeline
```

without copying sensitive production data.

---

# Part 91 — Synthetic Data

## 93. Namespace

Reserve a prefix such as `tutorial:chapter70:RUN_ID:` with a new random
run identifier. Verify the fixture names are unused. Create only the
required synthetic keys with a separate scoped lab writer, a finite TTL
and a record of confirmed creations. Use the names hash, list, set, zset
and stream under that prefix for sections 36–41. Keep inspection access
separate from write access. Skip unsupported data types.

---

# Part 92 — Lab 1: SLOWLOG

## 94. Exercise

Use the section 17 session. An empty result is a valid observation for a bounded test below threshold. Never manufacture a slow entry by running an unbounded operation.

1.  inspect current SLOWLOG settings through supported configuration.
2.  create bounded test workload.
3.  capture `SLOWLOG GET`.
4.  identify command/duration.
5.  correlate with client latency.

Do not lower thresholds on shared production just for the tutorial.

---

# Part 93 — Lab 2: Commandstats Delta

## 95. Exercise

Collect `INFO commandstats` twice around a known workload. For the offline
exercise, each pair below contains cumulative calls and microseconds
for the same command and source at T1 or T2. The interval is 10 seconds.

| Command | T1 calls | T1 µs | T2 calls | T2 µs |
| --- | ---: | ---: | ---: | ---: |
| GET | 10,000 | 40,000 | 110,000 | 440,000 |
| HGETALL | 500 | 200,000 | 1,500 | 1,000,000 |

```python
from math import isfinite


def interval_cost(before, after, seconds, *, same_source):
    """Compute one command's interval costs after checking continuity."""
    if same_source is not True:
        raise ValueError("Verify source, role and reset history")
    if type(seconds) not in (int, float) or not isfinite(seconds) or seconds <= 0:
        raise ValueError("Expected a positive interval in seconds")
    for row in (before, after):
        if not isinstance(row, (list, tuple)) or len(row) != 2:
            raise ValueError("Expected (calls, usec)")
        if any(type(x) is not int or x < 0 for x in row):
            raise ValueError("Counters must be nonnegative integers")
    calls = after[0] - before[0]
    usec = after[1] - before[1]
    if calls < 0 or usec < 0 or (calls == 0 and usec != 0):
        raise ValueError("Reset or inconsistent samples")
    return {
        "calls_per_second": calls / seconds,
        "usec_per_second": usec / seconds,
        "mean_usec": usec / calls if calls else None,
    }


samples = {
    "GET": ((10000, 40000), (110000, 440000)),
    "HGETALL": ((500, 200000), (1500, 1000000)),
}
costs = {cmd: interval_cost(a, b, 10, same_source=True)
         for cmd, (a, b) in samples.items()}
for cmd in sorted(costs, key=lambda c: costs[c]["usec_per_second"], reverse=True):
    print(cmd, costs[cmd])
```

GET averages 4 µs at 10,000 calls/s. HGETALL averages 800 µs at
100 calls/s. HGETALL contributes 80,000 µs/s, twice the 40,000 µs/s
from GET. Investigate hash growth and response size first. These figures
alone cannot establish which command caused a client timeout.

The synthetic example assumes continuity. For real snapshots verify
section 27 before setting `same_source=True`. A reset can go undetected
when a busy process has already accumulated larger counters.

---

# Part 94 — Lab 3: Big Hash

## 96. Exercise

Seed the run-specific hash with 10, then 100, then 1,000 fields of
32 bytes each, subject to the approved ceiling. At each size compare
`HGET` for a known field with `HGETALL`. Record returned bytes, server
execution and client p99 at matched concurrency. Avoid logging values.

---

# Part 95 — Lab 4: Large List Range

## 97. Exercise

Create a bounded list with at least 1,000 synthetic elements under the
run prefix. Compare `LRANGE tutorial:chapter70:RUN_ID:list 0 9` with
`LRANGE tutorial:chapter70:RUN_ID:list 0 999`. Next, move a ten-element
window toward the middle to test traversal cost separately from payload.

---

# Part 96 — Lab 5: Batch Size

## 98. Exercise

Compare MGET requests containing 10, 100 and up to 1,000 distinct
fixture keys where supported and within the byte limit. Supply the key
names as arguments. A numeric argument alone names a key. Hold the value
size and total keys read constant. Compare response bytes, latency per
batch and total completion time.

---

# Part 97 — Lab 6: Pipeline

## 99. Exercise

Compare pipeline depths.

Record:

``` text
throughput
P50
P95
P99
```

---

# Part 98 — Lab 7: Lua

## 100. Exercise

For a read-only alternative where scripting is supported, use an approved script summing the integers from 1 to a fixed upper bound of 100, then repeat with 1,000. Verify results of 5,050 and 500,500. Keep the bound in reviewed code. A small timing difference may be below measurement resolution.

Use a harmless bounded script.

Compare constant work with a script whose loop size grows.

Observe server latency.

Do not create intentionally runaway scripts on shared Redis.

---

# Part 99 — Lab 8: Network Delay

## 101. Exercise

Use a platform-approved, expiring delay on an isolated test path with
an independent reversal mechanism. Hold the command mix, pool and rate
constant. Compare before, during and after. Higher client p99 with stable
execution timing supports a path-delay hypothesis. A quiet slow log alone
cannot prove it.

---

# Part 100 — Lab 9: Pool Saturation

## 102. Exercise

Use a test client with deliberately small pool.

Increase concurrency.

Measure:

``` text
pool wait
Redis execution
end-to-end latency
```

---

# Part 101 — Lab 10: Retry Amplification

## 103. Exercise

Use synthetic reads. For 1,000 logical requests and 1,240 attempts, amplification is 1.24×. Account for all retries across layers. Include requests that exhausted their deadline in the error count.

In nonproduction, create bounded latency and compare:

``` text
no retry
immediate retry
backoff+jitter
```

Observe request amplification.

---

# Part 102 — Failure Scenario 1: Big HGETALL

## 104. Test

Grow a disposable hash and issue `HGETALL`.

Validate big-key correlation and bounded alternative.

---

# Part 103 — Failure Scenario 2: Huge MGET

## 105. Test

Request a large bounded batch.

Measure server, network, and client effects.

---

# Part 104 — Failure Scenario 3: KEYS-Like Keyspace Mistake

## 106. Tabletop/Lab

Do not run `KEYS *` on shared production.

Demonstrate safer `SCAN` behavior in isolated lab.

---

# Part 105 — Failure Scenario 4: Long Lua

## 107. Test

Use a safe bounded script that becomes measurably slower.

Observe SLOWLOG/latency.

---

# Part 106 — Failure Scenario 5: Pool Exhaustion

## 108. Test

Small client pool + high concurrency.

Verify pool wait dominates end-to-end latency.

---

# Part 107 — Failure Scenario 6: Network Latency

## 109. Test

Inject bounded network delay.

Verify server execution remains healthy while client P99 rises.

---

# Part 108 — Failure Scenario 7: Retry Storm

## 110. Test

Compare immediate retries with backoff/jitter.

Measure load amplification.

---

# Part 109 — Failure Scenario 8: Hot Key / Hot Shard

## 111. Test

Concentrate bounded lab traffic on one key.

Observe skew and latency.

---

# Part 110 — Failure Scenario 9: Background Activity

## 112. Test/Tabletop

Correlate a supported background operation with latency metrics in
nonproduction.

Separate correlation from causation.

---

# Part 111 — Failure Scenario 10: Command Mix Regression

## 113. Test

Change workload from mostly simple operations to a higher proportion of
expensive bounded collection operations.

Compare:

``` text
ops/sec
CPU
P99
commandstats
```

---

# Part 112 — Troubleshooting Matrix

## 114. Common Problems

| Symptom | Investigate |
| --- | --- |
| app latency high, SLOWLOG clean | pool/network/TLS/proxy/result size |
| SLOWLOG has one key repeatedly | big/hot key |
| CPU high, ops/sec unchanged | command mix/per-call cost |
| calls jump after timeout | retry storm |
| HGETALL slows over time | hash cardinality growth |
| server time low, response slow | network/result/client serialization |
| only one shard hot | hot key/skew |
| latency during backup/rebalance | background work/capacity |
| blocking consumers consume pool | connection design |
| average healthy, P99 bad | tail commands/queueing/network |

---

# Part 113 — Runbook 1: Redis Latency Incident

## 115. Procedure

Assess user impact and stop any identified runaway workload through approved controls when necessary. Collect bounded, redacted evidence concurrently. Record the endpoint, process identity and whether evidence spans all affected shards.

``` text
1. capture application P50/P95/P99.
2. inspect pool wait/timeouts/retries.
3. inspect network RTT/loss.
4. inspect Redis CPU/throughput.
5. capture SLOWLOG.
6. capture commandstats deltas.
7. correlate keys/commands/background work.
8. mitigate root cause and validate P99.
```

---

# Part 114 — Runbook 2: SLOWLOG Investigation

## 116. Procedure

``` text
1. capture entries before rollover/reset.
2. rank by command/duration.
3. identify repeated keys/patterns.
4. inspect key type/cardinality/size.
5. compare command complexity.
6. identify application owner.
7. reproduce safely.
8. implement bounded operation.
```

---

# Part 115 — Runbook 3: CPU Saturation

## 117. Procedure

``` text
1. confirm CPU saturation scope.
2. capture commandstats deltas.
3. rank commands by total server time.
4. inspect call-rate/per-call changes.
5. inspect hot keys/shards.
6. inspect scripts/search/background work.
7. reduce expensive/amplified workload.
8. validate capacity/headroom.
```

---

# Part 116 — Runbook 4: Client Latency but Server Healthy

## 118. Procedure

``` text
1. verify server latency distributions, scope and slow-log coverage.
2. inspect pool wait.
3. inspect DNS/connect/TLS.
4. inspect network RTT/loss.
5. inspect proxy/endpoint.
6. inspect response size.
7. inspect client serialization/CPU.
8. remediate client/path issue.
```

---

# Part 117 — Runbook 5: Big-Key Command

## 119. Procedure

``` text
1. identify key.
2. identify type/cardinality/memory.
3. identify command complexity/result size.
4. stop uncontrolled growth.
5. replace whole-collection operation with bounded access.
6. trim/split key if appropriate.
7. add size guardrail.
8. monitor regression.
```

---

# Part 118 — Runbook 6: Retry Storm

## 120. Procedure

``` text
1. confirm timeout/retry increase.
2. identify original latency trigger.
3. cap retries.
4. add backoff/jitter.
5. protect Redis/source systems.
6. restore latency.
7. validate request amplification removed.
8. update client policy.
```

---

# Part 119 — Runbook 7: Lua / Function Latency

## 121. Procedure

``` text
1. identify script/function.
2. capture runtime/frequency.
3. inspect loops/key cardinality.
4. identify owner/version.
5. disable/mitigate unsafe path if approved.
6. rewrite bounded logic.
7. load-test.
8. deploy with regression guardrail.
```

---

# Part 120 — Runbook 8: Command Mix Regression

## 122. Procedure

``` text
1. compare healthy/slow commandstats.
2. identify new/increased commands.
3. compare total server time.
4. correlate deployment/feature.
5. inspect key/result sizes.
6. rollback/limit workload if needed.
7. redesign/optimize.
8. update performance regression tests.
```

---

# Part 121 — Latency Forensics Template

## 123. Record

``` text
Incident:
Time:
Application P50/P95/P99:
Pool wait:
Timeouts:
Retries:
Network RTT/loss:
Redis CPU:
Ops/sec:
SLOWLOG:
Top commands by calls:
Top commands by server time:
Hot key/shard:
Background activity:
Recent change:
```

---

# Part 122 — Command Review Template

## 124. Record

``` text
Command:
Application:
Frequency:
Complexity:
Expected N:
Maximum N:
P50/P95/P99:
Result bytes:
Key cardinality:
Retry-safe?:
Guardrail:
Owner:
```

---

# Part 123 — Performance Baseline Template

## 125. Record

``` text
Workload:
Ops/sec:
Command mix:
Pipeline:
Connections:
Value size:
P50:
P95:
P99:
CPU:
Network:
SLOWLOG rate:
Top command time:
```

---

# Part 124 — Production Acceptance

## 126. Application / Client

-   [ ] Redis call latency instrumented.
-   [ ] pool wait instrumented.
-   [ ] timeouts monitored.
-   [ ] retries monitored.
-   [ ] bounded retry/backoff/jitter configured.
-   [ ] connection reuse implemented.

## 127. Redis

-   [ ] SLOWLOG operational procedure documented.
-   [ ] commandstats baselined.
-   [ ] CPU monitored.
-   [ ] per-shard/node evidence available where supported.
-   [ ] latency distributions monitored.
-   [ ] background operations correlated.

## 128. Data / Commands

-   [ ] high-volume commands inventoried.
-   [ ] complexity reviewed.
-   [ ] collection/result sizes bounded.
-   [ ] big-key guardrails implemented.
-   [ ] scripts/functions reviewed.
-   [ ] pipeline/batch sizes benchmarked.
-   [ ] hot-key detection available.

## 129. Incident Readiness

-   [ ] client-vs-server isolation procedure tested.
-   [ ] SLOWLOG runbook tested.
-   [ ] CPU runbook tested.
-   [ ] retry-storm runbook tested.
-   [ ] big-key runbook tested.
-   [ ] ten failure scenarios completed.
-   [ ] eight runbooks reviewed.
-   [ ] production acceptance completed.

---

# 130. Knowledge Validation

1.  Why should Redis latency be separated into client, network, proxy,
    and server layers?
2.  How can pool wait be mistaken for Redis server latency?
3.  Why does network RTT matter even for fast commands?
4.  What does command Big-O complexity describe?
5.  Why does O(1) not guarantee low wall-clock latency?
6.  Why must O(N) commands be bounded?
7.  What does SLOWLOG measure?
8.  What important latency components does SLOWLOG not directly measure?
9.  Why should SLOWLOG not be reset casually during an incident?
10. Why should SLOWLOG threshold align with the application's SLO?
11. What does `INFO commandstats` provide?
12. Why should commandstats be analyzed as deltas?
13. Why is average `usec_per_call` insufficient for tail latency?
14. What is a command-mix regression?
15. How can one expensive command affect unrelated requests?
16. Why should slow commands be correlated with key cardinality?
17. Why can large results cause high client latency even when SLOWLOG is
    clean?
18. Why should `KEYS *` be avoided in large production keyspaces?
19. Why can long Lua/server-side logic be dangerous?
20. Why should blocking workloads use appropriate connection design?
21. What is the pipeline-depth tradeoff?
22. How does a retry storm form?
23. Why does increasing timeout not fix command complexity?
24. How can serialization/compression affect observed latency?
25. Why can one shard be saturated while cluster average CPU looks
    healthy?
26. Why should background work be included in the incident timeline?
27. Why are P95/P99 more useful than averages for latency incidents?
28. What is the saturation knee?
29. Why should commands be ranked by total server time as well as call
    count?
30. What must pass before Redis command-latency engineering is
    production-ready?

---

# 131. Hands-On Acceptance Checklist

-   [ ] Mapped end-to-end Redis request path.
-   [ ] Instrumented pool wait in test client.
-   [ ] Measured network RTT.
-   [ ] Captured SLOWLOG.
-   [ ] Captured commandstats at T1/T2.
-   [ ] Calculated call deltas.
-   [ ] Calculated command-time deltas.
-   [ ] Built normal command-mix baseline.
-   [ ] Tested bounded big hash.
-   [ ] Compared HGET and HGETALL behavior.
-   [ ] Tested bounded LRANGE sizes.
-   [ ] Tested MGET batch sizes.
-   [ ] Tested pipeline depths.
-   [ ] Tested bounded Lua script.
-   [ ] Tested network-delay separation.
-   [ ] Tested client pool saturation.
-   [ ] Tested retry amplification.
-   [ ] Tested hot-key workload.
-   [ ] Correlated background operation.
-   [ ] Tested command-mix regression.
-   [ ] Built latency forensics template.
-   [ ] Built command review template.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed eight runbooks.
-   [ ] Completed production acceptance.

---

# 132. Cleanup

Stop test generators, reverse the temporary fault and restore approved
client settings. Allow run-specific fixtures to expire and verify absence.
If earlier cleanup is needed, use the confirmed creation inventory and
section 52. Never use wildcard deletion or flush a shared database.
Preserve diagnostic history. Check connection counts, latency, retry rates
and resource usage against baseline before closing the drill.

---

# 133. Key Takeaways

1.  Application-observed Redis latency includes more than Redis command
    execution.
2.  Pool wait, DNS, TCP/TLS, network, proxy, server execution, response
    transfer, and serialization should be separated.
3.  Command complexity describes how work scales with input and output.
4.  Even O(1) commands can be expensive with huge values or saturated
    resources.
5.  O(N) and collection operations require explicit bounds.
6.  SLOWLOG measures command execution and excludes client I/O.
7.  SLOWLOG history should be preserved during incidents.
8.  Commandstats is most useful when compared as time-window deltas.
9.  Average command time does not reveal tail latency.
10. Command-mix changes can create latency even when total ops/sec stays
    constant.
11. One expensive operation can delay otherwise fast requests.
12. Slow commands should be correlated with key size/cardinality.
13. Large response payloads can create network/client latency that
    SLOWLOG does not show.
14. Incremental scans are safer than blocking keyspace enumeration.
15. Lua/functions should be treated as reviewed production code with
    bounded work.
16. Blocking commands require intentional client connection design.
17. Pipelining and batching trade round trips for burst size and
    queueing.
18. Retries can transform a small latency event into an overload
    incident.
19. Increasing timeout masks symptoms unless the actual latency source
    is addressed.
20. Cross-region/network problems can raise client P99 while server
    execution remains healthy.
21. Proxy or hot-shard saturation can be hidden by cluster averages.
22. Background persistence, backup, defrag, rebalance, and recovery
    belong in the incident timeline.
23. Tail percentiles and saturation curves are essential performance
    evidence.
24. Ranking commands by total server time can expose expensive
    low-frequency operations.
25. Production readiness requires client telemetry, SLOWLOG/commandstats
    baselines, bounded command/data patterns, safe retries, key-size
    controls, reproducible tests, and practiced runbooks.

---

# 134. References

Validate SLOWLOG behavior, configuration fields, commandstats fields,
latency-monitoring features, command complexity, scripting/function
behavior, Redis Enterprise proxy metrics, and supported diagnostic
procedures against the exact deployed Redis/Redis Enterprise version and
current official Redis documentation.

- [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/)
- [SLOWLOG LEN](https://redis.io/docs/latest/commands/slowlog-len/)
- [SLOWLOG RESET](https://redis.io/docs/latest/commands/slowlog-reset/)
- [INFO and command statistics](https://redis.io/docs/latest/commands/info/)
- [LATENCY HISTOGRAM](https://redis.io/docs/latest/commands/latency-histogram/)
- [LATENCY LATEST](https://redis.io/docs/latest/commands/latency-latest/)
- [LATENCY DOCTOR](https://redis.io/docs/latest/commands/latency-doctor/)
- [GET](https://redis.io/docs/latest/commands/get/)
- [MGET](https://redis.io/docs/latest/commands/mget/)
- [HMGET](https://redis.io/docs/latest/commands/hmget/)
- [LRANGE](https://redis.io/docs/latest/commands/lrange/)
- [SMEMBERS](https://redis.io/docs/latest/commands/smembers/)
- [HGETALL](https://redis.io/docs/latest/commands/hgetall/)
- [ZRANGE](https://redis.io/docs/latest/commands/zrange/)
- [SCAN](https://redis.io/docs/latest/commands/scan/)
- [BLPOP](https://redis.io/docs/latest/commands/blpop/)
- [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
- [MONITOR overhead](https://redis.io/docs/latest/commands/monitor/)
- [Redis Software slow log settings](https://redis.io/docs/latest/operate/rs/clusters/logging/redis-slow-log/)
- [Active-Active restrictions](https://redis.io/docs/latest/operate/rs/databases/active-active/planning/)
- [Redis Software Prometheus metrics](https://redis.io/docs/latest/operate/rs/references/metrics/prometheus-metrics-v2/)
- [Pipelining](https://redis.io/docs/latest/develop/using-commands/pipelining/)
- [Transactions](https://redis.io/docs/latest/develop/using-commands/transactions/)
- [Scripts and functions](https://redis.io/docs/latest/develop/programmability/)
- [Latency event monitoring](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/latency-monitor/)

---

# Next Chapter

[Chapter 71 — Redis Enterprise Proxy, Endpoint & Network Path Troubleshooting Engineering](71-redis-enterprise-proxy-endpoint-network-path-troubleshooting-engineering.md)

Chapter 71 will focus on the path between applications and Redis
Enterprise: endpoint architecture, proxy routing, DNS, TCP, TLS, load
balancers, Kubernetes Services/EndpointSlices, NetworkPolicy,
firewalls/security groups, NAT/conntrack, MTU, packet loss, connection
resets, cross-zone/cross-region latency, packet captures where approved,
layer-by-layer troubleshooting, failure injection, runbooks, and
production acceptance.
