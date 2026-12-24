# Chapter 21 — Redis Pipelining, Batching & Round-Trip Optimization

[← Previous · 20](20-redis-cache-invalidation-consistency-change-propagation.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 22 →](22-redis-transactions-watch-atomic-update-patterns.md)

Focus on round trips and bounded batch size. Continue to [Chapter 27](27-redis-pipelining-batching-high-throughput-command-engineering.md) for producer backpressure and throughput under load.

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 3 — Application Reliability & Command Engineering\
**Level:** Intermediate → Production Redis Performance Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Sequential-command baseline, pipelining, batching,
batch-size benchmarking, throughput/latency comparison, response-memory
analysis, backpressure, partial-failure handling, cluster-aware
batching, failure injection, observability, troubleshooting, runbooks,
and production acceptance

------------------------------------------------------------------------

# 1. Objective

Redis is fast, but applications can still be slow when they use Redis
inefficiently.

A common cause is excessive network round trips.

Consider:

``` text
application
   |
   | command 1
   v
 Redis
   |
   | response 1
   v
application
   |
   | command 2
   v
 Redis
```

If an application executes thousands of independent commands
sequentially, network round-trip latency can dominate total execution
time.

Pipelining allows multiple commands to be sent without waiting for each
individual response.

By the end, you should be able to:

-   Explain Redis round-trip cost.
-   Distinguish command execution time from network latency.
-   Explain pipelining.
-   Explain batching.
-   Compare sequential and pipelined workloads.
-   Choose safe pipeline sizes.
-   Understand throughput vs. latency tradeoffs.
-   Control client/server memory pressure.
-   Apply backpressure.
-   Handle partial command failures.
-   Distinguish pipelines from transactions.
-   Understand cluster/shard considerations.
-   Avoid oversized pipelines.
-   Benchmark realistically.
-   Observe pipeline behavior.
-   Troubleshoot pipeline-related incidents.
-   Build production runbooks and acceptance criteria.

Prerequisites: [Chapter 02 (secure connections)](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 04 (command semantics)](04-redis-commands-command-semantics-safe-operations.md), [Chapter 07 (slots)](07-hash-slots-key-distribution-sharding-internals.md), [Chapter 11 (TTL and verified TLS lab connector)](11-ttl-expiration-cache-freshness-engineering.md), [Chapter 15 (source admission)](15-cache-stampede-thundering-herd-source-protection.md), [Chapter 16 (warming)](16-cache-warming-refresh-ahead-cold-start-engineering.md), [Chapter 17 (memory)](17-redis-eviction-policies-memory-pressure-cache-survival-engineering.md), [Chapter 18 (hot and big keys)](18-redis-hot-keys-big-keys-workload-skew-engineering.md), [Chapter 19 (hard expiration)](19-redis-ttl-strategy-expiration-engineering-data-freshness.md), and [Chapter 20 (version guards)](20-redis-cache-invalidation-consistency-change-propagation.md). This chapter introduces pipelining and bounded batch design; [Chapter 27](27-redis-pipelining-batching-high-throughput-command-engineering.md) develops high-throughput workload engineering. The required exercise is a deterministic offline model and mocked error tests; an optional small live smoke benchmark is not a production performance qualification.

------------------------------------------------------------------------

# 2. Core Production Principle

Do not optimize only Redis command execution.

Optimize:

``` text
application
+
network
+
client
+
Redis
+
response handling
```

A command taking microseconds on Redis can still contribute to poor
application latency if every operation requires a separate network round
trip.

Optimize confirmed successful logical operations per second at a defined end-to-end latency SLO and error budget, not just attempted commands or Redis operations/sec. Include application admission/queue wait, connection pool wait, encoding, network, server processing, parsing, eligibility checks and result handling. Repeated retries can improve apparent submission throughput while decreasing useful work.

------------------------------------------------------------------------

# Part 1 --- Round-Trip Time

## 3. RTT

Network RTT describes the time for a round trip over the path. A Redis command's observed request-to-response duration additionally includes server queueing/execution, payload transfer, client parsing and potentially TLS/connection setup, pool waits and scheduling. A warmed small PING measurement is a useful path baseline but not pure network RTT, and does not represent large responses or mixed workloads. Use measurement scope/units consistently to avoid adding server work twice.

------------------------------------------------------------------------

## 4. Simple Example

Illustrative fixed-delay model for N independent commands; one in-flight batch, size B, uniform fixed communication overhead R ms per batch (excluding command work), and serial server work S ms per command, no queue, byte-transfer cost, errors, concurrency or retries:

`T_seconds ≈ (ceil(N/B) × R + N × S) / 1000`.

For N=1,000, R=1ms, S=0.02ms, sequential B=1 takes 1.020s in this model (1s fixed communication plus 0.020s work). B=100 takes 0.030s (~33,333 ops/s), not exactly 10ms because command work remains. B=500 takes 0.022s; as fixed overhead shrinks, server work bounds the ideal rate. Actual latency includes serialization, transfer, server/client queues, pool and parse costs and competition; network/server work may overlap. This is a teaching approximation, not a measured or guaranteed speedup.

------------------------------------------------------------------------

# Part 2 --- Sequential Execution

## 5. Pattern

A synchronous loop that waits for each independent result makes N request/reply exchanges, e.g. `GET key` then another GET. If the next command needs a result to compute its arguments, independent pipelining cannot remove that dependency. Compare the direct synchronous baseline with a nontransactional pipeline on the same established endpoint; do not run unbounded loops or production workloads as a tutorial.

------------------------------------------------------------------------

# Part 3 --- Pipelining

## 6. Concept

A pipeline queues multiple commands on the client and submits them without waiting for each earlier reply. Redis processes commands and returns replies; the client matches replies to commands. On an individual connection replies are ordered; network writes and reads may span multiple TCP packets and responses can arrive before the client finishes sending. This reduces repeated round-trip and syscall overhead, not necessarily to one literal packet or exactly one network RTT. Predetermined commands can pipeline; dependent read-modify-write or a consistent multi-key snapshot needs the appropriate semantic mechanism.

------------------------------------------------------------------------

# Part 4 --- What Pipelining Does Not Mean

## 7. Not Automatic Parallel Redis Execution

Pipelining is communication optimization, not a guarantee of parallel command execution. On an individual Redis server/connection commands execute in order, but ordinary nontransactional commands are not guaranteed to execute as an uninterrupted group relative to other clients. Network I/O threading and parallel work across shards are product/version-dependent and do not change that atomicity boundary. A command failure does not stop unrelated queued commands by itself.

------------------------------------------------------------------------

## 8. Not a Transaction

A nontransactional pipeline does not supply isolation, all-or-none execution, rollback, or cross-system consistency. A Redis MULTI/EXEC transaction queues commands and executes the accepted queue without interleaving from other clients on the relevant server; queue-time error, WATCH conflict, and runtime command error have different outcomes (runtime errors do not roll back successful commands). Network loss during EXEC can be ambiguous. See Chapter 22 for transaction semantics. Some client APIs default to transactions; choose intentionally.

------------------------------------------------------------------------

# Part 5 --- Batching

## 9. Definition

Batching groups work into finite sets; pipelining is one way to submit a batch. A single multi-key operation (e.g. MGET) can instead reduce command overhead, but is a different operation with version/topology limits and response semantics. For example, MGET represents missing or non-string keys as nil entries, whereas individual GETs return errors for non-string keys; do not silently substitute one for the other when outcomes matter. Compatible placement and aggregate response budget still matter. Batch by command count, encoded request bytes, bounded expected reply bytes, per-shard cost and formation deadline (flush partial buffers rather than waiting indefinitely).

------------------------------------------------------------------------

# Part 6 --- Why Bounded Batches Matter

## 10. Resource Control

Bound command objects/encoded writes, server query and output buffers, kernel/TLS buffers, pending reply lists and parsing/business allocations. Redis may queue replies while a client continues sending; buffer limits/disconnections are not an application backpressure mechanism. A byte estimate is not a hard cap if a value grows, an error response differs, or the number of elements is unknown. For a true safe upper bound use controlled data size/result cardinality and conservative estimates; reject an unbudgetable command or use an explicitly different access pattern such as bounded pagination. Do not increase server buffer limits simply to accommodate unbounded pipelines.

------------------------------------------------------------------------

# Part 7 --- Pipeline Size

## 11. No Universal Number

Choose a count, request-byte, reply-byte, command-cost, formation-time, per-shard and in-flight budget together. Start with small canary batches against a representative workload. Stop increasing when useful throughput plateaus, end-to-end tail/queue latency, pool waits, memory/RSS, per-shard CPU/network or errors approach their target/budget. No fixed size (including 10k in illustrative vendor docs) is a universal production rule. Section 44's planner refuses an oversized individual command; production also needs input admission and per-operation deadline enforcement.

------------------------------------------------------------------------

# Part 8 --- Throughput vs. Latency

## 12. Throughput

Pipelining often increases:

``` text
operations/sec
```

by reducing round-trip overhead.

