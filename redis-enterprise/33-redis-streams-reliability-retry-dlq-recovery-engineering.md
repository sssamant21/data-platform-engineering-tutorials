# Chapter 33 — Redis Streams Reliability, Retry, DLQ & Recovery Engineering

[← Previous · 32](32-redis-streams-consumer-groups-durable-event-processing.md) · [Curriculum](MASTER-LAYOUT.md) · [Next · 34 →](34-redis-persistence-rdb-aof-durability-engineering.md)

**Status:** Static review complete, live validation pending\
**Track:** Redis Enterprise / Redis Software Production Engineering\
**Part:** Part 4 — Messaging, Persistence, HA & Geo\
**Level:** Advanced → Production Stream Reliability Engineering\
**Audience:** Developers, SREs, DBREs, Platform Engineers, Redis
Administrators\
**Lab type:** Pending-entry lifecycle, crash recovery, retry
classification, delayed retry patterns, reclaim safety, poison-event
isolation, DLQ design, replay controls, idempotency, deduplication
windows, consumer fleet restart, outage catch-up, lag SLOs,
recovery-capacity modeling, failure injection, dashboards,
troubleshooting, runbooks, and production acceptance

------------------------------------------------------------------------

# 1. Objective

[Chapter 32](32-redis-streams-consumer-groups-durable-event-processing.md) covered group delivery and acknowledgment. This chapter follows a failed order event from its first delivery through a scheduled retry, a possible quarantine and an audited replay. The central question is what a replacement worker can safely do after the previous worker disappeared.

You will distinguish pending delivery from unfinished business work, enforce retry eligibility and attempt limits, handle uncertain acknowledgments, protect against duplicate effects and calculate the capacity needed to recover after an outage.

------------------------------------------------------------------------

# 2. Core Production Principle

Redis Streams can preserve events and track pending delivery, but
application reliability is not automatic.

A production consumer must explicitly define:

``` text
when work is complete
when to ACK
what can retry
how long to retry
who recovers abandoned work
how duplicates are handled
where poison events go
how backlog is recovered
```

------------------------------------------------------------------------

# Part 1 --- Processing State Machine

## 3. Event Lifecycle

Redis tracks delivery and the application tracks business outcomes. These states can diverge.

| Durable application state | Group state | Next action |
|---|---|---|
| No committed result | Pending | Verify ownership, identity and eligibility |
| Retry due later | Pending | Wait without spending another attempt |
| Effect committed | Pending | Verify the receipt and acknowledge without repeating the effect |
| Quarantine committed | Pending | Verify the handoff and acknowledge under policy |
| Outcome uncertain | Unknown or pending | Reconcile with the authoritative system before repeating work |
| Quarantined and acknowledged | No longer pending | Track unresolved work in the quarantine ledger |

The lab keeps scheduled retries pending. If a separate durable scheduler accepts responsibility, the acknowledgment boundary changes. Document which system owns recovery at each step.

------------------------------------------------------------------------

# Part 2 --- Pending Entries List

## 4. PEL Purpose

A normal XREADGROUP delivery creates pending metadata for a group. NOACK bypasses this protection for new work. The Pending Entries List (PEL) records the stream ID, assigned consumer, delivery idle time and delivery count. It cannot tell whether a database transaction committed, or guarantee that the stream still retains the payload.

------------------------------------------------------------------------

# Part 3 --- `XPENDING`

## 5. Summary

For an authorized stream, use `XPENDING <stream> <group>` for the summary and `XPENDING <stream> <group> - + 10` for a bounded page. Detailed replies contain ID, owner, idle milliseconds and delivery count. Pages are ordered by ID. The first ID need not be the longest idle. Bound the inspection rate and use exclusive pagination where supported.

------------------------------------------------------------------------

# Part 4 --- Healthy Pending Work

## 6. Pending Does Not Always Mean Broken

A message may be pending because:

``` text
consumer is actively processing it
downstream operation is slow but healthy
batch is still in progress
```

Do not reclaim simply because pending count is nonzero.

------------------------------------------------------------------------

# Part 5 --- Abandoned Work

## 7. Definition

Treat a high idle duration as a signal to investigate. A paused or partitioned process can resume even after its heartbeat disappears. Conversely, a live process can have a stuck handler. Check progress, worker health, delivery age and retry eligibility together. Protect the destination even when the old worker appears dead.

------------------------------------------------------------------------

# Part 6 --- Reclaim Threshold

## 8. Measure First

Measure the whole interval from delivery to acknowledgment. Include batch queueing, processing, dependency retries, runtime pauses and the ACK call. If individual handlers take two seconds and one worker receives 20 entries to process serially, the last entry can wait about 40 seconds before ACK. A threshold derived from one handler alone can reclaim healthy work.

Choose a threshold from measured tail behavior plus margin. Check the combined detection time, scan interval and processing time against the recovery objective. Treat the one-second lab threshold as a fixture setting only.

------------------------------------------------------------------------

# Part 7 --- Reclaim Risk

## 9. Concurrent Duplicate Processing

Claiming changes the PEL assignment. It cannot cancel a previous worker or an external request. XACK identifies the stream, group and entry IDs without an ownership token. A stale consumer can therefore acknowledge after reassignment. Guard business effects at the destination, and acknowledge only a verified committed disposition.

------------------------------------------------------------------------

# Part 8 --- `XCLAIM`

## 10. Explicit Claim

Conceptually:

``` redis
XCLAIM stream group recovery-worker <min-idle-ms> <stream-id>
```

Use when the recovery process has identified specific abandoned entries.

Validate exact syntax for the deployed Redis version.

------------------------------------------------------------------------

# Part 9 --- `XAUTOCLAIM`

## 11. Scanning Recovery

Redis 6.2 introduced XAUTOCLAIM. For example, `XAUTOCLAIM <stream> <group> recovery-worker 60000 0-0 COUNT 10` starts a bounded pass. The server can examine up to ten times COUNT pending records. Continue from the returned cursor even when no entry was claimed. Process the final page before stopping at 0-0. Run later passes because more items may become eligible.

Redis 7.0+ can also return deleted IDs whose PEL references it cleared. Preserve those IDs and seek an independent copy. Inspect any other claimed entries in the same reply. JUSTID changes the reply and avoids incrementing the delivery counter. Verify the installed client's response format.

------------------------------------------------------------------------

# Part 10 --- Recovery Loop

## 12. Pattern

1. Reserve capacity before claiming. Cap pages, entries, bytes, concurrent handlers and elapsed time.
2. Verify that the entry exists and belongs to the expected stream, group and tenant. Stop on missing data and reconcile.
3. Look up the durable outcome and retry deadline. Do not execute the handler before the deadline.
4. Commit the effect and receipt together, record a later due time or commit a recoverable quarantine record.
5. Acknowledge only the dispositions the group contract considers complete. Record zero replies and timeouts separately.
6. On restart inspect the recovery consumer's own pending work as well as abandoned work assigned elsewhere. Preserve capacity for new traffic.

