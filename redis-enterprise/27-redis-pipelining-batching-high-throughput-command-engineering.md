# Chapter 27 — Redis Pipelining, Batching & High-Throughput Command Engineering

[← Previous · 26](26-redis-connection-management-pooling-client-reliability.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 28 →](28-redis-serialization-compression-value-size-engineering.md)

Build on [Chapter 21](21-redis-pipelining-batching-round-trip-optimization.md) (round trips and bounded batch size). This chapter covers producer backpressure and throughput under load.

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 3 — Application Reliability & Command Engineering\
**Level:** Intermediate → Production Redis Throughput Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Round-trip analysis, Redis pipelining, batch sizing,
throughput/latency comparison, response buffering, memory analysis,
error handling, partial-result interpretation, transaction comparison,
cluster/shard distribution, hot-key testing, client backpressure,
benchmark methodology, failure injection, troubleshooting, runbooks, and
production acceptance

------------------------------------------------------------------------

# 1. Objective

Redis commands are often extremely fast on the server, but application
throughput can still be limited by network round trips.

A client that performs:

``` text
send command
wait for response
send next command
wait for response
```

may spend more time waiting on network latency than Redis spends
executing commands.

Pipelining and batching can reduce that overhead.

By the end, you should be able to:

-   Explain Redis round-trip cost.
-   Explain pipelining.
-   Distinguish pipelining from transactions.
-   Batch commands safely.
-   Measure throughput vs. latency.
-   Select a bounded pipeline size.
-   Understand request and response buffering.
-   Estimate pipeline memory impact.
-   Handle per-command errors.
-   Interpret partial command results.
-   Understand retry ambiguity.
-   Apply backpressure.
-   Understand cluster/shard behavior.
-   Detect hot-key and hot-shard problems.
-   Benchmark pipeline sizes correctly.
-   Inject pipeline failures.
-   Troubleshoot production incidents.
-   Build production runbooks and acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

Chapter 21 introduced bounded batches. Here the engineering decision is when to flush, how much to admit concurrently and how to tell whether the extra throughput is useful. Start with a target for verified items per second and a limit on arrival-to-result latency. A batch that misses either target needs investigation.

The offline exercise models a stream with deadlines and separate byte budgets. The optional transport test isolates command exchange. Key lookup, shard routing and production capacity require separate evidence.

------------------------------------------------------------------------

# Part 1 --- Network Round Trips

## 3. Sequential Commands

Suppose an application sends 1,000 independent commands sequentially.

Concept:

``` text
command 1 -> wait
command 2 -> wait
command 3 -> wait
...
```

Even small round-trip latency accumulates.

------------------------------------------------------------------------

# Part 2 --- Simple Latency Model

## 4. Approximation

For 1,000 sequential commands, 1 ms of round-trip delay alone contributes about one second. For a single sender with batch size B, a simple estimate is

`elapsed ≈ ceil(N / B) × fixed exchange delay + N × per-item work`.

At 1 ms per exchange and 0.05 ms per item, 1,000 items take about 1,050 ms sequentially or 70 ms in groups of 50. These are illustrative calculations. Queuing, batch formation, connection setup, transfer, parallelism and parsing can change the result.

------------------------------------------------------------------------

# Part 3 --- Pipelining

## 5. Concept

A client can send several independent commands on one connection before reading each reply. The server can begin work while more request bytes arrive. The client still has to consume each reply in order. A batch can span multiple packets and socket reads.

------------------------------------------------------------------------

# Part 4 --- Pipeline Is Not One Command

## 6. Important Distinction

A pipeline contains multiple Redis commands.

Redis still executes the commands individually.

Pipelining changes client/server communication efficiency.

------------------------------------------------------------------------

# Part 5 --- Pipeline Is Not Atomic

## 7. No Automatic Transaction

A normal non-transactional pipeline does not mean:

``` text
all commands succeed together
```

or:

``` text
no other client can interleave
```

If atomicity is required, use the appropriate Redis primitive.

------------------------------------------------------------------------

# Part 6 --- Pipeline vs. MULTI/EXEC

## 8. Different Goals

Pipelining reduces turn-taking. MULTI/EXEC serializes execution of a queued transaction without interleaving by other clients. A queue-time error can cause EXEC to abort. A runtime error in one command can coexist with other successful effects. Redis does not roll back those effects. Treat a lost EXEC reply as an unknown outcome.

------------------------------------------------------------------------

# Part 7 --- redis-py Behavior

## 9. Explicit Setting

For the ordinary synchronous redis-py Redis client, pipeline() defaults to transaction mode. Use `with client.pipeline(transaction=False) as pipe` for independent commands and call execute explicitly. Keep each pipeline within one worker. Exiting the context discards unsent work. Verify cluster client behavior separately.

------------------------------------------------------------------------

# Part 8 --- Batch Size

## 10. Core Tuning Variable

Examples:

``` text
1
10
50
100
500
1,000
5,000
```

There is no universal best pipeline size.

Measure it.

------------------------------------------------------------------------

# Part 9 --- Small Pipelines

## 11. Benefits

Smaller batches generally provide:

``` text
lower buffering
lower per-batch latency
smaller retry/failure scope
faster result availability
```

But may leave throughput on the table.

------------------------------------------------------------------------

# Part 10 --- Large Pipelines

## 12. Benefits and Costs

Larger batches may:

``` text
reduce round trips further
increase throughput
```

but can increase:

``` text
client memory
server response buffering
time before results are available
failure ambiguity
latency variance
```