Throughput = confirmed successful logical operations / elapsed wall-clock seconds (specify scope, command vs logical object operation, attempts, retries and errors separately). Do not count missing/wrong values as successful hits in a hit benchmark.

------------------------------------------------------------------------

## 13. Per-Batch Latency

Separate batch-formation wait, pool/admission wait, send-to-full-reply duration, per-command observed completion and user request end-to-end latency. Synchronous redis-py returns the reply vector after draining the pipeline; the first operation may wait for a slow later response. A batch P99 is not a per-command or service P99; last short batches also differ in count. Increasing B can hurt tail latency, fairness and deadline misses. Bound age of a queued item and cap batch size/concurrency.

------------------------------------------------------------------------

# Part 9 --- Small Commands

## 14. High Benefit Potential

Pipelining can be especially valuable when commands are:

``` text
small
fast
numerous
independent
```

because network overhead may dominate command execution.

Use independent, predictable, small operations with compatible result/ordering requirements. For sequential dependencies, expensive operations or long/blocking commands, isolate the workload and use the correct semantic alternative. A pipeline with blocking commands can stall following responses.

------------------------------------------------------------------------

# Part 10 --- Large Payloads

## 15. Response Size Matters

1,000 replies × 1 MB (decimal) = 1 GB of payload; if each is 1 MiB, total is 1,000 MiB (~0.977 GiB). Protocol framing, request bytes, object copies, decoding, TLS and kernel buffers add overhead. For heterogeneous responses sum command-specific maxima/estimates; average size alone cannot bound a heavy tail. Avoid unbounded result commands, use bounded data representations or split requests, and track actual reply size distributions.

------------------------------------------------------------------------

# Part 11 --- Command Cost

## 16. Pipelining Does Not Make Expensive Commands Cheap

If each command is expensive:

``` text
pipeline
```

reduces network waits but does not eliminate Redis CPU/work.

Use command complexity and workload design principles from earlier
chapters.

An expensive command still consumes server CPU/memory and affects other clients. Aggregate cost is sum of operations, not one command just because the application uses one execute call. Check commandstats/latency by shard and command, big-key sizes, and per-workload admission. SLOWLOG reports server execution time, not network or full application time; it cannot by itself confirm a pipeline latency fix.

------------------------------------------------------------------------

# Part 12 --- Hot Keys

## 17. Pipeline Can Amplify Hot-Key Load

Sending thousands of operations against one hot key faster can worsen
concentration.

Pipelining is not a hot-key mitigation.

Chapter 18's workload-skew controls still apply.

Use skew-aware per-key/per-tenant/per-shard budgets, and Chapter 18 mitigations. A uniform global batch-size cap does not ensure uniform shard or hot-key pressure. Repeated fast GETs of one expensive value can saturate output/network; copies introduce separate version and authorization obligations.

------------------------------------------------------------------------

# Part 13 --- Memory Pressure

## 18. Write Pipelines

Large write pipelines can rapidly create:

``` text
memory growth
evictions
replication traffic
persistence work
network bursts
```

Chapter 17 memory-pressure engineering remains relevant.

Check primary/replica memory, replication traffic and persistence amplification where enabled. `noeviction` may reject writes; an error for one command does not guarantee others failed. Output/query buffers and client allocations are separate from dataset size. Use source- and shard-aware rate limits, guard high-water thresholds, pause/rollback the rollout rather than blindly retry or change database eviction/limits.

------------------------------------------------------------------------

# Part 14 --- Source/Cache Population

## 19. Bulk Cache Fill

Bulk population should stream bounded authorized source records, validate scope/snapshot revision/epoch, publish conditionally with a deadline derived from the verified source observation, check every result, and preserve source/global/tenant admission. A successful pipeline cannot make a blind SET version-safe or an external source transaction atomic. Follow Chapter 16/20 guarded warming and reconciliation; checkpoint only confirmed safe outcomes and retain unknown work for authoritative verification.

------------------------------------------------------------------------

# Part 15 --- TTL Population

## 20. Avoid Synchronized Expiration

Identical expiry ages can align future deadlines. Use Chapter 19 subtractive jitter within the approved maximum observation age: e.g. cap H=300s, choose age in [270,300]s, never extend above H. Compute original absolute hard deadline and reject if already expired; do not reset age when retrying a delayed fill. The lab's synthetic NX EX 120–135s only spreads disposable-key expiry, not production data freshness. Jitter across keys does not constrain one hot key or source QPS at expiry.

------------------------------------------------------------------------

# Part 16 --- Backpressure

## 21. Definition

Backpressure means admitting no more work than bounded queue slots/bytes, in-flight and deadline budgets allow. When full, block only up to an explicit admission deadline or shed/reject work with the agreed policy; avoid unbounded waiting, upstream retries or silently losing accepted writes. Keep input reading lazy/bounded, stop producing when workers fail, drain/cancel safely and distinguish known unsubmitted work from ambiguous dispatched work. Propagate pressure to the upstream source and service.

------------------------------------------------------------------------

# Part 17 --- Bounded Concurrency

## 22. Control In-Flight Pipelines

Bound workers K, maximum command count, encoded request bytes Rmax, estimated reply bytes Pmax, queue Q batches/bytes, per-shard concurrent sends, formation time and pool acquisition. For a simple conservative planning estimate (not RSS): K*(Rmax+Pmax) + Q*Rmax plus producer/builders, parser copies, buffers and object overhead. Example K=4, Rmax=64 KiB, Pmax=1 MiB, Q=8 gives 4.75 MiB of request/reply byte allowances before other memory. If one logical cluster pipeline fans out to several node connections, budget each node/aggregate response and connection pool. Test the actual measured peak and headroom, not just arithmetic.

------------------------------------------------------------------------

# Part 18 --- Retry Amplification

## 23. Failed Batch

Retry amplification occurs when ambiguous/failed batches are resent although some or all operations may already have executed. Examine actual SDK/connection/cluster/proxy retry policy (including internal retries despite no application loop). Retry only after operation-specific idempotency/version/epoch and deadline proof, using bounded attempts and time budget, exponential backoff/jitter, rate limit and circuit breaker. Never replay an entire mixed write batch because one command errored. Unknown write outcome needs reconciliation/deduplication or approved error; do not claim exactly-once delivery from transport.

------------------------------------------------------------------------

# Part 19 --- Partial Failures

## 24. Command-Level Errors

Distinguish a completed reply vector with per-command server error responses from a client/connection/protocol exception. In standalone redis-py nontransactional pipelines, `execute(raise_on_error=False)` can return `ResponseError` objects at corresponding positions alongside normal results; with the default `raise_on_error=True` it may raise after processing other commands. A known server error is not automatically proof of no side effects for every command/script. Inspect exact length, order, response type/value (including missing GET vs nil NX rejection), and command-specific success semantics; count failures independently. `raise_on_error=False` does not suppress transport, authentication, protocol or every callback/internal failure. Verify actual client/version.

------------------------------------------------------------------------

## 25. Network Failure Ambiguity

Connection loss or timeout after possible dispatch can mean none, some or all commands executed. Even if the client never returned the reply vector, server state may have changed. A partial vector or wrong length is not a trustworthy full mapping unless the exact transport exposes and proves positional replies; the sample conservatively marks every command UNKNOWN in that case. Distinguish independently confirmed previous batches; no automatic retry of ambiguous writes. A client socket timeout is not a server cancellation or whole-run wall-clock bound. Do not infer safety from an error class alone.

------------------------------------------------------------------------

# Part 20 --- Idempotency

## 26. Safer Retry

A plain `SET key exact-value` is repeatable only in a narrow isolated context without changing expiry, concurrent state, ordering or side effects. An identical delayed SET can overwrite a newer version; SET without expiration clears the existing TTL unless KEEPTTL is used, relative expiry resets the lifetime, and NX/XX outcomes can change. Use source revision/epoch and original hard deadline checks for cache fills. `INCR`, LPUSH, XADD and other state-changing commands may apply twice if retried after unknown outcome. Even a GET retry may observe different state; apply snapshot/session consistency where needed. For non-idempotent mutations use business operation ID and a proven atomic dedup/conditional-write protocol in the correct failure domain; reconcile unknowns, not blind replay.

------------------------------------------------------------------------

# Part 21 --- Pipeline and Transactions

## 27. Pipeline Goal

``` text
reduce communication overhead
```

Choose nontransactional pipelining for independent commands if no atomic group or dependent read is required. Confirm error vector semantics and each operation's outcome.

------------------------------------------------------------------------

## 28. Transaction Goal

MULTI queues commands; EXEC executes the accepted transaction without interleaving on the server, subject to WATCH abort, queue-time checks and runtime errors. Runtime errors do not roll back successful commands. Pipeline is transport batching, transaction changes execution semantics; it may also be pipelined. Cross-slot constraints and connection pinning apply. Do not use MULTI simply to reduce RTT; see [Chapter 22](22-redis-transactions-watch-atomic-update-patterns.md) for conflict, rollback limitations and safe retry design.

------------------------------------------------------------------------

# Part 22 --- redis-py Behavior

## 29. Important Default