------------------------------------------------------------------------

# Part 11 --- Failure Classification

## 13. Retryable

Retry a classified transient fault only when repeating the operation is safe. A connection failure before sending a request differs from a timeout after a payment service may have committed it. Reconcile ambiguous writes through the downstream operation ID first. Observe dependency retry guidance, remaining deadline and shared capacity.

------------------------------------------------------------------------

# Part 12 --- Non-Retryable

## 14. Examples

Malformed identifiers and permanent validation failures may be eligible for immediate quarantine. A surge of unsupported versions can indicate a rollout error. Pause affected consumption and check reader compatibility before moving a whole release to the dead-letter queue (DLQ).

------------------------------------------------------------------------

# Part 13 --- Unknown Failure

## 15. Safe Policy

Unknown errors need a separate path. Stop automatic business retries when the outcome cannot be determined. Preserve the original identity, sanitized failure category and evidence needed for reconciliation. Escalate systemic faults. Never classify a lost XACK reply as a failed business transaction.

------------------------------------------------------------------------

# Part 14 --- Retry Budget

## 16. Define

Count the initial execution as attempt one. The lab allows three total attempts. A transient first failure schedules a retry after one second, the second after two more seconds, and the third moves the event to quarantine. Early delivery consumes no attempt. Permanent failures bypass the remaining budget.

In production also limit elapsed time since the first failure, retry QPS, concurrent calls and attempts across all retry layers. Keep application attempts separate from the PEL delivery counter.

------------------------------------------------------------------------

# Part 15 --- Retry Amplification

## 17. Equation

If every event in a 10,000-event cohort fails and receives five retries, the cohort generates 50,000 extra attempts and 60,000 total attempts. At a sustained 10,000 new events/s with the same failure pattern, steady demand can approach 60,000 attempts/s. Delays shift that load in time. Synchronized retries can cause sharper peaks.

------------------------------------------------------------------------

# Part 16 --- Tight Retry Loop

## 18. Anti-Pattern

``` text
fail
retry immediately
fail
retry immediately
...
```

This can overload:

``` text
Redis
consumer CPU
downstream database
HTTP service
logs
```

------------------------------------------------------------------------

# Part 17 --- Backoff

## 19. Pattern

Use increasing delays:

``` text
1 s
5 s
30 s
2 min
```

according to the failure class.

Add jitter when many consumers may retry together.

------------------------------------------------------------------------

# Part 18 --- Retry Scheduling

## 20. Streams Do Not Automatically Schedule Future Retries

A pending record does not enforce an arbitrary per-event due time. Redis 8.4 added XREADGROUP CLAIM for eligible idle work. Redis 8.8 added XNACK to release pending work for claiming. Check server, Redis Software and client support. Neither command implements this chapter's full backoff, attempt accounting or business retry policy. The lab uses XAUTOCLAIM.

------------------------------------------------------------------------

# Part 19 --- Retry Design A: Leave Pending

## 21. Concept

Keep the original entry pending and persist its attempt number and due time separately. New-work reads using > alone will not revisit it. Schedule a bounded revisit of due IDs. A numeric XREADGROUP history cursor sees only the requesting consumer's pending entries. For other owners use an appropriate claim path.

Repeated claims can reset idle time and distort delivery counts. Avoid scanning aggressively for future work. Make sure retention covers the delay and the original payload remains available.

------------------------------------------------------------------------

# Part 20 --- Retry Design B: Retry Stream

## 22. Concept

A retry stream entry needs the source generation, group, original stream ID, stable event identity, attempt, due time and a protected payload or durable reference. Stream insertion order can differ from due-time order. A scheduler must explicitly select eligible work without letting a distant deadline block earlier ones.

Acknowledge the original only after the retry handoff meets the durability contract. A crash between enqueue and acknowledgment can produce duplicate retry records. Use a stable handoff identity and reconcile both sides before retrying an uncertain transfer.

------------------------------------------------------------------------

# Part 21 --- Retry Design C: Sorted-Set Scheduler

## 23. Concept

A sorted set can index due work by timestamp in milliseconds. Use a stable retry reference as the member and a bounded query such as `ZRANGE <schedule> -inf <now-ms> BYSCORE LIMIT 0 20` where supported. Two workers can read the same references. Removing a member before dispatch can strand work if a worker crashes.

Atomically reserve eligible work with a recoverable lease or transfer it to a durable ready queue. Recover expired reservations and keep delivery idempotent. Verify same-slot requirements for multi-key scripts. Redis scripting prevents interleaving but cannot roll back earlier writes after a runtime error.

------------------------------------------------------------------------

# Part 22 --- Retry Metadata

## 24. Recommended

Track:

``` text
event ID
original stream ID
attempt
first failure time
last failure time
failure class
next retry time
```

Do not store sensitive exception payloads unnecessarily.

------------------------------------------------------------------------

# Part 23 --- Poison Event

## 25. Definition

A poison event fails consistently regardless of retry timing.

Example:

``` json
{
  "event_version": 999,
  "required_field": null
}
```

Repeated retries waste capacity.

------------------------------------------------------------------------

# Part 24 --- Poison Isolation

## 26. Policy

Commit the quarantine record before XACK. If the handoff fails, leave the source entry recoverable. If the acknowledgment fails, verify the existing quarantine record before acknowledging again. Do not count a quarantined event as a successful business outcome. If entity order matters, isolate dependent later events until the gap is resolved.

------------------------------------------------------------------------

# Part 25 --- Dead-Letter Queue

## 27. Redis Stream DLQ

Example:

``` text
tutorial:chapter33:orders:dlq
```

DLQ entry:

``` text
event_id
original_stream
original_stream_id
event_type
attempt
failure_class
failure_reason_code
failed_at
```

------------------------------------------------------------------------

# Part 26 --- Payload Policy

## 28. Avoid Blind Copies

A reference into a stream that may be trimmed before triage is insufficient. Define a protected copy or durable source reference that survives the maximum replay delay. Retain the original schema, identity and audit trail. Limit access, redact exception text and apply the approved data-retention policy.

------------------------------------------------------------------------

# Part 27 --- DLQ Monitoring

## 29. Required Metrics

Measure additions, unresolved count, oldest unresolved age, replay success and replay failures separately. XLEN counts retained entries, including any already resolved but still stored. Track resolution in a durable ledger. Use bounded reason codes and versions as labels. Keep event IDs and raw payloads out of metrics.

------------------------------------------------------------------------

# Part 28 --- DLQ Ownership

## 30. Operational Requirement

Every DLQ needs:

``` text
owner
alert threshold
triage procedure
fix workflow
replay procedure
retention
```

------------------------------------------------------------------------

# Part 29 --- Replay Safety

## 31. Never Blindly Replay Everything

Before replay:

``` text
fix root cause
validate one event
confirm idempotency
confirm downstream capacity
rate-limit replay
monitor errors
```

------------------------------------------------------------------------

# Part 30 --- Replay Batch

## 32. Bounded

Example operational sequence:

``` text
replay 10
validate
replay 100
validate
increase gradually
```

Avoid sending a large DLQ directly into a recovering downstream system.

------------------------------------------------------------------------

# Part 31 --- Replay Identity

## 33. Preserve Event ID

Preserve the business identity for a retry of the same logical effect. Retain the original stream ID, source generation and group alongside a new replay operation ID. Reject an identical event ID with conflicting business content. A compensating operation or a genuinely new intended effect needs its own explicitly linked identity.

------------------------------------------------------------------------

# Part 32 --- Idempotency

## 34. Core Requirement

Consumers must assume that an event can be delivered more than once.

Design:

``` text
same event
+
multiple processing attempts
=
one intended business effect
```

------------------------------------------------------------------------

# Part 33 --- Database Constraint

## 35. Strong Pattern

Scope a unique receipt to the tenant, event source, intended effect and business event ID. Verify the immutable input on duplicate delivery. Commit the receipt and the effect in one authoritative transaction. If the destination is an external service, use its idempotency contract or an outbox with reconciliation. A local database transaction does not encompass a remote API.

------------------------------------------------------------------------

# Part 34 --- State Version

## 36. Alternative

If events describe entity versions:

``` text
customer 1001 version 7
```

consumer can reject an already-applied or older version according to
domain semantics.

------------------------------------------------------------------------

# Part 35 --- Redis Deduplication Window

## 37. Bounded Suppression

An expiring SET NX marker can suppress repeated best-effort notifications. If set before a business write, a crash can leave a marker for work that never happened. If set afterward, a crash can allow the effect to repeat. Eviction or failover can also remove a marker. The lab uses a transactional ledger for correctness.

------------------------------------------------------------------------

# Part 36 --- Deduplication Window

## 38. Sizing

The window should exceed the plausible duplicate/replay interval if
Redis markers are used.

Consider:

``` text
consumer outage
retry horizon
DLQ replay delay
deployment delay
retention
```

------------------------------------------------------------------------

# Part 37 --- Idempotency Race

## 39. Check-Then-Act Risk

Unsafe:

``` text
check marker
perform business action
write marker
```

Two consumers can race.

Use an atomic/authoritative design appropriate to the business effect.

------------------------------------------------------------------------

# Part 38 --- ACK Boundary

## 40. Failure Window

A business commit followed by a crash can leave a pending delivery. The replacement verifies the committed effect and tries to acknowledge that entry. XACK returning zero means no matching pending ID was removed. A lost reply may follow a successful acknowledgment. Check the exact group and entry, preserve the receipt and investigate disagreement. Do not reapply a business effect based on ACK status.

------------------------------------------------------------------------

# Part 39 --- Consumer Fleet Outage

## 41. Scenario

Producer continues:

``` text
5,000 events/sec
```

Consumers are offline:

``` text
30 minutes
```

Backlog:

``` text
5,000 × 1,800
=
9,000,000 events
```

before considering retention and entry-size overhead.

------------------------------------------------------------------------

# Part 40 --- Catch-Up Capacity

## 42. Formula

Define P as incoming distinct work per second and C as sustainable distinct completions per second for the same scope. Exclude duplicate deliveries and retry attempts from completion throughput. Count quarantine separately if measuring business success. Positive net recovery requires C greater than P. Measure C while serving live traffic and retries.

------------------------------------------------------------------------

# Part 41 --- Catch-Up Time

## 43. Formula

``` text
catch-up time
=
backlog
/
(consumer capacity - producer rate)
```

Example:

``` text
backlog = 9,000,000
P = 5,000/sec
C = 8,000/sec
net = 3,000/sec

catch-up = 3,000 sec
≈ 50 minutes
```

assuming dependencies sustain the rate.

------------------------------------------------------------------------

# Part 42 --- Recovery Storm

## 44. Risk

Starting all consumers at maximum speed can overload:

``` text
database
HTTP dependencies
Redis
network
CPU
```

A backlog is not permission to ignore downstream capacity.

------------------------------------------------------------------------

# Part 43 --- Recovery Pacing

## 45. Controls

Use:

``` text
consumer concurrency
batch size
rate limit
dependency concurrency
retry budget
gradual replica scaling
```

------------------------------------------------------------------------

# Part 44 --- Lag SLO

## 46. Define Time, Not Only Count

For example, require 99% of accepted events to reach the intended business commit within 60 seconds of acceptance. Define the eligible cohort and evaluation window. Include overdue unfinished events, quarantined events and missing outcomes in the denominator. Measure duplicates once by logical identity. A histogram of successful completions alone can hide an outage.

------------------------------------------------------------------------

# Part 45 --- Oldest Pending Age

## 47. Critical Signal

Track oldest unfinished business age from trusted acceptance timestamps. Separately measure time since last delivery from XPENDING and the age of the first recorded failure. A repeatedly reclaimed six-hour-old event may have an idle time of only a few milliseconds. Alert on missing timestamps and clock skew.

------------------------------------------------------------------------

# Part 46 --- Consumer Health

## 48. Useful Signals

Correlate application heartbeats and committed progress with XINFO CONSUMERS. From Redis 7.2, idle measures time since the last attempted interaction and inactive measures time since the last successful interaction. Earlier releases used different idle semantics. A consumer can poll successfully without committing business work.

------------------------------------------------------------------------

# Part 47 --- Zombie Consumer

## 49. Definition

A consumer may still exist in group metadata even though its process is
gone.

Operational cleanup must distinguish:

``` text
inactive metadata
from
pending work still assigned to it
```

Do not remove consumer metadata without understanding pending ownership.

------------------------------------------------------------------------

# Part 48 --- Consumer Deletion

## 50. Caution

XGROUP DELCONSUMER can make the consumer's pending work unclaimable. Stop or fence the old worker, transfer or resolve every assigned delivery, then verify no pending entries remain under that identity before considering authorized removal. Never delete consumers just to reduce a dashboard count.

------------------------------------------------------------------------

# Part 49 --- Retention vs. Recovery

## 51. Recovery Window

Budget for the maximum outage, restart and catch-up times, retry horizon, replay requirements and margin. Validate against the slowest required group and the oldest needed payload. Default trimming can remove pending payloads while retaining their references. Redis 8.2+ ACKED trimming, where supported, can preserve unacknowledged entries but may overshoot a length target. Monitor memory runway and consider eviction, key expiry, persistence and failover separately.

------------------------------------------------------------------------

# Part 50 --- Retention Example

## 52. Scenario

If the system must tolerate:

``` text
2-hour consumer outage
+
1-hour catch-up
```

then a 30-minute retention policy is incompatible with that recovery
requirement.

------------------------------------------------------------------------

# Part 51 --- DLQ Retention

