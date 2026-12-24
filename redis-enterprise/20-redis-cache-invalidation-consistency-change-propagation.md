# Chapter 20 — Redis Cache Invalidation, Consistency & Change Propagation

[← Previous · 19](19-redis-ttl-strategy-expiration-engineering-data-freshness.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 21 →](21-redis-pipelining-batching-round-trip-optimization.md)

Build on [Chapter 13](13-cache-updates-invalidation-consistency.md) (cache update ordering and stale reads). This chapter covers duplicate events, replay and out-of-order delivery.

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 2 — Caching & Application Engineering\
**Level:** Intermediate → Production Cache Consistency Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Cache-aside invalidation, update/delete ordering,
stale-repopulation races, versioned values, event-driven invalidation,
idempotency, lost-event recovery, reconciliation, failure injection,
observability, troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Caching introduces another copy of data.

The moment an application has:

``` text
source of truth
+
Redis cached copy
```

it must answer:

> How does Redis learn that the source changed?

TTL alone may eventually correct stale data, but many workloads require
faster propagation.

By the end, you should be able to:

-   Define cache invalidation and consistency boundaries.
-   Identify the source of truth.
-   Explain cache-aside update and delete behavior.
-   Understand write/invalidation ordering.
-   Reproduce stale-repopulation races.
-   Prevent older data from overwriting newer cache state.
-   Use version-aware cache writes.
-   Understand delete invalidation.
-   Design event-driven invalidation.
-   Understand CDC-based propagation.
-   Explain Pub/Sub delivery limitations in an invalidation
    architecture.
-   Build idempotent consumers.
-   Detect lost or delayed invalidations.
-   Reconcile cache state after failures.
-   Observe invalidation lag and failures.
-   Troubleshoot stale-cache incidents.
-   Build production runbooks and acceptance criteria.

Prerequisites: [Chapter 02 (secure clients)](02-connecting-to-redis-enterprise-clients-endpoints-tls-connection-management.md), [Chapter 11 (TTL and verified TLS lab connector)](11-ttl-expiration-cache-freshness-engineering.md), [Chapter 12 (cache-aside)](12-cache-aside-pattern.md), [Chapter 13 (updates and versions)](13-cache-updates-invalidation-consistency.md), [Chapter 15 (stampede protection)](15-cache-stampede-thundering-herd-source-protection.md), [Chapter 16 (warming/refresh)](16-cache-warming-refresh-ahead-cold-start-engineering.md), [Chapter 17 (eviction)](17-redis-eviction-policies-memory-pressure-cache-survival-engineering.md), [Chapter 18 (hot/big keys)](18-redis-hot-keys-big-keys-workload-skew-engineering.md), [Chapter 19 (hard freshness deadlines)](19-redis-ttl-strategy-expiration-engineering-data-freshness.md). Chapter 13 introduces cache updates; this chapter develops change-delivery and recovery protocols, including the stale-loader interleaving and the known-revision floor. The offline lab is deliberately single-entity, single-process and synthetic. A guard can reject versions it knows are obsolete; it cannot prove it knows the latest committed source version.

------------------------------------------------------------------------

# 2. Core Production Principle

The cache is usually not the source of truth.

For a cache-aside design:

``` text
authoritative source
        |
        v
      Redis
        |
        v
 application reads
```

Redis should be treated as a derived representation that can be:

``` text
missing
stale
evicted
expired
partially updated
temporarily unavailable
```

The application must remain correct under those conditions.

Redis holds derived state in this chapter, not the authoritative transaction. Source failure, stale source replicas, missed invalidations and a Redis failover can all violate assumptions. Treat cache results as eligible only if scoped, authorized, version-compatible and within their observation-age deadline. Strictly current decisions require a source or a separately proven consistency protocol; a cache hit, Lua script or successful invalidation is insufficient.

------------------------------------------------------------------------

# Part 1 --- Source of Truth

## 3. Ownership

Before designing invalidation, identify:

``` text
Who owns the authoritative record?
Who is allowed to update it?
Who creates the cache entry?
Who invalidates the cache?
Who detects propagation failure?
```

Ambiguous ownership produces stale-data incidents.

Assign source/data owner (business semantics including deletion and data-use restrictions), application owner (complete dependency/version mapping and eligibility), change-pipeline owner (outbox/CDC, replay), DBRE/SRE (Redis capacity, safety, recovery) and incident on-call. Explicitly document tenant/authorization/query/schema/generation identity; a revision for one identity does not order another.

------------------------------------------------------------------------

## 4. Redis as Derived State

For ordinary caching:

``` text
database/source = truth
Redis = optimization
```

Do not reverse this relationship accidentally unless Redis is
intentionally the authoritative datastore for that use case.

Source of truth is the committed authoritative record (including durable deletion/recreation history), not an eventually consistent projection or a lagging read replica. Read from an appropriate source consistency level; otherwise version and age checks may reject data but cannot establish current truth.

------------------------------------------------------------------------

# Part 2 --- Why Invalidation Is Hard

## 5. Multiple Timelines

A write can involve:

``` text
application
database
Redis
message broker
CDC system
other application instances
```

Each component can:

``` text
succeed
fail
timeout
retry
reorder
delay
```

Consistency engineering is largely about controlling these timelines.

Distinguish commit, event publication, broker acknowledgement, applied guard mutation, consumer checkpoint, read authorization and response times. A timeout is unknown outcome, not definitive failure; replay with bounded idempotent operations and investigate ambiguous source commits through the source transaction identifier.

------------------------------------------------------------------------

# Part 3 --- Cache-Aside Read

## 6. Basic Flow

A cache-aside read first checks identity, authorization, current generation/epoch, known minimum version and the hard freshness deadline (Chapter 19). On miss, capture the guard epoch before an authoritative read, obtain version and observation provenance, then atomically compare and publish under the same scope/epoch. Do not return a snapshot rejected as old or from an obsolete epoch; re-read under an admitted bounded path or return the approved failure. Even a successful fill can race with a later commit: check eligibility at response time, and use authoritative read for strict-current requirements. Protect the source using bounded single-flight and global/tenant admission.

------------------------------------------------------------------------

# Part 4 --- Update Invalidation

## 7. Common Pattern

Commit the authoritative mutation (and its durable change intent/outbox, if used) first. After commit, advance the known revision floor and invalidate or replace affected cache representations. A later cache-aside read must reject any snapshot below that floor. Simple deletion works only for workloads accepting the remaining stale-fill and delivery windows; do not describe the next read as guaranteed current. If invalidation acknowledgement is ambiguous, use the durable outbox/replay path and policy-specific bypass or error.

------------------------------------------------------------------------

## 8. Why Source First?

If Redis is invalidated first and the source update later fails:

``` text
cache deleted
source remains old
next read reloads old value
```

This may be acceptable for availability but it does not accomplish the
intended update.

More dangerous races can occur when reads overlap the write.

Even when a source write succeeds, pre-commit invalidation can allow a reader to populate the previous committed version; there is no later invalidation to remove it unless another step runs. Adding a fixed delayed second delete only narrows some interleavings and is not a correctness proof.

------------------------------------------------------------------------

# Part 5 --- Delete vs. Update Cache

## 9. Delete-on-Write

After a committed source update, delete-on-write removes a known derived payload; `DEL` removes synchronously while `UNLINK` removes the key from the keyspace and defers memory reclamation where applicable. A return of zero means no key was removed, not a proof of source consistency. Neither command cancels in-flight loaders nor retains the version floor. In a guarded design advance the floor atomically with invalidation (or enforce the floor on every payload read, including if asynchronous removal fails). Do not delete the guard merely because the payload is invalidated. Use scoped known keys only.

------------------------------------------------------------------------

## 10. Update-on-Write

Another design writes the new value directly to Redis after source
commit.

Benefits:

``` text
next read can hit immediately
```

Risks:

``` text
cache transformation duplicated
partial failure
ordering races
multiple cache representations
```

Update-on-write requires the complete authorized/versioned representation and an observation-derived hard deadline. Apply compare/replace under the same epoch, never blindly overwrite a later version, reject equal-version contradictory content or operation, and never silently extend the age of an old observation. A failed cache update must not roll back an already committed source change by assumption.

------------------------------------------------------------------------

# Part 6 --- The Classic Stale-Repopulation Race

## 11. Timeline

Consider:

``` text
Reader A -> cache MISS
Reader A -> reads source version 10

Writer B -> updates source to version 11
Writer B -> deletes cache

Reader A -> writes old version 10 into cache
```

Final state:

``` text
source = version 11
cache  = version 10
```

The invalidation succeeded, yet the cache became stale afterward.

The original delete-only sequence also fails if the version key is deleted with the value. Even a compare-and-write that rejects v10 when v11 is cached accepts v10 if no state remains. A retained v11 floor, not just a newer payload, must reject it before a replacement is loaded. The model in section 43 demonstrates that exact interleaving.

------------------------------------------------------------------------

# Part 7 --- Why Delete Alone Is Not a Complete Consistency Protocol

## 12. In-Flight Readers

Deleting the key removes current cache state.

It does not cancel:

``` text
old source reads
in-flight loaders
delayed workers
retries
```

A stale writer can repopulate after invalidation.

A guard missing because of expiry/eviction, deletion, restore or failover is not revision zero. If the current guard is missing or suspect, fail closed for cache reads/fills and follow the explicitly authorized recovery protocol. Never initialize a new guard from an arbitrary delayed loader. Do not serve a rejected stale snapshot to the caller merely because the cache write was rejected.