For a regular redis-py `Redis` client, pipeline() defaults to transaction=True. `with client.pipeline(transaction=False) as pipe:` is the explicit nontransactional pattern; queue commands then `execute(raise_on_error=False)` and inspect results. Context manager/reset returns resources even on failure. Do not share mutable Pipeline instances across threads. RedisCluster/ClusterPipeline behavior and transaction support/defaults differ by version; test exact installed SDK, including redirect and retry configuration. The optional lab uses a normal Redis client on the approved primary routed endpoint, not a RedisCluster client. A connection-level retry helper can replay a batch; the lab requires Chapter 11 no-automatic-retry connector and verification of the effective policy before live writes.

------------------------------------------------------------------------

# Part 23 --- Redis Cluster / Sharded Topology

## 30. Key Placement Matters

Redis Software may use a database proxy with routing and topology policies or expose an OSS Cluster API; inspect the deployed database and client rather than assuming upstream cluster behavior. In a documented redis-py cluster pipeline, commands are grouped by target node, node groups can execute in parallel, and results are returned in original command order after all groups respond. This does not establish global execution order. MOVED/ASK, resharding, changing primaries, reads from replicas and per-node failures can change actual routing/order/retry; wait for a slow group can dominate batch latency. Inspect per-shard budgets and exact client semantics; the lab does not exercise this topology.

------------------------------------------------------------------------

## 31. Multi-Key Atomicity Is Different

Independent single-key commands can be pipelined even across compatible shard routing, but one multi-key command/script or transaction has separate deployment-specific placement requirements. In upstream Redis Cluster, key-based multi-key operations require the same hash slot, subject to command/version constraints; Redis Software supports specific multi-key behavior depending on deployment. Do not assume cross-shard atomicity, rollback or allowed multi-key operation. Treat results across groups as potentially partial and check each node/operation's confirmed outcome.

------------------------------------------------------------------------

# Part 24 --- Hash Tags

## 32. Cluster Placement

Where Redis Cluster-style hash tags are applicable:

``` text
user:{1001}:profile
user:{1001}:settings
```

can influence slot placement.

Use intentionally for operations that require compatible placement.

Do not concentrate unrelated workload onto one slot merely for
convenience.

Upstream Redis Cluster uses 16,384 slots and hashes the first nonempty brace substring according to its exact hash-tag rules; the shown pair has the same tag. Slot placement is not authorization/isolation; include tenant scoping and approved naming. A shard may own many slots and multiple hot slots can share a shard. Validate actual proxy hashing/slot routing before using tags. Avoid a single global tag or indiscriminate batch grouping.

------------------------------------------------------------------------

# Part 25 --- Connection Pools

## 33. Client Connections

A regular pipeline holds a connection while sending/draining; WATCH transactions can pin connections. Do not share a pipeline object among workers. Bound per-process/per-node pools, wait/acquisition and socket timeouts, concurrent batches, reconnection rate and overall queue/item deadline; pool exhaustion must propagate admission pressure rather than spawn more connections. A cluster pipeline may use several node connections; measure total and per-node pools. Verify no hidden retry/reconnect replays unsafe batches.

------------------------------------------------------------------------

# Part 26 --- Network Bandwidth

## 34. Faster Command Submission Can Expose Network Limits

After pipelining:

``` text
Redis CPU may remain healthy
network may become bottleneck
```

Measure:

``` text
bytes/sec
packet behavior
client throughput
response sizes
```

Measure both directions of the link and node/proxy/client network paths. Consider payload plus framing/TLS and transfer delay at sustainable throughput, not only nominal interface speed. Limit aggregate response bytes and active batches; use compression only with measured CPU/size/latency tradeoffs and valid data encoding.

------------------------------------------------------------------------

# Part 27 --- Client CPU

## 35. Response Processing

A large pipeline can return many responses at once.

Client work may include:

``` text
parsing
deserialization
object allocation
business processing
```

Measure client CPU and memory, not only Redis.

A synchronous pipeline accumulates replies before returning; deserializing may create multiple copies. Monitor RSS, managed heap, GC/pause, parse time, object retention and queue high-water, not just encoded lengths. Avoid storing all benchmark replies; verify bounded batch, aggregate and discard results.

------------------------------------------------------------------------

# Part 28 --- Observability

## 36. Application Metrics

Record batch attempts/completed/error/unknown, logical commands attempted vs verified success/miss/server error/unknown/not dispatched, counts by operation category, queue depth/age and rejects, pool wait, formation time, send-to-reply and end-to-end duration, request/reply estimated and observed bytes, retries including SDK, parse time and client RSS/heap. Use bounded labels (workload, command group, region); never raw keys, payloads or secret-bearing exception strings. Count ambiguous results separately and preserve sanitized operation IDs for reconciliation.

------------------------------------------------------------------------

## 37. Redis Metrics

Correlate per-shard/role Redis operations, CPU, latency/commandstats, memory, evictions, connections/buffers, network, replication backlog/lag, persistence and error/disconnections with the canary. `INFO` fields and aggregation depend on product/version; counter deltas need matching identity/window, no resets, no double counting. SLOWLOG execution latency excludes network/server-client transfer; inspect scoped redacted samples only under approval, and do not treat `usec_per_call` as p99 or application latency. Check Redis Software observability metrics for the deployment.

------------------------------------------------------------------------

## 38. Batch Histograms

Histogram command count, estimated/actual encoded and logical reply bytes, batch formation/wait and full-batch observation separately from request end-to-end latency. State sample size, time window, workload mix, quantile method, successes/errors and path. Do not average percentiles across trials/shards; merge raw compatible histograms or use recorded samples. Few batches cannot establish a stable P95/P99 (p99 with 2 batches is just the maximum by nearest rank).

------------------------------------------------------------------------

# Part 29 --- Benchmark Design

## 39. Compare Like With Like

Compare same dataset/value size, key distribution, logical command/output and validation semantics, exact SDK/configuration including retries/transaction flag, TLS/network/endpoint/topology, connection/pool and offered concurrency. Change batching alone; track logical completed/attempted counts, misses/errors/timeouts and result correctness. Run representative mixed and skewed workloads in separate approved staging; report load model (closed-loop single worker vs offered-rate/open-loop), warm-up, measurement window, throughput and end-to-end latency including queue. Closed-loop tests can hide queue buildup during stalls. No production stress by default.

------------------------------------------------------------------------

# Part 30 --- Warm-Up

## 40. Avoid First-Run Bias

Establish approved connections and verify known bounded dataset before measuring. Warm runtime/parser and transport with a separately accounted small warm-up; use repeated trials, varied/reproducible order to reduce drift, identify cold/warm results, measure over meaningful time/sample sizes, ensure same data remains eligible and measure competing load. Do not silently count expired/missing keys as successful benchmark GETs. Report incomplete runs rather than fabricating values.

------------------------------------------------------------------------

# Part 31 --- Percentiles

## 41. Do Not Report Only Average

Use a documented quantile algorithm: nearest rank selects sorted element `ceil(p*n)-1` for 0<p<=1 (zero-based index); reject empty/nonfinite samples. Report sample size, p50/p95/p99/max for comparable metric windows and confirmed useful throughput, attempts, failures and unknowns. Small smoke-run batch percentiles are descriptive order statistics, not stable production latency estimates. Include queue/formation wait and actual user request latency in the production performance gate, not just per-batch completion.

------------------------------------------------------------------------

# Part 32 --- Hands-On Lab

## 42. Objectives

Required: offline timing model, count/request/reply-byte planner, nearest-rank calculation, queue admission model and mock pipeline outcomes/cleanup tests. Optional live: 32 uniquely owned synthetic 256-byte keys, bounded NX TTL writes, 8 warm-up GETs, one mixed read-only wrong-type test, 3 trials of 32 reads at batch sizes 1/4/8/16 (384 measured GETs total). One worker only, request/reply estimates <=8 KiB per batch, count <=16, short bounded lifetime and soft 30s run budget (not hard network cancellation). No actual stress, source load, large-value bursts, connection disruption, hot-key/failover or Redis resource-pressure tests; those are separate approved staging acceptance.

------------------------------------------------------------------------

## 43. Prerequisites

Python 3.10+ for the offline model/tests. Optional live requires approved exclusive disposable Redis Software database, verified TLS CA and hostname, endpoint identity/primary routing, scoped data-plane account (PING, SET with NX EX, GET, LLEN, UNLINK, EXISTS), documented supported SDK and effective no-automatic-retry policy, and Chapter 11's unchanged `ttl_connection.py` interactive connector. Use only the approved run-specific disposable namespace, not a shared DB. Confirm client and database version; no plaintext/password in environment/command line, guessed endpoint, persistent write, unbounded pipeline, or cluster stress. Stop on error or budget breach. Socket timeouts and connection behavior can overrun the soft application deadline; separate live performance and topology acceptance are mandatory before rollout.

------------------------------------------------------------------------

# Part 33 --- Benchmark Script

## 44. Create `chapter21_pipeline_lab.py`