------------------------------------------------------------------------

# Part 11 --- Throughput vs. Latency

## 13. Tradeoff

A batch may improve:

``` text
commands/sec
```

while worsening:

``` text
time for one item to receive its result
```

Optimize for the application objective, not only the largest throughput
number.

------------------------------------------------------------------------

# Part 12 --- Batch Fill Delay

## 14. Hidden Latency

The first item waits while later arrivals fill the batch. At a steady 100 arrivals/s, collecting 100 items takes roughly 990 ms from first to last. Start a monotonic timer on the first item. Do not restart it for every arrival.

------------------------------------------------------------------------

# Part 13 --- Dual Flush Policy

## 15. Example

Flush on the earliest of count, age, byte budget or orderly shutdown. Flush the existing group before adding a command that would exceed a byte cap. Reject or route an oversized singleton separately. A real timer must fire even when no new items arrive. Count dispatch delay after the timer fires against the item deadline.

------------------------------------------------------------------------

# Part 14 --- Request Buffering

## 16. Client Memory

Before sending, the client may hold:

``` text
command objects
keys
values
serialized request data
```

Large values make large pipelines more expensive.

------------------------------------------------------------------------

# Part 15 --- Response Buffering

## 17. Server and Client Impact

Responses must also be buffered and transferred.

A pipeline of:

``` text
1,000 GET commands
```

for large values can generate a much larger payload than:

``` text
1,000 INCR commands
```

Pipeline size should account for bytes, not only command count.

------------------------------------------------------------------------

# Part 16 --- Byte-Based Limits

## 18. Better Guardrail

Estimate encoded request and reply bytes separately. For RESP2 ECHO with a 256-byte payload, the bulk reply occupies 264 bytes. The request adds 14 bytes for the array header and command, for 278 bytes total. Eight commands therefore need 2,224 request bytes and 2,112 reply bytes before transport overhead.

At four concurrent batches the nominal combined payload is 17,344 bytes. Allow separately for pending work, parser buffers, object copies, TLS and retained results. Estimated reply caps cannot constrain an unexpectedly large value after Redis has sent it. Enforce a data-size contract at ingestion.

------------------------------------------------------------------------

# Part 17 --- Big Values

## 19. Interaction

Chapter 18 applies directly.

A pipeline containing many big-value reads can create:

``` text
network spikes
client memory spikes
serialization pressure
GC pressure
```

Do not tune pipelines using only tiny synthetic values.

------------------------------------------------------------------------

# Part 18 --- Hot Keys

## 20. Pipeline Does Not Fix Skew

If every command targets:

``` text
one hot key
```

pipelining reduces round trips but does not distribute the underlying
key workload.

A hot key remains hot.

------------------------------------------------------------------------

# Part 19 --- Shard Distribution

## 21. Multi-Key Workload

A batch across many independent keys may distribute across shards
depending on topology and key placement.

Measure:

``` text
per-shard ops/sec
CPU
network
latency
```

Do not rely only on cluster-wide averages.

------------------------------------------------------------------------

# Part 20 --- Cluster-Aware Clients

## 22. Routing

With a Redis Software proxy endpoint, the application can send a batch to one endpoint while the proxy handles shard routing. Under the OSS Cluster API, a cluster-aware client may group by target node. redis-py ClusterPipeline can return replies in submission order even though node groups run independently. There is no global execution order across those groups.

Budget for fan-out, the slowest target, redirects and per-node pool use. Validate version-specific transaction support and same-slot constraints. Test what happens when one group fails after another has executed.

------------------------------------------------------------------------

# Part 21 --- Hash Tags

## 23. Caution

Hash tags can intentionally co-locate related keys.

But putting large batched workloads under one tag can create:

``` text
hot slot
hot shard
```

Use co-location only when semantics require it.

------------------------------------------------------------------------

# Part 22 --- Error Handling

## 24. One Command Can Fail

An INCR against a nonnumeric string reports an integer conversion error. A GET against a list reports WRONGTYPE. These are distinct failures. In a nontransactional pipeline a successful operation on either side can still take effect.

------------------------------------------------------------------------

# Part 23 --- Per-Command Results

## 25. Inspect Results

For ordinary redis-py pipelines, execute() normally raises the first command error. Calling `execute(raise_on_error=False)` lets the caller inspect ordinary command errors at their result positions. Connection, parser or other failures can still raise without a usable list.

Check the length before pairing results with inputs. Validate each reply against the command contract. A GET miss returns None, which can be a valid cache outcome but fails a benchmark that requires populated values. Keep raw values, credentials and full exception strings out of logs.

------------------------------------------------------------------------

# Part 24 --- Partial Success

## 26. Business Meaning

Maintain an operation ID and outcome per item. A full reply list can contain confirmed successes, explicit command errors and unexpected values. When the driver supplies no trustworthy list, treat every unconfirmed submitted write as unknown. A truncated vector alone cannot establish which commands ran. Keep previously confirmed chunks separate from the uncertain chunk.

------------------------------------------------------------------------

# Part 25 --- Retry Ambiguity

## 27. Dangerous Pattern

Inspect effective retries in the client, gateway and job runner before dispatch. Disable transparent replay for duplicate-sensitive writes. A lost response after a successful INCR can result in a second increment. Reconcile unknown items against durable operation IDs before deciding what can be submitted again.

------------------------------------------------------------------------

# Part 26 --- Idempotent Batch Design

## 28. Prefer Safe Semantics