------------------------------------------------------------------------

# Part 8 --- Version-Aware Values

## 13. Include Version

Use a source-assigned monotonically ordered, non-reused revision per scoped entity/incarnation; updates, deletes and recreated objects must remain ordered (or a separate authoritative incarnation identifier must fence previous generations). A timestamp alone can collide or move backward; broker offset is ordered only in its partition; Redis/server counters are not automatically source commit versions. Do not compare sequence values across independent entities, partitions or source epochs. Multi-writer/compound projections may require an authoritative generation, vector or transactional aggregate revision rather than a scalar.

A cache entry carries scope, schema/generation, source revision, verified source-observation time, exclusive hard deadline, and a typed positive/confirmed-absence value. An independent guard records the latest **known** revision floor and deletion state plus a non-reusable cache generation/epoch. A version counter encoded as a fixed-width unsigned decimal string can preserve exact ordering even beyond the Lua double safe-integer range; reject malformed values and overflow. Equal revision must name the same immutable logical representation and operation; conflict is an incident, not a last-writer-wins rule.

------------------------------------------------------------------------

# Part 9 --- Compare Before Replace

## 14. Goal

For a trusted source/event and the correct scope/epoch, atomically enforce: reject incoming revision below the floor; reject contradictory equal revision; accept a verified newer revision and advance the floor; allow a matching eligible positive fill of an invalidated live revision. A duplicate event must not evict a same-revision valid payload unnecessarily or reset its freshness. Read paths reject any payload below the known floor or caller/session minimum and any hard-expired value. Invalidate payload independently of the guard. This is monotonic relative to an intact, trusted guard, not proof of strict current state.

------------------------------------------------------------------------

# Part 10 --- Lua Version Guard

## 15. Concept

Single-key Lua can compare and update an envelope atomically within Redis. If guard and payload use two keys, declare both in KEYS, place them in compatible shard/slot topology (e.g. same hash tag where supported), and have every read validate the floor. Redis scripting serializes execution but does not provide rollback of preceding mutations after a runtime error or a transaction with an external source. Design partial outcomes to fail closed. Prefer one atomic mutation where feasible.

Production often separates a long-lived floor/tombstone from a short-lived payload, or stores a versioned pointer to immutable entries. Budget guard memory and lifecycle independently; non-expiring keys can still be evicted with allkeys policies, lost during restore/failover, or rolled back to an older state. Do not use Redis persistence, WAIT or a noeviction policy as a proof of authoritative monotonic state.

Guard recovery requires a fenced generation, fresh authoritative checkpoint covering deletion/recreation, ordered change catch-up or a proven guarded handoff (including concurrent commits), no serving from suspect generations, and new non-reused epoch. All readers, writers, L1 caches and consumers must adopt the new generation before cache serving resumes. If a restored older guard still appears present, absence detection alone is insufficient; external deployment/recovery fencing and source-backed validation are mandatory. Do not acknowledge an event merely because guard state was absent; reconcile or retry. The lab uses a single synthetic version marker—not a production payload store—and intentionally refuses automatic initialization. Sections 43–44 show model and optional script.

------------------------------------------------------------------------

# Part 11 --- Versioned Key Names

## 16. Alternative Pattern

Instead of overwriting:

``` text
product:1001
```

use:

``` text
product:1001:v11
```

and separately identify the current version.

This can make stale writes less destructive but introduces:

``` text
extra keys
cleanup
pointer/version management
memory overhead
```

The pointer is itself mutable derived state: a delayed pointer writer can regress the visible version. Publish the pointer conditionally under an authoritative revision/epoch; readers must validate pointer/entry match, scope and deadline, and tolerate missing entries. Bound old key retention, never reuse versioned names for incompatible payloads, and document safe garbage collection. A versioned name alone does not provide consistency.

------------------------------------------------------------------------

# Part 12 --- Namespace Versioning

## 17. Deployment-Level Invalidation

For broad schema/cache changes:

``` text
cache:v1:...
cache:v2:...
```

A new namespace avoids mixing incompatible representations.

Chapter 16 warming principles should be used to avoid a cold-start
storm.

Coordinate generation with all application instances, L1s and producers; do not let an old instance publish into the new generation. Stage warm-up under source admission, preserve original observation deadlines and version checks, and roll back only to a validated compatible generation (not stale data). Clean up old keys using scoped retention policies, not shared wildcard flush.

------------------------------------------------------------------------

# Part 13 --- Delete Invalidation

## 18. Source Record Deleted

On committed source delete, advance the guard to the deletion revision and remove/invalidate positive representations, including dependent query and L1 caches. An older positive loader must be rejected even if no payload exists. A typed, short negative cache is allowed only for authoritative scoped absence under Chapter 19; a tombstone guards ordering, not proof of ongoing absence or authorization. Recreate with a strictly larger revision or newly fenced authoritative incarnation. Deletion/privacy guarantees require separate end-to-end policy and verified physical removal where required; expiry is not an erasure SLA.

------------------------------------------------------------------------

# Part 14 --- Tombstones

## 19. Concept

A tombstone is revisioned deletion metadata retained independently of payload TTL. It prevents a lower-revision loader or event from resurrecting a record only while a trusted guard and recovery protocol protect it. A later authoritative recreate has a higher revision, or a distinct incarnation fenced from all old writers. Equal-version contradictory create/delete is a conflict. Avoid storing sensitive deleted data in a tombstone. Retention must cover maximum delayed source reads, queued retries/replay/backfills, restoration and operational recovery; if those are unbounded or guard loss is possible, use authoritative durable deletion/version checkpoints and generation fencing rather than assuming a fixed TTL is sufficient.

------------------------------------------------------------------------

# Part 15 --- TTL as Safety Net

## 20. TTL Is Still Valuable

TTL provides bounded reuse of a verified source observation (Chapter 19), not a guarantee that an invalidation happens by that time. A delayed fill must not reset the original hard deadline; stale source replicas or timer/clock issues can otherwise extend staleness. The independent revision guard must survive payload expiry, or all traffic fails closed until authoritative recovery. Do not treat payload expiration as physical erasure or a signal to reinitialize the floor. Strict current or read-your-write paths need additional controls.

------------------------------------------------------------------------

# Part 16 --- Event-Driven Invalidation

## 21. Flow

Durable pipeline: source transaction commits change and intent → broker/CDC publishes a scoped event → consumer atomically applies version/epoch transition → only after a confirmed and safe outcome, acknowledge/checkpoint under transport rules. The source-to-event and event-to-apply intervals remain consistency gaps. Event may carry complete replacement/invalidation information or require authoritative hydration; delta events require gap/order detection. Design for retries, duplicates, replay, bounded lag and source outage.

------------------------------------------------------------------------

# Part 17 --- Event Requirements

## 22. Useful Fields

Minimum fields: trusted event ID, source/entity type, tenant/authorization scope, stable identity (including incarnation if needed), source-assigned revision, operation, committed timestamp with clock definition, schema version, and source position/checkpoint/partition as applicable. Verify producer authentication, schema, scope and revision semantics before using the event. Include no unnecessary sensitive payload; use protected transport, retention, ACLs and redacted logs. Event ID deduplication and revision ordering solve different problems.

------------------------------------------------------------------------

# Part 18 --- Idempotency

## 23. Duplicate Events Are Normal

At-least-once delivery, producer retries and ambiguous acknowledgements can produce duplicates. `DEL` twice may remove a newly filled value on the second delivery, so it is not safely idempotent relative to concurrent repopulation. Prefer atomic conditional transitions based on immutable revision/operation; duplicate applied same revision is a no-op (not a TTL reset), known older complete events are no-ops, conflicting equal versions require investigation. Persist separate dedup/transaction state for non-idempotent side effects. Acknowledge only confirmed safe results; unknown or missing guard must not be acked as success.

------------------------------------------------------------------------

# Part 19 --- Event Ordering

## 24. Out-of-Order Example

For full-state invalidations, v12 then v11: v12 advances known floor and invalidates; v11 cannot lower it. This is safe for the modeled single-entity complete events, not arbitrary deltas or skipped dependencies. Partial/delta updates may need source re-read, ordered partition processing, version-gap detection or replay before acknowledgement. Partition by stable scoped entity and preserve source ordering; do not use broker timestamps as a universal sequence. Different derived projections require their own dependency revision/generation.

------------------------------------------------------------------------

# Part 20 --- Event Delay

## 25. Invalidation Lag

If a source commit is at 10:00:00 and a confirmed scoped invalidation is applied at 10:00:30, propagation lag is 30 seconds under synchronized clocks. A stale cache value may be served in that gap (or longer if the guard is lost or another derived copy is stale). Measure commit-to-applied lag, publication delay, oldest unprocessed event age and actual observation age-at-serve separately. Broker offsets are counts/positions, not seconds. A percentile SLO is not a deterministic hard bound; use fail-closed bypass/error for safety-critical thresholds.

------------------------------------------------------------------------

# Part 21 --- Lost Events

## 26. Failure Mode

A missing event can leave a payload eligible until its original hard deadline, or allow an older source projection to be loaded if protection is inadequate. Use replayable source/transport position, outbox or CDC, bounded reconciliation, source-derived age and a controlled fallback. Detect event gaps using transport/source guarantees rather than assuming consecutive per-entity integer revisions. If retained history no longer covers the checkpoint, stop trusting affected scope, fence the generation, obtain a fresh snapshot plus catch-up handoff, then resume.