Save as `chapter21_pipeline_lab.py`. Dependency-free: models fixed communication delay plus serial work, exact nominal RESP2 request sizes for byte arguments, and estimated reply bounds. It does not model actual Redis, kernel/TLS, socket packetization, parsing, CPU/allocator, shard routing, network transfer, retries, concurrency or queueing latency. Each command carries a reply estimate/max from the known synthetic workload; the planner rejects a single command that exceeds a cap and yields only nonempty bounded batches. The generator may already have yielded earlier batches when a later command is oversized: it is not all-input atomic validation. In production add bounds on real input/object sizes, admission, batch formation time, pending builders, worker failure and deadline; do not assume a server-side hard reply cap from a client estimate. All queue arrivals are synthetic whole batches, drained first per tick, with rejection observable and no automatic retry.

```python
"""Dependency-free batch planner and illustrative timing/queue model."""
from dataclasses import dataclass
from math import ceil, isfinite


@dataclass(frozen=True)
class Command:
    args: tuple[bytes, ...]
    max_reply: int  # estimated upper bound for this workload, RESP bytes

    def __post_init__(self):
        if (type(self.args) is not tuple or not self.args
                or any(type(a) is not bytes for a in self.args)
                or type(self.max_reply) is not int or self.max_reply <= 0):
            raise ValueError("invalid command or reply budget")

    @property
    def request_bytes(self):
        # RESP2 array of bulk strings: *n CRLF, then $len CRLF data CRLF.
        return (len(str(len(self.args))) + 3
                + sum(bulk_bytes(len(a)) for a in self.args))


def bulk_bytes(size):
    if type(size) is not int or size < 0:
        raise ValueError("invalid bulk size")
    return size + len(str(size)) + 5


@dataclass(frozen=True)
class Caps:
    count: int
    request_bytes: int
    reply_bytes: int

    def __post_init__(self):
        if any(type(x) is not int or x <= 0
               for x in (self.count, self.request_bytes, self.reply_bytes)):
            raise ValueError("positive integer caps required")


def batches(commands, caps):
    """Lazy planner; earlier batches may already have been consumed on error."""
    current = []
    request = reply = 0
    for c in commands:
        n, m = c.request_bytes, c.max_reply
        if n > caps.request_bytes or m > caps.reply_bytes:
            raise ValueError("single command exceeds budget")
        if (len(current) == caps.count or request+n > caps.request_bytes
                or reply+m > caps.reply_bytes):
            yield tuple(current)
            current = []
            request = reply = 0
        current.append(c)
        request += n
        reply += m
    if current:
        yield tuple(current)


def ideal_seconds(commands, batch_size, rtt_ms, work_ms):
    """Sequential batches, fixed delay per batch, serial work, no transfer cost."""
    if (type(commands) is not int or commands <= 0
            or type(batch_size) is not int or batch_size <= 0
            or not isfinite(rtt_ms) or not isfinite(work_ms)
            or rtt_ms < 0 or work_ms < 0):
        raise ValueError("invalid model inputs")
    trips = (commands + batch_size - 1) // batch_size
    return (trips*rtt_ms + commands*work_ms) / 1000


def nearest_rank(values, p):
    if not 0 < p <= 1 or not values or any(not isfinite(x) or x < 0 for x in values):
        raise ValueError("invalid percentile input")
    return sorted(values)[ceil(p*len(values))-1]


@dataclass(frozen=True)
class QueueResult:
    offered: int
    completed: int
    rejected: int
    pending: int
    high_water: int


def queue_model(arrivals, *, capacity, drain):
    """Each tick drains first, then admits or rejects whole synthetic batches."""
    if (type(capacity) is not int or type(drain) is not int
            or capacity <= 0 or drain <= 0):
        raise ValueError("invalid queue budget")
    pending = offered = completed = rejected = high = 0
    for n in arrivals:
        if type(n) is not int or n < 0:
            raise ValueError("invalid arrivals")
        served = min(drain, pending)
        completed += served
        pending -= served
        admitted = min(n, capacity-pending)
        offered += n
        rejected += n-admitted
        pending += admitted
        high = max(high, pending)
    return QueueResult(offered, completed, rejected, pending, high)


def main():
    for b in (1, 10, 50, 100, 500):
        t = ideal_seconds(1000, b, 1.0, 0.02)
        print(f"batch={b:3d} ideal_s={t:.3f} ideal_ops/s={1000/t:.1f}")
    commands = [Command((b"GET", f"k{i:03d}".encode()), bulk_bytes(256))
                for i in range(12)]
    sizes = [len(b) for b in batches(commands, Caps(10, 1024, 1024))]
    print("reply-budget-limited batch sizes:", sizes)
    print("queue:", queue_model([8]*5 + [0]*3, capacity=10, drain=3))


if __name__ == "__main__":
    main()
```

Optional live smoke runner: save as `chapter21_live.py` in the same folder with the Chapter 11 verified TLS connector. Uses a standard synchronous redis-py client, explicit transaction=False, no automatic replay, `execute(raise_on_error=False)` and exact count/type/value checks. Every fully correlated server error is distinct from the known reply and UNKNOWN; on transport exception, missing/malformed response count or unexpected reply the lab stops. Server error does not universally prove no mutation; conservatively isolate unknown creates. The NX write pipeline tracks only confirmed True ownership, never deletes collision/ambiguous keys, and verifies exact UNLINK/absence on confirmed keys. The short relative TTL is only synthetic disposal protection; not a source freshness policy. This runner is intentionally tiny, with known smaller responses and one worker, not production benchmark or general-purpose executor. Avoid logging raw exceptions, key names or payloads.

```python
"""Optional bounded smoke benchmark in approved exclusive disposable Redis DB."""
from dataclasses import dataclass
from random import Random
from time import monotonic, perf_counter
from uuid import uuid4
from chapter21_pipeline_lab import Command, Caps, batches, bulk_bytes, nearest_rank

COUNT = 32
VALUE = b"x" * 256
# Conservative estimates for this known tiny synthetic dataset only.
CAPS = Caps(16, 8192, 8192)
SOFT_SECONDS = 30


@dataclass(frozen=True)
class Outcome:
    kind: str
    value: object = None


def execute_batch(client, batch, response_error):
    """Standalone/proxy redis-py, verified no automatic retry, nontransactional."""
    if (not batch or len(batch) > CAPS.count
            or sum(c.request_bytes for c in batch) > CAPS.request_bytes
            or sum(c.max_reply for c in batch) > CAPS.reply_bytes):
        raise ValueError("invalid batch budget")
    try:
        with client.pipeline(transaction=False) as pipe:
            for command in batch:
                pipe.execute_command(command.args[0].decode("ascii"), *command.args[1:])
            responses = pipe.execute(raise_on_error=False)
    except Exception:
        # No reply vector is available. Do not assume zero commands executed.
        return [Outcome("UNKNOWN") for _ in batch]
    if type(responses) is not list or len(responses) != len(batch):
        return [Outcome("UNKNOWN") for _ in batch]
    return [
        Outcome("SERVER_ERROR") if isinstance(reply, response_error) else
        Outcome("UNKNOWN") if isinstance(reply, Exception) else
        Outcome("REPLY", reply)
        for reply in responses
    ]


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def run(client, response_error):
    prefix = f"tutorial:chapter21:{uuid4().hex}:".encode()
    keys = [prefix + str(i).encode() for i in range(COUNT)]
    owned = []
    uncertain_create = False
    start = monotonic()
    rows = []

    def budget():
        # Soft application budget; an ongoing socket call can overrun it.
        require(monotonic()-start < SOFT_SECONDS, "soft time budget exceeded")

    def get_command(key):
        return Command((b"GET", key), bulk_bytes(len(VALUE)))

    try:
        writes = [Command((b"SET", key, VALUE, b"NX", b"EX",
                           str(120 + i % 16).encode()), 64)
                  for i, key in enumerate(keys)]
        write_start = perf_counter()
        for batch in batches(writes, CAPS):
            budget()
            # Until all replies are classified, every unconfirmed write is uncertain.
            uncertain_create = True
            outcomes = execute_batch(client, batch, response_error)
            issue = ambiguous = False
            for command, result in zip(batch, outcomes):
                if result.kind == "REPLY" and result.value is True:
                    owned.append(command.args[1])
                elif result.kind == "REPLY" and (result.value is None
                                                or result.value is False):
                    issue = True  # NX collision; not owned and never deleted
                else:
                    issue = ambiguous = True
            uncertain_create = ambiguous
            require(not issue, "write batch incomplete; no replay")
        rows.append({"stage": "create", "confirmed": len(owned),
                     "seconds": perf_counter()-write_start})

        # Warm the identical connection/path and verify data before timing.
        for key in keys[:8]:
            budget()
            require(client.get(key) == VALUE, "warm-up missing or wrong value")
        # Intentionally issue one wrong-type read (LLEN against a string).
        mixed = (get_command(keys[0]), Command((b"LLEN", keys[0]), 256),
                 get_command(keys[1]))
        budget()
        results = execute_batch(client, mixed, response_error)
        require([r.kind for r in results] == ["REPLY", "SERVER_ERROR", "REPLY"]
                and results[0].value == VALUE and results[2].value == VALUE,
                "mixed command outcome not verified")
        rng = Random(21)
        for trial in range(3):
            order = [1, 4, 8, 16]
            rng.shuffle(order)
            for size in order:
                durations = []
                run_start = perf_counter()
                for batch in batches((get_command(k) for k in keys),
                                     Caps(size, CAPS.request_bytes, CAPS.reply_bytes)):
                    budget()
                    t = perf_counter()
                    if size == 1:
                        # Direct single GET baseline, not a transactional pipeline.
                        require(client.get(batch[0].args[1]) == VALUE, "bad GET reply")
                    else:
                        replies = execute_batch(client, batch, response_error)
                        require(all(x.kind == "REPLY" and x.value == VALUE
                                    for x in replies), "invalid pipeline responses")
                    durations.append(perf_counter()-t)
                elapsed = perf_counter()-run_start
                require(elapsed > 0, "invalid timer")
                rows.append({"trial": trial+1, "batch": size,
                             "verified_gets": COUNT, "seconds": elapsed,
                             "ops_per_sec": COUNT/elapsed, "batches": len(durations),
                             "batch_p50_s": nearest_rank(durations, .50),
                             "batch_p95_s": nearest_rank(durations, .95),
                             "batch_p99_s": nearest_rank(durations, .99)})
    finally:
        failures = 0
        for key in owned:
            try:
                if client.unlink(key) not in (0, 1) or client.exists(key) != 0:
                    failures += 1
            except Exception:
                failures += 1
        if uncertain_create or failures:
            raise RuntimeError("unknown create/cleanup; isolate disposable DB for owner")
    return rows


if __name__ == "__main__":
    from redis.exceptions import ResponseError
    from ttl_connection import connect_approved
    try:
        client = connect_approved("DISPOSABLE PIPELINE LAB")
        try:
            for row in run(client, ResponseError):
                print(row)
        finally:
            client.close()
    except Exception:
        # Do not print raw SDK exception text (may contain command arguments).
        raise SystemExit("Lab failed/incomplete; stop and review sanitized evidence. "
                         "If create/cleanup is uncertain, isolate disposable DB.") from None
```

