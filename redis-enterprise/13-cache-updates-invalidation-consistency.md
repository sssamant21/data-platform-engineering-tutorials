# Chapter 13 — Cache Updates, Invalidation & Consistency

[← Previous · 12](12-cache-aside-pattern.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 14 →](14-write-through-write-behind-read-through-patterns.md)

Focus on cache update ordering and stale reads. Continue to [Chapter 20](20-redis-cache-invalidation-consistency-change-propagation.md) for duplicate events, replay and out-of-order delivery.

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 2 — Caching & Application Engineering\
**Level:** Intermediate → Production Cache Engineering\
**Prerequisites:** [Chapter 02 — secure connections](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 11 — TTL and freshness](11-ttl-expiration-cache-freshness-engineering.md), [Chapter 12 — cache-aside](12-cache-aside-pattern.md).\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Invalidation ordering, concurrent reads/writes,
stale-repopulation races, version fencing, event-driven invalidation,
failure injection, consistency analysis, and production runbooks

------------------------------------------------------------------------

# 1. Objective

Caching becomes difficult when authoritative data changes.

Reading from Redis is simple:

``` text
GET key
```

The harder question is:

> What should happen to the cached value when the source of truth
> changes?

Incorrect invalidation can produce:

``` text
stale data
lost freshness
race conditions
out-of-order cache writes
persistent old values
unnecessary source load
cross-instance inconsistency
```

This chapter builds on Chapter 12's cache-aside pattern and focuses
specifically on cache consistency.

By the end, you should be able to:

-   Compare cache deletion with cache updating.
-   Explain source-first write ordering.
-   Identify invalidation failure windows.
-   Explain stale-repopulation races.
-   Understand delayed second invalidation as a mitigation pattern.
-   Use source versions or timestamps to prevent older data from
    overwriting newer cached state.
-   Design event-driven invalidation.
-   Understand CDC-driven cache invalidation.
-   Handle duplicate and out-of-order events.
-   Design idempotent invalidation consumers.
-   Reason about consistency guarantees.
-   Monitor invalidation health.
-   Troubleshoot stale-cache incidents.
-   Build production invalidation runbooks.

------------------------------------------------------------------------

# 2. Source of Truth

The authoritative store (PostgreSQL, MongoDB, or another durable system) owns committed entity state, including tenant identity, version and deletion/recreation history. Redis holds a derived representation. A source commit and Redis mutation are separate operations; successful Redis access is not evidence of successful source commit, delivery or freshness. For strict-current reads (for example access/consent decisions), use authoritative reads or a proven stronger protocol; do not rely on cache TTL.

**Scope:** standard Redis Software database on a verified write endpoint; standalone or proprietary sharded proxy. The teaching fence uses one Redis string key, Redis engine 7.0+ (SET XX KEEPTTL; Lua effects replication), approved Python 3.10+ and redis-py 5.2+ APIs. Verify actual compatibility and TLS/ACL. Active-Active conflicts, replica reads, failover/restore and OSS Cluster API client routing require separate validated designs. The model is not integrated into Chapter 12’s cache-aside code and is not a fleet-wide or cross-system transaction. All command fragments outside the disposable lab are explanatory, not production instructions.

------------------------------------------------------------------------

# 3. The Core Problem

Assume Redis contains:

``` json
{
  "id": "1001",
  "status": "active"
}
```

The source is updated to:

``` json
{
  "id": "1001",
  "status": "inactive"
}
```

Redis still contains:

``` text
active
```

until one of these occurs:

``` text
explicit invalidation
cache update
TTL expiration
version change
event-driven refresh
```

The consistency design determines how long the mismatch can exist.

------------------------------------------------------------------------

# Part 1 --- Strategy: Delete the Cache

## 4. Source Update Then Delete

The standard baseline is source UPDATE and successful commit, then cache invalidation of all affected representations. DEL synchronously removes the key; UNLINK removes it from the keyspace and may reclaim memory asynchronously. Zero means it was absent at execution, not that a stale reader cannot refill it. Persist the invalidation intent in the same source transaction (outbox) or use committed-change CDC; confirm event processing before acknowledging it. In a version-fenced design, **advance the floor** instead of deleting the fence state. Source-first ordering reduces the uncommitted-cache failure but does not ensure fresh reads.

------------------------------------------------------------------------

## 5. Why Deletion Is Attractive

Deleting avoids maintaining two representations during the write.

You do not need to guarantee:

``` text
source update format
==
cache serialization format
```

during the write transaction.

The next read reconstructs cache state from the authoritative source.

------------------------------------------------------------------------

# Part 2 --- Strategy: Update the Cache

## 6. Dual Update

Alternative:

``` text
1. Update source.
2. Update Redis.
```

This can reduce the next-read miss.

But now the application must keep:

``` text
source
cache
```

synchronized across separate systems.

------------------------------------------------------------------------

## 7. Dual-Write Failure

If source commit succeeds but the cache update fails or its response is lost, the authoritative state is new while the cached state may be old, absent, or already updated. Do not report the source commit as failed solely because Redis failed. Reconcile uncertain outcomes via durable commit/event IDs, bounded dispatch/replay and observed source versions. A hard source-observation deadline limits the allowed service window but does not automatically repair a cache.

------------------------------------------------------------------------

## 8. Reverse Failure

If code does:

``` text
Redis update
then source update
```

and the source update fails:

``` text
cache = value that never became authoritative
```

This is usually worse.

For cache-aside, source-first ordering is the safer baseline.

------------------------------------------------------------------------

# Part 3 --- Strategy Comparison

## 9. Delete vs Update

| Strategy | Advantage | Failure/consistency risk |
|---|---|---|
| Commit then exact invalidation | Simpler derived read path | Miss burst; delayed reader can reinsert old state |
| Commit then cache refresh | Avoids some subsequent misses | Reordered writes, partial failure, stale snapshots |
| Cache then source | Appears low-latency | Uncommitted value may be served; avoid for cache-aside |
| Source-observation expiry alone | Simple safety net | Stale state until hard deadline; cache may be absent |
| Version-fenced invalidation | Rejects older fills after applied event | Event delivery gap, fence loss/rollback, version and rebuild complexity |

Use the source-approved consistency and failure policy; neither delete nor refresh alone provides a strong cross-system consistency guarantee.

------------------------------------------------------------------------

# Part 4 --- Write Ordering

## 10. Why Ordering Matters

Operations across:

``` text
database
Redis
```

are usually not one atomic transaction.

Therefore every ordering creates a failure window.

You must understand the window rather than pretending it does not exist.

------------------------------------------------------------------------

## 11. Recommended Baseline

The committed-change workflow:

```text
BEGIN source transaction
UPDATE authoritative row and monotonic version
INSERT durable outbox event for that same committed version
COMMIT
Dispatch event (optional synchronous best-effort fast path)
Apply approved cache invalidation / advance fence
On recognized successful result, checkpoint delivery
```

Use CDC over committed changes if a source outbox is not appropriate. Do not independently publish an event before commit or rely on a process-memory queue after commit. If commit outcome is uncertain, resolve it from the authoritative system. Keep failed delivery pending; no broker/Redis acknowledgement implies a source rollback.

------------------------------------------------------------------------

# Part 5 --- Invalidation Failure

## 12. Failure Window

A source commit can become visible before Redis invalidation is applied (broker outage, crash, network, ACL failure or consumer lag). A client timeout is ambiguous; the operation might already have executed. Track outstanding committed events in a durable system. Apply only bounded retries or replay; protect the source from a refill storm. The hard serve deadline comes from actual source observation, not from a later Redis write. Expiration removes an eligible copy eventually, not necessarily immediately or with guaranteed memory reclamation; no invalidation guarantee follows from TTL alone.

------------------------------------------------------------------------

## 13. Operational Requirements

Measure attempted/applied/duplicate/stale/failed/ambiguous delivery separately; record pending and oldest unacknowledged event age, source commit-to-applied time, and actual version/age violations. Redis uptime is not evidence of correctness. Define owner, SLO, thresholds, deadline, circuit breaker/bypass capacity and alert on gaps, poison events or failed checkpoint. An event acknowledged before an applied/recognized no-op result can be lost.