------------------------------------------------------------------------

# Part 22 --- Redis Pub/Sub Considerations

## 27. Delivery Model

Redis Pub/Sub has at-most-once delivery: disconnected or failed subscribers cannot replay missed messages. It can provide a best-effort notification/hint, not the sole correctness path. Channel scoping is independent of Redis database numbers; restrict channels and ACLs. Server-assisted client-side caching invalidations are likewise not a durable source-change log; reconnect/L1 failure must invalidate local state according to the client protocol.

For retained/replayable events, Redis Streams is one possible transport, subject to deployed support, persistence, replication, trimming and retention configuration. Consumer groups maintain pending deliveries; use XREADGROUP, XACK after confirmed application, and reviewed pending-entry recovery (e.g. XAUTOCLAIM with engine 6.2+). Claim races and crash-before-ack can redeliver. XACK is not deletion of the stream entry, retention is not infinite, and Streams do not by themselves ensure exactly-once side effects or source/Redis atomicity. Separate transport durability/capacity from disposable payload eviction; check downstream idempotency and actual failure tests.

------------------------------------------------------------------------

# Part 23 --- CDC-Based Invalidation

## 28. Change Data Capture

Conceptual flow:

``` text
database commit
   |
CDC
   |
durable event stream
   |
cache invalidator
   |
Redis
```

Advantages:

``` text
source-aligned changes
centralized propagation
replay potential depending on platform
```

Risks:

``` text
lag
schema evolution
ordering
duplicates
consumer failure
offset management
```

CDC should publish committed changes according to the connector's documented snapshot/transaction, ordering, retention and offset guarantees. Capture delete/recreate identity and operation, scope, source commit revision, transaction/partition boundaries; validate schema changes and filter logic. Snapshot plus log handoff must not miss writes. Retain enough source log history for downtime and replay; if continuity cannot be established, fence and rebuild from a fresh snapshot. A CDC offset is not necessarily an entity revision. Duplicate deliveries remain possible.

------------------------------------------------------------------------

# Part 24 --- Transactional Gap

## 29. Dual-Write Problem

Application performs:

``` text
1. database commit
2. publish invalidation event
```

If step 1 succeeds and step 2 fails, cache may remain stale.

This is a classic dual-write consistency problem.

Architectures may use:

``` text
transactional outbox
CDC
reconciliation
TTL safety net
```

depending on requirements.

A source commit timeout is ambiguous; do not infer rollback or repeat a non-idempotent business mutation. Source commit and Redis mutation do not share an ACID transaction. A durable intent written with the business transaction prevents loss of event creation across a process crash; delivery, consumer apply and checkpoint still require recovery.

------------------------------------------------------------------------

# Part 25 --- Transactional Outbox

## 30. Concept

Write:

``` text
business change
+
outbox record
```

within the source transaction.

A separate publisher emits the event.

This reduces the gap between committed source state and change-event
creation.

Implementation depends on the authoritative datastore.

The outbox entry and business update must commit in the same authoritative transaction. A relay may publish twice if it crashes after broker acknowledgement and before recording progress, so preserve stable IDs and idempotent consumers. Arrange entity partitioning/order or complete version-aware invalidations; do not claim exactly-once source/Redis transaction. Monitor relay age/backlog, retention, schema and retry/DLQ with owned remediation. Keep sensitive event payload minimal.

------------------------------------------------------------------------

# Part 26 --- Reconciliation

## 31. Purpose

Use bounded source-backed compares of known scoped identities or replay changes from a valid checkpoint. Compare authoritative revisions and tombstones (not just timestamps); include missing/malformed guards, payload eligibility, older generations and dependent views. A sampled comparison provides evidence for that sample, not full consistency. A difference between sequential reads may be legitimate concurrent change: perform fenced/conditional repair (never overwrite newer state), recheck, record observation time. Missing guard requires authoritative recovery and a fresh epoch; stale payload alone can be invalidated by advancing the floor. Budget scans/source QPS, scope by partition/tenant and ticket, avoid unbounded full comparisons.

------------------------------------------------------------------------

# Part 27 --- Consistency Levels

## 32. Define the Requirement

| Contract | Required mechanism / limit |
|---|---|
| Eventual convergence | Proven delivery/replay/reconcile after changes cease, plus bounded admitted recovery. Not an unconditional delay bound. |
| Propagation SLO | Example p99 commit-to-applied <= 30s over a defined window; monitor breaches and separately enforce hard serving limits. |
| Bounded observation age | Chapter 19 source provenance and hard deadline at response; does not prove no later writes. |
| Read-your-writes / monotonic session reads | Carry trusted scope-specific minimum revision; if ineligible, read authoritative source that satisfies it or fail, not a lagging replica. |
| Strict current state | Use a source with required consistency semantics or a separately proven protocol under the full failure model. Redis floor/event invalidation alone does not provide it. |

State the expected scope, data classes, consistency guarantees during partitions/outages, fallback and business owner. Availability and correctness tradeoffs are intentional; don't silently degrade strict paths.

------------------------------------------------------------------------

# Part 28 --- Read-Your-Write

## 33. User Expectation

Return the committed source revision with a successful update and carry it as a trusted session/entity minimum for subsequent reads (including across application instances if required). An eligible cache entry must meet it and hard freshness/scope requirements. Otherwise make an admitted read from an authoritative consistency level that can return at least the minimum; if unavailable, fail under approved policy. Completing an invalidation before returning success reduces the window but alone does not guarantee read-your-writes across lagging replicas, delayed fills, multiple views or failover. Do not equate session monotonicity with global linearizability.

------------------------------------------------------------------------

# Part 29 --- Multiple Cache Representations

## 34. Fan-Out Problem

One source record may appear in:

``` text
entity cache
search-result cache
summary cache
tenant aggregate
dashboard cache
```

A source update may require invalidating several key patterns.

Document dependency mapping.

For non-point queries, an entity revision cannot order the entire result. Use complete dependency indexes, authoritative aggregate/projection revisions, generation tokens, or bypass for critical current queries. Include membership changes, negative results, permissions, pagination, joins and L1s. On fan-out partial failure record per-target progress and reconcile; do not ack all views as updated after one success.

------------------------------------------------------------------------

# Part 30 --- Avoid Wildcard Deletion

## 35. Production Safety

Prefer exact known derived keys, scoped versioned generations or maintained dependency mapping. `KEYS pattern` over large production keyspaces can block service; SCAN is incremental, not a snapshot, COUNT is advisory, duplicates and incomplete coverage are possible in changing/sharded keyspaces. If a scan is approved, use bounded read-only counts and reviewed targeted remediation with explicit scope, pause and stop thresholds. Never broad wildcard delete or flush a shared DB. A live delete of a payload must not remove its guard; distinguish logical invalidation from physical reclamation.

------------------------------------------------------------------------

# Part 31 --- Invalidation and Hot Keys

## 36. Hot-Key Risk

Invalidating a hot key immediately creates a miss window.

Combine invalidation with Chapter 15/16 controls:

``` text
single-flight
refresh-ahead
source protection
controlled warming
```

Single-flight alone is not version fencing: a lease holder can be delayed or lost, or duplicate work can occur. Enforce scoped compare/epoch at publish and response eligibility; bound source concurrency globally and per tenant. Avoid stale serving for a known newer floor.

------------------------------------------------------------------------

# Part 32 --- Invalidation and Big Keys

## 37. Regeneration Cost

Invalidating a large expensive object may create:

``` text
large source query
large serialization
large Redis write
large network response
```

Chapter 18 big-key analysis should influence invalidation strategy.

UNLINK can reduce foreground reclamation costs but not source query/serialization/transmission cost, and background work still consumes resources. Measure actual size and regeneration latency; prefer smaller scoped projections/version pointers with immutable deadlines, not mass deletes.

------------------------------------------------------------------------

# Part 33 --- Observability

## 38. Invalidation Metrics

Instrument apply attempts, confirmed applied/no-op/old/conflict/missing-guard/unknown outcomes, time to apply, and commit-to-applied lag. Count outcomes by low-cardinality workload/operation/region; separately monitor stale-bound violations and unknown writes. Correlate with Redis latency/errors, guard/payload memory/evictions, version rejection, source fallback rate/latency, and consumer lag. Use monotonic sampling and reset-aware counter rates.

------------------------------------------------------------------------

## 39. Event Metrics

Track:

``` text
events_received_total
events_duplicate_total
events_out_of_order_total
events_rejected_old_version_total
consumer_lag
consumer_errors
replay_count
```

Track oldest event and checkpoint age, pending entries/reclaims, DLQ age/volume, retry budget, replay progress/retention headroom, generation recovery and ahead-of-floor conflict. Distinguish offsets, counts and wall-clock lag. Escalate unsafe lag, missing guards or uncertain recovery rather than treating zero observed errors as success.

------------------------------------------------------------------------

## 40. Consistency Metrics

Measure eligible cache hit/miss, rejected-old/epoch/deadline, session-floor bypass, observation age-at-serve, proven stale-read violations, reconciliation mismatch/missing/unknown counts and recovery convergence. Version comparisons are sampled diagnostic evidence, not high-cardinality per-object metric labels or current source proof. Keep raw identity/payload out of telemetry; use authorized sanitized traces/checkpoint identifiers. Specify what sampling covers and what it cannot detect.

------------------------------------------------------------------------

