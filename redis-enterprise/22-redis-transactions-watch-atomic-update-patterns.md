# Chapter 22 — Redis Transactions, WATCH & Atomic Update Patterns

[← Previous · 21](21-redis-pipelining-batching-round-trip-optimization.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 23 →](23-redis-lua-scripting-server-side-atomic-logic.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 3 — Application Reliability & Command Engineering\
**Level:** Intermediate → Production Redis Concurrency Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** MULTI/EXEC, DISCARD, optimistic concurrency, WATCH,
compare-and-set, conflict injection, bounded retries, transaction error
behavior, pipelines vs. transactions, Lua alternatives, cluster-slot
constraints, observability, troubleshooting, runbooks, and production
acceptance

------------------------------------------------------------------------

# 1. Objective

Individual command execution on the relevant Redis primary is atomic with respect to other commands, but that alone does not make a sequence of client operations, a cross-shard operation, or a replicated state durable or strictly consistent.

Example:

``` text
read current value
validate condition
write new value
```

Without concurrency control:

``` text
Client A reads version 10
Client B reads version 10

Client A writes version 11
Client B writes version 11
```

One update may overwrite another.

Redis provides several mechanisms for atomic update patterns:

``` text
MULTI / EXEC
WATCH
Lua/server-side logic
atomic built-in commands
```

By the end, you should be able to:

-   Explain Redis transaction semantics.
-   Use `MULTI`, `EXEC`, and `DISCARD`.
-   Understand command queuing.
-   Explain what Redis transactions do not provide.
-   Use `WATCH` for optimistic concurrency.
-   Implement compare-and-set.
-   Detect transaction conflicts.
-   Build bounded retry loops.
-   Add backoff and jitter.
-   Understand transaction error behavior.
-   Distinguish transactions from pipelines.
-   Prefer atomic built-in commands where appropriate.
-   Understand when Lua/server-side logic is a better fit.
-   Understand cluster slot constraints.
-   Test concurrent updates.
-   Observe conflicts and retries.
-   Troubleshoot transaction incidents.
-   Build production runbooks and acceptance criteria.

Prerequisites: [Chapter 02 (verified connections)](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 04 (command semantics)](04-redis-commands-command-semantics-safe-operations.md), [Chapter 07 (slots)](07-hash-slots-key-distribution-sharding-internals.md), [Chapter 08 (replication)](08-replication-architecture-primary-replica-behavior.md), [Chapter 11 (TTL and verified TLS lab connector)](11-ttl-expiration-cache-freshness-engineering.md), [Chapter 15 (source admission)](15-cache-stampede-thundering-herd-source-protection.md), [Chapter 18 (hot keys)](18-redis-hot-keys-big-keys-workload-skew-engineering.md), [Chapter 19 (hard observation deadline)](19-redis-ttl-strategy-expiration-engineering-data-freshness.md), [Chapter 20 (revision/epoch guards)](20-redis-cache-invalidation-consistency-change-propagation.md), and [Chapter 21 (pipelining and unknown outcomes)](21-redis-pipelining-batching-round-trip-optimization.md). This chapter explains isolated Redis execution, optimistic concurrency and ambiguous results—not ACID across machines, failover or an external source. Required lab is an offline state-machine model; optional isolated live check is not concurrency/performance qualification.

------------------------------------------------------------------------

# 2. Core Production Principle

Use the simplest atomic primitive that correctly solves the problem.

Prefer:

``` text
single atomic Redis command
```

before:

``` text
transaction
```

and prefer a clear bounded transaction before inventing a complex
distributed locking protocol.

Examples:

``` redis
INCR counter
HINCRBY hash field 1
SET key value NX
```

already provide atomic server-side operations for their individual
semantics.

Single command atomicity does not imply retry idempotency, external transaction atomicity or acknowledged-write durability. Choose the smallest supported operation with the required comparison, scope, deadline and error semantics. A replicated/failover or Active-Active deployment requires separate validation of its consistency and supported operations. Cache-aside writes additionally require Chapter 19/20 observation, scoped revision and epoch checks.

------------------------------------------------------------------------

# Part 1 --- Individual Command Atomicity

## 3. Single Commands

`INCR key` atomically increments an integer string on the relevant server without client GET/SET. It uses signed 64-bit integer semantics, rejects wrong type/non-integer/overflow, initializes a missing key from zero (creates a key without TTL), and retains existing key expiration. `HINCRBY` updates an integer hash field (missing field treated as zero; missing hash may be created). Check type, range and lifecycle. Neither command is automatically safe to replay after unknown outcome. For a TTL-bound counter that must not reappear, guard existence/eligibility atomically; a pre-read is not enough.

------------------------------------------------------------------------

# Part 2 --- Unsafe Read-Modify-Write

## 4. Race

Two readers can both observe 10, calculate 11 and write 11: two intended increments, only one reflected. The problem is the gap between independent commands, not broken atomicity of SET. Use INCR for true increment; if a read-dependent predicate requires several operations, use a suitable conditional primitive, WATCH with a valid same-connection context, or bounded Lua. Do not re-age or recreate a cache value by a blind SET.

------------------------------------------------------------------------

# Part 3 --- MULTI

## 5. Begin Transaction

`MULTI` begins a transaction on the connection. Ordinary queued commands return QUEUED if accepted (not their final results); commands are not executed until EXEC. A queue-time error can mark the transaction dirty. WATCH must be issued before MULTI. Do not share a transactional connection with unrelated work. A redis-py pipeline may buffer MULTI/commands/EXEC locally until execute(), rather than sending raw MULTI immediately.

------------------------------------------------------------------------

# Part 4 --- EXEC

## 6. Execute Queued Commands

`EXEC` runs an accepted queue in order without interleaving other clients' commands on the relevant Redis execution context. Return values matter: a reply array has one outcome per executed command (including errors or nil conditional results); a null EXEC reply is a confirmed optimistic abort when watched state changed, with no queued commands executed; a confirmed EXECABORT from an invalid queue also runs none. A connection error/timeout or malformed vector is not a null EXEC and is unknown if dispatch was possible. Atomic execution isolation does not mean all commands succeed, rollback, durable replication or cross-shard transaction support. EXEC clears watches.

------------------------------------------------------------------------

# Part 5 --- DISCARD

## 7. Cancel Queued Transaction

`DISCARD` before EXEC empties the queued transaction and releases that connection's WATCH state. It is not a rollback of already executed commands. `UNWATCH` before MULTI clears all watched keys when a read predicate does not justify an update; reset/disconnect releases connection state. Ensure cleanup even on early return or exceptions. A local redis-py pipeline reset of an unsent buffer is not necessarily a server DISCARD command.

------------------------------------------------------------------------

# Part 6 --- Transaction Example

## 8. CLI

Conceptual wire transcript (symbolic disposable keys only; never paste against a shared DB):

```text
MULTI                     -> OK
SET key new-value XX KEEPTTL -> QUEUED
GET key                   -> QUEUED
EXEC                      -> array, e.g. [OK, new-value]
```

Assumes the string key already exists and KEEPTTL is supported (engine 6.0+). If XX is false, the SET result is nil and later GET may also return nil; QUEUED did not prove it succeeded. Use the isolated runner/model instead of standalone static-key commands.

------------------------------------------------------------------------

# Part 7 --- What Redis Transactions Are Not

## 9. Not a Relational Database Transaction Model

Redis transactions provide serial execution of an accepted queue on the relevant server but not general rollback, external ACID or arbitrary cross-shard isolation. WATCH adds optimistic abort on observed writes, not snapshot isolation of an external data source. Read replicas/failover and restore can change visible state; asynchronous replication may lose acknowledged writes. WAIT acknowledges replication progress but is not a consensus or strict durability/linearizability guarantee, and does not itself make an external transaction atomic. Verify actual persistence, replication, product/topology and failover behavior before making guarantees.

------------------------------------------------------------------------

## 10. No General Rollback of Executed Commands

Runtime errors inside EXEC (e.g. wrong Redis type or invalid integer) appear as per-command replies; other commands execute, including valid commands queued after the error. Neither MULTI/EXEC nor Lua guarantees rollback of preceding successful mutations after runtime errors. Prevalidate types/constraints before mutations, use a single atomic mutating command if possible, or design safe partial states and reconciliation. A transaction's EXEC reply array is not an all-success signal; every command must be assessed.

------------------------------------------------------------------------

# Part 8 --- Queue-Time Errors

## 11. Invalid Queuing

Queue-time errors, e.g. an unknown command or wrong argument count, can cause a dirty transaction; in modern Redis a confirmed EXECABORT rejects that transaction without executing its queued operations. Not all malformed values or command options are caught during queuing: some validation occurs when an actual command runs inside EXEC. Out-of-memory or ACL/topology errors can have command/version-specific timing. Distinguish a confirmed server abort from a runtime error and unknown transport. Do not retry by exception name alone.

------------------------------------------------------------------------

# Part 9 --- Runtime Errors

## 12. Wrong-Type Example

Conceptual accepted queue against a known existing string key: `SET key v3 XX KEEPTTL`, `LLEN key`, `SET key v4 XX KEEPTTL`. LLEN requires a list and returns WRONGTYPE at runtime; the two valid SETs may return OK and the final value can be v4. Inspect the array in order; no rollback. The optional lab uses read-only LLEN, not LPUSH that could create a persistent list if the key was missing. The offline model demonstrates exact runtime behavior independent of network.

------------------------------------------------------------------------

# Part 10 --- Optimistic Concurrency

## 13. Concept

Optimistic flow: obtain the correct connection on the authoritative Redis execution context; WATCH all keys involved in the predicate before reading; read current state, validate scope/version/deadline and compute bounded pure deterministic update; MULTI then queue commands; EXEC. A confirmed watch abort can allow a fresh attempt under policy. A missed predicate or expired/missing guard is not a successful update. Do not return an old read when the attempted update was rejected; no external I/O or effects in retryable logic.

------------------------------------------------------------------------

# Part 11 --- WATCH

## 14. Monitor Key Changes

WATCH registers keys on a single connection before MULTI; it does not prevent writes by other clients. Changes made by any client (including the watching client before EXEC), creation/deletion, expiry and eviction can invalidate the watch. Redis versions before 6.0.9 did not abort a WATCHed transaction on expiration; verify deployed version/product. Rewriting the same bytes with an actual modifying command can abort even when values compare equal. WATCH calls accumulate; EXEC (success/abort) and DISCARD clear watches; UNWATCH explicitly clears them before MULTI; disconnection loses them. Commands merely queued inside MULTI do not modify until execution. Never re-establish WATCH on a new connection and reuse old observed state.

------------------------------------------------------------------------

# Part 12 --- Compare-and-Set

## 15. CAS Pattern

CAS means compare an expected state and only update if the predicate still holds at the atomic boundary. WATCH before read protects concurrent changes through EXEC on that connection; read and compare expected actual type/bytes, scope, authoritative revision/epoch, observation deadline and missing state, then queue conditional mutation. A client may abandon after mismatch (UNWATCH/reset); if EXEC returns null, none of the queued commands ran. Always verify the result(s); the comparison alone is not evidence of a completed write. A plain value CAS can miss historical ABA changes (A→B→A before watching); use non-reused version/incarnation and generation as appropriate, not just equality of bytes.

------------------------------------------------------------------------

# Part 13 --- Conflict Timeline

## 16. Example

Deterministic interleaving: A WATCHes k, reads 10; B commits a modification to 11; A queues a write of 12 and sends EXEC on its watched connection. The confirmed server null reply means none of A's queued commands ran. An ABA change 10→11→10 during the watch also invalidates it, even though a later GET can see 10. If the reply is lost or SDK reports a connection failure, outcome is unknown rather than a proven contention abort. Do not re-execute based only on observed final value.

------------------------------------------------------------------------

# Part 14 --- Retry

## 17. Conflict Is Expected

A confirmed null EXEC is normal contention (or another watched-key modification such as expiry); classify separately from queue abort, conditional mismatch, runtime error, unknown dispatch/completion and dependency errors. Retry only if the entire operation may be freshly recalculated from authoritative state and a confirmed no-execution result is exposed by the actual adapter. redis-py can raise WatchError for both null EXEC and network failure while watching (including around EXEC); never equate all WatchError with safe retry, parse error messages, or retry a mixed transaction automatically.

------------------------------------------------------------------------

# Part 15 --- Bounded Retry

## 18. Never Retry Forever

Use a finite maximum attempts (including first), monotonic overall deadline, per-attempt socket and pool budgets, capped exponential full jitter, writer/global admission and observable exhaustion. A timeout does not cancel an already dispatched EXEC. After each attempt, if outcome is confirmed success even after the soft deadline, preserve success evidence; do not relabel it a safe failure. If unknown, stop/reconcile immediately. Retry only proven no-execution and authorized pure recomputation; do not hold watched connection during sleep. A real timer deadline is not hard network cancellation. The offline retry controller in section 48 explicitly consumes confirmed outcomes, not generic WatchError.

------------------------------------------------------------------------

# Part 16 --- Retry Jitter

## 19. Purpose

Choose full jitter uniformly in `[0, min(cap, base × 2^(attempt-1), remaining_budget)]` after a positively confirmed no-execution abort, releasing WATCH/pool connection first. Use bounded attempts and check remaining budget before the next attempt; no sleep or retry after final attempt or unknown. Jitter reduces synchronized retries but cannot fix incorrect retry semantics or an overloaded hot key. Use an approved budget rather than universal constants.

------------------------------------------------------------------------

# Part 17 --- High Contention

## 20. Optimistic Concurrency Has Limits

If a key is extremely hot:

``` text
many writers
 -> frequent WATCH conflicts
 -> retries
 -> latency
```

At high contention, reconsider the data model or use a more suitable
atomic primitive.

Expected contention depends on watched-key update rate, WATCH-to-EXEC window, number of relevant keys and writer concurrency. More retries can increase server load and pool occupancy. Measure confirmed aborts independently of network ambiguity, reduce pure compute time/admission, partition independent state or choose native single-command/compact Lua where semantics fit. Do not weaken the guarded predicate just to improve success.

------------------------------------------------------------------------

# Part 18 --- Built-In Atomic Operations

## 21. Prefer Them When Possible

INCR is simpler for an unconditional increment and keeps the TTL of an existing key. INCR on a missing key creates a persistent counter; if expiration must end that counter's lifecycle, use an atomic existing-key/TTL condition (the optional isolated runner guards with Lua), not GET/PTTL then INCR in separate commands. Handle signed 64-bit overflow, noninteger values, wrong type and unknown outcome. Do not use current counter value alone to identify which caller's increment happened.

------------------------------------------------------------------------

# Part 19 --- Conditional SET

## 22. Built-In Condition

`SET key token NX EX 30` atomically creates the value only if absent with a relative expiration; `XX` only writes an existing key; `KEEPTTL` (engine 6.0+) preserves current expiry, ordinary SET removes it. `PXAT`/`EXAT` (6.2+) specify absolute deadlines. A conditional non-write response (nil without GET) is not success. Redis engine 8.4+ adds IFEQ/IFNE/IFDEQ/IFDNE options for value/digest conditions, subject to exact Redis Software/client compatibility; IFEQ requires an existing matching value and is not historical ABA detection. Choose a supported primitive matching the predicate; e.g. compare expected revision and preserve original hard cutoff. A lease-like NX EX creation is not automatically a robust distributed lock: unique token, conditional release, lease expiry, stale holder fencing and failover assumptions are essential (Chapter 24), not blind DEL or renewed TTL.

------------------------------------------------------------------------

# Part 20 --- Transactions vs. Pipelines

## 23. Pipeline

Primary goal:

``` text
reduce network round trips
```

A nontransactional pipeline submits independent commands without a per-command round trip wait; no uninterrupted group execution, rollback or predicate isolation. Chapter 21 covers result mapping and unknown outcomes.

------------------------------------------------------------------------

## 24. Transaction

Transactions group the accepted queue for uninterrupted execution on the relevant primary. They can also use pipelined transport, but they change isolation semantics and failure modes. Runtime error may leave partial effects; WATCH null EXEC is a separate no-execution abort. Choose transaction only for a documented atomic execution requirement; no arbitrary cross-shard or external transaction consistency.

------------------------------------------------------------------------

# Part 21 --- redis-py Pipeline API

## 25. Important Behavior

Regular redis-py `Redis.pipeline(transaction=True)` (default True) supports MULTI/EXEC; `transaction=False` opts out. Under WATCH, the pipeline binds a single connection, watch/read calls execute immediately until explicit `multi()` switches to buffering. Use context manager/reset across every return and exception; do not share mutable pipeline objects across threads. `execute(raise_on_error=False)` can expose mixed execution results but does not suppress all transport/queue/client errors. Convenience `transaction()` methods may retry WatchError by design; do not use them blindly for non-idempotent or ambiguous writes. RedisCluster support/defaults vary by SDK/version; verify deployed proxy/API and effective no-replay settings.

------------------------------------------------------------------------

# Part 22 --- WATCH With redis-py

## 26. Typical Pattern

The `watch_cas_once` function in section 50 performs only one attempt, validates exact synthetic increasing version bytes and positive TTL, queues SET XX KEEPTTL, and checks a single full result. Read-side failures before execute are NOT_DISPATCHED; a generic exception or WatchError after possible dispatch is UNKNOWN (could be null EXEC or connection failure), never retried. Known SET non-write is NOT_UPDATED; a positional server error is RUNTIME_ERROR, not automatically no side effect. Context manager resets the connection; a fresh attempt requires fresh WATCH and read, not a stale snapshot. The separate offline retry controller operates only on explicitly confirmed no-execution outcomes. Do not claim real client conflict classification from a string comparison or mock.

------------------------------------------------------------------------

# Part 23 --- Lua Alternative

## 27. Server-Side Compare-and-Set

A script can read, validate and compare the current revision, check eligibility, then perform a single bounded conditional write without a client-side gap. Redis serializes script execution relative to other commands on the relevant server; Lua is not rollback-on-error or external transaction coordination. Avoid scripts that perform an early mutation and then error; declare KEYS explicitly, validate arguments/types before mutation, and keep work small. Section 54's version-marker script compares fixed-width decimal strings (not Lua numeric doubles for 64-bit revisions), uses XX KEEPTTL, no automatic creation, and returns explicit status. Production needs source/epoch/authorized scope and original hard deadline; equality plus TTL alone is not a full cache consistency protocol.

------------------------------------------------------------------------

# Part 24 --- WATCH vs. Lua

## 28. WATCH Strength

Useful when:

``` text
application needs to inspect state
logic is naturally optimistic
conflicts are uncommon
```

Consider application compute complexity and connection pinning. The window should contain only bounded, side-effect-free reads/computation of watched state; no source network call, lock wait or external side effect. If actual SDK cannot distinguish proven conflict from unknown, choose a safe conservative outcome protocol rather than auto-retry.

------------------------------------------------------------------------

## 29. Lua Strength

Useful when:

``` text
logic is small
logic can run atomically server-side
extra round trips are undesirable
```

Keep server-side logic bounded and well understood.

Use scripts only for small bounded work with validated keys and all condition checks before a single mutation, verify deployed commands/ACLs and error semantics. A script can block command processing; unknown response after mutation still requires reconciliation. Scripts are cacheable but can be lost on restart/failover; Chapter 23 covers EVAL/EVALSHA and safe handling. Lua atomicity is local to supported execution context, not a distributed transaction.

------------------------------------------------------------------------

# Part 25 --- Long Transactions

## 30. Avoid Excessive Work

Bound number of commands, encoded input and response bytes, work/cost, WATCH duration and permitted concurrency. Large queues consume memory and delay other clients because accepted EXEC commands run without interleaving. Lua also blocks during execution; a client deadline does not kill server work. Watch only correctness-relevant keys and release connection before backoff. Use admission/stop thresholds, separate staging tests, not deliberately long transactions in production.

------------------------------------------------------------------------

# Part 26 --- Large Payloads

## 31. Transaction Size

A transaction with many large writes can create:

``` text
network burst
memory pressure
replication load
latency
```

Atomic grouping is not a reason to create oversized transactions.

Apply Chapter 21 count/request/reply and in-flight budgets plus atomic-group invariants. A large transaction can increase memory, replication/persistence work and output buffering; splitting a required atomic unit changes semantics, so redesign the invariant or data model rather than splitting silently. Measure per-shard and client resources.

------------------------------------------------------------------------

# Part 27 --- Cluster / Sharded Redis

## 32. Key Placement

Inspect Redis Software database proxy vs OSS Cluster API, supported command/transaction/client/version. In upstream Redis Cluster, watched/transaction/script keys must map to compatible same slot for a multi-key atomic operation; independent operations on other shards do not share a transaction. redis-py ClusterPipeline transaction support is version-dependent and same-slot restricted where available. Redis Software has product-specific multi-key semantics. Cluster redirects, failover and resharding can invalidate connection/watch state; do not retry a possibly dispatched transaction on a new primary blindly. The optional lab uses single-key groups on a regular approved primary-routed endpoint.

------------------------------------------------------------------------

# Part 28 --- Hash Tags

## 33. Example

``` text
account:{1001}:balance
account:{1001}:version
```

The `{1001}` hash tag can place related keys into the same Redis Cluster
slot.

Use hash tags intentionally.

Upstream Redis Cluster maps the hash tag to one of 16,384 slots; the example keys share a tag. Hash tags are placement, not tenant isolation or a general multi-system transaction configuration. Scope keys by environment/authorization/tenant and only group genuinely coupled state. Validate supported Redis Software topology/hash rules.

------------------------------------------------------------------------

# Part 29 --- Hot Slot Risk

## 34. Do Not Over-Co-Locate

If every unrelated key uses:

``` text
{global}
```

you can create a single-slot hotspot.

Atomicity requirements and workload distribution must be balanced.

A single tag can concentrate key CPU/memory/network and contention even across different objects. Do not change placement of live keys without authorized migration, version fencing, rollback and per-shard capacity test.

------------------------------------------------------------------------

# Part 30 --- WATCH Scope

## 35. Watch Only Necessary Keys

Watch every key whose observed state affects the predicate, plus the authoritative revision/epoch guard where required—not arbitrary unrelated keys, but never omit a necessary dependency to reduce conflicts. A read that includes unguarded input can still produce an invalid decision. Read all watched state through the pinned connection; an external database/replica or L1 read is not protected by Redis WATCH. Use bounded pure computation and clear watches on abandon.

------------------------------------------------------------------------

# Part 31 --- Version Field Pattern

## 36. Entity Version

If all relevant Redis writers atomically update a correctly scoped non-reused revision together with the state, watch that revision rather than many fields. If a writer bypasses it, it cannot protect the predicate. Keep source-assigned revision/epoch distinct from a local sequence; do not reset on missing key, delete/recreate, expiry or restore. Preserve Chapter 20 retained floor/tombstone and fail-closed recovery. Compare unsigned 64-bit version tokens exactly (fixed-width decimal strings; Lua doubles lose integer precision above 2^53). A version alone cannot resolve an ambiguous external action without evidence tying an operation ID to that effect.

------------------------------------------------------------------------

# Part 32 --- Idempotency

## 37. Retry Safety

Confirmed WATCH abort means queued Redis commands did not run; the application may recalculate pure logic. An external side effect performed before EXEC may already have succeeded even if EXEC aborts. Never put a payment, HTTP write, source commit or other non-idempotent effect inside a generic retry callback. Use durable business operation ID, idempotent downstream handling, recorded outcomes and reconciliation; a Redis cache token subject to loss/expiry is not automatically a durable exactly-once guarantee. A confirmed successful response after a deadline must not be replayed.

------------------------------------------------------------------------

# Part 33 --- Cross-System Atomicity

## 38. Important Boundary

A Redis transaction cannot make:

``` text
Redis update
+
PostgreSQL update
+
HTTP call
```

one atomic transaction.

Cross-system consistency requires a distributed/application architecture
such as:

``` text
outbox
saga
idempotency
reconciliation
```

depending on requirements.

Source mutation and event intent may be committed together in the authoritative source (transactional outbox), but publication, downstream apply and acknowledgement still require idempotency/replay/reconciliation; see Chapter 20. Sagas have explicit compensating actions, not invisible rollback. Security/clinical/financial correctness may require authoritative source reads and independently reviewed failure policies; Redis coordination is not source ACID.

------------------------------------------------------------------------

# Part 34 --- Timeouts

## 39. Ambiguous Client Outcome

Distinguish never dispatched (verified no EXEC), explicit null EXEC/confirmed queue abort, complete positional results, and unknown possible dispatch or incomplete/corrupted replies. For unknown, stop automatic replay and retain sanitized operation ID/context; use authoritative operation ledger, immutable revision/epoch and business reconciliation, not just current value (another writer can overwrite it). Connection lost before EXEC is no queued effects only if proven never sent; the client may have sent all bytes even without a response. Client timeouts/WatchError do not prove no execution. WATCH connection loss, Redis failover/restore and replica lag require separate fencing/recovery. WAIT/persistence may improve resilience but cannot establish exactly-once, cross-system consistency or absolute no-loss.

------------------------------------------------------------------------

# Part 35 --- Observability

## 40. Application Metrics

Track logical updates vs attempts, proven null EXEC conflicts, confirmed queue abort, runtime result error counts, conditional mismatches/no-update, not-dispatched failures, UNKNOWN outcomes, reconciliation backlog/outcome, retries, exhaustion/deadline, WATCH window, pool wait and end-to-end latency. Record safe operation/scoped category, not raw key, value, credential or raw exception text. Distinguish attempts from verified successful logical operations; a WatchError count is not a proven conflict count.

------------------------------------------------------------------------

## 41. Contention Metrics

Use confirmed conflicts / eligible dispatched attempts with known conflict/non-conflict result (state denominator and unknown count separately). Track attempts per logical operation, retries per confirmed success, sample counts and retry/latency distribution, exhaustion and deadline misses per logical operation. Unknowns must not be counted as rollback or success. Use aligned windows and counter identity/reset checks; don't average percentile values across workloads.

------------------------------------------------------------------------

## 42. Redis Metrics

Correlate transaction workloads with:

``` text
CPU
latency
operations/sec
network
memory
hot keys
shard/slot distribution
```

Correlate per-shard writer skew, command mix, connection/pool pinning, output/query buffer pressure, replicas/replication lag and persistence, Redis latency/error and client-side compute/network/pool wait. Server latency/command execution does not include WATCH read-to-EXEC application time. Redis Software instrumentation depends on deployment/version; use approved low-cardinality metrics and scoped sanitized evidence.

------------------------------------------------------------------------

# Part 36 --- Hands-On Lab

## 43. Objectives

Required: deterministic string-only offline model for lost update vs atomic increment, MULTI queue, DISCARD, queue abort, runtime error without rollback, WATCH conflicts including ABA/expiry/eviction, finite retry and unknown stop. Optional live: two tiny unique TTL-bound synthetic keys (revision marker and counter), guarded INCR, one-attempt WATCH CAS match/mismatch, known positional runtime error and Lua CAS, exact cleanup. No real concurrency stress, raw connection interruption, source change, cross-slot, failover/restore, pressure or external effects in this exercise; actual acceptance is separately approved staging.

------------------------------------------------------------------------

## 44. Prerequisites

Python 3.10+ for offline model/tests. Optional live: explicitly approved exclusive disposable Redis Software DB, normal redis-py primary-routed verified TLS endpoint, Chapter 11's unchanged interactive `ttl_connection.py` connector (CA and hostname verification; no automatic retry), engine 7.0+ with confirmed deployed support and scoped least privilege (PING, SET NX EX/XX KEEPTTL, GET/PTTL/PEXPIRETIME, WATCH/UNWATCH/MULTI/EXEC, LLEN, EVAL including INCR and necessary script commands, UNLINK/EXISTS). Confirm exact SDK/version and effective connection/transaction replays disabled; no authentication guesses, plaintext, shared namespace, persistent keys or automatic retries. The tiny TTLs are synthetic cleanup protection, not production guard retention/freshness policy. Stop on any unconfirmed response; no real concurrency, source or topology load.

------------------------------------------------------------------------

# Part 37 --- MULTI/EXEC Lab

## 45. CLI

Use the model's Session.multi/queue/exec to observe accepted command queuing and ordered results; optional live runner uses one owned marker with SET XX KEEPTTL, LLEN and SET XX KEEPTTL inside a transaction. It checks the reply vector and final absolute expiry; no static live key or separate multi-key command group is needed. Raw MULTI/EXEC is connection-scoped; CLI command examples earlier are symbolic, not separate production actions.

------------------------------------------------------------------------

# Part 38 --- DISCARD Lab

## 46. Queue Then Cancel

The offline model queues a new synthetic key, calls discard(), and verifies no key was created and watch state cleared. This models server DISCARD semantics (including unwatch); actual DISCARD and connection state reset must be verified against deployed server/client in approved staging. The optional runner does not execute a real DISCARD (redis-py local buffer reset alone is not server DISCARD).

------------------------------------------------------------------------

# Part 39 --- Runtime Error Lab

## 47. Wrong Type

The offline model sends two valid SET_KEEP commands around LLEN against an existing string, producing OK, SERVER_ERROR, OK with final value 5. Optional live uses one confirmed TTL-bound marker and expects [True, ResponseError, True], verifies final revision and unchanged absolute TTL; runtime error is intentional and read-only. Unexpected vector or missing key is failed/incomplete; no retry. Actual `EXECABORT` behavior is modeled separately, not claimed from this optional run.

------------------------------------------------------------------------

# Part 40 --- Lost Update Lab

## 48. Unsafe Python

Save as `chapter22_transactions_lab.py`. This is a single-process deterministic **state-machine abstraction** (string-only, monotonic simulated milliseconds, explicit expiry and eviction, simple command/arity validation, revisions never reused inside the store), not a Redis emulator. It does not model protocol, queue-time/runtime behavior for arbitrary Redis commands, lazy expiry timing, resource errors, threads, connection state on the real server, cluster/failover, or source data. SET_KEEP models conditional SET XX KEEPTTL; INCR models strict integer encoding and 64-bit range. The watch generation advances even for same-byte writes, so ABA during a watch aborts. A model CONFIRMED_ABORT means explicit null EXEC with no queued commands executed. Retry controller only accepts independently verified known results; a real SDK exception is not such proof. Its clock and jitter are injectable, soft deadline is checked between attempts, and exceptions stop as UNKNOWN. Production must independently verify actual dispatch/result semantics and idempotency, cap pools/queues and source budget, and reconcile uncertain attempts.

```python
"""Deterministic teaching model; no Redis, threads, wall clock or sockets."""
from dataclasses import dataclass
from math import isfinite
from random import Random

MAX_INT = (1 << 63) - 1
MIN_INT = -(1 << 63)


@dataclass(frozen=True)
class Entry:
    value: bytes
    deadline: int | None


@dataclass(frozen=True)
class ExecResult:
    status: str
    replies: tuple = ()


class Store:
    """Synthetic string-only state, trusted virtual monotonic milliseconds."""
    def __init__(self):
        self.now = 0
        self.entries = {}
        self.generations = {}

    def changed(self, key):
        self.generations[key] = self.generations.get(key, 0) + 1

    def advance(self, now):
        if now < self.now:
            raise ValueError("time cannot run backwards")
        self.now = now
        for key, e in list(self.entries.items()):
            if e.deadline is not None and now >= e.deadline:
                del self.entries[key]
                self.changed(key)

    def get(self, key):
        e = self.entries.get(key)
        return None if e is None else e.value

    def set(self, key, value, *, deadline=None, xx_keep=False):
        if deadline is not None and deadline <= self.now:
            raise ValueError("elapsed deadline")
        prior = self.entries.get(key)
        if xx_keep:
            if prior is None:
                return None
            deadline = prior.deadline
        self.entries[key] = Entry(value, deadline)
        # Explicitly models writes, even if the same bytes are written.
        self.changed(key)
        return "OK"

    def evict(self, key):
        if key in self.entries:
            del self.entries[key]
            self.changed(key)

    def incr(self, key):
        prior = self.entries.get(key)
        value = b"0" if prior is None else prior.value
        try:
            n = int(value)
        except ValueError:
            return "SERVER_ERROR"
        if str(n).encode() != value or not MIN_INT <= n < MAX_INT:
            return "SERVER_ERROR"
        n += 1
        self.set(key, str(n).encode(), deadline=None if prior is None else prior.deadline)
        return n


class Session:
    """Model one logical connection; explicitly resets after EXEC/DISCARD."""
    def __init__(self, store):
        self.store = store
        self.reset()

    def reset(self):
        self.watched = {}
        self.queued = []
        self.active = False
        self.dirty = False

    def watch(self, *keys):
        if self.active or not keys:
            raise ValueError("WATCH must precede MULTI")
        for key in keys:
            self.watched.setdefault(key, self.store.generations.get(key, 0))

    def unwatch(self):
        if self.active:
            raise ValueError("model supports UNWATCH before MULTI only")
        self.watched.clear()

    def multi(self):
        if self.active:
            raise ValueError("nested MULTI")
        self.active = True

    def queue(self, *command):
        if not self.active:
            raise ValueError("no MULTI")
        arity = {"SET": 3, "SET_KEEP": 3, "INCR": 2, "GET": 2, "LLEN": 2}
        if (not command or not isinstance(command[0], str)
                or arity.get(command[0]) != len(command)):
            self.dirty = True
            return "QUEUE_ERROR"
        self.queued.append(command)
        return "QUEUED"

    def discard(self):
        if not self.active:
            raise ValueError("no MULTI")
        self.reset()
        return "DISCARDED"

    def exec(self):
        if not self.active:
            raise ValueError("no MULTI")
        watched, commands, dirty = self.watched, self.queued, self.dirty
        self.reset()
        if dirty:
            return ExecResult("QUEUE_ABORT")
        if any(self.store.generations.get(k, 0) != g for k,g in watched.items()):
            return ExecResult("CONFIRMED_ABORT")  # model's explicit null EXEC
        replies = []
        for op, key, *args in commands:
            if op == "SET":
                replies.append(self.store.set(key, args[0]))
            elif op == "SET_KEEP":
                replies.append(self.store.set(key, args[0], xx_keep=True))
            elif op == "INCR":
                replies.append(self.store.incr(key))
            elif op == "GET":
                replies.append(self.store.get(key))
            else:  # LLEN: only strings/missing keys are modeled
                replies.append(0 if self.store.get(key) is None else "SERVER_ERROR")
        return ExecResult("EXECUTED", tuple(replies))


@dataclass(frozen=True)
class RetryResult:
    status: str
    attempts: int


def retry_confirmed(attempt, *, max_attempts, budget_s, clock, sleep, rng):
    """Retry only positively known no-execution aborts; never unknowns."""
    if (type(max_attempts) is not int or not 1 <= max_attempts <= 10
            or not isfinite(budget_s) or budget_s <= 0):
        raise ValueError("invalid retry budget")
    deadline = clock() + budget_s
    for i in range(1, max_attempts+1):
        if clock() >= deadline:
            return RetryResult("DEADLINE", i-1)
        try:
            status = attempt()  # production adapter must prove its result
        except Exception:
            return RetryResult("UNKNOWN", i)
        if status != "CONFIRMED_ABORT":
            if status not in ("UPDATED", "MISMATCH", "MISSING", "UNKNOWN",
                              "QUEUE_ABORT", "RUNTIME_ERROR", "NOT_DISPATCHED", "NOT_UPDATED"):
                status = "UNKNOWN"
            return RetryResult(status, i)
        if i == max_attempts:
            return RetryResult("EXHAUSTED", i)
        remaining = deadline-clock()
        if remaining <= 0:
            return RetryResult("DEADLINE", i)
        delay = rng.uniform(0, min(0.1, 0.005 * 2 ** (i-1), remaining))
        sleep(delay)  # no lock or watched connection should be held here
    raise AssertionError("unreachable")


def demo():
    s = Store()
    s.set("counter", b"0", deadline=60000)
    a, b = int(s.get("counter")), int(s.get("counter"))
    s.set("counter", str(a+1).encode(), xx_keep=True)
    s.set("counter", str(b+1).encode(), xx_keep=True)
    print("lost update (two intended increments):", s.get("counter"))
    s.set("counter", b"0", xx_keep=True)
    print("atomic increments:", s.incr("counter"), s.incr("counter"))
    t = Session(s)
    t.watch("counter")
    old = s.get("counter")
    s.incr("counter")
    t.multi(); t.queue("SET_KEEP", "counter", old)
    print("changed after WATCH:", t.exec().status)
    t.multi(); t.queue("SET", "unused", b"x")
    print("discard:", t.discard(), s.get("unused"))
    t.multi(); t.queue("SET", "unused", b"x"); t.queue("BAD")
    print("queue error:", t.exec().status, s.get("unused"))
    t.multi()
    t.queue("SET_KEEP", "counter", b"4")
    t.queue("LLEN", "counter")
    t.queue("SET_KEEP", "counter", b"5")
    print("runtime replies:", t.exec().replies, "final:", s.get("counter"))
    t.watch("counter")
    s.advance(60000)
    t.multi(); t.queue("SET_KEEP", "counter", b"6")
    print("expiry after WATCH:", t.exec().status, s.get("counter"))
    # Virtual retry clock and explicitly classified results (not WatchError strings).
    time = [0.0]
    outcomes = iter(("CONFIRMED_ABORT", "CONFIRMED_ABORT", "UPDATED"))
    result = retry_confirmed(lambda: next(outcomes), max_attempts=3, budget_s=1,
                             clock=lambda: time[0],
                             sleep=lambda dt: time.__setitem__(0, time[0]+dt),
                             rng=Random(22))
    print("confirmed-conflict retry:", result)


if __name__ == "__main__":
    demo()
```

------------------------------------------------------------------------

## 49. Run

Run the required offline model:

```bash
python chapter22_transactions_lab.py
```

Verified Python 3.12 output:

```text
lost update (two intended increments): b'1'
atomic increments: 1 2
changed after WATCH: CONFIRMED_ABORT
discard: DISCARDED None
queue error: QUEUE_ABORT None
runtime replies: ('OK', 'SERVER_ERROR', 'OK') final: b'5'
expiry after WATCH: CONFIRMED_ABORT None
confirmed-conflict retry: RetryResult(status='UPDATED', attempts=3)
```

The lost-update interleaving is explicit, not a probabilistic real-thread workload. No Redis command or external I/O executes.

------------------------------------------------------------------------

# Part 41 --- WATCH CAS Lab

## 50. Function

Optional exclusive disposable live runner: save as `chapter22_live.py` beside the unchanged Chapter 11 `ttl_connection.py` and section 54's Lua file. The runner uses one random revision marker and one random counter, confirmed NX EX ownership, verified TTL, one-attempt WATCH CAS, and exact positional result checks. The counter invokes INCR only inside a small existence/positive-TTL-guarded Lua operation so an expired key cannot be re-created by the check-then-INCR race. Plain INCR is sufficient for an unconditional permanent counter; the guard here is a synthetic lifecycle constraint. It verifies each increment before dispatching the next. The WATCH path intentionally never treats an SDK WatchError as a confirmed null EXEC; pre-dispatch failures are non-dispatch, after possible execute transmission ambiguity is UNKNOWN. No replays, no production key/value handling. Scope/epoch, unique source version and real hard observation deadline must be enforced independently for application data (Chapter 19/20). The mutation preserves original physical TTL only, not proof of source currency. Confirmed owned keys only are cleaned after a failure; unknown create/cleanup isolate the DB. Keep TLS/ACL and retry checks from section 44.

```python
"""Optional approved exclusive disposable Redis Software database only."""
from pathlib import Path
from uuid import uuid4

MAX_REV = (1 << 64)-1
# Synthetic TTL-bound counter: do not let INCR recreate an expired key.
INCR_EXISTING = """
if redis.call("PTTL", KEYS[1]) <= 0 then return "NO_COUNTER" end
return redis.call("INCR", KEYS[1])
"""


def rev(n):
    if type(n) is not int or not 0 <= n <= MAX_REV:
        raise ValueError("revision out of range")
    return f"v{n:020d}".encode()


def valid_revision(v):
    return (type(v) is bytes and len(v) == 21 and v[:1] == b"v"
            and v[1:].isdigit() and v[1:] <= b"18446744073709551615")


def watch_cas_once(client, key, expected, replacement, response_error):
    """Return conservative outcomes; never infer confirmed abort from WatchError."""
    if (not valid_revision(expected) or not valid_revision(replacement)
            or replacement <= expected):
        raise ValueError("invalid synthetic increasing revision")
    dispatched = False
    try:
        with client.pipeline(transaction=True) as pipe:
            if pipe.watch(key) is not True:
                return "NOT_DISPATCHED"
            current = pipe.get(key)  # immediate on watched connection
            if current is None:
                return "MISSING"
            if not valid_revision(current):
                return "NOT_DISPATCHED"
            if current != expected:
                return "MISMATCH"
            ttl = pipe.pttl(key)
            if type(ttl) is not int or ttl <= 0:
                return "NOT_DISPATCHED"
            pipe.multi()
            pipe.set(key, replacement, xx=True, keepttl=True)
            dispatched = True  # execute() may send MULTI, commands, EXEC
            replies = pipe.execute(raise_on_error=False)
            if type(replies) is not list or len(replies) != 1:
                return "UNKNOWN"
            reply = replies[0]
            if reply is True:
                return "UPDATED"
            if reply is None or reply is False:
                return "NOT_UPDATED"  # known conditional SET rejection, not EXEC abort
            if isinstance(reply, response_error):
                return "RUNTIME_ERROR"
            return "UNKNOWN"
    except Exception:
        # Includes redis-py WatchError: it can indicate a null EXEC OR
        # connection failure while watching, possibly after transmission.
        return "UNKNOWN" if dispatched else "NOT_DISPATCHED"


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(client, script, response_error):
    prefix = f"tutorial:chapter22:{uuid4().hex}:".encode()
    owned = []
    pending = None

    def create(suffix, value):
        nonlocal pending
        key = prefix + suffix
        pending = key
        result = client.set(key, value, nx=True, ex=120)
        if result is None or result is False:
            pending = None
            raise RuntimeError("NX rejected; do not delete collision")
        require(result is True, "unknown create")
        owned.append(key)
        pending = None
        return key

    def deadline(key):
        n = client.execute_command("PEXPIRETIME", key)
        require(type(n) is int and n > 0, "invalid absolute expiry")
        return n

    try:
        marker = create(b"marker", rev(1))
        counter = create(b"counter", b"0")
        initial, counter_expiry = deadline(marker), deadline(counter)
        one = client.eval(INCR_EXISTING, 1, counter)
        require(type(one) is int and one == 1, "first increment unconfirmed")
        two = client.eval(INCR_EXISTING, 1, counter)
        require(type(one) is int and type(two) is int and (one, two) == (1, 2),
                "INCR not confirmed")
        require(deadline(counter)==counter_expiry, "counter expiry changed")

        require(watch_cas_once(client, marker, rev(1), rev(2), response_error)
                == "UPDATED", "WATCH attempt incomplete; no retry")
        require(watch_cas_once(client, marker, rev(1), rev(3), response_error)
                == "MISMATCH", "expected mismatch")
        require(client.get(marker)==rev(2) and deadline(marker)==initial,
                "WATCH result/expiry")
        # Same owned string key; LLEN is a read-only wrong-type operation.
        with client.pipeline(transaction=True) as pipe:
            pipe.set(marker, rev(3), xx=True, keepttl=True)
            pipe.llen(marker)
            pipe.set(marker, rev(4), xx=True, keepttl=True)
            replies = pipe.execute(raise_on_error=False)
        require(type(replies) is list and len(replies)==3
                and replies[0] is True and isinstance(replies[1], response_error)
                and replies[2] is True, "runtime error vector not confirmed")
        require(client.get(marker)==rev(4) and deadline(marker)==initial,
                "runtime error final state/expiry")
        require(client.eval(script,1,marker,rev(4),rev(5))==b"UPDATED",
                "Lua CAS")
        require(client.eval(script,1,marker,rev(4),rev(6))==b"MISMATCH",
                "Lua CAS mismatch")
        require(client.get(marker)==rev(5) and deadline(marker)==initial,
                "Lua result/expiry")
    finally:
        failures = 0
        for key in owned:
            try:
                if client.unlink(key) not in (0,1) or client.exists(key)!=0:
                    failures += 1
            except Exception:
                failures += 1
        if pending is not None or failures:
            raise RuntimeError("ambiguous create/cleanup; isolate disposable DB")
    return "INCR, WATCH CAS, mixed EXEC, Lua CAS and expiry verified; cleanup verified"


if __name__ == "__main__":
    try:
        from redis.exceptions import ResponseError
        from ttl_connection import connect_approved
        script = Path(__file__).with_name("chapter22_cas.lua").read_text(encoding="utf-8")
        client = connect_approved("DISPOSABLE TRANSACTION LAB")
        try:
            print(run(client, script, ResponseError))
        finally:
            client.close()
    except Exception:
        raise SystemExit("Lab failed/incomplete; stop without replay; isolate DB "
                         "if ownership/cleanup is uncertain.") from None
```

------------------------------------------------------------------------

# Part 42 --- Test CAS

## 51. Initialize

The runner initializes marker v00000000000000000001 and changes it to v00000000000000000002 with WATCH CAS. Reusing the old expected v1 for a proposed v3 returns MISMATCH before write. Confirm both outcomes, actual bytes and unchanged PEXPIRETIME. NX rejection on creation does not grant ownership; missing/invalid expiry or ambiguous outcome stops. This case checks scoped synthetic equality, not actual source version/current data proof.

------------------------------------------------------------------------

# Part 43 --- Conflict Injection

## 52. Concurrent Writers

Offline: schedule A WATCH/read, B mutation (or same-value write, expiry or eviction), A EXEC; expect confirmed modeled abort. Tests include 2,000 seeded interleavings with deterministic expected state. The optional runner deliberately does not force contention and never tries to infer a raw null EXEC from SDK WatchError. Actual concurrent worker/connection tests, same-connection state cleanup, real expiry/eviction and result classification under loss are a separate approved staging gate. Measure proven aborts vs unknowns and verified successes, not exception count alone.

------------------------------------------------------------------------

# Part 44 --- Optimistic Increment Lab

## 53. WATCH-Based Increment

Compare two sequential INCR operations to the deterministic lost-update schedule; the offline model also tests integer range and TTL preservation. If a genuine read-dependent increment uses WATCH, recalculate from fresh state only after a verified no-execution abort, with original hard deadline and finite attempt/deadline/backoff. A counter's final value alone cannot prove an individual increment happened. In live sample the guarded script preserves the temporary counter lifecycle; no WATCH increment loop or high writer load is used.

------------------------------------------------------------------------

# Part 45 --- Lua CAS Lab

## 54. Script

Save as `chapter22_cas.lua`. This bounded single-key CAS accepts exactly 21-byte version markers (v + 20 decimal digits in unsigned 64-bit range), requires increasing token, verifies expected bytes, positive existing TTL and performs **one** mutation with SET XX KEEPTTL. String ordering is exact for the fixed-width tokens; no numeric conversion for versions. If key expired/missing/persistent, mismatched or malformed, reject without ordinary creation; command error/unknown result is a failed/incomplete operation. This is only a synthetic marker: real CAS requires trusted scope/epoch and source observation/deadline, and no reused revision after delete/recreate, rollback or failover. Script execution is isolated on the relevant server, not durable cross-system atomicity or automatic rollback. No external source or user payload is represented.

```lua
-- Synthetic version marker CAS; Redis engine >=7 for accompanying lab.
local function revision(s)
    return #s == 21 and string.match(s, "^v%d+$") ~= nil
        and string.sub(s, 2) <= "18446744073709551615"
end
if #KEYS ~= 1 or #ARGV ~= 2 or not revision(ARGV[1])
    or not revision(ARGV[2]) or ARGV[2] <= ARGV[1] then
    return "BAD_ARGS"
end
local current = redis.call("GET", KEYS[1])
if not current then return "MISSING" end
if not revision(current) then return "BAD_STATE" end
if current ~= ARGV[1] then return "MISMATCH" end
if redis.call("PTTL", KEYS[1]) <= 0 then return "BAD_EXPIRY" end
-- One mutation, preserve the existing physical expiry and do not recreate.
local result = redis.call("SET", KEYS[1], ARGV[2], "XX", "KEEPTTL")
if not result then return "MISSING" end
return "UPDATED"
```

Optional live execution only after section 44 prerequisites, and after saving all files:

```bash
python chapter22_live.py
```

Expected successful procedure output: INCR, WATCH CAS, mixed EXEC, Lua CAS and expiry verified; cleanup verified. Any unconfirmed response stops without replay. This is an acceptance procedure, not actual Redis test evidence.

------------------------------------------------------------------------

# Part 46 --- Compare WATCH and Lua

## 55. Review

| Approach | Best fit | Main constraint |
|---|---|---|
| Atomic native command | Exact supported single-operation semantics | Result, expiry, version, overflow and retry safety still matter. |
| WATCH/MULTI/EXEC | Read-dependent bounded client computation, rare conflicts | Pinned connection, watch scope, confirmed-abort classification vs unknown, finite retries. |
| Bounded Lua | Compact conditional server-side update | Validate before mutations, no rollback, blocking cost, supported placement/commands and unknown-response reconciliation. |
| Source-authoritative transaction | Cross-system business invariants or strict source state | Keep application/source protocol; Redis alone cannot provide it. |

No method alone proves durability across failover or exactly-once external effects. Select against correctness, contention, deployment support and measured resources.

------------------------------------------------------------------------

# Part 47 --- Failure Injection

## 56. Failure 1 --- Lost Update

Offline: two clients read zero before either writes, then both write one. Two intended increments result in one. Compare atomic model INCR returns 1 then 2. No real threads or high-volume test; actual deployed concurrency acceptance remains pending.

------------------------------------------------------------------------

## 57. Failure 2 --- WATCH Conflict

Offline: WATCH, mutate (including same-byte write, ABA, expiry after watch, eviction, creation of missing watched key), then EXEC. Model returns CONFIRMED_ABORT and no queued update. Unrelated mutation is permitted. Real watched connection behavior, expiration version semantics and isolation need separate deployed testing; generic redis-py WatchError is not proof of null EXEC.

------------------------------------------------------------------------

## 58. Failure 3 --- Retry Storm

Tabletop and model: repeated positively confirmed aborts use finite capped full jitter and a soft monotonic deadline; each attempt recalculates fresh state and releases connection before sleep. On unknown, stop immediately. A real contention/retry-storm load test needs approved staging limits; do not induce actual storm.

------------------------------------------------------------------------

## 59. Failure 4 --- Retry Exhaustion

Offline: limit three confirmed aborts, expect EXHAUSTED after exactly three attempts with no further sleep, and test deadline between attempts. On confirmed success after a soft deadline, preserve success outcome, do not replay. Business/application owners define safe user-visible exhaustion/unknown behavior and source admission.

------------------------------------------------------------------------

## 60. Failure 5 --- Runtime Command Error

Offline: model accepts SET_KEEP, LLEN wrong type, SET_KEEP; expect runtime error reply between successes and final state 5. Queue invalid command separately and expect QUEUE_ABORT without any queued effects. Optional live checks only the positional mixed runtime error case. Actual queue-time Redis behavior is a separate live gate.

------------------------------------------------------------------------

## 61. Failure 6 --- Oversized Transaction

Tabletop: estimate command count, bytes, total server execution cost and pool held duration. Reject oversized atomic units or redesign invariants; do not actually queue huge transactions. Separate approved staging benchmark with stop thresholds for request p99, CPU, memory, network/replication and source headroom.

------------------------------------------------------------------------

## 62. Failure 7 --- Hot-Key Contention

Offline/tabletop: reason about WATCH-key mutation between read and EXEC and reduced watch duration; compare affected versus unrelated identity model. Partition only independent invariants. Real hot-key writers/latency/throughput under contention require separate approved staging.

------------------------------------------------------------------------

## 63. Failure 8 --- Connection Loss Around EXEC

Mock: simulate a WatchError before dispatch (no update), null-conflict-shaped WatchError after dispatch (unknown to adapter), and connection-failure WatchError after applying the write (also UNKNOWN). Verify exactly one execution/no replay. This representation demonstrates why exception name or text cannot determine whether an operation ran. Real socket interruption, retry behavior and failover remain acceptance gates; reconcile with durable operation evidence, not just current value.

------------------------------------------------------------------------

## 64. Failure 9 --- Cross-Slot Assumption

Tabletop: identify related same-slot keys and independent cross-slot state, inspect actual Redis Software routing/client version, reject unsupported atomic group. Do not issue cross-slot, reshard or topology-change tests against live systems in this tutorial. Real supported cluster routing, failures and atomic boundary acceptances are deferred.

------------------------------------------------------------------------

## 65. Failure 10 --- External Side Effect Retry

Tabletop (no external side effects): assume an external mutation succeeds, then Redis returns a confirmed abort or unknown. Redis retry cannot undo it. Use independently durable idempotency ID, source status/ledger and reconciliation; do not repeat a non-idempotent external action on a generic retry. Actual source/outbox/provider behavior is separately verified.

------------------------------------------------------------------------

# Part 48 --- Troubleshooting

## 66. High WATCH Conflict Rate

Check:

``` text
hot key
writer concurrency
transaction duration
watched-key count
application delay between WATCH and EXEC
```

Distinguish positively confirmed null EXEC from WatchError caused by connection loss; correlate watched duration, actual relevant-key changes (including expiration/eviction), version/epoch incidents, pool acquisition and per-shard skew. A high WatchError count alone does not measure conflict.

------------------------------------------------------------------------

## 67. Retry Latency High

Check:

``` text
conflict rate
max attempts
backoff
jitter
hot-key concentration
```

Do not simply increase retries indefinitely.

Check attempts per logical operation, capped jitter, elapsed admission/socket deadline, SDK/cluster automatic retry, unknown and terminal exhaustion counts, queue/backpressure and source budgets. Unknown writes must not be replayed simply to improve success latency.

------------------------------------------------------------------------

## 68. Unexpected Partial State

Check whether a runtime command error occurred during `EXEC`.

Redis does not provide general rollback of previously successful
commands in that transaction.

Identify confirmed queue abort vs complete positional success/error vector vs unknown; effects can be partial after runtime errors. Check all invariant-related state and durable operation evidence; do not blindly execute compensating commands or overwrite newer versions. Reconcile under authoritative scope/version and stop unsafe serving.

------------------------------------------------------------------------

## 69. Transaction Never Succeeds

Check:

``` text
another process constantly modifies watched key
too many watched keys
long application work between read and EXEC
```

Reduce the conflict window.

Check explicit predicate mismatches, guard loss/epoch, wrong type/expiry, connection pinning/reset, actual SDK WatchError/network causes and supported topology. Never remove a necessary watched dependency just to reduce abort rate.

------------------------------------------------------------------------

## 70. Duplicate External Actions

Check whether application retry logic repeats non-Redis side effects
after a transaction conflict or ambiguous connection failure.

Add end-to-end idempotency.

Investigate operation ID, durable source/outbox/provider receipt and retry callback ordering; unknown external effects require their own recovery. Stop duplicate-producing path, reconcile source status and escalate according to domain ownership; do not roll back by guesswork.

------------------------------------------------------------------------

## 71. Cluster Transaction Error

Check:

``` text
key slots
hash tags
client cluster support
topology
multi-key assumptions
```

Verify product/engine/SDK support, primary routing, same-slot keys, redirect/automatic retry, connection/watch state and actual topology. No broad key moves or global tag as a shortcut. Unknown prior dispatch must be reconciled before any replay.

------------------------------------------------------------------------

## 72. Redis Latency Increased

Check:

``` text
transaction size
command cost
large payloads
hot slots
ops/sec
```

Transactions should remain small and bounded.

Measure WATCH-to-EXEC duration and pool pinning, queue/request p99 and logical success vs attempts, per-shard CPU/network, output/memory and replication/persistence. Bound commands/bytes and admission before increasing resources.

------------------------------------------------------------------------

# Part 49 --- Production Runbooks

## 73. Runbook --- High Transaction Conflict

``` text
1. Measure conflict rate.
2. Identify affected key/pattern.
3. Measure writer concurrency.
4. Check hot-key concentration.
5. Measure WATCH-to-EXEC duration.
6. Reduce watched-key scope.
7. Add bounded backoff/jitter.
8. Prefer atomic built-in command if possible.
9. Evaluate Lua/server-side CAS if simpler.
10. Revalidate latency and success rate.
```

Owner: application on-call and DBRE/SRE. Separate confirmed conflict from unknown/transport before changing retries. Stop or canary rollback if end-to-end latency, retry/unknown rate, correctness, source/shard or pool budgets breach agreed thresholds. Never omit required watched keys, remove version gates or introduce unsafe replay. Recovery requires confirmed useful successes, bounded retries/queue and no invariant violations over agreed interval.

------------------------------------------------------------------------

## 74. Runbook --- Transaction Error

``` text
1. Capture EXEC results.
2. Identify queue-time vs. runtime error.
3. Determine which commands executed.
4. Verify final Redis state.
5. Stop unsafe blanket retries.
6. Correct command/type issue.
7. Reconcile state if needed.
8. Add validation/test coverage.
9. Re-run safely.
10. Confirm consistency.
```

Treat confirmed EXECABORT, null EXEC, full response vector and unknown separately. A positional runtime error may leave effects; suspend affected unsafe serving or writers, reconcile from scoped authoritative operation evidence, use approved conditional repair/canary. Avoid raw command arguments/payloads in incident logs, bulk key deletion or re-executing an entire mixed transaction. Validate invariants, expiry and owner-approved downstream status before resuming.

------------------------------------------------------------------------

## 75. Runbook --- Retry Storm

``` text
1. Measure retries/sec.
2. Measure conflicts/sec.
3. Identify hot key.
4. Apply retry limit.
5. Add exponential backoff.
6. Add jitter.
7. Reduce concurrency if needed.
8. Redesign atomic operation if possible.
9. Monitor Redis latency.
10. Confirm retry volume stabilizes.
```

Stop admission or reduce concurrency first; cap retry attempts/time/jitter only for positively confirmed safe aborts. Disable unsafe SDK/convenience retries on ambiguous writes; keep unknown outcomes separate for ledger reconciliation. If the primitive is unsuitable, use approved redesign. Recovery requires sustained acceptable logical success, p99, pool/shard/source headroom and no duplicate effects.

------------------------------------------------------------------------

## 76. Runbook --- Ambiguous EXEC Outcome

1. Stop automatic replay and preserve scoped sanitized correlation ID/expected revision/epoch and dispatch/result evidence.
2. Distinguish confirmed no-dispatch, explicit server null/EXECABORT, complete positional results, and unknown possible execution. WatchError alone is insufficient.
3. For unknown, use authoritative durable operation evidence and source/business outcome, not just current cached value or a replica. A later writer may obscure the effect.
4. Reconcile external effects using independent operation ID/idempotency; do not retry or compensate until safety proven. If guard may be lost/rolled back, fence generation and recover (Chapter 20).
5. Escalate unresolved outcome to application/data/source owner and DBRE/SRE; return approved unknown/error rather than inventing a result.
6. Resume via bounded canary after correctness, deployment timeout/retry policy and recovery tests meet acceptance; preserve source/headroom and do not reinstate unsafe replay.

------------------------------------------------------------------------

## 77. Runbook --- Cluster Atomicity Failure

``` text
1. Identify all transaction keys.
2. Determine slots.
3. Check hash tags.
4. Confirm atomicity requirement.
5. Co-locate only truly related keys.
6. Avoid creating hot slot.
7. Validate client behavior.
8. Test failover/topology changes.
9. Benchmark resulting workload.
10. Document atomic boundary.
```

Owner: DBRE/SRE with application/data owner. Stop affected writes if placement or atomicity assumptions fail; ledger-reconcile unknown prior dispatch. Plan scoped migration/fencing with verified product/topology support and rollback in staging, not arbitrary cross-slot batch or global tag. Confirm per-shard headroom and exact invariant behavior before resuming.

------------------------------------------------------------------------

# Part 50 --- Transaction Design Template

## 78. Fields

``` text
Service:
Use case:
Keys:
Data types:
Atomicity requirement:
Can one built-in command solve it?:
Why MULTI/EXEC?:
Why WATCH?:
Why Lua?:
Expected contention:
Max writers:
WATCH-to-EXEC target:
Max retries:
Backoff:
Jitter:
Idempotent?:
External side effects?:
Cluster slots:
Hash tags:
Timeout behavior:
Ambiguous-outcome recovery:
Owner:
```

Also document exact result semantics (null EXEC vs array/errors/conditional nil vs unknown), effective SDK retry/transport/redirect settings, connection ownership/reset and attempt vs logical ID, monotonic soft deadline and socket/pool caps, WATCH dependencies and scope, version/incarnation/epoch and original observation/expiry rules, invariant/partial-state repair, durable idempotency evidence, admission/command-count/byte/cost limits, queue/worker budget, data owner, recovery/failover assumptions, stop thresholds and acceptance evidence.

------------------------------------------------------------------------

# Part 51 --- Concurrency Test Record

## 79. Template

``` text
Environment:
Redis version:
Client/version:
Topology:
Key pattern:
Writers:
Operations/writer:

Writers | Success | Conflicts | Retries | Exhausted | P95 latency
--------|---------|-----------|---------|-----------|------------
1       | ...     | ...       | ...     | ...       | ...
5       | ...     | ...       | ...     | ...       | ...
10      | ...     | ...       | ...     | ...       | ...
50      | ...     | ...       | ...     | ...       | ...
```

Also record Redis CPU, latency, and shard/slot distribution.

For each authorized staging run record verified logical success/invariant violations vs attempted operations, explicit null abort vs WatchError/transport unknown, queue and per-command errors, mismatch/exhaustion/retry counts, p50/p95/p99 with sample sizes and end-to-end/pool/WATCH-window scopes, workload key/slot skew, source/client/Redis resource bounds and actual current SDK/topology. Include concurrent delete/expire/evict, ABA, failover/restore and ambiguous outcome tests with operation-ID evidence. No production writer counts are prescribed; scale only within approved stop thresholds.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 80. Transaction Engineering

-   [ ] Atomicity requirement documented.
-   [ ] Built-in atomic commands considered first.
-   [ ] `MULTI/EXEC` semantics understood.
-   [ ] `DISCARD` tested.
-   [ ] Runtime error behavior tested.
-   [ ] No rollback assumption exists.
-   [ ] `WATCH` conflict behavior tested.
-   [ ] Compare-and-set tested.
-   [ ] Retry limit defined.
-   [ ] Backoff defined.
-   [ ] Jitter defined.
-   [ ] Retry exhaustion behavior documented.
-   [ ] Hot-key contention tested.
-   [ ] Transaction size bounded.
-   [ ] Large payload risk reviewed.
-   [ ] Pipeline vs. transaction behavior documented.
-   [ ] Client-library defaults verified.
-   [ ] Lua alternative reviewed where appropriate.
-   [ ] Cluster slot constraints tested.
-   [ ] Hash tags reviewed.
-   [ ] External side-effect idempotency documented.
-   [ ] Ambiguous connection outcome tested.
-   [ ] Production runbooks validated.

-   [ ] Verified raw/adapter null EXEC distinction from SDK WatchError, queue-time abort and runtime vector; no automatic ambiguous replay.
-   [ ] Exact client/engine/topology/TLS/ACL and connection pinning/reset, expiry (including version behavior), eviction, missing-key/non-recreation, ABA and source revision/epoch boundaries tested.
-   [ ] Runtime partial-state remediation, rollback/failover and operation-ID/authoritative ledger reconciliation proven.
-   [ ] Representative bounded concurrency, resource, same-slot topology and real transport interruption tested; unknown outcomes never marked as successful/aborted by assumption.
-   [ ] Owners approve fallback, stop/rollback and evidence for actual staging/production acceptance.

These are deployment gates; documentation and model tests do not complete them.

------------------------------------------------------------------------

# Knowledge Validation

## 81. Questions

You should be able to answer:

1.  Are individual Redis commands atomic?
2.  Why is application read-modify-write unsafe?
3.  What does `MULTI` do?
4.  What does `EXEC` do?
5.  What does `DISCARD` do?
6.  Are Redis transactions identical to relational database
    transactions?
7.  Does Redis automatically roll back successful commands after a
    runtime error?
8.  What is a queue-time error?
9.  What is a runtime transaction error?
10. What is optimistic concurrency?
11. What does `WATCH` do?
12. What is compare-and-set?
13. What causes a WATCH conflict, and why is WatchError not always a confirmed abort?
14. Why is a conflict not necessarily an infrastructure failure?
15. Why must retries be bounded and limited to independently confirmed safe outcomes?
16. Why use retry jitter?
17. Why can WATCH perform poorly on a hot key?
18. Why prefer `INCR` over WATCH-based counter logic?
19. How do pipelines differ from transactions?
20. What redis-py pipeline default should be understood?
21. When can Lua be simpler than WATCH?
22. Why should transactions remain small?
23. Why do cluster slots matter?
24. What do hash tags do?
25. How can overusing one hash tag create a hotspot?
26. Why watch only necessary keys?
27. Why does retry require idempotency?
28. Can a Redis transaction make a database and HTTP call atomic?
29. What is an ambiguous EXEC outcome?
30. What must pass before transaction logic is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 82. Lab Completion

-   [ ] Run the deterministic offline model and reproduce section 49 outputs.
-   [ ] Save `test_chapter22.py` alongside the two Python examples and Lua CAS file; run with assertions enabled (not Python -O). No redis-py installation is required for these mocks.
-   [ ] Explain lost update, native increment range/TTL, queue/discard vs runtime error, WATCH same-value/ABA/expiry/eviction and connection state, confirmed abort vs unknown, bounded retry and exhaustion.
-   [ ] Complete ten offline/tabletop failure cases and transaction design/concurrency/runbook walkthrough.
-   [ ] If approved, separately execute bounded live smoke (two synthetic keys) with verified TLS; record actual output and verify ownership/cleanup.
-   [ ] Execute actual deployed concurrency, DISCARD/queue error and conflict/transport distinction, cluster/failover, resource and source/external-ledger recovery acceptance in controlled staging.

```python
from chapter22_transactions_lab import *
from chapter22_live import run, watch_cas_once, rev, valid_revision, INCR_EXISTING
from pathlib import Path
from random import Random

checks = 0
def check(c):
    global checks
    assert c
    checks += 1

s = Store()
s.set("k", b"0", deadline=100)
s.set("unrelated", b"x")
t = Session(s)
t.watch("k")
s.set("k", b"1", xx_keep=True)
s.set("k", b"0", xx_keep=True)  # ABA: original bytes restored
t.multi(); t.queue("SET_KEEP", "k", b"9")
check(t.exec().status == "CONFIRMED_ABORT")
check(s.get("k")==b"0")
check(not t.watched and not t.active)
t.watch("k"); s.set("unrelated", b"y")
t.multi(); t.queue("SET_KEEP","k",b"1")
check(t.exec()==ExecResult("EXECUTED",("OK",)))
check(s.entries["k"].deadline==100)
t.watch("k"); t.multi(); t.queue("SET","new",b"x")
check(t.discard()=="DISCARDED" and s.get("new") is None and not t.watched)
t.multi(); t.queue("SET","new",b"x"); t.queue("BAD")
check(t.exec().status=="QUEUE_ABORT" and s.get("new") is None)
t.multi(); t.queue("SET_KEEP","k",b"2"); t.queue("LLEN","k"); t.queue("SET_KEEP","k",b"3")
check(t.exec().replies==("OK","SERVER_ERROR","OK"))
check(s.get("k")==b"3" and s.entries["k"].deadline==100)
t.watch("k"); s.advance(100); t.multi(); t.queue("SET_KEEP","k",b"4")
check(t.exec().status=="CONFIRMED_ABORT" and s.get("k") is None)
t.watch("missing"); s.set("missing",b"x"); t.multi(); t.queue("GET","missing")
check(t.exec().status=="CONFIRMED_ABORT")
t.watch("missing"); s.evict("missing"); t.multi(); t.queue("SET","missing",b"y")
check(t.exec().status=="CONFIRMED_ABORT" and s.get("missing") is None)
s.set("n",str(MAX_INT).encode())
check(s.incr("n")=="SERVER_ERROR" and s.get("n")==str(MAX_INT).encode())
s.set("n",str(MIN_INT).encode(),deadline=200)
check(s.incr("n")==MIN_INT+1 and s.entries["n"].deadline==200)
s.set("n",b"01")
check(s.incr("n")=="SERVER_ERROR")
s.set("ttl",b"x",deadline=200); s.set("ttl",b"y"); check(s.entries["ttl"].deadline is None)
check(valid_revision(rev((1<<64)-1)) and not valid_revision(b"v18446744073709551616"))

rng=Random(22)
for _ in range(2000):
    s=Store(); s.set("k",b"0",deadline=100)
    t=Session(s); t.watch("k")
    op=rng.randrange(5)
    if op==0: s.set("k",b"0",xx_keep=True)  # same-value mutation
    if op==1: s.evict("k")
    if op==2: s.advance(100)
    if op==3: s.set("unrelated",b"x")
    t.multi(); t.queue("SET_KEEP","k",b"1")
    r=t.exec()
    check(r.status==("CONFIRMED_ABORT" if op<3 else "EXECUTED"))
    check(s.get("k")==(b"1" if op>=3 else b"0" if op==0 else None))
    check(not t.watched and not t.active)
    check(not t.queued and not t.dirty)

def retry_case(sequence, *, limit=3, budget=1, delay_per_attempt=0):
    time=[0.0]; calls=[]; delays=[]
    def attempt():
        calls.append(1)
        time[0]+=delay_per_attempt
        x=sequence[len(calls)-1]
        if isinstance(x,Exception): raise x
        return x
    def sleeper(dt):
        delays.append(dt); time[0]+=dt
    result=retry_confirmed(attempt,max_attempts=limit,budget_s=budget,
                           clock=lambda:time[0],sleep=sleeper,rng=Random(22))
    check(result.attempts==len(calls))
    check(len(calls)<=limit)
    check(all(0<=d<=.1 for d in delays))
    return result
check(retry_case(["CONFIRMED_ABORT","UPDATED"])==RetryResult("UPDATED",2))
check(retry_case(["CONFIRMED_ABORT"]*3)==RetryResult("EXHAUSTED",3))
check(retry_case(["CONFIRMED_ABORT","UNKNOWN"])==RetryResult("UNKNOWN",2))
check(retry_case([TimeoutError()])==RetryResult("UNKNOWN",1))
check(retry_case(["MISMATCH"])==RetryResult("MISMATCH",1))
check(retry_case(["NOT_UPDATED"])==RetryResult("NOT_UPDATED",1))
check(retry_case(["CONFIRMED_ABORT"],budget=.001,delay_per_attempt=.002)
      ==RetryResult("DEADLINE",1))
check(retry_case(["UPDATED"],budget=.001,delay_per_attempt=.002)
      ==RetryResult("UPDATED",1))  # do not erase confirmed success after deadline

class ResponseError(Exception): pass
class WatchError(Exception): pass

class FakePipe:
    def __init__(self, client):
        self.client=client; self.q=[]; self.active=False
    def __enter__(self): return self
    def __exit__(self,*exc): self.client.resets+=1
    def watch(self,key):
        if self.client.mode=="pre-watch-error": raise WatchError()
        return True
    def get(self,key): return self.client.get(key)
    def pttl(self,key): return -1 if self.client.mode=="persistent" else 1000
    def multi(self): self.active=True
    def set(self,key,value,xx,keepttl):
        assert xx and keepttl
        self.q.append(("SET",key,value)); return self
    def llen(self,key):
        self.q.append(("LLEN",key,b"")); return self
    def execute(self,raise_on_error):
        assert raise_on_error is False
        self.client.execs+=1
        replies=[]
        if self.client.mode=="conflict": raise WatchError("null EXEC")
        for op,key,val in self.q:
            if op=="SET":
                self.client.values[key]=val
                replies.append(True)
                if self.client.mode=="post-watch-error":
                    raise WatchError("connection failure")
            else:
                replies.append(ResponseError("WRONGTYPE"))
        if self.client.mode=="short-vector": return replies[:-1]
        return replies

class Fake:
    def __init__(self, mode="ok"):
        self.values={}; self.mode=mode; self.execs=self.resets=0; self.deleted=[]
        self.collision=None
    def pipeline(self,transaction):
        assert transaction is True
        return FakePipe(self)
    def set(self,key,value,nx,ex):
        assert nx and ex==120
        if self.mode=="collision":
            self.collision=key; self.values[key]=b"other"; return None
        self.values[key]=value
        if self.mode=="create-timeout": raise TimeoutError()
        return True
    def execute_command(self,cmd,key):
        assert cmd=="PEXPIRETIME"; return 1700000120000
    def incr(self,key):
        n=int(self.values[key])+1; self.values[key]=str(n).encode(); return n
    def get(self,key): return self.values.get(key)
    def eval(self,script,n,key,*args):
        assert n==1
        if script == INCR_EXISTING:
            assert not args
            return self.incr(key) if key in self.values else b"NO_COUNTER"
        expected,replacement=args
        if self.values.get(key)!=expected: return b"MISMATCH"
        self.values[key]=replacement; return b"UPDATED"
    def unlink(self,key):
        if self.mode=="cleanup-timeout": raise TimeoutError()
        self.deleted.append(key); return int(self.values.pop(key,None) is not None)
    def exists(self,key): return int(key in self.values)

script=Path("chapter22_cas.lua").read_text()
for mode,want,mutated,execs in [
    ("ok","UPDATED",True,1),("conflict","UNKNOWN",False,1),
    ("post-watch-error","UNKNOWN",True,1),("pre-watch-error","NOT_DISPATCHED",False,0),
    ("persistent","NOT_DISPATCHED",False,0),("short-vector","UNKNOWN",True,1)]:
    f=Fake(mode); f.values[b"k"]=rev(1)
    check(watch_cas_once(f,b"k",rev(1),rev(2),ResponseError)==want)
    check((f.values[b"k"]==rev(2))==mutated)
    check(f.execs==execs and f.resets==1)
f=Fake()
check("cleanup verified" in run(f,script,ResponseError))
check(not f.values and len(f.deleted)==2)
for mode,remaining,deletes in [
    ("collision",1,0),("create-timeout",1,0),("conflict",0,2),
    ("post-watch-error",0,2),("cleanup-timeout",2,0)]:
    f=Fake(mode)
    try: run(f,script,ResponseError)
    except RuntimeError: check(True)
    else: raise AssertionError(mode)
    check(len(f.values)==remaining and len(f.deleted)==deletes)
    if f.collision: check(f.collision not in f.deleted)
print(f"{checks} deterministic model/mock-client assertions passed")
```

```bash
python test_chapter22.py
```

Review evidence (2026-12-22): three exact Python blocks compiled/executed with Python 3.12 (live runner mock only); 8,080 deterministic model/mocked-client assertions passed including 2,000 seeded interleavings. Separate Lua 5.4 mock Redis API CAS verification passed 2,436 assertions, including 400 seeded pairs with adjacent full-range 64-bit revisions, bad/missing/expiry/non-increasing/conditional rejection outcomes. Mock runtime is not Redis's deployed Lua 5.1, command implementation, wire or topology. Model/null and mock WatchError paths (including after a write) are not measurements of real server or SDK outcome classification. Actual Redis/redis-py/TLS/ACL, real DISCARD/EXECABORT/WATCH/expiry, concurrency, Lua runtime, source effects, cluster/failover, persistence, resource utilization and recovery remain unverified.

------------------------------------------------------------------------

# 83. Lab Cleanup

Offline model/tests create no Redis keys. Optional runner creates two uniquely named TTL-bound synthetic keys in an approved exclusive disposable DB; cleans only confirmed SET NX successes by exact UNLINK and verifies absence. Known NX collision is not owned; timeout/unknown create or cleanup isolates the DB for reviewed owner disposal; do not delete ambiguous/unowned keys, scan/delete prefixes, flush or dump credentials. Guarded live counter increment will not recreate a missing/expired key. Confirmed successful cleanup does not turn a failed transaction lab into a pass. Never use that cleanup pattern to delete production revision guards indiscriminately.

------------------------------------------------------------------------

# 84. Key Takeaways

1.  Individual Redis commands are atomic, so prefer a suitable built-in
    atomic command first.
2.  Client-side read-modify-write can lose updates.
3.  `MULTI` queues transaction commands and `EXEC` executes them under
    Redis transaction semantics.
4.  `DISCARD` cancels queued transaction commands.
5.  Redis transactions should not be treated as identical to relational
    database transactions.
6.  Runtime command errors do not imply automatic rollback of other
    successful transaction commands.
7.  `WATCH` provides optimistic concurrency control.
8.  A correctly scoped CAS with valid predicate, non-reused revision and guard protects the intended atomic boundary, not strict source currency.
9.  Confirmed WATCH conflicts are normal; SDK WatchError after possible dispatch can mean unknown outcome.
10. Retries must be bounded and safe for the proven outcome, not generic exceptions.
11. Backoff and jitter reduce retry synchronization.
12. High-contention hot keys may be poor candidates for optimistic retry
    loops.
13. Built-in atomic operations are often simpler than transactions.
14. Pipelining optimizes round trips; transactions solve atomic
    grouping/concurrency requirements.
15. Client-library defaults must be verified.
16. Lua/server-side logic can provide compact atomic compare-and-update
    behavior.
17. Transactions should remain small, bounded, and fast.
18. Sharded deployments require compatible key placement for multi-key
    atomic patterns.
19. Redis transactions do not provide atomicity across external systems.
20. Production readiness requires conflict testing, retry safety,
    idempotency, observability, topology validation, and runbooks.

------------------------------------------------------------------------

# 85. References

Official Redis and redis-py references reviewed 2026-12-22; verify the exact deployed Redis Software, topology, engine and SDK versions (the stable redis-py reference may describe newer releases than your installed version):

- [Transactions](https://redis.io/docs/latest/develop/using-commands/transactions/)
- [MULTI](https://redis.io/docs/latest/commands/multi/)
- [EXEC](https://redis.io/docs/latest/commands/exec/)
- [DISCARD](https://redis.io/docs/latest/commands/discard/)
- [WATCH](https://redis.io/docs/latest/commands/watch/)
- [UNWATCH](https://redis.io/docs/latest/commands/unwatch/)
- [INCR](https://redis.io/docs/latest/commands/incr/)
- [HINCRBY](https://redis.io/docs/latest/commands/hincrby/)
- [SET](https://redis.io/docs/latest/commands/set/)
- [GET](https://redis.io/docs/latest/commands/get/)
- [PTTL](https://redis.io/docs/latest/commands/pttl/)
- [PEXPIRETIME](https://redis.io/docs/latest/commands/pexpiretime/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [Pipelining](https://redis.io/docs/latest/develop/using-commands/pipelining/)
- [Lua scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [Lua API](https://redis.io/docs/latest/develop/programmability/lua-api/)
- [Multi-key operations](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Cluster specification](https://redis.io/docs/latest/operate/oss_and_stack/reference/cluster-spec/)
- [Replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- [WAIT](https://redis.io/docs/latest/commands/wait/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Redis Software observability](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [redis-py pipelines and transactions](https://redis.io/docs/latest/develop/clients/redis-py/transpipe/)
- [redis-py production usage](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [redis-py advanced features](https://redis.readthedocs.io/en/stable/advanced_features.html)
- [redis-py client/pipeline implementation](https://redis.readthedocs.io/en/stable/_modules/redis/client.html)
- [redis-py retry helpers](https://redis.readthedocs.io/en/stable/retry.html)
- [Distributed locks](https://redis.io/docs/latest/develop/clients/patterns/distributed-locks/)

The teaching model is intentionally not a complete Redis, distributed consistency or durability implementation. Exact deployment behavior and authoritative business recovery are distinct acceptance gates. Next: [Chapter 23](23-redis-lua-scripting-server-side-atomic-logic.md).

------------------------------------------------------------------------

# Next Chapter

**[Chapter 23 --- Redis Lua Scripting & Server-Side Atomic Logic](23-redis-lua-scripting-server-side-atomic-logic.md)**

Chapter 23 will cover:

-   Lua execution model
-   `EVAL`
-   `EVALSHA`
-   script caching
-   `KEYS` and `ARGV`
-   atomic server-side logic
-   compare-and-set
-   safe lock release
-   bounded scripts
-   blocking risk
-   script errors
-   determinism/version considerations
-   cluster key placement
-   observability
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