## 53. Separate Policy

DLQ events may need different retention from the primary stream.

Define:

``` text
maximum triage delay
audit requirement
replay requirement
sensitive-data policy
```

------------------------------------------------------------------------

# Part 52 --- Backpressure

## 54. Consumer Side

Bound:

``` text
batch size
workers
in-flight operations
downstream connections
```

Do not load huge batches into application memory merely because a
backlog exists.

------------------------------------------------------------------------

# Part 53 --- Producer Backpressure

## 55. When Possible

If lag becomes unsafe, systems may need to:

``` text
slow producers
reject low-priority work
shed optional events
switch to degraded mode
```

only where business semantics allow.

------------------------------------------------------------------------

# Part 54 --- Priority

## 56. Separate Workloads

If critical and bulk events share one stream/group, bulk backlog may
affect critical work.

Possible design:

``` text
critical stream
standard stream
bulk stream
```

But more streams increase operational complexity.

------------------------------------------------------------------------

# Part 55 --- Ordering vs. Parallelism

## 57. Tradeoff

More consumers improve parallelism but may complicate business ordering.

If events for the same entity must be processed in order, design
partitioning/version checks accordingly.

------------------------------------------------------------------------

# Part 56 --- Observability Dashboard

## 58. Producer Panel

Show:

``` text
events/sec
errors/sec
P95/P99 publish latency
event bytes
```

------------------------------------------------------------------------

## 59. Stream Panel

Show:

``` text
XLEN
memory
retention behavior
growth rate
```

------------------------------------------------------------------------

## 60. Consumer Group Panel

Show XINFO GROUPS lag, PEL count, oldest delivery idle time, oldest unfinished age, successful commits, reclaim rate and active workers. Lag estimates entries still awaiting first delivery and may be null. Unknown lag needs investigation. Zero lag can coexist with a stalled PEL. Reconcile missing payloads separately because cleaning a stale PEL reference can reduce pending count without finishing any work.

------------------------------------------------------------------------

## 61. Reliability Panel

Show:

``` text
retry rate
retry exhausted
DLQ rate
DLQ length
duplicate suppressed
idempotency conflicts
```

------------------------------------------------------------------------

## 62. Dependency Panel

Show:

``` text
DB latency/errors
HTTP latency/errors
connection pool saturation
rate-limit responses
```

Correlate consumer problems with dependency health.

------------------------------------------------------------------------

# Part 57 --- Alerting

## 63. Alert on Trends

Useful alerts include:

``` text
lag SLO breach
oldest pending too old
DLQ rate > baseline
DLQ oldest age
consumer processing stopped
backlog growth sustained
retry amplification
```

------------------------------------------------------------------------

# Part 58 --- Hands-On Lab

## 64. Objectives

Run the offline SQLite lab to check retry deadlines, crash recovery, duplicate handling, quarantine, replay and catch-up calculations. The optional Redis exercise verifies one timed handoff between consumers. It does not create a production scheduler or a Redis DLQ.

------------------------------------------------------------------------

# Part 59 --- Prerequisites

## 65. Install

Use Python 3.12 with SQLite 3.24+ and assertions enabled. Save §§73 and 75 together and run `python check33.py`. The offline test uses a temporary database. Keep Python 3.12's default legacy transaction control with isolation_level IMMEDIATE. Do not enable autocommit.

For optional live work, also save the verified files live32.py and chapter32_consumer.py from [Chapter 32](32-redis-streams-consumer-groups-durable-event-processing.md) and ttl_connection.py from [Chapter 11](11-ttl-expiration-cache-freshness-engineering.md). Use a disposable single-writer database with XAUTOCLAIM support, verified TLS, scoped credentials, binary replies, finite timeouts and no automatic retries. Confirm permissions for connection checks, EVAL, EXISTS, XADD, PEXPIRE, PTTL, XGROUP CREATE, XREADGROUP, XPENDING, XAUTOCLAIM, XACK and XLEN. Skip live work if any prerequisite is missing.

------------------------------------------------------------------------

# Part 60 --- Lab Keys

## 66. Names

The live driver generates one `tutorial:chapter33:<run-id>` key, a lab group and two consumer identities. No preexisting stream is reused. The three local SQLite tables represent retry and quarantine state, committed effects and replay history. All fixtures use synthetic data.

------------------------------------------------------------------------

# Part 61 --- Producer

## 67. Create Events

Use the single driver in §72 for §§67–72. It calls Chapter 32's SEED script to append one event only to an absent run key and apply a 60-second TTL. This expiry is solely for the disposable fixture. A script failure after XADD can leave a persistent key. Confirm permissions first.

------------------------------------------------------------------------

# Part 62 --- Create Group

## 68. Command

Create the lab group at 0-0 so the preexisting fixture is eligible. Stop if creation is unexpected. Never reset a shared group or ignore an unexplained BUSYGROUP error.

------------------------------------------------------------------------

# Part 63 --- Create Pending Work

## 69. Read Without ACK

The first worker requests one new delivery and verifies all fixture fields. Its simulated transient failure commits a retry deadline but issues no acknowledgment. The worker then closes its local connection.

------------------------------------------------------------------------

# Part 64 --- Inspect PEL

## 70. Command

Expect one pending entry before recovery. For a scoped investigation inspect XPENDING with a bounded count and compare the owner and idle time with the retry ledger. The PEL contains no application due timestamp.

------------------------------------------------------------------------

# Part 65 --- Crash Simulation

## 71. Procedure

The first worker has stopped before the replacement claims work. The one-second claim threshold and short sleep serve this single-entry lab only. The live driver uses elapsed monotonic time within one process. For persisted retry due times across restarts, use a trusted shared clock and define behavior under clock changes.

------------------------------------------------------------------------

# Part 66 --- Auto-Claim

## 72. Example

Save as `live33.py` and run `python live33.py` after §65. The driver imports Chapter 32's bounded claim helper. It validates the original ID and payload, reopens SQLite and acknowledges only after a committed local effect.