------------------------------------------------------------------------

# Part 34 --- Run Benchmark

## 45. Execute

Required offline run:

```bash
python chapter21_pipeline_lab.py
```

Verified Python 3.12 output (analytical/synthetic results, not measured Redis latency):

```text
batch=  1 ideal_s=1.020 ideal_ops/s=980.4
batch= 10 ideal_s=0.120 ideal_ops/s=8333.3
batch= 50 ideal_s=0.040 ideal_ops/s=25000.0
batch=100 ideal_s=0.030 ideal_ops/s=33333.3
batch=500 ideal_s=0.022 ideal_ops/s=45454.5
reply-budget-limited batch sizes: [3, 3, 3, 3]
queue: QueueResult(offered=40, completed=21, rejected=18, pending=1, high_water=10)
```

Only after meeting section 43 prerequisites, run the optional small live smoke procedure:

```bash
python chapter21_live.py
```

It emits the confirmed create count/time, and 12 measurement rows (3 trials with 4 choices, confirmed GETs, whole-run elapsed, useful ops/s, per-batch sample count, nearest-rank p50/p95/p99). A nonzero exit, unverified reply, timeout or ambiguous cleanup invalidates the run. No live output is claimed by this review.

------------------------------------------------------------------------

# Part 35 --- Interpret Results

## 46. Compare

The analytical table illustrates diminishing ideal benefit; with 1,000 commands, size 500 uses two fixed delays (2ms) plus 20ms of work, not a 500x speedup. In the optional live smoke, compare each trial's equivalent GET results and sample counts; reject runs with misses/wrong values or errors. Very few batch samples make upper quantiles maxima; no production claim. A real benchmark selects the smallest size and concurrency meeting agreed confirmed-throughput and request P99 targets within measured RSS, network, shard/connection and source headroom. Test larger sizes only as a separately admitted staging activity.

------------------------------------------------------------------------

# Part 36 --- Write Pipeline Lab

## 47. Controlled Writes

The optional runner populates 32 256-byte synthetic values through planned NX EX pipeline batches (<=16 commands/8 KiB planned request and reply). Track actual confirmed True results individually; NX rejection is not ownership. Unexpected/error/unknown outcomes stop, preserve confirmed-key ownership and isolate uncertain cleanup. Synthetic EX values 120–135s spread expiry while staying within the chosen disposal cap. Production warming must publish with version/epoch and original hard deadline, not another relative TTL or unconditional SET. No bulk source workload is induced.

------------------------------------------------------------------------

# Part 37 --- Large-Response Lab

## 48. Create Larger Values

Offline estimate only: 10 × 256 KiB = 2.5 MiB, 100 × 256 KiB = 25 MiB, 500 × 256 KiB = 125 MiB of reply payload before framing/copies; four such 500-command batches could account for 500 MiB payload alone. Do not create these large values or send these bursts in the tutorial. Validate reply oversize rejection with the planner; any authorized representative staging performance test must use explicit byte/concurrency and abort thresholds.

------------------------------------------------------------------------

# Part 38 --- Response Budget

## 49. Estimate Before Sending

Exact nominal RESP2 bulk reply framing for a string of s bytes = s + digits(s) + 5 (dollar sign, decimal length, two CRLFs). A nil bulk reply differs; application-decoded representation and RESP3/errors may have different size. The known 256-byte string gives 264 protocol bytes, so a 1,024-byte reply budget admits three, not four. Sum heterogeneous bounds plus allowance for response/error framing, and account for TCP/TLS, objects and copies separately. A request array has its array header plus bulk-string framing per argument; the model compares length with explicit serialization in tests. Byte estimates do not enforce unknown server response size; reject unknown cardinality or redesign.

------------------------------------------------------------------------

# Part 39 --- Partial Error Lab

## 50. Mixed Commands

The optional mixed nontransactional pipeline uses GET on a confirmed string key, LLEN on that same string (expected WRONGTYPE), then another confirmed GET. LLEN is read-only, so no mistaken write to a missing key. Verify three mapped results: REPLY exact synthetic value, SERVER_ERROR, REPLY exact value. A full reply vector is required and no exception dump; failure is incomplete, not success. The mock tests cover this path and partial/malformed/unknown responses. Actual Redis/python ResponseError behavior remains a separate check.

------------------------------------------------------------------------

# Part 40 --- Retry Safety Lab

## 51. Compare Operations

Tabletop: a client sends a SET replacement or INCR and its connection times out. Both may have executed. An identical SET may clobber a newer version or reset/remove TTL; INCR may increment again. Choose atomic version/epoch/operation-ID semantics and a reconciliation procedure before retry. No live INCR or deliberately disconnected writes in the lab. Verify the mock classifier marks an ambiguous dispatch UNKNOWN and never resubmits the batch.

------------------------------------------------------------------------

# Part 41 --- Backpressure Lab

## 52. Bounded Queue Concept

Offline queue model: producers offer whole bounded batches, a consumer drains up to 3 per tick before arrivals, cap 10 pending. Offer 8 per tick for five ticks then 0 for three ticks; output offered 40 = completed 21 + rejected 18 + pending 1, high-water 10. Rejected batches are not silently discarded or retried; in production propagate rejection/admission deadlines to producer and record accepted/pending/unknown work. Queue capacity alone is insufficient unless each item has byte/command bounds and active workers/builders are bounded.

------------------------------------------------------------------------

## 53. Python Skeleton

The lazy planner and synchronous smoke runner intentionally avoid unmanaged worker threads. For a production design use a bounded queue of already size-checked immutable batches, bounded workers (one fresh pipeline per worker/batch), timed admission, a shared cancellation/error signal, and a sentinel/drain policy that distinguishes unstarted work from dispatched unknown writes. A failed worker must not leave the producer blocked forever; propagate failure, stop admission, release queue resources, finish or reconcile in-flight work and join within an agreed shutdown deadline. A real implementation must account for socket calls overrunning application deadlines and supervise worker liveness. The synthetic model demonstrates conservation and high-water limits, not thread or real queue correctness.

------------------------------------------------------------------------

# Part 42 --- Cluster-Aware Lab Review

## 54. Questions

Before enabling large pipelines in a sharded environment:

``` text
Does the client support cluster-aware pipelines?
How are commands grouped by shard?
How many connections are used?
How are redirects handled?
What happens on topology change?
How are partial failures returned?
```

Test with the exact production client/version.

Test regular Redis Software proxy vs OSS Cluster API specifically, per-node connection use/caps, key placement, full ordered result vector, redirect/retry/no-replay policy and topology changes. Same-slot vs multi-node execution, failover and partial errors require actual deployed cluster tests. Inspect the documented SDK version rather than treating this standalone runner as cluster-aware.

------------------------------------------------------------------------

# Part 43 --- Failure Injection

## 55. Failure 1 --- Oversized Batch

Offline: use a single Command whose estimated response exceeds the cap; planner must reject it. Generate mixed small commands and verify every nonempty batch respects count, request and reply ceilings and preserves input order. This tests planning only, not measured RSS or Redis saturation.

------------------------------------------------------------------------

