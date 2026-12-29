# Chapter 003 — Requests, queues and replayable logs

[Previous · 002](002-when-a-business-event-becomes-a-record.md) · [Master contents](MASTER-TOC.md#part-01) · Part 01 · Kafka fundamentals and distributed systems

**60 minutes** · Beginner · Read Chapter 002 first. A paper walkthrough is sufficient. The optional exercise uses Python 3.11+ and the standard library.

A customer clicks **Place order**. The email provider is down for ten minutes. Tomorrow, an analyst discovers a bug and needs to recompute yesterday’s sales. Should the customer wait for either system?

By the end of this lesson, you will be able to choose how each system communicates, identify what an acknowledgement proves and plan a replay that leaves customer notifications alone.

**Beginner route** — Follow the diagram and predict the results on paper. An acknowledgement is a message confirming a particular step. An API is an agreed way for applications to communicate. HTTP is the request and response protocol used here. A consumer group is a set of readers that share the work of reading a stream. The Python model and configuration names are optional on the first pass.

## 1. Draw the boundaries · 10 minutes

Assume checkout promises a saved order number immediately. The order confirmation email may arrive later. Analytics must be able to rebuild yesterday’s totals. Those three requirements lead to three different decisions.

```mermaid
flowchart TD
    A["Checkout"] -->|"Create order"| B["Order service"]
    B -->|"201 Created and order ID"| A
    B -->|"Save order and publication intent together"| C["Order database and outbox"]
    C -->|"Relay publishes OrderCreated"| D["Kafka topic orders.events"]
    D -->|"Notification group"| E["Confirmation dispatcher"]
    E -->|"Enqueue confirmation job"| F["Work queue"]
    F -->|"One delivery attempt"| G["Email worker"]
    D -->|"Analytics group"| H["Sales reports"]
    D -->|"Dashboard group"| I["Live order view"]
```

The order service responds after the database transaction succeeds. The relay, a program that forwards saved events, publishes saved events independently. The notification group turns an order creation into a job to send an **order confirmation**. A payment receipt would require a confirmed payment instead. The payment service from Chapter 002 also writes to the topic and is omitted from this diagram.

The diagram illustrates a possible design. A Kafka consumer group could send confirmations directly. Add a separate work queue when the team needs independent job scheduling or a dedicated worker system and can operate the extra handoff.

## 2. What does success mean? · 15 minutes

### Request and response

A client sends a request and expects a correlated answer. In this API, a successful `POST /orders` returns `201 Created` and order ID `o42`. HTTP `202 Accepted` would mean that the request was accepted for processing and completion is still pending. A client receiving 202 needs a way to check the outcome. Acceptance does not guarantee that the server will eventually complete the work.

A timeout leaves the outcome uncertain. The service might have saved the order just before the connection failed. Look up the request using a stable checkout reference or retry under an agreed idempotency contract. A blind second submission could create a second order.

### Work queue

A queue holds pending jobs for workers. In the RabbitMQ example used here, workers compete for jobs on one queue and use manual acknowledgements. A worker acknowledges after successful handling. If its connection closes first, the broker can requeue the unacknowledged job.

Imagine the email provider accepted the message just before the worker crashed. Another worker may send it again. Use a stable job identity such as `order-confirmation:o42` and provider-supported idempotency where available. If the provider cannot deduplicate requests, preserve its response identifiers and plan for ambiguous outcomes. A broker acknowledgement alone cannot establish inbox delivery.

### Replayable log

Kafka appends records to ordered partitions. Reading a record leaves it available to other readers while it remains retained. In a conventional consumer group, a partition is assigned to one consumer at a time. Separate groups can read the same partition independently.

A **committed offset** tells the group where to resume for that partition. A consumer’s current position may be farther ahead because `poll()` has returned records to the application since its last commit. A background fetch into the client buffer alone does not advance that position. Committing progress leaves the records in the log. Retention can remove old history even when a group is behind, and compaction can remove older values for a key.

| Decision | Checkout | Email | Analytics |
|---|---|---|---|
| What needs to happen? | Return an order ID | Complete a pending job | Derive a report from history |
| What signals progress? | API response | Worker acknowledgement | Group offset per partition |
| What can go wrong? | Response is lost | Job runs twice | History expires before replay |
| What should we monitor? | Timeout rate and 95th percentile response time (the time within which 95% of requests finish) | Oldest pending job and redeliveries | Freshness, lag and earliest available offset |

## 3. Predict the replay · 10 minutes

Return to the single partition from Chapter 002. Offsets 18, 19 and 20 hold event IDs `e1`, `e2` and `e2`. Offset 21 is the next write position. No new events arrive during the exercise.

| Reader | Starting position | Records available now |
|---|---|---|
| Dashboard | Committed 21 | None |
| Analytics | Committed 19 | Offsets 19 and 20 |
| New report rebuild | Earliest retained offset 18 | Offsets 18, 19 and 20 |

Why does analytics see two records after one payment event? The application published two copies of `e2` in this scenario. Counting rows as payments would inflate the total. Use the event identity rules from Chapter 002 and reconcile the result against the source ledger.

A new consumer group with no committed offset can use `auto.offset.reset=earliest` to start at the earliest available position. This setting also applies when a stored offset is out of range. Setting it on a group with a valid commit at 21 leaves that commit in effect. For a complete rebuild, first verify that the required history is still present.

## 4. Simulate a crash and a replay · 15 minutes

Predict the number of email attempts, then trace each reader on paper. To run the same scenario, save this block as `delivery.py` and run `python3 delivery.py` or `py -3.13 delivery.py` on Windows with Python 3.13. Keep assertions enabled.

```python
from collections import deque

# One email job. The worker stops after sending but before acknowledging.
ready = deque(["order-confirmation:o42"])
attempts = [ready.popleft()]
ready.appendleft(attempts[0])  # broker requeues the unacknowledged job
attempts.append(ready.popleft())  # second worker succeeds and acknowledges
print("Email attempts:", attempts)

# One partition. Values are the event IDs from Chapter 002.
log = [(18, "e1"), (19, "e2"), (20, "e2")]
committed = {"dashboard": 21, "analytics": 19}


def read_from(start):
    if type(start) is not int:
        raise ValueError("expected an integer offset")
    if start < log[0][0] or start > log[-1][0] + 1:
        raise ValueError("position outside the retained range")
    return [event for offset, event in log if offset >= start]


dashboard = read_from(committed["dashboard"])
analytics = read_from(committed["analytics"])
rebuild = read_from(log[0][0])  # separate reader with no previous progress
print("Dashboard:", dashboard)
print("Analytics:", analytics)
print("Rebuild:", rebuild)

assert list(ready) == []
assert attempts == ["order-confirmation:o42", "order-confirmation:o42"]
assert dashboard == []
assert analytics == ["e2", "e2"]
assert rebuild == ["e1", "e2", "e2"]
assert len(set(rebuild)) == 2
assert committed == {"dashboard": 21, "analytics": 19}

log.pop(0)  # model earlier history expiring
try:
    read_from(18)
except ValueError as error:
    print("Replay blocked:", error)
else:
    raise AssertionError("expired history was treated as available")
```

Expected output

```text
Email attempts: ['order-confirmation:o42', 'order-confirmation:o42']
Dashboard: []
Analytics: ['e2', 'e2']
Rebuild: ['e1', 'e2', 'e2']
Replay blocked: position outside the retained range
```

Try a starting position of 19.5. The model rejects it because a fractional position would silently skip offset 19 in a numeric comparison. The model counts delivery attempts. It sends no email and starts no brokers. The final check deliberately rejects an incomplete replay. A real Kafka client can reset or raise an error depending on configuration. The list models a nonempty partition with consecutive offsets and simplifies expiry to a single removal. Kafka log cleanup operates on segments.

**Change one assumption.** On paper, move the worker acknowledgement before the email call. If the process crashes between those actions, the queue considers the job handled and the customer may never receive the message. Explain why changing acknowledgement timing alone cannot guarantee exactly one email.

## 5. Recover yesterday’s report · 5 minutes

1. Define yesterday in the report’s time zone and record its UTC start (inclusive) and end (exclusive). Save the original groups’ committed positions. A partition offset orders appends, so a late event for yesterday can follow one for today. Filter by the agreed business timestamp and confirm the source cutoff before publishing totals. Check retained history and the required starting state for every partition.
2. If history is incomplete, stop and locate an authoritative snapshot or archive. A shorter replay can produce plausible but incomplete totals. For a Java consumer with verified starting offsets, set `auto.offset.reset=none` and explicitly seek each assigned partition to its start. Seek only after assignment. On reassignment, resume each partition from its durable rebuild checkpoint or its verified initial start. Stop if an expected checkpoint is missing or a required position is out of range. This setting cannot detect an in-range hole left by compaction.
3. Use a separate rebuild group and isolated output table. Disable outbound notifications for the rebuild. Record an exclusive stopping offset per partition and process only offsets below it. For example, a poll starting at 18 might return 18, 19 and 20 when the exclusive stop is 20. Process only 18 and 19. For a resumable Java rebuild, set `enable.auto.commit=false` and save 20 for this partition only after both results are durable. A no-argument `commitSync()` can save 21 and skip record 20 on a later run. Make output writes safe to repeat after a crash. Preserve the input throughout the run. Fixed boundaries cannot prevent deletion or compaction.
4. Limit replay throughput and watch broker load and live consumer freshness. Pause if the live workload degrades.
5. Compare unique event IDs and sales totals with the source ledger. Keep the existing report if reconciliation fails. Once verified, switch the report and retire temporary resources under the team’s normal change process.

**One more failure boundary.** The dispatcher might enqueue a job and crash before committing its Kafka offset. On restart it can enqueue the same job again. Carry the same job ID across the handoff and verify durable enqueue before committing progress.

## 6. Knowledge check · 5 minutes

1. The email provider is offline. Under this contract, should checkout fail?
2. A dashboard and a report generator subscribe to one topic with the same conventional group ID. Will each see every record?
3. **Interview question** — Yesterday’s first required offset was 18. Today the earliest available offset is 19. How would you validate a proposed rebuild?

<details>
<summary>Answer key</summary>

1. Checkout can succeed when the order and publication intent are durably saved. Monitor the backlog and communicate the delay.
2. Group members share assignments. Give each independent application its own group ID when both require the entire stream.
3. Offset 18 is missing from the available log. Recover the missing input or a verified starting snapshot, then compare the rebuilt result with the source before replacing the report.

</details>

**Takeaway** — Ask what the caller must know now, who owns unfinished work and which readers need to revisit history. These questions determine where each communication pattern fits.

## Primary references

- [RFC 9110 · Sections 15.3.2 and 15.3.3 on HTTP response semantics](https://www.rfc-editor.org/rfc/rfc9110.html)
- [RabbitMQ · Work queues, acknowledgements and redelivery](https://www.rabbitmq.com/tutorials/tutorial-two-python)
- [Apache Kafka 4.1 · Topics, partitions and retention](https://kafka.apache.org/41/getting-started/introduction/)
- [Apache Kafka 4.1 · Consumer groups, positions and commits](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Apache Kafka 4.1 · Consumer offset reset policy](https://kafka.apache.org/41/configuration/consumer-configs/)
- [Apache Kafka 4.1 · Retention, compaction and log segments](https://kafka.apache.org/41/configuration/topic-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 004, Latency, throughput and backlog](004-latency-throughput-and-backlog.md)