```python
from contextlib import closing
from pathlib import Path
from secrets import token_hex
from tempfile import TemporaryDirectory
from time import monotonic, sleep
from live32 import SEED, one, require, claim_pass
from recovery33 import open_store, deliver


def run(client):
    stream = b"tutorial:chapter33:" + token_hex(16).encode()
    print("Synthetic stream", stream.decode())
    group = b"lab"
    sid = client.eval(SEED, 1, stream)
    require(type(sid) is bytes)
    require(client.xgroup_create(stream, group, id=b"0-0") is True)
    entry, fields = one(client.xreadgroup(group, b"first", {stream: b">"},
                                          count=1, block=250), stream)
    require(entry == sid and fields == {b"event_id": b"e1",
            b"event_version": b"1", b"order_id": b"1001"})

    def ack(value):
        require(value == sid.decode("ascii"))
        return client.xack(stream, group, sid)

    with TemporaryDirectory() as tmp:
        path = Path(tmp) / "retry.db"
        start = monotonic()
        with closing(open_store(path)) as db:
            require(deliver(db, sid.decode("ascii"), "e1", "1001", 0,
                            "transient", ack) == "retry")
        require(client.xpending(stream, group)["pending"] == 1)
        # The first consumer is stopped. This is an isolated one-entry fixture.
        sleep(1.1)
        with closing(open_store(path)) as db:
            def recover(claimed, data):
                require(claimed == sid and data == fields)
                now = int((monotonic() - start) * 1000)
                require(deliver(db, sid.decode("ascii"), "e1", "1001",
                                now, "ok", ack) == "done")

            require(claim_pass(client, stream, group, b"second", 1000, recover) is None)
            require(db.execute("SELECT count(*) FROM effects").fetchone() == (1,))
        require(client.xpending(stream, group)["pending"] == 0)
        require(client.xlen(stream) == 1 and client.pttl(stream) > 0)
    print("One effect, zero pending, one retained")


if __name__ == "__main__":
    from ttl_connection import connect_approved
    client = connect_approved("DISPOSABLE RETRY LAB")
    try:
        run(client)
    except Exception as exc:
        raise SystemExit(f"Inconclusive: {type(exc).__name__}. Stop and reconcile.") from None
    finally:
        client.close()
```

Expect “One effect, zero pending, one retained”. A missing payload, unexpected cursor, early retry or uncertain ACK makes the run inconclusive. Stop and reconcile. Temporary lab state is intentionally discarded on exit.

------------------------------------------------------------------------

# Part 67 --- Retry Metadata

## 73. Transactional retry ledger

Save as `recovery33.py`. The application keeps the stream delivery pending while a local ledger records eligibility. The supplied outcome is a simulated result. No remote work is performed. The only business effect is the insertion into effects. In real code check eligibility before starting a side effect and use a recoverable reservation for concurrent workers.

The model assumes one trusted source, tenant, group and effect type. It uses integer milliseconds, deterministic delays and a single approved replay per quarantined event. The database serializes writers for this exercise. It is not a distributed scheduler.

```python
import sqlite3


def open_store(path):
    db = sqlite3.connect(path, timeout=1, isolation_level="IMMEDIATE")
    db.executescript("""
        CREATE TABLE IF NOT EXISTS jobs(
            event TEXT PRIMARY KEY, item TEXT, attempts INTEGER,
            due INTEGER, state TEXT, original TEXT, reason TEXT);
        CREATE TABLE IF NOT EXISTS effects(event TEXT PRIMARY KEY, item TEXT);
        CREATE TABLE IF NOT EXISTS replay_log(
            replay TEXT PRIMARY KEY, event TEXT UNIQUE, at_ms INTEGER);
    """)
    return db


def deliver(db, entry, event, item, now, outcome, ack, crash=False):
    # Synthetic inputs from a single trusted source, tenant and subscriber.
    if any(type(v) is not str or not 1 <= len(v) <= 64 for v in (entry, event, item)):
        raise ValueError("invalid identity")
    if type(now) is not int or now < 0 or outcome not in ("ok", "transient", "permanent"):
        raise ValueError("unclassified input")
    with db:
        db.execute("""INSERT INTO jobs VALUES(?,?,0,0,'waiting',?,'')
                      ON CONFLICT(event) DO NOTHING""", (event, item, entry))
        saved, n, due, state = db.execute(
            "SELECT item, attempts, due, state FROM jobs WHERE event=?", (event,)
        ).fetchone()
        if saved != item:
            raise ValueError("conflicting event identity")
        if state == "waiting":
            if now < due:
                return "deferred"
            n += 1
            reason = ""
            if outcome == "ok":
                db.execute("INSERT INTO effects VALUES(?,?)", (event, item))
                state = "done"
            elif outcome == "permanent" or n >= 3:
                state = "quarantine"
                reason = "invalid" if outcome == "permanent" else "exhausted"
            else:
                due = now + 1000 * 2**(n - 1)
            db.execute("""UPDATE jobs SET attempts=?, due=?, state=?, reason=?
                          WHERE event=?""", (n, due, state, reason, event))
        if crash:
            raise RuntimeError("before commit")
    if state == "waiting":
        return "retry"
    if ack(entry) != 1:
        raise RuntimeError("reconcile ACK")
    return state


def replay_one(db, event, replay, now):
    # Operator already verified the repair. The local effect is the entire action.
    if type(replay) is not str or not 1 <= len(replay) <= 64 or type(now) is not int or now < 0:
        raise ValueError("invalid replay metadata")
    with db:
        changed = db.execute("""UPDATE jobs SET state='replayed'
                                WHERE event=? AND state='quarantine'""", (event,))
        if changed.rowcount != 1:
            raise ValueError("no open quarantine")
        db.execute("INSERT INTO replay_log VALUES(?,?,?)", (replay, event, now))
        db.execute("INSERT INTO effects SELECT event,item FROM jobs WHERE event=?", (event,))


def catchup(backlog, incoming, completed):
    if any(type(x) is not int or x < 0 for x in (backlog, incoming, completed)):
        raise ValueError("use nonnegative integers")
    if backlog == 0:
        return 0
    net = completed - incoming
    return (backlog + net - 1) // net if net > 0 else None
```

------------------------------------------------------------------------

# Part 68 --- Poison Event

## 74. Classify the fixtures

Event b fails transiently three times. Event c has a deterministic permanent failure. The exercise assumes its original input is valid after a handler fix. An unclassified outcome or invalid identity raises an exception before ACK. Production needs a separate protected triage path for malformed or missing identities.

------------------------------------------------------------------------

# Part 69 --- Quarantine and Replay Tests

## 75. Example

Save as `check33.py`. The pending set simulates group state outside the database. The lost-reply callback models the branch where pending work remains. No Redis server is contacted.