## 56. Failure 2 --- Large Responses

Offline: calculate nominal reply frame size and total for 256 KiB examples in sections 48–49; simulate heterogeneous response estimates. Actual wire bytes, allocator/GC, Redis output buffers and network under realistic heavy tails require separate authorized staging measurements. Do not generate live bursts.

------------------------------------------------------------------------

## 57. Failure 3 --- Redis Latency

Tabletop: increase the fixed delay/work in the analytical model and compare; the queue model illustrates admission pressure, not actual network/server latency. Actual injected delay/load, backlog and p99 effects need separate isolated test approval, with stop thresholds and source/Redis headroom.

------------------------------------------------------------------------

## 58. Failure 4 --- Connection Failure

Mock: simulate an exception after two synthetic NX writes were applied; all results in the affected replyless batch are UNKNOWN. Confirm zero ambiguous keys deleted, no automatic resubmit, and isolate disposable DB; previously confirmed keys may be cleaned. Actual connection interruption, client retries, ambiguous EXEC and server state verification remain distinct staging tests.

------------------------------------------------------------------------

## 59. Failure 5 --- Command Error

Mock and optional read-only mixed pipeline: two correct GETs surround an expected LLEN wrong-type error. Verify positional outcomes and expected bytes. A server error is not equivalent to unknown transport outcome or blanket transaction rollback. Default raise-on-error may hide the vector; check exact client behavior.

------------------------------------------------------------------------

## 60. Failure 6 --- Retry Storm

Tabletop: failed batch attempts plus immediate retry can amplify load and duplicate non-idempotent work. Simulate rejecting unknowns instead of resubmitting, and design bounded retry only for proven-safe operations with deadline/admission, exponential backoff/jitter and circuit breaker. No actual retry storm is generated.

------------------------------------------------------------------------

## 61. Failure 7 --- Unbounded Producer

Offline: queue model offered/completed/rejected/pending conservation and high-water <= capacity, including 1,000 seeded random scenarios. A real producer/worker shutdown/failure and dynamic byte queue require staging acceptance. Stop admission when workers fail; do not let an unbounded upstream list defeat the queue cap.

------------------------------------------------------------------------

## 62. Failure 8 --- Hot-Key Pipeline

Tabletop: concentrate known commands on one key/shard and budget per-key/shard/global work; submission optimization cannot undo skew. Use Chapter 18 safe diagnostic techniques. No actual hot-key traffic, stress or reshards.

------------------------------------------------------------------------

## 63. Failure 9 --- Bulk Write Memory Pressure

Tabletop: estimate write and reply bytes, replicas/persistence, eviction/output buffers, client memory and data growth. The optional lab writes only 32 short-lived 256-byte values; actual memory pressure, eviction/noeviction errors, saturation and failover need a separately approved bounded test, stop limits and rollback.

------------------------------------------------------------------------

## 64. Failure 10 --- Synchronized TTL

Tabletop/offline: compare planned deadline cohorts in Chapter 19 and apply subtractive jitter within source freshness limits. The live smoke's synthetic expiry ages vary 120–135s without performance measurement of expiration. No synchronized-expiry storm is created.

------------------------------------------------------------------------

# Part 44 --- Troubleshooting

## 65. Pipeline Slower Than Expected

Check:

``` text
RTT
batch size
command cost
payload size
Redis CPU
network
client CPU
connection pool
serialization
```

Compare end-to-end and full-batch duration separately, queue age/pool wait, actual successful work vs attempted commands, request/reply distributions, routing and retries. Use aligned counter windows; verify original workload and SDK config before concluding pipelining caused the issue.

------------------------------------------------------------------------

## 66. Throughput High but P99 Worse

Likely tradeoff:

``` text
larger batches
 -> more throughput
 -> longer batch completion
```

Reduce batch size or concurrency and remeasure.

Check formation delay, slow/shard fan-out tail, response parsing/GC, queue wait and per-command/user p99; batch p99 is not service p99. If error/latency stop thresholds are crossed, pause or canary rollback and validate useful throughput, not submission rate.

------------------------------------------------------------------------

## 67. Client Memory High

Check:

``` text
pipeline size
response size
concurrent pipelines
queued batches
deserialization
```

Inspect pending object bytes, active node-batch count, kernel/TLS/parser copies, result retention and high-water marks; estimate vs actual RSS. Do not raise limits or dilute metrics to hide growth. Apply upstream rejection and controlled draining; reconcile unknown writes.

------------------------------------------------------------------------

## 68. Redis CPU High After Pipeline Deployment

Pipelining may have removed the network bottleneck and exposed Redis
processing capacity.

Check:

``` text
ops/sec increase
command mix
hot keys
expensive commands
```

Correlate changed command mix and confirmed operations, per-shard CPU/saturation, output and replication/persistence costs. SLOWLOG does not include network and application waiting. Reduce admitted traffic first; scale only after skew/workload analysis.

------------------------------------------------------------------------

## 69. Network Saturated

Check:

``` text
response bytes
large GETs
pipeline concurrency
client count
```

Do not solve network saturation by increasing pipeline size.

Check both directions and external path/TLS/client parsing; larger batches can worsen bursts. Reduce reply-size/cardinality and concurrency, apply bounded pacing and validate recovery against source/service limits.

------------------------------------------------------------------------

## 70. Partial Batch Errors

Inspect:

``` text
individual responses
command type
key type
timeouts
connection state
client behavior
```

Inspect exact mapping, individual success semantics, SDK retry and error type; no full-vector inference after lost replies. Distinguish missing value, NX rejection, server error (effect depends on command) and UNKNOWN. Stop and reconcile uncertain writes; use sanitized IDs not raw exceptions/payloads.

------------------------------------------------------------------------

## 71. Duplicate Writes After Retry

Investigate ambiguous completion of non-idempotent operations.

Do not blindly retry `INCR`-like operations after uncertain network
failure without a correctness strategy.

Review built-in retries and cluster redirects in addition to application loops. Do not assume repeating the same SET is safe under new versions/relative expiry. Fence by scope/epoch/operation ID or use authoritative reconciliation; preserve confirmed vs unknown batch state.

------------------------------------------------------------------------

## 72. Cluster Pipeline Problems

Check:

``` text
client cluster support
slot routing
topology refresh
redirect handling
cross-slot assumptions
per-shard latency
```

Verify deployed proxy/OSS Cluster API, SDK version, node-specific error/redirect handling, original result ordering and actual per-node concurrent calls. Never infer atomic cross-shard success from a returned pipeline result list.

------------------------------------------------------------------------

# Part 45 --- Production Runbooks

## 73. Runbook --- Pipeline Latency Regression

``` text
1. Compare before/after batch size.
2. Measure pipeline P50/P95/P99.
3. Measure operations/sec.
4. Measure response bytes.
5. Check Redis CPU.
6. Check network.
7. Check client CPU/memory.
8. Check concurrent pipelines.
9. Reduce batch/concurrency if needed.
10. Rebenchmark.
```

Owner: application on-call with DBRE/SRE. Stop rollout or reduce size/concurrency when service p99, verified error/unknown rate, queue age, RSS, shard CPU/network/source headroom breach agreed limits. Keep ordering/deadline and retry safeguards during rollback. Recovery requires sustained end-to-end SLO, useful throughput, bounded queue and no correctness regressions on verified canary.

------------------------------------------------------------------------

## 74. Runbook --- Client Memory Growth

``` text
1. Measure process RSS/heap.
2. Measure batch size.
3. Measure average response size.
4. Count concurrent pipelines.
5. Check producer queue.
6. Bound queue.
7. Bound concurrency.
8. Reduce response/batch size.
9. Validate GC/runtime behavior.
10. Confirm memory stabilizes.
```

Apply upstream admission first, cap queue bytes and actual active node groups, drain confirmed work, stop and reconcile unknown writes if required. Inspect parser/serialization copies, heap/GC and kernel buffers; do not raise Redis client/output limits as a fix without capacity review. Resume only when measured high-water and service/error SLO remain within approved budgets.

------------------------------------------------------------------------

## 75. Runbook --- Pipeline Error Spike

``` text
1. Capture exact errors.
2. Determine command-level vs. connection-level failure.
3. Identify affected batch.
4. Classify commands as idempotent/non-idempotent.
5. Stop blind retries.
6. Apply bounded retry only where safe.
7. Check Redis/network health.
8. Validate client behavior.
9. Replay safely if required.
10. Confirm error rate recovers.
```

Stop unsafe writes and disable ambiguous automatic replay; preserve sanitized command position/operation ID, prior confirmed outcomes and unknowns. A server error may have command-specific effects. Reconcile unknown writes through authoritative version/operation-ID policy, not by reissuing the whole batch. Coordinate application, source owner and DBRE/SRE; resume through bounded canary after confirmed correctness and error recovery.

------------------------------------------------------------------------

## 76. Runbook --- Redis Saturation After Optimization

``` text
1. Confirm ops/sec increased.
2. Check Redis CPU.
3. Check shard distribution.
4. Check hot keys.
5. Check command mix.
6. Check write/memory pressure.
7. Reduce client concurrency if required.
8. Optimize workload.
9. Scale only after skew/workload review.
10. Revalidate latency and headroom.
```

