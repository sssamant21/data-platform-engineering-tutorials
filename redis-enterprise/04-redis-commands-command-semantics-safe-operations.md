# Chapter 04 — Redis Commands, Command Semantics & Safe Operations

[← Previous · 03](03-redis-data-types-key-design-memory-aware-data-modeling.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 05 →](05-redis-enterprise-databases-endpoints-configuration.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 1 — Foundations & Architecture\
**Level:** Foundation → Production Operations\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Command semantics, atomic operations, expiration behavior,
safe deletion, command-risk analysis, failure injection,
troubleshooting, and operational acceptance

------------------------------------------------------------------------

## 1. Objective

Redis commands are simple to execute, but production safety depends on
understanding what each command actually does.

A command that is harmless against ten keys can become disruptive
against millions of keys. A write that appears correct can accidentally
remove a TTL. A multi-key command can create unexpected latency. A
deletion strategy can create CPU stalls. A blocking command can consume
client connections. An administrative command can have database-wide
impact.

This chapter teaches command behavior from an application and SRE
perspective.

**Validation scope (2026-12-22):** Documentation review against official Redis and Redis Software references. Confirm the deployed engine version, database topology, permissions and client capabilities. Conceptual command snippets are illustrative, not commands to execute on existing data. Run only the guarded lab in Sections 43–63 and its cleanup in Section 76, in a disposable test database. No live deployment was used during review.

By the end, you should be able to:

-   Classify common Redis commands by purpose.
-   Understand command semantics before using a command in production.
-   Interpret command time-complexity guidance.
-   Distinguish atomic commands from multi-step application workflows.
-   Use conditional `SET` operations.
-   Understand `NX`, `XX`, `EX`, `PX`, and related options.
-   Understand how writes can affect TTL state.
-   Use expiration commands deliberately.
-   Compare `DEL` and `UNLINK`.
-   Use `EXISTS`, `TYPE`, `TTL`, and `MEMORY USAGE` before destructive
    operations.
-   Understand risks associated with large multi-key operations.
-   Avoid routine production use of broad synchronous keyspace commands.
-   Use `SCAN` for incremental keyspace iteration.
-   Recognize blocking-command risks.
-   Recognize expensive collection commands.
-   Understand why command complexity depends on both the command and
    the size of the data structure.
-   Design safe application retries around command semantics.
-   Troubleshoot command failures systematically.
-   Apply a production command-safety review.

------------------------------------------------------------------------

# Part 1 --- Command Mental Model

## 2. Redis Commands Operate on Data Structures

Redis commands are not generic SQL-like operations.

Commands normally target specific Redis data types.

Examples:

``` text
GET / SET          -> String
HGET / HSET        -> Hash
LPUSH / LRANGE     -> List
SADD / SISMEMBER   -> Set
ZADD / ZRANGE      -> Sorted Set
XADD / XREAD       -> Stream
```

A command that expects one type cannot normally operate on another.

Example:

``` text
HSET tutorial:chapter04:user name Alice
GET tutorial:chapter04:user
```

The second command returns:

``` text
WRONGTYPE
```

The command is valid.

The key type is incompatible.

------------------------------------------------------------------------

## 3. Command Categories

Operationally, it is useful to group commands into categories.

### Read commands

Examples:

``` text
GET
MGET
HGET
HMGET
LRANGE
SISMEMBER
ZRANGE
XRANGE
```

### Write commands

Examples:

``` text
SET
MSET
HSET
LPUSH
SADD
ZADD
XADD
```

### Keyspace commands

Examples:

``` text
EXISTS
TYPE
TTL
EXPIRE
DEL
UNLINK
SCAN
```

### Diagnostic commands

Examples:

``` text
INFO
MEMORY USAGE
OBJECT ENCODING
SLOWLOG
CLIENT
```

Availability can depend on permissions and platform policy.

### Administrative commands

Redis Enterprise environments can restrict commands that would conflict
with platform management or create unsafe database-wide effects.

Do not assume every command available in standalone Redis is appropriate
or permitted in Redis Enterprise.

------------------------------------------------------------------------

# Part 2 --- Command Semantics

## 4. Read the Semantics, Not Just the Command Name

Consider:

``` text
SET cache:key new-value
```

This looks simple.

But operational questions include:

``` text
Did the key already exist?
Did it have a TTL?
Should the write happen only if absent?
Should the write happen only if present?
Should the new value expire?
Could the client retry this operation?
```

Production correctness comes from these details.

------------------------------------------------------------------------

## 5. Basic `SET`

A string write such as:

``` text
SET tutorial:chapter04:greeting "hello"
GET tutorial:chapter04:greeting
```

returns OK and hello in this illustrative example. A successful SET replaces the entire previous value, even if it was a different type, and normally clears its existing expiration. It is therefore an unchecked upsert, not a safe create-if-absent primitive. Use NX when creating a previously absent cache entry, and deliberately choose expiration behavior.

------------------------------------------------------------------------

## 6. `SET` With Expiration

Create a key that expires in 300 seconds:

``` text
SET tutorial:chapter04:session "active" EX 300
```

Verify:

``` text
TTL tutorial:chapter04:session
```

This is preferable to:

``` text
SET key value
EXPIRE key 300
```

when application correctness requires the value and TTL to be
established as one operation.

The two-command version creates an intermediate state where the key
exists without the intended expiration.


Choose a positive EX or PX duration; a failed write does not establish the TTL. A relative expiration starts from server execution, not from the time the client first attempted to send the request.

------------------------------------------------------------------------

## 7. Millisecond Expiration

Use:

``` text
SET tutorial:chapter04:short-lived "value" PX 5000
```

Check:

``` text
PTTL tutorial:chapter04:short-lived
```

`PX` specifies milliseconds.

`EX` specifies seconds.

Choose based on application semantics rather than convenience.


Absolute forms EXAT and PXAT (Redis 6.2+) take Unix timestamps in seconds/milliseconds respectively; verify clock synchronization and deployed-version support. Choose an absolute deadline when a retry must not extend the freshness window.

------------------------------------------------------------------------

# Part 3 --- Conditional Writes

## 8. `SET NX`

`NX` means:

``` text
set only if the key does not exist
```

Example:

``` text
SET tutorial:chapter04:lock owner-a NX EX 30
```

If the key does not exist:

``` text
OK
```

A second attempt:

``` text
SET tutorial:chapter04:lock owner-b NX EX 30
```

does not replace the existing value.

This is useful for conditional creation patterns.

Distributed locking itself requires deeper design than simply copying
one command; ownership, expiration, failure modes, and safe release must
all be considered.


With NX and no GET option, a rejected condition returns a null reply, not an error. Use a unique unpredictable token per lock acquisition and compare-and-delete ownership atomically on release; a lease may expire while the holder is still executing. Do not treat this example as a distributed lock correctness guarantee. Replication/failover, pauses and fencing requirements need separate design.

------------------------------------------------------------------------

## 9. `SET XX`

`XX` means:

``` text
set only if the key already exists
```

Example:

``` text
SET tutorial:chapter04:profile:v1 "old" EX 300
SET tutorial:chapter04:profile:v1 "new" XX EX 300
GET tutorial:chapter04:profile:v1
```

Expected:

``` text
new
```

Against a missing key:

``` text
SET tutorial:chapter04:missing "value" XX
```

the value is not created.


XX checks existence, not the current value or data type. It can replace a non-string key and refresh or remove TTL depending on options. A failed condition returns null without changing the key. For compare-and-set, use version-supported conditional operations or an optimistic WATCH/transaction or bounded script with the proper topology constraints.

------------------------------------------------------------------------

## 10. Conditional Writes Reduce Race Windows

Application pattern:

``` text
GET key
if missing:
    SET key
```

contains a race window between commands.

When Redis provides the needed condition directly:

``` text
SET key value NX
```

the condition and write occur as one Redis command.

General principle:

> Prefer native atomic command semantics over client-side
> read-check-write sequences when Redis provides the required operation.

------------------------------------------------------------------------

# Part 4 --- Atomic Operations

## 11. Single Redis Commands

For ordinary non-blocking single-shard commands, execution is indivisible with respect to other commands on that shard. For example:

``` text
INCR tutorial:chapter04:counter
```

Concurrent increments avoid a client-side read/add/write race. INCR uses a signed 64-bit integer, starts at zero when absent, and rejects invalid integer values or overflow. It retains an existing key TTL, but a newly created key is persistent unless expiration is established separately. Atomicity is not durability: asynchronous replication and failover can still lose acknowledged writes, and a client timeout may leave the outcome unknown. Cross-shard and Active-Active semantics require separate verification.

------------------------------------------------------------------------

## 12. Unsafe Read-Modify-Write

Consider two clients.

Both execute:

``` text
GET counter
```

Both receive:

``` text
10
```

Both calculate:

``` text
11
```

Both execute:

``` text
SET counter 11
```

One increment is lost.

Use:

``` text
INCR counter
```

when the desired operation matches Redis semantics.

------------------------------------------------------------------------

## 13. Hash Atomic Updates

Increment a hash field:

``` text
HSET tutorial:chapter04:metrics requests 0
HINCRBY tutorial:chapter04:metrics requests 1
```

This avoids application-side:

``` text
HGET
calculate
HSET
```

for simple counters.


HINCRBY creates a missing field from zero (and may create the hash). Its signed 64-bit arithmetic can reject invalid input or overflow. In-place changes preserve the key-level TTL; a newly created hash does not inherit a TTL from a missing key. When field-level expiry is supported, consult its separate command semantics.

------------------------------------------------------------------------

## 14. Transactions and Scripts

Redis provides several tools for composite operations:

- MULTI/EXEC executes queued commands without interleaving on the applicable shard. A queueing error can abort EXEC; a runtime error in an individual executed command does not roll back other executed commands.
- WATCH provides optimistic concurrency: a conflicting modification of a watched key can abort EXEC; the client must handle that result, and a disconnected client cannot assume EXEC did not run.
- Lua scripts and server-side functions can express bounded atomic checks and writes on a shard, but can occupy its execution path and do not imply rollback for writes completed before a runtime error.
- Pipelining reduces round trips; a non-transactional pipeline is not an atomic transaction.

In a sharded Redis Software database, transaction and script keys must share a hash slot as documented for the target configuration. Do not extrapolate cross-shard atomicity from proxy routing. Prefer a single native command when it expresses the operation. Later chapters cover transaction and script implementation.

------------------------------------------------------------------------

# Part 5 --- TTL Semantics

## 15. Inspect Expiration

Seconds:

``` text
TTL key
```

Milliseconds:

``` text
PTTL key
```

Typical results:

``` text
non-negative   -> remaining time (0 means very little time remains)
-1             -> key exists without expiration
-2             -> key does not exist
```

------------------------------------------------------------------------

## 16. Apply Expiration

``` text
EXPIRE tutorial:chapter04:cache 300
```

Milliseconds:

``` text
PEXPIRE tutorial:chapter04:cache 300000
```

Absolute expiration commands also exist.

Use the semantic form that makes application intent clear.


EXPIRE/PEXPIRE return 1 when applied and 0 when the key is absent or a condition fails. Redis 7.0+ supports NX (no existing TTL), XX (existing TTL), GT (extend), and LT (shorten); check option compatibility and remember that a persistent key is treated as having an infinite expiry for GT/LT comparisons. A non-positive relative duration or an absolute deadline in the past can delete the key immediately. Verify intended ownership and lifecycle before using expiry as a write.

------------------------------------------------------------------------

## 17. Remove Expiration

``` text
PERSIST tutorial:chapter04:cache
```

After:

``` text
TTL tutorial:chapter04:cache
```

expected:

``` text
-1
```

This is useful when intentional.

It is dangerous when accidental.


PERSIST returns 1 only when an existing expiration was removed, 0 if no expiration was removed. Other clients can change or remove the key between PERSIST and TTL. Persistent in this sense means no key-level expiration; it is not a claim about disk persistence, replication, or survival under an eviction policy.

------------------------------------------------------------------------

## 18. Replacement and TTL

Create:

``` text
SET tutorial:chapter04:ttl-test "v1" EX 300
```

Verify:

``` text
TTL tutorial:chapter04:ttl-test
```

Then replace:

``` text
SET tutorial:chapter04:ttl-test "v2"
```

Check again:

``` text
TTL tutorial:chapter04:ttl-test
```

A normal replacement `SET` does not automatically preserve the previous
TTL.

This is a common cache bug.

Applications should intentionally define expiration behavior when
replacing cached values.


Expected TTL after successful ordinary SET is -1 if the key still exists. Updates that mutate a value in place (e.g., INCR, LPUSH, HSET) normally retain the existing **key-level** TTL. This does not guarantee preservation of hash-field expirations; those use their own rules.

------------------------------------------------------------------------

## 19. Preserve TTL When Appropriate

Redis versions supporting the option can use:

``` text
SET tutorial:chapter04:ttl-test "v3" KEEPTTL
```

Do not assume every client library exposes every option identically.

Validate against the deployed Redis version and client library.


KEEPTTL is available from Redis 6.0. It preserves an existing expiry, not a fixed duration from now. On an absent key it creates a persistent key unless creation is prevented; on a persistent key it remains persistent. Choose XX KEEPTTL when update-only preservation matches the desired contract, and validate the existing TTL if persistence is not acceptable.

------------------------------------------------------------------------

# Part 6 --- Existence and Inspection

## 20. `EXISTS`

``` text
EXISTS tutorial:chapter04:greeting
```

Result:

``` text
1
```

Missing:

``` text
EXISTS tutorial:chapter04:does-not-exist
```

Result:

``` text
0
```

For multiple keys, the result represents how many supplied keys exist.


If the same existing key occurs twice in the arguments, Redis counts both occurrences. The result is not a lock or a guarantee that any key remains present for a later command.

------------------------------------------------------------------------

## 21. `TYPE`

Before troubleshooting or performing a type-specific operation:

``` text
TYPE <key>
```

This is one of the safest and most useful diagnostic commands.

------------------------------------------------------------------------

## 22. `MEMORY USAGE`

Before deleting or investigating a suspicious key:

``` text
MEMORY USAGE <key>
```

Combine with:

``` text
TYPE
TTL
type-specific cardinality
```

to understand the object.


MEMORY USAGE estimates allocation attributable to that key and its value; on nested types the default sample can estimate rather than enumerate all members. Avoid SAMPLES 0 (full sampling) on an unbounded collection during an incident. A missing key returns null. This measurement is not total database memory, replica memory, or process RSS.

------------------------------------------------------------------------

# Part 7 --- Delete Semantics

## 23. `DEL`

Delete:

``` text
DEL tutorial:chapter04:temporary
```

DEL removes keys from the keyspace and returns the number removed. Reclamation typically happens synchronously by default; server lazy-free settings and object characteristics may change reclamation behavior.

For small keys this is normally straightforward.

For very large complex values, synchronous reclamation can create more
work in the command path.

------------------------------------------------------------------------

## 24. `UNLINK`

`UNLINK` removes the key from the keyspace and allows memory reclamation
to occur asynchronously.

Example:

``` text
UNLINK tutorial:chapter04:large-test-key
```

For large objects, `UNLINK` can reduce the latency impact associated
with synchronous deletion.

This does not mean:

``` text
always replace DEL with UNLINK
```

Understand:

``` text
key size
data type
memory pressure
operational objective
Redis version/platform behavior
```


UNLINK was introduced in Redis 4.0. The key becomes logically absent immediately if removed, but reclaimed bytes may lag; background reclamation still requires CPU and memory resources. Verify the integer removal count, key state, lazy-free backlog and memory trend. Do not assume a missing key or successful unlink means memory has already returned to the OS.

------------------------------------------------------------------------

## 25. Safe Production Deletion Workflow

Before deleting an unfamiliar production key:

``` text
1. Identify owner.
2. Verify database/environment.
3. TYPE key.
4. TTL key.
5. MEMORY USAGE key.
6. Check type-specific size/cardinality.
7. Determine whether application can recreate it.
8. Determine whether it is source-of-truth data.
9. Select DEL or UNLINK deliberately.
10. Observe application and database after deletion.
```

Never make:

``` text
DEL <unknown-production-key>
```

your first troubleshooting step.


Use written approval, a bounded exact-key allowlist and a recoverable source or backup appropriate to the nature of the data. Confirm whether deletion triggers a cache-miss storm or removes coordination state. Rate-limit any batch, re-check state immediately before the operation, and stop on unexpected responses or SLO degradation. Inspection and deletion are not atomic; coordinate with concurrent writers or use an approved atomic version/ownership check. Restoring a cache from its source is not the same as recovering authoritative data.

------------------------------------------------------------------------

# Part 8 --- Multi-Key Commands

## 26. `MGET`

Example:

``` text
MGET key1 key2 key3
```

This can reduce network round trips.

But a request for an extremely large number of keys can create:

``` text
large request
large response
CPU work
network pressure
latency
```

Batch intentionally.


Replies correspond to requested key order; missing keys and non-string values both return null entries. That differs from GET on a wrong-type key. An empty string is not a protocol null; use a structured client for production parsing. Bound both key count and response-byte budget, and do not assume cross-shard reads are a coherent snapshot.

------------------------------------------------------------------------

## 27. `MSET`

For example, on a single slot:

``` text
MSET {example}:a 1 {example}:b 2 {example}:c 3
```

MSET replaces each old value regardless of its existing type, clears any previous key TTL, and has no TTL parameter. The atomic all-keys guarantee applies within the relevant single execution scope; do not assume global atomicity for a proxy-routed cross-shard operation. Use MSETNX for an all-absent condition only where supported in the required slot. Prefer separate SET NX EX operations when independent cache entries need individual TTLs; this does not create a transaction across keys. Newer Redis 8.4+ offers MSETEX with a shared expiration option, subject to product/version/slot support; do not depend on it in older versions.

------------------------------------------------------------------------

## 28. Multi-Key Operations and Clustered Data

Command routing depends on database topology:

| Configuration | MGET / MSET behavior |
|---|---|
| Single shard, clustering disabled | Multi-key commands operate within that instance. |
| OSS Cluster API / OSS Cluster | Keys generally must share a hash slot for native MGET/MSET; a cluster-aware client may split read requests, changing semantics. |
| Standard Redis Software, sharded, OSS Cluster API disabled | Proxy can route MGET and MSET across slots; do not assume cross-shard atomicity or snapshot consistency. |
| Active-Active | Additional restrictions apply (e.g., MSET is single-slot); cross-region conflict semantics differ. |

Other commands, including MSETNX, multi-key blocking commands, transactions and scripts, can require a single slot even on a standard proxy. Check the command compatibility matrix and the live database configuration. Group a small related set of keys with a deliberately chosen hash tag when an operation requires collocation, not an entire tenant or service (hot-shard risk). CROSSSLOT calls for a key-placement/design correction, not a blind retry.

------------------------------------------------------------------------

# Part 9 --- Command Complexity

## 29. Big-O Is Operationally Important

Redis command documentation provides time-complexity information.

Examples conceptually include:

``` text
O(1)
O(N)
O(log N)
O(N + M)
```

The important lesson is not memorizing every complexity.

The lesson is:

> Command cost can grow with key size, collection cardinality, number of
> requested elements, or number of supplied keys.


For example, GET is O(1) for lookup, MGET scales with the number of keys, HGETALL scales with hash cardinality, LRANGE scales with traversal distance and result size, and ZRANGE scales with lookup and result size. Compare documented complexity, bounds, payload distribution and deployed-version behavior under representative load; Big-O alone does not predict p99 latency.

------------------------------------------------------------------------

## 30. `GET` vs Large Response

Even when command lookup behavior is efficient, returning a very large
value still creates:

``` text
memory copying
network transfer
client deserialization
application latency
```

Therefore:

``` text
fast algorithmic lookup
```

does not mean:

``` text
unlimited payload is safe
```

------------------------------------------------------------------------

## 31. Range Commands

Consider:

``` text
LRANGE mylist 0 -1
```

Against:

``` text
20 elements
```

this may be trivial.

Against:

``` text
5,000,000 elements
```

it can be a very different operation.

The same applies conceptually to commands that retrieve entire:

``` text
hashes
sets
sorted sets
streams
```

------------------------------------------------------------------------

# Part 10 --- Expensive Collection Patterns

## 32. Avoid Full-Collection Retrieval by Default

Potentially dangerous at large cardinality:

``` text
HGETALL huge-hash
SMEMBERS huge-set
LRANGE huge-list 0 -1
ZRANGE huge-zset 0 -1
XRANGE huge-stream - +
```

These commands are not inherently bad.

Their risk depends on object size and requested range.

Use bounded queries or incremental iteration when appropriate.

------------------------------------------------------------------------

## 33. Incremental Iteration

Keyspace:

``` text
SCAN 0
```

Hash:

``` text
HSCAN key 0
```

Set:

``` text
SSCAN key 0
```

Sorted set:

``` text
ZSCAN key 0
```

These support incremental iteration.

Example:

``` text
HSCAN application:large-hash 0 COUNT 100
```

Remember:

``` text
COUNT is a hint
```

not a strict page-size guarantee.


Start with cursor 0 (e.g., SCAN 0, HSCAN key 0). Use the returned cursor until it is 0. An empty page with a nonzero cursor is not completion; iteration can repeat elements and compact encodings may return the whole collection in one call. Use command-specific range pagination for lists and streams; these are not covered by SCAN-family collection cursor commands.

------------------------------------------------------------------------

# Part 11 --- `KEYS` and Production Safety

## 34. `KEYS`

Example:

``` text
KEYS 'tutorial:*'
```

It may be convenient in a tiny test database.

It should not become a routine production inventory pattern on large
keyspaces.

Prefer:

``` text
SCAN 0 MATCH 'tutorial:*' COUNT 100
```

and iterate cursors.


MATCH is a filter, not an index. A scoped pattern does not necessarily make a full traversal cheap. Never run KEYS * or MONITOR for routine production troubleshooting.

------------------------------------------------------------------------

## 35. Why `SCAN` Is Operationally Different

`SCAN` incrementally traverses the keyspace.

It does not require returning the entire matching keyspace in one
operation.

Applications using `SCAN` must handle:

``` text
cursor iteration
changing keyspace
possible repeated elements
COUNT as a hint
```

Use it as an iteration primitive, not as a transactional snapshot.


A complete iteration still costs work roughly proportional to the scanned keyspace. Rate-limit, cap pages/time, observe resource budgets and report partial results honestly. In a standard proxy with OSS Cluster API disabled, Redis Software can traverse all shards; with OSS Cluster API enabled, use a supported per-primary cluster-aware traversal and account for topology changes. Never turn scan results into an automatic deletion list.

------------------------------------------------------------------------

# Part 12 --- Blocking Commands

## 36. Blocking Operations

Redis supports commands that can wait for data.

Examples in relevant data structures include blocking list/stream
patterns.

Blocking can be useful.

But application design must consider:

``` text
connection consumption
client pool size
timeouts
shutdown behavior
failover behavior
retry behavior
```

A connection waiting in a blocking operation is not freely available to
unrelated application work.


Examples include BLPOP, BRPOP and XREAD BLOCK. Their wait consumes a client connection, not a global server execution lock. A server-side blocking timeout of 0 (where supported) can wait indefinitely. Choose finite server wait, client socket timeout with margin, and application deadline; verify units for each command (e.g., XREAD BLOCK milliseconds, BLPOP seconds). A popped item or consumer-group delivery can have occurred even when its reply is lost.

------------------------------------------------------------------------

## 37. Separate Workloads When Appropriate

A service may use:

``` text
regular cache commands
+
long-lived blocking consumers
```

Using one tiny connection pool for both can cause pool starvation.

Design connection pools based on workload semantics.


Reserve and bound separate connections for long-lived consumers, with backpressure, cancellation/shutdown behavior, pool wait budgets, and monitoring of blocked clients. Do not solve starvation only by increasing pool size; measure concurrency, service limits and connection cost.

------------------------------------------------------------------------

# Part 13 --- Retries and Idempotency

## 38. A Timeout Does Not Always Mean the Command Failed

Suppose an application sends:

``` text
INCR payment:attempts
```

Then the network fails before the client receives the response.

The client may not know whether Redis executed the command.

Blind retry could increment twice.

This is an ambiguous outcome.

------------------------------------------------------------------------

## 39. Retry Safety Depends on the Operation

Retry safety is contextual:

| Operation | Concern |
|---|---|
| GET / bounded read | Usually safe to repeat, but a later read can observe a different value. |
| SET key exact-value | Repeating can restore the same value in an isolated model, but can overwrite a concurrent newer value, remove a TTL or reset a relative expiry. |
| SET NX / XX | A retry may return a different condition result after a successful but unacknowledged attempt. |
| INCR, LPUSH, XADD * | A repeated execution can create duplicate effects. |
| DEL / UNLINK | Repeating against an unrecreated key often returns 0, but can delete a replacement from a concurrent writer. |

Set explicit client timeouts, retry/backoff and retry limits; distinguish retries before a request is sent from ambiguous write outcomes. Disable automatic retries for non-idempotent commands unless the application has a verified deduplication/ownership mechanism. Use stable operation identifiers, atomic deduplication where required (within a compatible execution scope), and retention long enough for the retry/reconciliation window. A Redis timeout alone does not tell whether the first attempt executed. Never retry business-critical writes solely on the basis of a network exception.

------------------------------------------------------------------------

## 40. Incident Question

When an application reports:

``` text
Redis timeout
```

do not immediately assume:

``` text
Redis rejected the write
```

Ask:

``` text
Did the server receive it?
Did it execute?
Did only the response fail?
Did the client retry?
Could the retry duplicate the operation?
```

This distinction is critical for counters, queues, events, and business
operations.

------------------------------------------------------------------------

# Part 14 --- Administrative Safety

## 41. Destructive Commands

Commands with broad destructive impact must not be casually used.

Examples conceptually include database-wide clearing operations.

For tutorials and normal troubleshooting:

``` text
do not use FLUSHDB
do not use FLUSHALL
```

Delete only isolated lab keys.


In Redis Software, administrative settings are managed using supported Cluster Manager UI, API or CLI; command restrictions vary by product, database mode and privileges. Do not bypass controls using direct shard connections. Keep commands/keys least-privilege, and verify command availability against the deployed version.

------------------------------------------------------------------------

## 42. Production Command Approval

High-impact operations should have:

``` text
change context
target database
exact command
expected impact
rollback/recovery plan
monitoring
owner
maintenance window when required
```

A technically valid command can still be operationally unsafe.


Stop when observed state differs from prerequisites, a write outcome becomes ambiguous, or latency/error/memory guardrails are breached. A rollback plan must be practical; deleting authoritative data is not automatically reversible.

------------------------------------------------------------------------

# Hands-On Lab

## 43. Lab Safety

Use a dedicated disposable **standard proxied Redis Software test database** (OSS Cluster API disabled, not Active-Active). Do not run this lab on production or a shared staging dependency. Use Bash/WSL and the TLS-verified redis_cli and verify_tls helpers from [Chapter 02, Section 38](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md#38-lab-variables), with scoped credentials and an approved client supporting -e and --raw. Confirm exact endpoint, database identity, engine, topology and authorized command scope. Verify first:

``` bash
verify_tls && redis_cli PING
```

Only after successful verification and explicit authorization, initialize a fresh run. Keep the original Bash session until cleanup. The local approval flag and randomized namespace are safeguards, not substitutes for access control. One small group of test keys uses a unique shared hash tag to ensure a common slot for MSET and MGET; do not extrapolate this to tagging all production keys.


``` bash
export LAB_WRITES_APPROVED=yes
RUN_ID="$(openssl rand -hex 16)"
[[ "$RUN_ID" =~ ^[0-9a-f]{32}$ ]] || { echo "Invalid run ID"; exit 1; }
LAB_PREFIX="tutorial:chapter04:$RUN_ID:{$RUN_ID}"
LAB_KEYS=()
printf 'Run namespace: %s\n' "$LAB_PREFIX"

lab_scope() {
  [[ "$LAB_WRITES_APPROVED" == yes &&
     "$RUN_ID" =~ ^[0-9a-f]{32}$ &&
     "$LAB_PREFIX" == "tutorial:chapter04:$RUN_ID:{$RUN_ID}" &&
     "$1" == "$LAB_PREFIX:"* ]] ||
    { echo "Unapproved or out-of-scope key" >&2; return 1; }
}
lab_expect() {
  local expected="$1" result
  shift
  result="$(redis_cli "$@")" || return 1
  if [[ "$result" != "$expected" ]]; then
    echo "Unexpected reply; stop and reconcile" >&2
    return 1
  fi
  printf '%s\n' "$result"
}
lab_owned() {
  local requested="$1" key
  lab_scope "$requested" || return 1
  for key in "${LAB_KEYS[@]}"; do
    [[ "$key" == "$requested" ]] && return 0
  done
  echo "Key not confirmed owned by this run" >&2
  return 1
}
lab_new() {
  local expected="$1"
  shift
  local command="$1" key="$2"
  lab_scope "$key" || return 1
  case "$command" in
    SET)
      [[ "$#" == 6 && "$4" == NX && "$5" == EX && "$6" =~ ^[1-9][0-9]*$ ]] ||
        { echo "SET creation requires NX EX positive-seconds" >&2; return 1; }
      ;;
    HSET|RPUSH) ;;
    *) return 1 ;;
  esac
  lab_expect 0 EXISTS "$key" || return 1
  lab_expect "$expected" "$@" || return 1
  LAB_KEYS+=("$key")
  if [[ "$command" != SET ]]; then
    lab_expect 1 EXPIRE "$key" 1800 || return 1
  fi
}
lab_change() {
  local expected="$1"
  shift
  local command="$1" key="$2"
  case "$command" in SET|INCR|INCRBY|PERSIST|EXPIRE|DEL|UNLINK) ;; *) return 1 ;; esac
  lab_owned "$key" || return 1
  lab_expect 1 EXISTS "$key" || return 1
  lab_expect "$expected" "$@"
}
lab_mset() {
  local a="$LAB_PREFIX:m1" b="$LAB_PREFIX:m2" c="$LAB_PREFIX:m3" key
  for key in "$a" "$b" "$c"; do
    lab_owned "$key" && lab_expect 1 EXISTS "$key" || return 1
  done
  lab_expect OK MSET "$a" one "$b" two "$c" three
}
lab_scan() {
  local kind="$1" key="${2:-}" cursor=0 page reply next complete=no
  lab_scope "$LAB_PREFIX:scan-guard" || return 1
  if [[ "$kind" == HSCAN ]]; then
    lab_owned "$key" && lab_expect hash TYPE "$key" || return 1
  elif [[ "$kind" != SCAN ]]; then
    return 1
  fi
  for ((page=1; page<=20; page++)); do
    if [[ "$kind" == SCAN ]]; then
      reply="$(redis_cli SCAN "$cursor" MATCH "$LAB_PREFIX:*" COUNT 10)" || break
    else
      reply="$(redis_cli HSCAN "$key" "$cursor" COUNT 2)" || break
    fi
    next="$(printf '%s\n' "$reply" | head -n 1)"
    [[ "$next" =~ ^[0-9]+$ ]] || { echo "Unexpected cursor" >&2; break; }
    cursor="$next"
    printf '%s\n' "$reply" | tail -n +2
    if [[ "$cursor" == 0 ]]; then complete=yes; break; fi
    sleep 0.1
  done
  printf 'Scan complete: %s; cursor: %s\n' "$complete" "$cursor"
  [[ "$complete" == yes ]]
}
```

Run each block only when prerequisites succeeded. SET creations below include NX and a positive EX duration (typically 1800 seconds); non-string creation and expiry are separate operations, and confirmed created keys are recorded before EXPIRE. Existence checks are not atomic ownership controls; the lab depends on an exclusive randomized namespace. Expiry can race subsequent checks. Stop on errors or unexpected responses, including timeouts; do not blindly retry a write whose outcome is unclear. Reconcile the exact run key with the test owner. Do not reuse the namespace or recreate an expired key. No benchmarking, failover or real network disruption is performed.

------------------------------------------------------------------------

## 44. Lab 1 --- Basic Commands

Create and inspect a fresh string.

``` bash
lab_new OK SET "$LAB_PREFIX:basic" hello NX EX 1800 &&
lab_expect hello GET "$LAB_PREFIX:basic" &&
lab_expect 1 EXISTS "$LAB_PREFIX:basic" &&
lab_expect string TYPE "$LAB_PREFIX:basic"
```

Expected: value hello, existence 1, type string.

------------------------------------------------------------------------

## 45. Lab 2 --- Atomic TTL Creation

Set value and expiration in one command.

``` bash
lab_new OK SET "$LAB_PREFIX:cache" payload NX EX 300 &&
redis_cli TTL "$LAB_PREFIX:cache"
```

Expect a positive TTL no greater than 300 seconds when checked promptly.

------------------------------------------------------------------------

## 46. Lab 3 --- Conditional Create

A successful NX write conditions creation on absence. Follow it with an expected conditional no-op. With this raw CLI and these nonempty values, the null reply is represented by empty captured output; check success status and value as well.

``` bash
lab_new OK SET "$LAB_PREFIX:nx-test" first NX EX 1800 &&
lab_change "" SET "$LAB_PREFIX:nx-test" second NX EX 1800 &&
lab_expect first GET "$LAB_PREFIX:nx-test"
```

A rejected NX condition does not change the value or TTL. No preemptive DEL is needed.

------------------------------------------------------------------------

## 47. Lab 4 --- Conditional Update

Update an existing key with XX, then demonstrate a condition failing on an absent key within the run namespace.

``` bash
lab_new OK SET "$LAB_PREFIX:xx-test" v1 NX EX 1800 &&
lab_change OK SET "$LAB_PREFIX:xx-test" v2 XX EX 1800 &&
lab_expect v2 GET "$LAB_PREFIX:xx-test" &&
lab_scope "$LAB_PREFIX:missing-xx" &&
lab_expect 0 EXISTS "$LAB_PREFIX:missing-xx" &&
lab_expect "" SET "$LAB_PREFIX:missing-xx" value XX EX 1800 &&
lab_expect 0 EXISTS "$LAB_PREFIX:missing-xx"
```

The missing key must remain absent. If a condition result differs, stop; don't register the unexpected key as owned.

------------------------------------------------------------------------

## 48. Lab 5 --- Atomic Counter

Apply bounded native increments. Do not retry any ambiguous increment.

``` bash
lab_new OK SET "$LAB_PREFIX:counter" 0 NX EX 1800 &&
lab_change 1 INCR "$LAB_PREFIX:counter" &&
lab_change 2 INCR "$LAB_PREFIX:counter" &&
lab_change 10 INCRBY "$LAB_PREFIX:counter" 8 &&
lab_expect 10 GET "$LAB_PREFIX:counter" &&
redis_cli TTL "$LAB_PREFIX:counter"
```

Expected 10 and a remaining key-level expiration.

------------------------------------------------------------------------

## 49. Lab 6 --- TTL Replacement Behavior

Create an expiring key, replace it with XX but without an expiry, confirm lost TTL, restore it immediately and test KEEPTTL if supported (Redis 6.0+).

``` bash
lab_new OK SET "$LAB_PREFIX:ttl-replace" v1 NX EX 1800 &&
redis_cli TTL "$LAB_PREFIX:ttl-replace" &&
lab_change OK SET "$LAB_PREFIX:ttl-replace" v2 XX &&
lab_expect -1 TTL "$LAB_PREFIX:ttl-replace" &&
lab_change 1 EXPIRE "$LAB_PREFIX:ttl-replace" 300 &&
redis_cli TTL "$LAB_PREFIX:ttl-replace"
```

Expected: positive, then -1, then positive. On supported versions, verify an update preserving the newly set expiry:

``` bash
lab_change OK SET "$LAB_PREFIX:ttl-replace" v3 XX KEEPTTL &&
lab_expect v3 GET "$LAB_PREFIX:ttl-replace" &&
redis_cli TTL "$LAB_PREFIX:ttl-replace"
```

Expect a remaining positive TTL when checked promptly, not a reset to the original duration. If unsupported, record the KEEPTTL test as skipped. If the key has expired, stop rather than recreate it.

------------------------------------------------------------------------

## 50. Lab 7 --- `PERSIST`

Remove a key-level expiry deliberately, verify the effect, and immediately restore it.

``` bash
lab_new OK SET "$LAB_PREFIX:persist-test" value NX EX 1800 &&
redis_cli TTL "$LAB_PREFIX:persist-test" &&
lab_change 1 PERSIST "$LAB_PREFIX:persist-test" &&
lab_expect -1 TTL "$LAB_PREFIX:persist-test" &&
lab_change 1 EXPIRE "$LAB_PREFIX:persist-test" 1800 &&
redis_cli TTL "$LAB_PREFIX:persist-test"
```

Expected -1 after PERSIST and a positive TTL after restoration.

------------------------------------------------------------------------

## 51. Lab 8 --- Multi-Key Read

Create three independent, expiring keys with NX first. All three share this run's hash tag. MSET updates only these three confirmed test keys; MSET has no TTL option.

``` bash
lab_new OK SET "$LAB_PREFIX:m1" before1 NX EX 1800 &&
lab_new OK SET "$LAB_PREFIX:m2" before2 NX EX 1800 &&
lab_new OK SET "$LAB_PREFIX:m3" before3 NX EX 1800 &&
lab_mset &&
lab_expect -1 TTL "$LAB_PREFIX:m1" &&
lab_expect -1 TTL "$LAB_PREFIX:m2" &&
lab_expect -1 TTL "$LAB_PREFIX:m3" &&
lab_change 1 EXPIRE "$LAB_PREFIX:m1" 1800 &&
lab_change 1 EXPIRE "$LAB_PREFIX:m2" 1800 &&
lab_change 1 EXPIRE "$LAB_PREFIX:m3" 1800 &&
redis_cli MGET "$LAB_PREFIX:m1" "$LAB_PREFIX:m2" "$LAB_PREFIX:m3"
```

Expected ordered values one, two, three. Verify TTL on all three after restoration. MSET is demonstrated within one slot, not as a cross-shard transaction. The temporary persistent state is deliberate and test-only.

------------------------------------------------------------------------

## 52. Lab 9 --- Type Failure

Create a hash and inspect its actual type.

``` bash
lab_new 2 HSET "$LAB_PREFIX:user" name Alice status active &&
lab_expect hash TYPE "$LAB_PREFIX:user"
```

After confirming hash type, issue this deliberately invalid read in the isolated test:

``` bash
redis_cli GET "$LAB_PREFIX:user"
```

Expect WRONGTYPE and nonzero status from the -e CLI; this is an expected negative test, not an instruction to repeat on production. Diagnose safely:

``` bash
lab_expect hash TYPE "$LAB_PREFIX:user" &&
redis_cli HGETALL "$LAB_PREFIX:user"
```

The hash remains intact. This example is bounded to two fields.

------------------------------------------------------------------------

## 53. Lab 10 --- Safe Key Inspection

Inspect exactly the hash created in Lab 9.

``` bash
lab_owned "$LAB_PREFIX:user" &&
lab_expect hash TYPE "$LAB_PREFIX:user" &&
redis_cli TTL "$LAB_PREFIX:user" &&
redis_cli MEMORY USAGE "$LAB_PREFIX:user" &&
lab_expect 2 HLEN "$LAB_PREFIX:user"
```

Record TTL, reported bytes, hash type and field count. If MEMORY USAGE is unauthorized, document it as skipped; avoid raising privileges solely to finish a lab.

------------------------------------------------------------------------

## 54. Lab 11 --- `DEL`

Create and synchronously request deletion of a small test string.

``` bash
lab_new OK SET "$LAB_PREFIX:delete-me" small-value NX EX 1800 &&
lab_change 1 DEL "$LAB_PREFIX:delete-me" &&
lab_expect 0 EXISTS "$LAB_PREFIX:delete-me"
```

Expected removal count 1 and key absence. Confirmed creation remains recorded for cleanup verification.

------------------------------------------------------------------------

## 55. Lab 12 --- `UNLINK`

Use UNLINK on one small test key on an engine supporting the command (Redis 4.0+).

``` bash
lab_new OK SET "$LAB_PREFIX:unlink-me" small-training-value NX EX 1800 &&
lab_change 1 UNLINK "$LAB_PREFIX:unlink-me" &&
lab_expect 0 EXISTS "$LAB_PREFIX:unlink-me"
```

Expected removal count 1 and absence. This is not a performance comparison; memory reclamation may lag. If unsupported, skip and document.

------------------------------------------------------------------------

## 56. Lab 13 --- Bounded Collection Retrieval

Create a bounded list; retrieve five elements instead of requesting the entire collection.

``` bash
lab_new 10 RPUSH "$LAB_PREFIX:list" a b c d e f g h i j &&
redis_cli LRANGE "$LAB_PREFIX:list" 0 4 &&
lab_expect 10 LLEN "$LAB_PREFIX:list"
```

Expected a, b, c, d, e and length 10.

------------------------------------------------------------------------

## 57. Lab 14 --- Incremental Keyspace Scan

Run a rate-limited scan of only this run's namespace, at most 20 pages.

``` bash
lab_scan SCAN
```

A complete iteration returns cursor 0 after a successful response. If the page cap or an error stops it early, record partial results, not a complete inventory. MATCH does not constrain server scan work to the namespace; COUNT is a hint. Do not use results for deletion.

------------------------------------------------------------------------

## 58. Lab 15 --- Hash Scan

Create a small hash, then perform bounded cursor iteration.

``` bash
lab_new 5 HSET "$LAB_PREFIX:inventory" product:1001 10 product:1002 20 product:1003 30 product:1004 40 product:1005 50 &&
lab_scan HSCAN "$LAB_PREFIX:inventory"
```

Expected field/value pairs, not guaranteed order or page size. Compact hashes may return all entries at once. Duplicates may occur; do not use raw newline parsing for arbitrary binary values in production.

------------------------------------------------------------------------

# Failure Injection

## 59. Failure 1 --- `WRONGTYPE`

Review the expected WRONGTYPE from Section 52. Confirm the key remains a hash and read a known field:

``` bash
lab_owned "$LAB_PREFIX:user" &&
lab_expect hash TYPE "$LAB_PREFIX:user" &&
lab_expect Alice HGET "$LAB_PREFIX:user" name
```

No writes or deletions are required to diagnose the mismatch.

------------------------------------------------------------------------

## 60. Failure 2 --- Lost TTL

Repeat the lost-TTL failure in one fresh isolated key; restore expiration immediately.

``` bash
lab_new OK SET "$LAB_PREFIX:lost-ttl" v1 NX EX 1800 &&
lab_change OK SET "$LAB_PREFIX:lost-ttl" v2 XX &&
lab_expect -1 TTL "$LAB_PREFIX:lost-ttl" &&
lab_change 1 EXPIRE "$LAB_PREFIX:lost-ttl" 1800 &&
redis_cli TTL "$LAB_PREFIX:lost-ttl"
```

Expected -1 after the replacing write, then a positive TTL. Update the application contract, not merely the symptom.

------------------------------------------------------------------------

## 61. Failure 3 --- Conditional Write Rejected

Demonstrate failed conditional creation without replacing an existing value.

``` bash
lab_new OK SET "$LAB_PREFIX:condition" existing NX EX 1800 &&
lab_change "" SET "$LAB_PREFIX:condition" replacement NX EX 1800 &&
lab_expect existing GET "$LAB_PREFIX:condition"
```

Expected null/no-op on the second SET, not an error. In a typed client distinguish a protocol null reply from an empty string or exception.

------------------------------------------------------------------------

## 62. Failure 4 --- Oversized Result Design

Do not create a million-element list.

Review this proposed command:

``` text
LRANGE production:events 0 -1
```

Assume:

``` text
LLEN = 5,000,000
```

Ask:

``` text
How large is the response?
Does the caller need every item?
Can pagination/bounded retrieval be used?
Should this data structure be redesigned?
```

Safe failure injection can be analytical rather than destructive.

------------------------------------------------------------------------

## 63. Failure 5 --- Retry Ambiguity

Conceptual exercise:

Hypothetically, a client sends (do not execute; no key is created in the lab):

``` text
INCR tutorial:chapter04:billing-attempts
```

Connection drops before response.

Questions:

``` text
Did Redis execute INCR?
Can client know?
What happens if application retries?
Can the business operation tolerate duplicate increment?
```

This exercise teaches why retry policies cannot be designed only from
network-error types.

------------------------------------------------------------------------

# Troubleshooting

## 64. Command Returns `WRONGTYPE`

Check:

``` text
TYPE <key>
```

Then:

``` text
compare expected schema
check key namespace
check recent deployment
check old cache versions
check TTL
identify writer
```

Do not blindly delete the key.

------------------------------------------------------------------------

## 65. `SET NX` Does Nothing

Check:

``` text
EXISTS <key>
TYPE <key>
TTL <key>
```

Potential explanation:

``` text
key already exists
```

Do not print sensitive values to logs or tickets. Read the actual value only when authorized and necessary to establish ownership. For lock-like patterns, also investigate:

``` text
owner
expiration
safe release semantics
client failure
```

------------------------------------------------------------------------

## 66. Key No Longer Expires

Check:

``` text
TTL <key>
```

If:

``` text
-1
```

investigate:

``` text
replacement SET
PERSIST
application deployment
manual operation
incorrect write path
```

------------------------------------------------------------------------

## 67. Command Latency Suddenly High

Investigate:

``` text
command type
key size
collection cardinality
requested range
response size
CPU
network
slowlog
hot key
client behavior
concurrent workload
```

Do not conclude:

``` text
Redis is slow
```

without identifying the command and object involved.

------------------------------------------------------------------------

## 68. Delete Causes Latency

Investigate:

``` text
DEL or UNLINK?
key type?
key memory?
collection cardinality?
frequency of deletion?
CPU pressure?
memory pressure?
```

Large-object lifecycle should be part of application design.

------------------------------------------------------------------------

## 69. Application Pool Exhausted

Check whether the application uses:

``` text
blocking consumers
long commands
large responses
slow network
too-small pool
connection leaks
```

Separate long-lived blocking workloads from normal request/response
traffic where appropriate.

------------------------------------------------------------------------

# Production Command-Safety Framework

## 70. Before Running a Production Command

Ask:

``` text
What database?
What environment?
What key or pattern?
Read or write?
What data type?
How large is the key?
How many keys?
What is command complexity?
How large can the response be?
Can it block?
Can it delete data?
Can it change TTL?
Can it affect every key?
Can it be safely retried?
What happens if connection fails mid-operation?
```

------------------------------------------------------------------------

## 71. Risk Classes

A practical operational classification:

### Low-risk diagnostic

Examples:

``` text
TYPE specific-key
TTL specific-key
EXISTS specific-key
```

### Bounded diagnostic

Examples:

``` text
MEMORY USAGE specific-key
HLEN specific-key
SCAN with controlled pattern/count
```

### Application write

Examples:

``` text
SET
HSET
INCR
EXPIRE
```

Requires ownership and semantic understanding.

### Potentially expensive

Examples:

``` text
full large collection retrieval
large multi-key operation
large synchronous deletion
```

### High-impact administrative/destructive

Database-wide or cluster-impacting operations require explicit
operational controls.

------------------------------------------------------------------------

# Runbooks

## 72. Runbook --- Unexpected Redis Command Latency

``` text
1. Capture timestamp and affected service.
2. Identify exact Redis command.
3. Identify database and endpoint.
4. Identify key or key pattern if safe.
5. Determine key type.
6. Determine key size/cardinality.
7. Determine response size.
8. Check database/shard CPU.
9. Check memory pressure.
10. Check connection/client metrics.
11. Check slow-command evidence.
12. Check hot-key/skew indicators.
13. Check recent deployment/workload changes.
14. Reproduce only in a safe environment when possible.
15. Remediate command/data model rather than only scaling infrastructure.
16. Validate latency after remediation.
```

When allowed, inspect a bounded `SLOWLOG GET 10` sample. Slowlog measures server command execution time, not network, pool waiting or complete client latency; protect command arguments in evidence. Compare per-shard and endpoint metrics with client p95/p99 and request budgets. Pause or limit workload only under the incident/change procedure.

------------------------------------------------------------------------

## 73. Runbook --- Accidental Persistent Cache Key

``` text
1. Confirm key should be cache data.
2. Run TTL.
3. Confirm result is -1.
4. Identify writer/application owner.
5. Determine expected TTL.
6. Check whether SET replacement removed TTL.
7. Check recent deployment.
8. Obtain approval; coordinate with writers and apply the intended expiration only to the confirmed key.
9. Fix application write semantics.
10. Inspect similar namespace keys with a rate-limited bounded traversal; do not expire all matches automatically.
11. Monitor memory trend.
```

------------------------------------------------------------------------

## 74. Runbook --- Production Key Deletion

``` text
1. Confirm exact environment.
2. Confirm exact database.
3. Confirm exact key.
4. Identify application/data owner.
5. TYPE key.
6. TTL key.
7. MEMORY USAGE key.
8. Check type-specific size/cardinality.
9. Confirm whether key is cache or source-of-truth data.
10. Confirm application recreation behavior.
11. Determine DEL vs UNLINK.
12. Obtain required change/incident approval; confirm recovery and stop criteria.
13. Recheck identity and execute the approved exact-key operation at bounded rate.
14. Verify key state.
15. Observe application errors, cache misses, and source-of-truth load.
16. Observe Redis latency/CPU/memory; stop on agreed thresholds.
17. Record operation in incident/change notes.
```

------------------------------------------------------------------------

## 75. Runbook --- Retry-Related Duplicate Operation

``` text
1. Capture client timeout/error.
2. Identify exact command.
3. Determine whether command is idempotent.
4. Determine whether Redis may have executed it.
5. Review client retry policy.
6. Check application/business identifier.
7. Check for duplicate counter/event/list/stream effects.
8. Stop uncontrolled retries if causing amplification.
9. Reconcile using stable business identifiers; correct application idempotency strategy.
10. Validate under injected network failure in non-production.
```

------------------------------------------------------------------------

# Lab Cleanup

## 76. Delete Only Tutorial Keys

Clean up only keys whose creation was confirmed by this run. Verify the exact original test target and run prefix first. A dedicated disposable database and exclusive namespace are prerequisites. Never use scan output as the deletion list. Use single-key UNLINK for engines supporting it; for this tiny test dataset only, choose DEL if UNLINK is explicitly unsupported and DEL is authorized.


``` bash
printf 'Cleanup: %s on %s:%s\n' "$LAB_PREFIX" "$REDIS_HOST" "$REDIS_PORT"
cleanup_ok=yes
for key in "${LAB_KEYS[@]}"; do
  lab_owned "$key" || { cleanup_ok=no; break; }
  result="$(redis_cli UNLINK "$key")" || { cleanup_ok=no; break; }
  [[ "$result" == 0 || "$result" == 1 ]] || { cleanup_ok=no; break; }
done
for key in "${LAB_KEYS[@]}"; do
  lab_expect 0 EXISTS "$key" || { cleanup_ok=no; break; }
done
printf 'All confirmed keys absent: %s\n' "$cleanup_ok"
unset REDISCLI_AUTH REDIS_PASSWORD LAB_WRITES_APPROVED
unset -f lab_scope lab_expect lab_owned lab_new lab_change lab_mset lab_scan redis_cli verify_tls
```

If cleanup_ok is no, retain the exact prefix and confirmed key list. Re-establish the original approved TLS connection for reconciliation; do not blindly retry ambiguous writes or assume keys found by broad scan are owned. If shell state is lost, reconcile with the test owner using exact run evidence. Do not delete credentials or shared certificates. Never use FLUSHDB, FLUSHALL, wildcard deletion or an unbounded scan for cleanup.

------------------------------------------------------------------------

# Validation

## 77. Knowledge Questions

You should be able to answer:

1.  Why is command semantics more important than memorizing syntax?
2.  What does `SET NX` do?
3.  What does `SET XX` do?
4.  Why can `SET key value EX 300` be safer than separate `SET` and
    `EXPIRE` operations?
5.  Why is `INCR` preferable to a client-side GET/increment/SET
    sequence?
6.  What does `TTL = -1` mean?
7.  What does `TTL = -2` mean?
8.  How can a replacement `SET` affect an existing TTL?
9.  What is `PERSIST` used for?
10. What is the operational difference between `DEL` and `UNLINK`?
11. Why should key size be inspected before deleting an unfamiliar
    production key?
12. Why can `MGET` become expensive even though it reduces round trips?
13. Why does result size matter even for efficient Redis commands?
14. Why can `HGETALL` be dangerous on a huge hash?
15. Why is `SCAN` preferable to routine `KEYS *` use on large production
    keyspaces?
16. Is `COUNT` an exact page size for `SCAN`?
17. Why can blocking commands exhaust a connection pool?
18. Why can a Redis timeout create an ambiguous write outcome?
19. Under what conditions can an exact-value `SET` be retried safely, and why is an ambiguous `INCR` unsafe to retry without deduplication?
20. Why should administrative commands have change controls?
21. What information should be captured before production deletion?
22. Why can application command design matter more than adding Redis
    capacity?

------------------------------------------------------------------------

## 78. Hands-On Acceptance Checklist

Record test date, engine/Redis Software versions, topology, test endpoint identifier, permissions, observed replies and cleanup evidence. Mark items only after execution. Document unsupported/skipped steps. Static review does not establish live acceptance.

-   [ ] Executed basic `SET` and `GET`.
-   [ ] Used `EXISTS`.
-   [ ] Used `TYPE`.
-   [ ] Created a key atomically with TTL.
-   [ ] Used `SET NX`.
-   [ ] Used `SET XX`.
-   [ ] Used atomic `INCR`.
-   [ ] Demonstrated TTL loss on replacement.
-   [ ] Verified KEEPTTL if supported; otherwise recorded as skipped.
-   [ ] Restored expiration intentionally.
-   [ ] Used `PERSIST`.
-   [ ] Used `MSET`.
-   [ ] Used `MGET`.
-   [ ] Reproduced `WRONGTYPE`.
-   [ ] Diagnosed type with `TYPE`.
-   [ ] Used `MEMORY USAGE`.
-   [ ] Used `DEL`.
-   [ ] Used `UNLINK`.
-   [ ] Retrieved a bounded List range.
-   [ ] Iterated with `SCAN` and recorded complete/partial result.
-   [ ] Iterated a Hash with `HSCAN`.
-   [ ] Analyzed retry ambiguity.
-   [ ] Cleaned up only tutorial keys.

------------------------------------------------------------------------

## 79. Production Acceptance Checklist

Before approving application Redis commands:

-   [ ] Command inventory documented.
-   [ ] Data types documented.
-   [ ] Command complexity reviewed.
-   [ ] Maximum object size considered.
-   [ ] Maximum collection cardinality considered.
-   [ ] Maximum response size considered.
-   [ ] TTL semantics tested.
-   [ ] Replacement-write TTL behavior tested.
-   [ ] Conditional writes used where appropriate.
-   [ ] Atomic native operations used where appropriate.
-   [ ] Retry behavior documented.
-   [ ] Non-idempotent retry risks reviewed.
-   [ ] Multi-key slot placement, routing, and atomicity tested against target Redis Software deployment.
-   [ ] Large deletion strategy reviewed.
-   [ ] Blocking command connection usage reviewed.
-   [ ] Broad keyspace operations avoided.
-   [ ] Administrative/destructive commands controlled.
-   [ ] Production runbooks documented.
-   [ ] Client metrics and Redis observability available.

------------------------------------------------------------------------

## 80. Key Takeaways

1.  A Redis command can be syntactically valid and still be
    operationally unsafe.
2.  Native atomic commands reduce client-side race conditions.
3.  Conditional `SET` options are important application primitives.
4.  TTL semantics must be tested as part of write behavior.
5.  Replacing a key can change its expiration behavior.
6.  `DEL` and `UNLINK` have different memory-reclamation behavior.
7.  Command cost depends on both command complexity and data size.
8.  Large responses can create latency even when lookup itself is
    efficient.
9.  Avoid retrieving entire unbounded collections by default.
10. Use incremental scanning for large keyspaces and collections where
    appropriate.
11. Blocking operations consume connection resources.
12. Timeouts can create ambiguous outcomes for writes.
13. Retry safety depends on command semantics.
14. Production deletion should begin with inspection, ownership, and
    impact analysis.
15. Application command design is a core part of Redis performance
    engineering.

------------------------------------------------------------------------

## 81. References

Validate production behavior against documentation for the Redis version
and Redis Enterprise / Redis Software release you operate.

-   [Command reference](https://redis.io/docs/latest/commands/)
-   [SET](https://redis.io/docs/latest/commands/set/)
-   [EXPIRE](https://redis.io/docs/latest/commands/expire/)
-   [TTL](https://redis.io/docs/latest/commands/ttl/)
-   [PTTL](https://redis.io/docs/latest/commands/pttl/)
-   [PERSIST](https://redis.io/docs/latest/commands/persist/)
-   [INCR](https://redis.io/docs/latest/commands/incr/)
-   [HINCRBY](https://redis.io/docs/latest/commands/hincrby/)
-   [EXISTS](https://redis.io/docs/latest/commands/exists/)
-   [MEMORY USAGE](https://redis.io/docs/latest/commands/memory-usage/)
-   [DEL](https://redis.io/docs/latest/commands/del/)
-   [UNLINK](https://redis.io/docs/latest/commands/unlink/)
-   [MGET](https://redis.io/docs/latest/commands/mget/)
-   [MSET](https://redis.io/docs/latest/commands/mset/)
-   [MSETEX](https://redis.io/docs/latest/commands/msetex/)
-   [SCAN, HSCAN, SSCAN and ZSCAN](https://redis.io/docs/latest/commands/scan/)
-   [LRANGE](https://redis.io/docs/latest/commands/lrange/)
-   [BLPOP](https://redis.io/docs/latest/commands/blpop/)
-   [XREAD](https://redis.io/docs/latest/commands/xread/)
-   [Transactions](https://redis.io/docs/latest/develop/using-commands/transactions/)
-   [Pipelining](https://redis.io/docs/latest/develop/using-commands/pipelining/)
-   [Multi-key operation compatibility](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
-   [Keyspace and expiration](https://redis.io/docs/latest/develop/using-commands/keyspace/)
-   [redis-py production usage](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
-   [SLOWLOG GET](https://redis.io/docs/latest/commands/slowlog-get/)
-   [Redis Software clustering](https://redis.io/docs/latest/operate/rs/databases/durability-ha/clustering/)
-   [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)

------------------------------------------------------------------------

# Next Chapter

[Chapter 05 --- Redis Enterprise Databases, Endpoints & Configuration](05-redis-enterprise-databases-endpoints-configuration.md)

Chapter 05 will cover:

-   Redis Enterprise database architecture
-   database lifecycle
-   endpoints
-   memory limits
-   replication configuration
-   persistence configuration
-   eviction policy
-   shard count
-   proxy behavior
-   database configuration inspection
-   safe configuration changes
-   hands-on database inspection lab
-   failure injection
-   troubleshooting
-   production database configuration runbook
-   acceptance checklist