```python
from contextlib import closing
from pathlib import Path
from tempfile import TemporaryDirectory
from recovery33 import open_store, deliver, replay_one, catchup


def fails(error, fn):
    try:
        fn()
    except error:
        return
    raise AssertionError("failure expected")


pending = {"1-0", "2-0", "3-0", "4-0"}


def ack(entry):
    if entry not in pending:
        return 0
    pending.remove(entry)
    return 1


def no_reply(entry):
    raise TimeoutError("unknown outcome")


with TemporaryDirectory() as tmp:
    path = Path(tmp) / "retry.db"
    with closing(open_store(path)) as db:
        fails(RuntimeError, lambda: deliver(db, "1-0", "a", "10", 0, "ok", ack, True))
        assert db.execute("SELECT count(*) FROM effects").fetchone() == (0,)
        assert deliver(db, "1-0", "a", "10", 0, "transient", ack) == "retry"
        assert deliver(db, "1-0", "a", "10", 999, "ok", ack) == "deferred"
        assert "1-0" in pending

    with closing(open_store(path)) as db:
        fails(TimeoutError, lambda: deliver(db, "1-0", "a", "10", 1000, "ok", no_reply))
        assert deliver(db, "1-0", "a", "10", 1001, "ok", ack) == "done"
        assert deliver(db, "2-0", "a", "10", 1002, "ok", ack) == "done"
        for t, result in [(0, "retry"), (1000, "retry"), (2999, "deferred"),
                          (3000, "quarantine")]:
            assert deliver(db, "3-0", "b", "20", t, "transient", ack) == result
        assert deliver(db, "4-0", "c", "30", 0, "permanent", ack) == "quarantine"
        assert not pending
        assert db.execute("SELECT attempts FROM jobs WHERE event='b'").fetchone() == (3,)
        replay_one(db, "c", "r1", 4000)
        fails(ValueError, lambda: replay_one(db, "c", "r2", 4001))
        assert db.execute("SELECT event FROM effects ORDER BY event").fetchall() == [("a",), ("c",)]
        assert db.execute("SELECT event FROM jobs WHERE state='quarantine'").fetchall() == [("b",)]

assert catchup(9000000, 5000, 8000) == 3000
assert catchup(10, 5, 5) is None and catchup(10, 5, 4) is None
assert catchup(0, 5, 4) == 0 and catchup(10, 5, 8) == 4
print("Retry, quarantine, replay and capacity checks passed")
```

Expected output is “Retry, quarantine, replay and capacity checks passed”. A quarantined row retains its original entry, item, attempts and reason. The replay log records the approved local replay. Production also requires protected payload retention and operator identity.

------------------------------------------------------------------------

# Part 70 --- Idempotency Lab

## 76. Duplicate delivery

Event a fails before commit. The next attempt records a retry at 1,000 ms. At 999 ms the handler defers. At 1,000 ms the effect commits but the ACK result is unknown. A redelivery and a second stream ID for the same business event must leave one effect.

------------------------------------------------------------------------

# Part 71 --- Idempotency Limitation

## 77. Important

The mock ACK and temporary database cannot prove Redis persistence, cross-system atomicity or real failover behavior. An exception before commit rolls back the local writes. After commit the ledger must survive any subsequent ACK failure. Never discard a production ledger after an uncertain outcome.

------------------------------------------------------------------------

# Part 72 --- DLQ Replay Lab

## 78. Procedure

After a simulated handler fix, replay only c using replay ID r1. The state transition, audit row and effect commit together. A second replay is rejected. Event b remains unresolved. A real replay through XADD creates a new delivery and requires an explicit authorized transition out of quarantine. Reusing the normal terminal-state path would merely acknowledge the new delivery without applying the repair.

------------------------------------------------------------------------

# Part 73 --- Outage Backlog Lab

## 79. Procedure

Model 5,000 events/s during a 30-minute outage. With no prior backlog and no processing, 9,000,000 events accumulate. Measure actual retained work separately. A lower observed count after trimming may indicate data loss.

------------------------------------------------------------------------

# Part 74 --- Catch-Up Calculator

## 80. Python

Use catchup() from §73. It returns whole seconds rounded up, zero for an empty backlog and None for a positive backlog with no spare capacity. At 8,000 completions/s and 5,000 arrivals/s the example takes 3,000 seconds. With the outage, that is 80 minutes from interruption to full catch-up before any margin.

------------------------------------------------------------------------

# Part 75 --- Recovery Pacing Lab

## 81. Compare

| Sustainable completions/s | Live arrivals/s | Spare capacity/s | Time for 9 million |
|---:|---:|---:|---:|
| 5,000 | 5,000 | 0 | No convergence |
| 6,000 | 5,000 | 1,000 | 150 minutes |
| 8,000 | 5,000 | 3,000 | 50 minutes |

Treat these as scenarios. Measure downstream latency, errors, pool saturation and confirmed completion rate before adding workers. Pause replay first if recovery threatens live service.

------------------------------------------------------------------------

# Part 76 --- Failure Injection

## 82. Failure 1 --- Consumer Crash

Use the local crash flag in §75. Confirm no effect and no ACK. Separately verify the pending ownership change in the optional live exercise.

------------------------------------------------------------------------

## 83. Failure 2 --- Crash After Business Commit

Use the lost-reply callback after commit. Reopen the receipt and verify redelivery creates no additional effect. Also model an ACK that succeeds before its reply disappears.

------------------------------------------------------------------------

## 84. Failure 3 --- Reclaim Too Early

Model 20 seconds of processing with a five-second claim threshold. Both workers can overlap for 15 seconds. Verify the effect constraint under concurrent submissions.

------------------------------------------------------------------------

## 85. Failure 4 --- Infinite Retry

Use the deterministic failures in §75. Verify immediate quarantine for a permanent fault and no fourth execution for the exhausted event. Model the cost of missing limits without running an infinite loop.

------------------------------------------------------------------------

## 86. Failure 5 --- Retry Storm

Model 100 events with two retries each. Compare 300 total attempts with a shared allowance of 20 additional attempts. Use jitter to spread demand and a cap to reduce it.

------------------------------------------------------------------------

## 87. Failure 6 --- DLQ Replay Storm

For 1,000 quarantined records and a replay allowance of ten per second, budget at least 100 seconds for dispatch. Inject a failed first canary in the model and require replay to stop.

------------------------------------------------------------------------

## 88. Failure 7 --- Deduplication Window Too Short

Model a receipt that expires at hour 24 and replay at hour 25. The receipt can no longer prevent a second effect. Compare with the durable uniqueness check in §73.

------------------------------------------------------------------------

## 89. Failure 8 --- Fleet Outage

Use the outage in §79 and the pacing scenarios in §81. Distinguish retained entries, undelivered work, pending work and actual business outcomes.

------------------------------------------------------------------------

## 90. Failure 9 --- Insufficient Catch-Up Capacity

Exercise the equal-rate and lower-rate cases in §75. A positive backlog has no finite catch-up time under either constant rate.

------------------------------------------------------------------------

## 91. Failure 10 --- Retention Shorter Than Recovery Objective

At 5,000 entries/s, a 30-minute history holds about nine million entries. During a two-hour outage 36 million arrive. Estimate the 27 million entries outside that window and identify an independent recovery source. Do not trim operational streams to create this failure.

------------------------------------------------------------------------

# Part 77 --- Troubleshooting

## 92. Pending Count Increasing

Check:

``` text
consumer processing time
consumer errors
ACK failures
dependency latency
consumer crashes
```

------------------------------------------------------------------------

## 93. Old Pending Age Increasing

Check:

``` text
dead consumer
stuck processing
recovery worker
reclaim threshold
poison event
```

------------------------------------------------------------------------

## 94. Reclaim Rate High

Check:

``` text
consumer instability
threshold too low
processing slowdown
node/pod churn
network failures
```

High reclaim rate is not normal success.

------------------------------------------------------------------------

## 95. Retry Rate High

