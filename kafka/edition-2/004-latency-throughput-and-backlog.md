# Chapter 004 — Latency, throughput and backlog

[Previous · 003](003-requests-queues-and-replayable-logs.md) · [Master contents](MASTER-TOC.md#part-01) · Part 01 · Kafka fundamentals and distributed systems

**60 minutes** · Beginner · Read Chapters 001–003 first. Use a pencil and calculator. Python is optional.

At 09:05 the store’s dashboard has **90,000 records waiting**. The dashboard application can process 900 records every second. A teammate estimates it will catch up in 100 seconds. Meanwhile, the store keeps taking orders.

What number is missing from the estimate? By the end of this lesson you will be able to calculate a recovery time, explain why two lag measurements can disagree and tell the business when to expect fresh data.

## 1. Three questions about the same dashboard · 10 minutes

Think of a checkout line. Count the people waiting, count how many finish each minute, then time one shopper from joining the line to leaving. Each measurement answers a different question.

| Question | Measure | Store example |
|---|---|---|
| How long did one event take? | **Latency** is elapsed time between two chosen points. | An order was accepted at 09:00:00 and appeared at 09:00:08. Its end-to-end latency was 8 seconds. |
| How much work finished in a given time? | **Throughput** is completed work divided by elapsed time. | 54,000 records updated the dashboard in 60 seconds, or 900 records per second. |
| How much work remains? | **Backlog** is work that has arrived and still needs to finish. | 90,000 records have yet to update the dashboard. |

For this exercise, count a record as complete when the dashboard update succeeds. A consumer can fetch a record from Kafka before that update finishes. Use synchronized clocks when measuring across computers.

**Capacity** is the rate the application can sustain when enough work is available. If capacity is 900 records per second and only 600 arrive each second, an empty system can finish only 600 per second on average. The other 300 represent spare capacity.

**Predict:** Can throughput stay at 900 records per second while customers wait longer? Yes. When arrivals exceed 900 per second, the line grows even as the application works at full capacity.

## 2. Reconstruct the traffic spike · 15 minutes

Assume the dashboard starts with no backlog. Every incoming record needs one update, no work is lost or retried, and rates stay constant within each interval. All pending work can use the available capacity.

From 09:00 to 09:05, the store sends 1,200 records per second. The dashboard completes 900 per second.

1. Each second, 1,200 − 900 = **300 records** join the backlog.
2. Five minutes contain 5 × 60 = **300 seconds**.
3. The backlog grows by 300 × 300 = **90,000 records**.

At 09:05 the arrival rate drops to 600 records per second. The application can still complete 900 per second. Each second, 600 completions cover the new demand and the backlog shrinks by 300.

| Time | Records waiting | Calculation |
|---|---:|---|
| 09:00:00 | 0 | Starting point |
| 09:05:00 | 90,000 | 300 extra records per second for 300 seconds |
| 09:07:30 | 45,000 | 90,000 − 300 × 150 |
| 09:10:00 | 0 | 90,000 − 300 × 300 |

### Why 100 seconds sounds plausible

Dividing 90,000 by 900 gives the time needed to finish the original work if no new work arrives. With oldest-first processing, those original records could also finish in 100 seconds while **60,000 newer records** accumulate behind them. The question was when the whole dashboard would catch up.

**Catch-up time in seconds = pending records ÷ (capacity per second − arrivals per second).**

Here, 90,000 ÷ (900 − 600) = **300 seconds**, or five minutes. This estimate applies when the backlog is positive and capacity exceeds arrivals.

| Incoming records/s | Capacity in records/s | Effect on a backlog of 90,000 |
|---:|---:|---|
| 0 | 900 | Clears in 100 seconds |
| 600 | 900 | Clears in 300 seconds |
| 900 | 900 | Stays at 90,000 |
| 1,000 | 900 | Grows by 100 every second |

An empty backlog means no accumulated waiting work in this model. Processing and network delays can still exist.

## 3. What does Kafka lag measure? · 10 minutes

In Chapter 003, a consumer group saved its next reading position. Kafka calls that position the **committed offset**. A group report can compare it with the partition’s end position. Here is a simplified example with consecutive offsets, fully replicated writes and no open transactions. The end is an exclusive position. For example, end 140 means the last record is at 139. A broker replica can contain additional writes that readers cannot see yet.

| Partition | Committed position | Log end | Group lag |
|---|---:|---:|---:|
| 0 | 100 | 140 | 40 |
| 1 | 70 | 80 | 10 |

The group is 40 + 10 = **50 offset positions** behind across the two partitions. Those numbers have no time unit. If the same 50 positions were split 49 and 1, the total would look identical. Keep the partition breakdown to identify uneven progress. Offsets can have gaps, and applications may commit before or after completing work. Check the application’s commit policy before translating this figure into a count of unfinished updates.

### Optional operator detail

- The group command’s `CURRENT-OFFSET` column reports committed progress. Compare it with `LOG-END-OFFSET` for each partition.
- The Kafka consumer metric `records-lag-max` reports the largest partition lag observed for that client during its measurement window, based on its current consumption position. It can differ from committed group lag in both scope and timing.
- `records-consumed-rate` measures records consumed per second. Collect an application counter for successful dashboard updates as well.

Suppose `poll()` has returned all available records to the application, but the database that stores the dashboard view is slow. The client’s current position can reach the end while updates still wait in memory. Measure how long known events take to appear on screen. During quiet periods, an old last-event timestamp alone can simply mean there were no new orders.

## 4. Paper lab · Can we recover by 09:08? · 15 minutes

At 09:05 the business asks for the backlog to be cleared within **three minutes**. The backlog is 90,000 and arrivals continue at 600 per second.

1. Convert three minutes to seconds.
2. Calculate the required average net reduction in pending work per second.
3. Add the incoming work to find the minimum sustained capacity.
4. If capacity stays at 900 per second, how much work remains at 09:08?

<details>
<summary>Check the calculation</summary>

Three minutes is 180 seconds. Clearing 90,000 records in that time requires 500 records per second of spare capacity. The minimum total is 600 + 500 = **1,100 records per second**. This leaves no margin for slow requests or another spike.

At the existing capacity, 90,000 − (900 − 600) × 180 = **36,000 records** remain. The team should communicate the 09:10 estimate unless measurements support a faster recovery.

</details>

### Optional Python exercise

Save as `backlog.py` and run `python3 backlog.py` or `py -3.13 backlog.py` in Windows PowerShell with Python 3.13 installed. Leave assertions enabled. No packages or cluster are required.

The first result is work remaining after the requested interval. The second is time to clear from the **start** of that interval under constant rates. It is zero if the interval starts empty and `None` if an existing backlog cannot clear at those rates. `Fraction` keeps partial seconds exact.

```python
from fractions import Fraction


def project(pending, incoming, capacity, seconds):
    """Use nonnegative whole numbers and constant rates per second."""
    for value in (pending, incoming, capacity, seconds):
        if type(value) is not int or value < 0:
            raise ValueError("use nonnegative integers")
    remaining = max(0, pending + (incoming - capacity) * seconds)
    if pending == 0:
        clear_time = Fraction(0)
    elif capacity <= incoming:
        clear_time = None
    else:
        clear_time = Fraction(pending, capacity - incoming)
    return remaining, clear_time


peak, _ = project(0, 1200, 900, 300)
halfway, eta = project(peak, 600, 900, 150)
print("Pending after spike:", peak)
print("Pending after 150 seconds of recovery:", halfway)
print("Seconds to clear from start of recovery:", eta)

assert peak == 90000
assert halfway == 45000
assert eta == 300
assert project(peak, 600, 900, 300) == (0, 300)
assert project(peak, 900, 900, 60) == (90000, None)
assert project(peak, 1000, 900, 60) == (96000, None)
assert project(peak, 0, 900, 200) == (0, 100)
assert project(0, 0, 0, 60) == (0, 0)
assert project(1, 1, 3, 1) == (0, Fraction(1, 2))
try:
    project(-1, 600, 900, 60)
except ValueError:
    pass
else:
    raise AssertionError("negative backlog accepted")
print("10 checks passed")
```

Expected output

```text
Pending after spike: 90000
Pending after 150 seconds of recovery: 45000
Seconds to clear from start of recovery: 300
10 checks passed
```

Try `print(project(90000, 600, 1100, 180))` to check the proposed three-minute recovery. Expect `(0, Fraction(180, 1))`.

## 5. Diagnose a delayed dashboard · 5 minutes

1. **Confirm impact.** Compare the same order’s source and display times. Check a second order to avoid drawing conclusions from one slow request.
2. **Locate the delay.** Compare arrival rate, partition lag, successful updates, retries and database response time over the same window.
3. **Check uneven work.** One busy partition can keep falling behind while others sit idle. If that happens, estimate each partition’s recovery separately using its own sustainable rate. The slowest partition determines full recovery under fixed independent rates.
4. **Avoid making the bottleneck worse.** More consumers can add database load. Check available partitions and downstream capacity before scaling. Moving offsets forward can skip required work.
5. **Verify recovery.** Confirm backlog is falling, recent orders are visible and totals reconcile. Revise the estimate if measured rates change.

A useful update at 09:05 would be “The dashboard has 90,000 updates pending. We are clearing 300 more records per second than we receive. At that rate we expect to catch up by 09:10. We will recheck at 09:07:30.”

## 6. Knowledge check · 5 minutes

1. Can 50,000 positions of lag tell you how many seconds a customer waited?
2. What happens if the producer and consumer each sustain 800 records per second while 5,000 records are waiting?
3. **Interview question** — Why could the dashboard remain stale when client lag is near zero?

<details>
<summary>Answer key</summary>

1. No. Measure the event’s start and finish times. Estimating backlog recovery requires throughput and incoming demand.
2. The backlog stays at 5,000 under the constant-rate assumptions. More capacity or lower incoming demand is needed to catch up.
3. An application can poll records faster than it writes results. Check downstream processing, failures and the timestamp of a known recent event.

</details>

**Takeaway** — Time one event to measure latency. Count completions per interval to measure throughput. Use spare processing capacity to estimate when the backlog will clear.

## References

- [Apache Kafka 4.1 · Consumer metrics and lag definitions](https://kafka.apache.org/41/operations/monitoring/)
- [Apache Kafka 4.1 · Consumer position, commits and offset gaps](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Apache Kafka 4.1 · Consumer group report columns](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Google SRE · Monitoring latency, traffic, errors and saturation](https://sre.google/sre-book/monitoring-distributed-systems/)

The traffic numbers are synthetic. The arithmetic uses the constant-rate assumptions in Section 2.

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 005, Partial failures, time and event ordering](005-partial-failures-time-and-event-ordering.md)