------------------------------------------------------------------------

# Part 6 --- Concurrent Read/Write Race

## 14. Stale Repopulation

One of the most important cache-aside races:

``` text
T1 Reader A: Redis miss
T2 Reader A: starts source read -> V1
T3 Writer B: source update -> V2
T4 Writer B: invalidates Redis
T5 Reader A: finishes old source read V1
T6 Reader A: writes V1 into Redis
```

Final state:

``` text
source = V2
cache  = V1
```

The invalidation happened correctly, but stale data returned afterward.

------------------------------------------------------------------------

# Part 7 --- Why TTL Still Matters

## 15. Safety Bound

If a source snapshot V1 was observed at time T and the hard freshness budget is 120 seconds, its cache deadline must be at or before T + 120 seconds (minus upstream lag/clock/delivery reserve), even if the fill executes late. A fresh relative TTL starting from a delayed fill can extend staleness. Do not renew a cached value on read. When a source observation has expired, reject reuse and use an approved authoritative path or fail closed. The version fence below prevents some stale reinsertion, but cannot prove that all committed versions have been observed.

------------------------------------------------------------------------

# Part 8 --- Delayed Second Invalidation

## 16. Concept

Delayed double deletion is a heuristic: commit, invalidate, and schedule a second scoped invalidation after an estimated in-flight old-reader window. Do not sleep in a user transaction or spawn an untracked process-memory timer. If selected, persist the second event, bound the delay/retries and source refill capacity, and attach the committed entity/version. It can delete a fresh value, miss slower readers and fail independently. Do not use it as an authorization or strict consistency mechanism.

------------------------------------------------------------------------

## 17. What It Tries to Solve

If an old in-flight reader repopulates stale data after the first
invalidation:

``` text
second invalidation removes it
```

------------------------------------------------------------------------

## 18. Limitations

A second delete can run before a slow/paused stale reader writes, or after a new reader has populated valid data. It may be lost, duplicated or reordered; a slow replica may still return old state. No finite arbitrary delay guarantees that stale writes are excluded. Prefer an atomic version/generation design if the stale-fill race is unacceptable, and test delivery gap, failover and source snapshots. Reject strict-current requirements without an appropriate authoritative strategy.

------------------------------------------------------------------------

# Part 9 --- Version-Based Protection

## 19. Version the Source Record

Use an authoritative monotonically increasing version per tenant/entity/representation dependency scope, assigned in the same transaction as the change. Equal versions must represent identical logical content for the selected representation. Version all changes, including logical deletes and recreation; never reset/reuse after deletion. A timestamp alone may collide or move backward; a broker offset or database LSN is not automatically a total entity-version order across partitions/topics/timeline changes. The lab uses zero-padded 20-digit decimal strings so comparison is exact in Lua without floating-point conversion. Source version allocation and tombstones must be durable.

------------------------------------------------------------------------

## 20. Cache Version

A version stored only in the cached payload is insufficient: invalidating or expiring the payload erases the old-version comparison. A reader holding V41 may then fill an empty key after V42 was committed and invalidated. Retain a high-water mark (floor) independently of payload eligibility; advance it for applied committed events and newer validated source observations. Keep the floor and optional payload in one state value to avoid separate-key expiry and partial updates. Missing or invalid floor must disable cache serving/publishing until controlled reconstruction. Do not initialize it from an arbitrary in-flight fill or replayed event.

------------------------------------------------------------------------

# Part 10 --- Atomic Version Check

## 21. Need for Atomicity

A read/compare/write sequence in application code can race. Lua executes atomically with respect to competing Redis commands, not as a cross-system commit or rollback mechanism. A script can retain earlier writes if a later operation errors. Use one bounded state key and one final mutation in the example; validate input/state and all read operations before changing it. WATCH/MULTI/EXEC or engine-specific conditional commands can support alternative protocols, but verify retries, errors and slot placement. All keys accessed by multi-key Lua scripts must be explicitly declared and colocated where clustering requires it. Never use a global hash tag that concentrates every entity on one shard.

------------------------------------------------------------------------

## 22. Conceptual Lua

**Single-key fence example: retain the version floor after invalidation.** This intentionally conservative teaching protocol applies within one approved cache generation/epoch. One Redis string represents one scoped entity and representation. Fields are separated by pipes; the last field consumes the remainder (payload can contain pipes and newlines).

```text
epoch | floor | payload_version | observed_ms | deadline_ms | payload
```

- Epoch: a unique 32-character lowercase hex token provided by an external control plane. All read, fill and event operations carry it. A new epoch is required after controlled reconstruction.
- Floor/version: canonical 20-digit decimal strings; comparisons are exact even beyond 2^53. Floor is the greatest committed event or trusted authoritative observation applied in this epoch; payload version equals floor when present.
- Empty payload fields represent an invalidated/missing value, **not an authoritative not-found response**. This example does not implement negative caching or a version allocator. Deletion events still advance the floor; recreation must allocate a higher version.
- Observed/deadline: illustrative UTC Unix millisecond strings of 13 digits, safe to convert to Lua numbers. Deadline must not exceed observed time + 119 seconds (120-second budget less illustrative one-second reserve). Upstream lag, clock skew, response transit and policy must fit that reserve or be budgeted more conservatively. Validate payload and tenant/representation externally and check eligibility again at return; this opaque payload primitive is not an authorization/schema layer.
- The **state key** has a separate finite retention deadline (600 seconds in the disposable lab). The logical cached payload becomes ineligible at its hard deadline even while the state persists. Expired payload bytes can remain physically until the state TTL or a subsequent mutation. Do not use this pattern for sensitive content requiring physical deletion at the logical deadline without a separate approved retention mechanism. Model fence overhead and retention/rebuild explicitly.

Only an approved bootstrap/rebuild procedure creates the key (SET NX EX) from an authoritative snapshot/version while the cache path is blocked and relevant in-flight work/event gaps are reconciled. Ordinary operations never create a missing key. No automatic renewal; when the state expires or is lost, route to the approved source or fail closed, then rebuild under a fresh epoch. Rebuild is a control-plane operation, not a source lookup on an ordinary miss. It must stop/exclude old generation writers, verify current committed version including deletes/recreates, replay/catch up required events and distribute the new epoch before resuming. The example does not implement that distributed control plane.

Save the following as `fence.lua` (standard engine 7+). Operations: read epoch; event epoch version; fill epoch version observed_ms deadline_ms payload. All write outcomes are checked. No unconditional state deletion, no separate version TTL reset and no numeric conversion of source versions.

