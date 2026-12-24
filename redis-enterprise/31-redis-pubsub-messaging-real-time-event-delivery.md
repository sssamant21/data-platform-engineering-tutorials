# Chapter 31 — Redis Pub/Sub, Messaging & Real-Time Event Delivery

[← Previous · 30](30-redis-multi-tenancy-isolation-noisy-neighbor-engineering.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 32 →](32-redis-streams-consumer-groups-durable-event-processing.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 4 — Messaging, Persistence, HA & Geo\
**Level:** Intermediate → Production Redis Messaging Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Pub/Sub channels, publishers, subscribers, pattern
subscriptions, delivery semantics, subscriber disconnects, slow
consumers, reconnect behavior, message sizing, fan-out, sharded/topology
considerations, Pub/Sub vs. Streams, failure injection, observability,
troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

Redis Pub/Sub broadcasts live notifications. A useful example is a product page that displays the latest stock level. A notification prompts the page to refresh. If the connection drops, the page can fetch current stock again. A workflow that must record every stock movement requires a retained source of events.

By the end of this chapter you should be able to choose a delivery model, confirm subscription readiness, measure fan-out, bound consumer work and recover current state after a disconnect. The lab distinguishes server replies, subscriber observations and application processing.

------------------------------------------------------------------------

# 2. Core Production Principle

Redis Pub/Sub is designed for live message delivery.

It does not provide a durable backlog for disconnected consumers.

If a subscriber is disconnected when a message is published, the
application should not assume that message can be replayed later from
Pub/Sub.

Use a durable messaging design when replay, acknowledgment, or recovery
is required.

------------------------------------------------------------------------

# Part 1 --- Pub/Sub Model

## 3. Components

Redis Pub/Sub has:

``` text
publisher
channel
subscriber
message
```

Publishers do not need to know individual subscribers.

Subscribers listen to channels.

------------------------------------------------------------------------

# Part 2 --- Channel

## 4. Logical Topic

A channel is a named destination. In an isolated exercise, first subscribe to a run-specific channel and wait for its subscription acknowledgment. Only then publish from another connection. Publishing before registration can produce a successful command with no delivery to the intended consumer. See §§47–52 for the complete sequence.

------------------------------------------------------------------------

# Part 3 --- Fan-Out

## 5. Multiple Subscribers

With three direct subscribers ready on the same channel, one publication can produce three deliveries. Each subscriber receives its own copy. Adding replicas that all subscribe to the same channel increases fan-out. They do not divide the messages among themselves.

------------------------------------------------------------------------

# Part 4 --- Delivery Semantics

## 6. No Durable Backlog

Redis Pub/Sub provides at-most-once delivery for each matching subscription. There is no retained backlog, acknowledgment of business processing or server redelivery after a handler fails. A disconnect can lose messages even if the publisher completed successfully. One publication can still produce several frames on one connection through overlapping subscriptions.

------------------------------------------------------------------------

# Part 5 --- Application Consequence

## 7. Choose Pub/Sub Only When Loss Is Acceptable or Recoverable

Good candidates can include:

``` text
live UI hints
cache invalidation hints with reconciliation
ephemeral notifications
best-effort real-time signals
```

Use stronger durable mechanisms for events that must be recovered.

------------------------------------------------------------------------

# Part 6 --- Pub/Sub vs. Durable Messaging

## 8. Questions

Ask:

``` text
Must every event be processed?
Must consumers acknowledge?
Must disconnected consumers catch up?
Must events be replayed?
Must processing state survive restart?
```

If yes, plain Pub/Sub may be the wrong primitive.

------------------------------------------------------------------------

# Part 7 --- Redis Streams

## 9. Durable Alternative

Redis Streams retain entries that consumers can read later. A consumer group can track pending entries, acknowledge processing and reassign abandoned work. Plan stream retention, trimming, persistence, replication and recovery. Processing can repeat after a crash, so protect business effects against duplicates. A stream alone cannot guarantee recovery of every acknowledged write across all failures.

------------------------------------------------------------------------

# Part 8 --- Subscriber Connection

## 10. Dedicated Behavior

Use one redis-py PubSub object per receive loop. It holds a pool connection while subscribed. Do not share it between threads. RESP2 restricts commands on a subscribed connection. RESP3 permits additional commands, but the client must still handle pushed messages correctly. Publish through an ordinary command connection. Close subscriptions on shutdown and reserve capacity using [Chapter 26](26-redis-connection-management-pooling-client-reliability.md).

------------------------------------------------------------------------

# Part 9 --- Connection Pool Interaction

## 11. Capacity

If each application instance has:

``` text
1 subscriber connection
```

and there are:

``` text
500 instances
```

that is at least:

``` text
500 long-lived subscriber connections
```

in addition to normal Redis command connections.

Include them in Chapter 26 connection budgets.

------------------------------------------------------------------------

# Part 10 --- Channel Naming

## 12. Convention

Example:

``` text
<service>.<domain>.<event-class>
```

Such as:

``` text
orders.lifecycle.events
catalog.cache.invalidate
patient360.ui.notifications
```

Choose one organizational standard.

------------------------------------------------------------------------

# Part 11 --- Environment Isolation

## 13. Avoid Cross-Environment Events

Redis Open Source Pub/Sub channels are independent of numbered logical databases. Publishing from database 10 can reach someone subscribed from database 1 on the same server. SELECT cannot isolate channels. Separate environments using approved endpoints and access controls. Add explicit environment prefixes for clarity.

------------------------------------------------------------------------

# Part 12 --- Tenant Channels

## 14. Multi-Tenant Design

Derive the channel from authorized tenant context and a fixed grammar. Reject wildcard input where a single tenant is expected. Do not put personal data or credentials in channel names. Account for subscription count separately from connection count because one connection can hold multiple subscriptions. Review [Chapter 30's isolation model](30-redis-multi-tenancy-isolation-noisy-neighbor-engineering.md).

------------------------------------------------------------------------

# Part 13 --- Pattern Subscriptions

## 15. `PSUBSCRIBE`

PSUBSCRIBE uses glob patterns. A subscription to `lab.orders.*` can match both `lab.orders.created` and `lab.orders.eu.created`. A dot has no special hierarchy. A direct subscription produces a message frame. A pattern subscription produces a pmessage frame with both the matched pattern and actual channel.

A consumer subscribed to both paths can receive two frames for a single publication. Two matching patterns can also deliver twice. Validate both the expected source channel and the subscription type.

------------------------------------------------------------------------

# Part 14 --- Broad Pattern Risk

## 16. Example

Subscriber intends:

``` text
orders.us.*
```

but subscribes to:

``` text
orders.*
```

It may consume unrelated regions/workloads.

Channel naming and subscription patterns are production controls.

------------------------------------------------------------------------

# Part 15 --- Message Envelope

## 17. Recommended Metadata

For a notification about a resource, include enough information to reconcile from a trusted source.

```json
{
  "event_version": 1,
  "event_type": "catalog.changed",
  "event_id": "demo-event-817",
  "resource_id": "demo-product-42",
  "revision": 19,
  "occurred_at": "2026-01-15T14:30:00Z"
}
```

The schema version selects the decoder. The event ID identifies one logical publication across retries. The revision orders updates for one resource. A timestamp is useful for diagnostics but may be skewed. The isolated lab uses a smaller sequence-only hint with no business side effect.

------------------------------------------------------------------------

# Part 16 --- Event Version

## 18. Schema Evolution

Consumers should know how to handle:

``` text
known version
unknown version
missing field
new optional field
```

Do not silently reinterpret incompatible events.

------------------------------------------------------------------------

# Part 17 --- Message Size

## 19. Keep Messages Bounded

Large messages increase:

``` text
network
publisher cost
Redis network load
subscriber memory
deserialization CPU
fan-out cost
```

If 1 MB is published to 100 subscribers, downstream transfer can be
roughly orders of magnitude larger than the original publisher payload.

------------------------------------------------------------------------

# Part 18 --- Reference vs. Payload

## 20. Alternative

Instead of publishing a huge object:

``` json
{
  "entire_record": "..."
}
```

publish:

``` json
{
  "event_type": "record.changed",
  "record_id": "123"
}
```

when consumers can safely fetch authoritative state.

This trades event bytes for downstream reads.

------------------------------------------------------------------------

# Part 19 --- Fan-Out Cost

## 21. Multiplication

For one traffic class estimate payload egress as publication rate × encoded bytes × matching deliveries per publication. At 1,000 publications/s, 10,000 bytes each and 100 deliveries each, publishers send 10 MB/s and subscribers receive 1 GB/s in aggregate. Count overlapping matches. Budget separately for protocol framing, TLS, replication of messages across cluster nodes and client decoding.

Classic PUBLISH has O(N + M) complexity in Redis Open Source, where N is the subscribers to that channel and M is the total subscribed patterns. Even a pattern that rarely matches can add work.

------------------------------------------------------------------------

# Part 20 --- Slow Consumers

## 22. Risk

Separate server output buffers, network buffers, the client receive loop and the application work queue. When a subscriber stops reading, server output buffers can grow until the configured limits close the connection. Check actual settings and proxy behavior. A reconnect cannot recover the dropped interval. When the receiver keeps reading but handlers fall behind, the application queue may fill first.

------------------------------------------------------------------------

# Part 21 --- Subscriber Queue

## 23. Bound It

Bound both queued items and bytes. At 1,000 arrivals/s and 800 completions/s an initially empty 400-item queue fills in about two seconds under constant load. Track oldest queued age alongside depth. Reserve memory for in-flight handlers, decoding and object overhead.

------------------------------------------------------------------------

# Part 22 --- Backpressure

## 24. Important Limitation

A full subscriber queue does not automatically throttle publishers. For replaceable hints, coalesce pending updates by resource or discard the hint, count the loss and trigger bounded reconciliation. For required events, use retained delivery. Add workers behind an existing receiver only when ordering permits. Extra independent subscriptions to the same channel increase traffic.

------------------------------------------------------------------------

# Part 23 --- Subscriber Processing

## 25. Keep Callback Small

Avoid doing expensive work directly in the subscriber receive loop.

Prefer:

``` text
receive
validate
enqueue bounded work
return to receive loop
```

subject to the application's loss/recovery semantics.

------------------------------------------------------------------------

# Part 24 --- Reconnect

## 26. Expected Failure

Mark the affected path unready after a lost connection. Classify transient failures separately from certificate or permission failures. Retry transient connection failures with bounded exponential backoff, jitter and an overall recovery budget. Verify subscription acknowledgments for all required channels and patterns before declaring live coverage.

redis-py can remember subscriptions and resubscribe when a connection is re-established. Test the installed version and retry configuration. Coordinate automatic and application recovery so they cannot create duplicate listeners. A successful PING on a different socket says nothing about subscriber readiness.

------------------------------------------------------------------------

# Part 25 --- Reconnect Does Not Replay

## 27. Critical

After reconnect/resubscribe:

``` text
future messages resume
```

but messages published while disconnected are not automatically
recovered from Pub/Sub.

If missing state matters, reconcile from an authoritative source.

------------------------------------------------------------------------

# Part 26 --- Reconciliation

## 28. Example

Subscribe and confirm readiness before fetching the current authoritative snapshot. Buffer or coalesce incoming hints within a bound during refresh. Install only a snapshot at least as recent as the local revision. Apply newer buffered revisions or repeat the fetch if the buffer overflowed. Recheck deletions and expire stale local state according to policy.

A periodic check is essential because the final update may be lost with no later hint to expose the gap. Reconciliation restores current state. It cannot reconstruct every intermediate event.

------------------------------------------------------------------------

# Part 27 --- Publisher Failure

## 29. Publish Result

PUBLISH returns an integer delivery count. It provides no proof that the subscriber decoded, persisted or acted on the data. In Redis Open Source Cluster the reply counts only recipients connected to the publishing node, so zero can coexist with remote delivery. PUBSUB NUMSUB excludes pattern subscriptions and has node-local scope in Cluster. Neither command measures business completion.

A lost publish reply creates uncertainty. Do not blindly replay a business action. If repeated hints are safe, preserve the event ID and bound retries.

------------------------------------------------------------------------

# Part 28 --- Business Acknowledgment

## 30. Not Provided by Plain Pub/Sub

Plain Pub/Sub does not provide application-level:

``` text
consumer ACK
retry queue
dead-letter queue
durable offset
```

If required, use a different messaging pattern.

------------------------------------------------------------------------

# Part 29 --- Duplicate Application Effects

## 31. Reconnect Logic

Duplicates can arise through overlapping subscriptions, retries after lost replies, repeated application instances or reconciliation. For a state refresh, ignore stale revisions and coalesce repeated hints. For an irreversible effect, protect the effect and operation ID in the same authoritative transaction. A process-local seen set cannot cover restart or failover.

------------------------------------------------------------------------

# Part 30 --- Ordering

## 32. Scope

Redis delivers messages to a subscriber in publication order on the observed path. Concurrent publishers, separate connections, shard routing and parallel handling do not establish a global business order. Completion order can differ from receive order. Use a per-resource revision and test late, duplicate and missing updates.

------------------------------------------------------------------------

# Part 31 --- Multiple Publishers

## 33. Concurrent Events

Events from different publishers may represent concurrent business
changes.

Use:

``` text
version
sequence
timestamp
authoritative-state reconciliation
```

where ordering matters.

------------------------------------------------------------------------

# Part 32 --- Sharded Pub/Sub / Topology

## 34. Deployment Awareness

| Mode | Publish and subscribe | Distribution |
|---|---|---|
| Classic Pub/Sub | PUBLISH, SUBSCRIBE, PSUBSCRIBE | Redis Open Source Cluster propagates publications across the cluster |
| Sharded Pub/Sub | SPUBLISH, SSUBSCRIBE, SUNSUBSCRIBE | Redis 7.0+ assigns shard channels to slots and limits propagation to the owning shard |

Use the matching command family on both ends. Sharded subscriptions use explicit shard channels and have no PSUBSCRIBE equivalent. Route using a compatible client. Verify Redis Software release, database mode, proxy support, ACLs and behavior during slot movement. Sharding changes delivery scope and capacity. It adds no replay log. The lab exercises classic Pub/Sub only.

------------------------------------------------------------------------

# Part 33 --- Security

## 35. Channel Authorization

Grant commands and channels separately. In Redis ACL syntax, `~pattern` controls keys and `&pattern` controls channels. For PSUBSCRIBE the requested pattern must match an allowed channel pattern literally under Redis Open Source ACL rules. A broad grant does not automatically authorize every narrower subscription expression.

Check the Redis Software default channel policy and effective roles. Test permitted delivery and explicit denial of an unrelated synthetic channel with separate publisher and subscriber identities. Disable unintended broad access through other credentials. The combined lab identity tests delivery only.

------------------------------------------------------------------------

# Part 34 --- Sensitive Data

## 36. Minimize

Messages may appear in:

``` text
application logs
debug traces
subscriber diagnostics
```

Use identifiers/minimal payloads where possible.

------------------------------------------------------------------------

# Part 35 --- Publisher Rate

## 37. Protect Redis

A runaway publisher can create:

``` text
network saturation
subscriber overload
client memory pressure
```

Apply rate/concurrency controls where appropriate.

------------------------------------------------------------------------

# Part 36 --- Subscriber Count

## 38. Capacity

Track:

``` text
expected subscribers/channel
peak subscribers
reconnect rate
```

A deployment wave can create a subscriber connection storm.

------------------------------------------------------------------------

# Part 37 --- Kubernetes

## 39. Replica Multiplication

If:

``` text
200 pods
```

each subscribe to a broadcast channel, every message may be delivered to
all 200 pods.

Ask whether all replicas truly need every message.

------------------------------------------------------------------------

# Part 38 --- Competing Consumer Requirement

## 40. Pub/Sub Is Different

For work sharing, use a queue or a Redis Streams consumer group with explicit acknowledgment, pending-work recovery and idempotent handlers. A group can distribute entries among workers. Failure and reassignment can cause repeated processing.

------------------------------------------------------------------------

# Part 39 --- Observability

## 41. Publisher Metrics

Track:

``` text
pubsub_publish_total
pubsub_publish_errors_total
pubsub_publish_duration_seconds
pubsub_message_bytes
```

------------------------------------------------------------------------

## 42. Subscriber Metrics

Track:

``` text
pubsub_messages_received_total
pubsub_decode_errors_total
pubsub_processing_errors_total
pubsub_reconnect_total
pubsub_disconnect_total
pubsub_internal_queue_depth
pubsub_processing_duration_seconds
```

------------------------------------------------------------------------

## 43. Business Metrics

Where loss matters operationally, track reconciliation signals:

``` text
state_version_gap
reconciliation_repairs
missed_event_detected
```

------------------------------------------------------------------------

# Part 40 --- Redis-Side Observability

## 44. Correlate

Compare publisher ingress and subscriber egress, CPU, connection churn, client output memory and any supported disconnect metrics. At the application record confirmed subscriptions, last successful reconciliation, receive and completion rates, queue age, drops, duplicates and processing failures. Use bounded channel classes as labels. A quiet channel and a broken subscription can both yield zero traffic. Verify readiness independently.

------------------------------------------------------------------------

# Part 41 --- Hands-On Lab

## 45. Objectives

First test queue saturation and malformed frames offline in §56. The optional run then exercises two subscribers, overlapping direct and pattern delivery, a controlled absence and a new subscription. The same process orchestrates the run to remove terminal startup races. Live disconnects, failover and sharded routing require separate validation.

------------------------------------------------------------------------

# Part 42 --- Prerequisites

## 46. Environment and permissions

The offline scripts need Python 3 with assertions enabled. Save §§47, 48 and 56 in the same directory. The optional live exercise targets the standard synchronous redis-py PubSub API with a binary client and classic Pub/Sub on one disposable endpoint.

Use [Chapter 11's connection helper](11-ttl-expiration-cache-freshness-engineering.md) as `ttl_connection.py`. Verify server hostname and CA, scoped credentials, finite timeouts, no automatic publish retries and capacity for two subscriber sockets plus a command socket. Permit only necessary setup, PING, PUBLISH, SUBSCRIBE, PSUBSCRIBE, PUNSUBSCRIBE and UNSUBSCRIBE. Confirm no unrelated listeners or publishers.

Prearrange a unique one-time run ID of 32 lowercase hexadecimal characters. The live driver prompts for it. Match the approved channel ACL to `tutorial.chapter31.<run_id>.*` including the literal trailing wildcard for PSUBSCRIBE. Never widen production permissions. Skip the live run if access cannot be scoped.

------------------------------------------------------------------------

# Part 43 --- Subscriber

## 47. Create `chapter31_subscriber.py`

Do not declare readiness just because subscribe() returned. These helpers check the control frames and the exact expected payload. They accept either order for the two matching delivery paths. Each receive step has a two-second soft deadline and a poll cap. A blocking library call can overrun that deadline.

```python
from time import monotonic


def expect(sub, kind, channel, data, pattern=None, clock=monotonic):
    deadline = clock() + 2
    for _ in range(25):
        left = deadline - clock()
        if left <= 0:
            break
        msg = sub.get_message(ignore_subscribe_messages=False, timeout=min(left, 0.1))
        if clock() >= deadline:
            break
        if msg is None:
            continue
        if (msg["type"], msg["channel"], msg["pattern"], msg["data"]) != (
                kind, channel, pattern, data):
            raise RuntimeError("unexpected frame")
        return
    raise TimeoutError("missing or late frame")


def ready(sub, channel, pattern):
    sub.subscribe(channel)
    expect(sub, "subscribe", channel, 1)
    sub.psubscribe(pattern)
    expect(sub, "psubscribe", pattern, 2)


def receive_both(sub, channel, pattern, data):
    # Collect both matches without assuming which one arrives first.
    pending = {("message", None), ("pmessage", pattern)}
    deadline = monotonic() + 2
    for _ in range(25):
        left = deadline - monotonic()
        if left <= 0:
            break
        msg = sub.get_message(ignore_subscribe_messages=False, timeout=min(left, 0.1))
        if monotonic() >= deadline:
            break
        if msg is None:
            continue
        match = (msg["type"], msg["pattern"])
        if match not in pending or msg["channel"] != channel or msg["data"] != data:
            raise RuntimeError("unexpected match")
        pending.remove(match)
        if not pending:
            return
    raise TimeoutError("incomplete overlap")
```

------------------------------------------------------------------------

# Part 44 --- Publisher

## 48. Create `chapter31_publisher.py`

The witness stays subscribed to orders. The second logical subscriber uses a direct channel plus one pattern. Its first connection confirms unsubscription before publication 2. A fresh PubSub object confirms readiness before publication 3. Payloads are synthetic and bounded. The integer replies are recorded separately.

```python
import json
from secrets import token_hex
from re import fullmatch
from chapter31_subscriber import expect, ready, receive_both


def event(seq):
    return json.dumps({"event_version": 1, "event_type": "lab.hint",
                       "sequence": seq}, separators=(",", ":")).encode()


def run(client, run_id=None):
    if run_id is None:
        run_id = token_hex(16)
    if type(run_id) is not str or not fullmatch("[a-f0-9]{32}", run_id):
        raise ValueError("invalid run ID")
    root = b"tutorial.chapter31." + run_id.encode() + b"."
    channel, other, pattern = root + b"orders", root + b"cache", root + b"*"
    counts = []

    def send(name, seq):
        data = event(seq)
        count = client.publish(name, data)
        if type(count) is not int or count < 0:
            raise RuntimeError("invalid publication reply")
        counts.append(count)
        return data

    with client.pubsub() as witness:
        witness.subscribe(channel)
        expect(witness, "subscribe", channel, 1)
        with client.pubsub() as before:
            ready(before, channel, pattern)
            first = send(channel, 1)
            expect(witness, "message", channel, first)
            receive_both(before, channel, pattern, first)
            before.punsubscribe(pattern)
            expect(before, "punsubscribe", pattern, 1)
            before.unsubscribe(channel)
            expect(before, "unsubscribe", channel, 0)
        gap = send(channel, 2)
        expect(witness, "message", channel, gap)
        with client.pubsub() as after:
            ready(after, channel, pattern)
            third = send(channel, 3)
            expect(witness, "message", channel, third)
            receive_both(after, channel, pattern, third)
            fourth = send(other, 4)
            expect(after, "pmessage", other, fourth, pattern)
    print("Witness 1,2,3. Restarted subscriber 1,3 plus pattern-only 4.")
    print("PUBLISH replies", counts)


if __name__ == "__main__":
    from ttl_connection import connect_approved
    run_id = input("Approved one-time 32-hex run ID: ")
    client = connect_approved("DISPOSABLE PUBSUB LAB")
    try:
        run(client, run_id)
    except Exception as exc:
        raise SystemExit(f"Inconclusive: {type(exc).__name__}. No replay.") from None
    finally:
        client.close()
```

------------------------------------------------------------------------

# Part 45 --- Run Basic Lab

## 49. Offline checks

Run `python check31.py` after saving §56. This imports both files without connecting. The subscriber file provides helpers and has no standalone receive loop.

## 50. Optional live run

Only on the approved disposable endpoint run `python chapter31_publisher.py` once. No second terminal is required. Inspect the verified sequence summary and record the counts separately. On an error the exercise stops and releases the subscriptions. Do not retry an uncertain publish as part of the same observation.

------------------------------------------------------------------------

# Part 46 --- Fan-Out Lab

## 51. Multiple Subscribers

| Publication | Channel suffix | Witness | Second logical subscriber |
|---:|---|---|---|
| 1 | orders | Direct | Direct and pattern |
| 2 | orders | Direct | Absent |
| 3 | orders | Direct | Direct and pattern |
| 4 | cache | Outside direct scope | Pattern only |

The driver checks the expected frames. The table describes the test contract. Do not treat the absence of a checked frame as a measurement of all possible later traffic.

------------------------------------------------------------------------

# Part 47 --- Disconnect Lab

## 52. Procedure

Publication 2 reaches the witness while the other subscription is absent. On the new subscription the next expected orders event is 3. The driver would reject an unexpected replay of 2 before 3. This is a controlled unsubscribe and restart, not a network outage or a test of automatic client reconnection.

------------------------------------------------------------------------

# Part 48 --- Pattern Subscription Lab

## 53. Subscribe

The run-specific pattern matches both orders and cache. A pmessage carries the original pattern as well as the channel. Confirm publication 4 arrives via the pattern. Keep routing decisions tied to validated channel names.

------------------------------------------------------------------------

# Part 49 --- Broad Pattern Test

## 54. Demonstrate

On paper compare `lab.orders.*` and `lab.*` against `lab.orders.created` and `lab.cache.changed`. The first selects one sample and the second selects both. Avoid testing a broad pattern on live shared channels.

------------------------------------------------------------------------

# Part 50 --- Slow Consumer Lab

## 55. Simulate a stalled worker

The offline test pauses consumption by filling a two-item queue before removing anything. The third offer must return full immediately. After draining, a later valid offer succeeds. This isolates local saturation without inducing server buffer pressure.

------------------------------------------------------------------------

# Part 51 --- Bounded Queue Subscriber

## 56. Pattern

Save as `check31.py`. The admission function validates a small fixed schema and limits input to 256 bytes before JSON parsing. An actual client has already received the payload at this point. Enforce a separate publisher size limit. The queue stores only sequence numbers for this synthetic run.

```python
import json
from queue import Queue, Full
from chapter31_publisher import event


def unique(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError("duplicate field")
    return obj


def offer(q, raw):
    if type(raw) is not bytes or not 0 < len(raw) <= 256:
        return "size"
    try:
        obj = json.loads(raw.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, RecursionError):
        return "invalid"
    if type(obj) is not dict or type(obj.get("event_version")) is not int:
        return "invalid"
    if obj["event_version"] != 1:
        return "unsupported"
    if (obj.keys() != {"event_version", "event_type", "sequence"}
            or obj["event_type"] != "lab.hint"
            or type(obj["sequence"]) is not int or not 1 <= obj["sequence"] <= 100):
        return "invalid"
    try:
        q.put_nowait(obj["sequence"])
    except Full:
        return "full"
    return "queued"


if __name__ == "__main__":
    q = Queue(maxsize=2)
    assert [offer(q, event(i)) for i in (1, 2, 3)] == ["queued", "queued", "full"]
    for i in (1, 2):
        assert q.get_nowait() == i
        q.task_done()
    for raw in (b"{", b"\xff", b"null", b'{"event_version":true}',
                b'{"event_version":1,"event_version":1}', event(False)):
        assert offer(q, raw) == "invalid"
    assert offer(q, b'{"event_version":999}') == "unsupported"
    assert offer(q, b"x" * 257) == "size"
    assert offer(q, event(4)) == "queued"
    print("Bounded queue and validation checks passed")
```

Expect “Bounded queue and validation checks passed”. In a service, record rejected outcomes, schedule bounded repair on overflow and acknowledge local queue completion in a finally block. Local task_done() does not acknowledge delivery to Redis.

------------------------------------------------------------------------

# Part 52 --- Large Message Lab

## 57. Test Sizes

Model 1 KiB, 10 KiB and 100 KiB publications with 50 matching deliveries each. Expect 50 KiB, 500 KiB and 5,000 KiB of aggregate payload per publication. No stress publication is needed for this calculation.

------------------------------------------------------------------------

# Part 53 --- Reconnect Lab

## 58. Controlled Failure

Simulate a missing acknowledgment and a late control frame. Both must leave the path unready. In an approved resilience exercise, record disconnect detection, first successful subscription acknowledgment, first verified live message and completed reconciliation separately. Do not restart a shared service to demonstrate a subscriber gap.

------------------------------------------------------------------------

# Part 54 --- Reconciliation Lab

## 59. Version Check

Model local revision 7 and authoritative revision 10. After confirming the subscription, begin a snapshot fetch. Receive hint 11 while fetching. Install 10 only if it advances local state and fetch again to cover 11. Ignore delayed hint 9. If the source records deletion, remove stale state under the same revision rules. If every transition from 7 to 11 matters, a snapshot is insufficient.

------------------------------------------------------------------------

# Part 55 --- Failure Injection

## 60. Failure 1 --- Subscriber Offline

Use the sequence in §51. In a simulation, insert publication 2 before 3 on the restarted connection and require the test to fail. Record the difference between an absent subscription and a subscriber that drops received work.

------------------------------------------------------------------------

## 61. Failure 2 --- Slow Consumer

Use §56 to record two accepted events and one full-queue result in the initial burst. Verify that no producer blocks.

------------------------------------------------------------------------

## 62. Failure 3 --- Large Messages

Use §57. Double the matching deliveries while holding payload size constant. Confirm twice the modeled payload transfer.

------------------------------------------------------------------------

## 63. Failure 4 --- Broad Pattern

Compare the two sample channel patterns in §54. An unexpected tenant match is an access incident. Stop processing that path and review effective permissions.

------------------------------------------------------------------------

## 64. Failure 5 --- Reconnect Storm

Model 200 subscribers retrying together versus ten nonoverlapping cohorts of 20. Compare concurrent dials, add jitter and cap total attempts. Test real recovery separately.

------------------------------------------------------------------------

## 65. Failure 6 --- Malformed Message

Inject invalid UTF-8, incomplete JSON and duplicate names into offer(). Expect invalid and no queued work. Verify a subsequent valid message succeeds.

------------------------------------------------------------------------

## 66. Failure 7 --- Unsupported Event Version

Use the version 999 input in §56. Record unsupported separately from malformed messages and suppress raw payload logging.

------------------------------------------------------------------------

## 67. Failure 8 --- Runaway Publisher

Simulate 1,000 hints/s against a handler draining 800/s. Apply an admission cap below sustainable throughput and budget for bursts. Track discarded hints and reconciliation work.

------------------------------------------------------------------------

## 68. Failure 9 --- All Pods Subscribe

Model moving from 20 to 200 subscribers on the same channel. With constant message size and publication rate, the matching deliveries grow tenfold.

------------------------------------------------------------------------

## 69. Failure 10 --- Incorrect Durability Assumption

Build a test that expects a disconnected consumer to recover missed
Pub/Sub messages.

Demonstrate failure.

Then redesign using:

``` text
reconciliation
Redis Streams
durable external messaging
```

as appropriate.

------------------------------------------------------------------------

# Part 56 --- Troubleshooting

## 70. Subscriber Receives Nothing

Check:

``` text
channel name
environment prefix
subscription confirmation
Redis endpoint
network
ACL/access
publisher channel
```

------------------------------------------------------------------------

## 71. Some Messages Missing

Check:

``` text
subscriber disconnects
deployments
network interruptions
Redis failover
application queue drops
consumer exceptions
```

Remember that Pub/Sub does not replay disconnected intervals.

------------------------------------------------------------------------

## 72. Subscriber Memory Growing

Check:

``` text
internal queue
processing rate
message size
publisher rate
worker count
```

Do not allow unlimited queueing.

------------------------------------------------------------------------

## 73. Network High

Check:

``` text
message bytes
messages/sec
subscriber count
pattern subscriptions
duplicate subscribers
```

Fan-out multiplies network.

------------------------------------------------------------------------

## 74. CPU High in Subscribers

Check:

``` text
JSON decoding
large payloads
business processing
logging
compression
```

Keep the receive loop lightweight.

------------------------------------------------------------------------

## 75. Reconnect Loop

Check:

``` text
Redis availability
DNS
TLS
credentials
network
client retry policy
```

Use bounded backoff/jitter.

------------------------------------------------------------------------

## 76. Unexpected Cross-Tenant Events

Stop the affected delivery path and follow the data-isolation incident procedure. Preserve sanitized timestamps, subscription type, channel class and effective role. Review tenant derivation, broad patterns, ACL defaults and fallback credentials. Validate authorized and denied cases on synthetic channels before resuming.

------------------------------------------------------------------------

## 77. Duplicate Business Actions

Check surrounding:

``` text
publisher retries
reconciliation
multiple subscribers
application processing
```

Pub/Sub broadcast means multiple subscribers receiving the same message
is expected.

------------------------------------------------------------------------

# Part 57 --- Production Runbooks

## 78. Runbook --- Missing Pub/Sub Events

1. Identify the affected subscription, deployments and outage interval.
2. Check server disconnects, application queue drops and processing errors.
3. Restore the subscription and confirm readiness before taking a recovery snapshot.
4. Reconcile current state and handle newer hints that arrived during recovery.
5. Verify future delivery, check revision convergence and document any unrecoverable transitions.
6. Move required event history to a retained system if the loss exceeds the agreed tolerance.

------------------------------------------------------------------------

## 79. Runbook --- Slow Subscriber

``` text
1. Measure receive rate.
2. Measure processing rate.
3. Measure queue depth.
4. Measure message size.
5. Identify expensive handlers.
6. Bound queue.
7. Increase safe processing capacity.
8. Reduce message size/rate if possible.
9. Evaluate Streams/durable queue.
10. Confirm stable processing.
```

------------------------------------------------------------------------

## 80. Runbook --- Pub/Sub Network Spike

``` text
1. Measure publish rate.
2. Measure message size.
3. Count subscribers.
4. Check broad patterns.
5. Identify runaway publisher.
6. Rate-limit if necessary.
7. Reduce payload.
8. Remove unnecessary subscribers.
9. Monitor Redis/network.
10. Update capacity model.
```

------------------------------------------------------------------------

## 81. Runbook --- Subscriber Reconnect Storm

``` text
1. Identify reconnect trigger.
2. Count subscriber replicas.
3. Measure Redis connections.
4. Stop tight reconnect loops.
5. Add backoff/jitter.
6. Stagger deployment/restart.
7. Confirm resubscription.
8. Reconcile missed state.
9. Verify connection headroom.
10. Document recovery behavior.
```

------------------------------------------------------------------------

## 82. Runbook --- Pub/Sub Used for Durable Requirement

``` text
1. Identify required delivery guarantee.
2. Identify replay requirement.
3. Identify acknowledgment requirement.
4. Identify outage recovery requirement.
5. Stop assuming Pub/Sub provides durability.
6. Select Streams or approved durable broker.
7. Design migration.
8. Run dual-path validation if needed.
9. Cut consumers safely.
10. Retire incorrect Pub/Sub dependency.
```

------------------------------------------------------------------------

# Part 58 --- Messaging Design Template

## 83. Fields

``` text
Use case:
Channel:
Publisher:
Subscribers:
Environment:
Tenant model:
Message schema:
Event version:
Average bytes:
P99 bytes:
Messages/sec:
Subscriber count:
Fan-out bytes/sec:
Loss acceptable:
Replay required:
ACK required:
Ordering required:
Reconnect behavior:
Reconciliation:
Queue bound:
Rate limit:
Security/ACL:
Metrics:
Owner:
```

------------------------------------------------------------------------

# Part 59 --- Pub/Sub Decision Guide

## 84. Good Fit

Consider Pub/Sub when:

``` text
live delivery matters
consumers are expected to be connected
missed events are acceptable or recoverable
broadcast semantics are desired
no durable backlog is required
```

------------------------------------------------------------------------

## 85. Poor Fit

Prefer another mechanism when:

``` text
every event must be processed
consumer acknowledgment is required
offline consumers must catch up
replay is required
durable backlog is required
competing consumers are required
```

------------------------------------------------------------------------

# Part 60 --- Capacity Worksheet

## 86. Estimate

Record publication rate, payload distribution, matching deliveries including overlaps, subscriber sockets, peak reconnects, queue bounds and handler throughput. For mixed workloads, sum the products per class.

| Class | Publications/s | Bytes each | Deliveries each | Payload egress/s |
|---|---:|---:|---:|---:|
| Refresh hints | 100 | 200 | 50 | 1,000,000 B |
| Dashboard updates | 10 | 2,000 | 5 | 100,000 B |
| Total | 110 | | | 1,100,000 B |

Publisher payload ingress is 40,000 B/s. Multiplying independent averages can misstate egress when larger messages have different fan-out.

------------------------------------------------------------------------

# Production Acceptance Checklist

## 87. Pub/Sub Engineering

-   [ ] Pub/Sub use case documented.
-   [ ] Message-loss semantics accepted.
-   [ ] Durable replay requirement explicitly reviewed.
-   [ ] Channel naming standardized.
-   [ ] Environment isolation reviewed.
-   [ ] Tenant isolation reviewed.
-   [ ] Message schema versioned.
-   [ ] Average/P99 message size measured.
-   [ ] Publish rate measured.
-   [ ] Subscriber count measured.
-   [ ] Fan-out capacity estimated.
-   [ ] Subscriber connections included in connection budget.
-   [ ] Slow-consumer behavior tested.
-   [ ] Application queue bounded.
-   [ ] Disconnect behavior tested.
-   [ ] Reconnect/resubscribe tested.
-   [ ] Reconnect backoff/jitter tested.
-   [ ] Missed-message reconciliation defined where needed.
-   [ ] Pattern subscriptions reviewed.
-   [ ] Large-message behavior tested.
-   [ ] Malformed-message handling tested.
-   [ ] Unsupported-version handling tested.
-   [ ] Security/ACL model reviewed.
-   [ ] Pub/Sub vs. Streams decision documented.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 88. Questions

You should be able to answer:

1.  What is Redis Pub/Sub?
2.  What is a channel?
3.  What is fan-out?
4.  Is Pub/Sub a durable queue?
5.  What happens to messages published while a subscriber is
    disconnected?
6.  When is Pub/Sub a good fit?
7.  When is Redis Streams a better fit?
8.  Why does a subscriber need long-lived connection handling?
9.  Why include subscriber connections in capacity planning?
10. Why standardize channel names?
11. Why is a channel prefix not a security boundary?
12. What does `PSUBSCRIBE` do?
13. Why can broad patterns be dangerous?
14. Why version message schemas?
15. Why should message size be bounded?
16. How does subscriber count affect network?
17. What is a slow consumer?
18. Why bound the subscriber's internal queue?
19. Why should the receive loop remain lightweight?
20. What must reconnect logic do?
21. Does reconnect recover missed Pub/Sub messages?
22. What is reconciliation?
23. Does a `PUBLISH` subscriber count prove business processing?
24. Does plain Pub/Sub provide consumer acknowledgments?
25. Why can Kubernetes replicas multiply fan-out?
26. Why is Pub/Sub not a competing-consumer queue?
27. Which publisher metrics should be monitored?
28. Which subscriber metrics should be monitored?
29. Why test reconnect storms?
30. What must pass before Pub/Sub is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 89. Lab Completion

-   [ ] Created subscriber.
-   [ ] Created publisher.
-   [ ] Published versioned events.
-   [ ] Verified live delivery.
-   [ ] Started multiple subscribers.
-   [ ] Verified fan-out.
-   [ ] Disconnected subscriber.
-   [ ] Published during disconnect.
-   [ ] Verified missed-message behavior.
-   [ ] Reconnected subscriber.
-   [ ] Tested pattern subscription.
-   [ ] Tested broad-pattern risk.
-   [ ] Tested slow consumer.
-   [ ] Reviewed bounded queue.
-   [ ] Tested multiple message sizes.
-   [ ] Tested reconnect behavior.
-   [ ] Reviewed reconciliation.
-   [ ] Injected malformed message.
-   [ ] Injected unsupported version.
-   [ ] Modeled runaway publishing.
-   [ ] Modeled subscriber scale-out.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed messaging design template.
-   [ ] Completed capacity worksheet.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 90. Lab Cleanup

The driver closes both PubSub objects and the client. The offline checks use only local memory. Pub/Sub creates no stored channel keys, so this exercise needs no key discovery or deletion. Confirm subscriber connections return to baseline and retire any temporary channel permissions.

------------------------------------------------------------------------

# 91. Key Takeaways

1.  Redis Pub/Sub is a lightweight real-time broadcast mechanism.
2.  Pub/Sub is not a durable message queue.
3.  Messages published while a subscriber is disconnected are not
    automatically replayed.
4.  Use reconciliation when Pub/Sub is only a fast notification path for
    authoritative state.
5.  Use Streams or another durable broker when backlog, replay, or
    acknowledgments are required.
6.  Subscriber connections are long-lived and must be included in
    connection budgets.
7.  Channel naming, environment isolation, and tenant design must be
    intentional.
8.  Pattern subscriptions can unexpectedly increase traffic.
9.  Message size multiplied by fan-out can create major network load.
10. Slow subscribers need bounded processing queues and explicit
    overload behavior.
11. Keep subscriber receive loops lightweight.
12. Reconnect logic needs bounded backoff, jitter, and resubscription.
13. Reconnect does not recover messages missed during the outage.
14. Plain Pub/Sub does not provide business acknowledgments or
    dead-letter queues.
15. Kubernetes replicas can multiply subscriber fan-out dramatically.
16. Pub/Sub broadcast semantics differ from competing-consumer queue
    semantics.
17. Version message schemas and reject incompatible formats explicitly.
18. Observe publisher rate, subscriber processing, queue depth,
    reconnects, and bytes.
19. Failure testing must include subscriber disconnects and reconnect
    storms.
20. Production readiness starts by proving that Pub/Sub's delivery
    semantics actually match the business requirement.

------------------------------------------------------------------------

# 92. References

- [Redis Pub/Sub delivery and patterns](https://redis.io/docs/latest/develop/pubsub/)
- [PUBLISH](https://redis.io/docs/latest/commands/publish/)
- [SUBSCRIBE](https://redis.io/docs/latest/commands/subscribe/)
- [PSUBSCRIBE](https://redis.io/docs/latest/commands/psubscribe/)
- [SPUBLISH](https://redis.io/docs/latest/commands/spublish/)
- [SSUBSCRIBE](https://redis.io/docs/latest/commands/ssubscribe/)
- [PUBSUB NUMSUB](https://redis.io/docs/latest/commands/pubsub-numsub/)
- [Redis Software channel ACLs](https://redis.io/docs/latest/operate/rs/security/access-control/redis-acl-overview/)
- [Redis client output buffers](https://redis.io/docs/latest/develop/reference/clients/)
- [Redis Streams](https://redis.io/docs/latest/develop/data-types/streams/)
- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
- [Redis ACL channel rules](https://redis.io/docs/latest/operate/oss_and_stack/management/security/acl/)
- [redis-py PubSub and sharded subscriptions](https://redis.readthedocs.io/en/stable/advanced_features.html)
- [redis-py frame handling](https://redis.readthedocs.io/en/stable/_modules/redis/client.html)

Continue to [Chapter 32 — Redis Streams, Consumer Groups & Durable Event Processing](32-redis-streams-consumer-groups-durable-event-processing.md).

------------------------------------------------------------------------

# Next Chapter

[Chapter 32 — Redis Streams, Consumer Groups & Durable Event Processing](32-redis-streams-consumer-groups-durable-event-processing.md)

Chapter 32 will cover:

-   Streams data model
-   `XADD`
-   stream IDs
-   `XREAD`
-   consumer groups
-   `XGROUP`
-   `XREADGROUP`
-   acknowledgments
-   pending entries
-   `XPENDING`
-   recovery
-   claiming abandoned work
-   trimming
-   retention
-   consumer lag
-   idempotency
-   poison messages
-   failure injection
-   observability
-   troubleshooting
-   production runbooks
-   acceptance validation
