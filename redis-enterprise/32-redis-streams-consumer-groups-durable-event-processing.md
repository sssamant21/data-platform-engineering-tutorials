# Chapter 32 — Redis Streams, Consumer Groups & Durable Event Processing

[← Previous · 31](31-redis-pubsub-messaging-real-time-event-delivery.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 33 →](33-redis-streams-reliability-retry-dlq-recovery-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 4 — Messaging, Persistence, HA & Geo\
**Level:** Intermediate → Production Redis Stream Processing
Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Stream creation, event production, stream IDs, blocking
reads, consumer groups, acknowledgments, pending entries,
abandoned-message recovery, claiming, idempotency, poison-message
handling, retention, trimming, lag, backpressure, failure injection,
observability, troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Redis Streams retain ordered entries under a key. A billing group and a reporting group can consume the same stream independently. Within billing, workers divide newly delivered entries. If a worker fails, the group can use pending delivery records to recover unfinished work while the payload still exists.

By the end of this chapter you should be able to choose a start position, distinguish retained entries from unfinished work, acknowledge a committed outcome, recover pending entries and size retention for an outage. The lab tests duplicate handling against a local transactional store and provides an optional Redis exercise.

------------------------------------------------------------------------

# 2. Core Production Principle

Treat retention, server durability and business completion as three separate guarantees. A retained entry can be read after a consumer disconnects. Surviving server failures depends on persistence, replication, failover and recovery configuration. Trimming, key expiry, eviction or deletion can remove the data. A successful XADD reply alone cannot establish a zero-loss recovery objective.

An at-least-once processing design requires recoverable state, retained payloads, explicit acknowledgment and an active retry path. Repeated delivery can still occur. Protect the business effect at the system that commits it.

------------------------------------------------------------------------

# Part 1 --- Pub/Sub vs. Streams

## 3. Fundamental Difference

[Chapter 31](31-redis-pubsub-messaging-real-time-event-delivery.md) covers live Pub/Sub fan-out. Choose a stream when readers need retained history or independent checkpoints. Within a group, acknowledgment belongs to that group. It leaves other groups' delivery state independent.

------------------------------------------------------------------------

# Part 2 --- Stream

## 4. Append-Oriented Structure

Example stream:

``` text
orders.events
```

Entries are appended:

``` text
event 1
event 2
event 3
...
```

------------------------------------------------------------------------

# Part 3 --- `XADD`

## 5. Add an Entry

The following command examples illustrate Redis protocol arguments. Use the isolated driver in §72 for live work. In a shell, quote special arguments such as `*`, `>` and `$` to avoid expansion or redirection.

```redis
XADD <stream> * event_id e1 event_version 1 order_id 1001
```

The asterisk requests a generated ID. A missing stream is created by default. The application chooses field names and validates their meaning.

------------------------------------------------------------------------

# Part 4 --- Stream IDs

## 6. Structure

A generated ID such as `1712345678901-0` has a millisecond component and a sequence component. IDs increase within a stream. They are not consecutive integers or a global clock. Compare both components numerically. A producer-supplied ID or a server clock adjustment can make the first component unsuitable for business-time calculations.

------------------------------------------------------------------------

# Part 5 --- Business Event ID

## 7. Separate Identity

Assign a stable event ID before the first append and preserve it across uncertain retries. If an XADD reply is lost, repeating an ordinary XADD with an auto-generated ID may append the same event twice. Distinct stream IDs can carry one business event. Use a durable producer record or transactional outbox where a database update and publication must be reconciled.

------------------------------------------------------------------------

# Part 6 --- `XRANGE`

## 8. Inspect Entries

Use `XRANGE <stream> - + COUNT 10` to inspect a bounded first page. Range endpoints are inclusive by default. On versions supporting exclusive ranges, begin the next page with `(<last-id>`. Limit bytes and redact fields before sharing evidence.

------------------------------------------------------------------------

# Part 7 --- `XREVRANGE`

## 9. Recent Entries

Use `XREVRANGE <stream> + - COUNT 10` for the ten most recent retained entries in reverse ID order. Inspect only approved synthetic payloads in the lab.

------------------------------------------------------------------------

# Part 8 --- `XLEN`

## 10. Stream Length

XLEN counts retained entries. Acknowledging work with XACK does not reduce that count. A healthy group can have zero pending deliveries while the stream contains millions of retained entries.

------------------------------------------------------------------------

# Part 9 --- `XREAD`

## 11. Basic Read

Use `XREAD COUNT 10 STREAMS <stream> 0-0` for entries strictly after 0-0. Persist the last successfully processed ID per stream. Advance only through the contiguous completed prefix if handlers finish out of order. XREAD has no server-managed pending list.

------------------------------------------------------------------------

# Part 10 --- Blocking Read

## 12. `BLOCK`

In `XREAD BLOCK 500 COUNT 10 STREAMS <stream> $`, the block interval is in milliseconds. A timeout without data is a normal idle result. BLOCK 0 waits indefinitely. Use finite waits that leave room for network delay, shutdown and the client socket timeout.

------------------------------------------------------------------------

# Part 11 --- `$` Semantics

## 13. New Messages

Use $ once to start at the current end when discarding history is intentional. Continuing with $ can skip entries appended between requests. After receiving data, pass the last completed ID. To establish a stable start even across an initial timeout, capture the current tail ID with a bounded XREVRANGE, use 0-0 for an empty stream and resume from that explicit ID.

------------------------------------------------------------------------

# Part 12 --- Consumer Groups

## 14. Purpose

Each consumer group maintains its own last-delivered position and Pending Entries List (PEL). New work is divided among requesting consumers within the group. Delivery order does not guarantee completion order. Partition by entity or validate source revisions when concurrent changes must be applied in sequence.

------------------------------------------------------------------------

# Part 13 --- Create Group

## 15. `XGROUP CREATE`

Use `XGROUP CREATE <stream> order-workers 0-0 MKSTREAM` to make retained history eligible. MKSTREAM creates an empty stream if needed. Treat BUSYGROUP as evidence that the name exists. Verify the deployment, group purpose and position before proceeding. Never reset an existing group automatically on startup.

------------------------------------------------------------------------

# Part 14 --- Start at Latest

## 16. `$`

As an alternative at group creation, `XGROUP CREATE <stream> order-workers $ MKSTREAM` starts after the current tail. Existing entries remain stored but are skipped by this group's ordinary new-work reads. Choose one creation policy.

------------------------------------------------------------------------

# Part 15 --- Consumer Identity

## 17. Unique Consumer Names

Example:

``` text
worker-1
worker-2
worker-3
```

In Kubernetes, consumer names should avoid accidental collisions between
simultaneously active instances.

Possible input:

``` text
pod name
instance ID
```

------------------------------------------------------------------------

# Part 16 --- `XREADGROUP`

## 18. Read New Work

Use `XREADGROUP GROUP order-workers worker-1 COUNT 10 BLOCK 500 STREAMS <stream> >` to request new work. Without an explicit claim option, > excludes entries already delivered to this group. Repeating it cannot recover an abandoned pending entry.

An explicit ID such as 0-0 selects pending entries assigned to the named consumer with IDs above that cursor. Advance through that consumer's history using returned IDs. BLOCK is ignored for this history path. A new consumer identity must claim abandoned work from other identities.

------------------------------------------------------------------------

# Part 17 --- Pending Entries

## 19. Delivery Before ACK

By default delivery adds an entry to the group's PEL before the handler commits. NOACK skips that tracking for new work, making it unsuitable for this recovery design. A connection can fail after Redis records delivery but before the application receives it. Monitor pending work even when the worker reports no events.

------------------------------------------------------------------------

# Part 18 --- `XACK`

## 20. Acknowledge Success

Use `XACK <stream> order-workers <delivered-id>` only after committing the required outcome. Check the number of pending IDs actually removed. Zero for a single ID can mean another attempt already acknowledged it or the ID was never pending in that group. A timeout leaves acknowledgment uncertain. Reconcile group state and the durable receipt before repeating business work.

------------------------------------------------------------------------

# Part 19 --- ACK Timing

## 21. Critical

Bad pattern:

``` text
read
ACK
process
```

If the process crashes after ACK but before business work completes,
recovery may not know that processing was incomplete.

Safer pattern:

``` text
read
process successfully
ACK
```

but this can still produce duplicate processing if the business work
succeeds and the consumer crashes before ACK.

Therefore:

``` text
idempotency is essential
```

------------------------------------------------------------------------

# Part 20 --- At-Least-Once Processing Effect

## 22. Duplicate Possibility

Sequence:

``` text
consumer processes event
business write succeeds
consumer crashes
XACK never happens
message is reclaimed
another consumer processes it again
```

The application must tolerate this.

------------------------------------------------------------------------

# Part 21 --- Idempotency

## 23. Event ID

Within a single authoritative transaction, insert a receipt under a unique logical event identity and apply the effect only on first insertion. Check that a repeated ID represents the same operation. Scope uniqueness by tenant, source and logical subscriber as needed. Keep receipts through the longest replay horizon.

An independent external API call cannot join this local transaction automatically. Use the destination's idempotency facilities or a durable outbox and reconciliation protocol.

------------------------------------------------------------------------

# Part 22 --- Redis Idempotency Record

## 24. Cache/Coordination Example

A separate SET NX marker before the business commit can suppress required work after a crash. Setting it afterward leaves a duplicate window. Expiry, eviction or failover can also erase the marker. Use it only for bounded suppression where these risks are acceptable. Section 69 demonstrates a receipt and effect in one transaction.

------------------------------------------------------------------------

# Part 23 --- `XPENDING`

## 25. Inspect Pending Work

Use `XPENDING <stream> order-workers` for the group summary and `XPENDING <stream> order-workers - + 10` for up to ten records with ID, consumer, delivery idle milliseconds and delivery count. The first page is ordered by ID. The smallest ID need not have the longest idle time.

------------------------------------------------------------------------

# Part 24 --- Pending Entry List

## 26. PEL

The PEL helps identify:

``` text
messages delivered but not ACKed
stuck consumers
abandoned work
slow processing
```

------------------------------------------------------------------------

# Part 25 --- Consumer Crash

## 27. Recovery Requirement

A restarted worker may resume its own pending history under the same exclusive consumer identity. A replacement with a different name needs a recovery path. Do not use XGROUP DELCONSUMER to clean up an owner with pending work. Claim or resolve those entries first or they can become unclaimable.

------------------------------------------------------------------------

# Part 26 --- Claiming Work

## 28. `XCLAIM`

XCLAIM transfers eligible pending IDs to another consumer. It cannot interrupt the prior handler. An old worker may commit later, and XACK takes a group and IDs without a consumer ownership token. Protect downstream effects against concurrent stale work. Never use a claim as a lock.

------------------------------------------------------------------------

# Part 27 --- `XAUTOCLAIM`

## 29. Automated Recovery

Redis 6.2 introduced XAUTOCLAIM. A bounded request is `XAUTOCLAIM <stream> order-workers recovery-worker 60000 0-0 COUNT 10`. The threshold is in milliseconds. COUNT limits claims, and the server can scan up to ten times that count looking for eligible records.

Process returned entries even when the next cursor is 0-0. Continue on an empty page with a nonzero cursor. A zero cursor finishes this pass only. Schedule future passes as other pending work becomes eligible.

The original reply contains a cursor and claimed entries. Redis 7.0+ also reports deleted IDs whose payloads no longer exist and removes their stale PEL references. Preserve those IDs for reconciliation. JUSTID changes the response shape and avoids incrementing the attempted-delivery counter. The lab uses full entries.

------------------------------------------------------------------------

# Part 28 --- Claim Threshold

## 30. Do Not Guess

Measure from delivery to confirmed ACK, including time waiting behind other items in the same batch, downstream retries and runtime pauses. A five-second threshold is unsafe for a worker whose normal p99 is 30 seconds. Even a threshold above p99 can overlap legitimate long-running work. Bound processing and make duplicate attempts safe.

------------------------------------------------------------------------

# Part 29 --- Recovery Worker

## 31. Pattern

Cap each recovery pass by pages, entry count, bytes, elapsed time and downstream capacity. Retain the returned cursor when pausing. Share the normal idempotent handler with claimed work. If a claim succeeds but the reply or handler fails, check the recovery worker's own pending entries. Schedule new reads and recovery fairly.

------------------------------------------------------------------------

# Part 30 --- Delivery Count

## 32. Retry Signal

The PEL delivery count can increase on history reads and claims without a corresponding handler failure. Idle time resets on redelivery. Keep a separate durable retry history for policy decisions. Distinguish first-seen age, last-delivery idle time and consumer inactivity.

------------------------------------------------------------------------

# Part 31 --- Poison Message

## 33. Definition

A poison message repeatedly fails processing due to:

``` text
invalid schema
bad business data
unsupported version
permanent downstream rejection
```

Blind infinite retry can block capacity.

------------------------------------------------------------------------

# Part 32 --- Retry Policy

## 34. Define

Specify:

``` text
retryable errors
non-retryable errors
max attempts
backoff
quarantine/dead-letter behavior
operator visibility
```

------------------------------------------------------------------------

# Part 33 --- Dead-Letter Pattern

## 35. Separate Stream

After a permanent failure or retry exhaustion, durably quarantine the record before acknowledging the original. Use a stable unique identity such as source generation, group and entry ID. Record a sanitized reason, attempts, timestamp, event ID and protected payload reference sufficient for authorized replay.

An XADD to a dead-letter stream followed by XACK can fail between the two calls. Make the handoff idempotent and reconcile uncertain outcomes. If quarantine fails, leave the original recoverable. A successful quarantine is an operational disposition, not a successful business effect.

------------------------------------------------------------------------

# Part 34 --- DLQ Is Not Resolution

## 36. Operations

A DLQ needs:

``` text
monitoring
ownership
triage
replay procedure
retention
```

Otherwise it becomes silent data loss with extra storage.

------------------------------------------------------------------------

# Part 35 --- Replay

## 37. Controlled

Replaying DLQ events should be:

``` text
idempotent
rate-limited
observable
authorized
```

Do not replay thousands of failures directly into a still-broken
dependency.

------------------------------------------------------------------------

# Part 36 --- Retention

## 38. Streams Grow

Without retention/trimming:

``` text
XLEN increases
memory increases
persistence grows
recovery grows
```

Define retention intentionally.

------------------------------------------------------------------------

# Part 37 --- `MAXLEN`

## 39. Trim by Length

A producer can include `MAXLEN ~ 100000` in XADD to request approximate length trimming. The threshold counts entries. It guarantees neither a time window nor preservation of outstanding work. Model peak rates and all consumer groups before enabling it.

------------------------------------------------------------------------

# Part 38 --- Exact vs. Approximate Trimming

## 40. Tradeoff

Exact trimming:

``` text
tighter length control
potentially more work
```

Approximate trimming:

``` text
allows some overshoot
often more efficient
```

Measure for the workload.

------------------------------------------------------------------------

# Part 39 --- `MINID`

## 41. Time/ID-Oriented Retention

Redis 6.2+ supports MINID on XTRIM and XADD. Exact MINID removes entries with IDs below the threshold. Approximate trimming can retain additional entries. An ID threshold is only a proxy for time when ID generation fits that assumption. Compute the cutoff from a validated clock and recovery policy.

------------------------------------------------------------------------

# Part 40 --- Retention vs. Pending

## 42. Critical Design Question

Under default reference handling, trimming can delete a pending payload while leaving its ID in the PEL. A history read can then yield missing data. Escalate and recover from an independent retained source. Never mark a missing payload as a completed effect.

Where Redis 8.2+ reference policies are supported, KEEPREF retains pending references, DELREF removes them with the payload, and ACKED restricts trimming to entries acknowledged by all groups. ACKED can leave a stream above the target when a group stalls. Check deployed feature support, slowest group, replay needs and capacity. None of these options protects the entire key from expiry or eviction.

------------------------------------------------------------------------

# Part 41 --- Lag

## 43. Meaning

| Signal | Meaning |
|---|---|
| XLEN | Entries retained in the stream |
| XINFO GROUPS lag | Estimated entries awaiting first delivery to that group |
| XPENDING count | Delivered entries still awaiting acknowledgment |
| Pending idle time | Time since last delivery or claim |
| Business completion age | Application measurement from event creation to committed outcome |

Group lag is available in Redis 7.0+ and can be null when Redis cannot estimate it, including after some deletions or arbitrary group positioning. Preserve unknown as unknown. Zero lag can coexist with a large PEL and stalled business processing.

------------------------------------------------------------------------

# Part 42 --- Backlog Growth

## 44. Capacity Signal

If arrivals outpace successful completion, unfinished work accumulates. A fast reader with slow handlers can move the backlog from undelivered entries into the PEL while reported lag falls. Track first deliveries, committed effects, duplicate dispositions, quarantines and acknowledgments separately.

------------------------------------------------------------------------

# Part 43 --- Throughput Equation

## 45. Simplified

If:

``` text
producer = 10,000 events/sec
consumer fleet = 8,000 events/sec
```

backlog grows approximately:

``` text
2,000 events/sec
```

until rates change.

------------------------------------------------------------------------

# Part 44 --- Consumer Scaling

## 46. Add Consumers

Within a consumer group, additional consumers can increase parallel
processing if:

``` text
work is parallelizable
downstream capacity exists
Redis/client capacity exists
```

Scaling consumers cannot fix a downstream database that is already
saturated.

------------------------------------------------------------------------

# Part 45 --- Batch Size

## 47. `COUNT`

Larger read batches can improve throughput but increase:

``` text
per-consumer work
processing duration
memory
duplicate exposure after crash
```

Benchmark batch sizes.

------------------------------------------------------------------------

# Part 46 --- Blocking Timeout

## 48. Balance

Use finite BLOCK intervals shorter than the socket read timeout with margin for scheduling and network delay. Stop issuing reads before the shutdown deadline. A client timeout is different from a Redis block timeout. A timed-out group request may already have created pending entries.

------------------------------------------------------------------------

# Part 47 --- Connection Model

## 49. Long-Lived Reads

Stream consumers commonly use long-lived/blocking connections.

Include these connections in Chapter 26 connection capacity planning.

------------------------------------------------------------------------

# Part 48 --- Kubernetes Consumer Identity

## 50. Pod Lifecycle

Consumers may disappear during:

``` text
deployment
node drain
OOM
crash
autoscaling
```

The group must recover pending work from dead instances.

------------------------------------------------------------------------

# Part 49 --- Graceful Shutdown

## 51. Goal

On shutdown:

``` text
stop accepting new work
finish bounded in-flight work
ACK completed work
leave unfinished work recoverable
close connection
```

Do not ACK unfinished work merely to make shutdown fast.

------------------------------------------------------------------------

# Part 50 --- Schema Versioning

## 52. Event Envelope

Example:

``` json
{
  "event_id": "uuid",
  "event_version": 1,
  "event_type": "order.created",
  "occurred_at": "timestamp",
  "payload": {}
}
```

Consumers should explicitly handle unsupported versions.

------------------------------------------------------------------------

# Part 51 --- Large Messages

## 53. Cost

Large stream entries affect:

``` text
memory
network
persistence
replication
consumer memory
retention capacity
```

Keep payloads bounded.

------------------------------------------------------------------------

# Part 52 --- Stream Key Design

## 54. One vs. Many Streams

Possible:

``` text
one stream/service
one stream/domain
one stream/tenant
```

Too many streams can increase operational complexity.

One global stream can create a hot key/workload concentration.

Choose based on routing, ordering, throughput, tenancy, and topology.

------------------------------------------------------------------------

# Part 53 --- Hot Stream

## 55. One Key

A Redis stream is a key.

An extremely high-throughput single stream can become a hot-key/shard
concern in a partitioned topology.

Validate architecture and throughput.

------------------------------------------------------------------------

# Part 54 --- Cluster Placement

## 56. Multi-Key Operations

Under standard Redis Cluster routing, multi-stream reads and multi-key scripts must meet same-slot requirements. A source and dead-letter stream can use a shared resource-specific tag where co-location is required. Verify the actual Redis Software policy. A single script prevents interleaving but cannot roll back earlier writes after a runtime error.

------------------------------------------------------------------------

# Part 55 --- Observability

## 57. Producer Metrics

Track:

``` text
stream_events_produced_total
stream_produce_errors_total
stream_event_bytes
stream_produce_duration_seconds
```

------------------------------------------------------------------------

## 58. Consumer Metrics

Track:

``` text
stream_events_received_total
stream_events_processed_total
stream_processing_errors_total
stream_ack_total
stream_processing_duration_seconds
stream_retries_total
stream_dlq_total
```

------------------------------------------------------------------------

## 59. Group Health

Track:

``` text
consumer lag
pending count
oldest pending age
consumer count
reclaimed messages
```

------------------------------------------------------------------------

## 60. Capacity

Track:

``` text
XLEN
stream memory
Redis memory
CPU
network
persistence
replication
```

------------------------------------------------------------------------

# Part 56 --- Hands-On Lab

## 61. Objectives

Run the offline SQLite exercise first. It tests rollback, restart, duplicate event IDs, quarantine and claim pagination. The optional live driver creates one disposable stream, performs a direct read and a group read, then transfers and acknowledges the pending entry. Retention and high-load failures are modeled separately.

------------------------------------------------------------------------

# Part 57 --- Prerequisites

## 62. Install

Use Python 3.12 with SQLite 3.24 or later and assertions enabled. The offline check uses a temporary database and the default transactional behavior with isolation_level DEFERRED. Do not enable autocommit. Save §§69 and 70 together and run `python check32.py`.

For §72 only, use [Chapter 11's connection helper](11-ttl-expiration-cache-freshness-engineering.md) with an approved disposable single-writer database supporting XAUTOCLAIM. Verify redis-py response shapes, binary replies, CA and hostname checks, scoped credentials, finite timeouts and disabled retries. Permit connection checks, EVAL, EXISTS, XADD, PEXPIRE, PTTL, XLEN, XREAD, XGROUP CREATE, XREADGROUP, XPENDING, XAUTOCLAIM and XACK where supported. Check script permissions in advance. Skip live work if these controls are unavailable.

------------------------------------------------------------------------

# Part 58 --- Isolated Producer

## 63. Add Events

Follow the live driver in §72. It rejects an existing run key, appends one versioned entry and assigns a 60-second lab expiry inside one script. A failure after XADD can leave an unexpired stream. The expiry is only for this disposable fixture. Expiring an operational stream would also remove its groups and pending state.

------------------------------------------------------------------------

# Part 59 --- Inspect

## 64. Commands

Expect XLEN 1 and one matching entry from XREAD starting at 0-0. XREAD does not create a group or modify the PEL. Verify the fields and ID without logging payloads.

------------------------------------------------------------------------

# Part 60 --- Create Group

## 65. Command

Create a fresh lab group at 0-0 after appending. Its first new-work read should include the existing entry. Starting at $ would skip this fixture. Treat an unexpected existing group as an inconclusive run.

------------------------------------------------------------------------

# Part 61 --- Read as Consumer

## 66. Command

The first consumer requests one entry using > with a 250 ms block. Compare the returned ID and fields with the producer's fixture. Stop this reader before recovery.

------------------------------------------------------------------------

# Part 62 --- Pending Inspection

## 67. Before ACK

The group summary must show one pending entry. Leaving it unacknowledged models a stopped consumer. XLEN is still one.

------------------------------------------------------------------------

# Part 63 --- ACK

## 68. Command

The recovery consumer verifies the expected synthetic fields and then acknowledges the delivered ID. Verification is the entire effect of this disposable read test. The transactional business example below has a separate commit boundary.

------------------------------------------------------------------------

# Part 64 --- Transactional Consumer

## 69. Create `chapter32_consumer.py`

Save as `chapter32_consumer.py`. The sink expects normalized text fields and one controlled event type. A real adapter must validate bytes, field sizes, tenant identity and schema before calling it. The claim helper delegates handling to a callback. Its four-page cap is a teaching limit.

```python
import sqlite3


def schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS receipts(event TEXT PRIMARY KEY, item TEXT);
        CREATE TABLE IF NOT EXISTS totals(item TEXT PRIMARY KEY, n INTEGER);
        CREATE TABLE IF NOT EXISTS quarantine(
            source TEXT, entry TEXT, reason TEXT, PRIMARY KEY(source, entry));
    """)


def handle(db, source, entry, fields, ack, fault=None):
    # One synthetic tenant, group and effect type. IDs are stable strings.
    if not isinstance(fields, dict) or not fields:
        raise ValueError("missing payload: reconcile")
    event, item = fields.get("event_id"), fields.get("order_id")
    if not all(type(x) is str and x.isascii() and x.isalnum() and 1 <= len(x) <= 32
               for x in (event, item)):
        raise ValueError("invalid identity")
    with db:
        if fields.get("event_version") != "1":
            if fields.get("event_version") != "999":
                raise ValueError("unclassified schema")
            db.execute("INSERT INTO quarantine VALUES(?,?,?) ON CONFLICT DO NOTHING",
                       (source, entry, "unsupported_version"))
            outcome = "quarantined"
        else:
            insert = db.execute("INSERT INTO receipts VALUES(?,?) ON CONFLICT DO NOTHING",
                                (event, item))
            if insert.rowcount:
                db.execute("""INSERT INTO totals VALUES(?,1)
                              ON CONFLICT(item) DO UPDATE SET n=n+1""", (item,))
                outcome = "applied"
            else:
                if db.execute("SELECT item FROM receipts WHERE event=?", (event,)).fetchone() != (item,):
                    raise ValueError("conflicting duplicate")
                outcome = "duplicate"
        if fault == "before":
            raise RuntimeError("before commit")
    if fault == "after":
        raise RuntimeError("after commit")
    if ack(entry) != 1:
        raise RuntimeError("ACK unconfirmed: reconcile")
    return outcome


class MissingEntries(RuntimeError):
    def __init__(self, ids):
        self.ids = tuple(ids)
        super().__init__("missing stream entries: reconcile deleted IDs")


def claim_pass(client, stream, group, worker, idle_ms, process, cursor=b"0-0"):
    if type(idle_ms) is not int or idle_ms <= 0:
        raise ValueError("positive threshold required")
    for _ in range(4):
        reply = client.xautoclaim(stream, group, worker, idle_ms,
                                  start_id=cursor, count=2)
        if len(reply) not in (2, 3):
            raise RuntimeError("unknown claim reply")
        cursor, entries = reply[:2]
        if len(reply) == 3 and reply[2]:
            raise MissingEntries(reply[2])
        for entry, fields in entries:
            process(entry, fields)
        if cursor in (b"0-0", "0-0"):
            return None
    return cursor
```

------------------------------------------------------------------------

# Part 65 --- Offline Recovery Tests

## 70. Create `check32.py`

Save as `check32.py`. The pending set models Redis externally to the SQLite connection. Exceptions simulate failures before and after commit. Closing and reopening the database verifies local state across handler restarts.

```python
import sqlite3
from contextlib import closing
from tempfile import TemporaryDirectory
from pathlib import Path
from chapter32_consumer import schema, handle, claim_pass


def fails(error, fn):
    try:
        fn()
    except error:
        return
    raise AssertionError("failure expected")


with TemporaryDirectory() as tmp:
    path = Path(tmp) / "lab.db"
    pending = {"1-0", "2-0", "3-0"}
    fields = dict(event_id="e1", event_version="1", order_id="1001")
    bad = dict(fields, event_id="bad1", event_version="999")

    def ack(entry):
        if entry not in pending:
            return 0
        pending.remove(entry)
        return 1

    with closing(sqlite3.connect(path, isolation_level="DEFERRED")) as db:
        schema(db)
        fails(RuntimeError, lambda: handle(db, "orders", "1-0", fields, ack, "before"))
        assert not db.execute("SELECT * FROM receipts").fetchall()
        assert not db.execute("SELECT * FROM totals").fetchall()
        fails(RuntimeError, lambda: handle(db, "orders", "1-0", fields, ack, "after"))
        assert len(pending) == 3

    with closing(sqlite3.connect(path, isolation_level="DEFERRED")) as db:
        assert handle(db, "orders", "1-0", fields, ack) == "duplicate"
        assert handle(db, "orders", "2-0", fields, ack) == "duplicate"
        fails(RuntimeError, lambda: handle(db, "orders", "3-0", bad, ack, "after"))
        assert handle(db, "orders", "3-0", bad, ack) == "quarantined"
        assert db.execute("SELECT * FROM totals").fetchall() == [("1001", 1)]
        assert db.execute("SELECT COUNT(*) FROM quarantine").fetchone() == (1,)
        assert not pending


class Pages:
    def xautoclaim(self, *args, start_id, count):
        if start_id == b"0-0":
            return [b"7-0", [], []]
        assert start_id == b"7-0"
        return [b"0-0", [(b"9-0", {b"event_id": b"e9"})], []]


seen = []
assert claim_pass(Pages(), "s", "g", "w", 60000,
                  lambda entry, data: seen.append(entry)) is None
assert seen == [b"9-0"]
print("Rollback, restart, duplicate, quarantine and claim checks passed")
```

Expected output is “Rollback, restart, duplicate, quarantine and claim checks passed”. This exercise does not simulate disk loss or a Redis failover.

------------------------------------------------------------------------

# Part 66 --- Crash Lab

## 71. Procedure

Inspect the assertions. Before commit, neither receipt nor effect survives. After commit but before acknowledgment, both survive and the pending ID remains. On restart the handler recognizes the prior result, avoids a second increment and acknowledges the delivery.

------------------------------------------------------------------------

# Part 67 --- Auto-Claim Example

## 72. redis-py Concept

Save as `live32.py` and run `python live32.py` only after §62. This deliberately short 100 ms idle threshold is valid only for the single fixture with no competing worker. A controlled handoff cannot establish a safe production threshold.

```python
from secrets import token_hex
from time import sleep
from chapter32_consumer import claim_pass

SEED = """
if redis.call('EXISTS', KEYS[1]) ~= 0 then return 0 end
local id = redis.call('XADD', KEYS[1], '*', 'event_id', 'e1',
                      'event_version', '1', 'order_id', '1001')
if redis.call('PEXPIRE', KEYS[1], 60000) ~= 1 then return 0 end
return id
"""


def require(ok):
    if not ok:
        raise RuntimeError("inconclusive stream state")


def one(reply, stream):
    parts = list(reply.items()) if isinstance(reply, dict) else reply
    require(len(parts) == 1 and parts[0][0] == stream)
    entries = parts[0][1]
    require(len(entries) == 1)
    return entries[0]


def run(client):
    stream = b"tutorial:chapter32:" + token_hex(16).encode()
    print("Synthetic stream", stream.decode())
    group = b"lab"
    sid = client.eval(SEED, 1, stream)
    require(type(sid) is bytes and client.xlen(stream) == 1)
    expected = {b"event_id": b"e1", b"event_version": b"1", b"order_id": b"1001"}
    require(tuple(one(client.xread({stream: b"0-0"}, count=1), stream)) == (sid, expected))
    require(client.xgroup_create(stream, group, id=b"0-0") is True)
    reply = client.xreadgroup(group, b"first", {stream: b">"}, count=1, block=250)
    require(tuple(one(reply, stream)) == (sid, expected))
    require(client.xpending(stream, group)["pending"] == 1)
    # First reader has stopped. There is no concurrent worker in this lab.
    sleep(0.2)
    completed = []

    def verify_and_ack(entry, fields):
        require(entry == sid and fields == expected)
        require(client.xack(stream, group, entry) == 1)
        completed.append(entry)

    require(claim_pass(client, stream, group, b"second", 100, verify_and_ack) is None)
    require(completed == [sid] and client.xpending(stream, group)["pending"] == 0)
    require(client.xlen(stream) == 1 and client.pttl(stream) > 0)
    print("Pending 1 to 0. Retained entries 1.")


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE STREAM LAB")
    try:
        run(client)
    except Exception as exc:
        raise SystemExit(f"Inconclusive: {type(exc).__name__}. Stop and reconcile.") from None
    finally:
        client.close()
```

Expect “Pending 1 to 0. Retained entries 1.” Stop on any mismatch. A MissingEntries exception carries deleted IDs for a protected reconciliation path. In a real worker preserve those IDs and revisit any co-returned claims left pending before resuming.

------------------------------------------------------------------------

# Part 68 --- Idempotency Lab

## 73. Duplicate Event

The two stream IDs 1-0 and 2-0 represent the same business event e1. The database records one increment. Both deliveries still need disposition in the group. Reject a repeated event ID carrying conflicting business data.

------------------------------------------------------------------------

# Part 69 --- Poison Message Lab

## 74. Invalid Version

The synthetic producer contract classifies version 999 as unsupported. The sink sends that case to quarantine and refuses unclassified input. A genuine rollout mismatch may require pausing consumers and deploying a compatible reader. Avoid quarantining an entire valid release automatically.

------------------------------------------------------------------------

# Part 70 --- DLQ Lab

## 75. Append Failure

The SQLite quarantine table models one idempotent handoff. A second delivery after the quarantine commit leaves one diagnostic row. The minimal lab record is insufficient for replay if the original source disappears. Production requires a protected retained copy or reference, access controls, ownership and a tested replay path.

------------------------------------------------------------------------

# Part 71 --- Backlog Lab

## 76. Model backlog growth

Model 10,000 arriving events/s and 8,000 completed/s for 60 seconds. Expect 120,000 additional unfinished events. If sustainable completion rises to 12,000/s, clearing that backlog takes another 60 seconds at unchanged arrivals. Verify downstream headroom before increasing consumer concurrency.

------------------------------------------------------------------------

# Part 72 --- Trim Lab

## 77. Retention model

On paper, start with IDs 1-0, 2-0 and 3-0. Leave 1-0 pending. Exact MAXLEN 2 with default reference behavior removes the oldest payload and can leave its PEL reference. A newer XAUTOCLAIM response can report 1-0 as deleted. Record this as a recovery failure. Do not trim a shared stream to reproduce it.

------------------------------------------------------------------------

# Part 73 --- Failure Injection

## 78. Failure 1 --- Consumer Crash Before ACK

Use the offline fault before commit. Verify both tables roll back and no ACK is sent. Use the controlled ownership transfer in §72 only for approved live work.

------------------------------------------------------------------------

## 79. Failure 2 --- Crash After Business Commit Before ACK

Repeat with the fault after commit. Check that the same event can be handled again with one business effect. Separately simulate a zero or lost ACK reply and reconcile receipt and PEL.

------------------------------------------------------------------------

## 80. Failure 3 --- Poison Message

Repeat the unsupported-version fixture. Verify that the quarantine effect is unique. A failing quarantine must leave the original unacknowledged.

------------------------------------------------------------------------

## 81. Failure 4 --- Consumer Too Slow

Use §76 to compare the growth rate of undelivered work with growth in delivered but unfinished work. Report both.

------------------------------------------------------------------------

## 82. Failure 5 --- Reclaim Threshold Too Low

Model a handler taking 30 seconds and a claim after five seconds. The second handler can overlap the original for 25 seconds. Check duplicate-effect safeguards before tuning reclaim frequency.

------------------------------------------------------------------------

## 83. Failure 6 --- No Retention

Model 1,000 events/s with 500 bytes each for one day. The raw payload grows by 43.2 GB before overhead, regardless of how quickly consumers ACK.

------------------------------------------------------------------------

## 84. Failure 7 --- Retention Too Aggressive

At 1,000 entries/s a 100,000-entry target represents about 100 seconds at steady rate. Compare that with a ten-minute outage and record which events need an independent replay source.

------------------------------------------------------------------------

## 85. Failure 8 --- Large Events

Compare 1 KiB and 100 KiB payloads at 100 entries per read. The second batch carries about 9.77 MiB before parsing. Bound in-flight bytes separately from COUNT.

------------------------------------------------------------------------

## 86. Failure 9 --- Consumer Fleet Restart

Use §103 to estimate recovery after a simulated fleet outage. Account for both new deliveries and abandoned pending entries. Stagger restarts and cap downstream concurrency.

------------------------------------------------------------------------

## 87. Failure 10 --- Retry Storm

Model 100 failures with two additional attempts each. Compare 300 total attempts against a shared retry budget of 20 extra attempts. Add jitter and pause retries during a sustained dependency outage.

------------------------------------------------------------------------

# Part 74 --- Troubleshooting

## 88. Stream Growing Rapidly

Compare append rate with trim or deletion rate. Inspect retention, typical payload size and the oldest retained ID. Faster ACKs alone do not reduce XLEN. Check lag and pending counts separately before changing retention.

------------------------------------------------------------------------

## 89. Pending Count Growing

Check:

``` text
consumer processing failures
slow consumers
crashed consumers
ACK path
downstream dependency
```

------------------------------------------------------------------------

## 90. Old Pending Entries

Check:

``` text
dead consumer
stuck work
claim/recovery loop
reclaim threshold
poison message
```

------------------------------------------------------------------------

## 91. Duplicate Business Effects

Check:

``` text
crash after commit before ACK
reclaim
retry
idempotency implementation
event ID uniqueness
```

------------------------------------------------------------------------

## 92. Messages Never Processed

Check:

``` text
group start ID
consumer group
consumer errors
stream key
XREADGROUP ID
```

A group created at `$` does not process old history automatically.

------------------------------------------------------------------------

## 93. DLQ Growing

Check:

``` text
schema version
bad producer release
downstream validation
consumer bug
permanent business rejection
```

Do not blindly replay until the cause is fixed.

------------------------------------------------------------------------

## 94. Memory Growing

Check:

``` text
stream length
entry size
retention
DLQ
consumer lag
other Redis workloads
```

------------------------------------------------------------------------

## 95. Recovery Creates Load Spike

Check:

``` text
reclaim batch size
recovery worker count
downstream capacity
retry rate
```

Pace recovery.

------------------------------------------------------------------------

# Part 75 --- Production Runbooks

## 96. Runbook --- Consumer Backlog

``` text
1. Measure producer rate.
2. Measure consumer processing rate.
3. Measure lag/pending.
4. Identify processing errors.
5. Check downstream capacity.
6. Scale consumers only if downstream can absorb it.
7. Tune batch size.
8. Pace recovery/retries.
9. Verify backlog decreases.
10. Review capacity headroom.
```

------------------------------------------------------------------------

## 97. Runbook --- Stuck Pending Entries

``` text
1. Inspect XPENDING.
2. Identify owning consumer.
3. Check consumer health.
4. Measure pending idle age.
5. Compare with normal P99 processing time.
6. Reclaim only genuinely abandoned work.
7. Process idempotently.
8. ACK successful recovery.
9. Quarantine repeated failures.
10. Verify PEL returns to normal.
```

------------------------------------------------------------------------

## 98. Runbook --- Poison Message

``` text
1. Identify failing stream ID/event ID.
2. Capture failure reason safely.
3. Classify retryable vs permanent.
4. Stop infinite retries.
5. Quarantine/DLQ after policy threshold.
6. ACK original according to required semantics.
7. Fix producer/consumer/data issue.
8. Validate fix with one event.
9. Replay at bounded rate if appropriate.
10. Monitor DLQ and downstream.
```

------------------------------------------------------------------------

## 99. Runbook --- Stream Memory Growth

``` text
1. Check XLEN.
2. Measure event size.
3. Check producer rate.
4. Check retention configuration.
5. Check consumer lag.
6. Estimate memory runway.
7. Correct retention carefully.
8. Do not trim below recovery requirements.
9. Verify memory stabilizes.
10. Update capacity model.
```

------------------------------------------------------------------------

## 100. Runbook --- Consumer Fleet Restart

``` text
1. Confirm stream/Redis health.
2. Measure accumulated backlog.
3. Estimate catch-up work.
4. Protect downstream dependency.
5. Start consumers gradually.
6. Monitor pending/lag.
7. Recover abandoned PEL entries.
8. Apply bounded retry.
9. Verify backlog reaches normal.
10. Review restart/recovery capacity.
```

------------------------------------------------------------------------

# Part 76 --- Stream Design Template

## 101. Fields

``` text
Stream:
Owner:
Use case:
Producer(s):
Consumer group(s):
Consumer naming:
Event schema:
Event version:
Business event ID:
Average event bytes:
P99 event bytes:
Events/sec:
Peak events/sec:
Retention:
MAXLEN/MINID policy:
Consumer batch:
Blocking timeout:
Normal processing P50/P95/P99:
ACK point:
Idempotency mechanism:
Retryable errors:
Max retries:
Reclaim threshold:
Recovery worker:
DLQ:
Replay procedure:
Lag SLO:
Pending threshold:
Metrics:
Runbook owner:
```

------------------------------------------------------------------------

# Part 77 --- Capacity Worksheet

## 102. Estimate

Estimate raw retention bytes as peak sustained events/s × mean field bytes per event × retention seconds. Add measured stream structure overhead, per-group pending records, consumer metadata, quarantine, replication, persistence and recovery headroom. Include the longest allowed outage, restart delay, catch-up and replay margin in the retention study. Verify the oldest required payload remains readable by every group.

------------------------------------------------------------------------

# Part 78 --- Recovery Capacity

## 103. Example

Normal:

``` text
producer = 5,000 events/sec
consumer capacity = 7,000 events/sec
```

Catch-up capacity:

``` text
2,000 events/sec
```

If outage creates:

``` text
7.2 million events
```

rough catch-up time at 2,000 net events/sec:

``` text
3,600 seconds
≈ 1 hour
```

assuming downstream systems can sustain that rate.

------------------------------------------------------------------------

# Part 79 --- Pub/Sub vs. Streams Decision

## 104. Pub/Sub

Choose when:

``` text
live fan-out
loss during disconnect acceptable/recoverable
no backlog needed
```

------------------------------------------------------------------------

## 105. Streams

Choose when:

``` text
stored events required
consumer groups required
pending recovery required
acknowledgment required
offline catch-up required
```

Streams still require application-level correctness engineering.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 106. Stream Engineering

-   [ ] Stream purpose documented.
-   [ ] Producer ownership documented.
-   [ ] Consumer groups documented.
-   [ ] Group starting ID intentionally selected.
-   [ ] Consumer names unique.
-   [ ] Event schema versioned.
-   [ ] Business event ID included.
-   [ ] Average/P99 event size measured.
-   [ ] Producer rate measured.
-   [ ] Consumer capacity measured.
-   [ ] ACK point documented.
-   [ ] Idempotency mechanism tested.
-   [ ] Duplicate-processing test passed.
-   [ ] Pending monitoring implemented.
-   [ ] Reclaim threshold based on measured processing time.
-   [ ] Recovery worker tested.
-   [ ] Poison-message policy defined.
-   [ ] Retry cap defined.
-   [ ] DLQ/quarantine monitored.
-   [ ] Replay procedure tested.
-   [ ] Retention defined.
-   [ ] Retention supports outage/recovery requirement.
-   [ ] Lag monitored.
-   [ ] Backlog alert defined.
-   [ ] Stream memory monitored.
-   [ ] Consumer fleet restart tested.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 107. Questions

You should be able to answer:

1.  What is a Redis Stream?
2.  How does a Stream differ from Pub/Sub?
3.  What does `XADD` do?
4.  What is a stream ID?
5.  Why use a separate business event ID?
6.  What does `XLEN` show?
7.  What does `XREAD` do?
8.  What does `$` mean for an initial `XREAD`?
9.  What is a consumer group?
10. What does the group creation start ID control?
11. What does `>` mean in `XREADGROUP`?
12. What is the Pending Entries List?
13. What does `XACK` do?
14. Why should ACK usually follow successful processing?
15. Why can duplicate processing still occur?
16. Why is idempotency required?
17. What does `XPENDING` help diagnose?
18. What problem does `XCLAIM` solve?
19. What does `XAUTOCLAIM` help automate?
20. Why must reclaim idle time exceed normal processing behavior?
21. What is a poison message?
22. Why cap retries?
23. What is a DLQ?
24. Why does a DLQ require monitoring?
25. Why define stream retention?
26. What is the tradeoff of approximate trimming?
27. What is consumer lag?
28. Why can adding consumers fail to solve a backlog?
29. Why are large stream entries expensive?
30. What must pass before Redis Streams are production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 108. Lab Completion

-   [ ] Added entries with `XADD`.
-   [ ] Inspected `XLEN`.
-   [ ] Inspected `XRANGE`.
-   [ ] Read with `XREAD`.
-   [ ] Created consumer group.
-   [ ] Read with `XREADGROUP`.
-   [ ] Observed pending entry.
-   [ ] ACKed entry.
-   [ ] Simulated crash before ACK.
-   [ ] Inspected `XPENDING`.
-   [ ] Recovered abandoned work.
-   [ ] Reviewed `XAUTOCLAIM`.
-   [ ] Tested duplicate event ID.
-   [ ] Verified transactional receipt and effect.
-   [ ] Injected poison message.
-   [ ] Verified a unique quarantine record.
-   [ ] Generated backlog.
-   [ ] Tested consumer scaling.
-   [ ] Tested trimming.
-   [ ] Tested large event.
-   [ ] Tested fleet restart.
-   [ ] Tested retry storm.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed stream design template.
-   [ ] Completed capacity worksheet.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 109. Lab Cleanup

The offline test closes its SQLite connections and removes its temporary directory. The live driver closes the Redis client. After the last possible write and the 60-second expiry window, check PTTL for only the recorded synthetic stream. Expect -2. If creation was uncertain, the script failed or the key is persistent, reconcile with the isolated database owner. Never remove an existing unrelated stream or sweep the namespace.

------------------------------------------------------------------------

# 110. Key Takeaways

1.  Redis Streams retain entries subject to lifecycle and durability settings.
2.  `XADD` appends events to a stream.
3.  Redis stream IDs and business event IDs serve different purposes.
4.  Consumer groups distribute work among consumers in one logical
    processing group.
5.  `XREADGROUP ... >` reads new group work.
6.  Normal group delivery tracks unacknowledged work in the PEL.
7.  ACK only when the work represented by the ACK is complete.
8.  A crash after business commit but before ACK can cause duplicate
    processing.
9.  Therefore, idempotency is fundamental to reliable stream consumers.
10. `XPENDING` exposes unacknowledged work.
11. `XCLAIM`/`XAUTOCLAIM` support recovery of abandoned work.
12. Reclaim thresholds must be based on measured processing duration.
13. Poison messages require bounded retry and quarantine/DLQ policy.
14. A DLQ without monitoring and replay ownership is incomplete.
15. Streams require explicit retention because unbounded streams consume
    memory.
16. Retention must preserve enough history for expected outages and
    recovery.
17. Consumer lag and oldest pending age are critical production signals.
18. Producer throughput must not sustainably exceed consumer capacity.
19. Recovery/catch-up capacity must be planned before an outage.
20. Redis Streams provide durable primitives, but production correctness
    still depends on application idempotency, recovery, retention, and
    observability.

------------------------------------------------------------------------

# 111. References

- [XADD](https://redis.io/docs/latest/commands/xadd/)
- [XREAD](https://redis.io/docs/latest/commands/xread/)
- [XGROUP CREATE](https://redis.io/docs/latest/commands/xgroup-create/)
- [XREADGROUP](https://redis.io/docs/latest/commands/xreadgroup/)
- [XPENDING](https://redis.io/docs/latest/commands/xpending/)
- [XACK](https://redis.io/docs/latest/commands/xack/)
- [XCLAIM](https://redis.io/docs/latest/commands/xclaim/)
- [XAUTOCLAIM](https://redis.io/docs/latest/commands/xautoclaim/)
- [XTRIM and reference policies](https://redis.io/docs/latest/commands/xtrim/)
- [XINFO GROUPS and lag](https://redis.io/docs/latest/commands/xinfo-groups/)
- [XGROUP DELCONSUMER](https://redis.io/docs/latest/commands/xgroup-delconsumer/)
- [XRANGE](https://redis.io/docs/latest/commands/xrange/)
- [XREVRANGE](https://redis.io/docs/latest/commands/xrevrange/)
- [XLEN](https://redis.io/docs/latest/commands/xlen/)
- [XINFO CONSUMERS](https://redis.io/docs/latest/commands/xinfo-consumers/)
- [Redis Streams](https://redis.io/docs/latest/develop/data-types/streams/)
- [Redis Software replication](https://redis.io/docs/latest/operate/rs/databases/durability-ha/replication/)
- [SQLite transactions in Python](https://docs.python.org/3/library/sqlite3.html)
- [redis-py stream command interfaces](https://redis.readthedocs.io/en/stable/commands.html)
- [PEXPIRE](https://redis.io/docs/latest/commands/pexpire/)
- [Redis scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/)

Continue to [Chapter 33 — Redis Streams Reliability, Retry, DLQ & Recovery Engineering](33-redis-streams-reliability-retry-dlq-recovery-engineering.md).

------------------------------------------------------------------------

# Next Chapter

[Chapter 33 — Redis Streams Reliability, Retry, DLQ & Recovery Engineering](33-redis-streams-reliability-retry-dlq-recovery-engineering.md)

Chapter 33 will go deeper into:

-   consumer crash recovery
-   PEL lifecycle
-   retry state
-   retry scheduling
-   poison-event isolation
-   DLQ architecture
-   replay safety
-   idempotency stores
-   deduplication windows
-   consumer fleet restarts
-   outage catch-up
-   lag SLOs
-   retention vs. recovery windows
-   recovery capacity
-   operational dashboards
-   failure injection
-   incident runbooks
-   production acceptance validation