```lua
-- Standard Redis 7+ teaching model. One state key per entity/representation.
-- ARGV: read epoch | event epoch version | fill epoch version observed_ms deadline_ms payload
local function ver(s)
    return type(s) == "string" and #s == 20 and s:match("^%d+$")
end
local function epoch_ok(s)
    return type(s) == "string" and #s == 32 and s:match("^[0-9a-f]+$")
end
local function ms(s)
    return type(s) == "string" and #s == 13 and s:match("^%d+$")
end
local function pack(e, floor, v, obs, deadline, payload)
    return table.concat({e, floor, v, obs, deadline, payload}, "|")
end

if #KEYS ~= 1 then return {"BAD_ARGUMENT"} end
local op, expected = ARGV[1], ARGV[2]
if not epoch_ok(expected) then return {"BAD_ARGUMENT"} end
if op == "read" then
    if #ARGV ~= 2 then return {"BAD_ARGUMENT"} end
elseif op == "event" then
    if #ARGV ~= 3 or not ver(ARGV[3]) then return {"BAD_ARGUMENT"} end
elseif op == "fill" then
    if #ARGV ~= 6 or not ver(ARGV[3]) or not ms(ARGV[4])
       or not ms(ARGV[5]) or #ARGV[6] == 0 or #ARGV[6] > 8192 then
        return {"BAD_ARGUMENT"}
    end
else
    return {"BAD_ARGUMENT"}
end

local key = KEYS[1]
local raw = redis.call("GET", key)
if not raw then return {"MISSING_FENCE"} end
local ttl = redis.call("PTTL", key)
if ttl == -2 then return {"MISSING_FENCE"} end
if ttl <= 0 or #raw > 8400 then return {"BAD_STATE"} end

local e, floor, v, obs, deadline, payload =
    raw:match("^([^|]*)|([^|]*)|([^|]*)|([^|]*)|([^|]*)|(.*)$")
if not epoch_ok(e) or not ver(floor) then return {"BAD_STATE"} end
if v == "" then
    if obs ~= "" or deadline ~= "" or payload ~= "" then return {"BAD_STATE"} end
elseif not ver(v) or v ~= floor or not ms(obs) or not ms(deadline)
       or #payload == 0 or #payload > 8192
       or tonumber(deadline) <= tonumber(obs)
       or tonumber(deadline) > tonumber(obs) + 119000 then
    return {"BAD_STATE"}
end
if e ~= expected then return {"EPOCH_MISMATCH"} end

local t = redis.call("TIME")
local now = tonumber(t[1]) * 1000 + math.floor(tonumber(t[2]) / 1000)
local eligible = v ~= "" and tonumber(obs) <= now and now < tonumber(deadline)

-- The only mutation: update the whole state while preserving its finite TTL.
-- Never recreate a missing fence and never silently reset its expiration.
local function save(state, success)
    if not redis.call("SET", key, state, "XX", "KEEPTTL") then
        return {"MISSING_FENCE"}
    end
    return {success}
end

if op == "read" then
    if eligible then return {"HIT", v, obs, deadline, payload} end
    return {"MISS", floor}
end

local incoming = ARGV[3]
-- Fixed-width lexical ordering avoids Lua's lossy double conversion of versions.
if incoming < floor then
    return {op == "event" and "STALE_EVENT" or "STALE_FILL", floor}
end

if op == "event" then
    -- Same version is already represented by the floor, even if no payload.
    if incoming == floor then return {"DUPLICATE", floor} end
    return save(pack(e, incoming, "", "", "", ""), "ADVANCED")
end

local observed, expires = tonumber(ARGV[4]), tonumber(ARGV[5])
if observed > now or expires <= now or expires <= observed
   or expires > observed + 119000 then
    return {"STALE_OBSERVATION"}
end
if incoming == floor and eligible then return {"ALREADY_PRESENT", floor} end
return save(pack(e, incoming, incoming, ARGV[4], ARGV[5], ARGV[6]), "FILLED")
```

| Reply | Meaning / action |
|---|---|
| HIT / MISS | Eligible payload / no eligible payload; MISS includes retained floor |
| FILLED / ALREADY_PRESENT | New eligible snapshot accepted / same-version eligible value already present |
| ADVANCED | New committed version advanced floor and invalidated older payload |
| DUPLICATE / STALE_EVENT | Same or lower event version; no mutation (ack only under verified epoch and durable event protocol) |
| STALE_FILL / STALE_OBSERVATION | Reject older version or elapsed/invalid freshness budget; do not return the rejected snapshot as a fresh result |
| MISSING_FENCE / EPOCH_MISMATCH / BAD_STATE / BAD_ARGUMENT | Block cache path; investigate/reconcile. Do not acknowledge event or bootstrap from its payload |
| Transport/command error | Unknown or failed operation; reconcile/replay within approved policy, fail closed on unsafe state |

**Guarantee and limit:** after V2 event or trusted V2 fill advances a healthy fence, a delayed V1 fill cannot publish under that same intact epoch. A V1 read already returned before event processing can still be stale. Source commit-to-event lag remains. Redis eviction, expiry, restore, failover/replication rollback and stale routing can lose or regress the fence; a missing key blocks, but a rolled-back key with the same epoch is not automatically detected by this script. Block cache access on suspected rollback, reconcile with the authoritative version/event checkpoint, and reconstruct using a new epoch. No strong consistency, read-your-writes, exactly-once delivery, or automatic HA safety is claimed. Authoritative reads or a separately proven protocol are required for strict-current use cases.

------------------------------------------------------------------------

# Part 11 --- Version in the Cache Key

## 23. Alternative Design

Embedding source version in a cache key avoids overwriting a different version's key, but the current-version lookup becomes part of the consistency protocol. A stale pointer/manifest can still select an old key; version metadata that expires or rolls back is not reliable authority. Distinguish schema version (serialization), source version (entity mutation) and cache generation (namespace/rebuild). Do not use v42 merely because the key exists; source or validated current-version protocol determines eligibility. Retired versions consume memory until their separately bounded expiry.

------------------------------------------------------------------------

# Part 12 --- Timestamp-Based Protection

## 24. Timestamp

Source timestamps are useful freshness observations, but are not automatically a monotonic unique version. Clock skew, clock corrections, timestamp precision, multiple commits at the same instant and snapshot semantics can reorder/equalize them. Prefer a transactionally assigned source version or explicitly defined composite ordering with a deterministic tie-break. Use timestamps for observation age and event lag, with clock synchronization and uncertainty; never cast large versions/LSNs into Lua floating-point numbers.

------------------------------------------------------------------------

# Part 13 --- Event-Driven Invalidation

## 25. Architecture

Committed source transaction → durable outbox or committed-change CDC → broker → scoped invalidation consumer → version fence/Redis → checkpoint. Partition by a stable tenant/entity aggregate identity to preserve per-partition order (not global order). Consumer acknowledgement follows successful or recognized idempotent application for the correct epoch. A crash between Redis application and checkpoint can replay events; the handler must be safe to replay. Source and Redis are still independent systems. Do not substitute ephemeral Redis Pub/Sub or keyspace notifications for a durable source-change stream.

------------------------------------------------------------------------

## 26. Benefits

``` text
decouples writer from cache
supports multiple cache consumers
centralizes invalidation logic
provides replay possibilities
can scale independently
```

------------------------------------------------------------------------

## 27. Risks

Plan for connector/broker/consumer outage, duplicate/out-of-order delivery, missing events, offsets/checkpoints, snapshot and schema transitions, poison messages, tenant/representation mapping failures, retained-history limits and replay storms. Capture oldest pending commit age and source/broker/consumer position. A dead-letter queue alone is not successful application: unresolved events require accountable remediation and an approved fallback/freshness policy. Coordinate cache epoch with replay and bootstrap; on fence loss, block event acknowledgement until authoritative reconciliation.

------------------------------------------------------------------------

# Part 14 --- Event Payload

## 28. Example

A minimal synthetic event envelope:

```json
{
  "schema": 1,
  "event_id": "evt-synthetic-0042",
  "type": "profile.updated",
  "tenant": "tenant01",
  "entity_id": "opaque01",
  "version": "00000000000000000042",
  "committed_at": "2026-10-07T12:30:45Z"
}
```

Use a trusted commit timestamp/position (connector event time may differ), stable immutable event ID and canonical per-entity version. Define create/update/delete and schema handling; derive only allowlisted tenant-scoped active representations. Validate event shape, identity, version encoding and mapping before acting; partition by scoped aggregate identity. Store delivery/checkpoint metadata separately. Epoch is local cache control-plane state, not blindly taken from an event. Do not put raw customer/PHI, session secrets or arbitrary Redis keys in event payloads or logs.

------------------------------------------------------------------------

# Part 15 --- Idempotent Invalidation

## 29. Duplicate Events

UNLINK or DEL repeated against an unchanged absent key is a no-op. But replaying an unconditional delete after a fresh refill can remove newer data and amplify source load: deletion is not automatically idempotent with respect to the rest of the system. Under the single-key fence, a duplicate event with the same floor returns DUPLICATE without clearing an eligible same-version payload. A lower version returns STALE_EVENT. Apply only in the correct healthy epoch, then acknowledge; a failed/ambiguous/missing fence outcome remains unresolved.

------------------------------------------------------------------------

# Part 16 --- Out-of-Order Events

## 30. Example

