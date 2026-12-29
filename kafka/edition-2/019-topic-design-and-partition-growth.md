# Chapter 019 — Topic design and partition growth

[Previous · 018](018-rebuild-the-lab-from-a-clean-environment.md) · [Master contents](MASTER-TOC.md#part-04) · Part 04 · Topics, replication and storage

**60 minutes** · Paper exercise with an optional [Python 3.11+ calculator](partition-sizing.py) · No running cluster required

The order service expects 8,400 events per second at peak. Its topic has three partitions. An engineer proposes doubling the partition count before the next sale. **Would you approve the change?** You will calculate a starting size, trace a single order across the change and write a decision the on-call team can use.

## 1. Decide what belongs together · 10 minutes

A topic gives related events a shared name and operating rules. A partition is an ordered log within that topic. A consumer group divides those logs among its members. In a conventional consumer group, only one member at a time owns a given partition. Six workers reading three partitions of a single topic leave at least three workers without an assignment.

Start with the business requirement. The fulfillment service must process Created, Paid and Shipped in sequence for each order. It can handle different orders independently.

| Design question | Proposed contract for this exercise |
|---|---|
| Which events belong together? | Keep the three lifecycle events in `orders.lifecycle.v1`. Give marketing clicks their own topic because their readers and retention needs differ. |
| Which records need a shared order? | Use the UTF-8 order ID as the key. Require publishers to send the correct business sequence and include an event ID and order sequence number. |
| Who reads the stream? | Fulfillment and analytics use separate groups. Each group needs capacity for the full stream. |
| How much history is needed? | Fulfillment needs 72 hours of replay. Confirm storage and retention can cover that window at the measured byte rate. |
| Who owns changes? | The order team owns key format and event meaning. The platform team coordinates partition changes with both readers. |

A sequence number lets a reader detect a gap. The application still needs a rule for what to do with a gap. For example, hold Shipped if Paid is missing and reconcile against the order system before dispatch.

## 2. Estimate the partition count · 15 minutes

Use these **illustrative budgets**. In a real review, measure sustained rates at the required latency with representative event sizes, compression, replication, acknowledgements and downstream writes. The budgets below already include a safety margin.

| Input | Events per second |
|---|---:|
| Peak total entering the topic | 8,400 |
| Sustainable writes per partition | 2,000 |
| Sustainable processing per fulfillment worker reading one partition | 1,500 |

Assume balanced traffic, one processing worker per consumer, six available consumers and enough broker and downstream capacity. Fulfillment is the slower group. Round each division **up** because a fraction of a partition still requires one whole partition.

- Writes need ⌈8,400 ÷ 2,000⌉ = **5 partitions**.
- Fulfillment needs ⌈8,400 ÷ 1,500⌉ = **6 workers** and at least **6 partitions** to keep them active.
- The same partitions serve both paths. Take the larger requirement, **6**. Adding 5 and 6 would count the same logs twice.

At six partitions the average load is 1,400 events per second per partition. With only five workers the group could process at most 7,500 events per second under this model. This is an upper bound. At exactly 1,400 per partition, one worker must handle two partitions. The other four can each finish only their assigned 1,400, so the five together finish at most 7,100 per second. The aggregate capacity bound implies at least 900 additional pending events per second, or 54,000 per minute. With the fixed 2/1/1/1/1 assignment above, the overloaded worker alone accumulates 1,300 per second, or 78,000 per minute.

**Challenge the average.** In a synthetic retry storm, one order ID accounts for 2,100 events per second. That key alone exceeds both budgets. Even an otherwise empty partition would leave its worker at least 600 events per second behind if all events arrive. Investigate the retries and measure the busiest partition. Randomly appending a suffix to the key could spread writes but would break the per-order routing contract.

More partitions also mean more logs, replicas and metadata. Check disk, network, broker distribution and recovery time. The single broker in Chapter 017 cannot establish a production throughput budget.

## 3. Trace the change from three to six · 10 minutes

Reuse the numbers from [Chapter 009](009-keys-and-partition-selection.md). Assume Java producer default keyed routing, unchanged UTF-8 bytes, keys honored and no explicit partition. Divide the nonnegative hash by the partition count and use the remainder. Try the first row before reading the rest.

| Key | Nonnegative hash | Old partition (3) | New partition (6) |
|---|---:|---:|---:|
| o42 | 482,837,896 | 1 | 4 |
| o43 | 2,039,326,823 | 2 | 5 |
| o44 | 1,636,714,536 | 0 | 0 |
| o45 | 560,425,057 | 1 | 1 |

These four examples illustrate two possible outcomes. They cannot estimate the fraction of production traffic that will move.

In [Chapter 017](017-create-a-topic-and-exchange-keyed-events.md), Created and Paid for o42 landed in partition 1 at offsets 0 and 1. Imagine adding three partitions to that topic. Kafka leaves those records in place. After the producer learns the new count, Shipped goes to partition 4. Assume it is the first record there.

| What the reader sees | Partition | Offset | Business sequence |
|---|---:|---:|---:|
| Created | 1 | 0 | 1 |
| Shipped | 4 | 0 | 3 |
| Paid | 1 | 1 | 2 |

**Is this possible?** Yes. A worker reading partition 4 can run ahead while another worker still has Paid waiting in partition 1. Both logs preserve their own order. Offset 0 in partition 4 tells you nothing about progress in partition 1. Producers can also learn the new count at different times.

## 4. Test the proposal offline · 10 minutes

Run from the Edition 2 directory. On Windows substitute `py -3.13` for `python3` if using the Python 3.13 launcher. You can also work through the table by hand.

```bash
python3 partition-sizing.py
python3 partition-sizing.py --hot 1200 --workers 5
python3 partition-sizing.py --hot 1200 --workers 6
```

The first run should print the following.

```text
Write minimum 5 | Read minimum 6 | Candidate 6
Current 3 -> Candidate 6
o42: 1 -> 4
o43: 2 -> 5
o44: 0 -> 0
o45: 1 -> 1
HOLD: one key exceeds at least one partition budget
Review distribution, ordering and offsets before any change.
```

| Trial | What changed? | Decision |
|---|---|---|
| 1 | One key contributes 2,100 events/s | Hold for the hot key. |
| 2 | Busiest key falls to 1,200 events/s, five workers available | Hold for insufficient workers. |
| 3 | Six workers available at the lower key rate | Test actual partition loads. Several busy keys can still land together. |

Use `--peak`, `--write`, `--read` and `--hot` for whole events per second. Use `--current` and `--workers` for counts. The calculator keeps at least the current partition count. It uses four fixed routing examples and never contacts Kafka. A successful exit means the calculation ran. A HOLD is printed as a finding. Absence of a HOLD cannot authorize a change.

## 5. Prepare a change decision · 10 minutes

Kafka supports increasing a topic’s partition count. You cannot undo that operation by shrinking the topic. Moving replicas between brokers changes physical placement while preserving the partition numbers. It cannot repair a key split across logs.

For this case, **hold the proposed expansion**. Resolve the retry storm first. If six partitions are still justified, rehearse the following approach in an isolated environment.

1. **Capture the baseline.** Record topic configuration, per-partition rates, end offsets, committed offsets for every affected group, processing latency and downstream errors. Check whether consumers use automatic assignment or a fixed partition list.
2. **Choose a boundary.** For strict sequencing, pause every writer, finish pending sends and retries, then record the final end offsets. Drain affected groups through that boundary. Confirm downstream effects and saved state before proceeding. A committed offset alone cannot prove a shipment completed.
3. **Check replay requirements.** Draining protects the live transition only. A future replay could still read Shipped first. If readers cannot handle this, keep the original topic and evaluate a versioned replacement with ordered backfill, event-ID deduplication, state validation and a controlled cutover.
4. **Rehearse expansion.** On a disposable copy, use the topic’s owning management system. Verify six partitions, healthy replicas, refreshed producer metadata and assignments for all six partitions. Update fixed assignments explicitly. Check each group’s starting positions before resuming writers. A stable assignment alone does not prove that a reader has initialized its position. Record the intended first offset for every new partition and compare it with the reader’s position.
5. **Test recovery.** A new partition has no prior group commit. With `auto.offset.reset=latest`, records written before the group initializes its position can be skipped. Verify positions and consume identified test events from the new partitions. Reconcile event IDs, sequence gaps, lag and downstream outcomes. On a mismatch, pause writes and preserve evidence for reconciliation.

If state is stored locally by partition, plan how to move or rebuild it before routing changes. A consumer assigned partition 4 may have no local history for o42.

## 6. Check your understanding · 5 minutes

1. At 9,001 events per second with unchanged budgets, how many partitions and workers does the balanced model require?
2. A group has zero lag after expansion. Does that prove every event was processed?
3. Which evidence would change the hold decision?

**Answers**

1. Five partitions for writes and seven for reads. The candidate is seven partitions with at least seven workers. Six workers can process only 9,000 events per second.
2. No. A group starting at the end can skip earlier records and immediately show zero lag. Reconcile expected event IDs with completed work.
3. Show sustainable peak rates for the busiest partitions, enough workers, a tested ordering and replay strategy, verified starting positions and a rehearsed recovery procedure.

## Primary references

- [Apache Kafka 4.1 · Topic operations and partition expansion](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Apache Kafka 4.1 · Producer partitioner settings](https://kafka.apache.org/41/configuration/producer-configs/)
- [Apache Kafka 4.1 · Consumer offset reset and new partitions](https://kafka.apache.org/41/configuration/consumer-configs/)
- [Apache Kafka 4.1 · Topics, partitions and event order](https://kafka.apache.org/41/getting-started/introduction/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 020, Replica placement and in-sync replicas](020-replica-placement-and-in-sync-replicas.md)
