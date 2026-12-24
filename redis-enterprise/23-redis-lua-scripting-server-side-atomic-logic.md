# Chapter 23 — Redis Lua Scripting & Server-Side Atomic Logic

[← Previous · 22](22-redis-transactions-watch-atomic-update-patterns.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 24 →](24-redis-distributed-locks-leases-coordination-patterns.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 3 — Application Reliability & Command Engineering\
**Level:** Intermediate → Production Redis Atomic Logic Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** EVAL, EVALSHA, KEYS/ARGV, atomic compare-and-set,
conditional updates, ownership-safe lock release, script caching,
NOSCRIPT recovery, bounded execution, blocking-risk analysis, cluster
key placement, failure injection, observability, troubleshooting,
runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Some Redis operations require several logical steps to happen
atomically.

Example:

``` text
read value
compare value
conditionally update value
```

Doing this entirely from the client creates a race window:

``` text
GET
network
application logic
network
SET
```

Lua scripting allows bounded logic to execute on the Redis server as one
atomic script execution.

By the end, you should be able to:

-   Explain Redis Lua scripting.
-   Use `EVAL`.
-   Use `EVALSHA`.
-   Pass keys through `KEYS`.
-   Pass values through `ARGV`.
-   Implement atomic compare-and-set.
-   Implement conditional delete.
-   Release locks safely using ownership tokens.
-   Understand script caching.
-   Recover from `NOSCRIPT`.
-   Keep scripts small and bounded.
-   Understand blocking risk.
-   Avoid unbounded scans/loops.
-   Understand cluster key-placement constraints.
-   Compare Lua with transactions and built-in commands.
-   Observe script latency and failures.
-   Inject script failure scenarios.
-   Troubleshoot production scripting incidents.
-   Build production runbooks and acceptance criteria.

------------------------------------------------------------------------

# 2. Core Production Principle

Start with one supported atomic command. Use a script when a decision and its mutations must share one Redis execution boundary. Define the invariant, input sizes, maximum Redis calls and response contract before writing code.

Review [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md) for the TLS connector, [Chapter 19](19-redis-ttl-strategy-expiration-engineering-data-freshness.md) for freshness deadlines, [Chapter 20](20-redis-cache-invalidation-consistency-change-propagation.md) for revision guards, [Chapter 21](21-redis-pipelining-batching-round-trip-optimization.md) for partial pipeline results and [Chapter 22](22-redis-transactions-watch-atomic-update-patterns.md) for WATCH. The exercises use short-lived synthetic strings. The offline tests run without a database. Live acceptance remains separate.

------------------------------------------------------------------------

# Part 1 --- Why Server-Side Logic

## 3. Client-Side Race

Unsafe:

``` text
Client A GET -> owner-A

Client B changes key -> owner-B

Client A DEL
```

Client A may delete Client B's state.

The compare and delete must be atomic.

------------------------------------------------------------------------

# Part 2 --- Lua Atomicity

## 4. Script Execution

Redis serializes a script with respect to other clients on the executing server. This prevents a competing write between a comparison and its conditional update. It also delays other requests on that server. Other shards can continue doing work.

**A runtime error can leave earlier writes in place.** For example, if a script updates a string and then issues a list command against it, the list command fails and the string change remains. Validate first and aim for one final mutation. A client timeout cannot cancel an already running script. Replication, failover durability and source-system consistency require their own design.

------------------------------------------------------------------------

# Part 3 --- EVAL

## 5. Basic Syntax

The command form is `EVAL script numkeys key ... arg ...`. Redis assigns the next numkeys arguments to the one-based KEYS array and the remainder to ARGV. An EVAL script runs in Redis's sandboxed Lua 5.1 environment. Use local variables and pass changing values as parameters. Avoid interpolating caller input into source.

------------------------------------------------------------------------

# Part 4 --- KEYS

## 6. Key Arguments

In `EVAL "return redis.call('GET', KEYS[1])" 1 sample`, KEYS[1] is the literal key name `sample`. Every key the script accesses must be explicitly supplied as a key. Never derive additional keys from stored data, ARGV, or a scan. Commands in this section show syntax. Section 51 supplies disposable keys for the live exercise.

------------------------------------------------------------------------

# Part 5 --- ARGV

## 7. Non-Key Arguments

With `EVAL "return ARGV[1]" 0 hello`, ARGV[1] contains the string `hello`. Pass expected values, limits and tokens as arguments. Validate arity, byte length, encoding and range before conversion. ARGV is visible to the server and may appear in diagnostic output. Redact secrets and ownership tokens.

------------------------------------------------------------------------

# Part 6 --- Basic SET Script

## 8. Example

A script containing only `return redis.call("SET", KEYS[1], ARGV[1])` adds no comparison. Ordinary SET replaces the value and clears an existing TTL unless expiry options are supplied. Choose an explicit lifetime or preserve an eligible existing deadline. Never hard-code a success result after a conditional write.

------------------------------------------------------------------------

# Part 7 --- Prefer Built-In Commands

## 9. Do Not Script What Redis Already Solves

Use INCR when initialization from zero, signed 64-bit increment and an unchanged existing TTL fit the use case. A missing key is created without expiry. Even an atomic increment may be applied twice if a client retries after losing the reply.

Redis Open Source 8.4 introduced `SET key replacement IFEQ expected KEEPTTL` and `DELEX key IFEQ token`. These can simplify equality-based replacement and release. Verify the Redis Software database version, command support and client before adoption. The lab adds expiry checks and uses a baseline of engine 7.0+ for PEXPIRETIME verification.

------------------------------------------------------------------------

# Part 8 --- Compare-and-Set

## 10. Requirement

Suppose two readers see v1. Only a reader that still sees v1 at the time of its mutation may replace it. Checking and writing in separate requests leaves a gap. Value equality can also miss an intervening v1 → v2 → v1 change. Use non-reused revisions and fence old generations after delete, restore or failover where that history matters.

------------------------------------------------------------------------

# Part 9 --- CAS Script

## 11. Lua

Save as `cas.lua`. Each marker is a lowercase v followed by exactly 20 decimal digits within the unsigned 64-bit range. Comparing equal-width decimal strings preserves exact order even for adjacent versions above 2^53. Reject malformed, missing, persistent and non-increasing states. Check STRLEN before GET to bound the string copied into Lua. A wrong Redis type raises a command error. The single conditional SET requires an existing key and retains the original deadline.

```lua
local function valid(v)
    return #v == 21 and string.match(v, "^v%d+$") ~= nil
        and string.sub(v, 2) <= "18446744073709551615"
end
if #KEYS ~= 1 or #ARGV ~= 2 or not valid(ARGV[1])
    or not valid(ARGV[2]) or ARGV[2] <= ARGV[1] then
    return "INVALID"
end
local ttl = redis.call("PTTL", KEYS[1])
if ttl == -2 then return "MISSING" end
if ttl <= 0 then return "BAD_EXPIRY" end
if redis.call("STRLEN", KEYS[1]) ~= 21 then return "BAD_STATE" end
local old = redis.call("GET", KEYS[1])
if not old then return "MISSING" end
if not valid(old) then return "BAD_STATE" end
if old ~= ARGV[1] then return "MISMATCH" end
if not redis.call("SET", KEYS[1], ARGV[2], "XX", "KEEPTTL") then
    return "MISSING"
end
return "UPDATED"
```

UPDATED confirms replacement. MISMATCH means the current marker differs. INVALID covers malformed input or non-increasing proposals. BAD_STATE, BAD_EXPIRY and MISSING require the caller to review state. A revision marker alone cannot prove source currency, correct tenant identity or the absence of an intervening generation change.

------------------------------------------------------------------------

# Part 10 --- Conditional Delete

## 12. Requirement

Delete a key only if the caller still owns it.

Concept:

``` text
if current token == my token
    delete
```

This is essential for ownership-safe lock release.

------------------------------------------------------------------------

# Part 11 --- Safe Lock Release

## 13. Script

Save as `release.lua`. A successful release requires a matching 32-character lowercase hex token on a live expiring string. A missing key or a mismatched token produces no delete. The lab limits both ownership tokens and Redis string size before comparing.

```lua
if #KEYS ~= 1 or #ARGV ~= 1 or #ARGV[1] ~= 32
    or not string.match(ARGV[1], "^[0-9a-f]+$") then
    return "INVALID"
end
local ttl = redis.call("PTTL", KEYS[1])
if ttl == -2 then return "MISSING" end
if ttl <= 0 then return "BAD_EXPIRY" end
if redis.call("STRLEN", KEYS[1]) ~= 32 then return "BAD_STATE" end
if redis.call("GET", KEYS[1]) ~= ARGV[1] then return "NOT_OWNER" end
if redis.call("DEL", KEYS[1]) == 1 then return "RELEASED" end
return "MISSING"
```

RELEASED means this invocation removed the key. NOT_OWNER and MISSING deny release. INVALID, BAD_STATE or BAD_EXPIRY require investigation. Never convert any of those outcomes into an unconditional delete.

------------------------------------------------------------------------

# Part 12 --- Why Plain DEL Is Unsafe

## 14. Timeline

A acquires with token A, stalls and loses its lease. B acquires the same key with token B. When A resumes, a separate GET followed by DEL can remove B's key. An atomic comparison of A's token with the current value leaves B's key intact.

This protection covers the Redis release only. A paused worker might still write to the protected resource after losing the lease. Where stale writes matter, require the resource to reject obsolete fencing tokens or use an authoritative conditional update. Evaluate asynchronous failover and partitions separately in [Chapter 24](24-redis-distributed-locks-leases-coordination-patterns.md).

------------------------------------------------------------------------

# Part 13 --- Unique Ownership Tokens

## 15. Token

Generate a fresh high-entropy token for each acquisition, including a later acquisition by the same process. The lab uses Python secrets.token_hex(16). Keep tokens out of logs and metric labels. A timed-out acquisition leaves ownership uncertain. Do not begin protected work until ownership and remaining validity are proven. A random ownership token has no monotonic ordering for downstream fencing.

------------------------------------------------------------------------

# Part 14 --- Script Return Values

## 16. Keep Contracts Clear

The three examples return explicit status strings. The Python runner expects bytes because the Chapter 11 connector disables response decoding. With the default RESP2 conversion inside a script, a missing GET maps to Lua false, status replies are tables with an ok field, and protected Redis errors have an err field. Lua treats zero as true. Test DEL's count explicitly. Lua numbers returned through RESP2 become integers, and a nil hole can truncate an array. Review client RESP version and redis.setresp when changing the contract.

Distinguish a returned business rejection, a Redis error and a missing reply. Neither a runtime error nor a transport failure proves that all mutations were skipped.

------------------------------------------------------------------------

# Part 15 --- EVALSHA

## 17. Script Digest

Redis identifies cached EVAL scripts by the SHA1 digest of the exact source bytes. SCRIPT LOAD caches the source without running it. EVALSHA uses that identifier with the same numkeys, keys and arguments as EVAL. Even a newline change can select a different cache entry. Store reviewed source with the application so every instance can recover.

------------------------------------------------------------------------

# Part 16 --- SCRIPT LOAD

## 18. Example

For a regular redis-py client, `sha = client.script_load(source)` returns the digest. Then `client.evalsha(sha, 1, key, expected, replacement)` invokes the cached CAS. Cache availability depends on the node handling the call. A load on one node does not prove coverage after routing changes.

------------------------------------------------------------------------

# Part 17 --- NOSCRIPT

## 19. Cache Miss

A genuine server NOSCRIPT for EVALSHA means the requested script was unavailable on that execution target. Restarts, failover, routing changes and cache flushes can cause misses. Starting with Redis 7.4, scripts introduced by EVAL or EVAL_RO may also be evicted using LRU. Check INFO evicted_scripts where supported. This eviction rule applies specifically to those introduction paths. Keep script bodies constant and parameterize values to limit cache churn.

------------------------------------------------------------------------

# Part 18 --- NOSCRIPT Recovery

## 20. Common Pattern

For an individual EVALSHA call with verified no automatic replay and a script that never generates a custom NOSCRIPT error, handle the typed cache-miss response with one direct EVAL of the reviewed source and the same keys and arguments. Return its result. Never run a second invocation after a successful fallback. A timeout during either attempt leaves a potentially applied operation. Reconcile it through durable business evidence before any replay.

A pipelined miss is reported after subsequent commands may have executed. Use parameterized EVAL when ordering requires it or verify the exact client's preload behavior. Replaying a whole batch can duplicate other effects. An EXEC-time script error can also coexist with successful neighboring commands.

------------------------------------------------------------------------

# Part 19 --- Script Registration

## 21. redis-py

On a regular redis-py client, `client.register_script(source)` creates a callable. Calling it with explicit keys and args normally tries EVALSHA and handles a script-cache miss by loading and invoking the script. Registration alone does not guarantee every node has the source. Verify installed SDK behavior, cluster pipeline support, routing, authentication and transport retry settings. The helper and the explicit EVAL fallback are separate invocation paths in this lab.

------------------------------------------------------------------------

# Part 20 --- Script Blocking Risk

## 22. Atomic Means Other Work Waits

A long script can delay requests on its executing server. Crossing the configured busy threshold permits Redis to respond to ordinary requests with BUSY. The threshold does not automatically terminate a script. A shorter client timeout can start a retry storm while the original script still runs. Bound work before deployment and monitor end-to-end latency by shard.

------------------------------------------------------------------------

# Part 21 --- Bounded Loops

## 23. Safe Principle

Set limits on the number of keys, iterations, per-iteration command complexity, input bytes, collection cardinality and reply size. Even a ten-iteration loop is expensive if each call reads an entire large collection. The three scripts use no loops and bound stored strings before GET. Their largest successful path uses four Redis calls.

------------------------------------------------------------------------

# Part 22 --- Avoid Keyspace Scans in Scripts

## 24. Dangerous Design

Keep bulk discovery and processing outside Lua. An entire SCAN loop inside one script monopolizes its execution context. For an approved offline audit, use a bounded external cursor, scope and rate limits, duplicate handling and explicit completion tracking. SCAN COUNT is advisory and a moving dataset can change during the scan.

------------------------------------------------------------------------

# Part 23 --- Large Collections

## 25. Collection Work

Even when a script touches one Redis key, an operation against a huge
collection may still be expensive.

Review:

``` text
collection cardinality
command complexity
response size
script loop count
```

Chapter 18 big-key engineering remains relevant.

------------------------------------------------------------------------

# Part 24 --- Large Responses

## 26. Return Only What Is Needed

Do not make a script return massive datasets merely because it can
access them.

Large responses increase:

``` text
network
client memory
serialization
latency
```

------------------------------------------------------------------------

# Part 25 --- Error Handling

## 27. redis.call

redis.call raises a Redis command error to the script. An uncaught error terminates the script and reaches the client. Earlier writes survive. For example, STRLEN on a list fails before any mutation in these scripts. Avoid logging the raw error if it contains arguments or sensitive key identifiers.

------------------------------------------------------------------------

# Part 26 --- redis.pcall

## 28. Protected Call

redis.pcall returns a Redis command error as a Lua table. With the default reply conversion, inspect `type(reply) == "table" and reply.err`. Return an explicit reviewed error or stop before unsafe mutation. A successful status reply can also be a table. Protected calls do not undo earlier writes or catch arbitrary Lua programming errors.

------------------------------------------------------------------------

# Part 27 --- Script Validation

## 29. Validate Inputs

Validate the number of keys/arguments and bound their lengths at the caller before sending, then enforce the semantic constraints again in Lua. Check canonical representation before tonumber. Reject negative increments, fractions, scientific notation, oversized inputs and malformed state. Provision least-privilege command and key access for the script and every Redis call. Script arguments cannot authenticate a tenant or authorize a new limit by themselves.

------------------------------------------------------------------------

# Part 28 --- TTL in Scripts

## 30. Conditional Update With Expiration

To establish a new lifetime, prefer one SET with EX/PX or an approved absolute deadline in EXAT/PXAT. A SET followed by a failed EXPIRE can leave a persistent value even inside Lua. For the exercises, reject PTTL -2 (missing), -1 (persistent), and zero (insufficient remaining lifetime). Use XX KEEPTTL to avoid recreation or resetting the physical deadline. Source freshness still needs an independently verified observation time and hard serving cutoff.

------------------------------------------------------------------------

# Part 29 --- Counter Bounds

## 31. Example Use Case

Save as `counter.lua`. The synthetic counter must exist with positive remaining lifetime. Current value is canonical decimal 0 through 999,999,999. Step and limit are canonical decimal 1 through 999,999,999. The range keeps intermediate numbers exact. Test step against the remaining allowance before adding. The caller must provide a trusted, consistent limit across writers. Use a protected policy source if callers can choose their own arguments.

```lua
local function uint(s)
    if #s > 9 or not string.match(s, "^%d+$")
        or (#s > 1 and string.sub(s, 1, 1) == "0") then return nil end
    return tonumber(s)
end
if #KEYS ~= 1 or #ARGV ~= 2 then return "INVALID" end
local step, limit = uint(ARGV[1]), uint(ARGV[2])
if not step or step == 0 or not limit or limit == 0 then return "INVALID" end
local ttl = redis.call("PTTL", KEYS[1])
if ttl == -2 then return "MISSING" end
if ttl <= 0 then return "BAD_EXPIRY" end
if redis.call("STRLEN", KEYS[1]) > 9 then return "BAD_STATE" end
local old = redis.call("GET", KEYS[1])
if not old then return "MISSING" end
local n = uint(old)
if not n or n > limit then return "BAD_STATE" end
if step > limit - n then return "LIMIT" end
local next_value = string.format("%d", n + step)
if not redis.call("SET", KEYS[1], next_value, "XX", "KEEPTTL") then
    return "MISSING"
end
return "APPLIED"
```

APPLIED confirms one increment. LIMIT leaves the value unchanged. INVALID indicates caller error, BAD_STATE covers malformed or already over-limit stored data, and BAD_EXPIRY or MISSING stops the operation. An unknown reply after mutation requires reconciliation. The script supplies no operation-ID deduplication.

------------------------------------------------------------------------

# Part 30 --- Rate-Limit Building Blocks

## 32. Script Use

Lua is commonly useful for bounded rate-limit state transitions.

But a production rate limiter also requires:

``` text
time semantics
failure behavior
key distribution
TTL
observability
capacity
```

Do not reduce rate limiting to a copied script without reviewing the
full design.

------------------------------------------------------------------------

# Part 31 --- Transactions vs. Lua

## 33. WATCH/MULTI

WATCH protects a predicate read on the pinned connection through EXEC. Use a fresh read after a proven watch abort. A redis-py WatchError can also arise from connection failure, so an exception after possible dispatch needs outcome verification before replay. See Chapter 22 for the distinction.

------------------------------------------------------------------------

## 34. Lua

``` text
send bounded logic
Redis reads + decides + writes atomically
return result
```

This can reduce race windows and round trips.

------------------------------------------------------------------------

# Part 32 --- When WATCH Is Better

## 35. Consider WATCH When

Consider WATCH for a small, side-effect-free client calculation with limited contention and a short read-to-EXEC interval. External calls extend the window and have independent failure semantics. Keep irreversible operations out of callbacks that may run again.

------------------------------------------------------------------------

# Part 33 --- When Lua Is Better

## 36. Consider Lua When

``` text
logic is small
all required state is in Redis
atomic read/compare/write is needed
extra client round trips are undesirable
```

------------------------------------------------------------------------

# Part 34 --- Cross-System Boundary

## 37. Lua Cannot Make External Systems Atomic

The Redis Lua sandbox does not provide an ordinary application environment for remote calls. A script cannot commit a PostgreSQL change, a broker event and Redis state as one unit. Use source-owned transactions, durable operation IDs and reconciliation when business operations span systems. On modern Redis, script effects are replicated. Redis 7 removed verbatim script replication. Replication still has failover limits.

------------------------------------------------------------------------

# Part 35 --- Cluster / Sharded Redis

## 38. Key Declaration

Supply every accessed key through KEYS, including read-only dependencies. Verify the Redis Software proxy or OSS Cluster API and client support. For portable multi-key scripts in Redis Cluster, place all keys in one compatible slot. Redirects or failover can change cache availability and outcome certainty. These examples each use one key and a regular primary-routed client. Verify Active-Active-specific restrictions separately.

------------------------------------------------------------------------

# Part 36 --- Hash Tags

## 39. Example

``` text
account:{1001}:balance
account:{1001}:limit
```

can place related keys into the same Redis Cluster slot.

This can support valid multi-key atomic operations.

------------------------------------------------------------------------

# Part 37 --- Hot-Slot Risk

## 40. Balance

Do not put unrelated workload under one hash tag merely to make
scripting convenient.

Example anti-pattern:

``` text
{global}:user:1
{global}:user:2
{global}:user:3
...
```

This can concentrate workload.

------------------------------------------------------------------------

# Part 38 --- Script Deployment

## 41. Treat Scripts as Code

Keep exact source bytes, purpose, owner, deployment version, required commands, ACL scope, result contract, rollback procedure and regression tests together. Use a canary with latency, error, and correctness thresholds. Avoid generating a different source per request. Redis Functions (engine 7+) have a separate library deployment and persistence lifecycle, subject to product support. EVAL scripts remain application-managed.

------------------------------------------------------------------------

# Part 39 --- Script Versioning

## 42. Version Behavior

Maintain compatibility across rolling upgrades. Document key schema, version ordering, missing/expired states, error conventions, TTL effects and output types. A code rollback does not restore mutated data. Plan a compatible state transition or scoped repair before reverting. Verify source identity and support both old and new callers during cutover.

------------------------------------------------------------------------

# Part 40 --- Observability

## 43. Application Metrics

Count logical operations separately from EVALSHA attempts, cache misses, fallback invocation and success, business rejection, runtime or ACL errors, BUSY, transport unknowns, and reconciliation outcomes. Track end-to-end latency, attempts per operation and response bytes with bounded workload labels. A rejected counter increment and a failed network call require different responses.

------------------------------------------------------------------------

## 44. Per-Script Metrics

Use a bounded script identifier such as:

``` text
lock_release
cas_update
bounded_counter
```

Avoid unbounded SHA/key labels.

------------------------------------------------------------------------

## 45. Redis Metrics

Correlate client latency with per-shard CPU and request rates, commandstats, errorstats, memory, script cache size and evicted_scripts where available. SLOWLOG captures server execution time and excludes client I/O. Restrict access and redact arguments before exporting. Compare counters over aligned windows and account for restarts. Measure the actual distribution of work across shards.

------------------------------------------------------------------------

# Part 41 --- Hands-On Lab

## 46. Objectives

Run the offline Lua checks and Python client scenarios first. They exercise the actual example scripts against simulated commands and the runner against a mock client. The separate live exercise uses three short-lived strings, one per script. A real WATCH comparison, simultaneous writers, outages and cluster load require staging measurements.

------------------------------------------------------------------------

## 47. Prerequisites

Save the three files from sections 11, 13 and 31 in one directory. Use Python 3.10+ and a local Lua interpreter for the offline work. The local test harness uses loadfile and globals outside Redis. Never submit the harness to EVAL.

For the optional live exercise, use an exclusive disposable database, an approved primary-routed endpoint, engine 7+ with the required command support and a compatible redis-py installation. Place Chapter 11's verified TLS connector ttl_connection.py in the same directory. Confirm endpoint, ACL scope and effective no-automatic-retry behavior. Required operations include PING, SET NX EX, SET XX KEEPTTL, GET, STRLEN, PTTL, PEXPIRETIME, DEL, UNLINK, EXISTS, SCRIPT LOAD, EVAL and EVALSHA. No shared keys, script flush, stress traffic or secret output is needed.

------------------------------------------------------------------------

# Part 42 --- Basic EVAL Lab

## 48. Return Constant

``` redis
EVAL "return 42" 0
```

Expected:

``` text
42
```

------------------------------------------------------------------------

## 49. Read Key

The marker created by section 51 is passed as KEYS[1]. Its initial 21-byte revision ends in 1. The CAS verifies the current marker, and the client reads it after the update to confirm the exact new bytes. If it is missing or of an unexpected type, stop the exercise.

------------------------------------------------------------------------

# Part 43 --- ARGV Lab

## 50. Echo Argument

For the counter, pass one key followed by the step and limit. For example, a step of 3 and limit of 10 arrive as string arguments in ARGV[1] and ARGV[2]. The script validates them before computing a new count. Do not pass dynamic code or a hidden second key.

------------------------------------------------------------------------

# Part 44 --- Python Lab

## 51. Create `chapter23_lua_lab.py`

Save as `chapter23_lua_lab.py`. Running this file directly connects to Redis. To work offline, save it and run only the test commands in section 52. It imports the Redis client and connector only in the live entry point.

The runner loads unmodified script bytes, creates up to three run-specific keys with NX EX, checks replies and compares absolute expirations. It never displays a token. The exceptional cleanup path for a lease also compares ownership before deletion. The counter uses the standard registered helper, while CAS demonstrates the explicit cache-miss fallback.

```python
from pathlib import Path
from secrets import token_hex


def cached(client, source, sha, key, args, no_script):
    # Only for these reviewed scripts, which never emit a custom NOSCRIPT.
    try:
        return client.evalsha(sha, 1, key, *args)
    except no_script:
        # One direct fallback on the same key. No second EVALSHA.
        return client.eval(source, 1, key, *args)


def require(ok):
    if not ok:
        raise RuntimeError("lab result incomplete")


def run(client, no_script):
    cas, release, counter = [
        Path(__file__).with_name(name + ".lua").read_bytes()
        for name in ("cas", "release", "counter")
    ]
    prefix = ("tutorial:chapter23:" + token_hex(16) + ":").encode()
    owned = []
    pending = None
    token = token_hex(16).encode()
    lease = prefix + b"lease"

    def create(key, value):
        nonlocal pending
        pending = key
        result = client.set(key, value, nx=True, ex=120)
        if result is None or result is False:
            pending = None
            raise RuntimeError("collision")
        require(result is True)
        owned.append(key)
        pending = None

    def deadline(key):
        value = client.execute_command("PEXPIRETIME", key)
        require(type(value) is int and value > 0)
        return value

    marker, count = prefix+b"marker", prefix+b"count"
    v1, v2, v3 = [f"v{n:020d}".encode() for n in (1,2,3)]
    try:
        create(marker, v1)
        expires = deadline(marker)
        sha = client.script_load(cas)
        require(cached(client, cas, sha, marker, (v1,v2), no_script) == b"UPDATED")
        require(client.get(marker) == v2)
        require(cached(client, cas, sha, marker, (v1,v3), no_script) == b"MISMATCH")
        require(client.get(marker) == v2 and deadline(marker) == expires)
        create(lease, token)
        other = (b"0" if token[:1] != b"0" else b"1") + token[1:]
        require(client.eval(release, 1, lease, other) == b"NOT_OWNER")
        require(client.get(lease) == token)
        require(client.eval(release, 1, lease, token) == b"RELEASED")
        require(client.exists(lease) == 0)
        owned.remove(lease)
        create(count, b"0")
        expires = deadline(count)
        increment = client.register_script(counter)
        for step, status, value in [(3,b"APPLIED",b"3"), (4,b"APPLIED",b"7"),
                                    (5,b"LIMIT",b"7")]:
            require(increment(keys=[count], args=[step,10]) == status)
            require(client.get(count) == value and deadline(count) == expires)
    finally:
        failed = pending is not None
        for key in owned:
            try:
                if key == lease:
                    # Always recheck token, even on exceptional cleanup.
                    require(client.eval(release, 1, key, token)
                            in (b"RELEASED", b"MISSING"))
                else:
                    require(client.unlink(key) in (0,1))
                require(client.exists(key) == 0)
            except Exception:
                failed = True
        if failed:
            raise RuntimeError("isolate disposable database for owner review")
    return "CAS, lease release, counter, expiry and cleanup verified"


if __name__ == "__main__":
    try:
        from redis.exceptions import NoScriptError
        from ttl_connection import connect_approved
        client = connect_approved("DISPOSABLE LUA LAB")
        try:
            print(run(client, NoScriptError))
        finally:
            client.close()
    except Exception:
        raise SystemExit("Incomplete lab. Stop, isolate the database if uncertain "
                         "and review sanitized evidence before any further run.") from None
```

------------------------------------------------------------------------

# Part 45 --- Run Lab

## 52. Execute

Save this local harness as `test23.lua`. It records the mutation count and resulting value for every case. The mock checks the XX and KEEPTTL arguments. Only a deployed engine can confirm the resulting expiration behavior.

```lua
-- Local Lua only. Run from the directory containing the three scripts.
local cas = assert(loadfile("cas.lua"))
local release = assert(loadfile("release.lua"))
local counter = assert(loadfile("counter.lua"))
local checks = 0
local function check(ok)
    assert(ok)
    checks = checks + 1
end
local function test(script, before, ttl, args, status, after, vanish)
    local value, writes = before, 0
    KEYS, ARGV = {"synthetic"}, args
    redis = {call = function(cmd, key, new, xx, keep)
        assert(key == KEYS[1])
        if cmd == "PTTL" then return ttl end
        if cmd == "STRLEN" then return #value end
        if cmd == "GET" then return value end
        if cmd == "DEL" then
            writes, value = writes + 1, false
            return 1
        end
        assert(cmd == "SET" and xx == "XX" and keep == "KEEPTTL")
        if vanish then value = false return false end
        writes, value = writes + 1, new
        return {ok="OK"}
    end}
    check(script() == status)
    check(value == after)
    check(writes == ((status == "UPDATED" or status == "APPLIED"
                      or status == "RELEASED") and 1 or 0))
    return value
end
local a,b = string.rep("a",32), string.rep("b",32)
local v,w = "v00009007199254740992", "v00009007199254740993"
test(cas,v,100,{v,w},"UPDATED",w)
test(cas,w,100,{v,w},"MISMATCH",w)
test(cas,w,100,{w,v},"INVALID",w)
test(cas,v,100,{v,"v18446744073709551616"},"INVALID",v)
test(cas,v,100,{v,w},"MISSING",false,true)
test(cas,false,-2,{v,w},"MISSING",false)
test(cas,v,-1,{v,w},"BAD_EXPIRY",v)
test(cas,"bad",100,{v,w},"BAD_STATE","bad")
test(release,b,100,{a},"NOT_OWNER",b)
test(release,b,100,{b},"RELEASED",false)
test(release,false,-2,{b},"MISSING",false)
test(release,b,-1,{b},"BAD_EXPIRY",b)
test(release,b,100,{""},"INVALID",b)
for _,x in ipairs({"","-1","1.5","01","0","1e3","1000000000"," 1"}) do
    test(counter,"0",100,{x,"10"},"INVALID","0")
    test(counter,"0",100,{"1",x},"INVALID","0")
end
test(counter,false,-2,{"1","10"},"MISSING",false)
test(counter,"0",0,{"1","10"},"BAD_EXPIRY","0")
test(counter,"0",-1,{"1","10"},"BAD_EXPIRY","0")
test(counter,"01",10,{"1","10"},"BAD_STATE","01")
test(counter,"11",10,{"1","10"},"BAD_STATE","11")
test(counter,"0",10,{"1","10"},"MISSING",false,true)
test(counter,"999999998",10,{"1","999999999"},"APPLIED","999999999")
local state = "0"
for i=1,120 do
    state = test(counter,state,100,{"1","100"},i<=100 and "APPLIED" or "LIMIT",
                 tostring(math.min(i,100)))
end
for n=0,99 do
    for step=1,15 do
        local fits = n+step <= 100
        test(counter,tostring(n),100,{tostring(step),"100"},
             fits and "APPLIED" or "LIMIT",tostring(fits and n+step or n))
    end
end
print(checks .. " Lua assertions passed")
```

Save as `test23.py`. This mock tests client control flow separately from the Lua logic. A timeout after an applied increment must leave just one increment attempt. An exception during release must never trigger unconditional lease deletion.

```python
from chapter23_lua_lab import run

class Miss(Exception):
    pass

class Fake:
    def __init__(self, mode):
        self.mode = mode
        self.data = {}
        self.calls = []
        self.unlinked = []

    def set(self, key, value, nx, ex):
        assert nx and ex == 120
        if self.mode == "collision":
            self.data[key] = b"existing"
            return None
        self.data[key] = value
        if self.mode == "lost-create":
            raise TimeoutError()
        return True

    def execute_command(self, name, key):
        assert name == "PEXPIRETIME" and key in self.data
        return 1700000120000

    def get(self, key): return self.data.get(key)
    def exists(self, key): return int(key in self.data)
    def script_load(self, source): return "cached-id"

    def evalsha(self, sha, n, key, old, new):
        assert sha == "cached-id" and n == 1
        self.calls.append("sha")
        if self.mode in ("miss","lost-fallback") and len(self.calls) == 1:
            raise Miss()
        if self.mode == "server-error":
            raise RuntimeError("server error")
        if self.data[key] != old:
            return b"MISMATCH"
        self.data[key] = new
        if self.mode == "lost-reply":
            raise TimeoutError()
        return b"UPDATED"

    def eval(self, source, n, key, *args):
        assert n == 1
        if key.endswith(b":marker"):
            self.calls.append("fallback")
            assert self.data[key] == args[0]
            self.data[key] = args[1]
            if self.mode == "lost-fallback":
                raise TimeoutError()
            return b"UPDATED"
        assert key.endswith(b":lease")
        if self.mode == "new-owner":
            self.data[key] = b"replacement"
        if self.data.get(key) != args[0]: return b"NOT_OWNER"
        del self.data[key]
        return b"RELEASED"

    def register_script(self, source):
        def call(keys, args):
            self.calls.append("counter")
            n = int(self.data[keys[0]]) + args[0]
            if n > args[1]: return b"LIMIT"
            self.data[keys[0]] = str(n).encode()
            if self.mode == "lost-increment": raise TimeoutError()
            return b"APPLIED"
        return call

    def unlink(self, key):
        assert not key.endswith(b":lease")
        if self.mode == "cleanup-error": raise TimeoutError()
        self.unlinked.append(key)
        return int(self.data.pop(key, None) is not None)


if __name__ == "__main__":
    for mode in ("ok","miss","collision","lost-create","server-error","lost-reply",
                 "lost-fallback","new-owner","lost-increment","cleanup-error"):
        f = Fake(mode)
        try:
            result = run(f, Miss)
        except (RuntimeError, TimeoutError):
            assert mode not in ("ok","miss")
        else:
            assert mode in ("ok","miss") and "verified" in result and not f.data
        assert f.calls.count("fallback") == int(mode in ("miss","lost-fallback"))
        if mode in ("server-error","lost-reply","lost-fallback"):
            assert f.calls.count("sha") == 1
        if mode in ("collision","lost-create"):
            assert not f.unlinked and len(f.data) == 1
        if mode == "new-owner": assert list(f.data.values()) == [b"replacement"]
        if mode == "lost-increment": assert f.calls.count("counter") == 1
        if mode == "cleanup-error": assert len(f.data) == 2
    print("10 mock client scenarios passed")
```

From the directory containing all six files, run the offline tests with assertions enabled.

```bash
lua test23.lua
python test23.py
```

The expected output is `4968 Lua assertions passed` and `10 mock client scenarios passed`. During review the Lua harness ran through the local Lua 5.4 shared library. Redis embeds Lua 5.1, and the mock covers only the commands and responses modeled here.

For the optional live check after section 47 prerequisites, run the following separately.

```bash
python chapter23_lua_lab.py
```

Successful output should say `CAS, lease release, counter, expiry and cleanup verified`. Stop on incomplete or ambiguous results. An actual cache miss is exercised deterministically in the mock. A successful live run need not encounter one.

------------------------------------------------------------------------

# Part 46 --- Script Cache Lab

## 53. Load Script

Follow the runner from script_load to cached. SCRIPT LOAD does not execute a write. The first EVALSHA changes marker v1 to v2. The second invocation still expects v1 and must return MISMATCH. Confirm the stored revision stays at v2 and the absolute deadline stays unchanged. These are test expectations until the live procedure runs.

------------------------------------------------------------------------

# Part 47 --- NOSCRIPT Lab

## 54. Recovery Pattern

In test23.py the miss case raises a synthetic NoScriptError equivalent before the first invocation. The client calls EVAL once and accepts its result. The lost-fallback case applies the write then loses its reply. The runner stops without replay. Verify that a generic error or timeout never enters the fallback branch. No SCRIPT FLUSH is needed. An earlier unacknowledged attempt on a different target still requires reconciliation even if a later call reports a cache miss.

------------------------------------------------------------------------

# Part 48 --- register_script Lab

## 55. Client Helper

Follow register_script(counter) in the runner. Its returned callable receives a single key and the two numeric arguments. Confirm the status, value and expiry after every invocation. The mock substitutes the helper and verifies its use. Test actual redis-py cache loading and redirection with the deployed version before relying on it.

------------------------------------------------------------------------

# Part 49 --- Safe Lock Race Lab

## 56. Reproduce Old Owner

The Lua harness starts with B's token already stored and calls release with A's obsolete token. It expects NOT_OWNER, unchanged B and zero writes. It then verifies a matched release and the absent-key path. Python also simulates a replacement owner during exceptional cleanup. Actual elapsed lease expiry, delayed work and resource fencing remain staging tests.

------------------------------------------------------------------------

# Part 50 --- Bounded Counter Lab

## 57. Counter boundaries and concurrency test design

Starting at zero with limit 10, the runner applies +3 and +4, then rejects +5, leaving 7. The Lua harness separately submits 120 increments against a limit of 100. Exactly 100 may succeed. Its remaining grid checks 1,500 count/step combinations against an independent expected result.

For a concurrent staging test, use a fixed limit, one authoritative key, known initial state, immutable attempt IDs and bounded writers. With no expiry, unknowns or other writers, final value must equal the initial value plus the sum of confirmed applied steps. Investigate divergence or any unknown outcome before drawing conclusions.

------------------------------------------------------------------------

# Part 51 --- WATCH vs. Lua Benchmark

## 58. Compare

Use identical data, expected revisions, eligibility rules, contention, endpoint, client configuration and admitted concurrency for WATCH and Lua. Separate cold load from warm cache. Record confirmed logical updates/s, p50/p95/p99 end-to-end latency and sample counts, confirmed WATCH aborts, script rejections, retries, unknown outcomes, CPU and per-shard skew. Document data correctness and resource headroom before choosing either implementation. No benchmark was run in this review.

------------------------------------------------------------------------

# Part 52 --- Failure Injection

## 59. Failure 1 --- Wrong Expected Value

Offline CAS with stored v2 and expected v1 must return MISMATCH and leave v2 intact. A non-increasing proposal returns INVALID even before the comparison.

------------------------------------------------------------------------

## 60. Failure 2 --- Wrong Lock Owner

Present a correctly formatted token from a different acquisition. Expect NOT_OWNER with zero mutations. Invalid token syntax returns INVALID.

------------------------------------------------------------------------

## 61. Failure 3 --- Expired Lock / New Owner

Model B already holding the new lease. A's obsolete release must leave B intact, including cleanup after an exception. Verify stale resource writes separately with a downstream fencing test.

------------------------------------------------------------------------

## 62. Failure 4 --- Invalid Numeric Argument

Test zero, negatives, fractions, leading zeros, whitespace, scientific notation and an out-of-range step or limit. Each must return INVALID before writing. Malformed existing values produce BAD_STATE. A Redis type violation is a server error.

------------------------------------------------------------------------

## 63. Failure 5 --- Oversized Loop

Review input cardinality and command costs. Verify that each lab script uses at most four Redis calls and has no data-dependent loop. Use separate staging limits for any latency experiment and stop on service degradation.

------------------------------------------------------------------------

## 64. Failure 6 --- Large Response

Estimate how many bytes would be copied into Lua and returned to the client. The examples use STRLEN before GET and return small fixed status strings. Validate unexpectedly large values or collections under controlled resource limits in staging.

------------------------------------------------------------------------

## 65. Failure 7 --- NOSCRIPT

Use the mock miss and lost-fallback cases in section 52. Confirm exactly one fallback on a known cache miss and none on ordinary server or transport errors. Never flush a shared cache for this test.

------------------------------------------------------------------------

## 66. Failure 8 --- Cross-Slot Keys

Map a proposed multi-key operation to slots and verify whether the deployed API supports it. Avoid forced topology changes. Use a dedicated staging plan to test incompatible placement, cache absence after redirects and recovery.

------------------------------------------------------------------------

## 67. Failure 9 --- Hot-Key Script

Estimate offered work as calls per second times measured server execution time per call. Check per-shard skew and client admission. A small script can still dominate a hot shard. Live contention measurements remain pending.

------------------------------------------------------------------------

## 68. Failure 10 --- Script Error Storm

Use the single simulated server error and lost-increment cases. Confirm no automatic replay. Fix invalid requests at the producer, limit retry volume and preserve unknown writes for reconciliation. No live retry storm is needed.

------------------------------------------------------------------------

# Part 53 --- Troubleshooting

## 69. Redis Latency Increased After Script Deployment

Check:

``` text
script duration
call rate
loop bounds
command complexity
hot keys
response size
```

Rollback or disable unsafe script use if necessary.

------------------------------------------------------------------------

## 70. NOSCRIPT Errors

Separate target cache misses from script errors, BUSY, ACL failures and transport timeouts. Check failover, node routing, exact bytes and version, load path, cache evictions and fallback rate. Inspect individual pipeline positions before any remediation.

------------------------------------------------------------------------

## 71. Lock Deleted by Wrong Client

Stop unconditional delete paths, check unique ownership per acquisition and verify the actual release predicate. Review lease validity, delayed work and resource-side fencing. Use sanitized operation identifiers. Do not retrieve ownership secrets into tickets or unprotected logs.

------------------------------------------------------------------------

## 72. Counter Exceeds Limit

Check whether the limit is trusted and consistent across callers. Inspect alternate writers, numeric validation, lost responses, duplicate attempts, expiration, unexpected initialization and restore history. Reconcile through operation evidence before adjusting a live counter. A single correct script cannot enforce a policy bypassed by other writers.

------------------------------------------------------------------------

## 73. Script Works Standalone but Fails in Cluster

Check:

``` text
declared keys
slots
hash tags
client routing
topology mode
```

------------------------------------------------------------------------

## 74. Script CPU High

Check:

``` text
invocation rate
loop size
collection size
command complexity
hot slot
```

Review both invocation volume and the cost of the Redis commands.

------------------------------------------------------------------------

## 75. Unexpected Script Result

Compare the contract with actual RESP type, redis-py decoding, script version, keys and argument order. Verify whether the reply was complete, a typed rejection or an exception. Stop replay if writes could have occurred. Keep sanitized correlation IDs and avoid logging payloads or credentials.

------------------------------------------------------------------------

# Part 54 --- Production Runbooks

## 76. Runbook --- Slow Script

1. Pause new calls from the affected deployment. Identify the script version, shard and owner.
2. Check BUSY, latency, invocation rate, collection size, command costs and reply bytes. A client timeout does not establish termination.
3. Escalate to the Redis operator for the supported recovery procedure. SCRIPT KILL is restricted to a running script that has yet to write. After a write, ordinary cancellation cannot safely roll back the effects. Do not automate destructive recovery.
4. Reconcile potentially applied operations. Deploy a bounded correction or compatible rollback to a canary and verify latency, errors and state before restoring traffic.

------------------------------------------------------------------------

## 77. Runbook --- NOSCRIPT Spike

1. Confirm the server cache-miss response, execution target, deployed source version and failover or eviction history.
2. For an isolated invocation, verify the one-time recovery path and its result. For a pipeline, account for every other effect before considering any replay.
3. Cap simultaneous reloads, inspect client configuration and resolve topology or ACL failures. Avoid cache flushes.
4. Verify fallback rate and unknown writes return to agreed limits. Demonstrate recovery on the affected routing paths.

------------------------------------------------------------------------

## 78. Runbook --- Lock Ownership Incident

1. Stop unguarded release and potentially stale work. Evaluate resource-side effects with the service owner.
2. Check token generation, TTL and renewal policy, pauses and failover evidence using sanitized identifiers.
3. Test the expired-owner case, exception cleanup and new-owner protection. Never delete a key to clear contention without proving ownership.
4. Verify downstream fencing, reconcile effects and restore service gradually.

------------------------------------------------------------------------

## 79. Runbook --- Script Error Spike

1. Classify sanitized failures by script version and outcome. Stop retries and preserve operation evidence.
2. Separate validation rejections, Redis command errors, cache misses and uncertain dispatch. Identify any writes possible before the error.
3. Inspect data shape and ACLs through approved diagnostics. Repair state under version checks, correct code or inputs, then run regression tests.
4. Resume through a canary and verify correctness, latency, errors and retry volume.

------------------------------------------------------------------------

## 80. Runbook --- Cluster Script Failure

``` text
1. List all script keys.
2. Determine key slots.
3. Check hash tags.
4. Confirm atomicity requirement.
5. Co-locate only related keys.
6. Avoid hot-slot design.
7. Validate client routing.
8. Test failover/topology change.
9. Benchmark workload.
10. Document slot dependency.
11. Reconcile uncertain previous attempts before retry and restore traffic after a verified canary.
```

------------------------------------------------------------------------

# Part 55 --- Script Design Template

## 81. Fields

``` text
Script name:
Owner:
Purpose:
Atomicity requirement:
Why built-in command is insufficient:
Why WATCH is insufficient/less suitable:
Keys:
ARGV:
Maximum keys:
Maximum iterations:
Expected key sizes:
Commands called:
Return contract:
Expected duration:
Call rate:
Cluster slots:
Hash tags:
Error behavior:
Retry behavior:
Idempotent?:
NOSCRIPT recovery:
Metrics:
Rollback:
```

------------------------------------------------------------------------

# Part 56 --- Script Review Checklist

## 82. Review

``` text
Is the script necessary?
Can one built-in command replace it?
Is every loop bounded?
Are all keys declared correctly?
Can any key be unexpectedly huge?
Is response size bounded?
Is the return contract documented?
Are errors visible?
Can retries amplify load?
Does cluster placement work?
Is the script version controlled?
Can a compatible rollback read state already written by the new code?
What if a script fails after a write or the caller loses the reply?
Who can change the limit, key scope and expiry policy?
```

------------------------------------------------------------------------

# Production Acceptance Checklist

## 83. Lua Engineering

-   [ ] Script atomicity requirement documented.
-   [ ] Built-in Redis commands considered first.
-   [ ] WATCH/MULTI alternative considered.
-   [ ] Script source controlled.
-   [ ] Script owner defined.
-   [ ] `KEYS` usage correct.
-   [ ] `ARGV` usage correct.
-   [ ] Loop bounds documented.
-   [ ] Key-size assumptions documented.
-   [ ] Response size bounded.
-   [ ] Return contract documented.
-   [ ] Error behavior tested.
-   [ ] CAS behavior tested.
-   [ ] Safe lock release tested.
-   [ ] Expired-lock/new-owner race tested.
-   [ ] `EVALSHA` tested.
-   [ ] `NOSCRIPT` recovery tested.
-   [ ] Client helper behavior verified.
-   [ ] Cluster key placement tested.
-   [ ] Hash-tag design reviewed.
-   [ ] Hot-key load tested.
-   [ ] Script latency monitored.
-   [ ] Retry behavior bounded.
-   [ ] Earlier writes after an error and unknown replies reconciled.
-   [ ] Expiry and retry invariants verified across failover and recovery.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 84. Questions

You should be able to answer:

1.  Why use Lua in Redis?
2.  What atomicity property does script execution provide?
3.  What does `EVAL` do?
4.  What is `KEYS`?
5.  What is `ARGV`?
6.  Why should key names not be hidden as ordinary arguments in
    cluster-sensitive scripts?
7.  Why prefer built-in Redis commands when possible?
8.  What is compare-and-set?
9.  Why must compare and update be atomic?
10. Why is unconditional lock `DEL` unsafe?
11. What is an ownership token?
12. What is `EVALSHA`?
13. What does `SCRIPT LOAD` return?
14. What is `NOSCRIPT`?
15. How should a client recover from `NOSCRIPT`?
16. Why can Lua scripts increase Redis latency?
17. Why must loops be bounded?
18. Why should scripts avoid keyspace-scale work?
19. What is the difference between `redis.call` and `redis.pcall`?
20. Why validate script inputs?
21. When can Lua be better than WATCH?
22. When can WATCH be better than Lua?
23. Can Lua make PostgreSQL and Redis updates one atomic transaction?
24. Why do cluster slots matter?
25. What do hash tags enable?
26. How can hash tags create hot slots?
27. Why should scripts be version controlled?
28. Which metrics should be tracked?
29. Why is a script error storm dangerous?
30. What must pass before a Lua script is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 85. Lab Completion

- [ ] Run the offline harnesses and record both results.
- [ ] Explain the difference between a confirmed cache miss, a rejected condition and an unknown write.
- [ ] Review all ten failure scenarios and five production runbooks.
- [ ] Verify the optional live run with the actual engine, ACLs, TLS and client.
- [ ] Verify real expiry, lease takeover and downstream fencing, cache loss, helper behavior, concurrent limits, routing and failover under controlled conditions.
- [ ] Record the WATCH comparison, resource limits and operational recovery evidence before claiming production readiness.

The offline checks exercise script logic and simulated client paths. Real Redis and the remaining staging checks are pending.

------------------------------------------------------------------------

# 86. Lab Cleanup

The offline checks create no Redis keys. The optional runner removes only confirmed, uniquely named marker and counter keys in an exclusive database and checks absence. It releases a lease through the ownership script, including on exceptional exit. A rejected NX creation grants no ownership. If creation or cleanup is uncertain, isolate the disposable database for owner review. Do not clean by prefix, expose tokens, delete a successor's lease or flush a shared script cache.

------------------------------------------------------------------------

# 87. Key Takeaways

1.  Lua isolates script execution. Authors must bound work and handle earlier writes after an error.
2.  Use Lua for small atomic operations, not general application
    processing.
3.  Prefer built-in atomic Redis commands when they already solve the
    problem.
4.  `KEYS` identifies script keys and `ARGV` carries non-key arguments.
5.  Compare-and-set is a natural Lua use case.
6.  Lock release must verify ownership atomically.
7.  An atomic token comparison protects a successor's lease. Downstream writes need separate protection.
8.  `EVALSHA` reduces repeated script transfer and relies on
    script-cache availability.
9.  Recover a confirmed cache miss once and reconcile uncertain outcomes.
10. Script atomicity means slow scripts can delay other Redis work.
11. Every loop and response should be bounded.
12. Avoid keyspace-scale processing inside scripts.
13. `redis.call` and `redis.pcall` have different error-handling
    behavior.
14. Lua can reduce round trips compared with WATCH-based
    read/compare/write.
15. WATCH can suit short, side-effect-free client computation.
16. Lua cannot provide atomicity across external systems.
17. Clustered deployments require correct key declaration and compatible
    placement.
18. Hash tags can enable valid co-location but can also create hot
    slots.
19. Scripts are production code and require source control, tests,
    versioning, metrics, and rollback.
20. Production readiness requires bounded execution, failure testing,
    automatic recovery, topology validation, and runbooks.

------------------------------------------------------------------------

# 88. References

The following Redis and redis-py documentation covers the behavior used here. Match the installed SDK and Redis Software database to the relevant version before deployment.

- [Redis programmability](https://redis.io/docs/latest/develop/programmability/)
- [Lua scripting and script cache](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [Lua API and reply conversions](https://redis.io/docs/latest/develop/programmability/lua-api/)
- [Redis Functions](https://redis.io/docs/latest/develop/programmability/functions-intro/)
- [EVAL](https://redis.io/docs/latest/commands/eval/)
- [EVALSHA](https://redis.io/docs/latest/commands/evalsha/)
- [SCRIPT LOAD](https://redis.io/docs/latest/commands/script-load/)
- [SCRIPT KILL](https://redis.io/docs/latest/commands/script-kill/)
- [SET](https://redis.io/docs/latest/commands/set/)
- [DELEX](https://redis.io/docs/latest/commands/delex/)
- [INCR](https://redis.io/docs/latest/commands/incr/)
- [PTTL](https://redis.io/docs/latest/commands/pttl/)
- [PEXPIRETIME](https://redis.io/docs/latest/commands/pexpiretime/)
- [STRLEN](https://redis.io/docs/latest/commands/strlen/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [INFO](https://redis.io/docs/latest/commands/info/)
- [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/)
- [Distributed locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/)
- [Multi-key operations](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [Transactions](https://redis.io/docs/latest/develop/using-commands/transactions/)
- [redis-py scripting helpers](https://redis.readthedocs.io/en/stable/lua_scripting.html)
- [redis-py command implementation](https://redis.readthedocs.io/en/stable/_modules/redis/commands/core.html)

------------------------------------------------------------------------

# Next Chapter

**[Chapter 24 — Redis Distributed Locks, Leases & Coordination Patterns](24-redis-distributed-locks-leases-coordination-patterns.md)**

Chapter 24 will cover:

-   lock acquisition
-   unique ownership tokens
-   TTL-based leases
-   ownership-safe release
-   lease renewal
-   lock expiry races
-   stale owners
-   fencing tokens
-   contention
-   backoff and jitter
-   failure semantics
-   process/node failure
-   Redis failover considerations
-   when not to use distributed locks
-   observability
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