Events V42 then V41: blindly updating can overwrite V42; blindly deleting V41 later can remove a valid V42 cache and force extra load. A version-fenced consumer advances the floor only on a greater committed version (V42) and treats V41 as stale. Equal events do not refresh TTL or disturb a same-version immutable representation. This assumes authoritative version order, validated mapping and intact state. Ordering per broker partition reduces reordering but does not replace version handling (replays, concurrent consumers and multiple sources still matter).

------------------------------------------------------------------------

# Part 17 --- CDC-Driven Invalidation

## 31. Change Data Capture

CDC captures committed database changes from a durable log (for example PostgreSQL WAL through logical decoding), row changes or an outbox. Event content/ordering depend on connector and source. For PostgreSQL/Debezium, verify replication slot/WAL retention, snapshot behavior, required privileges, offsets and recovery procedures; for other sources follow their connector documentation. Capture all relevant writers and logical deletes. Map changes to durable logical versions/dependency scopes instead of assuming database log position equals a universal entity version. Backfill/snapshot/replay requires a controlled cache generation and source cutover.

------------------------------------------------------------------------

## 32. CDC Benefits

``` text
captures changes from multiple writers
centralized cache consistency
audit/replay capability
less application coupling
```

------------------------------------------------------------------------

## 33. CDC Risks

Monitor end-to-end committed-change lag, source replication/log retention and connector offset, broker partition lag, oldest unprocessed event, handler failures, mapping/schema drift, event version gaps and replay rate. Do not advance offsets over failed records unless they are durably retained and managed under an approved recovery contract. Exactly-once connector settings do not atomically include an external Redis write. A crash between Redis apply and offset commit is expected to replay; use an idempotent handler plus reconciliation. Use controlled source-protected recovery rather than unlimited replay.

------------------------------------------------------------------------

# Part 18 --- Invalidation Lag

## 34. Definition

Measure applied lag = applied-invalidation timestamp minus trusted source commit timestamp; track oldest pending/unresolved commit age, not merely successful events. Handle clock skew and connector capture time distinct from commit time. A 10-minute pending age violates a 30-second delivery SLO, whether or not Redis is healthy. Actual stale-serving risk depends on cached source observation, hard deadline and version exposure. Use separate SLOs for event delivery and actual served-data freshness.

------------------------------------------------------------------------

# Part 19 --- Multi-Instance Applications

## 35. Local Memory + Redis

Some applications have:

``` text
L1 local process cache
L2 Redis
L3 source database
```

Now invalidation must consider:

``` text
all application instances
+
Redis
```

Deleting only Redis does not invalidate stale values already stored in
process memory.

------------------------------------------------------------------------

## 36. Multi-Level Invalidation

L1 process caches must not outlive an upstream hard deadline or return values after their own invalidation contract breaks. Redis CLIENT TRACKING can assist with Redis-key invalidation (not source commits). Redis keyspace notifications/Pub/Sub are not durable catch-up streams; disconnections can lose invalidation messages. On tracking/subscription disconnect or uncertainty clear/bypass L1, reconcile generation and resume only under approved policy. Local TTL alone is not fresh-source guarantee, and L1 may hold a stale copy after the Redis fence advances.

------------------------------------------------------------------------

# Part 20 --- Partial Updates

## 37. Cached Aggregate

Patching a cached aggregate requires reproducing authoritative merge semantics and complete dependency/version ordering. Missing fields, deletes, concurrent changes and replay can be wrong. Prefer rebuilding a validated whole representation after scoped invalidation when cost permits. Partial updates must be atomic within the cache, conditional on the correct prior version, and preserve the original hard deadline unless a fresh authoritative snapshot justifies a new deadline.

------------------------------------------------------------------------

# Part 21 --- Derived Cache Entries

## 38. One Source Change, Many Keys

A source update may affect:

``` text
cache:profile:1001
cache:profile-summary:1001
cache:search-result:region:north
cache:dashboard:customer:500
```

Invalidation becomes dependency management.

------------------------------------------------------------------------

## 39. Dependency Registry

Example dependency registry (illustrative, not a wildcard delete plan):

| Dependency | Exact derivation or invalidation unit | Version source | Example hard budget |
|---|---|---|---|
| Profile record | Tenant + schema + opaque profile id | Transactional entity version | 5 min |
| Profile summary | Tenant + summary representation + profile id | Version covering all inputs | 2 min |
| Region search result | Tenant + query/filter generation | Durable aggregate generation | Owner-approved |

Record owners, source mutation/delete/recreate triggers, active schema versions, generation and fan-out strategy, precise key derivation, event mapping, replay checkpoints, L1 participation, retention and source capacity. A per-record version alone may not version a many-source aggregate. Coalesce related invalidations only when the contract preserves correctness.

------------------------------------------------------------------------

# Part 22 --- Broad Invalidation

## 40. Avoid Wildcard Deletes

Do not solve dependency complexity with:

``` text
find every matching production key and delete everything
```

Broad scans/deletes can create:

``` text
Redis load
mass cache misses
source overload
```

Prefer precise key derivation.

------------------------------------------------------------------------

# Part 23 --- Generational / Namespace Versioning

## 41. Generation Pattern

Namespace generation switches reads to a new set of keys (for example cache:catalog:g18:item), leaving older keys to expire. The current generation/pointer must be durable, monotonic or unique, and distributed under a controlled transition; never reset or reuse a generation after loss. Old in-flight clients must stop serving/publishing to the active namespace. Use an authoritative generation owner, readiness/cutover gate and explicit behavior on pointer loss or rollback. A generation switch invalidates logically; it does not delete old bytes.

------------------------------------------------------------------------

## 42. Tradeoff

Model duplicate working sets, cold-fill bursts, old-generation retention, deployment rollback and source traffic when switching generations. A rollback to an old namespace may re-expose stale content and is not simply a configuration reversal. Use bounded warm-up/coalescing, source admission and monitored staged cutover. Keep a hard retention policy for retired namespaces; do not sweep wildcards or share an unbounded global generation key without capacity/consistency review.

------------------------------------------------------------------------

# Part 24 --- Consistency Models

## 43. Strong Consistency

A strict latest-committed-state requirement implies a read must not return an earlier state if the relevant write completed before that read began (define semantics for concurrent operations). Ordinary cache-aside, source-first deletion, TTL, local locks, durable events and the teaching fence do not establish that cross-system guarantee. Use an authoritative read with the required source consistency level, or a formally specified and tested protocol that includes source commit, cache read/write and failure semantics. In particular, consent/authorization/current clinical decisions may require fail-closed authoritative validation.

------------------------------------------------------------------------

## 44. Eventual Consistency

Eventual consistency means in the absence of further updates, and given working delivery/reconciliation and a sufficiently current source, cached observations converge or become ineligible and refilled. TTL alone removes copies, not necessarily guarantees successful refresh; persistent source failure or stale replicas can prevent convergence. Document delivery assumptions, source availability, expiration, and serving behavior during gaps.

------------------------------------------------------------------------

## 45. Bounded Staleness

Bounded staleness is a business contract on what may be returned, measured from a trustworthy source observation/version with upstream lag, clock uncertainty and response time included. Use hard serve deadlines checked on every layer including L1; do not extend a copied observation by retry/read/sliding TTL. If cannot obtain an eligible value within budget, fail closed or use an approved authoritative path. Delivery lag and hard age are separate metrics; a source-version floor does not prove latest committed version. See Chapter 11.

------------------------------------------------------------------------

# Part 25 --- Read-Your-Writes

## 46. Requirement

For read-your-writes, return a committed per-entity version token to the writer/session. On follow-up authorized read, only accept an eligible cached version >= that token for the same tenant/representation and validated source semantics, otherwise use an authoritative read at the required consistency level or controlled failure. A synchronous UNLINK alone is insufficient because of delayed stale fills or source replica lag. Do not trust a caller-supplied token for authorization or implicitly guarantee all other readers see the latest committed write.

------------------------------------------------------------------------

# Part 26 --- Failure Windows

## 47. Source Commit + Invalidation

Window:

``` text
source commit succeeds
invalidation not yet completed
```