# Part 34 --- Hands-On Lab

## 41. Objectives

Required lab: run a deterministic single-entity offline model; show naive delete-only repopulation, intact-floor rejection even without a newer cached payload, duplicate/out-of-order events, tombstone, loss/recovery, known caller floor, observation expiry and event gap/reconciliation. Optional live: a single tiny version-only guard marker (not actual application payload) demonstrating the atomic Redis transition. No concurrency, source traffic, real event pipeline, failover or pressure tests are executed by either lab. Actual distributed acceptance is a separate gate.

------------------------------------------------------------------------

## 42. Prerequisites

Python 3.10+ is enough for the dependency-free model/tests. Optional live prerequisites: explicitly approved exclusive disposable Redis Software database, primary-routed verified TLS endpoint, redis-py compatible with Chapter 11's `ttl_connection.py`, engine 7.0+ with EVAL/TIME/SET XX KEEPTTL/PXAT, PTTL, PEXPIRETIME, GET, PING, UNLINK and EXISTS supported/ACL-authorized. Use scoped key permissions and least privilege, confirm DB identity and change ticket; preserve connector's interactive CA/hostname and password validation and no-automatic-retry settings (no automatic retry of ambiguous commands). Never use the sample against shared or production endpoints; no plaintext, default credentials or guessed endpoint. The 120-second synthetic guard expiration is only a lab cleanup backstop; do not apply it as a production guard retention policy.

------------------------------------------------------------------------

# Part 35 --- Version-Aware Lab

## 43. Create `chapter20_invalidation_lab.py`

Save as `chapter20_model.py`. This models **one scoped entity with a trusted total source-revision order**. Its immutable synthetic positive payload is the revision itself, not user data. The floor persists after logical payload invalidation/expiry; deleting the guard causes read/fill/event to fail closed. Recovery is an explicit authorized call taking an authoritative snapshot and new never-reused epoch; the model does not prove source checkpoint freshness, token uniqueness, concurrency, physical payload release, clock accuracy, or actual replay/failover. Its times are trusted monotonic virtual milliseconds. Production must enforce these prerequisites externally. No negatives are served by this model; D is deletion ordering metadata, not an authoritative current NOT_FOUND result. A caller must independently meet Chapter 19's eligibility, source and response-time checks.

```python
"""Deterministic, one-entity model, no Redis/network/real clock."""
from dataclasses import dataclass
from uuid import uuid4

MAX_REV = (1 << 64) - 1
MAX_AGE_MS = 60_000


@dataclass(frozen=True)
class Snapshot:
    scope: str
    rev: int
    deleted: bool
    observed_ms: int


@dataclass(frozen=True)
class Ticket:
    scope: str
    epoch: str


@dataclass(frozen=True)
class State:
    epoch: str
    floor: int
    kind: str  # I = invalidated live, V = cached live, D = deleted
    deadline: int = 0


def revision_ok(rev):
    return type(rev) is int and 0 <= rev <= MAX_REV


class Guard:
    """All methods are single-threaded atomic transitions in this model."""
    def __init__(self, scope):
        if not scope:
            raise ValueError("scope required")
        self.scope = scope
        self.state = None

    def valid(self, t):
        return (self.state is not None and t is not None
                and t.scope == self.scope and t.epoch == self.state.epoch)

    def recover(self, snapshot, *, authorized, epoch):
        # Explicit bootstrap/recovery, NOT a normal cache-fill operation.
        # Caller must fence serving/replay and supply a fresh, trusted
        # authoritative checkpoint and never-reused epoch.
        if (not authorized or self.state is not None
                or not epoch or snapshot.scope != self.scope
                or not revision_ok(snapshot.rev)
                or type(snapshot.deleted) is not bool):
            raise ValueError("invalid recovery")
        self.state = State(epoch, snapshot.rev,
                           "D" if snapshot.deleted else "I")
        return self.ticket()

    def ticket(self):
        if self.state is None:
            return None
        return Ticket(self.scope, self.state.epoch)

    def lose_guard(self):
        self.state = None  # simulated eviction/failover loss: stop cache serving

    def event(self, t, *, scope, rev, deleted):
        if not self.valid(t):
            return "NO_GUARD_OR_EPOCH"
        if (scope != self.scope or not revision_ok(rev)
                or type(deleted) is not bool):
            return "INVALID"
        s = self.state
        if rev < s.floor:
            return "OLD"
        if rev == s.floor:
            return "DUPLICATE" if deleted == (s.kind == "D") else "CONFLICT"
        self.state = State(s.epoch, rev, "D" if deleted else "I")
        return "APPLIED"

    def fill(self, t, snap, *, now, authoritative):
        if not self.valid(t):
            return "NO_GUARD_OR_EPOCH"
        if (not authoritative or snap.scope != self.scope
                or not revision_ok(snap.rev) or snap.deleted is not False
                or not 0 <= snap.observed_ms <= now
                or now >= snap.observed_ms + MAX_AGE_MS):
            return "INVALID"
        s = self.state
        if snap.rev < s.floor:
            return "OLD"
        if snap.rev == s.floor and s.kind == "D":
            return "CONFLICT"
        if snap.rev == s.floor and s.kind == "V" and now < s.deadline:
            return "DUPLICATE"  # not a TTL reset
        self.state = State(s.epoch, snap.rev, "V",
                           snap.observed_ms + MAX_AGE_MS)
        return "FILLED"

    def read(self, t, *, now, min_rev=0):
        if not revision_ok(min_rev) or not self.valid(t):
            return None
        s = self.state
        if s.kind != "V" or s.floor < min_rev or now >= s.deadline:
            return None
        return s.floor  # synthetic immutable payload is the revision


def demo():
    scope = "tenant-a/item-1"
    g = Guard(scope)
    v1 = Snapshot(scope, 1, False, 0)
    t = g.recover(v1, authorized=True, epoch=uuid4().hex)
    print("initial fill:", g.fill(t, v1, now=0, authoritative=True))
    # Naive delete-on-write with delayed reader (no floor).
    naive = None
    naive = v1.rev
    print("naive cache after committed v2 and invalidation:", naive)
    print("v2 event:", g.event(t, scope=scope, rev=2, deleted=False))
    print("delayed v1:", g.fill(t, v1, now=1, authoritative=True))
    print("v1 eligible:", g.read(t, now=1))
    v2 = Snapshot(scope, 2, False, 2)
    print("v2 fill:", g.fill(t, v2, now=2, authoritative=True))
    print("duplicate v2 event:", g.event(t, scope=scope, rev=2, deleted=False))
    print("v3 delete:", g.event(t, scope=scope, rev=3, deleted=True))
    print("delayed v2:", g.fill(t, v2, now=3, authoritative=True))
    print("v2 old event:", g.event(t, scope=scope, rev=2, deleted=False))
    g.lose_guard()
    print("lost guard fill:", g.fill(t, v2, now=4, authoritative=True))
    t2 = g.recover(Snapshot(scope, 3, True, 4), authorized=True,
                   epoch=uuid4().hex)
    print("old epoch fill:", g.fill(t, v2, now=4, authoritative=True))
    print("recreated v4:", g.fill(t2, Snapshot(scope, 4, False, 5),
                                   now=5, authoritative=True))
    # A committed v5 exists, but its event has not reached the guard.
    print("event gap, eligible without caller floor:", g.read(t2, now=6))
    print("event gap, session requires v5:", g.read(t2, now=6, min_rev=5))
    print("reconcile v5:", g.event(t2, scope=scope, rev=5, deleted=False))
    print("after reconciliation:", g.read(t2, now=6))


if __name__ == "__main__":
    demo()
```

------------------------------------------------------------------------

## 44. Important Lua Note

Optional single-key Redis example (no multi-key placement dependency and no sensitive values). Save as `invalidation_guard.lua`. The version marker has states I (invalidated live), V (synthetic cached live), D (deleted), an independent absolute logical payload deadline, and an externally supplied never-reused epoch. Store fixed-width 20-digit decimal unsigned versions (including values beyond 2^53); Lua's numeric representation is not safe for the full unsigned 64-bit range. Only 13-digit epoch-millisecond deadlines are converted to numbers, which remain exactly representable. The script assumes trusted callers, state provenance, clock and primary; it does not authenticate source events or enforce source observation itself. The runner's server TIME simulates observation; real source observations and skew/transit margins are mandatory. READ returns only a synthetic revision after checking caller floor and deadline; it is not a multi-system snapshot. The guard is kept with XX KEEPTTL and never initialized by script; missing/expired/conflicting/epoch state stops the operation. It requires Redis engine 7.0+ for the selected tested command combination; verify actual product support. Its bounded physical guard lifetime is for disposable lab only, not a safe guard TTL for production. A logical deadline does not physically expire a payload; no actual payload is stored in this marker.