Pause bulk warming or pipeline rollout with approved source/Redis admission and stop thresholds. Correlate per-shard hotness, write/expiry/eviction, network, replication and persistence; measure useful rather than attempted throughput. Keep source freshness/version constraints during rollback; restore admission gradually after latency, errors, memory and source headroom recover.

------------------------------------------------------------------------

## 77. Runbook --- Cluster Pipeline Failure

``` text
1. Identify client/version.
2. Check topology state.
3. Check slot routing.
4. Check redirects/errors.
5. Identify affected shards.
6. Check per-shard latency.
7. Verify cross-slot assumptions.
8. Reduce batch blast radius.
9. Recover/retry only safe commands.
10. Validate topology-aware behavior.
```

Stop uncertain cross-node writes, assess topology/redirect and replica lag, classify known/unknown results per node and scope. Reconcile via authoritative guard/version/operation ID with no blanket replays; topology change may invalidate assumptions. Reopen gradually only after verified supported SDK/topology behavior, consistent routing, healthy per-node budgets and correct outcome handling.

------------------------------------------------------------------------

# Part 46 --- Pipeline Design Template

## 78. Fields

``` text
Service:
Redis database:
Client library/version:
Cluster-aware client?:
Operation:
Read/write/mixed:
Average command payload:
Average response size:
P95 response size:
Sequential RTT:
Current batch size:
Target batch size:
Concurrent pipelines:
Queue bound:
Timeout:
Retry policy:
Idempotent?:
Expected ops/sec:
Latency target:
Redis CPU headroom:
Network headroom:
Client memory headroom:
Owner:
```

Additional fields: target logical operation semantics (transaction or not), count/request/reply/cardinality/command-cost caps, decoded memory estimate and measured RSS, per-node/pool/queue/formation/admission/item deadline, expected maximum concurrent builders and active node groups, upstream rejection/shutdown handling, effective SDK retry/redirect settings, source revision/epoch/operation-ID and original hard deadline, unknown-reconciliation owner/checkpoint, correctness checks, staged thresholds, rollback and source/DBRE/application owners.

------------------------------------------------------------------------

# Part 47 --- Benchmark Record

## 79. Template

``` text
Environment:
Date:
Client:
Redis version:
Topology:
Network location:
Dataset:
Command:
Payload size:
Response size:

Batch | Concurrency | Ops/sec | P50 | P95 | P99 | Errors | Client RSS
------|-------------|---------|-----|-----|-----|--------|-----------
1     | ...         | ...     | ... | ... | ... | ...    | ...
10    | ...         | ...     | ... | ... | ... | ...    | ...
50    | ...         | ...     | ... | ... | ... | ...    | ...
100   | ...         | ...     | ... | ... | ... | ...    | ...
500   | ...         | ...     | ... | ... | ... | ...    | ...
```

Record Redis CPU/network alongside this table.

Record warm/cold phases, exact dataset eligibility/confirmed responses, trial order and count, offered vs verified useful throughput, error/miss/unknown/retry counts and actual byte distributions, queue/pool wait, batch vs request p50/p95/p99 and sample size/method. Report resource scope per shard/client/role and timed window, RSS high-water, network, CPU/persistence/replication and headroom. A small smoke benchmark is not a production p99 or capacity qualification; use repeated representative staging trials with realistic offered load and stop rules. Do not average percentiles across runs.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 80. Pipeline Engineering

-   [ ] Sequential baseline measured.
-   [ ] RTT understood.
-   [ ] Production client/version documented.
-   [ ] Transactional vs. non-transactional pipeline behavior verified.
-   [ ] Batch-size benchmark completed.
-   [ ] P50/P95/P99 measured.
-   [ ] Response-size distribution measured.
-   [ ] Client memory measured.
-   [ ] Redis CPU measured.
-   [ ] Network throughput measured.
-   [ ] Pipeline concurrency bounded.
-   [ ] Producer queue bounded.
-   [ ] Backpressure tested.
-   [ ] Command-level error handling tested.
-   [ ] Connection-failure ambiguity tested.
-   [ ] Retry safety documented.
-   [ ] Non-idempotent operations identified.
-   [ ] Cluster-aware behavior tested where applicable.
-   [ ] Hot-key impact reviewed.
-   [ ] Memory-pressure impact reviewed.
-   [ ] TTL distribution reviewed for bulk writes.
-   [ ] Production runbooks validated.

-   [ ] Request and reply byte/cost/cardinality caps and batch formation deadline validated; per-node pool/concurrency and pending-builder/queue byte bounds enforced.
-   [ ] Verified useful results vs missed/wrong/error/unknown and exact client internal retry policy; unknown writes reconciled safely under version/operation-ID semantics.
-   [ ] Actual cluster/reshard/failover, connection disruption, worker failure/shutdown, large replies, realistic mixed/skewed load, source/TTL/recovery and sustained end-to-end SLO accepted in approved staging.
-   [ ] Canary/stop thresholds, rollback and owner sign-off recorded.

These boxes are deployment gates; offline and mock validation does not mark live results complete.

------------------------------------------------------------------------

# Knowledge Validation

## 81. Questions

You should be able to answer:

1.  What is Redis round-trip time?
2.  Why can sequential commands be slow even when Redis commands are
    fast?
3.  What is pipelining?
4.  What is batching?
5.  Why use bounded batches?
6.  Why is there no universal optimal pipeline size?
7.  How can pipeline size affect throughput?
8.  How can pipeline size affect latency?
9.  Why does response size matter?
10. Does pipelining make expensive commands cheap?
11. Does pipelining solve hot keys?
12. How can write pipelines increase memory pressure?
13. Why should bulk pipeline writes use TTL jitter?
14. What is backpressure?
15. Why bound in-flight pipelines?
16. What is retry amplification?
17. What is a partial pipeline failure?
18. Why can connection failure create unknown outcomes even when the client reports failure?
19. Why is repeating SET not always idempotent across TTL, concurrency and ordering?
20. Why is `INCR` risky to blindly retry?
21. How is a pipeline different from a transaction?
22. What redis-py pipeline behavior must be checked?
23. Why does cluster topology matter?
24. What do hash tags influence?
25. Why monitor connection pools?
26. Why can network become the next bottleneck?
27. Why can client CPU become the bottleneck?
28. Why report the sample size, quantile method and distinguish batch from operation/end-to-end latency?
29. Why can throughput improve while P99 worsens?
30. What must pass before pipelining is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 82. Lab Completion

-   [ ] Run offline timing, byte-budget and queue models and reproduce section 45 outputs.
-   [ ] Save the regression tests below as `test_chapter21.py` alongside both Python examples, and run with assertions enabled (not Python -O). No redis-py install needed for these mocks.
-   [ ] Verify no loss/reordering, oversized-command reject, encoded sizes, batch bounds, queue conservation, mixed responses and unknown write ownership behavior.
-   [ ] Complete the ten offline/tabletop scenarios and design/runbook walkthrough.
-   [ ] If approved, separately run the bounded live smoke procedure with verified TLS, record actual output, and leave failed/incomplete runs unaccepted.
-   [ ] Complete representative staging performance and actual error/recovery/cluster/resource qualification before production rollout.

