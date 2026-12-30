# Chapter 057 — Client lag and event freshness

[Previous · 056](056-broker-and-controller-dashboards.md) · [Master contents](MASTER-TOC.md#part-10) · Part 10 · Observability and service reliability

**60 minutes** · [Synthetic order ledger](freshness-events.csv) · [Python 3.11+ reviewer](freshness-review.py) · No cluster required

## 1. Choose the first partition to investigate · 5 minutes

A customer reports a missing order. The [broker and controller dashboard](056-broker-and-controller-dashboards.md) shows healthy replication. The orders consumer group reports zero lag on partition 0 and two offsets of lag on partition 1. The search index received a new document one second ago.

**Which partition deserves attention first?** Before deciding, identify the point at which the application considers an order complete.

For this lab an event is complete when the corresponding order update is confirmed visible in the destination index. The exercise allows at most 60 seconds from event creation to visibility. Each event concerns a different order. The pipeline can process them concurrently.

## 2. Separate progress from freshness · 15 minutes

Kafka tracks offsets within each partition. A consumer can return records to the application faster than its workers finish indexing them.

| Observation | Meaning | Example on partition 0 |
|---|---|---|
| End offset | Next offset after the visible log in this exercise | 104 |
| Consumer position | Next offset the consumer expects to return | 104 |
| Committed offset | Restart position stored for this group | 104 |
| First unfinished offset | Earliest event in the reviewed window without confirmed destination completion | 101 |

For this example the topic has consecutive offsets, no transactions, no compaction gaps and no resets. Each offset represents one business event. Use the same partition, observation time and visibility boundary when comparing offsets.

- **Committed lag** = end offset − committed offset. This describes the gap from the stored restart position.
- **Client position gap** = end offset − consumer position. Records already returned by `poll()` can still be waiting in application memory.
- **Completion latency** = destination visibility time − event creation time for one finished event.
- **Oldest unfinished age** = observation time − earliest creation time among unfinished events. When nothing is pending, the worksheet reports `None`.

In production, offset gaps can include skipped offsets and control records. A consumer using `read_committed` can have a different visible end because of open transactions. An absent commit is unknown. Avoid treating it as offset zero.

Kafka’s Java client metric `records-lag-max` tracks a maximum over a measurement window using the consumer’s current position. It can differ from the committed lag reported by the group tool. Neither measurement observes an external database commit.

### Why the newest document can mislead you

```mermaid
flowchart TD
    A["Poll offsets 100–103"] --> B["100 visible"]
    A --> C["101 awaiting retry"]
    A --> D["102 and 103 visible"]
    A --> E["Application commits 104 early"]
    E --> F["Restart resumes at 104"]
    C --> G["Order still missing"]
    F --> G
```

If offset 101 exists only in a volatile retry queue, a crash can discard its remaining work. A separately persisted retry record could still recover it. Verify which guarantee the application actually provides. In this exercise no independent durable handoff has been confirmed.

## 3. Reconcile the event ledger · 20 minutes

### A. Read an aligned snapshot

At second 120, the monitoring team captures the following observations. The consumer position comes from client instrumentation. The group commit and log end come from a separate group inspection.

| Partition | First offset reviewed | Committed | Client position | End |
|---|---:|---:|---:|---:|
| 0 | 100 | 104 | 104 | 104 |
| 1 | 200 | 202 | 203 | 204 |

Open [freshness-events.csv](freshness-events.csv). All times use the same synthetic clock. A blank completion means no confirmed destination result by second 120. The source ledger includes events that have not yet been polled.

| Event | Partition / offset | Created (s) | Visible (s) |
|---|---|---:|---:|
| E01 | 0 / 100 | 10 | 14 |
| E02 | 0 / 101 | 20 | — |
| E03 | 0 / 102 | 100 | 104 |
| E04 | 0 / 103 | 115 | 119 |
| E05 | 1 / 200 | 40 | 43 |
| E06 | 1 / 201 | 85 | 89 |
| E07 | 1 / 202 | 110 | — |
| E08 | 1 / 203 | 118 | — |

Calculate both offset gaps, the oldest unfinished age and the number of unfinished events below the committed offset for each partition. Decide which event a normal group restart could skip.

### B. Run the reviewer

Save [freshness-review.py](freshness-review.py) beside the CSV. The script contains the fixed snapshot in `WINDOWS`. Run it from that directory.

```bash
python3 freshness-review.py
```

Expected output follows.

```text
partition group_gap client_gap first_unfinished pending oldest_s below_commit
0 0 0 101 1 100 1
1 2 1 202 2 10 0
```

**Partition 0 takes priority.** E02 is 120 − 20 = 100 seconds old, 40 seconds beyond the target. It sits below the committed restart position. E04 reached the destination at second 119, which makes the newest completion look fresh while E02 remains unresolved.

**Partition 1 has two different kinds of work.** E07 was returned to the application but lacks completion evidence. E08 has not yet been returned. The oldest is 10 seconds old. Neither lies below the group commit.

The gap between 104 and 101 spans three offsets, but only one event in that interval remains unfinished. Count pending events directly when workers finish out of order. The worksheet returns the reviewed end as the first unfinished boundary when every event is complete.

### C. Challenge the conclusion

1. Use unsigned ASCII digits for numeric fields and leave missing completion times empty. In a disposable copy of the CSV, set E02’s completion to 118. Partition 0 now has zero pending events. Its first unfinished boundary becomes 104. E02 still took 98 seconds, so the historical 60-second target was missed.
2. Restore the original data, then remove E02’s row entirely. The reviewer should reject the incomplete ledger. An omitted event must not make the incident appear resolved.
3. Restore the supplied CSV. List the evidence needed to distinguish a stalled retry, an unobserved successful write and a genuinely lost event.

For a real system, collect a trustworthy source inventory, durable retry state and destination results for the same event IDs. The worksheet assumes dense offsets and a complete source ledger. It cannot discover records that never reached Kafka.

## 4. Build a monitoring view · 10 minutes

In a secured Kafka 4.1 lab, use an approved read-only client configuration to inspect the group. Run from the Kafka distribution directory with the intended endpoint, configuration path and group name supplied through environment variables.

```bash
bin/kafka-consumer-groups.sh \
  --bootstrap-server "${LAB_BOOTSTRAP:?set lab endpoint}" \
  --command-config "${REVIEWER_CONFIG:?set reviewer file}" \
  --describe --group "${LAB_GROUP:?set lab group}"
```

**Lab observation.** The inspection ran after the test consumer closed. The CLI reported no active members and still returned the stored offsets. Partition 0 had committed 104 at an end of 104, even though the ledger showed no completion for E02 at 101. The consumer position came from the running client before it closed. Do not infer it from a later group report.

The group tool requests the latest offsets separately from the group commits. Its end offset need not match a transactional reader’s last stable offset. Record the topic, partition, CURRENT-OFFSET, LOG-END-OFFSET and LAG alongside the UTC capture time. Compare each partition with the application’s current position, retry age and destination evidence. If collection times differ substantially, repeat the snapshot before diagnosing an impossible offset ordering.

### Add application measurements

These example gauges are supplied by an application or a reconciler. Standard broker JMX metrics alone cannot provide them. Use low-cardinality labels such as cluster, pipeline and partition. Keep individual order IDs in restricted diagnostic evidence.

| Example gauge | Contract |
|---|---|
| `lab_pending_events` | Explicit count of unresolved events per partition, including zero when verified empty |
| `lab_oldest_pending_created_seconds` | Unix creation timestamp in seconds of the oldest unresolved event, emitted only while pending |
| `lab_partition_last_reconcile_seconds` | Unix timestamp of the last successful comparison for this partition |

For one authoritative reconciler per partition, this PromQL example reports age only where pending work exists.

```promql
(time() - lab_oldest_pending_created_seconds{pipeline="orders"})
and on (cluster, pipeline, partition)
(lab_pending_events{pipeline="orders"} > 0)
```

To find a missing timestamp for a partition with known pending work, use the same labels in a set difference.

```promql
(lab_pending_events{pipeline="orders"} > 0)
unless on (cluster, pipeline, partition)
lab_oldest_pending_created_seconds{pipeline="orders"}
```

Compare the per-partition reconciliation timestamps with an independent inventory. Chapter 059 uses a separate pipeline-wide timestamp that advances only after a complete check of every expected partition. Using the newest partition timestamp could conceal a stalled partition.

A negative age indicates a future timestamp. Investigate clock alignment or units before scoring freshness. A missing series cannot prove the pending count is zero. Prometheus `time()` is the query evaluation time. Use epoch seconds in the real gauges. The CSV uses elapsed seconds for arithmetic practice. Verify that the reconciler is still running and that every positive pending count has a corresponding timestamp. A missing result can indicate either an empty queue or broken instrumentation. Use the [collection checks](055-jmx-prometheus-and-metric-collection.md) before declaring recovery.

Choose the source timestamp deliberately. A Kafka record can carry producer creation time or broker append time depending on topic configuration. A delayed source may publish an old business event just now. Preserve the business occurrence time when measuring customer experience. Investigate clock skew, future timestamps and intentional historical replays separately. A quiet stream may need a source heartbeat or an approved synthetic event to test liveness.

## 5. Recover and explain · 10 minutes

1. **Preserve evidence.** Identify the affected group, partition, event reference and commit history. Check worker queues and durable retry stores before restarting a process that might hold the only outstanding work.
2. **Identify the gap.** Ask the destination owner to confirm whether E02 was applied. If the outcome is ambiguous, reconcile the event ID and destination version before retrying.
3. **Recover narrowly.** Use the application’s approved idempotent repair path for a confirmed missing update. Respect ordering for later updates to the same entity. A broad offset reset could repeat successful work for E03 and E04.
4. **Correct the commit policy.** Track completion per partition. Without another durable recovery mechanism, advance the commit only through the completed prefix. Here 101 would have been the safe next offset before E02 finished. This observation is not an instruction to move the live group backward.
5. **Verify.** Confirm visibility, reconcile expected and duplicate IDs, check the next processing cycle and retain the missed confirmation deadline. Record actual visibility separately if the destination can establish it.

**Example handoff**

> Partition 0 reports zero committed lag, but E02 has no confirmed index result after 100 seconds. The group committed beyond that event. The consumer owner will check retry durability, and the search owner will verify the destination before any replay. Partition 1’s oldest pending event is 10 seconds old.

**Knowledge check**

1. Can a new completion prove that all older events were applied?
2. Why might a consumer with high committed lag have a current destination?
3. What remains unknown when the source stops publishing and Kafka lag falls to zero?

**Answers**

1. No. Concurrent processing can leave gaps behind newer successes.
2. Destination writes may complete before the next scheduled offset commit. Confirm completion and the potential for replay.
3. Whether the source is legitimately idle or failing to publish. Compare source demand, heartbeat and producer outcomes.

**Deliverable.** Submit the partition comparison, a scoped recovery plan and one measurement that detects unfinished work after an early commit. The worksheet changes no Kafka state.

## Primary references and validation

Linux checks covered 128 completion patterns and 64 malformed, duplicate or incomplete ledger cases. Both PromQL examples ran against synthetic data with Promtool. The live Kafka group command reported lag 0 and 2. The separate lab gauges replayed the ledger's pending times. An actual application still needs independent visibility and repair evidence.

- [Kafka 4.1.2 · Group offset inspection](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/consumer/group/ConsumerGroupCommand.java)
- [Kafka 4.1 · Consumer position, committed offsets and processing](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Kafka 4.1 · Consumer fetch lag metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Kafka 4.1 · Consumer group inspection](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Kafka 4.1 · Record timestamp configuration](https://kafka.apache.org/41/configuration/topic-configs/)
- [Prometheus · Query evaluation time](https://prometheus.io/docs/prometheus/latest/querying/functions/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 058, Logs, traces and OpenTelemetry](058-logs-traces-and-opentelemetry.md)