```lua
-- Synthetic single-key revision marker. Engine >= 7; no user data.
-- State: epoch|20-digit unsigned revision|I/V/D|13-digit deadline ms.
-- A V marker represents a synthetic immutable value, not actual payload storage.
local function isdigits(x, n)
    return #x == n and string.match(x, "^%d+$") ~= nil
end
local function revision(x)
    return isdigits(x, 20) and x <= "18446744073709551615"
end
local function epoch_ok(x)
    return #x == 32 and string.match(x, "^[0-9a-f]+$") ~= nil
end
if #KEYS ~= 1 or #ARGV ~= 4 then return "BAD_ARGS" end
local epoch, op, rev, deadline = ARGV[1], ARGV[2], ARGV[3], ARGV[4]
local zero = "0000000000000"
if not epoch_ok(epoch) or not revision(rev) or not isdigits(deadline, 13)
    or (op ~= "FILL" and op ~= "INVALIDATE" and op ~= "DELETE" and op ~= "READ")
    or (op ~= "FILL" and deadline ~= zero) then return "BAD_ARGS" end
local raw = redis.call("GET", KEYS[1])
if not raw then return "NO_GUARD" end
if #raw ~= 69 then return "BAD_STATE" end
local e, floor, kind, old_deadline = string.match(raw, "^([0-9a-f]+)|(%d+)|([IVD])|(%d+)$")
if not e or not epoch_ok(e) or not revision(floor) or not isdigits(old_deadline, 13)
    or (kind == "V" and old_deadline == zero)
    or (kind ~= "V" and old_deadline ~= zero) then return "BAD_STATE" end
if epoch ~= e then return "EPOCH" end
-- Guard lifetime belongs to the approved disposable lab, not the data.
-- A missing, persistent or elapsed synthetic guard is not auto-created.
if redis.call("PTTL", KEYS[1]) <= 0 then return "NO_GUARD" end
local time = redis.call("TIME")
local now = tonumber(time[1])*1000 + math.floor(tonumber(time[2])/1000)
if op == "READ" then
    if kind ~= "V" or floor < rev or tonumber(old_deadline) <= now then
        return "MISS"
    end
    return "HIT|" .. floor
end
if op == "FILL" and (tonumber(deadline) <= now or tonumber(deadline) > now+60000) then
    return "BAD_DEADLINE"
end
-- Compare fixed-width decimal strings: do not use Lua doubles for 64-bit revisions.
if rev < floor then return "OLD" end
local next_kind
if op == "FILL" then
    if rev == floor and kind == "D" then return "CONFLICT" end
    if rev == floor and kind == "V" and tonumber(old_deadline) > now then
        return "DUPLICATE"
    end
    next_kind = "V"
else
    if rev == floor then
        if (op == "DELETE") == (kind == "D") then return "DUPLICATE" end
        return "CONFLICT"
    end
    next_kind = op == "DELETE" and "D" or "I"
end
-- One mutation after all checks. XX forbids recreation; KEEPTTL preserves guard TTL.
local result = redis.call("SET", KEYS[1],
    epoch .. "|" .. rev .. "|" .. next_kind .. "|" .. deadline, "XX", "KEEPTTL")
if not result then return "NO_GUARD" end
return op == "FILL" and "FILLED" or "APPLIED"
```

Save as `chapter20_live.py` beside the script and Chapter 11's unchanged verified-TLS `ttl_connection.py`. It owns one random key only after a confirmed SET NX PXAT, checks adjacent revisions above 2^53, and verifies UNLINK/absence only for its confirmed key. On timeout or unknown create/cleanup, stop and isolate the DB for the owner; no retry or prefix cleanup.

```python
"""Optional single-marker test: approved exclusive disposable Redis DB."""
from pathlib import Path
from uuid import uuid4

ZERO = b"0" * 13
V1 = 9007199254740992  # adjacent revisions beyond exact double precision
V2 = V1 + 1
V3 = V2 + 1


def rev(n):
    return f"{n:020d}".encode()


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def run(client, script):
    key = f"tutorial:chapter20:{uuid4().hex}:guard".encode()
    epoch = uuid4().hex.encode()
    initial = b"|".join((epoch, rev(V1), b"I", ZERO))
    pending = False
    owned = False

    def now_ms():
        sec, micros = client.time()
        return sec * 1000 + micros // 1000

    def apply(op, version, deadline=ZERO, token=epoch):
        return client.eval(script, 1, key, token, op, rev(version), deadline)

    guard_deadline = now_ms() + 120000
    try:
        pending = True
        result = client.set(key, initial, nx=True, pxat=guard_deadline)
        if result is None or result is False:
            pending = False
            raise RuntimeError("NX rejected; do not delete a collision")
        require(result is True, "unconfirmed SET")
        owned, pending = True, False
        deadline = str(now_ms() + 60000).encode()
        require(apply(b"FILL", V1, deadline) == b"FILLED", "first fill")
        require(apply(b"READ", V1) == b"HIT|" + rev(V1), "initial hit")
        require(apply(b"INVALIDATE", V2) == b"APPLIED", "v2 invalidation")
        require(apply(b"FILL", V1, deadline) == b"OLD", "delayed v1 rejected")
        require(apply(b"READ", V1) == b"MISS", "invalidated")
        deadline = str(now_ms() + 60000).encode()
        require(apply(b"FILL", V2, deadline) == b"FILLED", "new fill")
        saved = client.get(key)
        require(apply(b"INVALIDATE", V2) == b"DUPLICATE", "duplicate event")
        require(client.get(key) == saved, "duplicate changed state")
        require(apply(b"READ", V3) == b"MISS", "caller floor bypass")
        require(apply(b"DELETE", V3) == b"APPLIED", "tombstone")
        require(apply(b"FILL", V2, deadline) == b"OLD", "resurrection rejected")
        require(apply(b"INVALIDATE", V2) == b"OLD", "old event rejected")
        require(apply(b"FILL", V3, deadline) == b"CONFLICT", "delete conflict")
        require(apply(b"READ", V1, token=uuid4().hex.encode()) == b"EPOCH",
                "wrong epoch rejected")
        require(client.execute_command("PEXPIRETIME", key) == guard_deadline,
                "guard lifetime unexpectedly changed")
    finally:
        failed = False
        if owned:
            try:
                failed = client.unlink(key) not in (0, 1) or client.exists(key) != 0
            except Exception:
                failed = True
        if pending or failed:
            raise RuntimeError("ambiguous create/cleanup; isolate disposable DB")
    return "revision, epoch, duplicate and tombstone checks passed; cleanup verified"


if __name__ == "__main__":
    from ttl_connection import connect_approved
    script = Path(__file__).with_name("invalidation_guard.lua").read_text(encoding="utf-8")
    client = connect_approved("DISPOSABLE INVALIDATION LAB")
    try:
        print(run(client, script))
    finally:
        client.close()
```

Real production payload + floor may require two co-located keys or an equivalent envelope. If multi-key scripting is used, verify deployed topology and use explicit KEYS; hash tags are placement, not tenant isolation. Keep floor/tombstone recoverable independently of payload TTL; ensure every read and write respects the floor after partial mutation, rollback, restore or failover. Do not infer rollback or durability from script atomicity.

------------------------------------------------------------------------

# Part 36 --- Run

## 45. Execute

Required offline run:

```bash
python chapter20_model.py
```

Verified Python 3.12 output:

```text
initial fill: FILLED
naive cache after committed v2 and invalidation: 1
v2 event: APPLIED
delayed v1: OLD
v1 eligible: None
v2 fill: FILLED
duplicate v2 event: DUPLICATE
v3 delete: APPLIED
delayed v2: OLD
v2 old event: OLD
lost guard fill: NO_GUARD_OR_EPOCH
old epoch fill: NO_GUARD_OR_EPOCH
recreated v4: FILLED
event gap, eligible without caller floor: 4
event gap, session requires v5: None
reconcile v5: APPLIED
after reconciliation: None
```

Only if section 42 live prerequisites are met:

```bash
python chapter20_live.py
```

Expected success: revision, epoch, duplicate and tombstone checks passed; cleanup verified. This is a procedure, not evidence of actual Redis execution. Any error, unsupported command, timing issue or unknown cleanup means failed/incomplete.

------------------------------------------------------------------------

# Part 37 --- Reproduce Stale Repopulation

## 46. Unsafe Timeline

Inspect the first five offline observations: old v1 was read before source committed v2. Naive deletion allows delayed v1 to reenter. Guarded invalidation advances the floor to v2, leaving no positive payload; the delayed v1 fill must still be rejected. The old snapshot must not be returned to the client merely because the fill failed. This specifically tests the interval before a v2 payload is loaded.

------------------------------------------------------------------------

# Part 38 --- Out-of-Order Event Lab

## 47. Process Version 5 Then Version 4

After the v3 deletion, the demo delivers the v2 update event and expects OLD; the tombstone stays v3. The tests include randomized orderings of complete synthetic events and snapshots. Real delta updates, source offsets and partition ordering require separate gap and replay validation.

------------------------------------------------------------------------

# Part 39 --- Duplicate Event Lab

## 48. Same Version Twice

The v2 event arrives twice (once to invalidate, once after the v2 fill). DUPLICATE must preserve the valid same-version entry and its deadline. A same-version conflicting delete/update is rejected as CONFLICT and requires investigation; do not silently ack conflicting or unknown state.

------------------------------------------------------------------------

# Part 40 --- Tombstone Lab

## 49. Delete

Delete v3 leaves the D tombstone at floor 3. Delayed v2 fill rejects OLD; contradictory v3 positive rejects CONFLICT; D never serves absence in the lab. A genuinely authoritative v4 recreation may advance under a current epoch. Lose the guard and all operations fail until authorized checkpoint recovery with a new epoch; old tickets remain rejected after recovery.

------------------------------------------------------------------------

# Part 41 --- Lost Event Lab

## 50. Simulate

Source commits v5 while v4 remains eligible because the event has not arrived. Without caller floor, the model returns v4. A session requiring v5 returns None (bypass/error). Reconciliation applies a verified v5 invalidation and v4 becomes ineligible. This demonstrates the known-floor limitation, not an eventual-convergence guarantee.