```python
from chapter21_pipeline_lab import *
from chapter21_live import run, execute_batch, VALUE, COUNT
from random import Random
from math import isclose

checks = 0
def check(condition):
    global checks
    assert condition
    checks += 1

def resp(args):
    return b"*" + str(len(args)).encode() + b"\r\n" + b"".join(
        b"$"+str(len(a)).encode()+b"\r\n"+a+b"\r\n" for a in args)

check(bulk_bytes(256) == 264)
check(bulk_bytes(0) == 6)
check(ideal_seconds(1000,1,1,.02) == 1.02)
check(isclose(ideal_seconds(1000,500,1,.02),.022))
check(isclose(ideal_seconds(11,4,1,.02),.00322))
check(nearest_rank([1,2,3,4],.5)==2)
check(nearest_rank([1,2,3,4],.95)==4)
check(queue_model([8]*5+[0]*3,capacity=10,drain=3) ==
      QueueResult(40,21,18,1,10))
check(list(batches([],Caps(3,100,100)))==[])
try:
    list(batches([Command((b"GET",b"k"),1000)],Caps(3,100,100)))
except ValueError: check(True)
else: raise AssertionError("oversized single reply was accepted")

rng=Random(21)
for _ in range(1000):
    cap=Caps(rng.randint(1,16),rng.randint(140,600),rng.randint(200,1000))
    commands=[Command((b"SET",f"k{i}".encode(),b"x"*rng.randint(0,60)),
                      rng.randint(1,200)) for i in range(rng.randrange(40))]
    groups=list(batches(commands,cap))
    check([c for group in groups for c in group]==commands)
    for group in groups:
        check(0<len(group)<=cap.count)
        check(sum(c.request_bytes for c in group)<=cap.request_bytes)
        check(sum(c.max_reply for c in group)<=cap.reply_bytes)
        for c in group:
            check(c.request_bytes==len(resp(c.args)))
    for a,b in zip(groups,groups[1:]):
        check(len(a)==cap.count or
              sum(c.request_bytes for c in a)+b[0].request_bytes>cap.request_bytes or
              sum(c.max_reply for c in a)+b[0].max_reply>cap.reply_bytes)
    arrivals=[rng.randrange(15) for _ in range(30)]
    qcap=rng.randrange(1,20)
    q=queue_model(arrivals,capacity=qcap,drain=rng.randrange(1,10))
    check(q.offered==sum(arrivals))
    check(q.offered==q.completed+q.rejected+q.pending)
    check(0<=q.pending<=q.high_water<=qcap)

class ResponseError(Exception):
    pass

class FakePipe:
    def __init__(self, client):
        self.client=client
        self.commands=[]
    def __enter__(self): return self
    def __exit__(self,*exc): return False
    def execute_command(self, name, *args):
        assert type(name) is str  # redis-py callback names are text
        self.commands.append((name,args))
        return self
    def execute(self, raise_on_error):
        assert raise_on_error is False
        c=self.client
        c.executions+=1
        replies=[]
        for i,(name,args) in enumerate(self.commands):
            key=args[0]
            if name=="SET":
                assert args[2]==b"NX" and args[3]==b"EX"
                if c.mode=="collision" and i==0:
                    # An unowned key: must never be cleaned by the lab.
                    c.values[key]=b"other"; c.collision=key
                    replies.append(None)
                elif c.mode=="server-error" and i==0:
                    replies.append(ResponseError("simulated error"))
                else:
                    c.values[key]=args[1]
                    replies.append(True)
                if c.mode=="ambiguous-create" and i==1:
                    raise TimeoutError("after partial send")
            elif name=="GET":
                replies.append(c.values.get(key))
            elif name=="LLEN":
                replies.append(ResponseError("WRONGTYPE"))
            else:
                raise AssertionError(name)
            if name=="GET" and c.mode=="unknown-read":
                raise TimeoutError()
        return replies[:-1] if c.mode=="short-reply" else replies

class Fake:
    def __init__(self,mode="ok"):
        self.mode=mode
        self.values={}
        self.deleted=[]
        self.collision=None
        self.executions=0
    def pipeline(self,transaction):
        assert transaction is False
        return FakePipe(self)
    def get(self,key):
        if self.mode=="bad-get": return b"bad"
        return self.values.get(key)
    def unlink(self,key):
        if self.mode=="cleanup-failure": raise TimeoutError()
        self.deleted.append(key)
        return int(self.values.pop(key,None) is not None)
    def exists(self,key): return int(key in self.values)

f=Fake()
rows=run(f,ResponseError)
check(len(rows)==13 and rows[0]["confirmed"]==COUNT)
check(not f.values and len(f.deleted)==COUNT)
check(all(r["verified_gets"]==COUNT for r in rows[1:]))
check(all(r["batches"]==COUNT//r["batch"] for r in rows[1:]))
check(all({r["batch"] for r in rows[1:] if r["trial"]==t}=={1,4,8,16}
          for t in (1,2,3)))
for mode,remaining,deletes in [
    ("collision",1,15),("server-error",0,15),("ambiguous-create",2,0),
    ("short-reply",16,0),("bad-get",0,32),("unknown-read",0,32),
    ("cleanup-failure",32,0)
]:
    f=Fake(mode)
    try: run(f,ResponseError)
    except RuntimeError: check(True)
    else: raise AssertionError(mode)
    check(len(f.values)==remaining and len(f.deleted)==deletes)
    if f.collision: check(f.collision not in f.deleted)
f=Fake("short-reply")
out=execute_batch(f,(Command((b"GET",b"k"),64),),ResponseError)
check(out[0].kind=="UNKNOWN")
check(f.executions==1)
print(f"{checks} deterministic model/mock-client assertions passed")
```

```bash
python test_chapter21.py
```

Review evidence (2026-12-22): Python 3.12 compilation, analytical/synthetic output, and 52,877 deterministic model/mock-client assertions passed, including 1,000 randomized batch/queue scenarios. Mocks exercised successful mapped replies, known NX collision, server error, ambiguous partial write, malformed reply vector, incorrect GET, unknown read and cleanup failure; the mock explicitly requires text command names for callback dispatch. No Redis/redis-py/TLS/ACL, actual RTT or throughput, network/CPU/RSS, live pressure or mixed-error behavior, clustering/replication/failover, actual source load or concurrency/shutdown acceptance was executed. Treat live performance and deployment acceptance as pending.

------------------------------------------------------------------------

# 83. Lab Cleanup

Offline model/tests create no Redis keys. Optional runner creates at most 32 random-prefix TTL-bound synthetic keys in its exclusive approved disposable DB. Cleanup applies only to exact confirmed NX successes using individual UNLINK and absence verification; confirmed missing after expiry is allowed. A known collision is never deleted. If create or cleanup is ambiguous, stop and isolate the disposable DB for reviewed owner disposal; never replay unknown writes or infer deletion from timeout. No shared prefix scans/deletes, FLUSHDB/FLUSHALL, raw exception dumps or credential exposure. Cleanup after a failed read run is not evidence that the performance run passed.

------------------------------------------------------------------------

# 84. Key Takeaways

1.  Redis application latency includes network round trips, not only
    server command time.
2.  Sequential command loops can waste significant time waiting for
    repeated RTTs.
3.  Pipelining reduces communication overhead.
4.  Batching helps bound resource usage only with count/byte/cost/queue/deadline and active-worker caps.
5.  The largest possible pipeline is rarely the best production design.
6.  Pipeline size must account for response bytes, not just command
    count.
7.  Throughput and tail latency can move in opposite directions.
8.  Pipelining does not make expensive Redis operations cheap.
9.  Pipelining does not solve hot-key concentration.
10. Bulk write pipelines can increase memory and eviction pressure.
11. Bulk cache writes should preserve TTL-distribution strategy.
12. Backpressure prevents unbounded work accumulation.
13. Concurrent pipelines and producer queues must be bounded.
14. Known positional errors and unknown outcomes are different; confirm command semantics and reconcile ambiguity.
15. Retry safety also depends on source revision/epoch, deadline, concurrency and actual SDK retry policy.
16. Pipelining and transactions solve different problems.
17. Client-library defaults must be understood.
18. Sharded deployments require topology-aware clients and per-node budgets; do not infer cross-shard order or atomicity.
19. Performance validation must include Redis, network, and client
    resources.
20. Production readiness requires benchmarks, percentiles, bounded
    resource usage, failure testing, and runbooks.

------------------------------------------------------------------------

# 85. References

Official Redis and redis-py references reviewed 2026-12-22. Verify the exact deployed Redis Software topology, engine, SDK and connection configuration (stable redis-py documentation may describe a newer SDK than installed):

- [Pipelining](https://redis.io/docs/latest/develop/using-commands/pipelining/)
- [Transactions](https://redis.io/docs/latest/develop/using-commands/transactions/)
- [MULTI](https://redis.io/docs/latest/commands/multi/)
- [EXEC](https://redis.io/docs/latest/commands/exec/)
- [GET](https://redis.io/docs/latest/commands/get/)
- [SET](https://redis.io/docs/latest/commands/set/)
- [INCR](https://redis.io/docs/latest/commands/incr/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [MGET](https://redis.io/docs/latest/commands/mget/)
- [Client handling](https://redis.io/docs/latest/develop/reference/clients/)
- [RESP specification](https://redis.io/docs/latest/develop/reference/protocol-spec/)
- [Diagnosing latency](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/latency/)
- [Benchmarking](https://redis.io/docs/latest/operate/oss_and_stack/management/optimization/benchmarks/)
- [Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [Multi-key operations](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Key eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- [INFO](https://redis.io/docs/latest/commands/info/)
- [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/)
- [Redis Software observability](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [redis-py pipelines and transactions](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/)
- [redis-py production usage](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [redis-py advanced features / ClusterPipeline](https://redis.readthedocs.io/en/stable/advanced_features.html)
- [redis-py retry helpers](https://redis.readthedocs.io/en/stable/retry.html)
- [redis-py pipeline/client implementation](https://redis.readthedocs.io/en/stable/_modules/redis/client.html)

The timing approximation, RESP request planner, queue and smoke runner are illustrative bounded teaching tools, not server-side resource or performance predictions. Benchmark against actual representative workloads and validate command-specific outcomes. Continue with [Chapter 22](22-redis-transactions-watch-atomic-update-patterns.md).

------------------------------------------------------------------------

# Next Chapter

**[Chapter 22 --- Redis Transactions, WATCH & Atomic Update Patterns](22-redis-transactions-watch-atomic-update-patterns.md)**

Chapter 22 will go deeply into:

-   `MULTI`
-   `EXEC`
-   `DISCARD`
-   `WATCH`
-   optimistic concurrency
-   compare-and-set
-   transaction conflicts
-   retry design
-   atomicity boundaries
-   transactions vs. pipelines
-   Lua alternatives
-   cluster/shard constraints
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
