# Chapter 14 — Write-Through, Write-Behind & Read-Through Patterns

[← Previous · 13](13-cache-updates-invalidation-consistency.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 15 →](15-cache-stampede-thundering-herd-source-protection.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 2 — Caching & Application Engineering\
**Level:** Intermediate → Production Cache Engineering\
**Prerequisites:** [Chapter 02 — secure connections](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 11 — TTL and freshness](11-ttl-expiration-cache-freshness-engineering.md), [Chapter 12 — cache-aside](12-cache-aside-pattern.md), [Chapter 13 — invalidation and consistency](13-cache-updates-invalidation-consistency.md).\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Pattern comparison, synchronous and asynchronous write
simulations, queue behavior, ordering, duplicate handling, failure
injection, durability analysis, recovery, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Cache-aside is not the only caching architecture.

Production systems may also use:

``` text
read-through
write-through
write-behind / write-back
```

These patterns differ in:

``` text
who owns source access
when the source is updated
what the application considers success
where durability begins
how failures are recovered
how much consistency complexity exists
```

The names are simple.

The production consequences are not.

By the end, you should be able to:

-   Compare cache-aside, read-through, write-through, and write-behind.
-   Draw the request path for each pattern.
-   Explain synchronous and asynchronous write behavior.
-   Identify the durability boundary.
-   Explain acknowledgement risk.
-   Design write-behind queues.
-   Handle duplicate work.
-   Preserve write ordering where required.
-   Understand backpressure.
-   Define retry and dead-letter behavior.
-   Detect queue/backlog growth.
-   Recover from cache, worker, source, and queue failures.
-   Select a caching pattern based on workload requirements.

------------------------------------------------------------------------

# 2. Pattern Overview

| Pattern | Who handles read miss? | Write acknowledgement |
|---|---|---|
| Cache-aside | Application | Source commit, with cache maintenance according to contract |
| Read-through | Cache provider/loader abstraction | Separate chosen write strategy |
| Write-through | Provider or data-access layer | Authoritative commit and explicitly defined synchronous cache outcome |
| Write-behind (write-back) | Separate chosen read strategy | Accepted at a defined asynchronous handoff; source commit is later |

These labels describe application architectures, not automatic Redis data-plane features. Read-through and write-through can be combined. Write-behind is not simply an asynchronously updated cache: after accepting a business operation, the handoff becomes a durability responsibility. For critical clinical, financial, consent or audit records, do not acknowledge asynchronous acceptance as final committed business success. Prefer the authoritative transaction unless an alternative's loss, ordering, visibility and recovery contracts are approved.

**Scope:** standard Redis Software (Redis Enterprise) database via verified write endpoint; stand-alone or proprietary sharded proxy. Streams command examples are explanatory unless in the isolated live lab. The live lab targets Redis engine 7.0+ and approved redis-py 5.2+ APIs; XAUTOCLAIM was introduced in 6.2 and its deleted-ID reply element in 7.0; redis.acl_check_cmd in 7.0. Verify actual platform/version, ACL and TLS. Active-Active, replica reads, OSS Cluster API, failover, persistence and cluster-wide routing require separate validated design.

------------------------------------------------------------------------

# Part 1 --- Cache-Aside Review

## 3. Cache-Aside

``` text
Application
   |
   v
Redis
   |
 miss
   |
   v
Application
   |
   v
Source
```

The application explicitly owns:

``` text
Redis lookup
source fallback
cache population
invalidation
```

This was covered in Chapters 12 and 13.

------------------------------------------------------------------------

# Part 2 --- Read-Through

## 4. Concept

In read-through, the application asks a cache abstraction for data.

Conceptually:

``` text
Application
    |
    v
Cache / Data Access Layer
    |
    +---- hit ----> Return
    |
    +---- miss
           |
           v
        Source
           |
           v
        Populate
           |
           v
         Return
```

The source-loading logic is encapsulated behind the cache/data-access
layer.

------------------------------------------------------------------------

## 5. Cache-Aside vs Read-Through

Cache-aside:

``` text
application code explicitly handles miss
```

Read-through:

``` text
cache abstraction/provider handles miss loading
```

From the caller's perspective:

``` text
get(key)
```

may hide source access.

------------------------------------------------------------------------

## 6. Important Redis Clarification

Redis GET by itself does not invoke a PostgreSQL/MongoDB/API loader or an external transaction. A cache provider, application repository, or separately installed integration can implement the pattern; client-side caching is a different local optimization. Review the provider's actual version, source loading, write-through/write-behind semantics, timeouts, failure and acknowledgement behavior. Never assume a Redis command automatically updates another datastore.

------------------------------------------------------------------------

# Part 3 --- Read-Through Advantages

## 7. Benefits

``` text
centralized read logic
consistent TTL behavior
less repeated application code
standardized metrics
standardized serialization
```

Multiple callers can share the same caching abstraction.

------------------------------------------------------------------------

## 8. Risks

Loader abstraction does not eliminate source pressure or security obligations. Validate caller authorization and tenant/representation scope before lookup; distinguish cache hit, negative hit, miss, invalid data and transport/error. Bound source concurrency and rate across the fleet, use coalescing, source-driver timeouts, circuit breakers, and hard observation deadlines (Chapters 11–12). An error must not become an authoritative missing record. The sample below runs only sequentially with a local synthetic source; do not deploy it as a general network loader.

------------------------------------------------------------------------

# Part 4 --- Read-Through Flow

## 9. Hit

``` text
Application
   |
   v
Cache Provider
   |
 Redis hit
   |
   v
Return
```

------------------------------------------------------------------------

## 10. Miss

A provider handles authorized/scoped lookup, verifies schema/version and observation deadline, coalesces where appropriate, admits a source read only within capacity, validates the authoritative response, writes an eligible TTL-bound representation and returns it. On cache errors, use an approved fallback budget or fail closed; on source errors, do not cache a fabricated not-found. Check hard freshness at response and account for upstream lag. The caller delegates the workflow, not the business-policy decision.

------------------------------------------------------------------------

# Part 5 --- Write-Through

## 11. Concept

Write-through synchronously persists to the authoritative store and coordinates cache maintenance in the caller's write path. Different providers define success differently; distinguish source commit from cache refresh or invalidation. A source-first write followed by cache invalidation is commonly cache-aside with synchronous maintenance; it shares the same partial-failure window but does not necessarily refresh the cache. No Redis command makes separate database/cache systems one transaction.

------------------------------------------------------------------------

## 12. Success Semantics

Define explicit result states. COMMITTED means the authoritative source transaction completed under its approved durability contract; COMMITTED_CACHE_REFRESHED means cache maintenance was confirmed afterward; COMMITTED_CACHE_REPAIR_PENDING means source committed but cache repair is outstanding. ACCEPTED is not COMMITTED. REJECTED means no admission/commit under known outcome; UNKNOWN means reconcile operation ID before retrying. A client timeout after dispatch is not proof of failure. The source receipt and cache-work intent should be persisted with the source mutation; do not return misleading generic failure for a known source commit or duplicate the business effect on retry.

------------------------------------------------------------------------

# Part 6 --- Write-Through Ordering

## 13. Source First

Commit the business operation and durable idempotency receipt plus cache-maintenance intent in the same source transaction. Then synchronously refresh/invalidate the approved representation and acknowledge maintenance separately. Return the actual committed outcome with cache-repair status; retry repair via bounded durable outbox processing. Use version-aware refresh/invalidation, original observation deadline and current-source read when appropriate. A delayed cache update can still publish an old value; Chapter 13's consistency protocol or authoritative read is needed for strict-current semantics.

------------------------------------------------------------------------

## 14. Cache First

Dangerous when Redis is not the authority:

``` text
1. Update Redis.
2. Source write fails.
```

Now:

``` text
cache contains data that never committed
```

Do not confuse fast cache acknowledgement with durable business success.

------------------------------------------------------------------------

# Part 7 --- Write-Through Failure Matrix

## 15. Source Failure

A confirmed source rollback means no committed new business state; do not publish it as committed cache data. A timeout/connection loss during COMMIT may mean the transaction succeeded: query the durable receipt by scoped idempotency key, reconcile unknown state and retry only with the same operation identity/body. Never infer rollback solely from an exception.

------------------------------------------------------------------------

## 16. Cache Failure After Source Commit

If source commit is known but cache refresh/invalidation fails, the source remains authoritative. Return a distinct committed-but-repair-pending result (or equivalent explicit API contract), alert, and replay a durable cache-work intent under a safe version-aware protocol. Do not undo the source commit or retry the business mutation under a new operation ID. Until repaired, enforce the hard freshness deadline, committed version token, source capacity, and fail-closed policy. The local example records the repair intent in the same SQLite transaction.

------------------------------------------------------------------------

# Part 8 --- Write-Through Advantages

## 17. Benefits

Potential benefits: consistent provider API, fewer post-write misses when refresh succeeds, centralized maintenance and documented outcome. Freshness is not automatic: source/cache failures, concurrent fills, replica lag and stale L1 copies still matter. Read-your-writes requires an eligible version at least the caller's committed version or an authoritative read with the required consistency level.

------------------------------------------------------------------------

## 18. Costs

``` text
write latency includes source latency
cache/source synchronization complexity
partial-failure handling
more dependency coupling
```

------------------------------------------------------------------------

# Part 9 --- Write-Behind / Write-Back

## 19. Concept

Write-behind decouples acceptance from source commit. A write API accepts a validated, scoped operation at an approved durable handoff; workers persist it asynchronously. Return an operation receipt such as ACCEPTED with an operation ID; expose eventual APPLIED/COMMITTED, SUPERSEDED where semantically permitted, QUARANTINED/UNRESOLVED or REJECTED outcomes. Do not call accepted operations committed. A speculative cache value is pending state, not the latest source-confirmed state. If the handoff is volatile cache memory, crash or eviction can lose accepted data.

------------------------------------------------------------------------

# Part 10 --- Durability Boundary

## 20. Critical Question

Separate the client-side acceptance event from the durability boundaries:

| Boundary | What it actually means |
|---|---|
| Process memory/cache command reply | Buffer wrote/accepted; may be volatile or lost |
| Redis configured persistence + replication | Durability depends on exact fsync, HA, failure domains and recovery behavior |
| Durable queue publisher confirmation | Queue stores intent under its specified replication/retention contract; not source commit |
| Source transaction receipt | Source mutation and idempotency ledger committed under its durability policy |

Redis Software supports database persistence options (AOF fsync policies or snapshots) and replication. Verify the deployed settings, restore point and failure scenarios; do not assume default behavior or zero RPO. WAIT, when supported, counts replicas acknowledging prior writes on that connection; it is not a strong consistency or disk-fsync guarantee. WAITAOF (introduced in Redis 7.2) can wait for AOF fsync acknowledgements where supported/configured, but does not make Redis strongly consistent or guarantee lossless failover. Verify Redis Software compatibility and actual acknowledgement counts, use bounded timeout and handle insufficient acknowledgements/ambiguity. Do not apply these commands in a generic production tutorial without tested topology and policy.

------------------------------------------------------------------------

## 21. Acknowledgement Risk

A successful queue publish can still be ambiguous to the producer when the reply is lost. Use a stable scoped operation ID across retries and reconcile durable receipt/status. Define what counts as accepted, when the producer may stop retrying, how long receipts remain and whether users can query eventual status. RDB snapshots can lose writes after the last recoverable snapshot; asynchronous replication/failover and AOF policy can also permit loss. A cache eviction/expiry policy must never silently discard outstanding business intents. Separate serving cache and queue durability/lifecycle where needed.

------------------------------------------------------------------------

# Part 11 --- Write-Behind Architecture

## 22. Safer Conceptual Design

Validated request → durable queue admission/producer confirmation → ACCEPTED receipt → worker consumes → source transaction (effect + idempotency receipt + cache-maintenance intent) → known committed or explicit superseded outcome → queue acknowledgement → status/reconciliation. Cache display of pending data is a separate policy.

Choose an independently validated durable queue/source system with replication, storage, retention and recovery appropriate to RPO/RTO. Do not use the same evictable cache as the only accepted-write record. Define queue admission, producer idempotency, publisher confirmation, consumer offset/ack, partial failure, retry/dead-letter, source version allocation and operation status. The local SQLite example demonstrates ordering, not a production broker or HA guarantee.

------------------------------------------------------------------------

# Part 12 --- Write Queue

## 23. Queue Record

Example synthetic immutable replacement intent:

```json
{
  "tenant": "tenant01",
  "entity": "opaque01",
  "operation_id": "op-synthetic-42",
  "version": 42,
  "operation_type": "replace_status_snapshot",
  "status": "inactive"
}
```

Validate schema, tenant/entity authorization, operation type, source-assigned ordering/version and stable operation ID. Route by scoped aggregate identity. Include trusted acceptance time and schema/version in a real envelope; store payload/digest canonically for conflict detection. Sensitive data is not appropriate in logs; encrypt and apply retention/least privilege to queue content. The lab uses a restricted synthetic status snapshot and positive signed-64-bit integer versions (Python/SQLite); JSON numbers can lose precision in some clients, so use an exact string/decimal format where required. Do not treat arbitrary caller-assigned versions as source authority.

------------------------------------------------------------------------

# Part 13 --- Idempotency

## 24. Duplicate Delivery

At-least-once processing includes the source commit → queue ack gap. A crash, lost response, claim or consumer restart can deliver an already-committed intent. Queue entry IDs are transport identities, not necessarily business operation IDs. Include stable scoped idempotency keys, associate them with canonical request body, and keep receipts long enough for retries/replay. Same ID/different body is a conflict, not a duplicate. Apply the effect and receipt atomically in the authoritative transaction; recording the receipt separately can lose an effect or apply it twice.

------------------------------------------------------------------------

## 25. Operation ID

Use a unique constraint on (tenant, operation_id) or a reviewed equivalent. An atomic source transaction checks receipt, validates identical immutable request body, applies allowed effect under source ordering, then persists outcome/receipt and related outbox intent. A repeated identical request returns the stored outcome; different body under same identity is quarantined/rejected. If source commit is uncertain, look up the receipt with an authoritative read before retry. Never remove the receipt before every supported replay horizon without an approved alternative. Outside-source effects need their own idempotent handoff; this model does not prove exactly-once external side effects.

------------------------------------------------------------------------

# Part 14 --- Why Idempotency Matters

## 26. Non-Idempotent Example

An increment of 100 units retried twice can produce +200; a full replacement snapshot may be semantically superseded by a newer snapshot. Even SET status is not automatically idempotent when it triggers notifications, audit transitions or other side effects. Separate full replacement from ordered commands/patches/deltas, and persist a transactional idempotency receipt. Do not use a stale-version filter to skip financial, clinical or workflow operations that must each occur.

------------------------------------------------------------------------

# Part 15 --- Ordering

## 27. Entity Updates

An old V41 full snapshot arriving after V42 may regress state if blindly written. Enforce source-side concurrency/version rules atomically with the effect and receipt, across all writers. For full replacement snapshots whose contract explicitly allows supersession, V41 can be recorded SUPERSEDED (not applied). For ordered transitions/deltas, skipping V41 can lose a required effect: require exact next version/expected predecessor, detect gaps and stop/reconcile. Version conflicts and delete/recreation lifetime must be defined.

------------------------------------------------------------------------

## 28. Version Check

The source-side check must be in the same transaction or atomic compare-and-set as the mutation and idempotency receipt. An application read-then-write check across transactions races. Exact duplicate operation ID/body returns the prior durable result; a new operation using the same current version is a conflict; an older full replacement is superseded only under explicit semantics. For non-idempotent sequential operations, reject/buffer gaps and never silently drop stale work. Use authoritative monotonic versions including deletes/recreates; the local demo assumes externally allocated versions and only replacement snapshots.

------------------------------------------------------------------------

# Part 16 --- Partitioning

## 29. Preserve Per-Entity Order

Partition by stable tenant + aggregate/entity identity; this gives order within the relevant broker partition when correctly configured, not global order. Concurrent workers, retries, claims, repartitioning, source-side external writers and poison records can still cause reordering. Protect source with atomic version/receipt checks; preserve strict predecessor semantics where each transition matters. Redis Stream consumer groups distribute entries but do not guarantee source commit order among consumers. The teaching worker is explicitly single sequential, not a partitioned or leased multi-worker implementation.

------------------------------------------------------------------------

# Part 17 --- Queue Backlog

## 30. Backlog

For constant admitted arrival 20,000/s and **completed, source-confirmed terminal** processing 15,000/s, unresolved work grows 5,000/s, about 18 million operations over one hour, assuming no failures, no initial backlog, no retries/duplicates and stable rates. At 1 KiB per operation, payload alone would be about 17.2 GiB plus stream/PEL or broker metadata, indexes, receipts, replicas, fragmentation/storage overhead and safety reserve. Measure bytes as well as counts; queue acknowledgements must not hide quarantined/unknown operations. Backlog is a capacity and correctness concern.

------------------------------------------------------------------------

# Part 18 --- Queue Lag

## 31. Lag

Measure accepted rate, applied/superseded/rejected/unknown/quarantined outcomes, unresolved count and bytes, oldest uncompleted acceptance age by partition, source commit latency and commit-to-ack time. For Streams, XLEN is retained entry count (including acknowledged entries), XPENDING measures delivered-but-unacknowledged entries, and group lag/offset position tracks undelivered work where available; none alone equals total business backlog. Use the durable acceptance ledger and source receipts for end-to-end reconciliation. Broker offset lag is not an age measure.

------------------------------------------------------------------------

# Part 19 --- Backpressure

## 32. When Workers Cannot Keep Up

Set hard admission thresholds before capacity exhaustion: pending/quarantined count, bytes, oldest unresolved age, source rate/concurrency, disk/memory and retention runway. Check and reserve admission atomically where required; duplicate retries should return the existing receipt rather than consume capacity. Reject/degrade before accepting work that cannot be safely persisted within contract. Include observed future traffic and replay load, not just current backlog. Scale workers only inside tested downstream headroom. A queue cannot solve sustained arrival > completion capacity. The demo's count/age gate is not a physical disk quota or a fleet-wide broker admission algorithm.

------------------------------------------------------------------------

# Part 20 --- Batching

## 33. Benefit

Write-behind can combine many writes:

``` text
100 individual source writes
```

into a more efficient batch.

This can improve:

``` text
throughput
connection use
transaction overhead
```

------------------------------------------------------------------------

## 34. Cost

Batching increases time before commit and failure blast radius. Define transaction boundaries, maximum count/bytes/dwell time, partial-batch outcomes and exact acknowledgements only for confirmed individual effects. A failed transaction cannot be acknowledged merely because some commands executed. For an ambiguous partial result, reconcile receipts before replay. Preserve required order and use bounded retry/rate limits.

------------------------------------------------------------------------

# Part 21 --- Coalescing

## 35. Multiple Updates to Same Entity

Coalescing older full snapshots into a newer one is allowed only if business owners approve supersession, all observations are comparable under the same entity/version, and there is a durable terminal record for each accepted operation. Never coalesce increments, payments, audit events, clinical transitions, notifications or ordered patches merely because a later operation exists. Document what APPLIED versus SUPERSEDED means; coalescing must not hide lost required side effects.

------------------------------------------------------------------------

# Part 22 --- Write-Behind and Redis Streams

## 36. Redis Streams Concept

Redis Streams stores append-oriented entries and supports consumer groups with delivery/pending tracking. XADD returns an entry ID; it does not prove a source commit, disk durability or a zero-loss handoff. Use a business operation ID/body independent of the transport ID because producer retries can append duplicate logical intents. Configure a queue-specific non-evicting retention and capacity policy; no blanket expiry or MAXLEN trimming of unresolved work. RPO depends on Redis Software persistence, replication, backups, restore, topology and producer confirmation. Stream entries and PEL/cursor state can be lost or become inconsistent with the source after failover/restore; reconcile against durable acceptance and source receipts.

The following are syntax illustrations in a dedicated lab only; the controlled script in Sections 71–73 creates its own stream.

------------------------------------------------------------------------

# Part 23 --- Stream Consumer

## 37. Conceptual Group

Consumer group start positions matter. If an entry was already appended and the group should process the existing history, create at 0-0:

```redis
XGROUP CREATE <approved-lab-stream> writers 0-0
XREADGROUP GROUP writers worker-a COUNT 1 STREAMS <approved-lab-stream> >
```

A start ID of $ deliberately begins after the last existing ID, skipping earlier messages for that group. MKSTREAM can create an empty stream; do not use it to mutate an unknown shared key. The > selector delivers new-to-group entries, not the current consumer's pending history; use the documented pending/claim path for recovery. BLOCK with a finite millisecond wait is optional; no indefinite waits in the demonstration. Avoid NOACK if source completion must be tracked. Verify engine/proxy/client support and do not paste placeholders into production.

------------------------------------------------------------------------

# Part 24 --- Acknowledge Only After Source Success

## 38. Worker Rule

The worker reads an entry, validates immutable body and scope, commits the source effect plus durable receipt (and cache-maintenance intent), then acknowledges only a known applied or explicitly permitted superseded/duplicate outcome. XACK removes the entry from the group's pending entries list (PEL); it does **not** delete its stream payload or prove business commit. Zero means no matching pending ID was acknowledged at execution, not that the source committed. A lost ACK is ambiguous; reconcile pending state and authoritative receipt before replay. Do not ACK an uncertain, invalid, or unpersisted intent. If moving to a DLQ/quarantine, durable transfer and unresolved business status must be confirmed before transport ACK according to approved contract.

------------------------------------------------------------------------

# Part 25 --- Pending Messages

## 39. Worker Crash

Inspect pending entries with XPENDING (summary and bounded extended ranges). A consumer can revisit its own pending entries with XREADGROUP and an explicit historical ID. XAUTOCLAIM (6.2+) claims sufficiently idle pending entries; iterate its returned cursor with a finite budget, and choose min-idle-time longer than normal processing and timeout/lease budget. A claim is not an exclusive business lock: the original worker may still execute, so source receipts and atomic ordering remain necessary. Redis 7+ returns an extra array of deleted IDs whose stream entries no longer exist; these indicate missing payload/reconciliation risk, not successes. Trimming or XDEL can remove pending payloads; XACK does not trim. Retain payloads across every required group's progress and approved replay horizon before controlled, version-compatible trimming. Never trim merely because XLEN is large or delete consumers/groups with unresolved entries.

------------------------------------------------------------------------

# Part 26 --- Dead-Letter Handling

## 40. Poison Write

Permanent/poison/conflict or exhausted-retry records require durable quarantine: immutable intent, scoped opaque operation ID, reason code, attempt count, accepted time, owner and remediation status. Do not mark QUARANTINED as source committed. Preserve unresolved records until owner reconciliation; do not silently skip required predecessor operations or acknowledge transport before a separately durable handoff. Use scoped access and no raw sensitive payload in logs. The demo retains a quarantined queue head and blocks further processing, intentionally conservative; production may isolate a partition/entity with durable review and fairness controls.

------------------------------------------------------------------------

# Part 27 --- Retry Strategy

## 41. Transient Failure

Bound retries by attempts, elapsed age, source admission and backoff with jitter; avoid nested retry amplification. Source timeouts/connection errors may be ambiguous commit outcomes. Query idempotency receipt and use the identical operation body/ID; don't invent a new ID or mark success on assumption. A failed ack can redeliver a committed effect. If the retry budget is exhausted, retain as unresolved/quarantined for operator reconciliation, not silent deletion. The local model executes one attempt per explicit call and does not implement a scheduler.

------------------------------------------------------------------------

## 42. Permanent Failure

Classify fatal identity/body conflicts, invalid schema, unauthorized scope, violated ordering or constraints separately from transient transport errors. Do not retry indefinitely, suppress them as ordinary misses or acknowledge as source success. A missing entity may be a gap, deletion, or permanent failure depending on contract. Preserve evidence and apply owner-approved remediation; never fabricate a replacement source version.

------------------------------------------------------------------------

# Part 28 --- Read-After-Write

## 43. Write-Through

A source commit plus synchronous cache refresh does not by itself guarantee read-your-writes: old fill, stale replica, L1, cache-repair failure and concurrent writer can disagree. Return the committed version token; accept only eligible reads at least that version within the correct scope or query authoritative source at required consistency. A committed-but-cache-repair-pending outcome remains committed; do not report a business rollback. Chapter 13 describes remaining consistency risks.

------------------------------------------------------------------------

## 44. Write-Behind

ACCEPTED is not a source version and may be unresolved for an extended outage. An immediate source read may still be old. Expose operation-status lookup and distinguish pending/speculative display from committed state; read-your-writes after acceptance would require a durable pending-state protocol and clearly defined business semantics, not merely reading Redis. For strict committed-state or safety decisions, wait for verified source receipt or use an approved authoritative path.

------------------------------------------------------------------------

# Part 29 --- Cache as Temporary Authority

## 45. Write-Behind Implication

A write-behind queue may contain a newer **intent**, not a committed authoritative state. A cached pending representation can be evicted, expire or be lost; it must not become the only copy of an accepted business operation. Distinguish source state, accepted intent, applied receipt and cache representation in incident procedures. Preserve the durable queue/acceptance ledger across failover and never fix a cache outage by deleting pending writes.

------------------------------------------------------------------------

# Part 30 --- Source Outage

## 46. Write-Through During Source Outage

Write-through cannot claim committed success when the source is down or commit outcome is unknown. Reject/return controlled unavailable or reconcile by operation ID. Do not automatically switch to write-behind acceptance unless that is a separately approved interface and durability contract; changing acknowledgement semantics in an outage can violate business requirements.

------------------------------------------------------------------------

## 47. Write-Behind During Source Outage

A write-behind API can accept new intents only while tested durable handoff, retention, unresolved-age/byte quotas and business lag remain healthy. Stop admission before exhaustion or an approved lag limit; confirm producer receipt semantics and protect storage. Workers use bounded attempts and backoff. Communicate accepted-versus-committed status and unresolved counts; no source persistence is implied during outage.

------------------------------------------------------------------------

# Part 31 --- Recovery Rate

## 48. Catch-Up Capacity

For 10 million unresolved operations, incoming admitted rate 10,000/s and actual source-confirmed completion 12,000/s, net drain is 2,000/s. Estimated drain = 5,000 seconds = 83 min 20 s, assuming constant rates, no retry overhead/duplicates, no new quarantine and sufficient source/queue capacity. If processing <= incoming, existing backlog cannot drain; below incoming it grows. Use measured sustainable source rate, partition skew, retries, read traffic and RTO. Throttle admissions/replay to keep source within capacity even if this lengthens recovery.

------------------------------------------------------------------------

# Part 32 --- Avoid Recovery Storm

## 49. Source Just Recovered

Do not instantly unleash unlimited workers.

Potential result:

``` text
source fails again
```

Use controlled ramp-up:

``` text
rate limits
batch limits
adaptive concurrency
source latency/error feedback
```

------------------------------------------------------------------------

# Part 33 --- Data Loss Window

## 50. RPO Question

RPO asks how much accepted business work can be lost for defined failures, not simply how much cache state can be rebuilt. Reconcile accepted producer receipts, durable queue entries, source receipts and unresolved/quarantine to estimate actual loss, including uncertain producer acknowledgements. Specify tolerated outcomes for process crash, host/disk/zone failure, failover/restore, retention/trim, access loss and operator error. AOF or WAIT/WAITAOF may reduce specific risk but cannot establish a universal zero-RPO promise. Run actual recovery tests and document verified RPO/RTO.

------------------------------------------------------------------------

# Part 34 --- Failure Domains

## 51. Avoid Shared Fate

Separate serving-cache eviction/memory/TTL lifecycle from accepted-write ledger/queue. Choose independent failure domains and durable replication/storage appropriate to business RPO. Define broker/queue/source backup consistency, restoration order, checkpoint reconciliation and failure containment; a restored older queue may replay source effects and a restored source may lack receipts previously acknowledged. Do not restart unrestricted consumers before reconciling both sides.

------------------------------------------------------------------------

# Part 35 --- Read-Through + Write-Through

## 52. Combined Abstraction

Some architectures provide:

``` text
get -> read-through
put -> write-through
```

Application sees:

``` text
repository.get(id)
repository.put(entity)
```

while the repository/cache layer handles source/cache coordination.

This can simplify application code but centralizes correctness
responsibility in the abstraction.

------------------------------------------------------------------------

# Part 36 --- Read-Through + Write-Behind

## 53. Combined Model

Read-through plus write-behind needs explicit rules for reads while an operation is ACCEPTED but not committed. The provider must distinguish pending display from source-confirmed state, reconcile queue/receipt/version and preserve intent durably even if serving cache is rebuilt. A naive read-through miss can reload older source data and hide accepted pending writes; an old source snapshot must not overwrite pending state under the chosen contract. This chapter's teaching lab deliberately does not serve speculative values from the queue.

------------------------------------------------------------------------

# Part 37 --- Pattern Selection

## 54. Cache-Aside

Prefer when:

``` text
read-heavy
simple model desired
application can own caching
bounded staleness acceptable
```

------------------------------------------------------------------------

## 55. Read-Through

Prefer when:

``` text
central cache abstraction desired
multiple callers should share loader logic
framework/provider supports it well
```

------------------------------------------------------------------------

## 56. Write-Through

Prefer when:

``` text
source must be committed before success
fresh cache after writes is useful
synchronous source latency acceptable
```

------------------------------------------------------------------------

## 57. Write-Behind

Consider write-behind only for workloads whose business owners accept asynchronous status, bounded persistence lag, explicitly tested RPO/RTO and retry/ordering semantics. Use durable handoff independent of an evictable cache, queue sizing and admission, atomic source idempotency, replay and reconciliation. Avoid asynchronous acceptance for critical writes unless independently approved; a simpler authoritative transaction can be safer. Latency alone is not a reason to change durability.

------------------------------------------------------------------------

# Part 38 --- Hands-On Read-Through Lab

## 58. Simulated Source

**Offline executable lab first.** Python 3.10+ standard library only. The simulation uses two separate local SQLite files (source and accepted-intent queue) plus a small in-process synthetic cache, created under a private temporary directory. SQLite transactions use rollback journal and synchronous FULL; this exercises local commit/rollback, close/reopen and replay without a network. It does not simulate actual power-loss durability, distributed storage/replication, Redis persistence or broker failover.

The source owns immutable operation receipts and transactional cache-work intents. The lab accepts only full synthetic status replacements with monotonically ordered versions, not deltas or business workflow actions. Authorization/real version assignment, persistence at fleet scale, source-driver timeout, wall clock synchronization, concurrent workers/leases, schema migration, receipt retention and production rate-limiting are outside this sequential example. Do not use real patient/customer data or deploy this code as a production queue.

------------------------------------------------------------------------

## 59. Read-Through Wrapper

Save as `pattern_lab.py`. Queue admission is transactional; accepted and quarantined rows count against the pending/age budget. A worker selects rather than removes the head; source effect, receipt and cache repair intent share one local transaction. Only a recognized source receipt completes the queue row. On conflict, exhausted attempts or unknown outcome, retain unresolved work; the teaching single worker stops at a quarantined head. It does not implement automatic retry, multi-worker claiming or a physical disk limit. Rows are intentionally retained for evidence/replay in this short-lived lab; production must budget storage and define a durable retention/archival policy.

```python
"""Sequential local SQLite teaching model, not a production broker or Redis."""
import json
import re
import sqlite3
import tempfile
import time
from contextlib import contextmanager
from dataclasses import dataclass, asdict
from pathlib import Path

class Conflict(Exception): pass
class Backpressure(Exception): pass
class SourceUnavailable(Exception): pass
class CacheUnavailable(Exception): pass
class SimulatedCrash(Exception): pass

def require(ok, label):
    if not ok:
        raise RuntimeError("lab check failed: " + label)

def now_ms():
    return time.time_ns() // 1_000_000

def opaque(s):
    if not isinstance(s, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", s):
        raise ValueError("invalid synthetic identifier")
    return s

@dataclass(frozen=True)
class Operation:
    tenant: str
    entity: str
    operation_id: str
    version: int
    status: str

    def __post_init__(self):
        for value in (self.tenant, self.entity, self.operation_id):
            opaque(value)
        if type(self.version) is not int or not 1 <= self.version <= 2**63-1:
            raise ValueError("invalid monotonic source version")
        if self.status not in ("active", "pending", "inactive"):
            raise ValueError("invalid synthetic status")

    def body(self):
        return json.dumps(asdict(self), sort_keys=True, separators=(",", ":"))

@dataclass(frozen=True)
class Receipt:
    body: str
    outcome: str
    replayed: bool

def connect(path):
    db = sqlite3.connect(path, timeout=1, isolation_level=None)
    db.execute("PRAGMA journal_mode=DELETE")
    db.execute("PRAGMA synchronous=FULL")
    return db

@contextmanager
def transaction(db):
    db.execute("BEGIN IMMEDIATE")
    try:
        yield
        db.execute("COMMIT")
    except BaseException:
        if db.in_transaction:
            db.execute("ROLLBACK")
        raise

class Source:
    def __init__(self, path):
        self.db = connect(path)
        self.down = False
        self.reads = 0
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS entity (
          tenant TEXT, entity TEXT, version INTEGER NOT NULL, status TEXT NOT NULL,
          PRIMARY KEY (tenant, entity));
        CREATE TABLE IF NOT EXISTS receipt (
          tenant TEXT, operation_id TEXT, body TEXT NOT NULL, outcome TEXT NOT NULL,
          PRIMARY KEY (tenant, operation_id));
        CREATE TABLE IF NOT EXISTS cache_work (
          tenant TEXT, operation_id TEXT, entity TEXT NOT NULL, version INTEGER NOT NULL,
          pending INTEGER NOT NULL,
          PRIMARY KEY (tenant, operation_id));
        """)

    def read(self, tenant, entity):
        if self.down:
            raise SourceUnavailable("simulated source unavailable")
        self.reads += 1
        row = self.db.execute(
            "SELECT version,status FROM entity WHERE tenant=? AND entity=?",
            (opaque(tenant), opaque(entity))).fetchone()
        return tuple(row) if row is not None else None

    def apply(self, op, *, fail_before_commit=False):
        if self.down:
            raise SourceUnavailable("simulated source unavailable")
        body = op.body()
        with transaction(self.db):
            old = self.db.execute(
                "SELECT body,outcome FROM receipt WHERE tenant=? AND operation_id=?",
                (op.tenant, op.operation_id)).fetchone()
            if old:
                if old[0] != body:
                    raise Conflict("operation ID reused with a different body")
                return Receipt(old[0], old[1], True)
            state = self.db.execute(
                "SELECT version FROM entity WHERE tenant=? AND entity=?",
                (op.tenant, op.entity)).fetchone()
            if state and op.version == state[0]:
                raise Conflict("different operation at the current source version")
            if state and op.version < state[0]:
                # Only full replacement snapshots in this lab may be superseded.
                outcome = "SUPERSEDED"
            else:
                self.db.execute(
                    """INSERT INTO entity VALUES(?,?,?,?)
                    ON CONFLICT(tenant,entity) DO UPDATE SET
                    version=excluded.version,status=excluded.status""",
                    (op.tenant, op.entity, op.version, op.status))
                self.db.execute("INSERT INTO cache_work VALUES(?,?,?,?,1)",
                                (op.tenant, op.operation_id, op.entity, op.version))
                outcome = "APPLIED"
            self.db.execute("INSERT INTO receipt VALUES(?,?,?,?)",
                            (op.tenant, op.operation_id, body, outcome))
            if fail_before_commit:
                raise SourceUnavailable("simulated transaction rollback")
        return Receipt(body, outcome, False)

    def repair_pending(self, op):
        row = self.db.execute(
            "SELECT pending FROM cache_work WHERE tenant=? AND operation_id=?",
            (op.tenant, op.operation_id)).fetchone()
        return bool(row and row[0])

    def mark_repaired(self, op):
        with transaction(self.db):
            self.db.execute(
                "UPDATE cache_work SET pending=0 WHERE tenant=? AND operation_id=?",
                (op.tenant, op.operation_id))

    def close(self):
        self.db.close()

class Repository:
    """Sequential local read-through/write-through example, no network."""
    def __init__(self, source, clock=now_ms):
        self.source, self.clock = source, clock
        self.cache = {}
        self.cache_down = False

    def refresh(self, tenant, entity):
        if self.cache_down:
            raise CacheUnavailable("simulated cache failure")
        observed = self.clock()  # conservative start of current-source read
        value = self.source.read(tenant, entity)
        deadline = observed + 119_000
        if self.clock() >= deadline:
            raise SourceUnavailable("observation exceeded freshness budget")
        key = (tenant, entity)
        if value is not None:
            self.cache[key] = (value, deadline)
        else:
            self.cache.pop(key, None)
        return value

    def get(self, tenant, entity, *, minimum_version=0):
        key = (opaque(tenant), opaque(entity))
        if self.cache_down:
            # No unbounded bypass when cache is unavailable.
            raise CacheUnavailable("cache unavailable; no fallback approved")
        item = self.cache.get(key)
        if item and self.clock() < item[1] and item[0][0] >= minimum_version:
            return item[0]
        value = self.refresh(*key)
        if minimum_version and (value is None or value[0] < minimum_version):
            raise SourceUnavailable("required committed version not observed")
        return value

    def write_through(self, op):
        receipt = self.source.apply(op)
        if receipt.outcome == "SUPERSEDED":
            return "SUPERSEDED"
        try:
            # Read current committed state, not the possibly older retry payload.
            value = self.refresh(op.tenant, op.entity)
            if value is None or value[0] < op.version:
                raise SourceUnavailable("committed version not observed")
            self.source.mark_repaired(op)
        except (SourceUnavailable, CacheUnavailable, sqlite3.Error):
            return "COMMITTED_CACHE_REPAIR_PENDING"
        return "COMMITTED_CACHE_REFRESHED"

class Queue:
    """One sequential worker; no leases, partitions, or automatic retries."""
    def __init__(self, path, *, max_pending=4, max_age_ms=60_000, max_attempts=3, clock=now_ms):
        if any(type(x) is not int or x <= 0 for x in
               (max_pending, max_age_ms, max_attempts)):
            raise ValueError("positive queue budgets required")
        self.db = connect(path)
        self.clock, self.max_pending = clock, max_pending
        self.max_age_ms, self.max_attempts = max_age_ms, max_attempts
        self.db.execute("""CREATE TABLE IF NOT EXISTS queue (
          seq INTEGER PRIMARY KEY, tenant TEXT NOT NULL, operation_id TEXT NOT NULL,
          body TEXT NOT NULL, accepted_ms INTEGER NOT NULL, status TEXT NOT NULL,
          attempts INTEGER NOT NULL, reason TEXT NOT NULL,
          UNIQUE(tenant,operation_id))""")

    def offer(self, op):
        body = op.body()
        with transaction(self.db):
            old = self.db.execute(
                "SELECT body,status FROM queue WHERE tenant=? AND operation_id=?",
                (op.tenant, op.operation_id)).fetchone()
            if old:
                if old[0] != body:
                    raise Conflict("queue operation ID reused")
                return old[1]
            count, oldest = self.db.execute(
                "SELECT count(*),min(accepted_ms) FROM queue WHERE status IN ('ACCEPTED','QUARANTINED')"
            ).fetchone()
            now = self.clock()
            if count >= self.max_pending or (oldest is not None and
                    (now < oldest or now-oldest >= self.max_age_ms)):
                raise Backpressure("outstanding capacity/age budget reached")
            self.db.execute(
                "INSERT INTO queue(tenant,operation_id,body,accepted_ms,status,attempts,reason) VALUES(?,?,?,?,'ACCEPTED',0,'')",
                (op.tenant, op.operation_id, body, now))
        return "ACCEPTED"  # local queue commit, NOT source persistence

    def status(self, op):
        row = self.db.execute("SELECT status FROM queue WHERE tenant=? AND operation_id=?",
                              (op.tenant, op.operation_id)).fetchone()
        return row[0] if row else None

    def begin_attempt(self):
        with transaction(self.db):
            row = self.db.execute(
                """SELECT seq,body,status,attempts FROM queue
                   WHERE status IN ('ACCEPTED','QUARANTINED') ORDER BY seq LIMIT 1"""
            ).fetchone()
            if row is None:
                return None
            seq, body, status, attempts = row
            if status == "QUARANTINED":
                raise Backpressure("unresolved queue head; operator reconciliation required")
            if attempts >= self.max_attempts:
                self.db.execute(
                    "UPDATE queue SET status='QUARANTINED',reason='attempt_budget' WHERE seq=?",
                    (seq,))
                return ("QUARANTINED", None)
            self.db.execute("UPDATE queue SET attempts=attempts+1 WHERE seq=?", (seq,))
            return (seq, Operation(**json.loads(body)))

    def quarantine(self, seq, reason):
        with transaction(self.db):
            cur = self.db.execute(
                "UPDATE queue SET status='QUARANTINED',reason=? WHERE seq=? AND status='ACCEPTED'",
                (reason, seq))
            require(cur.rowcount == 1, "quarantine expected queue head")

    def complete(self, seq, receipt):
        require(receipt.outcome in ("APPLIED", "SUPERSEDED"), "recognized source outcome")
        with transaction(self.db):
            cur = self.db.execute(
                "UPDATE queue SET status=?,reason='' WHERE seq=? AND body=? AND status='ACCEPTED'",
                (receipt.outcome, seq, receipt.body))
            require(cur.rowcount == 1, "completion matches accepted operation")

    def close(self):
        self.db.close()

def process_one(queue, source, *, crash_after_commit=False):
    item = queue.begin_attempt()
    if item is None:
        return "EMPTY"
    seq, op = item
    if op is None:
        return "QUARANTINED"
    try:
        receipt = source.apply(op)
    except Conflict:
        queue.quarantine(seq, "identity_or_version_conflict")
        return "QUARANTINED"
    except (SourceUnavailable, sqlite3.Error):
        return "UNRESOLVED"  # row remains; operator schedules bounded retry
    if crash_after_commit:
        raise SimulatedCrash("simulated process interruption before queue completion")
    queue.complete(seq, receipt)
    return "REPLAY_" + receipt.outcome if receipt.replayed else receipt.outcome

def offline_demo(root):
    source = Source(root / "source.db")
    queue = Queue(root / "queue.db", max_pending=2)
    op1 = Operation("synthetic", "profile", "op1", 1, "active")
    op2 = Operation("synthetic", "profile", "op2", 2, "pending")
    op3 = Operation("synthetic", "profile", "op3", 3, "inactive")
    try:
        repo = Repository(source)
        require(repo.write_through(op1) == "COMMITTED_CACHE_REFRESHED", "write-through")
        repo.cache.clear()
        before = source.reads
        require(repo.get("synthetic", "profile") == (1, "active"), "read-through miss")
        require(repo.get("synthetic", "profile") == (1, "active") and source.reads == before+1,
                "read-through hit")
        repo.cache_down = True
        require(repo.write_through(op2) == "COMMITTED_CACHE_REPAIR_PENDING", "partial failure")
        require(source.read("synthetic", "profile") == (2, "pending") and source.repair_pending(op2),
                "source receipt and repair intent persisted")
        repo.cache_down = False
        require(repo.write_through(op2) == "COMMITTED_CACHE_REFRESHED", "safe retry repairs cache")
        require(queue.offer(op3) == "ACCEPTED" and source.read("synthetic", "profile")[0] == 2,
                "accepted not committed")
        try:
            process_one(queue, source, crash_after_commit=True)
        except SimulatedCrash:
            pass
        else:
            raise RuntimeError("expected simulated crash")
        require(queue.status(op3) == "ACCEPTED" and source.read("synthetic", "profile")[0] == 3,
                "committed source but unresolved queue")
        queue.close()
        source.close()
        # Explicit close/reopen of the known local files; not a power-loss test.
        source = Source(root / "source.db")
        queue = Queue(root / "queue.db", max_pending=2)
        require(process_one(queue, source) == "REPLAY_APPLIED", "deduplicated replay")
        require(queue.status(op3) == "APPLIED", "queue completed after receipt")
        late = Operation("synthetic", "profile", "late", 1, "active")
        require(queue.offer(late) == "ACCEPTED" and process_one(queue, source) == "SUPERSEDED",
                "older replacement not applied")
        require(source.read("synthetic", "profile") == (3, "inactive"), "no regression")
        print("Offline patterns: read-through hit/miss, partial write-through, durable-local handoff,"
              " replay, supersession and acknowledgement checks passed.")
    finally:
        queue.close()
        source.close()

if __name__ == "__main__":
    with tempfile.TemporaryDirectory(prefix="ch14-patterns-") as directory:
        offline_demo(Path(directory))
```

The source and queue use different files to demonstrate the unavoidable commit-to-ack window across independent systems. The source receipt is the authority for the source effect; the queue's accepted receipt is the authority for handoff in this *local model* only. Reopening known files is not a simulated disk crash. A production restart must verify storage identity and recover existing durable data, not silently bootstrap absent queue/source files.

------------------------------------------------------------------------

## 60. Lab

Run `python pattern_lab.py`. Read-through cache miss queries the local synthetic source, captures a conservative observation time and caches the tuple with finite hard deadline. A second read returns the eligible cached value without another source read. With an unavailable cache the sample fails closed; it does not implement network fallback or stampede control. For real bounded concurrent read-through, apply Chapter 12's source admission and freshness design.

------------------------------------------------------------------------

# Part 39 --- Write-Through Lab

## 61. Simulated Source Write

Source.apply uses BEGIN IMMEDIATE, checks immutable receipt identity/body and current version, writes state and cache-work intent together with the receipt, then commits. The local transaction's lock ensures no concurrent source mutation can interleave its compare/write in that database; this is an SQLite teaching example, not generic Redis/database SQL. A forced pre-commit exception rolls all three back. Same-version different operation is a conflict.

------------------------------------------------------------------------

## 62. Write-Through Function

Repository.write_through returns COMMITTED_CACHE_REFRESHED after known source receipt and cache maintenance, or COMMITTED_CACHE_REPAIR_PENDING if the source is committed but maintenance fails. Retrying the same operation returns the existing receipt and can refresh from current committed source without reapplying the effect. If the accepted snapshot was explicitly superseded, the result is SUPERSEDED. The local cache model is sequential; repair dispatcher, event generation fencing, real cross-system failures and competing refreshes remain separate production requirements.

------------------------------------------------------------------------

## 63. Validate

offline_demo verifies that a simulated cache failure after V2 source commit leaves source state V2 and an unresolved durable cache-work intent. A repeat with the same operation ID/body repairs the cache and marks intent handled. A version-token read can bypass an older local cached value to the source when needed. In the real contract enforce source consistency and bounded network fallback; this sample uses local sequential reads.

------------------------------------------------------------------------

# Part 40 --- Write-Behind Simulation

## 64. In-Memory Teaching Queue

The original in-memory deque pattern is unsafe as an accepted-write boundary: process loss discards work, and popleft before successful source commit loses a failed item. The revised model stores immutable intents and state in a separate SQLite transaction. It demonstrates durable-local handoff under configured SQLite semantics, not a real distributed durable queue, and has no Redis side effects.

------------------------------------------------------------------------

## 65. Enqueue

Queue.offer returns ACCEPTED after a local queue transaction commits. An existing identical operation ID returns its stored state without consuming another pending slot. Different body under the same identity raises a conflict. Pending and quarantined work count toward count and oldest-age admission; completed receipts remain stored in this temporary model. Source has not necessarily received the intent. No speculative cache mutation is performed.

------------------------------------------------------------------------

## 66. Worker

process_one begins a bounded attempt without removing the accepted row; applies source transaction and receipt; then completes the row as APPLIED or explicitly SUPERSEDED. A transient/unknown source result leaves the row ACCEPTED; conflicts and exhausted attempts quarantine without deleting the intent. A simulated interruption after source commit but before completion leaves an accepted row with existing source receipt. Reopening and replaying returns the stored receipt and completes without duplicate effect. This single sequential worker does not provide a multi-worker lease or partition protocol.

------------------------------------------------------------------------

## 67. Observe Lag

Observe V2 committed in the source, then enqueue V3. ACCEPTED is recorded in the queue while the source still holds V2. When the worker commits V3 and is interrupted before queue completion, source holds V3 but queue still says ACCEPTED. Replay verifies the durable source receipt; only then does the queue show APPLIED. A real queue/source outage requires reconciliation and capacity policy rather than claiming that every pending message failed.

------------------------------------------------------------------------

# Part 41 --- Ordering Lab

## 68. Enqueue

Deliver full snapshot V3, then a separate lower-version full snapshot V1. The source must not regress. The demo records the late replacement as SUPERSEDED (no mutation) because the chosen synthetic operation contract allows this. Do not apply this policy to ordered deltas/transitions requiring all effects; a version gap in those workflows must be resolved.

------------------------------------------------------------------------

## 69. Version-Aware Worker

Atomic source-side version and receipt logic is implemented in Source.apply rather than a GET/compare/write outside the transaction. Same receipt ID/body returns its previous outcome, different body conflicts, different operation at equal current version conflicts, and lower full snapshot is superseded. Verify externally allocated source versions including delete/recreate; schema/authority are not assigned by a cache. The example does not support concurrent worker claims or non-idempotent side effects.

------------------------------------------------------------------------

# Part 42 --- Duplicate Lab

## 70. Duplicate Operation

Replay after the simulated source-commit/queue-completion gap proves a local business effect is not applied twice: the source receipt already exists and matches the immutable body. An increment or side effect needs its own atomic source idempotency and ordering protocol; this example does not implement increments. Duplicate transport delivery and conflicting operation IDs are distinct outcomes.

------------------------------------------------------------------------

# Part 43 --- Redis Streams Lab

## 71. Create Event

**Optional live stream mechanics lab (deferred).** Only use an approved exclusive disposable standard Redis Software database (no customer data, no other writers), known DB UID, engine 7.0+, matching client, verified TLS and scoped lab identity. Reuse ttl_connection.py from Chapter 11 (explicit endpoint confirmation, verified TLS/hostname, no auto retry). Ensure ACL for EVAL and nested EXISTS/XADD/PEXPIRE, PTTL, XRANGE, XGROUP CREATE, XREADGROUP, XPENDING, XAUTOCLAIM, XACK, UNLINK, EXISTS and necessary connection commands. Confirm actual support including Redis 7+ XAUTOCLAIM three-part reply. This 10-minute TTL and cleanup policy is **only for the disposable stream**, never an outstanding production queue.

Save `stream_init.lua`:

```lua
-- Disposable synthetic stream only. Redis engine 7+.
if #KEYS ~= 1 or #ARGV ~= 1 or #ARGV[1] == 0 or #ARGV[1] > 4096 then
    return redis.error_reply("invalid lab input")
end
local k = KEYS[1]
if redis.call("EXISTS", k) ~= 0 then return false end
if not redis.acl_check_cmd("XADD", k, "*", "body", ARGV[1])
   or not redis.acl_check_cmd("PEXPIRE", k, 600000) then
    return redis.error_reply("lab ACL preflight failed")
end
local id = redis.call("XADD", k, "*", "body", ARGV[1])
if redis.call("PEXPIRE", k, 600000) ~= 1 then
    return redis.error_reply("lab TTL not confirmed")
end
return id
```

The initializer checks exact-key absence and nested command ACL before appending one bounded synthetic message, then sets finite TTL. Lua atomic execution prevents competing commands during the script but does not roll back a prior XADD if the subsequent PEXPIRE fails; an ambiguous/failed initializer is not a confirmed owned key, so stop and isolate the disposable DB for owner verification. The namespace is not proof of ownership or an ACL boundary. The lab never preemptively deletes an existing key.

------------------------------------------------------------------------

## 72. Inspect

The controlled lab uses XRANGE with count=2 on the exact run-created stream, confirms one expected message ID/body and positive PTTL. XACK does not remove the retained payload; the script verifies this after acknowledgement. In real streams, use bounded ranges, approved retention and do not treat XLEN as the number of pending business operations.

------------------------------------------------------------------------

## 73. Consumer Group

Save `live_stream_lab.py` beside pattern_lab.py, stream_init.lua and the Chapter 11 connection helper. It demonstrates XGROUP CREATE at 0-0 (existing history), XREADGROUP >, source commit in a temporary local SQLite source, deliberately skipped acknowledgement, bounded XAUTOCLAIM by a known replacement worker, duplicate source receipt and XACK only after known outcome. The 50-ms claim threshold is synthetic and only safe because worker A has been deliberately stopped in this sequential demo; never use it as a generic production threshold. No real source DB, distributed queue durability or worker concurrency is tested.

```python
"""Optional live stream mechanics, disposable database only."""
import json
import re
import tempfile
import time
import uuid
from pathlib import Path
from pattern_lab import Operation, Source, require
from ttl_connection import connect_approved

def run(client, init_script, source):
    key = "tutorial:chapter14:" + uuid.uuid4().hex + ":stream"
    group = "writers"
    op = Operation("synthetic", "profile", "op-" + uuid.uuid4().hex, 1, "active")
    body = op.body().encode("utf-8")
    confirmed = False
    uncertain = True

    def check_entry(entries, expected_id):
        require(len(entries) == 1, "exactly one expected message")
        message_id, fields = entries[0]
        require(message_id == expected_id and fields == {b"body": body},
                "exact synthetic message")
        return Operation(**json.loads(fields[b"body"]))

    try:
        entry_id = client.eval(init_script, 1, key, body)
        if entry_id is None or entry_id is False:
            uncertain = False
            raise RuntimeError("unexpected stream collision; stop")
        require(isinstance(entry_id, bytes) and re.fullmatch(rb"[0-9]+-[0-9]+", entry_id),
                "confirmed stream create")
        confirmed, uncertain = True, False
        require(0 < client.pttl(key) <= 600_000, "finite lab stream TTL")
        check_entry(client.xrange(key, count=2), entry_id)
        # Start at 0-0 because a message already exists.
        require(client.xgroup_create(key, group, id="0-0") is True, "group creation")
        reply = client.xreadgroup(group, "worker-a", {key: ">"}, count=1)
        require(len(reply) == 1 and reply[0][0] == key.encode(), "expected stream")
        received = check_entry(reply[0][1], entry_id)
        require(source.apply(received).outcome == "APPLIED", "source commit")
        # Deliberately omit XACK to model interrupted worker; PEL remains.
        require(client.xpending(key, group)["pending"] == 1, "one unacknowledged entry")
        # The abandoned worker is known stopped, ONLY this sequential lab.
        # A production min-idle threshold must exceed processing time/lease budget.
        claimed = None
        cursor = "0-0"
        for _ in range(4):
            time.sleep(0.075)
            result = client.xautoclaim(key, group, "worker-b", min_idle_time=50,
                                      start_id=cursor, count=1)
            require(len(result) == 3 and not result[2], "no missing/trimmed pending IDs")
            cursor, entries, _ = result
            if entries:
                claimed = check_entry(entries, entry_id)
                break
        require(claimed is not None, "bounded claim recovered entry")
        receipt = source.apply(claimed)
        require(receipt.replayed and receipt.outcome == "APPLIED", "same source receipt")
        require(client.xack(key, group, entry_id) == 1, "acknowledge after source receipt")
        require(client.xpending(key, group)["pending"] == 0, "pending cleared")
        check_entry(client.xrange(key, count=2), entry_id)  # XACK does not delete stream entry.
        print("Sequential stream delivery/reclaim/ack observations passed")
    finally:
        if uncertain:
            raise RuntimeError("stream creation uncertain; isolate disposable DB")
        if confirmed:
            try:
                if client.unlink(key) not in (0, 1) or client.exists(key) != 0:
                    raise RuntimeError("cleanup not confirmed")
            except Exception:
                raise RuntimeError("cleanup uncertain; isolate disposable DB") from None

if __name__ == "__main__":
    script = Path(__file__).with_name("stream_init.lua").read_text(encoding="utf-8")
    client = connect_approved("DISPOSABLE STREAM LAB")
    try:
        with tempfile.TemporaryDirectory(prefix="ch14-stream-source-") as directory:
            source = Source(Path(directory) / "source.db")
            try:
                run(client, script, source)
            finally:
                source.close()
    finally:
        client.close()
```

When live prerequisites are met, run `python live_stream_lab.py`. Record sanitized DB UID, engine/client versions, exact run scope, verified observations and cleanup outcome. A trimmed/deleted pending ID, failure, timeout, unsupported response or unknown cleanup is incomplete acceptance. No live queue interruption, source outage or HA test is performed by this script.

------------------------------------------------------------------------

# Failure Injection

## 74. Failure 1 --- Read-Through Loader Failure

Offline model: source failure on a miss raises SourceUnavailable and no fabricated absent value is cached. Cache transport failure defaults to controlled error, not unbounded source bypass. Real loader capacity/timeouts and concurrent source failures require separate tests; never stop a shared production loader for this exercise.

------------------------------------------------------------------------

## 75. Failure 2 --- Write-Through Source Failure

The offline checks force a local source exception before commit and confirm source state, receipt and cache-work intent all roll back. A real source COMMIT network timeout can be ambiguous; query the durable receipt, not an assumed rollback. Do not mutate cache before a known commit.

------------------------------------------------------------------------

## 76. Failure 3 --- Write-Through Cache Failure

``` text
source commits
Redis update fails
```

Expected:

``` text
source remains authoritative
repair/invalidate cache
record cache maintenance failure
```

------------------------------------------------------------------------

## 77. Failure 4 --- Write-Behind Worker Down

Model a paused worker by admitting a small number of intents without processing. Pending counts/age grow; once the count or oldest-age budget is reached, reject new distinct operations. Duplicate retries return existing status. The queue remains unresolved, not committed. Real bytes, retention/storage and source capacity thresholds require production testing.

------------------------------------------------------------------------

## 78. Failure 5 --- Source Down During Write-Behind

Offline source down raises before applying; the worker leaves the accepted row in place and records attempts. After the configured budget is exhausted, quarantine the unresolved head and require operator reconciliation, not silent discard. Real ambiguous commits must be checked through source receipts. A scheduler would use bounded jittered backoff and global source protection rather than immediate repeated invocations.

------------------------------------------------------------------------

## 79. Failure 6 --- Duplicate Message

The offline demo interrupts after source commit and before completion, closes/reopens local files, and repeats the identical operation. It receives the same source receipt and completes the queue without duplicate effect. The optional live lab demonstrates PEL claim mechanics with a local source; actual Redis execution remains deferred. No power-loss or distributed exactly-once claim.

------------------------------------------------------------------------

## 80. Failure 7 --- Out-of-Order Writes

For the selected full replacement snapshots, a lower separately identified version is recorded SUPERSEDED and cannot regress source state. A different operation at equal version is quarantined. A delta/transition requiring every effect must use expected predecessor/gap recovery rather than supersession. Review all source writers and allocation semantics.

------------------------------------------------------------------------

## 81. Failure 8 --- Queue Loss

Queue loss is a tabletop scenario here, not a destructive exercise. Analyze accepted receipts versus surviving durable queue/source receipts and classify known applied, unresolved and possibly lost. Restore only after reconciling source and queue generations/offsets; replay identical approved IDs where safe. Record actual business loss/RPO and report unresolved work. Do not deliberately delete live accepted queues.

------------------------------------------------------------------------

## 82. Failure 9 --- Backlog Exhaustion

Offline admission tests enforce pending-count and oldest-age budgets, including quarantined items. They do not enforce physical disk size or source capacity; a real queue requires bytes/retention limits, backpressure, replay rate, maximum message size, whole-fleet quota and owner-approved stop thresholds. Never trim unresolved messages merely to free space.

------------------------------------------------------------------------

## 83. Failure 10 --- Recovery Storm

Source returns after outage.

Thousands of workers/batches immediately replay backlog.

Potential:

``` text
source overload
second outage
```

Ramp recovery deliberately.

------------------------------------------------------------------------

# Troubleshooting

## 84. Read-Through Latency High

Check:

``` text
hit ratio
source loader latency
cache population
stampede
Redis latency
```

The abstraction may hide source fallback from callers.

------------------------------------------------------------------------

## 85. Write-Through Latency High

Break down:

``` text
source write latency
Redis update latency
serialization
network
retry
```

Synchronous design includes dependency latency.

------------------------------------------------------------------------

## 86. Write-Behind Source Is Stale

Check:

``` text
queue depth
oldest message age
consumer lag
worker health
source errors
dead-letter count
```

------------------------------------------------------------------------

## 87. Queue Depth Normal but Age High

Possible:

``` text
low traffic with one stuck old message
partition-specific lag
poison message
```

Monitor both:

``` text
depth
age
```

------------------------------------------------------------------------

## 88. Source Regresses to Older Value

Check:

``` text
out-of-order delivery
missing version check
multiple writers
replay
```

------------------------------------------------------------------------

## 89. Duplicate Business Action

Check:

``` text
worker crash before ack
message redelivery
idempotency key
source transaction
retry logic
```

------------------------------------------------------------------------

# Production Runbooks

## 90. Runbook --- Read-Through Failure

1. Confirm tenant/service/representation, loader identity, eligible hit/miss/invalid/error rates and current freshness contract.
2. Correlate source latency/errors, cache read/population, pool limits and concurrent misses. Avoid logging raw customer data.
3. Apply approved source gate/coalescing/timeout and bounded retry; fail closed when no safe fallback.
4. Restore loader/source gradually, verify hard observation deadlines and hit/latency/source headroom. Do not flood the source with a cache warm-up.

------------------------------------------------------------------------

## 91. Runbook --- Write-Through Failure

1. Confirm immutable operation ID/body and authoritative source receipt; distinguish known rollback, committed and unknown.
2. Inspect cache-work intent/result and current source/cache version, including L1. Never retry business effect under a different operation ID due to cache failure.
3. On known commit, signal committed-cache-repair-pending and schedule bounded, version-aware scoped repair. Acknowledge cache intent only when verified. No wildcard invalidation.
4. Verify eligible reads at committed version, durable receipt/outbox reconciliation and source capacity. Do not claim source rollback for maintenance failure.

------------------------------------------------------------------------

## 92. Runbook --- Write-Behind Backlog

1. Measure admitted intents, unresolved pending count/bytes, oldest unresolved age by partition, source-confirmed completion, retries/quarantine and storage/retention headroom.
2. Distinguish Streams retained length, PEL, undelivered lag and durable acceptance ledger. Check failure/conflict gaps and source headroom.
3. Activate admission/rate limits before capacity or freshness budget breaches; quarantine unresolved work durably, do not trim/delete it.
4. Scale/ramp processing inside measured downstream capacity; monitor net drain and source errors. Verify actual source receipts and operation-status reconciliation.

------------------------------------------------------------------------

## 93. Runbook --- Write-Behind Source Outage

1. Confirm outage/scope and uncertain source commit outcomes; stop aggressive retries and preserve durable handoff and receipts.
2. Estimate acceptance/lag/byte/retention runway, apply admission before limits, distinguish ACCEPTED from COMMITTED in communications.
3. Restore authoritative source, reconcile its receipts and queue checkpoints before replay, including unknown operations and quarantined ordered predecessors.
4. Ramp workers/batches under explicit source concurrency/QPS/latency/error stop targets. Confirm per-entity ordering and duplicate suppression.
5. Validate all accepted intents' terminal or unresolved status, actual RPO/RTO and cache-maintenance catch-up.

------------------------------------------------------------------------

## 94. Runbook --- Duplicate / Out-of-Order Writes

1. Identify scoped operation ID/body, source receipt/current version, queue entry/partition and accepted timestamp; protect sensitive payloads.
2. Block unsafe replay, confirm full-snapshot supersession vs ordered-transition contract and all writers' versions. Same ID/different body or equal-version conflict requires review.
3. Reconcile and repair from authoritative source/audit records with business owner; never invent a version or skip required effects.
4. Replay bounded identical approved IDs, confirm receipt before ACK, preserve unresolved/quarantine. Test rollback, commit-to-ack interruption and reordered events.

------------------------------------------------------------------------

## 95. Runbook --- Recovery After Queue Failure

1. Establish queue and source restore/checkpoint times, accepted receipt window, possible missing stream payloads/group state, and source receipts.
2. Contain traffic; preserve evidence and stop automatic unrestricted replay. Estimate known committed, accepted unresolved, unknown and potentially lost operations.
3. Reconcile durable publisher/queue ledger, source idempotency and business audit records with owner. Account for source restore possibly losing previously acknowledged receipts.
4. Replay approved immutable operations only with verified ordering/receipt semantics; recover pending entries and quarantine gaps rather than trimming. Enforce source capacity.
5. Verify every accepted intent is accounted for with distinct terminal/unresolved outcome, document actual RPO/RTO and fix durability design. Never promise zero loss from stream command success alone.

------------------------------------------------------------------------

# Part 44 --- Observability

## 96. Read-Through Metrics

``` text
read_through_hit_total
read_through_miss_total
loader_total
loader_error_total
loader_latency
cache_population_error_total
```

------------------------------------------------------------------------

## 97. Write-Through Metrics

Measure accepted request outcome (committed, committed-cache-repair-pending, superseded if approved, rejected/unknown), source commit latency/errors, idempotency receipt conflicts/replays, cache-maintenance latency/errors, unresolved outbox age and actual read-your-writes/freshness violations. Distinguish source commit success from cache result and total request latency; never log raw payloads or high-cardinality keys.

------------------------------------------------------------------------

## 98. Write-Behind Metrics

Measure accepted/duplicate/rejected handoff, authoritative applied and explicit superseded, unknown/quarantined, pending bytes/count and oldest unresolved age by partition, storage/retention runway, producer acknowledgement ambiguity, source persistence and queue completion latency, retry/claim/ack outcomes, missing payloads, version conflicts and cache-maintenance lag. Redis XLEN, XPENDING and group lag are separate transport signals; reconcile durable business ledger with source receipts. Use reset-aware rates and low-cardinality labels. Count resolved only on known terminal outcomes; alert unresolved acceptance age and loss risk.

------------------------------------------------------------------------

# Part 45 --- Capacity Model

## 99. Required Inputs

Required inputs: peak **admitted** arrivals, actual source-confirmed completions, retries/duplicate amplification, sustainable source concurrency/QPS including other workloads, partition skew, message size distribution, queue/PEL/index/receipt overhead, replication/storage/backup reserve, retention horizon, oldest unresolved age, admission capacity and RPO/RTO. Model outage accumulation and post-recovery drain; size bytes and count with measured overhead, not just average payload. A queue can be full due to retained acknowledged history even if pending count is small.

------------------------------------------------------------------------

## 100. Drain Formula

With constant rates and known terminal outcomes, net drain = effective completion rate − admitted arrival rate. For B unresolved operations and positive drain D, estimated drain time = B/D. If D=0, backlog stays constant; if D<0, it grows. Quarantine/unknown records are not successful source persistence and remain unresolved for business reconciliation. Calculate time to capacity for growing backlog using remaining byte/count headroom and net growth, factoring overhead and existing retained history. Use measured rate ranges and conservative outage assumptions; throttle and ramp rather than assuming linear recovery.

------------------------------------------------------------------------

# Part 46 --- Pattern Decision Template

## 101. Workload Review

``` text
Service:
Entity:
Read/write ratio:
Read latency target:
Write latency target:
Source latency:
Source availability:
Freshness requirement:
Read-your-writes requirement:
Strong consistency required:
Temporary source lag allowed:
Acknowledged data-loss tolerance:
RPO:
RTO:
Batching useful:
Ordering requirement:
Idempotency available:
Durable queue available:
Peak writes/sec:
Recovery capacity:
Selected pattern:
Rationale:
Owner:
```

------------------------------------------------------------------------

# Production Acceptance Checklist

## 102. Read-Through

-   [ ] Loader behavior documented.
-   [ ] Cache hit/miss visible.
-   [ ] Source fallback visible.
-   [ ] Loader timeout defined.
-   [ ] Stampede protection reviewed.
-   [ ] TTL defined.
-   [ ] Loader failure runbook available.

------------------------------------------------------------------------

## 103. Write-Through

-   [ ] Source remains authority.
-   [ ] Accepted, committed, committed-cache-repair-pending, rejected and unknown outcomes documented.
-   [ ] Source/cache ordering documented.
-   [ ] Source failure behavior documented.
-   [ ] Cache failure after source commit documented.
-   [ ] Partial failures monitored.
-   [ ] Read-after-write behavior validated.
-   [ ] Write-through runbook available.

------------------------------------------------------------------------

## 104. Write-Behind

-   [ ] Acknowledgement boundary documented.
-   [ ] Durability boundary documented.
-   [ ] RPO documented.
-   [ ] Queue durability, eviction, persistence, retention/trim of unresolved work and producer confirmation experimentally verified.
-   [ ] Queue capacity modeled.
-   [ ] Queue depth monitored.
-   [ ] Oldest message age monitored.
-   [ ] Worker throughput monitored.
-   [ ] Source sustainable rate measured.
-   [ ] Backpressure policy defined.
-   [ ] Retry policy bounded.
-   [ ] Dead-letter policy defined.
-   [ ] Atomic source effect + scoped immutable idempotency receipt implemented and retention verified.
-   [ ] Per-entity ordering reviewed.
-   [ ] Version fencing implemented where required.
-   [ ] Duplicate delivery tested.
-   [ ] Out-of-order delivery tested.
-   [ ] Actual worker crash/failover tested separately from simulated interruption.
-   [ ] Source outage tested.
-   [ ] Recovery ramp tested.
-   [ ] Backlog drain time modeled.
-   [ ] Queue-loss recovery runbook available.

------------------------------------------------------------------------

# Knowledge Validation

## 105. Questions

You should be able to answer:

1.  What is the difference between cache-aside and read-through?
2.  Why does Redis not automatically know how to load your source?
3.  What does write-through mean?
4.  When should write-through normally return success?
5.  Why is cache-first writing risky when Redis is not authoritative?
6.  What happens when source commits but cache update fails?
7.  What is write-behind?
8.  Why is the acknowledgement boundary critical?
9.  Why can write-behind lose acknowledged data?
10. What makes an asynchronous handoff durable?
11. Why must workers be idempotent?
12. How can a worker crash cause duplicate delivery?
13. Why does per-entity ordering matter?
14. How can versions prevent state regression?
15. What is queue backlog?
16. Why should oldest message age be monitored?
17. What is backpressure?
18. What are the benefits and risks of batching?
19. When is coalescing unsafe?
20. What role can Redis Streams play?
21. Why should a queue message be acknowledged after source persistence?
22. What is a poison message?
23. Why can write-behind improve availability during source outage?
24. Why is catch-up capacity important?
25. How do you select between cache-aside, read-through, write-through,
    and write-behind?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 106. Lab Completion

-   [ ] Implemented read-through wrapper.
-   [ ] Demonstrated read-through miss.
-   [ ] Demonstrated read-through hit.
-   [ ] Implemented write-through simulation.
-   [ ] Verified source state.
-   [ ] Verified cache state.
-   [ ] Implemented teaching write-behind queue.
-   [ ] Demonstrated acknowledgement before persistence.
-   [ ] Processed asynchronous write.
-   [ ] Simulated ordered versions.
-   [ ] Implemented/reviewed version-aware worker.
-   [ ] Tested duplicate operation concept.
-   [ ] Live Redis Stream event created only after approved isolated endpoint validation (pending).
-   [ ] Inspected stream.
-   [ ] Reviewed consumer-group workflow.
-   [ ] Reviewed acknowledgement ordering.
-   [ ] Reviewed all ten failure scenarios with offline/model vs live results distinguished.
-   [ ] Reviewed all six production runbooks.
-   [ ] Completed pattern decision template.
-   [ ] Production acceptance signed off only after live engine, durability, source and RPO/RTO gates (pending).

------------------------------------------------------------------------

# 107. Lab Cleanup

Offline model: the private TemporaryDirectory removes only locally created SQLite files after closed connections; no Redis access. Optional live script creates one unique stream via atomic absence-check initializer and cleans only that exact key after confirmed create, then verifies EXISTS = 0. If creation is ambiguous, the initializer errors after a partial write, or cleanup fails, stop and isolate the disposable DB for owner verification. No guessed ownership, wildcard/SCAN deletion, FLUSHDB, FLUSHALL or trimming of unresolved real streams. Finite lab TTL is not a substitute for cleanup or a production queue retention policy.

------------------------------------------------------------------------

# 108. Key Takeaways

1.  Read-through centralizes source loading behind a cache/data-access
    abstraction.
2.  Redis alone does not know how to fetch an application's
    authoritative data.
3.  Write-through keeps source persistence in the synchronous success
    path.
4.  Cache success must not be confused with authoritative source commit.
5.  Write-behind returns accepted intent before source commit, not committed business success.
6.  The acknowledgement and durability boundaries must be explicitly
    documented.
7.  Asynchronous workers must expect duplicate delivery.
8.  Atomic source idempotency receipts with immutable identity/body protect against duplicate effects within the approved contract.
9.  Atomic version ordering can prevent stale full-snapshot regression; ordered deltas require predecessor/gap handling.
10. Write-behind requires queue-depth, lag, age, retry, and dead-letter
    observability.
11. Backpressure prevents unlimited backlog growth.
12. Recovery capacity must exceed normal incoming rate if a backlog is
    to drain.
13. Redis Streams can support queued processing, but durability still
    depends on the complete Redis persistence/HA/recovery design.
14. Write-behind can improve latency and temporary source-outage
    tolerance at the cost of much greater reliability complexity.
15. Pattern selection must begin with consistency, durability, latency,
    RPO/RTO, and source-capacity requirements rather than implementation
    convenience.

------------------------------------------------------------------------

# 109. References

**Official references** (consult actual engine/client/source versions):

- [Redis cache-aside](https://redis.io/docs/latest/develop/use-cases/cache-aside/)
- [Redis Streams](https://redis.io/docs/latest/develop/data-types/streams/)
- [XADD](https://redis.io/docs/latest/commands/xadd/)
- [XGROUP CREATE](https://redis.io/docs/latest/commands/xgroup-create/)
- [XREADGROUP](https://redis.io/docs/latest/commands/xreadgroup/)
- [XACK](https://redis.io/docs/latest/commands/xack/)
- [XPENDING](https://redis.io/docs/latest/commands/xpending/)
- [XAUTOCLAIM](https://redis.io/docs/latest/commands/xautoclaim/)
- [XRANGE](https://redis.io/docs/latest/commands/xrange/)
- [XTRIM](https://redis.io/docs/latest/commands/xtrim/)
- [XDEL](https://redis.io/docs/latest/commands/xdel/)
- [WAIT](https://redis.io/docs/latest/commands/wait/)
- [WAITAOF](https://redis.io/docs/latest/commands/waitaof/)
- [Redis Software database persistence](https://redis.io/docs/latest/operate/rs/databases/configure/database-persistence/)
- [Redis replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- [Redis eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Redis Lua API](https://redis.io/docs/latest/develop/programmability/lua-api/)
- [EVAL](https://redis.io/docs/latest/commands/eval/)
- [redis-py production usage](https://redis.io/docs/latest/develop/clients/redis-py/produsage/)
- [Python sqlite3](https://docs.python.org/3/library/sqlite3.html)
- [SQLite atomic commit](https://www.sqlite.org/atomiccommit.html)
- [SQLite synchronous settings](https://www.sqlite.org/pragma.html#pragma_synchronous)

**Validation boundary:** static/documentation review, actual local SQLite transactions and explicit file reopen, mock stream-wrapper and Lua 5.4 tests. No actual Redis engine/redis-py/TLS/ACL, distributed queue, real source transaction, process or power-loss durability, failover/restore, concurrent claims, production load or measured RPO/RTO. The offline model is intentionally sequential and snapshot-only. Live acceptance remains pending.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 15 --- Cache Stampede, Thundering Herd & Source Protection](15-cache-stampede-thundering-herd-source-protection.md)**

Chapter 15 will go deeply into:

-   stampede mechanics
-   synchronized expiration
-   hot-key misses
-   single-flight
-   distributed loader locks
-   ownership-safe lock release
-   lock TTL sizing
-   request coalescing
-   TTL jitter
-   refresh-ahead
-   stale-while-revalidate
-   source rate limiting
-   circuit breakers
-   retry amplification
-   failure injection
-   load-test methodology
-   source-protection runbooks