Potential stale read.

------------------------------------------------------------------------

## 48. Event-Based Invalidation

Window:

``` text
source commit
event publish
broker
consumer
Redis delete
```

Each stage adds potential delay.

------------------------------------------------------------------------

## 49. TTL-Only

TTL-only invalidation leaves data eligible until its original source-observation deadline. If delayed fills reset relative TTL or L1 ignores the original deadline, the window can grow indefinitely. If no eligible value is available, source fallback must use bounded admission or fail according to policy. TTL expiration and eviction are not acknowledgements that source changes were correctly delivered.

------------------------------------------------------------------------

# Part 27 --- Observability

## 50. Required Metrics

Measure request-level eligible-hit/miss/invalid/error plus: applied/duplicate/stale-event/failure/ambiguous delivery, version-rejected fills, missing/invalid fence and epoch mismatches, pending-event age, lag percentiles and max, replay backlog/rate, source observation age and hard deadline violation, L1 invalidation/catch-up health, and source QPS/concurrency/rejections. Counters should be reset-aware and distinguish attempts from acknowledgements. Track floor rollback/rebuild evidence separately. Use low-cardinality service/operation/result labels, never raw entity ID or cache key.

------------------------------------------------------------------------

## 51. Correlate With

``` text
source update rate
cache hit rate
Redis errors
application latency
source latency
event-broker lag
consumer restarts
```

------------------------------------------------------------------------

# Part 28 --- Logging

## 52. Useful Structured Fields

Use aggregate structured logs such as:

```json
{"event":"cache_invalidation","namespace":"profile","result":"applied","lag_ms":120}
```

For restricted incident records, correlate approved opaque event ID, version, timestamp and tenant/representation only as permitted by policy. Do not log raw customer IDs, keys, payloads, cookies/tokens, credentials, or unredacted errors. Exclude high-cardinality identifiers from metrics. Track unresolved event and control-plane correlation securely.

------------------------------------------------------------------------

# Hands-On Lab

## 53. Lab Namespace

**Offline model first.** Save the Section 22 Lua script as fence.lua. Save Section 54 Python as fence_lab.py and run `python fence_lab.py` using Python 3.10+. This state-machine model is an executable teaching simulation with a virtual clock and synthetic source. It reproduces the race and the bounded intact-fence behavior; it does not execute Redis, Lua, CDC, authentication or a real source transaction. The optional sequential live lab in Section 56 is separate and deferred.

------------------------------------------------------------------------

## 54. Source Store

```python
"""Deterministic offline state-machine model. Not Redis or a broker."""
from dataclasses import dataclass
import re

MAX_AGE_MS = 119_000
EPOCH = "a" * 32

def version(n):
    if type(n) is not int or not 0 <= n < 10**20:
        raise ValueError("version outside teaching format")
    return f"{n:020d}"

@dataclass
class Model:
    epoch: str
    floor: str
    fence_deadline: int
    value: tuple | None = None  # (version, observed, deadline, payload)

    def apply(self, now, op, epoch, v=None, observed=None, deadline=None, payload=None):
        if now >= self.fence_deadline:
            return ("MISSING_FENCE",)
        if epoch != self.epoch:
            return ("EPOCH_MISMATCH",)
        active = self.value is not None and self.value[1] <= now < self.value[2]
        if op == "read":
            return ("HIT", *self.value) if active else ("MISS", self.floor)
        if not isinstance(v, str) or not re.fullmatch(r"[0-9]{20}", v):
            raise ValueError("invalid version")
        if v < self.floor:
            return ("STALE_EVENT" if op == "event" else "STALE_FILL", self.floor)
        if op == "event":
            if v == self.floor:
                return ("DUPLICATE", self.floor)
            self.floor, self.value = v, None
            return ("ADVANCED",)
        if op != "fill":
            raise ValueError("unknown operation")
        if not (observed <= now < deadline <= observed + MAX_AGE_MS
                and observed < deadline):
            return ("STALE_OBSERVATION",)
        if v == self.floor and active:
            return ("ALREADY_PRESENT", self.floor)
        self.floor, self.value = v, (v, observed, deadline, payload)
        return ("FILLED",)

def require(ok, label):
    if not ok:
        raise RuntimeError("lab expectation failed: " + label)

def offline_demo():
    now = 1_800_000_000_000  # virtual clock
    v1, v2, v3 = map(version, (1, 2, 3))
    source = {"version": v1, "status": "active"}
    captured = source.copy()  # read begins at V1
    source = {"version": v2, "status": "inactive"}  # commit V2
    naive_cache = None  # successful deletion
    naive_cache = captured  # delayed V1 refill
    require(naive_cache["version"] < source["version"], "naive race reproduced")

    fence = Model(EPOCH, v1, now+600_000)
    require(fence.apply(now, "fill", EPOCH, v1, now, now+10000, "active")[0] == "FILLED", "initial fill")
    require(fence.apply(now, "read", EPOCH)[0] == "HIT", "initial hit")
    # Source changes but event has not arrived: bounded stale read remains possible.
    require(fence.apply(now+1, "read", EPOCH)[1] == v1, "delivery gap")
    require(fence.apply(now+2, "event", EPOCH, v2)[0] == "ADVANCED", "advance floor")
    require(fence.apply(now+3, "fill", EPOCH, v1, now, now+10000, "active")[0] == "STALE_FILL", "reject delayed V1")
    require(fence.apply(now+3, "read", EPOCH) == ("MISS", v2), "state remains fenced")
    require(fence.apply(now+4, "fill", EPOCH, v2, now+4, now+10000, "inactive")[0] == "FILLED", "fresh refill")
    require(fence.apply(now+5, "event", EPOCH, v2)[0] == "DUPLICATE", "duplicate event")
    require(fence.apply(now+6, "event", EPOCH, v1)[0] == "STALE_EVENT", "reordered event")
    require(fence.apply(now+6, "read", EPOCH)[1] == v2, "newer data preserved")
    require(fence.apply(now+10000, "read", EPOCH) == ("MISS", v2), "payload expires, fence retained")
    require(fence.apply(now+10001, "fill", EPOCH, v1, now+10001, now+20000, "old")[0] == "STALE_FILL", "floor survives payload expiry")
    require(fence.apply(now+10002, "event", EPOCH, v3)[0] == "ADVANCED", "deletion version retained")
    require(fence.apply(now+10003, "fill", EPOCH, v2, now+10003, now+20000, "old")[0] == "STALE_FILL", "pre-delete fill rejected")
    require(fence.apply(now+600000, "read", EPOCH)[0] == "MISSING_FENCE", "expired fence blocks cache")
    rebuilt = Model("b"*32, v3, now+1200000)
    require(rebuilt.apply(now+600001, "fill", EPOCH, v3, now+600001, now+610000, "old epoch")[0] == "EPOCH_MISMATCH", "old epoch rejected")
    print("Offline consistency model: naive stale refill reproduced; fenced states passed.")

if __name__ == "__main__":
    offline_demo()
```

The model uses explicit monotonically ordered versions and a virtual clock, so stale-repopulation and expiry scenarios do not depend on timing sleeps or scheduling. The actual Lua primitive is separately tested against a mocked Redis API during documentation validation; this is not live Redis engine behavior.

------------------------------------------------------------------------

## 55. Cache Key

In the optional live lab, a distinct random run ID creates exactly one synthetic state key under tutorial:chapter13:. The state epoch is another unique token. Initial state is created by SET NX EX in an exclusive disposable database, never by deleting a shared key. No customer, clinical or session payloads, no wildcard scan or delete. The source is simulated; no external database is needed.

------------------------------------------------------------------------

## 56. Read Function

