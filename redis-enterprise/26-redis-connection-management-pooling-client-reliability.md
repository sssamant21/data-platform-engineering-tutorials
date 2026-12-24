# Chapter 26 — Redis Connection Management, Pooling & Client Reliability

[← Previous · 25](25-redis-rate-limiting-quotas-traffic-protection.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 27 →](27-redis-pipelining-batching-high-throughput-command-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 3 — Application Reliability & Command Engineering\
**Level:** Intermediate → Production Redis Client Reliability
Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Connection lifecycle, pooling, pool sizing, timeout
design, bounded retries, connection-storm simulation, pool exhaustion,
TLS/connect overhead analysis, backpressure, failover/reconnect testing,
observability, failure injection, troubleshooting, runbooks, and
production acceptance

------------------------------------------------------------------------

# 1. Objective

A healthy Redis server can still appear slow or unavailable when clients
manage connections poorly.

Common client-side causes include:

``` text
connection per request
undersized pool
oversized pool
pool exhaustion
missing timeouts
unsafe retries
connection storms
DNS/connect delays
TLS handshake overhead
failover reconnect storms
unbounded request queues
```

By the end, you should be able to:

-   Explain Redis connection lifecycle.
-   Use connection pooling.
-   Size pools from workload concurrency.
-   Avoid connection-per-request designs.
-   Separate connect and operation timeouts.
-   Configure bounded pool waiting.
-   Design safe retry behavior.
-   Understand retry amplification.
-   Apply client-side backpressure.
-   Detect connection leaks and pool exhaustion.
-   Understand TLS/connect overhead.
-   Analyze DNS and endpoint behavior.
-   Handle reconnects after failover.
-   Prevent startup/recovery connection storms.
-   Observe client reliability metrics.
-   Inject client/network failures.
-   Troubleshoot connection incidents.
-   Build production runbooks and acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

Redis connection configuration is part of system capacity.

A production client should have:

``` text
bounded pool
bounded wait
bounded timeout
bounded retry
backpressure
observability
```

Avoid:

``` text
unlimited connections
unlimited waits
unlimited retries
```

------------------------------------------------------------------------

# Part 1 --- Connection Lifecycle

## 3. Basic Flow

A client connection generally involves:

``` text
resolve endpoint
open TCP connection
establish TLS if enabled
authenticate
select/configure session as applicable
send commands
receive responses
reuse connection
```

Creating this path for every request wastes resources.

------------------------------------------------------------------------

# Part 2 --- Connection Reuse

## 4. Preferred Model

Create one long-lived pooled client per process and workload class where practical. A synchronous worker checks out a connection for the exchange and returns it after consuming the reply. The next operation may reuse that socket. Creating a client for each request usually creates a separate pool, defeating reuse.

------------------------------------------------------------------------

# Part 3 --- Connection Per Request

## 5. Anti-Pattern

Bad pattern:

``` text
request arrives
open Redis connection
execute command
close connection
```

Repeated at high QPS, this increases:

``` text
TCP handshakes
TLS handshakes
authentication
CPU
latency
socket churn
```

------------------------------------------------------------------------

# Part 4 --- Connection Pool

## 6. Purpose

A pool:

``` text
reuses connections
limits connection count
coordinates concurrent borrowers
reduces setup overhead
```

The pool is both a performance mechanism and a capacity boundary.

------------------------------------------------------------------------

# Part 5 --- Pool Sizing

## 7. Do Not Size From CPU Count Alone

Pool size depends on:

``` text
application concurrency
Redis command latency
pipeline usage
blocking operations
request pattern
number of processes/pods
Redis capacity
```

------------------------------------------------------------------------

# Part 6 --- Concurrency Approximation

## 8. Little's-Law Intuition

In a stable interval, estimate **mean occupied connections** as completed checkouts per second multiplied by mean seconds held per checkout. Measure from slot acquisition until release, excluding time waiting for a slot. Include connection setup while the slot is occupied.

At 5,000 checkouts/s and 2 ms mean hold time, expect 10 busy connections on average. If each checkout carries ten pipelined commands, 5,000 commands/s means only 500 checkouts/s. Recalculate using the measured batch hold time.

An average cannot set the cap by itself. Test bursts, tail hold times, queue delay and rejection rates against the service objective. Multiplying throughput by p99 latency does not yield p99 concurrency.

------------------------------------------------------------------------

# Part 7 --- Per-Process Multiplication

## 9. Fleet Capacity

If:

``` text
50 pods
×
100 max connections/pod
=
5,000 possible connections
```

Pool sizing must be reviewed across the entire fleet.

A reasonable-looking local value can become excessive globally.

------------------------------------------------------------------------

# Part 8 --- Oversized Pools

## 10. Risk

Very large pools can cause:

``` text
too many Redis connections
socket/file-descriptor pressure
connection storms
large reconnect waves
reduced backpressure
```

A larger pool is not automatically faster.

------------------------------------------------------------------------

# Part 9 --- Undersized Pools

## 11. Symptoms

Too-small pools can cause:

``` text
borrow wait
queueing
timeouts
application latency
```

Before increasing the pool, determine whether Redis latency itself is
causing connections to remain busy longer.

------------------------------------------------------------------------

# Part 10 --- Pool Exhaustion

## 12. Mechanism

In synchronous redis-py 8.2.1, a bounded ConnectionPool raises MaxConnectionsError when no slot is available. BlockingConnectionPool can wait for a returned slot. Its finite wait expiring raises redis.exceptions.ConnectionError. A timeout of None permits indefinite waiting.

The same broad exception class can describe other failures. Correlate the checkout phase with saturation before diagnosing a network outage. Bound the number of waiting requests separately.

------------------------------------------------------------------------

# Part 11 --- Bounded Pool Wait

## 13. Requirement

Use a small finite pool wait that leaves room for the operation and fallback. If no slot is available, shed work or return an approved degraded response. Immediately retrying against the same saturated pool adds contention. A caller that never obtained a connection has not sent that command through it.

------------------------------------------------------------------------

# Part 12 --- Backpressure

## 14. Protect Redis and Application

When Redis cannot keep up, the application should not create unlimited
queued work.

Backpressure can include:

``` text
bounded pool
bounded queue
semaphore
request rejection
rate limiting
concurrency limit
```

------------------------------------------------------------------------

# Part 13 --- Timeout Taxonomy

## 15. Separate Failure Phases

Useful timeout categories include:

``` text
connect timeout
read/socket timeout
pool wait timeout
application deadline
```

Exact names depend on the client library.

------------------------------------------------------------------------

# Part 14 --- Connect Timeout

## 16. Purpose

In the synchronous client, socket_connect_timeout limits a socket connection attempt. DNS resolution may block before that timer applies. Multiple resolved addresses, TLS negotiation, authentication and session setup can add elapsed time. Measure cold connections separately and test resolver failure in the deployed runtime.

------------------------------------------------------------------------

# Part 15 --- Read / Socket Timeout

## 17. Purpose

socket_timeout governs socket I/O. A command or batch can involve several sends and reads. A sequence of successful reads can run longer than one socket timeout. Distinguish the Redis-side blocking interval of a command from the client's I/O timeout. Neither enforces the total application deadline.

------------------------------------------------------------------------

# Part 16 --- Application Deadline

## 18. End-to-End Budget

Start a monotonic deadline when work enters the service. For a 200 ms request, reserve 50 ms for other work and fallback. Two attempts at 65 ms each plus up to 20 ms of backoff consume the remaining 150 ms. Each attempt must cover queueing, checkout, setup, command and response.

Recalculate the remaining time after every wait. Skip an attempt that cannot fit. A synchronous socket call can outlive this accounting. Enforce cancellation or isolation at the caller boundary and bound outstanding workers. Abandoning a result does not undo a command.

------------------------------------------------------------------------

# Part 17 --- Retry Policy

## 19. Retry Only Deliberately

Assign retry ownership to one layer. Inspect effective settings in the pool, library, application and gateway. Count the initial attempt separately from retries. For the lab the external pool supplies Retry(NoBackoff(), 0), so the configured retry helper performs no extra attempts.

| Condition | Response |
|---|---|
| Confirmed saturation | Shed load or use a bounded fallback |
| Certificate, authentication or ACL failure | Stop and correct configuration |
| Classified transient failure on a replay-safe read | Retry only within the remaining time and attempt cap |
| Write sent with no confirmed reply | Record an unknown outcome and reconcile |

Avoid treating every ConnectionError as transient. Recheck exception hierarchies and defaults whenever the client changes.

------------------------------------------------------------------------

# Part 18 --- Retry Amplification

## 20. Example

At 10,000 requests, three attempts per request can generate 30,000 attempts. If a second layer also makes three attempts per outer attempt, the upper bound becomes 90,000 for one logical command per request. Some attempts fail before reaching Redis. Track logical requests, client attempts and server executions separately.

------------------------------------------------------------------------

# Part 19 --- Backoff and Jitter

## 21. Recovery

Use bounded exponential backoff and jitter where retry is appropriate.

Avoid every client retrying at exactly:

``` text
100 ms
200 ms
400 ms
```

without variation.

------------------------------------------------------------------------

# Part 20 --- Idempotency

## 22. Retry Safety

GET is often safe to repeat when the caller accepts a newer value. A cache miss is a completed read. Replaying INCR can double-count. Repeating SET with a relative expiry can extend freshness or overwrite another writer. Even an atomic transaction can execute twice if the first reply is lost.

------------------------------------------------------------------------

# Part 21 --- Ambiguous Write Result

## 23. Important Failure

If Redis applies a debit and the response disappears, mark the operation unknown. Reconcile through an authoritative operation ID and stored result before resubmission. A fresh connection or successful PING tells you nothing about the earlier debit. See [Chapter 25 on ambiguous limiter decisions](25-redis-rate-limiting-quotas-traffic-protection.md).

------------------------------------------------------------------------

# Part 22 --- Pipelining

## 24. Connection Efficiency

A pipeline groups commands before reading replies. Bound command count and expected bytes in both directions. With ordinary redis-py Redis clients, pipeline() uses a transaction by default. Select transaction=False explicitly for batching alone. A disconnect can leave an unknown executed prefix of a nontransactional batch. Never replay an entire write batch simply because no replies arrived.

------------------------------------------------------------------------

# Part 23 --- Blocking Commands

## 25. Dedicated Behavior

A blocking consumer can occupy a slot for its whole wait. Reserve a separate bounded pool for consumers. Prefer finite server waits with room for network delay in the socket budget, plus a shutdown path. Count these slots in the fleet total.

------------------------------------------------------------------------

# Part 24 --- Pub/Sub Connections

## 26. Dedicated Connection Semantics

A synchronous redis-py PubSub object holds a connection while subscribed. Give consumers dedicated capacity, close them on shutdown and test resubscription. Messages published during a disconnection may be lost. Recovering connectivity cannot recover those messages.

------------------------------------------------------------------------

# Part 25 --- TLS

## 27. Handshake Cost

TLS provides transport security but connection establishment requires
additional work.

Pooling and reuse reduce repeated handshake overhead.

Do not disable required TLS to solve a client pooling problem.

------------------------------------------------------------------------

# Part 26 --- Authentication

## 28. Reuse

Authentication happens as part of connection setup.

Repeatedly opening new connections increases authentication work.

Use supported secure credential handling and connection reuse.

------------------------------------------------------------------------

# Part 27 --- DNS

## 29. Endpoint Resolution

Applications often connect through a hostname.

Review:

``` text
DNS caching
resolver behavior
TTL
endpoint changes
failover behavior
```

Do not hard-code stale IP addresses when the supported service endpoint
is intended to move.

------------------------------------------------------------------------

# Part 28 --- Redis Enterprise Endpoint

## 30. Client Contract

Use the advertised Redis Software database hostname, port and TLS identity. The lab assumes a single database endpoint with proxy routing. If the OSS Cluster API is enabled and the application handles redirects, validate a cluster-aware client, node discovery, TLS identities and per-node pool limits separately. Avoid connecting directly to internal shards.

------------------------------------------------------------------------

# Part 29 --- Failover

## 31. Existing Connections

Existing sockets can fail even if DNS now points to a healthy endpoint. Measure time to the first successful operation and time to stable throughput. Track ambiguous writes separately. A reconnect cannot establish that acknowledged data survived promotion. Validate recovery against the deployment's replication and failover configuration.

------------------------------------------------------------------------

# Part 30 --- Reconnect Storm

## 32. Risk

After a Redis restart, failover, network restoration, or large
application deployment:

``` text
many clients reconnect simultaneously
```

This can create a recovery spike.

------------------------------------------------------------------------

# Part 31 --- Startup Storm

## 33. Fleet Rollout

If hundreds of pods start together and each eagerly opens a large pool:

``` text
pods × connections
```

can create thousands of new connections quickly.

Use:

``` text
reasonable pool sizes
lazy connection creation where appropriate
deployment staggering
jitter
```

------------------------------------------------------------------------

# Part 32 --- Health Checks

## 34. Use Carefully

With a positive redis-py health_check_interval, a connection due for a check can issue PING before the next command. This adds work to that request after an idle period. It is not a continuously running readiness monitor. The lab disables interval checks so explicit PINGs are easier to count.

Use a bounded readiness policy and avoid making every worker repeatedly probe Redis. A transient dependency failure should not trigger synchronized process restarts.

------------------------------------------------------------------------

# Part 33 --- Connection Leaks

## 35. Symptom

A high open socket count can reflect normal idle reuse. Suspect a leak when borrowed slots stay occupied after traffic drains. Check unclosed PubSub objects, pipelines holding WATCH connections and manual checkouts missing release on exception paths.

At shutdown stop intake, drain borrowers, close clients, then disconnect an externally owned pool once. With Redis(connection_pool=pool), the caller owns the pool. If multiple clients share it, disconnecting it early can disrupt active requests.

------------------------------------------------------------------------

# Part 34 --- Thread / Async Safety

## 36. Client Model

A standard synchronous pooled Redis client can be shared across threads for ordinary commands. Keep Pipeline, PubSub and single-connection clients local to their owner. Use redis.asyncio for async request paths. Keep its pool within one event loop, await client.aclose() and explicitly close an externally owned async pool after borrowers finish.

------------------------------------------------------------------------

# Part 35 --- Forking

## 37. Process Safety

Pre-fork application servers can inherit sockets created before fork.

This may be unsafe depending on client/runtime.

Create/reinitialize connections according to client guidance after
process creation.

------------------------------------------------------------------------

# Part 36 --- Kubernetes Scaling

## 38. Replica Multiplication

If HPA scales:

``` text
10 pods -> 100 pods
```

connection capacity can scale 10×.

Include Redis connection impact in autoscaling review.

------------------------------------------------------------------------

# Part 37 --- Sidecars / Multiple Processes

## 39. Hidden Multipliers

One pod may contain:

``` text
web process
worker process
sidecar
multiple application workers
```

Each may create its own pool.

Count actual pools, not only pods.

------------------------------------------------------------------------

# Part 38 --- Client-Side Concurrency Limit

## 40. Protect Pool

Bound active workers and pending admissions before checkout. A semaphore caps concurrent holders while its waiter count can still grow. Pair it with a small queue or immediate rejection. Release permits in a finally block. Record rejected work separately from Redis errors.

------------------------------------------------------------------------

# Part 39 --- Pool Queueing

## 41. Latency Decomposition

Trace queue delay, wait for a pool slot, connection setup, command exchange, parsing and any backoff. Time spent inside get_connection() may include connecting and checking the socket after a slot becomes available. Label it checkout duration unless queue wait is instrumented separately. Avoid adding overlapping spans twice.

------------------------------------------------------------------------

# Part 40 --- Client Metrics

## 42. Pool

Track where available:

``` text
pool_size
connections_in_use
connections_idle
pool_wait_seconds
pool_wait_timeout_total
connection_create_total
connection_close_total
```

------------------------------------------------------------------------

## 43. Operations

Track:

``` text
redis_operation_total
redis_operation_duration_seconds
redis_timeout_total
redis_connection_error_total
redis_retry_total
redis_retry_exhausted_total
```

------------------------------------------------------------------------

## 44. Reconnect

Track:

``` text
redis_reconnect_total
redis_dns_error_total
redis_tls_error_total
```

Use bounded labels:

``` text
operation class
service
error category
```

Avoid raw keys.

------------------------------------------------------------------------

# Part 41 --- Server Correlation

## 45. Redis-Side Data

Correlate client metrics with:

``` text
connected clients
operations/sec
CPU
network
latency
memory
blocked clients where relevant
connection errors
```

Exact Redis Enterprise metrics depend on version and deployment.

------------------------------------------------------------------------

# Part 42 --- Capacity Model

## 46. Fleet Connections

For each service and workload class, multiply peak overlapping instances by processes per instance, pools per process and slots per pool. Sum these contributions per endpoint. For per-node pools include every contacted node, respecting any client-wide cap. Add dedicated listeners, monitoring, administrators and other clients exactly once. Keep reserve capacity for incident response.

Compare the total with the database connection allowance, proxy distribution and file descriptor limits on each side. Lazy creation means the configured maximum may exceed the observed open count.

------------------------------------------------------------------------

# Part 43 --- Pool Sizing Example

## 47. Workload

Twenty pods with four processes and 25 ordinary slots each can open 2,000 connections. Allow five extra pods during rollout and two dedicated consumer slots per process. Peak application demand becomes 25 × 4 × (25 + 2) = 2,700. Add 100 other clients and reserve 200 slots. The endpoint needs a budget of at least 3,000 for this scenario.

Verify the actual maximum overlap, including terminating replicas and autoscaling. Load-test the smallest pool that meets latency and throughput targets.

------------------------------------------------------------------------

# Part 44 --- Hands-On Lab

## 48. Objectives

Run the offline deadline exercise first. The optional live lab measures pooled PING calls, executes a four-command pipeline, holds both slots, observes a failed third checkout and checks recovery. It makes no key changes. Keep stress and network failure scenarios in a simulator unless separately approved for an isolated test.

------------------------------------------------------------------------

## 49. Prerequisites

Use Python 3 with assertions enabled for §55. The live example targets the synchronous redis-py 8.2.1 API. Use an approved pinned environment and verify compatibility with the deployed client. Confirm the disposable database endpoint, two available connection slots and permission for connection setup and PING. The endpoint must support password authentication over server-verified TLS. Skip this example if mutual TLS or another identity provider is required until the connection setup is adapted.

Provide REDIS_HOST as the certificate-matching DNS name, REDIS_PORT as the database port, REDIS_CA as the trusted CA file and REDIS_USER as the scoped username. Supply the password only at the secure prompt. Do not print credentials, connection URLs or raw exceptions. The short lab timeouts are illustrative.

------------------------------------------------------------------------

# Part 45 --- Pooled Client Lab

## 50. Create `chapter26_pool_lab.py`

With an explicit pool, configure TLS, timeouts and retries on the pool. The context managers drain workers and release each successful checkout even when the next one fails.

```python
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from getpass import GetPassWarning, getpass
from time import monotonic
from warnings import catch_warnings, simplefilter


def exercise(client, pool, pool_error):
    def ping(_):
        start = monotonic()
        if client.ping() is not True:
            raise RuntimeError("Unexpected PING")
        return round(1000 * (monotonic() - start), 2)

    print("First PING ms", ping(0))
    with ThreadPoolExecutor(max_workers=2) as workers:
        print("Four pooled PINGs ms", list(workers.map(ping, range(4))))
    with client.pipeline(transaction=False) as batch:
        for _ in range(4):
            batch.ping()
        if batch.execute() != [True] * 4:
            raise RuntimeError("Unexpected batch")

    with ExitStack() as held:
        for _ in range(2):
            conn = pool.get_connection()
            held.callback(pool.release, conn)
        start = monotonic()
        try:
            extra = pool.get_connection()
        except pool_error:
            elapsed = monotonic() - start
            if elapsed < 0.24:
                raise RuntimeError("Early checkout failure")
            print("Third checkout failed after ms", round(elapsed * 1000, 2))
        else:
            pool.release(extra)
            raise RuntimeError("Unexpected extra slot")
    print("Recovery PING ms", ping(0))


def main():
    import redis
    from redis.backoff import NoBackoff
    from redis.connection import SSLConnection
    from redis.retry import Retry

    host, port = os.environ["REDIS_HOST"], int(os.environ["REDIS_PORT"])
    user, ca = os.environ["REDIS_USER"], os.environ["REDIS_CA"]
    if not (host and user and ca and 1 <= port <= 65535):
        raise ValueError("Invalid configuration")
    if not sys.stdin.isatty() or not sys.stderr.isatty():
        raise RuntimeError("Secure terminal required")
    target = f"DISPOSABLE POOL LAB {host}:{port}"
    if input(f"Verify ticket and database, then type {target}: ") != target:
        raise RuntimeError("Target not confirmed")
    with catch_warnings():
        simplefilter("error", category=GetPassWarning)
        password = getpass("Redis password: ")
    if not password:
        raise ValueError("Missing credential")
    pool = redis.BlockingConnectionPool(
        connection_class=SSLConnection, host=host, port=port,
        username=user, password=password, ssl_ca_certs=ca,
        ssl_cert_reqs="required", ssl_check_hostname=True,
        max_connections=2, timeout=0.25,
        socket_connect_timeout=1, socket_timeout=1,
        retry=Retry(NoBackoff(), 0), health_check_interval=0,
    )
    try:
        with redis.Redis(connection_pool=pool) as client:
            exercise(client, pool, redis.exceptions.ConnectionError)
    finally:
        pool.disconnect()


if __name__ == "__main__":
    try:
        main()
    except Exception as error:
        raise SystemExit(f"Inconclusive: {type(error).__name__}") from None
```

------------------------------------------------------------------------

# Part 46 --- Run Pool Lab

## 51. Execute

On the approved target run `python chapter26_pool_lab.py`. Expect a first PING measurement, four worker timings, a third checkout failure around 250 ms and a successful recovery PING. Four additional pipeline replies are checked internally. Unexpected output or a failure before recovery makes the run inconclusive.

Correlate with connection creation counters on the isolated endpoint. Compare ten explicit PING commands with up to two simultaneously occupied slots. The slot cap cannot prevent socket replacement after disconnects. Timing alone cannot prove reuse.

------------------------------------------------------------------------

# Part 47 --- Pool Exhaustion Lab

## 52. Hold Connections

Both checkouts complete before the third begins. No worker can release either held slot during the timed attempt. The 250 ms timeout applies to the slot queue. The 240 ms lower check allows measurement tolerance. Record excessive delays and investigate scheduling or other blocking. The caught exception alone cannot identify saturation outside this controlled setup.

------------------------------------------------------------------------

# Part 48 --- Pool Wait Interpretation

## 53. Result

If Redis commands are normally:

``` text
2 ms
```

but pool wait becomes:

``` text
500 ms
```

the application experiences Redis latency even if server execution
remains fast.

Measure pool wait separately.

------------------------------------------------------------------------

# Part 49 --- Connection-Per-Operation Lab

## 54. Comparison

Model ten sequential operations on healthy sockets. A single reused connection needs one initial handshake. A fresh connection for each operation needs ten. For a measured comparison use approved isolated telemetry and separate DNS, TCP, TLS and authentication costs. Do not infer TLS cost by disabling certificate checks.

------------------------------------------------------------------------

# Part 50 --- Retry Helper Lab

## 55. Bounded Retry

Save as `retry26.py` and run `python retry26.py`. This offline example accepts only an explicitly classified read failure. Its injected clock and maximum jitter make the test deterministic. The 20 ms reserve is a teaching assumption.

```python
from random import uniform
from time import monotonic, sleep


class TransientRead(Exception):
    """Only for a classified, replay-safe read failure."""


def read_with_budget(read, deadline, *, clock=monotonic, pause=sleep, jitter=uniform):
    reserve = 0.020
    for attempt in range(3):
        remaining = deadline - clock()
        if remaining < reserve:
            raise TimeoutError("Insufficient budget")
        try:
            value = read(remaining)
        except TransientRead:
            if attempt == 2:
                raise
            delay = jitter(0, 0.010 * 2**attempt)
            if deadline - clock() < delay + reserve:
                raise TimeoutError("No retry budget") from None
            pause(delay)
        else:
            if clock() >= deadline:
                raise TimeoutError("Late read")
            return value


if __name__ == "__main__":
    now = [0.0]
    budgets = []

    def advance(seconds):
        now[0] += seconds

    def fake_read(remaining):
        budgets.append(round(remaining, 3))
        advance(0.005)
        if len(budgets) < 3:
            raise TransientRead()
        return b"ok"

    result = read_with_budget(fake_read, 0.100, clock=lambda: now[0],
                              pause=advance, jitter=lambda low, high: high)
    assert budgets == [0.100, 0.085, 0.060] and result == b"ok"
    print("Read succeeded after three attempts", budgets)
```

------------------------------------------------------------------------

# Part 51 --- Deadline-Aware Retry

## 56. Better Pattern

Expect remaining budgets of 100, 85 and 60 ms. The three reads each take 5 ms and the two sleeps take 10 and 20 ms. Total elapsed time is 45 ms. The helper rejects a late result and rechecks time after sleeping.

A real adapter must honor the remaining time and map only known transient, replay-safe failures to TransientRead. Passing a number to the adapter cannot interrupt synchronous redis-py I/O. Avoid changing shared pool timeouts per request.

------------------------------------------------------------------------

# Part 52 --- Pipeline Lab

## 57. Compare Round Trips

The live exercise sends four PINGs in a nontransactional pipeline. Compare their four ordered replies with four individual calls. The worker timings include concurrent scheduling, so use a separate sequential baseline for a latency comparison. Do not assume one TCP packet or a fourfold speedup.

------------------------------------------------------------------------

# Part 53 --- Health Check Lab

## 58. Simple Check

Compare the first and recovery PING. Success confirms one permitted exchange. It cannot demonstrate write privileges, durability, healthy shards or the latency of a real workload.

------------------------------------------------------------------------

# Part 54 --- Connection Storm Lab

## 59. Disposable Environment Only

Model 100 pods with four processes each opening two connections. Simultaneous startup could initiate 800 connections in one wave. Ten equal batches cap each modeled wave at 80 if batches do not overlap. Include reconnects, apply jitter and cap concurrent dials. Confirm rates with deployment telemetry.

------------------------------------------------------------------------

# Part 55 --- Failure Injection

## 60. Failure 1 --- Pool Too Small

For §§60–69 use a fake transport and virtual time. Model one slot held for 300 ms with a 250 ms queue timeout. A simultaneous second borrower must time out before release. Confirm that a later borrower can acquire.

------------------------------------------------------------------------

## 61. Failure 2 --- Pool Too Large

Recalculate §47 with 50 ordinary slots. Application capacity rises to 5,200 before other clients and reserve. Flag the excess over the previous budget without opening sockets.

------------------------------------------------------------------------

## 62. Failure 3 --- Unbounded Wait

Model ten arrivals per second and zero releases for five seconds. An unbounded queue accumulates 50 waiters. With a queue cap of five and no timeouts, 45 arrivals are rejected. Add finite waits and count expirations separately.

------------------------------------------------------------------------

## 63. Failure 4 --- Redis Unavailable

Inject a connection failure before command dispatch and a response timeout after dispatch. Record the phase, elapsed budget and retry count. Only the latter case may have applied that command.

------------------------------------------------------------------------

## 64. Failure 5 --- Retry Storm

Model 100 callers with three attempts each. Immediate retries can concentrate 300 attempts. Backoff and jitter spread attempts. A retry budget or shedding reduces their count.

------------------------------------------------------------------------

## 65. Failure 6 --- Connection Storm

Repeat §59 with half the processes starting simultaneously. Expect up to 400 initial dials in that wave. Compare with the staggered schedule.

------------------------------------------------------------------------

## 66. Failure 7 --- Slow Redis Response

Keep throughput at 500 checkouts/s and increase mean hold time from 2 to 20 ms. Mean demand rises from one to ten slots. With a cap of four, this rate cannot be sustained at the longer hold time. Record shedding or queue growth.

------------------------------------------------------------------------

## 67. Failure 8 --- Ambiguous Write

Have a fake server apply one increment and drop the reply. Require one dispatch and an unknown result. Reconcile the operation ID before any replay. Never pass writes into the read helper.

------------------------------------------------------------------------

## 68. Failure 9 --- DNS / Endpoint Failure

Inject a resolver delay longer than the request deadline. Verify no further attempts start once the delay completes. Record overshoot separately from socket timeouts.

------------------------------------------------------------------------

## 69. Failure 10 --- Recovery Reconnect Wave

Restore the simulated endpoint after all clients fail. Compare peak dial attempts per second and time to steady throughput with synchronized and staggered retries. Include a cap on concurrent connection creation.

------------------------------------------------------------------------

# Part 56 --- Troubleshooting

## 70. Redis Server Fast, Application Slow

Check:

``` text
pool wait
connection creation
DNS
TLS
network
client serialization
retry
application queue
```

Do not conclude Redis is slow from end-to-end latency alone.

------------------------------------------------------------------------

## 71. Pool Exhaustion

Check:

``` text
max pool size
connections in use
pool wait
Redis latency
blocking commands
connection leaks
application concurrency
```

Do not immediately increase the pool without identifying why connections
remain busy.

------------------------------------------------------------------------

## 72. Too Many Connections

Check:

``` text
pods
processes/pod
pools/process
max connections/pool
startup behavior
connection leaks
```

Calculate the fleet maximum.

------------------------------------------------------------------------

## 73. Frequent Timeouts

Check:

``` text
connect vs. read timeout
Redis latency
network latency
pool wait
application deadline
retry amplification
```

Classify the timeout before changing values.

------------------------------------------------------------------------

## 74. Reconnect Loop

Check:

``` text
endpoint
DNS
TLS
credentials
network
Redis availability
retry interval
```

Add backoff/jitter rather than tight looping.

------------------------------------------------------------------------

## 75. Latency After Failover

Check:

``` text
connection resets
reconnect time
DNS behavior
client topology behavior
retry burst
pool refill
```

Validate the exact Redis Enterprise/client failover model.

------------------------------------------------------------------------

## 76. CPU High in Application

Check:

``` text
connection churn
TLS handshakes
serialization
retry loops
busy polling
```

The problem may be client-side rather than Redis CPU.

------------------------------------------------------------------------

## 77. One Pod Has Problems

Compare:

``` text
pool state
process count
connection errors
DNS
network path
client version
local resource pressure
```

Avoid cluster-wide changes before isolating a pod-specific problem.

------------------------------------------------------------------------

# Part 57 --- Production Runbooks

## 78. Runbook --- Pool Exhaustion

``` text
1. Confirm pool-wait symptoms.
2. Measure in-use connections.
3. Measure Redis command latency.
4. Check blocking operations.
5. Check connection leaks.
6. Check application concurrency.
7. Shed/bound load if needed.
8. Resize only with capacity evidence.
9. Load-test corrected configuration.
10. Confirm pool wait normalizes.
```

------------------------------------------------------------------------

## 79. Runbook --- Connection Storm

``` text
1. Measure connection creation rate.
2. Identify triggering deployment/recovery.
3. Count pods/processes/pools.
4. Stop aggressive reconnect loops.
5. Add backoff/jitter.
6. Stagger startup if possible.
7. Reduce unnecessary eager connections.
8. Verify Redis connection capacity.
9. Monitor recovery.
10. Update deployment controls.
```

------------------------------------------------------------------------

## 80. Runbook --- Redis Timeout Spike

``` text
1. Classify timeout type.
2. Check pool wait.
3. Check Redis latency.
4. Check network.
5. Check DNS/TLS errors.
6. Measure retries.
7. Stop retry amplification.
8. Protect application deadline.
9. Correct timeout/retry policy.
10. Validate under load.
```

------------------------------------------------------------------------

## 81. Runbook --- Failover Client Recovery

``` text
1. Confirm Redis failover event.
2. Measure client errors.
3. Measure reconnect rate.
4. Verify supported endpoint usage.
5. Check DNS/client behavior.
6. Bound retries.
7. Add jitter.
8. Confirm pools repopulate.
9. Confirm application recovery time.
10. Document observed failover behavior.
```

------------------------------------------------------------------------

## 82. Runbook --- Too Many Redis Connections

``` text
1. Measure connected clients.
2. Inventory application instances.
3. Inventory processes/workers.
4. Inventory pool sizes.
5. Calculate theoretical maximum.
6. Identify leaks/eager creation.
7. Reduce unnecessary pool capacity.
8. Preserve workload concurrency needs.
9. Load-test new settings.
10. Add fleet connection budget.
```

------------------------------------------------------------------------

# Part 58 --- Client Configuration Template

## 83. Fields

``` text
Service:
Redis endpoint:
Client library/version:
Sync or async:
Pods/instances:
Processes per pod:
Threads/tasks:
Deployment overlap and per-node caps:
Pool ownership and shutdown order:
Pools per process:
Max pool size:
Pool wait timeout:
Connect timeout:
Read/socket timeout:
Application deadline:
Retryable operations:
Retryable errors:
Max attempts:
Backoff:
Jitter:
TLS:
DNS behavior:
Blocking operations:
Pub/Sub:
Pipeline size:
Failover behavior:
Metrics:
Owner:
```

------------------------------------------------------------------------

# Part 59 --- Fleet Connection Budget

## 84. Worksheet

Use one row per independent pool group. Record peak overlap, processes, pool count, slots, endpoint and any node multiplier.

| Group | Calculation | Slots |
|---|---|---:|
| Ordinary | 25 × 4 × 25 | 2,500 |
| Consumers | 25 × 4 × 2 | 200 |
| Other connections | Inventory | 100 |
| Reserved capacity | Incident allowance | 200 |
| Required budget | Sum | 3,000 |

Subtract the required budget from verified endpoint capacity. A negative result requires a revised deployment or capacity plan.

------------------------------------------------------------------------

# Part 60 --- Timeout Budget Template

## 85. Record

``` text
End-to-end request deadline:
Pool wait budget:
Connect budget:
Redis operation budget:
Retry budget:
Maximum attempts:
Backoff budget:
Fallback budget:
```

Ensure the components fit inside the end-to-end deadline.

------------------------------------------------------------------------

# Part 61 --- Client Reliability Decision Guide

## 86. Pool Increase

Increase pool size only when:

``` text
real concurrency requires it
Redis has capacity
pool wait is the bottleneck
connections are not blocked by slow Redis
fleet connection budget remains safe
```

------------------------------------------------------------------------

## 87. Timeout Increase

Increase timeout only when:

``` text
healthy operation legitimately needs longer
application deadline permits it
longer wait is preferable to fail-fast behavior
```

Do not hide a latency incident by continuously raising timeouts.

------------------------------------------------------------------------

## 88. Retry Increase

Increase retries only when:

``` text
failure is transient
operation is safe to retry
capacity can tolerate amplification
deadline permits it
```

------------------------------------------------------------------------

# Production Acceptance Checklist

## 89. Client Reliability

-   [ ] Connection pooling enabled.
-   [ ] Connection-per-request anti-pattern avoided.
-   [ ] Pool size derived from workload.
-   [ ] Fleet maximum connection count calculated.
-   [ ] Pool wait bounded.
-   [ ] Connect timeout defined.
-   [ ] Read/socket timeout defined.
-   [ ] Application deadline defined.
-   [ ] Retry attempts bounded.
-   [ ] Retry errors explicitly defined.
-   [ ] Backoff implemented.
-   [ ] Jitter implemented.
-   [ ] Duplicate-sensitive writes reviewed.
-   [ ] Ambiguous write behavior reviewed.
-   [ ] Backpressure implemented.
-   [ ] Blocking workloads isolated where required.
-   [ ] Pipeline sizes bounded.
-   [ ] TLS behavior tested.
-   [ ] DNS/endpoint behavior reviewed.
-   [ ] Failover reconnect tested.
-   [ ] Startup connection storm tested.
-   [ ] Recovery reconnect storm tested.
-   [ ] HPA connection multiplication reviewed.
-   [ ] Client metrics available.
-   [ ] Redis-side connected-client capacity reviewed.
-   [ ] Shutdown and partial checkout cleanup verified.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 90. Questions

You should be able to answer:

1.  Why reuse Redis connections?
2.  Why is connection-per-request inefficient?
3.  What does a connection pool provide?
4.  Why should pool size not be based only on CPU count?
5.  How does fleet size multiply connections?
6.  What happens when a pool is too small?
7.  What happens when a pool is too large?
8.  What is pool exhaustion?
9.  Why should pool wait be bounded?
10. What is client-side backpressure?
11. What is a connect timeout?
12. What is a read/socket timeout?
13. Why must Redis timeouts fit inside the application deadline?
14. Why can retries amplify an incident?
15. Why use backoff and jitter?
16. Why are some writes unsafe to retry blindly?
17. What is an ambiguous write result?
18. How does pipelining reduce round trips?
19. Why should pipelines be bounded?
20. Why can blocking commands require separate connection handling?
21. Why does TLS make connection reuse even more important?
22. Why does DNS behavior matter during endpoint changes?
23. What is a reconnect storm?
24. How can Kubernetes autoscaling affect Redis connections?
25. What causes connection leaks?
26. Why should pool wait be measured separately from Redis execution
    latency?
27. Which client metrics should be monitored?
28. Why should timeout type be classified before tuning?
29. Why should pool size be reviewed across the whole fleet?
30. What must pass before a Redis client configuration is
    production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 91. Lab Completion

-   [ ] Created pooled Redis client.
-   [ ] Tested concurrent pooled operations.
-   [ ] Reproduced pool exhaustion.
-   [ ] Observed bounded pool wait.
-   [ ] Compared pooled vs. connection churn behavior.
-   [ ] Configured connect timeout.
-   [ ] Configured read/socket timeout.
-   [ ] Implemented bounded retry.
-   [ ] Added exponential backoff.
-   [ ] Added jitter.
-   [ ] Reviewed deadline-aware retry.
-   [ ] Tested bounded pipeline.
-   [ ] Tested health check.
-   [ ] Reviewed connection-storm behavior.
-   [ ] Tested small pool.
-   [ ] Reviewed oversized fleet pool.
-   [ ] Tested Redis-unavailable behavior.
-   [ ] Tested retry amplification.
-   [ ] Reviewed ambiguous write handling.
-   [ ] Reviewed DNS/endpoint failure.
-   [ ] Reviewed reconnect wave.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed client configuration template.
-   [ ] Completed fleet connection budget.
-   [ ] Completed timeout budget.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 92. Lab Cleanup

No keys are created. The executor drains work, the pipeline context releases resources and ExitStack returns borrowed connections. The client exits before the owner disconnects the pool. Verify the isolated connection count returns to baseline, account for monitoring traffic and remove temporary credentials according to the lab procedure. No key scan or deletion is required.

------------------------------------------------------------------------

# 93. Key Takeaways

1.  Redis client reliability depends heavily on connection management.
2.  Reuse connections through bounded pools instead of connecting per
    request.
3.  Pool size should reflect actual concurrency, latency, process count,
    and Redis capacity.
4.  Always calculate fleet-wide connection potential.
5.  An oversized pool can remove useful backpressure and create
    connection storms.
6.  An undersized pool can create queueing and pool-wait latency.
7.  Pool wait must be bounded.
8.  Separate pool, connect, operation, and end-to-end timeout budgets.
9.  Retries must be bounded and fit inside the caller's deadline.
10. Backoff and jitter reduce retry and reconnect synchronization.
11. Duplicate-sensitive writes require special care because failures can
    produce ambiguous outcomes.
12. Pipelining can improve throughput but batch size must remain
    bounded.
13. Blocking/Pub/Sub workloads may require dedicated connection
    behavior.
14. TLS and authentication make connection reuse even more valuable.
15. DNS and supported Redis Enterprise endpoints matter during
    topology/failover changes.
16. Deployments, autoscaling, and recovery can create connection storms.
17. Backpressure protects both Redis and application resources.
18. Measure pool wait separately from Redis server execution latency.
19. Client and server metrics must be correlated during incidents.
20. Production readiness requires realistic concurrency, timeout, retry,
    failover, and recovery testing.

------------------------------------------------------------------------

# 94. References

- [redis-py connection options](https://redis.readthedocs.io/en/stable/connections.html)
- [Pool and SSLConnection implementation](https://redis.readthedocs.io/en/stable/_modules/redis/connection.html)
- [Redis client ownership and shutdown](https://redis.readthedocs.io/en/stable/_modules/redis/client.html)
- [Retry helpers](https://redis.readthedocs.io/en/stable/retry.html)
- [Production client configuration](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [Pipelines and transactions](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/)
- [Redis Software database endpoints](https://redis.io/docs/latest/operate/rs/databases/connect/)
- [redis-py connection and TLS examples](https://redis.io/docs/latest/develop/clients/redis-py/connect/)
- [Thread safety and advanced features](https://redis.readthedocs.io/en/stable/advanced_features.html)
- [Async client lifecycle](https://redis.readthedocs.io/en/stable/examples/asyncio_examples.html)
- [PING](https://redis.io/docs/latest/commands/ping/)
- [Python socket behavior](https://docs.python.org/3/library/socket.html)
- [Python monotonic clocks](https://docs.python.org/3/library/time.html)
- [Redis pipelining](https://redis.io/docs/latest/develop/using-commands/pipelining/)

Continue to [Chapter 27 — Redis Pipelining, Batching & High-Throughput Command Engineering](27-redis-pipelining-batching-high-throughput-command-engineering.md).

------------------------------------------------------------------------

# Next Chapter

[Chapter 27 — Redis Pipelining, Batching & High-Throughput Command Engineering](27-redis-pipelining-batching-high-throughput-command-engineering.md)

Chapter 27 will cover:

-   network round trips
-   pipelines
-   batching
-   pipeline sizing
-   throughput vs. latency
-   response buffering
-   memory impact
-   error handling
-   partial-result semantics
-   transactions vs. pipelines
-   cluster/shard considerations
-   hot-key interaction
-   client backpressure
-   benchmark methodology
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
