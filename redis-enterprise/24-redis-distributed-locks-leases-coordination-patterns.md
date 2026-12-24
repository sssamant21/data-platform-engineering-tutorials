# Chapter 24 — Redis Distributed Locks, Leases & Coordination Patterns

[← Previous · 23](23-redis-lua-scripting-server-side-atomic-logic.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 25 →](25-redis-rate-limiting-quotas-traffic-protection.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 3 — Application Reliability & Command Engineering\
**Level:** Intermediate → Production Distributed Coordination
Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Lock acquisition, unique ownership tokens, TTL-based
leases, ownership-safe release, lease renewal, stale-owner races,
fencing-token design, contention, bounded retry, backoff/jitter,
process-failure simulation, failover analysis, observability,
troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Distributed applications sometimes need to coordinate work so that only
one participant performs a particular operation at a time.

Examples:

``` text
one cache refresher
one scheduled job leader
one resource updater
one expensive source loader
one reconciliation worker per entity
```

Redis can provide useful coordination primitives, but a distributed lock
is not automatically a complete correctness guarantee.

By the end, you should be able to:

-   Explain distributed locking.
-   Acquire a lock atomically.
-   Use unique ownership tokens.
-   Use TTL-based leases.
-   Release locks safely.
-   Renew a lease only when still owned.
-   Understand stale-owner races.
-   Explain why lock expiration does not stop old work.
-   Understand fencing tokens.
-   Design bounded lock acquisition.
-   Use backoff and jitter.
-   Measure contention.
-   Handle process crashes.
-   Analyze Redis unavailability and failover assumptions.
-   Understand when not to use a Redis lock.
-   Protect downstream resources from stale owners.
-   Observe lock behavior.
-   Inject coordination failures.
-   Troubleshoot lock incidents.
-   Build production runbooks and acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

Start with the consequence of overlapping work. Two workers refreshing a product page may waste a source read. Two workers submitting a payment can cause a second charge. Use a lease to reduce redundant work where overlap is tolerable. Protect irreversible effects at the system that commits them.

This chapter models one writable Redis authority. All contenders must resolve the same tenant, resource, database and key. A random run identifier isolates the lab only. Independent writable regions cannot establish global exclusion by checking local key absence.

------------------------------------------------------------------------

# Part 1 --- Distributed Lock

## 3. Goal

A lock commonly tries to enforce:

``` text
at most one active owner
```

for some resource:

``` text
lock:customer:1001
lock:job:daily-report
lock:cache-loader:product:42
```

------------------------------------------------------------------------

# Part 2 --- Atomic Acquisition

## 4. SET NX

The command template is `SET <resource-key> <fresh-owner-token> NX PX 5000`. Redis checks absence and installs the value with a five-second expiry in one command. Separate creation and expiry leave a crash window.

| Observation | Decision |
|---|---|
| OK within budget | Start only work that fits the remaining budget |
| Nil for this plain NX request | No grant. Retry only within the contention budget |
| Lost reply, exception or late success | Do no work. The key might exist. Stop and reconcile |

Disable transparent retries throughout the request path. A successful SET followed by a lost reply and a replay can look like contention.

------------------------------------------------------------------------

# Part 3 --- Why TTL Matters

## 5. Owner Crash

Without expiration:

``` text
owner acquires lock
owner crashes
lock remains forever
```

A TTL turns the lock into a lease.

------------------------------------------------------------------------

# Part 4 --- Lease

## 6. Definition

A lease grants ownership for a bounded period.

Example:

``` text
lease duration = 30 seconds
```

After that time, ownership cannot safely be assumed unless the lease was
validly renewed.

------------------------------------------------------------------------

# Part 5 --- Unique Ownership Token

## 7. Value

Generate a fresh unpredictable token per acquisition attempt, for example `secrets.token_hex(16)` in Python. Keep it private. A reused worker ID allows a delayed release from a previous lease to match a later one. Use a separate correlation ID for diagnostics. Restrict key access and redact command arguments in logs and traces.

------------------------------------------------------------------------

# Part 6 --- Unsafe Release

## 8. Plain DEL

Never send an unconditional `DEL` for a lease. Even a client-side GET followed by DEL leaves time for another grant between commands.

------------------------------------------------------------------------

# Part 7 --- Expiry Race

## 9. Timeline

``` text
Client A acquires token-A
lease = 10s

Client A pauses for 15s

lock expires

Client B acquires token-B

Client A resumes

Client A DEL lock
```

Client A has now deleted Client B's valid lock.

------------------------------------------------------------------------

# Part 8 --- Ownership-Safe Release

## 10. Lua

Save this as `lease24.lua`. Both operations execute the comparison and mutation within one script. The lab fixes renewal at five seconds to exclude invalid durations, including zero, which could delete a key. The length check bounds the value fetched. A wrong data type raises an error and stops the caller.

```lua
if #KEYS ~= 1 or #ARGV ~= 2 or #ARGV[1] ~= 32
   or not string.match(ARGV[1], "^[a-f0-9]+$") then return -1 end
local op = ARGV[2]
if op ~= "release" and op ~= "renew" then return -1 end
if redis.call("PTTL", KEYS[1]) <= 0
   or redis.call("STRLEN", KEYS[1]) ~= 32
   or redis.call("GET", KEYS[1]) ~= ARGV[1] then return 0 end
if op == "release" then return redis.call("DEL", KEYS[1]) end
return redis.call("PEXPIRE", KEYS[1], 5000)
```

------------------------------------------------------------------------

# Part 9 --- Lock Release Contract

## 11. Return

Pass one declared key, the original 32-character lowercase hexadecimal token and the operation name. A reply of `1` confirms that operation at execution time. A reply of `0` means no usable match, including a missing key, persistent key or exhausted TTL. A reply of `-1` signals malformed input. Stop on errors or unknown replies. Never follow a failed release with unconditional deletion.

------------------------------------------------------------------------

# Part 10 --- Lease TTL Sizing

## 12. Requirement

The lease must cover the expected critical-section duration with
operational margin.

Too short:

``` text
lease expires while valid work is still running
```

Too long:

``` text
crashed owner delays recovery
```

------------------------------------------------------------------------

# Part 11 --- Duration Distribution

## 13. Measure Work

Do not choose TTL from intuition alone.

Measure:

``` text
P50 duration
P95 duration
P99 duration
maximum expected duration
timeout behavior
pause behavior
```

------------------------------------------------------------------------

# Part 12 --- Static Lease

## 14. Appropriate Use

A fixed TTL can work when:

``` text
work duration is tightly bounded
maximum is known
operation is short
```

For long or variable work, renewal may be needed.

------------------------------------------------------------------------

# Part 13 --- Lease Renewal

## 15. Requirement

Renew only if:

``` text
current lock token == my token
```

Never extend a lock merely because the key exists.

------------------------------------------------------------------------

# Part 14 --- Ownership-Safe Renewal

## 16. Lua

Invoke the script in §10 with `renew`. It checks ownership and resets the remaining TTL to 5,000 ms in one execution. Renewal does not add five seconds to the previous expiry. Never recreate a missing lease in the renewal path.

------------------------------------------------------------------------

# Part 15 --- Renewal Timing

## 17. Do Not Renew at the Last Millisecond

Record monotonic time immediately before sending SET. For a five-second lease with an illustrative 500 ms margin, stop by start + 4.5 seconds. A 300 ms round trip leaves at most 4.2 seconds. Include scheduling, network and clock uncertainty in the margin. Suspend, clock jumps, failover and eviction can invalidate timing assumptions.

Renew early. Require a confirmed success before the old deadline and compute the new budget from the renewal request start. If either deadline has passed, stop. Cap renewal count and total work time independently. Check the budget before each protected step. A pause after the check can still cause a stale write.

------------------------------------------------------------------------

# Part 16 --- Renewal Failure

## 18. Critical Rule

On failed, late or ambiguous renewal, stop issuing protected requests immediately. Attempt cancellation where supported and reconcile in-flight operations by business operation ID. A delayed renewal may have extended the key even after the client stopped. Do not resume that lease on a late reply.

------------------------------------------------------------------------

# Part 17 --- Stale Owner

## 19. Definition

A stale owner is a worker that once owned a lock but no longer does, yet
continues operating.

Example:

``` text
A owns lease
A pauses
lease expires
B owns new lease
A resumes and continues work
```

Safe release alone does not stop A from continuing its external
operation.

------------------------------------------------------------------------

# Part 18 --- The Fundamental Lease Problem

## 20. Lock Expiry Does Not Kill Work

Redis can expire:

``` text
lock key
```

Redis cannot automatically terminate:

``` text
old process
database query
file write
external API operation
job
```

This distinction is essential.

------------------------------------------------------------------------

# Part 19 --- Fencing Tokens

## 21. Concept

A fencing token is a monotonically increasing ownership number.

Example:

``` text
owner A -> token 41
owner B -> token 42
owner C -> token 43
```

A downstream system can reject operations with a token older than the
newest accepted token.

------------------------------------------------------------------------

# Part 20 --- Why Fencing Helps

## 22. Stale Owner Example

``` text
A gets fencing token 41
A pauses

lease expires

B gets fencing token 42
B updates downstream resource with 42

A resumes
A sends update with 41
```

If downstream remembers:

``` text
latest token = 42
```

it rejects:

``` text
41
```

This protects the resource from stale owners.

------------------------------------------------------------------------

# Part 21 --- Fencing Requirement

## 23. Downstream Enforcement

For one write per grant, atomically require `incoming > stored_floor`, advance the durable per-resource floor and apply the mutation in the same transaction. Check the affected row count. Every writer must use this path. Preserve the floor through restore and resource recreation. Authenticate the grant so a caller cannot invent a high number.

Equal fences are rejected here. For several writes per grant, define a within-grant sequence and deduplicate business operation IDs across grants. Reconcile ambiguous commits before repeating an effect.

There is a gap between B receiving 42 and the resource observing 42. While the stored floor is 40, A can still write with 41. If that is unacceptable, serialize grant registration and mutation at the authority and validate the current grant and its validity there on each write.

------------------------------------------------------------------------

# Part 22 --- Fencing Counter

## 24. Concept

A Redis INCR counter orders increments while its state survives. If a worker pauses after acquiring a lease and asks for its number after a successor, the stale worker can receive the larger number. Bind the sequence to the successful grant at the authority. Never fetch a new number to rescue an expired grant.

------------------------------------------------------------------------

# Part 23 --- Lock + Fence Acquisition

## 25. Atomicity

Serialize the eligibility check, durable sequence allocation and grant record in one authoritative transaction. Return the bound grant only after commit. Gaps are acceptable. Reuse or regression after a restart, eviction, failover, overflow or restore breaks ordering.

A colocated Redis script can prevent interleaving on one primary. It cannot roll back earlier changes on a later command error or guarantee survival of a promoted replica. Use a durable authority with verified recovery semantics for strict ordering. Section 61 models the grant without creating a disposable Redis counter.

------------------------------------------------------------------------

# Part 24 --- Example Lock State

## 26. Representation

Conceptually:

``` text
lock key   -> unique owner token
fence      -> monotonic sequence
```

The application receives:

``` text
owner token
fencing token
lease duration
```

------------------------------------------------------------------------

# Part 25 --- Lock Contention

## 27. Many Waiters

When many clients want the same lock:

``` text
one succeeds
many fail
```

If all failed clients retry immediately:

``` text
retry storm
```

can result.

------------------------------------------------------------------------

# Part 26 --- Backoff

## 28. Bounded Retry

Use:

``` text
maximum attempts
deadline
backoff
jitter
```

Do not spin continuously against Redis.

------------------------------------------------------------------------

# Part 27 --- Jitter

## 29. Spread Waiters

Instead of every client retrying at:

``` text
100 ms
```

add random variation.

This reduces synchronized retries.

------------------------------------------------------------------------

# Part 28 --- Fairness

## 30. No Automatic Fair Queue

A simple `SET NX` lock does not inherently provide strict FIFO fairness.

A client that retries at a favorable moment may acquire before another
waiter.

If fairness is a business requirement, design it explicitly.

------------------------------------------------------------------------

# Part 29 --- Lock Starvation

## 31. Risk

A client may repeatedly lose acquisition races.

Measure:

``` text
wait time
attempt count
acquisition failure rate
```

Do not assume eventual fairness.

------------------------------------------------------------------------

# Part 30 --- Critical Section

## 32. Keep It Small

Do not hold a lock around unrelated work.

Bad:

``` text
acquire lock
call multiple remote services
sleep
perform logging/reporting
do unrelated computation
release
```

Minimize protected work.

------------------------------------------------------------------------

# Part 31 --- Lock Granularity

## 33. Global vs. Per-Resource

Global:

``` text
lock:all-orders
```

can serialize unrelated work.

Per-resource:

``` text
lock:order:1001
lock:order:1002
```

can allow concurrency where business semantics permit.

------------------------------------------------------------------------

# Part 32 --- Hot Lock

## 34. Contention Hotspot

A single heavily contended lock becomes a hot key.

Symptoms:

``` text
high acquisition attempts
high failed SET NX
high retry traffic
latency
```

Review the coordination model rather than simply scaling Redis.

------------------------------------------------------------------------

# Part 33 --- Single-Flight Loader Lock

## 35. Cache Use Case

Chapter 15 uses coordination to reduce duplicate source loads per cache key. After acquiring, recheck the cache. Bound source concurrency even when Redis fails. If a stale refresh could overwrite fresher data, condition publication on the source version.

------------------------------------------------------------------------

# Part 34 --- Leader Election

## 36. Caution

A TTL lock can be used for simple lease-based leadership patterns, but
leadership requires careful treatment of:

``` text
lease loss
stale leader
renewal
failover
fencing
downstream behavior
```

Do not equate "I hold a Redis key" with universally safe leadership.

------------------------------------------------------------------------

# Part 35 --- Redis Unavailable

## 37. Acquisition Failure

If Redis is unavailable:

``` text
cannot prove lock acquisition
```

The safe behavior depends on the workload.

For correctness-sensitive operations, often:

``` text
do not proceed without ownership proof
```

For best-effort cache refresh, fallback behavior may differ.

------------------------------------------------------------------------

# Part 36 --- Existing Owner During Redis Failure

## 38. Uncertainty

Treat loss of renewal confirmation as lease loss. Stop new protected work and reconcile outstanding effects. A new connection provides no proof about earlier requests.

------------------------------------------------------------------------

# Part 37 --- Process Crash

## 39. Recovery

With TTL:

``` text
process dies
lease eventually expires
another worker can acquire
```

Recovery delay is related to remaining lease duration.

------------------------------------------------------------------------

# Part 38 --- Long Runtime Pause

## 40. GC / Scheduling / Host Pause

A process can remain alive but stop running long enough for its lease to
expire.

When it resumes, it may be stale.

This is why process liveness is not equivalent to lease ownership.

------------------------------------------------------------------------

# Part 39 --- Network Partition

## 41. Client Perspective

A client may lose connectivity to Redis while still being able to reach
the downstream resource.

Without fencing or another downstream correctness mechanism, stale work
may continue.

------------------------------------------------------------------------

# Part 40 --- Failover Considerations

## 42. Validate Architecture

Suppose primary P acknowledges A's lease and fails before replication. A promoted replica without that key can accept B immediately. A may still have local time remaining. WAIT can improve replication confidence but cannot guarantee strong consistency across failover.

Check Redis Software replication settings, routing and recovery behavior. Eviction can remove a volatile lock early. Isolate lease state from evictable cache data and handle write rejection under memory pressure. A no-eviction policy alone cannot prevent failover loss. Test these cases separately before relying on a deployment.

------------------------------------------------------------------------

# Part 41 --- Safety vs. Availability

## 43. Tradeoff

During uncertainty, a system may choose:

``` text
stop work to preserve exclusivity
```

or:

``` text
continue work to preserve availability
```

The correct choice depends on the business consequence of
duplicate/stale execution.

Document it explicitly.

------------------------------------------------------------------------

# Part 42 --- When Not to Use a Redis Lock

## 44. Avoid Locks When

A simpler primitive solves the problem:

``` text
database unique constraint
atomic Redis command
idempotency key
queue partitioning
optimistic version check
transaction in authoritative datastore
```

Use the system that owns the correctness invariant whenever practical.

------------------------------------------------------------------------

# Part 43 --- Database Constraint Example

## 45. Stronger Ownership Boundary

If PostgreSQL owns an entity and must enforce:

``` text
only one active record
```

a database constraint may be safer than relying on an external Redis
lock to protect that invariant.

------------------------------------------------------------------------

# Part 44 --- Idempotency Instead of Locking

## 46. Duplicate Work

Sometimes it is easier and safer to allow duplicate attempts but make
the operation idempotent.

Example:

``` text
request ID
+
authoritative uniqueness check
```

This can avoid distributed lock complexity.

------------------------------------------------------------------------

# Part 45 --- Queue Partitioning

## 47. Natural Serialization

Routing the same entity to one partition helps order delivery. Require ordered processing and handle replay, consumer replacement and outstanding work after rebalance. Enforce idempotency at the destination.

------------------------------------------------------------------------

# Part 46 --- Observability

## 48. Acquisition Metrics

Track:

``` text
redis_lock_acquire_total
redis_lock_acquire_success_total
redis_lock_acquire_failure_total
redis_lock_wait_seconds
redis_lock_attempts
```

------------------------------------------------------------------------

## 49. Lease Metrics

Track:

``` text
redis_lock_renew_total
redis_lock_renew_success_total
redis_lock_renew_failure_total
redis_lock_lost_total
redis_lock_hold_seconds
```

------------------------------------------------------------------------

## 50. Release Metrics

Track:

``` text
redis_lock_release_total
redis_lock_release_success_total
redis_lock_release_not_owner_total
```

------------------------------------------------------------------------

## 51. Fencing Metrics

Measure grants, rejected stale writes, ambiguous outcomes and deadline exhaustion. Use bounded labels such as operation and outcome. Exclude raw keys, resource IDs, tokens and payloads.

------------------------------------------------------------------------

# Part 47 --- Alerting

## 52. Useful Conditions

Alert on sustained:

``` text
renewal failures
lock-loss rate
extreme wait time
retry exhaustion
stale fencing rejection
Redis latency affecting leases
```

Do not alert on every normal lock contention event.

------------------------------------------------------------------------

# Part 48 --- Hands-On Lab

## 53. Objectives

Run the offline fencing model in §61 first. The optional Redis exercise tests conditional acquisition, foreign-token rejection, renewal and release. The failure scenarios are separate simulations. Record each as simulated, observed live or pending.

------------------------------------------------------------------------

## 54. Prerequisites

For the offline model use Python 3 with assertions enabled. For live work use only an approved disposable single-writer database and the [Chapter 11 connection helper](11-ttl-expiration-cache-freshness-engineering.md) in `ttl_connection.py`. Verify the endpoint, trusted CA, hostname, scoped ACL, bounded timeouts, approved redis-py version and disabled retries. Allow the helper's connection checks and SET, EVAL, PTTL, STRLEN, GET, DEL and PEXPIRE on the isolated lab namespace where applicable. Skip live work if these conditions cannot be met.

Save §10 beside the Python file. The example uses one renewal, no external side effects and a one-second acquisition decision budget. A blocking call may return after that budget. The client discards a late grant. Only confirmed contention permits another attempt.

------------------------------------------------------------------------

# Part 49 --- Python Lock Lab

## 55. Create `lab24.py`

The helper below tests expected replies, including deliberate foreign-token requests. Only a timely owner renewal supplies a new deadline. No protected work follows release.

```python
from secrets import token_hex
from pathlib import Path
from random import uniform
from time import monotonic, sleep

SCRIPT = Path(__file__).with_name("lease24.lua").read_text(encoding="utf-8")


def acquire(client, key):
    cutoff = monotonic() + 1.0
    for attempt in range(4):
        token = token_hex(16).encode()
        start = monotonic()
        if start >= cutoff:
            break
        result = client.set(key, token, nx=True, px=5000)
        now = monotonic()
        if result is True and now < cutoff:
            return token, start + 4.5
        if result is not None or now >= cutoff:
            raise RuntimeError("Late or unexpected reply")
        if attempt < 3:
            sleep(min(cutoff - now, uniform(0, 0.05 * 2**attempt)))
    return None


def check(client, key, token, op, deadline, expected):
    start = monotonic()
    if start >= deadline:
        raise RuntimeError("Lease budget exhausted")
    reply = client.eval(SCRIPT, 1, key, token, op)
    if monotonic() >= deadline or reply != expected:
        raise RuntimeError("Stop and reconcile")
    return start + 4.5


def run(client):
    key = "tutorial:chapter24:" + token_hex(16)
    grant = acquire(client, key)
    if grant is None:
        raise RuntimeError("No grant")
    owner, end = grant
    other = token_hex(16).encode()
    if other == owner:
        raise RuntimeError("Token collision")
    check(client, key, other, "release", end, 0)
    check(client, key, other, "renew", end, 0)
    sleep(1)
    end = check(client, key, owner, "renew", end, 1)
    check(client, key, owner, "release", end, 1)
    print("Both foreign operations rejected. Owner renewed and released.")


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE LEASE LAB")
    try:
        run(client)
    except Exception:
        raise SystemExit("Inconclusive. Stop, isolate and reconcile.") from None
    finally:
        client.close()
```

------------------------------------------------------------------------

# Part 50 --- Run Lab

## 56. Execute

On the approved lab endpoint run `python lab24.py`. Expect “Both foreign operations rejected. Owner renewed and released.” Any other outcome is inconclusive. Stop, check sanitized diagnostics and follow §94.

------------------------------------------------------------------------

# Part 51 --- Contention Lab

## 57. Two Clients

Use a fake client with a shared virtual clock and a single key. Let A acquire at zero and hold for five seconds. Start B at 100 ms. Return nil on each occupied SET. Expect at most four attempts, fresh tokens and no work for B. Independent launches of §55 intentionally use different keys.

------------------------------------------------------------------------

# Part 52 --- Expiry Race Lab

## 58. Reproduce

Advance the simulated clock to six seconds and let B acquire the expired key. Submit A's original token to the release script through the test harness. Require zero and verify that B's value and expiry are unchanged. A real worker should already have stopped.

------------------------------------------------------------------------

# Part 53 --- Renewal Lab

## 59. Renew Before Expiry

In the simulator renew a five-second grant at two seconds. Expect a new expiry near second seven and a conservative local deadline at 6.5 seconds. For live diagnostics, PTTL on the exact run key is a snapshot in milliseconds. It cannot establish ownership.

------------------------------------------------------------------------

# Part 54 --- Renewal Loss Lab

## 60. Old Token

Repeat §58 with renewal. Expect zero and no change to B. Separately delay a successful renewal reply past A's old deadline. The worker must stop even if Redis applied the extension.

------------------------------------------------------------------------

# Part 55 --- Fencing Lab

## 61. Offline grant and fencing model

Save as `model24.py` and run `python model24.py`. Calls are serialized, time is synthetic and grants are trusted. The sequence and expiry belong to the grant service. The write method models a separate resource that sees only submitted fences. This process has no persistence, authentication or concurrency control.

```python
class Authority:
    def __init__(self):
        self.sequence = self.until = self.floor = 0
        self.value = None

    def grant(self, now):
        if now < self.until:
            return None
        self.sequence += 1
        self.until = now + 5
        return self.sequence

    def write(self, fence, value):
        if fence <= self.floor:
            return False
        self.floor, self.value = fence, value
        return True


db = Authority()
a = db.grant(0)
assert db.grant(4) is None
b = db.grant(6)
assert (a, b) == (1, 2)
assert db.write(b, "new")
assert not db.write(a, "stale")
assert not db.write(b, "duplicate")
assert db.value == "new"

gap = Authority()
old = gap.grant(0)
new = gap.grant(6)
assert gap.write(old, "late")  # No higher fence seen by this resource yet.
assert gap.write(new, "current")
assert not gap.write(old, "late again")
print("Contention, replay, stale write and ordering gap verified.")
```

------------------------------------------------------------------------

# Part 56 --- Fencing Key Placement

## 62. Hash Tag Example

For a Redis Cluster placement exercise compare `tutorial:chapter24:{resource-1001}:lock` and `tutorial:chapter24:{resource-1001}:fence`. The shared hash tag selects the same slot under standard Redis Cluster hashing. Verify the actual database hashing policy. Colocation enables a local multi-key operation and provides no durability guarantee.

------------------------------------------------------------------------

# Part 57 --- Simulated Downstream Fence

## 63. Model

Read the two assertions involving the old grant in the second scenario. The resource first accepts fence 1 because its floor is zero. After fence 2 commits, the same old request fails. A floor orders observed writes. It cannot independently detect lease expiry.

------------------------------------------------------------------------

# Part 58 --- Stale Owner Fence Test

## 64. Scenario

Expect “Contention, replay, stale write and ordering gap verified.” Explain why accepting an equal fence would allow a duplicate in this one-write model. Record the authoritative check required if no post-expiry writes are acceptable.

------------------------------------------------------------------------

# Part 59 --- Failure Injection

## 65. Failure 1 --- Owner Crash

Use a local simulator for §§65–74. Do not disrupt a service or generate live load. Stop scheduling A after grant. At 4.9 seconds B is busy. At 5.1 seconds B can acquire. Record the recovery delay.

------------------------------------------------------------------------

## 66. Failure 2 --- Lease Too Short

Model seven seconds of work against a five-second grant. Confirm A stops by its local deadline and B can acquire after expiry. Record any outstanding effects.

------------------------------------------------------------------------

## 67. Failure 3 --- Lease Too Long

Change the simulated TTL from five to sixty seconds and crash immediately. Compare the time to the next eligible grant.

------------------------------------------------------------------------

## 68. Failure 4 --- Old Owner Release

Allow A to expire, B to acquire, then A releases.

Expected:

``` text
safe release returns 0
B remains owner
```

------------------------------------------------------------------------

## 69. Failure 5 --- Old Owner Renewal

Allow A to expire, B to acquire, then A renews.

Expected:

``` text
safe renewal returns 0
```

------------------------------------------------------------------------

## 70. Failure 6 --- Retry Storm

Compare four simulated waiters making four attempts each with and without jitter. Record the peak attempts in each 10 ms bucket. Jitter can spread retries even when total attempts are unchanged.

------------------------------------------------------------------------

## 71. Failure 7 --- Long Process Pause

Pause owner longer than lease.

Resume it.

Without fencing, demonstrate that the old process can still attempt
downstream work.

------------------------------------------------------------------------

## 72. Failure 8 --- Redis Unavailable During Renewal

Drop the renewal response in the simulator both before and after applying the extension. Both cases must stop new work. Only the latter changes the server expiry.

------------------------------------------------------------------------

## 73. Failure 9 --- Hot Lock

Compare four simulated contenders sharing a resource with four using independent resources. Record winners, waits and exhausted budgets. Measure server load separately in an approved performance test.

------------------------------------------------------------------------

## 74. Failure 10 --- Stale Fencing Token

Have newer owner write with fence N+1.

Then stale owner writes with N.

Expected:

``` text
downstream rejects stale token
```

------------------------------------------------------------------------

# Part 60 --- Troubleshooting

## 75. Two Workers Performing Same Job

Check:

``` text
lease duration
renewal
process pause
stale owner
lock-key identity
multiple Redis endpoints
failover assumptions
fencing
```

------------------------------------------------------------------------

## 76. Lock Disappears During Work

Check:

``` text
TTL
work duration
renewal interval
renewal errors
Redis latency
scheduler/GC pauses
```

------------------------------------------------------------------------

## 77. Lock Cannot Be Acquired

Check scoped PTTL, owner health through a separate correlation ID, contention and retry budgets. A value of -2 means absent at observation time, -1 means persistent and zero means no usable time remains. A positive value does not identify the owner. Escalate unexpected persistent keys. Never copy tokens into tickets or force-delete an unknown lease.

------------------------------------------------------------------------

## 78. Wrong Owner Lock Deletion

Check whether release is:

``` text
unconditional DEL
```

Replace with ownership-safe compare-and-delete.

------------------------------------------------------------------------

## 79. Renewal Reports Not Owner

The lease may have:

``` text
expired
been replaced
been intentionally released
```

The caller must stop assuming ownership.

------------------------------------------------------------------------

## 80. High Lock Wait Time

Check:

``` text
critical-section duration
lock granularity
hot resource
retry schedule
worker count
```

Reduce unnecessary serialization.

------------------------------------------------------------------------

## 81. High Redis Load From Locks

Check:

``` text
busy retry loops
very short polling interval
hot locks
excessive renewal frequency
```

Use bounded retry/backoff and appropriate lease duration.

------------------------------------------------------------------------

## 82. Stale Work Reaches Downstream

Safe release alone is insufficient.

Review:

``` text
lease expiry behavior
worker cancellation
fencing
downstream version checks
idempotency
```

------------------------------------------------------------------------

# Part 61 --- Production Runbooks

## 83. Runbook --- Duplicate Worker Execution

Pause new dispatch for the affected resource. Correlate worker IDs, acquisition times, renewal outcomes, pauses and failover events. Reconcile effects against the authoritative operation ledger. Test the repair with overlapping attempts before resuming.

------------------------------------------------------------------------

## 84. Runbook --- Stuck Lock

Inspect scoped PTTL and sanitized worker metadata. Check for unintended renewal loops or persistent keys. Quiesce affected workers and follow approved incident recovery. Confirm normal reacquisition and monitoring before resuming.

------------------------------------------------------------------------

## 85. Runbook --- Renewal Failure

Stop new protected requests immediately. Record the outcome and elapsed budget without secrets. Check connectivity, latency and scheduler pauses. Verify downstream rejection and reconcile uncertain effects before starting any new grant.

------------------------------------------------------------------------

## 86. Runbook --- Lock Contention Storm

``` text
1. Measure attempts/sec.
2. Measure success rate.
3. Measure wait time.
4. Identify hot lock.
5. Check critical-section duration.
6. Apply bounded retry.
7. Add exponential backoff/jitter.
8. Reduce worker concurrency if needed.
9. Revisit lock granularity/data model.
10. Confirm Redis load stabilizes.
```

------------------------------------------------------------------------

## 87. Runbook --- Stale Owner Incident

``` text
1. Identify old and new owner.
2. Confirm lease transition.
3. Identify stale operation.
4. Stop stale worker if possible.
5. Check fencing token.
6. Check downstream rejection behavior.
7. Reconcile authoritative state.
8. Add/repair fencing or version checks.
9. Reproduce pause/expiry scenario.
10. Close only after stale writes are rejected.
```

------------------------------------------------------------------------

# Part 62 --- Lock Design Template

## 88. Fields

``` text
Service:
Resource:
Correctness requirement:
Why a lock is needed:
Why authoritative-system constraint is insufficient:
Lock key:
Lock granularity:
Owner token format:
Lease TTL:
P50 work duration:
P95 work duration:
P99 work duration:
Renewal required?:
Renewal interval:
Max acquisition attempts:
Acquisition deadline:
Backoff:
Jitter:
Lost reply and late success handling:
Lease-loss behavior:
Release script:
Renewal script:
Fencing required?:
Fence recovery and high-water mark storage:
Downstream enforcement:
Redis topology:
Failover assumptions:
Idempotency:
Metrics:
Owner:
```

------------------------------------------------------------------------

# Part 63 --- Lease Sizing Worksheet

## 89. Record

``` text
Operation:
P50 duration:
P95 duration:
P99 duration:
Known max:
Network P99:
Redis latency P99:
Runtime pause allowance:
Safety margin:
Selected lease:
Renewal threshold:
Maximum renewal count and total runtime:
```

Do not derive lease duration from one average measurement.

------------------------------------------------------------------------

# Part 64 --- Lock Decision Checklist

## 90. Before Using Redis Lock

Ask:

``` text
Can one atomic Redis command solve it?
Can the authoritative database enforce it?
Can a unique constraint solve it?
Can optimistic concurrency solve it?
Can idempotency solve it?
Can queue partitioning serialize it?
Can duplicate work be tolerated?
Does stale work cause harm?
Can downstream enforce fencing?
```

Only then choose the coordination mechanism.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 91. Distributed Coordination

-   [ ] Lock requirement documented.
-   [ ] Simpler alternatives reviewed.
-   [ ] Lock key/granularity documented.
-   [ ] Acquisition uses atomic conditional set.
-   [ ] Unique ownership token used.
-   [ ] Lease TTL defined from measurements.
-   [ ] Ownership-safe release implemented.
-   [ ] Wrong-owner release tested.
-   [ ] Renewal is ownership-safe.
-   [ ] Renewal timing documented.
-   [ ] Renewal failure behavior documented.
-   [ ] Lease-too-short scenario tested.
-   [ ] Lease-too-long recovery tested.
-   [ ] Process-crash recovery tested.
-   [ ] Long-pause stale-owner scenario tested.
-   [ ] Retry attempts bounded.
-   [ ] Backoff implemented.
-   [ ] Jitter implemented.
-   [ ] Contention tested.
-   [ ] Hot-lock behavior tested.
-   [ ] Redis-unavailable behavior tested.
-   [ ] Failover assumptions reviewed.
-   [ ] Fencing evaluated for correctness-sensitive work.
-   [ ] Downstream fencing enforcement tested where required.
-   [ ] External operation idempotency reviewed.
-   [ ] Lost replies, late successes and fence recovery tested.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 92. Questions

You should be able to answer:

1.  What problem does a distributed lock solve?
2.  Why use `SET NX` for acquisition?
3.  Why must a lock have a TTL?
4.  What is a lease?
5.  Why use a unique ownership token?
6.  Why is unconditional `DEL` unsafe?
7.  What is ownership-safe release?
8.  How should lease TTL be selected?
9.  What happens when a lease is too short?
10. What happens when a lease is too long?
11. Why must renewal verify ownership?
12. Why should renewal happen before the last moment?
13. What should a worker do when ownership cannot be proven?
14. What is a stale owner?
15. Why does lock expiration not stop old work?
16. What is a fencing token?
17. How does fencing protect against stale owners?
18. Why must the downstream system enforce fencing?
19. Why can lock contention cause a retry storm?
20. Why use backoff and jitter?
21. Does a basic lock guarantee fairness?
22. Why keep the critical section small?
23. What is a hot lock?
24. Why is cache-loader coordination different from strict external
    correctness?
25. What should happen when Redis is unavailable?
26. Why do failover assumptions matter?
27. What is the safety-vs.-availability tradeoff?
28. When should an authoritative database constraint be preferred?
29. When can idempotency replace locking?
30. What must pass before a Redis lock is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 93. Lab Completion

-   [ ] Acquired lock with `SET NX`.
-   [ ] Used unique ownership token.
-   [ ] Used TTL-based lease.
-   [ ] Implemented safe release.
-   [ ] Tested wrong-owner release.
-   [ ] Reproduced expiry/new-owner race.
-   [ ] Verified old owner cannot release new owner's lock.
-   [ ] Implemented safe renewal.
-   [ ] Tested old-owner renewal rejection.
-   [ ] Added bounded acquisition retry.
-   [ ] Added exponential backoff.
-   [ ] Added jitter.
-   [ ] Reviewed lease sizing.
-   [ ] Modeled grant-bound sequence allocation offline.
-   [ ] Reviewed cluster key placement.
-   [ ] Simulated downstream fencing.
-   [ ] Rejected stale fencing token.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed lock design template.
-   [ ] Completed lease sizing worksheet.
-   [ ] Completed lock decision checklist.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 94. Lab Cleanup

The model exits with only in-memory state. The live success path releases the exact owned key. On errors, stop all lab activity, isolate the run and allow the TTL to expire after the last possible mutation. A delayed SET or renewal may execute after timeout. Verify absence through approved scoped diagnostics if the exact key is available. Otherwise have the lab owner verify disposal of the isolated environment. Never sweep a prefix, delete a successor or reset a fencing sequence.

------------------------------------------------------------------------

# 95. Key Takeaways

1.  Redis locks are coordination mechanisms, not universal correctness
    guarantees.
2.  Acquire a basic lease atomically with a conditional `SET` and TTL.
3.  Every ownership-sensitive lock should use a unique token.
4.  Unconditional lock deletion is unsafe.
5.  Release must compare ownership and delete atomically.
6.  Lease duration must be based on measured work duration and failure
    margins.
7.  Short leases risk concurrent owners; long leases delay crash
    recovery.
8.  Renewal must verify current ownership.
9.  A worker that cannot prove ownership should stop assuming it owns
    the resource.
10. Lock expiration does not terminate the old worker.
11. A stale owner can continue external work after losing its lease.
12. Fencing tokens allow a capable downstream resource to reject stale
    owners.
13. Fencing works only when the downstream system enforces token
    ordering.
14. Contended locks require bounded retries, backoff, and jitter.
15. Basic `SET NX` locking does not guarantee strict fairness.
16. Critical sections and lock scope should remain small.
17. Hot locks are workload-design problems, not merely Redis capacity
    problems.
18. Redis outages, process pauses, partitions, and failovers must be
    part of the design.
19. Database constraints, optimistic concurrency, idempotency, or queue
    partitioning may be safer than a distributed lock.
20. Production readiness requires ownership-safe operations, lease-loss
    handling, stale-owner protection, failure testing, observability,
    and runbooks.

------------------------------------------------------------------------

# 96. References

- [Distributed locks and failure assumptions](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/)
- [SET options and replies](https://redis.io/docs/latest/commands/set/)
- [PEXPIRE](https://redis.io/docs/latest/commands/pexpire/)
- [PTTL return values](https://redis.io/docs/latest/commands/pttl/)
- [WAIT and replication limits](https://redis.io/docs/latest/commands/wait/)
- [Redis Lua API](https://redis.io/docs/latest/develop/programmability/lua-api/)
- [Redis Cluster hash slots](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [Key eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- [Redis Software replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)

Continue to [Chapter 25 — Redis Rate Limiting, Quotas & Traffic Protection](25-redis-rate-limiting-quotas-traffic-protection.md).

------------------------------------------------------------------------

# Next Chapter

[Chapter 25 — Redis Rate Limiting, Quotas & Traffic Protection](25-redis-rate-limiting-quotas-traffic-protection.md)

Chapter 25 will cover:

-   fixed-window limiting
-   sliding-window concepts
-   token bucket
-   leaky-bucket concepts
-   atomic counters
-   TTL handling
-   Lua-based bounded decisions
-   per-user/per-tenant limits
-   burst control
-   distributed clients
-   hot-key risk
-   fail-open vs. fail-closed behavior
-   observability
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
