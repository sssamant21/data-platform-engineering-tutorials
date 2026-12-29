# Chapter 088 — Event time, windows and joins

[Previous · 087](087-streams-topologies-and-repartitioning.md) · [Master contents](MASTER-TOC.md#part-15) · Part 15 · Schemas and Kafka Streams

**60 minutes** · [Python 3.11+ timing exercise](window-join-trace.py) · No Kafka cluster required

## 1. Which five minutes own the order? · 5 minutes

Checkout accepts a $7 order at 10:04 UTC. A network delay means the reporting application processes it after an order stamped 10:05. The dashboard already shows $30 for the five minutes starting at 10:00. Should that total rise to $37?

First choose the clock that defines the report. Then decide how long the application will accept corrections. Finally, consider a different question. If a payment arrives near an order, what makes the two records eligible to join?

You will calculate a windowed total and a set of possible payment matches. These are separate exercises with different keys and time rules.

## 2. Read the clocks and boundaries · 10 minutes

| Clock | Meaning | Example |
| --- | --- | --- |
| Event time | When the business event occurred | Checkout accepted the order at 10:04 |
| Ingestion time | When the event entered Kafka | The broker received it at 10:05:08 |
| Processing time | When the application handled it | The processor ran at 10:05:12 |

Kafka Streams uses the record timestamp selected by its timestamp extractor. A field named `accepted_at` inside a JSON value has no automatic effect on window placement. Check whether the producer supplies the intended event time, the broker uses append time or the application extracts a timestamp from the payload. Agree on units and reject implausible values before they distort a report.

For this exercise, all records reach one aggregation processor. Its **observed stream time** is the largest event timestamp it has processed so far. An older record cannot move that time backward. A newer record for another key reaching this processor can advance it. Other tasks can be at different points.

### Choose a window

- **Tumbling windows** divide time into adjacent intervals of fixed length. Use these for a five-minute sales report where each order belongs to one interval.
- **Hopping windows** have a size and an advance interval. A five-minute window advancing every minute can include one order in several overlapping totals.
- **Session windows** group activity for a key using an inactivity gap. A later-arriving event can bridge two sessions.

Use five-minute tumbling windows aligned to the Unix epoch. The interval **[10:00, 10:05)** includes 10:00 and excludes 10:05. An order at exactly 10:05 belongs to the next window.

## 3. Predict the late order total · 15 minutes

The lab uses one reporting key, USD, and integer cents. All six records represent distinct orders. Their timestamps are whole seconds after 10:00 UTC. The application processes the rows in the order shown.

A **grace period** permits out-of-order updates until a window closes. For the Kafka Streams 4.1.2 fixed-window aggregation used here, accept the record when the processor's observed stream time is **strictly less than the window end plus grace**. The first window ends at second 300. With 120 seconds of grace, its cutoff is second 420.

| Step | Event time | Cents | Observed time | Decision | First window total |
| --- | --- | ---: | --- | --- | ---: |
| 1 | 10:01:00 | 1,000 | 10:01:00 | Add to first | 1,000 |
| 2 | 10:04:59 | 2,000 | 10:04:59 | Add to first | 3,000 |
| 3 | 10:05:00 | 500 | 10:05:00 | Add to second | 3,000 |
| 4 | 10:04:00 | 700 | 10:05:00 | First still open | 3,700 |
| 5 | 10:07:00 | 900 | 10:07:00 | Add to second. First closes | 3,700 |
| 6 | 10:04:10 | 300 | 10:07:00 | First already closed | 3,700 |

The first window reaches **$37.00** and the second reaches **$14.00** at the end of the trace. The last $3 order belongs to the first interval by timestamp, but arrives too late to update its aggregate. The second interval remains open.

Notice that the sixth record is 170 seconds behind the greatest timestamp. Comparing that difference directly with the grace period would give the wrong general rule. Always calculate the cutoff from the end of the record's window.

### Read the Kafka Streams settings

These Java fragments define two independent time policies. They assume imports for `Duration`, `TimeWindows` and `JoinWindows`.

```java
TimeWindows salesWindows = TimeWindows.ofSizeAndGrace(
    Duration.ofMinutes(5), Duration.ofMinutes(2));

JoinWindows paymentWindows = JoinWindows.ofTimeDifferenceAndGrace(
    Duration.ofMinutes(2), Duration.ofSeconds(30));
```

The aggregation can publish changing totals before closure. Grace alone does not request a single final output. A quiet input can also leave observed time unchanged while the wall clock advances. If the business needs a final result by a wall-clock deadline, test idle periods and specify how delayed corrections will be handled.

## 4. Match orders to payments · 15 minutes

The join uses order ID as the key on both streams. The worksheet requires a nonblank string ID before comparing keys. Enforce that business rule before the Java join if the input is untrusted. Two matching whitespace strings could otherwise produce an unwanted match. Revisit [Chapter 087](087-streams-topologies-and-repartitioning.md) if either input is keyed differently. For this stream-stream inner join, use matching partition counts and compatible key serialization and partitioning so records for the same order reach the same task.

Order `o7` has event time 10:05:00. The join accepts a timestamp difference of at most two minutes in either direction. Assume both sides are available in the join state when evaluated.

| Payment | Order key | Event time | Difference | Eligible? |
| --- | --- | --- | ---: | --- |
| p1 | o7 | 10:03:00 | −120 seconds | Yes |
| p2 | o7 | 10:07:00 | +120 seconds | Yes |
| p3 | o7 | 10:07:01 | +121 seconds | No |
| p4 | o8 | 10:05:00 | 0 seconds | No, different key |

The match interval includes **both endpoints**. The 30-second join grace allows for out-of-order processing under the join's window rules. It does not extend the timestamp difference to 150 seconds. Payment p3 remains outside the match interval.

A stream-stream inner join can produce one output for each matching pair. Both p1 and p2 qualify here. Determine whether they represent separate payments, retries or corrections before counting revenue. Summing the full order amount once per pair can double the reported sale.

**Business question** — Should a payment before the order be eligible? The symmetric example permits it. If the contract requires payments to occur at or after acceptance, set the earlier allowance to zero, when orders are the left input. Use the returned object, for example `JoinWindows afterOrder = paymentWindows.before(Duration.ZERO);`. Pass `afterOrder` to the join. Discarding the return value leaves the symmetric policy unchanged. Retest both boundaries and review source clock accuracy.

**Check units and limits.** Convert the worksheet's seconds to milliseconds for Kafka record timestamps. The Java exercise uses `Math.addExact` for long totals. The worksheet rejects amounts above the signed 64-bit maximum and raises on an accepted addition that exceeds it. A late record with a valid amount cannot overflow a closed window. Different windows have independent totals.

## 5. Run the trace and explain the result · 15 minutes

Download [window-join-trace.py](window-join-trace.py). Run it from its directory. On Windows with the Python 3.11 launcher use `py -3.11` instead of `python3`.

```bash
python3 window-join-trace.py
```

Expected output

```text
event=60 observed=60 start=0 ADD
event=299 observed=299 start=0 ADD
event=300 observed=300 start=300 ADD
event=240 observed=300 start=0 ADD
event=420 observed=420 start=300 ADD
event=250 observed=420 start=0 LATE
cents by window start: {0: 3700, 300: 1400}
eligible payments: ['p1', 'p2']
```

The totals use window start times in seconds as keys. The script models the acceptance rule for one fixed-window processor. Its join function checks key equality and timestamp distance only. It does not model the join's state retention, arrival scheduling, grace enforcement or actual output delivery.

### Change one setting

```bash
python3 window-join-trace.py --grace 0
python3 window-join-trace.py --grace 121
```

| Aggregation grace | First window | Second window | Explanation |
| --- | ---: | ---: | --- |
| 0 seconds | $30 | $14 | The first window closes as the 10:05 event is processed |
| 120 seconds | $37 | $14 | The $7 order arrives before closure |
| 121 seconds | $40 | $14 | At second 420 the first window remains open until 421 |

Call `eligible("o7", 300, key, ts, before=0)` in the list comprehension to model the one-sided policy. Only p2 qualifies. Restore the symmetric default for the grace tests.

The eligible payment IDs remain p1 and p2 in every run. The command-line flag changes only the sales aggregation.

**Reconciliation exercise** — The source orders total $54. With two minutes of grace, the two reported totals sum to $51. Identify the omitted $3 event and record its timestamp, observed stream time and cutoff. Decide whether the business needs a separate correction, a historical rebuild or a different grace policy. Increasing grace for future processing cannot by itself recover a record that has already been dropped.

**Submit** the two totals, eligible payment IDs and a recommendation for the reporting owner. Include the cost of keeping windows open longer, the risk of multiple join matches and a plan for reconciling late orders against the authoritative ledger.

**Lab observation.** The running topology accepted five of the six sales updates. Its final window values were 3,700 and 1,400 cents. The symmetric join returned p1 and p2. Using the window returned by before(Duration.ZERO) retained only p2. Both inputs in this timing test had one partition.

### Primary references

- [Kafka Streams time concepts](https://kafka.apache.org/41/streams/core-concepts/) and [Streams DSL joins and partitioning](https://kafka.apache.org/41/streams/developer-guide/dsl-api/)
- Kafka 4.1.2 source for [TimeWindows](https://github.com/apache/kafka/blob/4.1.2/streams/src/main/java/org/apache/kafka/streams/kstream/TimeWindows.java), [the fixed-window aggregation cutoff](https://github.com/apache/kafka/blob/4.1.2/streams/src/main/java/org/apache/kafka/streams/kstream/internals/KStreamWindowAggregate.java) and [JoinWindows](https://github.com/apache/kafka/blob/4.1.2/streams/src/main/java/org/apache/kafka/streams/kstream/JoinWindows.java)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 089, State stores, changelogs and transactions](089-state-stores-changelogs-and-transactions.md)