------------------------------------------------------------------------

# Part 42 --- Reconciliation Example

## 51. Simple Check

A production reconciler obtains a scoped authoritative revision/deletion checkpoint, compares the known guard (not just payload), and conditionally advances only if necessary under a valid current epoch. A missing or suspect guard requires generation fencing/recovery, not ordinary SET. Compare actual payload eligibility/derived-view dependencies separately, recheck after drift, track sample coverage/unknowns, and reject old repair records. In the model, applying the simulated authoritative v5 state as an event performs this limited repair; there is no actual CDC/stream or source comparison.

------------------------------------------------------------------------

# Part 43 --- Event Consumer Pseudocode

## 52. Version-Aware Consumer

Consumer control flow for complete scoped invalidations (conceptual, adapt to transport):

```text
receive and authenticate event; validate schema, scope, revision, operation
verify active generation and get epoch ticket
atomically apply retained-floor transition
if APPLIED or proven DUPLICATE/OLD for complete scoped state:
    verify required derived views applied or durable progress recorded
    acknowledge/checkpoint using the transport protocol
elif missing/suspect guard, conflicting revision, unsupported schema, timeout:
    do not acknowledge as success
    stop affected unsafe serving, preserve event, retry within budget or quarantine
    reconcile/fence/bootstrap as required; resume only with verified continuity
```

An acknowledgement after a Redis reply does not prove the guard survives failover; preserve replay/reconciliation checkpoints and fence cache serving after uncertain recovery. If an event can carry partial deltas or other side effects, a higher revision is not sufficient reason to discard it; use appropriate per-projection ordering/deduplication. Poison/DLQ policy must not silently bypass a freshness-critical change.

------------------------------------------------------------------------

# Part 44 --- Failure Injection

## 53. Failure 1 --- Source Commit Succeeds, Invalidation Fails

Offline/tabletop: source commits v5 before event application; cached v4 may remain eligible under a bounded observation contract but must miss for a caller requiring v5. Retain durable change intent, triage ambiguous outcomes, retry/replay within budget and reconcile. For strict current/freshness breach, suspend affected cache serving and use bounded authoritative fallback/error.

------------------------------------------------------------------------

## 54. Failure 2 --- Invalidation Before Source Failure

Tabletop: pre-commit invalidation followed by source abort creates unnecessary churn; if the commit succeeds later, a reader can have repopulated old state. Model the known-floor transition only after committed evidence. Real source transaction abort/timeout and outbox atomicity tests are deferred.

------------------------------------------------------------------------

## 55. Failure 3 --- Stale Loader Race

Offline: use the demo's delayed v1 after applied v2 invalidation, before v2 fill. Naive delete-only accepts old state; guarded fill returns OLD and read returns None. Do not return rejected source snapshot. Actual concurrent fill/write/invalidation scheduling requires isolated staging.

------------------------------------------------------------------------

## 56. Failure 4 --- Duplicate Event

Offline: a duplicate matching v2 event preserves state and deadline. Check duplicate deletion no-op and contradictory equal revision conflict. For real broker delivery, crash before and after Redis response/ack in a separate staged test.

------------------------------------------------------------------------

## 57. Failure 5 --- Out-of-Order Events

Offline: v3 then v2 leaves the floor at v3. Randomized tests deliver complete revision events/snapshots in arbitrary order. Delta events, cross-entity ordering, and retention gaps require separate source/projection rehydration validation.

------------------------------------------------------------------------

## 58. Failure 6 --- Lost Event

Offline/tabletop: model lost v5 event, then supply a verified v5 event for reconciliation. Hard expiration is independent of known floor. A replayable stream/CDC offset and retained source history must be demonstrated in deployed staging; if unavailable, fence and recover.

------------------------------------------------------------------------

## 59. Failure 7 --- Consumer Down

Tabletop: assume a stopped consumer while commits continue. Record oldest pending age, backlog, retention coverage, source/Redis admission and stale-serving threshold; disable affected serving when required. Resume by bounded claims/replay from confirmed checkpoints, verify catch-up and sampled source versions. Actual consumer restart, delivery and throughput remain deferred.

------------------------------------------------------------------------

## 60. Failure 8 --- Redis Unavailable

Tabletop: source commit survives Redis unavailable/unknown apply. Keep durable intent unacknowledged, restrict stale serving, retry with idempotency/backoff and verify source through transaction status. Do not roll back a committed source mutation merely because a derived cache is down. A real Redis/TLS/ACL/failover test is deferred.

------------------------------------------------------------------------

## 61. Failure 9 --- Hot-Key Invalidation

Tabletop: assume a hot-key invalidation. Admission, single-flight and finite wait should limit regeneration; version/epoch fencing must reject late loaders. No high-QPS load is generated here. Separate staging test requires load/latency/error/source budgets and ticket.

------------------------------------------------------------------------

## 62. Failure 10 --- Delete Resurrection

Offline: v3 delete and delayed v2 reject resurrection; losing guard rejects all reads/writes until a fresh authoritative checkpoint/fenced epoch, and old ticket cannot fill a new generation. Verify same-version inconsistent create/delete conflict and authoritative recreate v4. A restored old-but-present guard requires external fencing; actual failover/restore and delayed replica tests remain deferred.

------------------------------------------------------------------------

# Part 45 --- Troubleshooting

## 63. Cache Shows Old Data

Check:

``` text
source version
cache version
TTL
last invalidation
consumer lag
event version
refresh path
in-flight loaders
```

Start from scoped source version and trusted observation age, not just Redis TTL. Verify guard epoch/floor and tombstone, L1s and source replica consistency. If known-obsolete/unauthorized/hard-expired data can be served, suspend affected cache paths immediately and escalate; avoid exposing sensitive payloads during diagnostics.

------------------------------------------------------------------------

## 64. Invalidation Succeeded but Stale Data Returned

Investigate stale repopulation:

``` text
reader started before update
source read old value
invalidation completed
reader populated old value afterward
```

Delete success alone does not rule this out.

Confirm whether the payload and revision guard were both deleted or floor lost/reset. Check writer's captured epoch/revision vs applied floor and whether caller returned a rejected fill. Redis delete return values alone are not evidence of correctness.

------------------------------------------------------------------------

## 65. Staleness Appears Intermittent

Check:

``` text
multiple app instances
race conditions
event ordering
cache key variants
multiple derived caches
replicas/read paths
```

Check generation rollout/rollback, older-but-present restored state, session minimum propagation, L1 invalidation/reconnect, per-shard roles and event checkpoint continuity. Do not compare unrelated entity revisions.

------------------------------------------------------------------------

## 66. Consumer Lag Increasing

Check:

``` text
event arrival rate
consumer throughput
Redis latency
source/event schema errors
retries
poison messages
downstream throttling
```

Measure oldest event age and lag by partition; rate-limit catch-up, preserve pending state, validate retention and source headroom. Never skip a poison event for a critical projection without fencing/reconciling affected scope.

------------------------------------------------------------------------

## 67. Invalidations Missing

Check:

``` text
event creation
broker delivery
consumer subscription
offset/checkpoint
filter logic
key mapping
Redis command result
```

Check source commit and outbox/CDC source position, broker retention, checkpoint acknowledgement ordering, missing/erroneous guard and dependent-view progress. Ambiguous reply != success. Reconcile through known authoritative checkpoint before resuming after a gap.

------------------------------------------------------------------------

## 68. Deletes Reappear

Strongly investigate:

``` text
in-flight old loaders
out-of-order events
missing tombstone/version guard
old retry queue
```

Check tombstone retention, guard eviction/rollback, epoch reuse, delete/recreate revision reuse, and any old-generation or bypass path. Stop resurrection immediately; a bulk flush could discard protective metadata and increase source load. Follow the scoped runbook.

------------------------------------------------------------------------

## 69. Too Many Cache Deletes

Check whether one source update fans out to many derived cache keys.

Review cache granularity and dependency design.

Inspect duplicate-event handling and same-revision no-op, broad dependencies and repeated replay. Reduce unnecessary churn only after correctness is proven for the full dependency graph.

------------------------------------------------------------------------

# Part 46 --- Production Runbooks

## 70. Runbook --- Stale Cache Incident

``` text
1. Identify affected entity/key pattern.
2. Confirm authoritative source value/version.
3. Read cached value/version safely.
4. Check TTL.
5. Check invalidation event.
6. Check consumer lag/errors.
7. Check stale-loader race.
8. Invalidate affected cache safely.
9. Protect source during regeneration.
10. Verify new version is cached.
11. Identify propagation failure.
12. Add preventive control.
```

Owner: application on-call, data/source owner, event pipeline owner and DBRE/SRE. Immediately stop known-obsolete/unauthorized or hard-expired serving via approved bounded authoritative fallback or error. Do not blindly delete version guards. Preserve scoped evidence, advance known floor with verified revision and conditional target remediation, validate derived/L1 views, source health and recovery over the agreed observation window. Canary repair; rollback deployment only to a validated compatible generation, never to an old floor.

------------------------------------------------------------------------

## 71. Runbook --- Invalidation Consumer Lag

``` text
1. Measure lag.
2. Measure event arrival rate.
3. Measure processing rate.
4. Check Redis latency/errors.
5. Check poison/retry events.
6. Scale consumers if partitioning/order semantics permit.
7. Protect Redis/source during catch-up.
8. Replay from safe checkpoint.
9. Validate cache versions.
10. Confirm lag returns to target.
```