An identical SET may overwrite a newer concurrent version or extend a relative TTL. Use version checks where ordering matters. For a durable business effect, record the operation ID and effect atomically in the authoritative store. Deduplicating an entire batch by one ID is insufficient when only a subset can succeed.

------------------------------------------------------------------------

# Part 27 --- Chunking

## 29. Bound Failure Scope

Instead of:

``` text
100,000-command pipeline
```

use bounded chunks such as:

``` text
100
500
1,000
```

based on measured behavior.

This limits:

``` text
memory
latency
failure scope
recovery complexity
```

------------------------------------------------------------------------

# Part 28 --- Backpressure

## 30. Producer Faster Than Redis

If work arrives faster than batches can drain:

``` text
queue grows
memory grows
latency grows
```

Bound:

``` text
queue size
in-flight batches
producer concurrency
```

------------------------------------------------------------------------

# Part 29 --- In-Flight Pipeline Limit

## 31. Application Guardrail

Do not allow unlimited batches to execute concurrently.

Example:

``` text
max 4 in-flight pipelines
```

should be derived from:

``` text
connection pool
Redis capacity
batch size
latency objective
```

------------------------------------------------------------------------

# Part 30 --- Connection Pool Interaction

## 32. Pipelines Hold Connections

A standard nontransactional redis-py pipeline normally queues locally until execute and borrows a socket for the exchange. WATCH can pin a connection earlier. A cluster pipeline can occupy multiple sockets. Reserve capacity for interactive traffic and account for every worker using [Chapter 26's pool budget](26-redis-connection-management-pooling-client-reliability.md).

------------------------------------------------------------------------

# Part 31 --- Long Pipeline and Pool Wait

## 33. Mechanism

``` text
large pipeline
 -> connection busy longer
 -> fewer free connections
 -> pool wait increases
```

A throughput optimization can therefore worsen unrelated request
latency.

------------------------------------------------------------------------

# Part 32 --- Workload Isolation

## 34. Separate Bulk From Latency-Sensitive Traffic

If one application performs:

``` text
interactive GET/SET
+
large bulk pipelines
```

consider workload isolation through:

``` text
separate pools
separate concurrency limits
separate services/workers
```

as appropriate.

------------------------------------------------------------------------

# Part 33 --- Pipeline Ordering

## 35. Result Order

Client libraries normally map responses to command order.

Do not assume this means the operations form a transaction.

Ordering of replies is not equivalent to all-or-nothing semantics.

------------------------------------------------------------------------

# Part 34 --- Dependencies Inside a Pipeline

## 36. Client Cannot Use Unknown Earlier Result

If command B depends on the returned value of command A and the client
must compute B:

``` text
A -> receive result -> compute B
```

a single static pipeline may not remove that dependency.

Lua or another atomic/server-side design may be appropriate for small
bounded logic.

------------------------------------------------------------------------

# Part 35 --- MGET / MSET vs. Pipeline

## 37. Built-In Multi-Key Commands

MGET reads multiple keys as one atomic command where supported. Missing keys and non-string keys both yield nil entries. Individual GETs can distinguish a wrong type and may observe different points in time. MSET atomically overwrites the given keys where supported and does not express individual NX or expiry options.

Under standard Redis Cluster rules, keep the keys for one MGET or MSET in one slot. A client that splits a cross-slot request creates separate operations. Verify proxy behavior and avoid forcing unrelated traffic onto one shard.

------------------------------------------------------------------------

# Part 36 --- Pipeline and Serialization

## 38. Application Cost

At high throughput, client CPU can be spent on:

``` text
encoding
decoding
JSON
compression
object allocation
```

Measure end-to-end throughput, not only Redis command time.

------------------------------------------------------------------------

# Part 37 --- Network Capacity

## 39. Throughput Limit

Estimate each direction separately. Request bytes/s equal attempts/s times average encoded request bytes. Reply bytes/s equal replies/s times average encoded reply bytes. At an equal rate R, combined payload is `R × (request bytes + reply bytes)`. For 10,000 successful 256-byte ECHOs/s this gives 2.78 MB/s out and 2.64 MB/s back, or 5.42 MB/s combined before overhead. Compare each direction with its available bandwidth.

------------------------------------------------------------------------

# Part 38 --- Redis CPU

## 40. Faster Arrival

Reducing round-trip delay can increase command arrival rate.

Redis CPU may rise because the client is finally able to feed Redis
faster.

This can be expected.

Validate headroom.

------------------------------------------------------------------------

# Part 39 --- Benchmarking Principle

## 41. Compare Multiple Batch Sizes

Hold the data, client, topology, concurrency and total item count constant. Include a direct sequential baseline. Warm the path, randomize trial order, repeat trials and publish the sample count per configuration. Change one variable at a time.

Compute useful throughput from confirmed correct items divided by elapsed wall time. Separate offered, accepted, rejected, failed and unknown counts. A closed-loop sender slows as calls slow, potentially hiding overload. For capacity tests also measure a bounded arrival schedule, including delays and dropped requests.

------------------------------------------------------------------------

# Part 40 --- Representative Payloads

## 42. Avoid Tiny-Only Tests

Benchmark:

``` text
real key lengths
real value sizes
real read/write ratio
real key distribution
real concurrency
```

A benchmark with 10-byte values may not predict production behavior with
500 KB values.

------------------------------------------------------------------------

# Part 41 --- Warm-Up

## 43. Stable Measurement

Before recording steady-state results:

``` text
warm connections
warm runtime/JIT where relevant
populate representative data
stabilize load
```

Separate startup effects from steady state.

------------------------------------------------------------------------

# Part 42 --- Benchmark Duration

## 44. Long Enough to See Tail Behavior

Report call latency and item latency separately. The latter begins at arrival and includes fill, queue, pool wait and delivery. Dividing a batch time by its size gives an amortized cost, not an item's latency.

For nearest-rank percentiles sort n samples and choose one-based rank ceil(p × n). With four batches both p95 and p99 select the maximum. The smoke test reports only the median and sample count. Collect enough repeated observations across operating conditions to estimate tails with useful confidence.

------------------------------------------------------------------------

# Part 43 --- Observability

## 45. Application Metrics

Track:

``` text
pipeline_total
pipeline_commands_total
pipeline_errors_total
pipeline_duration_seconds
pipeline_size_commands
pipeline_request_bytes
pipeline_response_bytes
```

where practical.

------------------------------------------------------------------------

## 46. Queue Metrics

Track:

``` text
batch_queue_depth
batch_wait_seconds
inflight_pipelines
batch_flush_size
batch_flush_reason
```

Possible flush reasons:

``` text
size
age
shutdown
manual
```

------------------------------------------------------------------------

## 47. Client Metrics

Correlate:

``` text
pool wait
connections in use
timeouts
retries
client CPU
client memory
```

------------------------------------------------------------------------

## 48. Redis Metrics

Correlate:

``` text
ops/sec
CPU
network
latency
connected clients
per-shard utilization
```

------------------------------------------------------------------------

# Part 44 --- Hands-On Lab

## 49. Objectives

Run the finite event trace and failure checks without Redis. Optionally compare sequential and pipelined ECHO on a disposable database. Use a separately verified fixture for GET and MGET. Record each test as simulated, measured or pending. The ECHO run cannot establish shard balance, write performance or production readiness.

------------------------------------------------------------------------

## 50. Prerequisites

Use Python 3 with assertions enabled for the offline files. For live work use only an approved disposable database with a single proxy or standalone endpoint. Use the [Chapter 11 TLS helper](11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py`. Verify the pinned redis-py version, DNS hostname, trusted CA, ACL user, interactive credential prompt, binary replies, finite socket timeouts and no automatic retries.

Allow connection setup, PING and ECHO only as required. The separate fixture exercise also needs scoped GET and MGET. Skip live work if those controls cannot be verified. Keep production traffic out of the lab.

------------------------------------------------------------------------

# Part 45 --- Benchmark Script

## 51. Create `chapter27_pipeline_lab.py`

The trace models a five-millisecond deadline, eight-command cap, 4,096 request bytes and 4,000 reply bytes. It computes scheduled flush times from a finite input. The live benchmark uses fixed groups of 256-byte payloads that fit those caps. It does not run a streaming timer.

```python
from math import ceil
from random import Random
from time import monotonic


def sizes(n):
    if type(n) is not int or not 1 <= n <= 4096:
        raise ValueError("invalid payload length")
    reply = n + len(str(n)) + 5
    return 14 + reply, reply  # RESP2 array header and ECHO bulk string


def plan(events, end_ms):
    """Finite trace of (arrival_ms, payload_bytes), with scheduled timer events."""
    if type(end_ms) is not int or end_ms < 0:
        raise ValueError("invalid end")
    last = count = req = rep = 0
    due = None
    for at, length in events:
        if type(at) is not int or not last <= at <= end_ms:
            raise ValueError("invalid arrival")
        last = at
        a, b = sizes(length)
        if count and at >= due:
            yield due, "age", count
            count = req = rep = 0
        if count and (req + a > 4096 or rep + b > 4000):
            yield at, "bytes", count
            count = req = rep = 0
        if a > 4096 or b > 4000:
            raise ValueError("oversized item")
        if not count:
            due = at + 5
        count += 1
        req += a
        rep += b
        if count == 8:
            yield at, "count", count
            count = req = rep = 0
    if count:
        yield min(due, end_ms), "age" if due <= end_ms else "end", count


def verified(replies, expected):
    if type(replies) is not list or len(replies) != len(expected):
        raise RuntimeError("unknown reply vector")
    return ["error" if isinstance(r, Exception) else
            "ok" if type(r) is bytes and r == v else "unexpected"
            for r, v in zip(replies, expected)]


def measure(client, width, payloads, deadline):
    if width not in (1, 2, 4, 8) or type(width) is not int:
        raise ValueError("invalid width")
    if len(payloads) != 32 or any(type(p) is not bytes or len(p) != 256
                                  for p in payloads):
        raise ValueError("unexpected fixture")
    samples = []
    start = monotonic()
    for pos in range(0, 32, width):
        group = payloads[pos:pos + width]
        if monotonic() >= deadline:
            raise TimeoutError("run budget exhausted")
        if width == 1:
            sent = monotonic()
            replies = [client.echo(group[0])]
        else:
            with client.pipeline(transaction=False) as pipe:
                for value in group:
                    pipe.echo(value)
                sent = monotonic()
                replies = pipe.execute(raise_on_error=False)
        samples.append(monotonic() - sent)
        if verified(replies, group) != ["ok"] * width:
            raise RuntimeError("incomplete trial")
    finish = monotonic()
    if finish >= deadline or finish <= start:
        raise TimeoutError("invalid timing window")
    return width, len(samples), 32 / (finish - start), sorted(samples)[ceil(len(samples)/2)-1] * 1000


def run(client):
    data = [bytes([i]) * 256 for i in range(32)]
    deadline = monotonic() + 30
    for item in data[:2]:
        if monotonic() >= deadline or client.echo(item) != item:
            raise RuntimeError("warm-up failed")
    rng = Random(27)
    rows = []
    for trial in range(1, 4):
        order = [1, 2, 4, 8]
        rng.shuffle(order)
        for width in order:
            rows.append((trial, *measure(client, width, data, deadline)))
    print("trial width samples verified_items/s call_p50_ms")
    for row in rows:
        print(*row)


if __name__ == "__main__":
    import sys
    if sys.argv[1:] == ["--live"]:
        from ttl_connection import connect_approved
        client = connect_approved("DISPOSABLE ECHO LAB")
        try:
            run(client)
        except Exception:
            raise SystemExit("Incomplete run. Stop and investigate.") from None
        finally:
            client.close()
    elif len(sys.argv) == 1:
        trace = [(0, 10)] + [(6, 256)] * 8 + [(7, 2200), (8, 2200)]
        print(list(plan(trace, 10)))
    else:
        raise SystemExit("Use no arguments or --live")
```

------------------------------------------------------------------------

# Part 46 --- Run Benchmark

## 52. Execute

Run `python chapter27_pipeline_lab.py` offline. Expect four flushes.

| Time in ms | Reason | Items |
|---:|---|---:|
| 5 | First item reaches its age limit | 1 |
| 6 | Count cap | 8 |
| 8 | Second large reply would exceed the budget | 1 |
| 10 | End of trace | 1 |

Only on the approved endpoint run `python chapter27_pipeline_lab.py --live`. There are two warm-up ECHOs and 384 measured ECHOs across twelve rows. Each row verifies 32 ordered payloads. A failure invalidates the run. The 30-second budget is a soft cutoff. An in-progress socket call can overrun it.

------------------------------------------------------------------------

# Part 47 --- Results Table

## 53. Template

Record each trial separately. The direct baseline times echo(). Pipeline samples start immediately before execute and include context exit. Row throughput includes construction and verification. Neither measurement includes collecting incoming work.

| Width | Samples per trial | Verified items/s | Call p50 ms | Client peak memory | Server CPU |
|---:|---:|---:|---:|---:|---:|
| 1 | 32 | Pending | Pending | Pending | Pending |
| 2 | 16 | Pending | Pending | Pending | Pending |
| 4 | 8 | Pending | Pending | Pending | Pending |
| 8 | 4 | Pending | Pending | Pending | Pending |

Collect memory and CPU independently. Never enter simulated timing as a measured Redis result.

------------------------------------------------------------------------

# Part 48 --- Read Pipeline Lab

## 54. GET Batch

The ECHO benchmark creates no keys. For §57 use a separately approved, immutable synthetic fixture with a unique 32-character lowercase hexadecimal run ID. The four keys are `tutorial:chapter27:{RUN_ID}:0` through `:3`. Replace RUN_ID while retaining braces. Each value is 256 copies of the binary byte equal to its index, from 0 through 3. Require known size, exclusive ownership and sufficient remaining TTL for the entire comparison. If unavailable, mark the read comparison pending.

------------------------------------------------------------------------

# Part 49 --- Large-Value Lab

## 55. Disposable Test

Model eight 100 KiB values. Replies alone carry at least 819,200 payload bytes before framing. The lab should reject even one such value under its small cap. For sensitivity analysis vary the modeled value distribution and compare queue memory with in-flight memory. Keep the live smoke test bounded.

------------------------------------------------------------------------

# Part 50 --- Error Lab

## 56. Mixed replies and ambiguous writes

Save as `check27.py` and run `python check27.py`. The injected exception represents an error at one reply position. For an actual WRONGTYPE demonstration use the controlled LLEN-on-string test in Chapter 21. A missing response vector is a separate failure.

```python
from chapter27_pipeline_lab import plan, verified

want = [b"a", b"b", b"c"]
assert verified([b"a", ValueError(), b"c"], want) == ["ok", "error", "ok"]
assert verified([None, b"c", b"b"], want) == ["unexpected"] * 3
try:
    verified([b"a"], want)
except RuntimeError:
    pass
else:
    raise AssertionError("short reply accepted")

assert list(plan([(0, 1), (5, 1)], 12)) == [(5, "age", 1), (10, "age", 1)]
assert list(plan([(0, 256)] * 8, 1)) == [(0, "count", 8)]
assert list(plan([(0, 2200)] * 2, 2)) == [(0, "bytes", 1), (2, "end", 1)]

# Model a lost reply after two increments reached the server.
effects = [0, 0, 0]
for i in (0, 1):
    effects[i] += 1
replayed = [x + 1 for x in effects]
assert replayed == [2, 2, 1]
print("Trace, reply and replay checks passed")
```

Expect “Trace, reply and replay checks passed”. The model knows which increments executed. A disconnected real caller may know none of them.

------------------------------------------------------------------------

# Part 51 --- MGET Comparison

## 57. Built-In Multi-Key Read

Save as `compare27.py`. Call `compare(client, run_id)` only with the verified binary client and fixture from §54. This function checks equivalence on known strings. To measure speed, repeat each path separately under the same conditions, alternating order and verifying replies outside the timed call. Count four logical items for either path.

```python
from chapter27_pipeline_lab import verified


def compare(client, run_id):
    if (type(run_id) is not str or len(run_id) != 32 or
            any(c not in "0123456789abcdef" for c in run_id)):
        raise ValueError("invalid fixture ID")
    prefix = ("tutorial:chapter27:{" + run_id + "}:").encode()
    keys = [prefix + bytes([i + 48]) for i in range(4)]
    expected = [bytes([i]) * 256 for i in range(4)]
    with client.pipeline(transaction=False) as pipe:
        for key in keys:
            pipe.get(key)
        reads = pipe.execute(raise_on_error=False)
    if verified(reads, expected) != ["ok"] * 4:
        raise RuntimeError("invalid GET fixture")
    if verified(client.mget(keys), expected) != ["ok"] * 4:
        raise RuntimeError("invalid MGET fixture")
    return "Both read paths verified"
```

------------------------------------------------------------------------

# Part 52 --- Concurrent Pipeline Lab

## 58. Multiple Workers

Model two workers using separate pipeline instances. At width eight and 256 bytes per item, at most 16 commands are in these two active groups. Add pool and per-node fan-out to the capacity plan. Change worker count independently of width. Validate actual concurrency only in a separately approved workload test.

------------------------------------------------------------------------

# Part 53 --- Backpressure Lab

## 59. Semaphore

Acquire a bounded semaphore without waiting before constructing a batch. When no permit is available, reject or defer to a bounded queue. Release the permit in a finally block on every path. A blocking semaphore alone can accumulate unlimited waiters. With two permits, hold both, verify that a third admission is rejected, then simulate a failed execute and prove the released slot can be reused.

------------------------------------------------------------------------

# Part 54 --- Time-Based Flush

## 60. Concept

Schedule a timer when the first item arrives. At a tie, flush the expired group before admitting the new arrival. Cancel obsolete timers when count or bytes force a flush. Stop intake on shutdown, drain within a deadline and account for unsent items. The offline generator yields scheduled timestamps when iterated. It cannot wake a blocked producer.

------------------------------------------------------------------------

# Part 55 --- Failure Injection

## 61. Failure 1 --- Huge Pipeline

Run §§61–70 as offline scenarios. Supply 17 equal 256-byte arrivals at time zero and end at 1 ms. Expect count groups of eight and eight followed by one residual item.

------------------------------------------------------------------------

## 62. Failure 2 --- Large Response Pipeline

Try a 4,096-byte payload in the planner. RESP framing puts it over budget. Expect rejection before dispatch. Simulate eight 491-byte items to exercise the request cap even though their replies fit.

------------------------------------------------------------------------

## 63. Failure 3 --- Command Error

Use the mixed reply in §56. Expect success, error, success in that order. Keep the two confirmed results separate from the failure.

------------------------------------------------------------------------

## 64. Failure 4 --- Connection Loss

Make a fake execute raise a connection exception after recording one submission. Confirm the trial stops with no second submission. Treat any unconfirmed write outcomes as unknown.

------------------------------------------------------------------------

## 65. Failure 5 --- Pool Exhaustion

Model two sockets held for 300 ms. A third checkout with a 250 ms queue timeout must fail before the slots return. Compare with Chapter 26.

------------------------------------------------------------------------

## 66. Failure 6 --- No Backpressure

Offer 12 batches/s and drain eight/s for ten seconds. Without admission control 40 batches accumulate. With 16 waiting slots, initially empty and uniform arrivals, about 24 batches must be shed or deferred elsewhere. Record the disposition.

------------------------------------------------------------------------

## 67. Failure 7 --- Hot Key

Compare 32 modeled reads of one key with 32 distinct keys. The hottest key receives 32 versus one. Fewer exchanges cannot remove this concentration.

------------------------------------------------------------------------

## 68. Failure 8 --- Hot Shard

Compare command counts [32, 0, 0, 0] and [8, 8, 8, 8] across four shards. Both average eight per shard. Only the maximum reveals the fourfold difference. Measure actual per-shard CPU and latency separately.

------------------------------------------------------------------------

## 69. Failure 9 --- Batch Fill Delay

Pass one event at 0 ms and end the trace at 100 ms. Expect a scheduled age flush at 5 ms. Check timer wake-up delay separately in an actual streaming implementation.

------------------------------------------------------------------------

## 70. Failure 10 --- Retry Whole Write Batch

Use §56 to show that replay produces [2, 2, 1] instead of one effect per operation. Design a reconciliation test that applies only the missing operation after verifying authoritative state.

------------------------------------------------------------------------

# Part 56 --- Troubleshooting

## 71. Throughput Did Not Improve

Check:

``` text
network RTT
batch size
pipeline actually enabled
client serialization
Redis CPU
network bandwidth
hot key
pool wait
```

Pipelining cannot remove every bottleneck.

------------------------------------------------------------------------

## 72. P99 Latency Increased

Check:

``` text
batch size
batch fill delay
in-flight pipelines
pool contention
large responses
Redis saturation
```

Reduce batch/concurrency if necessary.

------------------------------------------------------------------------

## 73. Client Memory Increased

Check:

``` text
pipeline size
value size
response size
queued batches
result retention
```

------------------------------------------------------------------------

## 74. Redis CPU Increased

Pipelining may be feeding Redis more efficiently.

Check whether throughput also increased and whether CPU headroom remains
acceptable.

------------------------------------------------------------------------

## 75. Network Saturated

Check:

``` text
payload size
read/write mix
large values
batch concurrency
```

Reducing round trips can expose bandwidth as the next bottleneck.

------------------------------------------------------------------------

## 76. Partial Errors

Inspect each result and classify:

``` text
command error
connection error
timeout
application decoding error
```

Do not collapse every failure into "pipeline failed."

------------------------------------------------------------------------

## 77. One Shard Saturated

Check:

``` text
key distribution
hash tags
hot keys
hot tenant
batch composition
```

Redis cluster-wide averages can hide shard skew.

------------------------------------------------------------------------

## 78. Pool Wait Increased

Large/concurrent pipelines may hold connections longer.

Review:

``` text
pipeline duration
pool size
in-flight batch count
interactive traffic
```

------------------------------------------------------------------------

# Part 57 --- Production Runbooks

## 79. Runbook --- Pipeline Latency Regression

``` text
1. Measure batch size.
2. Measure batch age.
3. Measure pipeline duration.
4. Check client memory.
5. Check pool wait.
6. Check Redis CPU/latency.
7. Check network.
8. Reduce batch/concurrency if needed.
9. Benchmark corrected sizes.
10. Confirm P99 recovers.
```

------------------------------------------------------------------------

## 80. Runbook --- Pipeline Memory Growth

``` text
1. Measure queued batches.
2. Measure in-flight batches.
3. Measure commands/batch.
4. Measure request/response bytes.
5. Check large values.
6. Bound queue depth.
7. Bound pipeline size.
8. Add backpressure.
9. Validate client GC/memory.
10. Confirm stable memory.
```

------------------------------------------------------------------------

## 81. Runbook --- Partial Batch Failure

``` text
1. Record sanitized error category and operation IDs.
2. Determine which responses were received.
3. Identify write operations.
4. Assume ambiguous commands may have executed.
5. Do not blindly replay duplicate-sensitive work.
6. Reconcile authoritative state.
7. Use idempotency/versioning where possible.
8. Retry only safe operations.
9. Add failure test.
10. Document recovery semantics.
```

------------------------------------------------------------------------

## 82. Runbook --- Hot-Shard Batch

``` text
1. Measure per-shard utilization.
2. Identify batch key distribution.
3. Check hash tags.
4. Check hot keys/tenants.
5. Preserve required atomic placement.
6. Redistribute independent keys where valid.
7. Reduce batch concurrency if needed.
8. Load-test distribution.
9. Monitor shard P99.
10. Document key-placement assumptions.
```

------------------------------------------------------------------------

## 83. Runbook --- Throughput Plateau

``` text
1. Benchmark multiple batch sizes.
2. Check Redis CPU.
3. Check network bandwidth.
4. Check client CPU.
5. Check serialization.
6. Check pool wait.
7. Check shard skew.
8. Check value sizes.
9. Identify actual bottleneck.
10. Stop increasing batch size once benefit plateaus.
```

------------------------------------------------------------------------

# Part 58 --- Pipeline Design Template

## 84. Fields

``` text
Service:
Workload:
Command types:
Read/write ratio:
Average key bytes:
Average value bytes:
Expected response bytes:
Batch size:
Max batch age:
Max request bytes:
Max response bytes:
Concurrent pipelines:
Connection pool:
Retry policy:
Idempotency:
Cluster/shard behavior:
Hash tags:
Expected ops/sec:
Expected network:
Expected client memory:
Metrics:
Owner:
```

------------------------------------------------------------------------

# Part 59 --- Benchmark Template

## 85. Record

``` text
Environment:
Client version:
Redis version:
Redis Enterprise version:
Topology:
Dataset:
Key distribution:
Value size:
Read/write ratio:
Concurrency:
Pool size:
Batch sizes tested:
Test duration:
Warm-up duration:
Offered and confirmed throughput:
Unknown, rejected and failed items:
Sample count and latency scope:
P50:
P95:
P99:
Client CPU:
Client memory:
Redis CPU:
Network:
Errors:
Selected batch:
Reason:
```

------------------------------------------------------------------------

# Part 60 --- Batch-Sizing Decision Guide

## 86. Increase Batch Size When

``` text
network round trips dominate
Redis has CPU/network headroom
client memory is stable
P99 remains acceptable
pool wait remains acceptable
```

------------------------------------------------------------------------

## 87. Reduce Batch Size When

``` text
P99 rises
memory rises
responses are large
pool wait rises
failure scope is too large
batch fill delay hurts latency
```

------------------------------------------------------------------------

# Production Acceptance Checklist

## 88. High-Throughput Command Engineering

-   [ ] Pipelining use case documented.
-   [ ] Pipeline vs. transaction distinction understood.
-   [ ] Non-transactional mode explicitly reviewed.
-   [ ] Multiple batch sizes benchmarked.
-   [ ] Throughput measured.
-   [ ] P50/P95/P99 measured.
-   [ ] Batch fill delay measured.
-   [ ] Maximum batch age defined where required.
-   [ ] Request buffering reviewed.
-   [ ] Response buffering reviewed.
-   [ ] Large-value behavior tested.
-   [ ] Client memory measured.
-   [ ] Redis CPU measured.
-   [ ] Network measured.
-   [ ] Per-command errors tested.
-   [ ] Partial-success semantics documented.
-   [ ] Ambiguous write retry behavior documented.
-   [ ] Pipeline size bounded.
-   [ ] In-flight pipeline count bounded.
-   [ ] Backpressure implemented.
-   [ ] Pool interaction tested.
-   [ ] Cluster/shard behavior tested.
-   [ ] Hot-key behavior tested.
-   [ ] Hot-shard behavior tested.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 89. Questions

You should be able to answer:

1.  Why can network round trips limit Redis throughput?
2.  What is Redis pipelining?
3.  Does a pipeline turn many commands into one Redis command?
4.  Is a normal pipeline atomic?
5.  How does pipelining differ from `MULTI/EXEC`?
6.  Why use `transaction=False` for a throughput-only redis-py pipeline?
7.  Why is there no universal best batch size?
8.  What are the benefits of small batches?
9.  What are the risks of very large batches?
10. What is batch fill delay?
11. Why use a maximum batch age?
12. Why do response bytes matter?
13. How do big values change pipeline behavior?
14. Does pipelining solve a hot-key problem?
15. Why must per-shard metrics be reviewed?
16. What can happen when one command in a pipeline errors?
17. Why is partial success important?
18. Why can retrying a write pipeline be dangerous?
19. Why should work be chunked?
20. What is client-side backpressure?
21. Why limit in-flight pipelines?
22. How can long pipelines cause pool wait?
23. Why isolate bulk and interactive workloads?
24. When can `MGET`/`MSET` be considered?
25. Why measure client serialization?
26. Why can Redis CPU rise after enabling pipelining?
27. Which benchmark metrics matter besides throughput?
28. Why use representative value sizes?
29. Why can a throughput optimization worsen P99 latency?
30. What must pass before pipeline settings are production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 90. Lab Completion

-   [ ] Benchmarked sequential commands.
-   [ ] Benchmarked multiple pipeline sizes.
-   [ ] Recorded throughput.
-   [ ] Recorded sample counts and call medians.
-   [ ] Tested read pipelines.
-   [ ] Tested representative large values.
-   [ ] Injected a command error.
-   [ ] Reviewed per-command results.
-   [ ] Compared `MGET` and pipelined `GET`.
-   [ ] Tested concurrent pipelines.
-   [ ] Added in-flight backpressure.
-   [ ] Reviewed time-based flush.
-   [ ] Tested huge-pipeline behavior.
-   [ ] Tested large-response behavior.
-   [ ] Reviewed ambiguous connection failure.
-   [ ] Tested pool exhaustion.
-   [ ] Tested no-backpressure behavior.
-   [ ] Tested hot-key behavior.
-   [ ] Tested hot-shard behavior.
-   [ ] Tested batch fill delay.
-   [ ] Reviewed unsafe whole-batch retry.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed pipeline design template.
-   [ ] Completed benchmark template.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 91. Lab Cleanup

The default offline trace, failure checks and optional ECHO benchmark create no Redis keys. The live driver closes its client. Close any separately borrowed client according to its ownership contract. Leave the read-only fixture to its owner and verify expiry under the agreed procedure. No scan, prefix deletion or database flush is needed.

------------------------------------------------------------------------

# 92. Key Takeaways

1.  Pipelining reduces network round trips and can significantly improve
    throughput.
2.  A pipeline contains multiple commands; it is not one Redis command.
3.  A normal pipeline is not automatically a transaction.
4.  Pipeline size must be measured rather than maximized blindly.
5.  Small batches reduce buffering and failure scope.
6.  Large batches may improve throughput but increase memory and
    latency.
7.  A scheduled timer bounds batch fill time when dispatch capacity is available.
8.  Pipeline limits should consider bytes as well as command count.
9.  Large-value reads can make response buffering the dominant cost.
10. Pipelining does not solve hot-key or hot-shard skew.
11. Per-command errors and partial success must be handled explicitly.
12. A connection failure can make write execution state ambiguous.
13. Do not blindly replay duplicate-sensitive write pipelines.
14. Chunking bounds memory, latency, and recovery complexity.
15. Backpressure is required when producers can outrun Redis.
16. Concurrent pipelines consume connection-pool capacity.
17. Bulk pipeline workloads can interfere with latency-sensitive
    traffic.
18. Benchmark with representative keys, values, concurrency, and
    topology.
19. Select the smallest batch that provides the required throughput
    while preserving latency and capacity headroom.
20. Production readiness requires failure testing, per-shard visibility,
    bounded queues, safe retries, and runbooks.

------------------------------------------------------------------------

# 93. References

- [Redis pipelining](https://redis.io/docs/latest/develop/using-commands/pipelining/)
- [Redis transactions](https://redis.io/docs/latest/develop/using-commands/transactions/)
- [GET](https://redis.io/docs/latest/commands/get/)
- [MGET](https://redis.io/docs/latest/commands/mget/)
- [MSET](https://redis.io/docs/latest/commands/mset/)
- [ECHO](https://redis.io/docs/latest/commands/echo/)
- [RESP wire protocol](https://redis.io/docs/latest/develop/reference/protocol-spec/)
- [Redis Cluster slot and routing rules](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [redis-py pipelines and transactions](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/)
- [redis-py production settings](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [redis-py cluster pipelines and thread safety](https://redis.readthedocs.io/en/stable/advanced_features.html)
- [redis-py pipeline result handling](https://redis.readthedocs.io/en/stable/_modules/redis/client.html)

Continue to [Chapter 28 — Redis Serialization, Compression & Value-Size Engineering](28-redis-serialization-compression-value-size-engineering.md).

------------------------------------------------------------------------

# Next Chapter

[Chapter 28 — Redis Serialization, Compression & Value-Size Engineering](28-redis-serialization-compression-value-size-engineering.md)

Chapter 28 will cover:

-   serialization formats
-   JSON
-   binary formats
-   schema/version handling
-   serialization CPU
-   deserialization CPU
-   value-size measurement
-   compression tradeoffs
-   compression thresholds
-   network vs. CPU tradeoffs
-   big-value prevention
-   partial-field access
-   client memory
-   compatibility
-   observability
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