Check:

``` text
dependency outage
bad deployment
timeout settings
rate limiting
poison events
```

------------------------------------------------------------------------

## 96. DLQ Growing

Group by:

``` text
failure class
event type
producer version
consumer version
```

Look for systemic patterns.

------------------------------------------------------------------------

## 97. Duplicate Effects

Check:

``` text
ACK boundary
consumer crash
reclaim
idempotency race
dedupe retention
manual replay
```

------------------------------------------------------------------------

## 98. Backlog Not Shrinking

Calculate:

``` text
consumer rate - producer rate
```

If result is zero or negative, catch-up is mathematically impossible.

------------------------------------------------------------------------

## 99. Recovery Hurts Database

Reduce:

``` text
consumer replicas
concurrency
batch size
replay rate
```

Protect the database before accelerating backlog recovery.

------------------------------------------------------------------------

# Part 78 --- Production Runbooks

## 100. Runbook --- Growing PEL

``` text
1. Measure pending count.
2. Measure oldest pending age.
3. Identify owning consumers.
4. Check consumer health.
5. Compare idle age with processing P99.
6. Recover only abandoned work.
7. Process idempotently.
8. Quarantine poison events.
9. Verify PEL declines.
10. Correct root cause.
```

------------------------------------------------------------------------

## 101. Runbook --- Retry Storm

``` text
1. Measure original vs retry rate.
2. Identify failure class.
3. Check dependency health.
4. Cap consumer concurrency.
5. Stop immediate infinite retry.
6. Apply backoff/jitter.
7. Enforce retry budget.
8. DLQ permanent failures.
9. Verify dependency recovery.
10. Restore throughput gradually.
```

------------------------------------------------------------------------

## 102. Runbook --- DLQ Growth

``` text
1. Measure DLQ growth rate.
2. Group by failure reason.
3. Identify affected producer/consumer version.
4. Stop bad producer if necessary.
5. Fix root cause.
6. Validate one quarantined event.
7. Confirm idempotency.
8. Replay bounded batch.
9. Monitor downstream.
10. Continue until backlog is resolved.
```

------------------------------------------------------------------------

## 103. Runbook --- Consumer Fleet Outage Recovery

``` text
1. Confirm Redis/stream health.
2. Measure backlog.
3. Measure producer rate.
4. Determine downstream safe capacity.
5. Calculate required consumer capacity.
6. Start consumers gradually.
7. Recover abandoned pending entries.
8. Pace retries/replay.
9. Track lag until SLO restored.
10. Review outage/catch-up capacity.
```

------------------------------------------------------------------------

## 104. Runbook --- Duplicate Processing Incident

``` text
1. Identify duplicated event ID.
2. Identify all delivery attempts.
3. Check ACK timing.
4. Check reclaim history.
5. Check idempotency record/constraint.
6. Stop unsafe replay/retry if needed.
7. Correct business state.
8. Fix idempotency design.
9. Add duplicate telemetry.
10. Re-test crash-after-commit scenario.
```

------------------------------------------------------------------------

# Part 79 --- Reliability Design Template

## 105. Fields

``` text
Stream:
Consumer group:
Owner:
Processing SLO:
Producer rate:
Peak producer rate:
Consumer capacity:
Normal P50/P95/P99:
ACK point:
Retryable errors:
Non-retryable errors:
Unknown-error policy:
Retry attempts:
Backoff:
Jitter:
Retry scheduler:
Reclaim threshold:
Recovery consumer:
Idempotency mechanism:
Deduplication window:
DLQ:
DLQ owner:
DLQ retention:
Replay procedure:
Retention window:
Maximum outage objective:
Catch-up objective:
Lag SLO:
Pending alert:
Oldest-pending alert:
Dashboard:
Runbook:
```

------------------------------------------------------------------------

# Part 80 --- Reliability Capacity Worksheet

## 106. Backlog

For constant rates, estimate backlog as initial unfinished work plus arrivals during the outage minus distinct completions, floored at zero. If all consumers stop with zero initial backlog, multiply arrival rate by outage duration. Reconcile missing or trimmed records separately.

------------------------------------------------------------------------

## 107. Net Recovery

``` text
net recovery rate
=
consumer capacity
-
live producer rate
```

------------------------------------------------------------------------

## 108. Catch-Up

``` text
catch-up time
=
backlog
/
net recovery rate
```

when net recovery is positive.

------------------------------------------------------------------------

## 109. Retry Load

Approximate:

``` text
retry attempts/sec
=
failed events/sec
× average retries
```

Model this separately from original traffic.

------------------------------------------------------------------------

# Part 81 --- Lag SLO Example

## 110. Example

``` text
Normal:
P99 processing age < 30 seconds

Warning:
oldest unprocessed age > 60 seconds for 5 minutes

Critical:
oldest unprocessed age > 5 minutes
```

Thresholds must be derived from actual business requirements.

------------------------------------------------------------------------

# Part 82 --- Recovery Readiness Review

## 111. Questions

Before production:

``` text
How long can consumers be offline?
How much backlog accumulates?
Can retention preserve it?
Can consumers catch up?
Can dependencies survive catch-up?
How are abandoned messages recovered?
How are poison events isolated?
Can DLQ be replayed safely?
How are duplicates prevented?
```

------------------------------------------------------------------------

# Production Acceptance Checklist

## 112. Reliability Engineering

-   [ ] Event lifecycle documented.
-   [ ] ACK boundary documented.
-   [ ] Normal processing P50/P95/P99 measured.
-   [ ] PEL monitored.
-   [ ] Oldest pending age monitored.
-   [ ] Reclaim threshold based on measured processing.
-   [ ] Recovery worker tested.
-   [ ] Retryable failures defined.
-   [ ] Non-retryable failures defined.
-   [ ] Unknown-failure policy defined.
-   [ ] Retry count bounded.
-   [ ] Backoff configured.
-   [ ] Jitter considered.
-   [ ] Retry amplification measured.
-   [ ] Poison-event policy tested.
-   [ ] DLQ implemented where required.
-   [ ] DLQ monitored.
-   [ ] DLQ ownership assigned.
-   [ ] Replay procedure tested.
-   [ ] Replay rate bounded.
-   [ ] Idempotency mechanism tested.
-   [ ] Crash-after-commit test passed.
-   [ ] Deduplication window justified.
-   [ ] Retention supports recovery objective.
-   [ ] Consumer outage backlog modeled.
-   [ ] Catch-up capacity measured.
-   [ ] Recovery pacing tested.
-   [ ] Lag SLO defined.
-   [ ] Reliability dashboard implemented.
-   [ ] Production runbooks validated.

------------------------------------------------------------------------

# Knowledge Validation

## 113. Questions

You should be able to answer:

1.  What does the Pending Entries List represent?
2.  Why is a pending message not automatically a failed message?
3.  What makes work abandoned?
4.  Why must reclaim thresholds be based on processing latency?
5.  What can happen if work is reclaimed too early?
6.  What does `XCLAIM` do?
7.  What does `XAUTOCLAIM` help automate?
8.  What is a recovery consumer?
9.  What is a retryable failure?
10. What is a non-retryable failure?
11. Why should unknown failures have bounded retry?
12. What is retry amplification?
13. Why is immediate infinite retry dangerous?
14. Why add backoff and jitter?
15. Why do Streams not automatically provide delayed retry scheduling?
16. What is a retry stream?
17. What is a poison event?
18. What belongs in a DLQ?
19. Why does a DLQ need an owner?
20. Why must replay be rate-limited?
21. Why preserve the business event ID during replay?
22. Why is idempotency required even with ACK?
23. What is a deduplication window?
24. Why can a Redis dedupe marker be insufficient for permanent
    correctness?
25. How do you calculate outage backlog?
26. How do you calculate net catch-up rate?
27. Why can a consumer fleet fail to catch up?
28. Why should lag SLOs use time?
29. Why must retention align with recovery objectives?
30. What must pass before stream reliability is production-ready?

------------------------------------------------------------------------

# Hands-On Acceptance Checklist

## 114. Lab Completion

-   [ ] Created Chapter 33 stream/group.
-   [ ] Generated events.
-   [ ] Created pending entries.
-   [ ] Inspected PEL.
-   [ ] Simulated consumer crash.
-   [ ] Reclaimed abandoned work.
-   [ ] Tested low reclaim threshold risk.
-   [ ] Created retry metadata.
-   [ ] Classified retryable failure.
-   [ ] Classified non-retryable failure.
-   [ ] Injected poison event.
-   [ ] Committed a local quarantine record.
-   [ ] Verified transactional idempotency.
-   [ ] Reviewed idempotency limitations.
-   [ ] Replayed one local quarantine record.
-   [ ] Used bounded replay.
-   [ ] Generated outage backlog.
-   [ ] Calculated catch-up capacity.
-   [ ] Tested recovery pacing.
-   [ ] Verified attempt exhaustion.
-   [ ] Tested retry storm.
-   [ ] Tested DLQ replay storm.
-   [ ] Tested short dedupe window.
-   [ ] Tested insufficient catch-up capacity.
-   [ ] Tested retention/recovery mismatch.
-   [ ] Completed ten failure scenarios.
-   [ ] Completed troubleshooting.
-   [ ] Reviewed five production runbooks.
-   [ ] Completed reliability template.
-   [ ] Completed production acceptance checklist.

------------------------------------------------------------------------

# 115. Lab Cleanup

The offline test and the optional driver close SQLite and discard their temporary directories. The live driver closes the Redis client. After the 60-second fixture lifetime and a margin for the last possible write, verify PTTL returns -2 for the exact printed stream. If the script failed or PTTL returns -1, reconcile the fixture with the disposable database owner. No namespace scan, bulk deletion or consumer removal is needed.

------------------------------------------------------------------------

# 116. Key Takeaways

1.  The Pending Entries List is the center of consumer-group recovery.
2.  Pending work is not necessarily failed work.
3.  Reclaim only when work is genuinely abandoned.
4.  Reclaim thresholds must be based on measured processing latency.
5.  Premature reclaim can create concurrent duplicate processing.
6.  Retryable and non-retryable failures must be classified explicitly.
7.  Unknown failures should not retry forever.
8.  Retry attempts consume real capacity and can amplify outages.
9.  Use bounded retries with backoff and jitter.
10. Redis Streams do not automatically provide delayed retry scheduling.
11. Poison events must be isolated so healthy work can continue.
12. A DLQ requires monitoring, ownership, retention, and replay
    procedures.
13. Never blindly replay a large DLQ.
14. Preserve business event identity through retries and replay.
15. ACK does not eliminate duplicate-processing windows.
16. Idempotency is therefore fundamental.
17. Deduplication windows must cover realistic retry/replay horizons.
18. Consumer outages require explicit backlog and catch-up modeling.
19. Recovery throughput must exceed live producer throughput to catch
    up.
20. Recovery must be paced to protect downstream systems.
21. Lag SLOs should reflect business processing age, not only message
    counts.
22. Retention must support the maximum outage and catch-up objective.
23. Oldest pending age is a critical operational signal.
24. Reliability dashboards should correlate Streams with downstream
    dependency health.
25. Production readiness means proving crash, retry, poison-event,
    replay, outage, and catch-up behavior before an incident.

------------------------------------------------------------------------

# 117. References

- [XPENDING](https://redis.io/docs/latest/commands/xpending/)
- [XACK](https://redis.io/docs/latest/commands/xack/)
- [XCLAIM](https://redis.io/docs/latest/commands/xclaim/)
- [XAUTOCLAIM](https://redis.io/docs/latest/commands/xautoclaim/)
- [XREADGROUP](https://redis.io/docs/latest/commands/xreadgroup/)
- [XGROUP DELCONSUMER](https://redis.io/docs/latest/commands/xgroup-delconsumer/)
- [XINFO CONSUMERS](https://redis.io/docs/latest/commands/xinfo-consumers/)
- [XINFO GROUPS](https://redis.io/docs/latest/commands/xinfo-groups/)
- [XTRIM](https://redis.io/docs/latest/commands/xtrim/)
- [XADD](https://redis.io/docs/latest/commands/xadd/)
- [ZADD](https://redis.io/docs/latest/commands/zadd/)
- [ZRANGE](https://redis.io/docs/latest/commands/zrange/)
- [XLEN](https://redis.io/docs/latest/commands/xlen/)
- [Redis Streams](https://redis.io/docs/latest/develop/data-types/streams/)
- [Python SQLite transaction control](https://docs.python.org/3/library/sqlite3.html)
- [Redis scripting](https://redis.io/docs/latest/develop/programmability/eval-intro/)
- [XNACK](https://redis.io/docs/latest/commands/xnack/)
- [Redis Software monitoring](https://redis.io/docs/latest/operate/rs/monitoring/)
- [redis-py command reference](https://redis.readthedocs.io/en/stable/commands.html)

Continue to [Chapter 34 — Redis Persistence, RDB, AOF & Durability Engineering](34-redis-persistence-rdb-aof-durability-engineering.md).

------------------------------------------------------------------------

# Next Chapter

[Chapter 34 — Redis Persistence: RDB, AOF & Durability Engineering](34-redis-persistence-rdb-aof-durability-engineering.md)

Chapter 34 will cover:

-   Redis in-memory durability model
-   RDB snapshots
-   AOF
-   fsync policies
-   RDB vs. AOF tradeoffs
-   restart recovery
-   data-loss windows
-   persistence overhead
-   disk latency
-   fork/copy-on-write considerations
-   rewrite behavior
-   storage capacity
-   backup vs. persistence
-   failure injection
-   restart validation
-   troubleshooting
-   production runbooks
-   acceptance validation