Use confirmed commit-to-applied/oldest-pending metrics and actual retention headroom. Stop stale serving when required, cap catch-up and retries with backpressure. Acknowledge after confirmed safe complete outcome and dependent-view progress, not after receipt. If replay continuity is lost, fence affected scope and build an authoritative checkpoint plus catch-up before reopening. Recovery requires accepted lag, no correctness violations and source/Redis budgets sustained.

------------------------------------------------------------------------

## 72. Runbook --- Lost Invalidation

``` text
1. Confirm source changed.
2. Confirm cache remains old.
3. Find expected event.
4. Determine where propagation stopped.
5. Invalidate/reconcile affected key.
6. Check adjacent events/entities.
7. Validate replay/checkpoint.
8. Confirm TTL safety net.
9. Repair delivery path.
10. Add alert/reconciliation if missing.
```

Source/event owner verifies gap and retention. If missing history, do not guess offsets/replay blindly or reinitialize from an old cache. Suspend affected serving, fence generation, bootstrap from authoritative source including deletes and ordered change catch-up, then verify projections before resuming. Track ticket/checkpoint and sanitized evidence.

------------------------------------------------------------------------

## 73. Runbook --- Delete Resurrection

``` text
1. Confirm source record is deleted.
2. Inspect cached version/state.
3. Identify delayed writer/loader.
4. Stop unsafe repopulation path.
5. Apply current tombstone/version.
6. Reject older writes.
7. Clear stale derived representations.
8. Test concurrent delete/read race.
9. Add version guard.
10. Validate no resurrection.
```

Treat unauthorized/deleted record exposure as an escalation according to data/security policy. Stop old loaders and affected cache serving; never remove the protective floor with the payload. Apply durable authoritative deletion checkpoint and new fenced epoch if guard is suspect. Verify positive and negative/derived/L1 paths, actual delete/recreate races, replay, restore and source health; resume only on owner sign-off. Tombstone metadata is not proof of physical deletion.

------------------------------------------------------------------------

## 74. Runbook --- Hot-Key Invalidation

``` text
1. Measure key request rate.
2. Confirm invalidation requirement.
3. Confirm source capacity.
4. Enable/verify single-flight.
5. Invalidate/update safely.
6. Allow one controlled regeneration.
7. Monitor source latency.
8. Monitor cache misses.
9. Verify new version.
10. Confirm hit ratio recovers.
```

Use known revision publishing and no stale service across a known floor. If source saturation occurs, stop/reduce refresh/retry via approved controls and use budgeted fallback/error, not unconstrained bypass. Verify latency, queue, request and source budget recovery. Avoid broad key deletion; canary and roll back only compatible policy/configuration.

------------------------------------------------------------------------

# Part 47 --- Consistency Design Template

## 75. Fields

``` text
Service:
Source of truth:
Entity:
Cache key/pattern:
Cached representation:
Freshness requirement:
Read-your-write required?:
TTL:
Invalidation trigger:
Invalidation method:
Update vs. delete cache?:
Version field:
Version ordering:
Delete/tombstone strategy:
Event transport:
Replay supported?:
Duplicate handling:
Out-of-order handling:
Consumer lag target:
Reconciliation method:
Source protection:
Owner:
```

Additional required fields: source consistency/observation provenance; trusted scope and incarnation; hard age and response clock/transit margin; floor/tombstone storage and budget; monotonicity/precision/identity rules; generation fencing and recovery after guard loss or rollback; session minimum mechanism; dependency progress and checkpoint semantics; retention/replay gap procedure; DLQ ownership; fail-closed fallback; source headroom; SLO measurement, stop thresholds, rollback/acceptance evidence and application/data/DBRE/event owners.

------------------------------------------------------------------------

# Part 48 --- Dependency Mapping

## 76. Derived Cache Inventory

``` text
Source entity:
  -> entity cache:
  -> summary cache:
  -> list/search cache:
  -> dashboard cache:
  -> tenant aggregate:
```

For each representation document:

``` text
key pattern
owner
TTL
invalidation trigger
rebuild cost
```

For each representation record complete identity (tenant, authorization, query/filter, schema and namespace), whether projection revision orders membership/deletion, invalidation fan-out/progress, L1 and negative-cache dependencies, source recompute cost, and targeted validation. Include correctness during concurrent writes, partial fan-out, replay and generation cutover; inventory is not sufficient without tests.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 77. Consistency Engineering

-   [ ] Source of truth explicitly documented.
-   [ ] Cache is classified as derived or authoritative.
-   [ ] Freshness requirement documented.
-   [ ] Read-your-write requirement documented.
-   [ ] Update/invalidation ordering defined.
-   [ ] Stale-repopulation race tested.
-   [ ] Version-aware protection implemented where required.
-   [ ] Delete resurrection tested.
-   [ ] Tombstone strategy defined where required.
-   [ ] TTL safety net exists.
-   [ ] Event duplicates handled.
-   [ ] Out-of-order events handled.
-   [ ] Event lag monitored.
-   [ ] Lost-event recovery exists.
-   [ ] Consumer-down recovery tested.
-   [ ] Redis-unavailable invalidation path tested.
-   [ ] Reconciliation strategy documented.
-   [ ] Derived-cache dependency map exists.
-   [ ] Hot-key invalidation source protection tested.
-   [ ] Production runbooks validated.

-   [ ] Guard survives payload expiry or recovery fences missing/suspect/restored guards; no automatic fallback to floor zero.
-   [ ] Equal-version conflicts, numeric precision and non-reused source revision/incarnation plus epoch tested.
-   [ ] Source observation/deadline, session scope/minimum and response checks documented; strict-current paths bypass/use proven source consistency.
-   [ ] Actual deployed version, TLS/ACL/topology, atomic behavior and unknown outcomes tested in approved staging.
-   [ ] Source commit/outbox/CDC catch-up, pending/replay/ack, checkpoint gaps, loss/failover/restore, L1 and fan-out tested with recorded evidence.
-   [ ] Business/data and application/event/DBRE owners approve fallback and recovery gates.

All boxes are deployment acceptance requirements, not marked passed by the offline validation.

------------------------------------------------------------------------

# Knowledge Validation

## 78. Questions

You should be able to answer:

1.  Why does caching create a consistency problem?
2.  What is the source of truth?
3.  What is cache-aside?
4.  Why is source-update-then-invalidate common?
5.  What is the stale-repopulation race?
6.  Why does successful deletion not prevent stale repopulation?
7.  What is a version-aware cache write?
8.  Why must compare-and-write be atomic, and why is a retained floor necessary even if the payload is missing?
9.  What are versioned key names?
10. What is namespace versioning?
11. What is a tombstone?
12. Under what guard-retention and recovery conditions can a tombstone prevent delete resurrection?
13. Why is TTL still useful with event-driven invalidation?
14. What fields belong in an invalidation event?
15. Why must event processing be idempotent?
16. What happens with out-of-order events?
17. What is invalidation lag?
18. How can lost events be recovered?
19. Why should Redis Pub/Sub not automatically be assumed to provide
    durable replay?
20. What is CDC-based invalidation?
21. What is the dual-write problem?
22. What is a transactional outbox?
23. What is reconciliation?
24. Why must a consistency requirement be stated precisely?
25. What is read-your-write, and how does a caller revision minimum handle an event gap?
26. Why are multiple derived cache representations difficult?
27. Why avoid wildcard production deletion?
28. Why is hot-key invalidation dangerous?
29. Why does big-key regeneration matter?
30. What must pass before cache consistency is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 79. Lab Completion

-   [ ] Run the dependency-free model and compare section 45 output.
-   [ ] Save `test_chapter20.py` alongside the model; run the offline regression tests with assertions enabled (not Python -O).
-   [ ] Explain the stale-loader race before a newer payload exists, equal-version duplicates/conflicts, tombstone, epoch loss/recovery and caller minimum.
-   [ ] Work through the ten offline/tabletop failure cases; distinguish actual measured behavior from the model.
-   [ ] Complete dependency mapping, consistency and fallback design, and runbook walkthrough.
-   [ ] If approved, separately execute the optional synthetic live marker test with verified TLS and record results.
-   [ ] Complete actual distributed acceptance (source transaction/outbox/CDC, delivery/ack, fan-out/L1, concurrency, failover, source admission and recovery) in controlled staging.