**Optional live sequential lab (deferred).** Copy fence.lua and fence_lab.py, and use the Chapter 11 ttl_connection.py helper (verified TLS, hostname, named authentication, explicit endpoint confirmation and no retry). Use only an approved **exclusive disposable** standard Redis Software database with no customer data or other writers; confirm DB UID, engine 7.0+, command support and lab ACL for SET, GET, PTTL, TIME, EVAL (script's nested commands too), UNLINK, EXISTS and necessary connection commands. The helper's operator confirmation is not proof of isolation. Never use real application credentials.

Save as `live_fence_lab.py` beside the other files:

```python
"""Optional sequential disposable Redis lab. Never point at production."""
from pathlib import Path
import uuid
from fence_lab import version, require
from ttl_connection import connect_approved

def run(client, script):
    epoch = uuid.uuid4().hex
    key = "tutorial:chapter13:" + uuid.uuid4().hex + ":synthetic:profile:v1"
    v1, v2 = version(1), version(2)
    confirmed = False
    ambiguous = True

    def apply(*args):
        reply = client.eval(script, 1, key, *args)
        if not isinstance(reply, list) or not reply or not isinstance(reply[0], bytes):
            raise RuntimeError("unexpected fence reply")
        return reply

    def clock():
        sec, micro = client.time()
        return sec*1000 + micro//1000

    try:
        # Bootstrap only in this isolated database with a known synthetic V1.
        initial = "|".join((epoch, v1, "", "", "", ""))
        reply = client.set(key, initial, nx=True, ex=600)
        if reply is None or reply is False:
            ambiguous = False
            raise RuntimeError("lab key already exists; stop")
        require(reply is True, "bootstrap confirmation")
        confirmed, ambiguous = True, False

        obs = clock()
        ttl0 = client.pttl(key)
        require(0 < ttl0 <= 600_000, "finite fence TTL")
        require(apply("fill", epoch, v1, str(obs), str(obs+60000), "active") == [b"FILLED"], "fill V1")
        require(apply("read", epoch)[:2] == [b"HIT", v1.encode()], "read V1")
        require(apply("event", epoch, v2) == [b"ADVANCED"], "advance V2")
        require(apply("fill", epoch, v1, str(obs), str(obs+60000), "active")[0] == b"STALE_FILL", "reject late V1")
        require(apply("read", epoch) == [b"MISS", v2.encode()], "fenced miss")
        obs2 = clock()
        require(apply("fill", epoch, v2, str(obs2), str(obs2+60000), "inactive") == [b"FILLED"], "fill V2")
        require(apply("event", epoch, v2)[0] == b"DUPLICATE", "duplicate")
        require(apply("event", epoch, v1)[0] == b"STALE_EVENT", "out of order")
        require(apply("read", epoch)[:2] == [b"HIT", v2.encode()], "preserve V2")
        require(apply("read", uuid.uuid4().hex) == [b"EPOCH_MISMATCH"], "wrong epoch")
        require(0 < client.pttl(key) <= ttl0, "fence TTL not extended")
        print("Live sequential fence observations passed")
    finally:
        if ambiguous:
            raise RuntimeError("bootstrap outcome uncertain; isolate disposable DB")
        if confirmed:
            try:
                if client.unlink(key) not in (0, 1) or client.exists(key) != 0:
                    raise RuntimeError("cleanup not confirmed")
            except Exception:
                raise RuntimeError("cleanup uncertain; isolate disposable DB") from None

if __name__ == "__main__":
    script = Path(__file__).with_name("fence.lua").read_text(encoding="utf-8")
    client = connect_approved("DISPOSABLE CACHE FENCE LAB")
    try:
        run(client, script)
    finally:
        client.close()
```

When live prerequisites are met, run `python live_fence_lab.py`. It uses the server clock solely as a synthetic observation clock. The simulated source version is not a real CDC event. No explicit failover or concurrent load against Redis. An unexpected reply, timeout, failure, or cleanup uncertainty blocks acceptance. Record actual DB UID, engine/client version, permitted scope, observed outcomes and cleanup separately; do not log sensitive values.

------------------------------------------------------------------------

# Part 29 --- Basic Invalidation Lab

## 57. Populate

The offline model first creates an initial V1 floor and fills an eligible V1 observation; a read yields HIT. The optional live script verifies finite fence PTTL and reads V1 using the Lua primitive. No broad namespace mutation.

------------------------------------------------------------------------

## 58. Update Source

Simulate V2 commit before event arrives. The V1 cache may still be eligible and returned during delivery gap. Observe the difference between source commit and applied cache fence; the teaching model is not read-your-writes.

------------------------------------------------------------------------

## 59. Invalidate

Apply committed V2 invalidation: the intact fence advances and optional V1 payload is cleared, leaving MISS with floor V2. A fresh V2 observation can fill. Do not delete the state key: that would erase the high-water mark. Duplicate and reordered events subsequently preserve V2.

------------------------------------------------------------------------

# Part 30 --- Invalidation Failure Lab

## 60. Simulate Failure

The offline state model demonstrates the delivery gap by leaving V1 eligible before the V2 event is applied. Real timeout/ack failure remains ambiguous and needs durable replay. Measure hard observation deadline and pending-event age; do not interrupt a shared Redis endpoint to inject failures. The Lua and live-wrapper mocks verify blocked outcomes; real broker/source/TLS outages are deferred.

------------------------------------------------------------------------

# Part 31 --- Stale Repopulation Race Lab

## 61. Simulated Slow Read

The deterministic offline sequence captures a V1 source snapshot, commits V2, deletes the naive cache, and then writes captured V1. The naive stale refill succeeds. In the fenced sequence, applying V2 advances the retained floor before V1 attempts to fill, and the same stale attempt returns STALE_FILL. This specifically verifies the post-applied-event race, not the pre-event commit window.

------------------------------------------------------------------------

# Part 32 --- Version Comparison Lab

## 62. Read Cached Version

The primitive compares 20-character decimal version strings atomically, rejects versions below floor, preserves the original fence TTL, and clears only older payloads. The offline model shows payload expiry does not remove the floor. Once the **state** expires, operations return MISSING_FENCE rather than re-creating stale state. The optional live exercise checks TTL preservation and old-epoch rejection; full expiry/rebuild/rollback handling remains a separate acceptance gate.

------------------------------------------------------------------------

# Part 33 --- Event Invalidation Lab

## 63. Simulated Event

Apply V2 event twice. The second event returns DUPLICATE, does not clear a valid same-version payload, and does not extend fence TTL. This is idempotence within a validated entity/epoch using immutable version semantics. The event dispatcher must not acknowledge a MISSING_FENCE, EPOCH_MISMATCH, BAD_STATE or unknown/failed result.

------------------------------------------------------------------------

# Part 34 --- Out-of-Order Event Lab

## 64. Events

Deliver V2 then V1. The lower event returns STALE_EVENT and does not delete or rewrite V2. When a deletion event advances to V3, late V2 fills are rejected. A recreating source record must use a higher version; the example performs no negative caching. Do not reset versions or assume a broker offset is the source record version.

------------------------------------------------------------------------

# Failure Injection

## 65. Failure 1 --- Source Succeeds, Invalidation Fails

Offline observation: source V2 exists while V1 remains eligible before event application. Do not treat invalidation failure as source rollback. Retain event pending, enforce original hard serve deadline, alert on lag and route through approved capacity-limited authoritative fallback or fail closed. Exact repair must advance/reset the fence through the approved protocol, not blindly delete it.

------------------------------------------------------------------------

## 66. Failure 2 --- Cache Updated Before Source, Source Fails

State:

``` text
cache contains uncommitted/non-authoritative value
```

Lesson:

``` text
do not treat cache as commit authority
```

------------------------------------------------------------------------

## 67. Failure 3 --- Stale Repopulation

State:

``` text
source V2
cache V1
```

after apparently successful invalidation.

Investigate concurrent source reads.

------------------------------------------------------------------------

## 68. Failure 4 --- Duplicate Event

The offline model checks DUPLICATE on a same-version event. Repeated unconditional deletion is not safe for intervening fresh fills; it can amplify source load. Do not redefine duplicate as success when the state/epoch is missing or unverified.

------------------------------------------------------------------------

## 69. Failure 5 --- Out-of-Order Cache Update Events

The offline state model and mock Lua checks process reordered V2/V1 and verify no mutation for the older event. They also demonstrate exact comparisons above Lua's integer precision. A source version is fixed-width decimal, not a float. Live broker ordering/replay is unverified.

------------------------------------------------------------------------

## 70. Failure 6 --- Consumer Lag

If V50 commits while V45 remains in cache during backlog, the delivery SLO may be violated. Even when the cache is healthy, fail closed or route eligible authoritative reads once the hard freshness contract is at risk. Reconcile source versions and event gaps before replay; cap source/Redis replay demand.

------------------------------------------------------------------------

## 71. Failure 7 --- Local L1 Cache Not Invalidated

Redis is fresh.

Application instance still serves stale in-process value.

Troubleshoot every cache layer.

------------------------------------------------------------------------

## 72. Failure 8 --- Broad Invalidation Storm

Deployment invalidates:

``` text
millions of keys
```

simultaneously.

Potential result:

``` text
mass cache misses
source overload
Redis delete load
```

Use staged/generational strategies where appropriate.

------------------------------------------------------------------------

## 73. Failure 9 --- TTL Too Long for Failure Window

A 24-hour TTL cannot support a five-minute hard freshness requirement during invalidation failure. Use a source-observation-derived deadline (including upstream lag and reserves), enforce on every cache layer, and measure delivery SLO separately. Do not extend stale entries by read or retry. For regulated data, separately verify physical retention/deletion requirements.

------------------------------------------------------------------------

## 74. Failure 10 --- Derived Cache Missed

Source entity changes.

Primary cache invalidated:

``` text
cache:profile:1001
```

but derived cache remains:

``` text
cache:profile-summary:1001
```

Result:

``` text
partial consistency
```

Maintain dependency mapping.

------------------------------------------------------------------------

# Troubleshooting

## 75. User Reports Old Data

Identify approved scope, source committed version and observation time, cache epoch/floor/version, logical serve deadline, state TTL and delivery checkpoint using restricted/redacted evidence. Check authorization/representation and L1. Do not dump raw healthcare records. Reconstruct commit → event capture → delivery → cache application → read/fill timeline and compare actual served freshness, not just remaining TTL.

------------------------------------------------------------------------

## 76. Source New, Redis Old

Check:

``` text
invalidation called?
invalidation succeeded?
correct key?
correct namespace?
Redis connectivity?
consumer lag?
TTL?
```

------------------------------------------------------------------------

## 77. Redis Became Old After Successful Invalidation

Suspect:

``` text
stale repopulation race
out-of-order event
old writer
local cache layer
```

------------------------------------------------------------------------

## 78. Only Some App Instances Serve Old Data

Check:

``` text
L1/local cache
instance-specific configuration
event subscription
deployment version
```

Redis may not be the stale layer.

------------------------------------------------------------------------

## 79. Staleness Appears During High Load

Check:

``` text
consumer lag
source latency
in-flight reads
retry queues
broker lag
cache population races
```

High latency increases race windows.

------------------------------------------------------------------------

# Production Runbooks

## 80. Runbook --- Stale Cache Incident

1. Confirm data/application owner, affected service, tenant/representation and required fresh-read contract. Use restricted, redacted evidence.
2. Capture authoritative committed version/timestamp, cache epoch/floor/payload version and hard deadline, state TTL, event position/pending age and L1 state.
3. If safety/freshness at risk, block stale path and use pre-approved capacity-limited authoritative reads or fail closed.
4. Determine event gap, delayed read, version/reset/epoch mismatch, source lag, deployment or failover rollback. Do not blindly delete fence state.
5. Reconcile committed events/versions and repair exact affected scope under owner-approved protocol. Rebuild missing/lost/rolled-back fence through a blocked generation cutover, then resume.
6. Verify fresh eligible reads, replay checkpoint, source headroom and stale-fill/duplicate/rollback regression. Document permanent fix.

------------------------------------------------------------------------

## 81. Runbook --- Invalidation Error Spike

1. Confirm failure scope and source commit success separately; inspect Redis proxy/ACL, client timeout and event checkpoint.
2. Distinguish recognized no-op, fatal error and ambiguous response. Unresolved events remain pending; do not skip them.
3. Check stale-serving exposure and hard deadline; protect source, route authoritative/fail closed per policy.
4. Replay only with bounded rate, correct epoch/version and verified mapping. On missing/bad state, block and reconcile; no unreviewed fence deletion or TTL renewal.
5. Validate delivery/freshness SLOs and source capacity; record outstanding risk.

------------------------------------------------------------------------

## 82. Runbook --- Event Consumer Lag

1. Measure oldest pending commit age, source log/slot retention, connector offset, broker partition lag and handler/checkpoint errors.
2. Validate poisoned events, schema/version mapping and affected scopes. Quarantine durably with owner and remediation; don't acknowledge unresolved data as applied.
3. Protect source and Redis; recover consumer/connector with bounded replay, avoid offset resets without source reconciliation. Ensure current epoch and source version checkpoints.
4. Monitor event application/duplicate/stale results, lag, source QPS/concurrency and served freshness; preserve unresolved events and verify catch-up before resuming stale-sensitive paths.

------------------------------------------------------------------------

## 83. Runbook --- Out-of-Order Update

1. Capture source version history (including delete/recreate), event IDs/positions and cache epoch/floor/payload version.
2. Block blind writes/serving if consistency compromised; confirm monotonic source version and immutable same-version representation.
3. Apply version-aware replay or controlled authoritative rebuild; do not erase the fence to force a refill.
4. Test stale fill after applied event, duplicate/reordered events, state/payload expiry, epoch mismatch and rollback. Verify generation and freshness before restoring traffic.

------------------------------------------------------------------------

## 84. Runbook --- Broad Cache Invalidation

1. Confirm scope and owner-approved invalidation objective. Estimate workload, duplicate memory, source refill demand and retention effect.
2. Prefer exact dependency derivation or validated namespace generation; do not wildcard-delete or FLUSH.
3. For generation switch, distribute durable new epoch, block/drain old writers and reconcile source/event checkpoints. Keep retired generations bounded and inaccessible.
4. Stage rollout with source admission/coalescing and stop thresholds (freshness, latency/error, memory, source headroom); observe and stop/slow if breached.
5. Do not roll back to an old stale namespace; reconcile an approved new generation. Verify fresh eligible results and actual lifecycle/cleanup.

------------------------------------------------------------------------

# Part 35 --- Design Review Template

## 85. Cache Consistency Design

``` text
Service:
Source of truth:
Cache namespace:
Cached entity:
Source version field:
Freshness requirement:
TTL:
Invalidation trigger:
Invalidation method:
Delete or update:
Write ordering:
Event-driven:
CDC-driven:
Expected event lag:
Duplicate handling:
Out-of-order handling:
Local cache layers:
Derived cache dependencies:
Version fencing:
Read-your-writes requirement:
Failure repair:
Metrics:
Alerts:
Owner:
Runbook:
```

------------------------------------------------------------------------

# Part 36 --- Consistency Decision Matrix

## 86. Example

| Requirement | Possible design direction |
|---|---|
| Minutes of staleness allowed | Source-observation deadline + source-first invalidation |
| Fast freshness | Durable outbox/CDC with monitored commit-to-apply lag |
| Duplicate/reordered delivery | Immutable source versions, monotonic fence and verified acknowledgement |
| Stale fills after applied event unacceptable | Atomic intact-state version floor, controlled recovery |
| Many related cache keys | Dependency-aware version/generation, scoped staged cutover |
| L1 and Redis | Disconnection-safe local invalidation and same hard deadline |
| Read-your-writes | Committed session version token plus eligible hit or authoritative read |
| Strict-current requirement | Authoritative read or separately proven stronger protocol |

This is a design decision matrix, not a guarantee; document source consistency, delivered-version assumptions, TTL/retention, failover and recovery costs.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 87. Consistency Readiness

-   [ ] Source of truth documented.
-   [ ] Cache ownership documented.
-   [ ] Freshness requirement documented.
-   [ ] Source-observation hard deadline and physical retention independently verified.
-   [ ] Source-first write ordering reviewed.
-   [ ] Delete-vs-update strategy documented.
-   [ ] Invalidation failure behavior documented.
-   [ ] Stale-repopulation race reviewed.
-   [ ] Version field available where required.
-   [ ] Atomic version floor, durable monotonic version including delete/recreate, and controlled epoch recovery verified where required.
-   [ ] Fence expiry/eviction, lost/rolled-back state and delivery gap have explicit fail-closed or approved source fallback.
-   [ ] Delayed second invalidation justified if used.
-   [ ] Event invalidation is replay-safe for the approved version/epoch and checkpoint protocol.
-   [ ] Duplicate events tested.
-   [ ] Out-of-order events tested.
-   [ ] Consumer lag monitored.
-   [ ] CDC lag monitored where applicable.
-   [ ] L1/local caches included in design.
-   [ ] Derived-cache dependencies documented.
-   [ ] Broad invalidation risk reviewed.
-   [ ] Generational invalidation considered where appropriate.
-   [ ] Read-your-writes requirement documented.
-   [ ] Invalidation metrics available.
-   [ ] Stale-cache metrics available.
-   [ ] Stale-cache runbook available.
-   [ ] Invalidation-error runbook available.
-   [ ] Consumer-lag runbook available.
-   [ ] Out-of-order runbook available.
-   [ ] Broad-invalidation runbook available.

------------------------------------------------------------------------

# Knowledge Validation

## 88. Questions

You should be able to answer:

1.  Why does source-first ordering matter?
2.  Why is cache deletion often simpler than cache updating?
3.  What happens if source update succeeds but invalidation fails?
4.  How does TTL limit the impact?
5.  What is the stale-repopulation race?
6.  Why can stale data appear after successful invalidation?
7.  What is delayed double deletion trying to solve?
8.  Why is delayed double deletion not a full consistency guarantee?
9.  How can source versions improve cache correctness?
10. Why must version comparison and cache write be atomic?
11. What are the tradeoffs of versioned cache keys?
12. Why can timestamps be harder than monotonic versions?
13. What is event-driven invalidation?
14. Why can a duplicate unconditional delete remove an intervening fresh fill?
15. Why are out-of-order events more dangerous when they update values?
16. What is CDC-driven invalidation?
17. What is invalidation lag?
18. Why must local process caches participate in invalidation?
19. What are derived cache dependencies?
20. Why can broad invalidation overload the source?
21. What is generational invalidation?
22. What is bounded staleness?
23. Why does cache-aside not automatically provide strong consistency?
24. What is read-your-writes?
25. Which metrics reveal invalidation health?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 89. Lab Completion

-   [ ] Populated source and cache.
-   [ ] Updated source.
-   [ ] Observed stale cached data.
-   [ ] Invalidated exact key.
-   [ ] Verified fresh repopulation.
-   [ ] Simulated invalidation failure.
-   [ ] Tested logical payload expiry separately from state-fence lifetime in the offline model.
-   [ ] Simulated stale-repopulation race.
-   [ ] Reviewed delayed second invalidation.
-   [ ] Added source versions.
-   [ ] Tested atomic fence outcomes in offline/mock scope; live engine and rebuild pending.
-   [ ] Processed duplicate invalidation event.
-   [ ] Reviewed out-of-order event handling.
-   [ ] Reviewed CDC invalidation architecture.
-   [ ] Reviewed consumer lag.
-   [ ] Reviewed multi-level cache invalidation.
-   [ ] Reviewed derived cache dependencies.
-   [ ] Reviewed broad invalidation.
-   [ ] Reviewed generational invalidation.
-   [ ] Reviewed all ten failure scenarios; offline/model and live evidence distinguished.
-   [ ] Live endpoint/engine/TLS and exact-key cleanup independently verified (pending).
-   [ ] Reviewed all production runbooks.

------------------------------------------------------------------------

# 90. Lab Cleanup

The offline model and Lua-mock tests do not contact a cluster. The optional live lab cleans only its exact confirmed SET NX-created key using UNLINK and verifies EXISTS = 0. If bootstrap reply is ambiguous, do not guess ownership; stop and isolate the disposable database for verification. Already-expired confirmed keys count as absent. Do not SCAN for deletion, use wildcard keys, FLUSHDB or FLUSHALL. No production state-key deletion is authorized by the lab; retiring a real fence requires controlled generation reconciliation. A killed lab process leaves bounded state TTL, but the owner must verify isolation and retire the disposable database normally.

------------------------------------------------------------------------

# 91. Key Takeaways

1.  Cache invalidation is a distributed consistency problem, not merely
    a Redis command.
2.  Source-first ordering prevents Redis from becoming the authority for
    an uncommitted write.
3.  Deleting cache entries is often easier to reason about than
    dual-writing values.
4.  Every source/cache ordering has a failure window.
5.  Source-observation-based hard deadlines limit eligible data age; delivery and physical retention are separate.
6.  Concurrent readers can repopulate stale data after a correct
    invalidation.
7.  Delayed second invalidation can reduce a specific race but does not
    guarantee strong consistency.
8.  An intact atomic version floor rejects older fills after the event or newer observation is applied; missing/rolled-back state requires controlled recovery.
9.  Event-driven invalidation must handle duplicates, ordering, lag, and
    replay.
10. Version-aware no-op handling preserves newer values; unconditional replayed deletion may remove fresh fills.
11. CDC can centralize invalidation across multiple source writers.
12. Consumer/CDC lag is a cache-freshness metric.
13. Local L1 caches and derived caches must be included in the
    consistency model.
14. Broad invalidation can create a source-system incident.
15. Production cache consistency must be defined using explicit
    freshness requirements and observable failure bounds.

------------------------------------------------------------------------

# 92. References

**Official references** (consult the actual engine/client/source/connector versions):

- [Redis cache-aside](https://redis.io/docs/latest/develop/use-cases/cache-aside/)
- [SET (NX/XX/KEEPTTL)](https://redis.io/docs/latest/commands/set/)
- [GET](https://redis.io/docs/latest/commands/get/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [PTTL](https://redis.io/docs/latest/commands/pttl/)
- [TIME](https://redis.io/docs/latest/commands/time/)
- [EVAL](https://redis.io/docs/latest/commands/eval/)
- [Lua scripting atomicity](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [Redis Lua API](https://redis.io/docs/latest/develop/programmability/lua-api/)
- [Multi-key and script routing](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Redis transactions](https://redis.io/docs/latest/develop/using-commands/transactions/)
- [Client-side caching and invalidation](https://redis.io/docs/latest/develop/reference/client-side-caching/)
- [Keyspace notifications and Pub/Sub limits](https://redis.io/docs/latest/develop/pubsub/keyspace-notifications/)
- [Redis eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- [Redis replication and failover](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [redis-py production retry configuration](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [Debezium outbox event router](https://debezium.io/documentation/reference/transformations/outbox-event-router.html)
- [Debezium PostgreSQL connector](https://debezium.io/documentation/reference/3.5/connectors/postgresql.html)
- [Debezium delivery guarantees and exactly-once configuration](https://debezium.io/documentation/reference/stable/configuration/eos.html)

**Validation boundary:** static/documentation review, executable offline Python model, Lua 5.4 mock Redis API tests and mock live-wrapper tests. No live Redis Software engine/redis-py/TLS/ACL execution, CDC/broker, real authoritative transaction, failover/restore, control-plane generation rebuild or production-scale load test. The fenced primitive demonstrates only monotonic applied-version protection in an intact epoch; it is not a deployable cross-system consistency solution. Live acceptance remains pending.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 14 --- Write-Through, Write-Behind & Read-Through Patterns](14-write-through-write-behind-read-through-patterns.md)**

Chapter 14 will compare caching models and cover:

-   read-through
-   write-through
-   write-behind/write-back
-   source/cache ownership
-   synchronous vs asynchronous writes
-   durability boundaries
-   write queues
-   ordering
-   retries
-   duplicate writes
-   failure recovery
-   data-loss windows
-   consistency tradeoffs
-   hands-on simulations
-   production pattern-selection guidance