```python
from chapter20_model import *
from random import Random

checks = 0
def check(condition):
    global checks
    assert condition
    checks += 1

S = "tenant-a/item-1"
g = Guard(S)
s1 = Snapshot(S, 1, False, 0)
t1 = g.recover(s1, authorized=True, epoch="epoch1")
check(g.fill(t1, s1, now=0, authoritative=True) == "FILLED")
initial = g.state
check(g.fill(t1, s1, now=1, authoritative=True) == "DUPLICATE")
check(g.state == initial)
check(g.read(t1, now=1) == 1)
check(g.read(t1, now=1, min_rev=2) is None)
check(g.read(Ticket("other", "epoch1"), now=1) is None)
check(g.event(t1, scope=S, rev=2, deleted=False) == "APPLIED")
check(g.fill(t1, s1, now=1, authoritative=True) == "OLD")
check(g.read(t1, now=1) is None)
s2 = Snapshot(S, 2, False, 1)
check(g.fill(t1, s2, now=1, authoritative=True) == "FILLED")
before = g.state
check(g.event(t1, scope=S, rev=2, deleted=False) == "DUPLICATE")
check(g.state == before)
check(g.event(t1, scope=S, rev=2, deleted=True) == "CONFLICT")
check(g.event(t1, scope=S, rev=3, deleted=True) == "APPLIED")
check(g.fill(t1, s2, now=2, authoritative=True) == "OLD")
check(g.fill(t1, Snapshot(S,3,False,2), now=2, authoritative=True) == "CONFLICT")
check(g.event(t1, scope=S, rev=2, deleted=False) == "OLD")
check(g.event(t1, scope=S, rev=3, deleted=True) == "DUPLICATE")
check(g.read(t1, now=2) is None)
g.lose_guard()
check(g.fill(t1, s2, now=3, authoritative=True) == "NO_GUARD_OR_EPOCH")
check(g.event(t1, scope=S, rev=4, deleted=False) == "NO_GUARD_OR_EPOCH")
t2 = g.recover(Snapshot(S,3,True,3), authorized=True, epoch="epoch2")
check(g.fill(t1, Snapshot(S,4,False,3), now=3, authoritative=True) == "NO_GUARD_OR_EPOCH")
check(g.fill(t2, Snapshot(S,4,False,3), now=3, authoritative=True) == "FILLED")
check(g.read(t2, now=60002) == 4)
check(g.read(t2, now=60003) is None)
check(g.state.floor == 4)  # expiry is not loss of floor
check(g.fill(t2, s2, now=60003, authoritative=True) == "INVALID")
check(g.fill(t2, Snapshot(S,4,False,60003), now=60003, authoritative=True) == "FILLED")
check(g.fill(t2, Snapshot(S,5,False,60003), now=60003, authoritative=False) == "INVALID")
check(g.fill(t2, Snapshot("other",5,False,60003), now=60003, authoritative=True) == "INVALID")
check(g.event(t2, scope="other", rev=5, deleted=False) == "INVALID")
check(g.event(t2, scope=S, rev=MAX_REV+1, deleted=False) == "INVALID")
check(g.event(t2, scope=S, rev=9007199254740992, deleted=False) == "APPLIED")
check(g.event(t2, scope=S, rev=9007199254740993, deleted=True) == "APPLIED")
check(g.event(t2, scope=S, rev=9007199254740992, deleted=False) == "OLD")

# Deterministic randomized deliveries of committed full revision events and snapshots.
rng = Random(20)
for trace in range(200):
    g = Guard(S)
    statuses = {0: False}
    t = g.recover(Snapshot(S,0,False,0), authorized=True, epoch=f"e{trace}")
    for now in range(1, 101):
        # Source changes independently of delivery. Revisions never reused.
        statuses[now] = rng.choice((False, True))
        rev = rng.randrange(now+1)
        before = g.state
        if rng.choice((False,True)):
            result = g.event(t, scope=S, rev=rev, deleted=statuses[rev])
        else:
            result = g.fill(t, Snapshot(S,rev,statuses[rev],now),
                            now=now, authoritative=True)
        after = g.state
        check(after.floor >= before.floor)
        check(after.floor <= now)
        if result in ("OLD", "DUPLICATE", "INVALID", "CONFLICT"):
            check(after == before)
        check((after.kind == "D") == statuses[after.floor])
        read = g.read(t, now=now, min_rev=before.floor)
        check(read is None or (read == after.floor and not statuses[read]))
        check(g.read(t, now=now, min_rev=now+1) is None)
print(f"{checks} deterministic model assertions passed")
```

```bash
python test_chapter20.py
```

Review evidence (2026-12-22): Python 3.12 compilation and demo output verified; 116,583 deterministic model assertions passed, including 200 seeded traces of 100 steps. A separate Lua 5.4 mocked Redis API harness passed 3,676 assertions including 1,200 differential transition steps and mocked live wrapper success/ambiguous-create/eval/cleanup cases. A mock Lua 5.4 runtime is not Redis's deployed Lua 5.1, engine or wire protocol. Actual Redis/redis-py/TLS/ACL, live concurrency, source, broker/CDC, replication/failover, performance and recovery remain unverified. No real workload or source traffic was generated.

------------------------------------------------------------------------

# 80. Lab Cleanup

The offline model/tests create no Redis keys. The optional live runner creates exactly one random-prefix, 120-second synthetic guard marker using NX PXAT; it removes only its confirmed owned key and verifies absence. On ambiguous create/cleanup, stop and isolate the disposable database for the owner; do not scan/delete prefixes, delete unowned keys, issue shared FLUSHDB/FLUSHALL, or expose key/credential/payload details. Never remove a production revision guard as a cleanup shortcut; its lifecycle depends on authoritative recovery and stale-writer fencing.

------------------------------------------------------------------------

# 81. Key Takeaways

1.  Redis cache state is normally derived state, not the source of
    truth.
2.  Cache invalidation must begin with clear ownership.
3.  Source-update-then-invalidate is common but does not eliminate all
    races.
4.  In-flight readers can repopulate stale data after successful
    invalidation.
5.  An atomic, trusted retained floor rejects known older revisions even when the payload is absent; it does not prove source currency.
6.  Version comparisons must be atomic where concurrent writers race.
7.  Tombstones can prevent known deleted data from being resurrected only with safe retention/recovery and incarnation fencing.
8.  An independently enforced original observation deadline bounds reuse; TTL does not prove freshness.
9.  Event-driven invalidation introduces duplicates, ordering, lag, and
    delivery failure.
10. Consumers should be idempotent.
11. Older out-of-order events must not overwrite newer state.
12. Durable replay requirements must be matched to the event transport.
13. CDC can align cache propagation with committed source changes but
    still requires lag/error handling.
14. Dual writes create a failure gap between source commit and event
    publication.
15. Transactional outbox and CDC are common approaches to reducing that
    gap.
16. Bounded source-backed reconciliation can detect divergence in its covered scope; missing/suspect floors require fenced recovery.
17. "Consistent" must be replaced with a measurable freshness/ordering
    contract.
18. Multiple derived cache representations require dependency mapping.
19. Hot-key invalidation requires source protection during regeneration.
20. Production readiness requires versioning, observability, recovery,
    race testing, and runbooks.

------------------------------------------------------------------------

# 82. References

Reviewed Redis and architecture references (2026-12-22). Check deployed Redis Software, source, broker and connector support rather than assuming Redis Open Source latest behavior in every topology:

- [GET](https://redis.io/docs/latest/commands/get/)
- [SET](https://redis.io/docs/latest/commands/set/)
- [DEL](https://redis.io/docs/latest/commands/del/)
- [UNLINK](https://redis.io/docs/latest/commands/unlink/)
- [EXPIRE](https://redis.io/docs/latest/commands/expire/)
- [TTL](https://redis.io/docs/latest/commands/ttl/)
- [SCAN](https://redis.io/docs/latest/commands/scan/)
- [Lua scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [Lua API](https://redis.io/docs/latest/develop/programmability/lua-api/)
- [Redis Pub/Sub delivery](https://redis.io/docs/latest/develop/pubsub/)
- [Redis Streams](https://redis.io/docs/latest/develop/data-types/streams/)
- [XREADGROUP](https://redis.io/docs/latest/commands/xreadgroup/)
- [XACK](https://redis.io/docs/latest/commands/xack/)
- [XAUTOCLAIM](https://redis.io/docs/latest/commands/xautoclaim/)
- [Multi-key operations](https://redis.io/docs/latest/develop/using-commands/multi-key-operations/)
- [Cache-aside](https://redis.io/docs/latest/develop/use-cases/cache-aside/)
- [Key eviction](https://redis.io/docs/latest/develop/reference/eviction/)
- [Replication](https://redis.io/docs/latest/operate/oss_and_stack/management/replication/)
- [Redis Software command compatibility](https://redis.io/docs/latest/operate/rs/references/compatibility/commands/)
- [Redis Software observability](https://redis.io/docs/latest/operate/rs/monitoring/observability/)
- [Client-side caching](https://redis.io/docs/latest/develop/reference/client-side-caching/)
- [WAIT](https://redis.io/docs/latest/commands/wait/)
- [Transactional outbox (Microservices.io architecture pattern)](https://microservices.io/patterns/data/transactional-outbox.html)
- [Idempotent consumer (Microservices.io architecture pattern)](https://microservices.io/patterns/communication-style/idempotent-consumer.html)
- [Debezium outbox event router](https://debezium.io/documentation/reference/transformations/outbox-event-router.html)

Version floors, epochs, observation deadlines, outboxes, CDC and reconciliation are application/distributed-system design patterns. The examples intentionally assume a complete single-entity revision order and a trustworthy current generation, not globally ordered writes or a consistency guarantee. See [Chapter 21](21-redis-pipelining-batching-round-trip-optimization.md) for batching tradeoffs.

------------------------------------------------------------------------

# Next Chapter

**[Chapter 21 --- Redis Pipelining, Batching & Round-Trip Optimization](21-redis-pipelining-batching-round-trip-optimization.md)**

Chapter 21 will cover:

-   network round trips
-   pipelining fundamentals
-   batching
-   throughput vs. latency
-   pipeline sizing
-   memory/backpressure
-   partial failures
-   cluster/shard considerations
-   transactional differences
-   client behavior
-   observability
-   failure injection
-   troubleshooting
-   production runbooks
-   acceptance validation
