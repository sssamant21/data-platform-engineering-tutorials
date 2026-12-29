# Chapter 118 — Operate under peak load

[Previous · 117](117-integrate-cdc-and-streaming-analytics.md) · [Master contents](MASTER-TOC.md#part-20) · Part 20 · Enterprise architecture and final project

**60 minutes** · Professional · [Peak simulator](orders_peak.py) · [Regression tests](test_orders_peak.py) · [Project brief](order-brief.json)

## 1. Decide what counts as healthy · 10 minutes

At the end of a sale, every order appears on the dashboard. The p95 delay is 250 ms. Support reports that some orders took more than half a minute to appear. Can both observations be true?

Use the [Chapter 115 agreement](115-business-requirements-and-architecture-decisions.md). During the 900-second peak, 400 orders per second replace the 100 per second baseline. Track all 360,000 accepted orders, including any still missing when the peak ends.

| Signal | Measurement | Target |
|---|---|---|
| Visibility delay | First visible dashboard effect minus source commit time for each event ID | p95 at most 2,000 ms |
| Freshness | Age of the oldest committed order still absent at each one-second observation | Maximum sampled age at most 30,000 ms |
| Completeness | Compare the source cohort with visible IDs through drain | No missing orders |

Sort delays from smallest to largest. Take the value at rank 342,000, counting from one. Up to 18,000 slower orders can lie above that rank. A single old order can breach freshness. When any order is missing, the checker withholds the final percentile and returns HOLD.

## 2. Establish a baseline · 10 minutes

Run these commands from the edition directory with Python 3.11+. The simulator uses integer milliseconds from the start of the peak. It generates timestamps in memory, so a simulated fifteen minutes takes only a short time to run.

```bash
python3 -m unittest -v test_orders_peak
python3 orders_peak.py normal
```

Each order becomes visible 250 ms after commitment. At the first one-second sample, the order committed at 750 ms has just become visible. The next commit was at 752 ms after rounding down to whole milliseconds. Its age is 1,000 − 752 = 248 ms. This explains why the maximum sampled age is slightly below the individual delay.

The checker requires exactly 400 commits in every one-second bucket for this deterministic exercise. A short run or reduced workload cannot pass by finishing quickly. For a live load test, agree on any rate tolerance in advance and record the achieved rate separately.

## 3. Investigate a stalled partition · 15 minutes

Run the incident as a separate command. Exit code 1 is the expected HOLD decision. Inspect the JSON result to distinguish a decision from a Python error.

```bash
rc=0
report=$(python3 orders_peak.py stall) || rc=$?
printf '%s\n' "$report"
test "$rc" -eq 1
python3 -c 'import json,sys; sys.exit(json.load(sys.stdin)["decision"] != "HOLD")' <<< "$report"
```

The model assigns every twelfth order to partition 0. This is a controlled distribution for the exercise. Actual key placement depends on the producer and key bytes. From second 300 through just before second 340, the simulated sink blocks work for partition 0. The other eleven partitions continue. After release, partition 0 makes one result visible every 5 ms while it has a backlog.

| Time from peak start | What the operator sees |
|---|---|
| 300 s | The first affected order commits. |
| 330 s | Its age equals the 30-second limit. |
| 331 s | The first sample above the limit requires investigation. |
| 340 s | The oldest order is still missing at the sample. Its age reaches 40 seconds. |
| 340.250 s | The first blocked order becomes visible and the backlog drains progressively. |

Compare your two reports.

| Scenario | Orders | Final pending | p95 | Maximum sampled age | Decision |
|---|---:|---:|---:|---:|---|
| Normal | 360,000 | 0 | 250 ms | 248 ms | PASS |
| Stall | 360,000 | 0 | 250 ms | 40,000 ms | HOLD |

The first affected order waited 40,250 ms. One-second sampling saw 40,000 ms of that delay. Preserve both measurements. A clean final sample cannot erase an earlier breach.

**Exercise.** In a scratch copy, change the simulated release from 340 s to 320 s in both the cutoff and first visibility time. Predict the maximum sampled age before rerunning. Expect 20,000 ms. Keep the original tests and inputs for the official exercise.

## 4. Trace the delay on a live system · 15 minutes

Use the isolated lab only. The Chapter 117 file reader has no committed analytics group offsets. For this extension, first deploy a continuous consumer with the approved group and a durable sink. Use a separate test ledger for source commit and first dashboard visibility timestamps. Preserve the original four-field event contract. Check UTC clock offsets and record the observer's polling resolution.

From an authorized Kafka 4.1 client, set the lab bootstrap address and actual analytics group. Save time-stamped samples before, during and after the incident.

```bash
date -u
bin/kafka-consumer-groups.sh --bootstrap-server "${LAB_BOOTSTRAP:?}" \
  --describe --group "${ANALYTICS_GROUP:?}"
bin/kafka-topics.sh --bootstrap-server "$LAB_BOOTSTRAP" \
  --describe --topic 'orders[.]accepted'
```

Compare the consumer fetch metric `records-lag-max` (current position) with the group report (committed position). A consumer can fetch ahead of durable processing. Check `UnderReplicatedPartitions` and `UnderMinIsrPartitionCount` separately. A partition with two of three replicas in sync and minimum ISR two contributes to the first count only.

Trace one delayed ID through the outbox, Kafka partition and offset, sink transaction and dashboard read. Compare it with an unaffected ID committed at roughly the same time.

| Observation | Next evidence to collect |
|---|---|
| New source rows have no Kafka records | Check the CDC task, slot progress, retained WAL and producer errors. |
| One partition's end advances while its committed position stalls | Identify the assigned member. Compare processing time, retry counts and database lock waits with healthy partitions. |
| All partitions fall behind together | Check incoming rate, rebalances, shared sink capacity and broker request latency. |
| Committed lag is low while the dashboard is stale | Check offset commit order, durable sink receipts, read replica delay and cache refresh. |

Lag is measured in offsets. It cannot tell you the age of a particular order. See [Chapter 057](057-client-lag-and-event-freshness.md). Confirm the cause before changing capacity. In the exercise, remove the artificial delay, let the backlog drain and reconcile IDs and USD cents using Chapter 117. Resetting offsets to the end would skip the very records under investigation.

If capture stalls, compare the slot’s `restart_lsn`, `confirmed_flush_lsn` and `wal_status` with the connector position. Acknowledged WAL progress cannot prove a visible order. If `wal_status` is `lost`, stop treating this as a slow reader. Preserve the last reconciled boundary and involve the database owner to plan a new snapshot or another verified recovery path. Check for gaps and duplicates before resuming.

## 5. Write the incident handoff · 10 minutes

Record the run ID, revision, actual rate and serialized size, affected partition, detection time, mitigation, drain time, p95, worst sampled age and gaps in monitoring. For live runs, continue observing through drain, include pre-existing pending orders in the operational freshness monitor and retain evidence of any missed samples. The simulator starts empty and reconstructs every tick from complete synthetic timestamps.

> At 331 seconds, the oldest outstanding order exceeded the 30-second limit. Partition 0 reached a sampled age of 40 seconds. All 360,000 orders eventually appeared. The 250 ms p95 met its target. Hold the incident run for a freshness breach and repeat after mitigation.

A simulator PASS covers only the modeled timing and workload checks. It provides no evidence of physical throughput, payload integrity, live group recovery or regional resilience. Carry those open items into the upgrade and recovery exercise.

**Lab observation.** The normal and stalled simulations both processed 360,000 orders with a 250 ms p95. In the stalled case, sampled age reached 40 seconds and the first breach appeared at second 331. The final pending count of zero did not clear the incident.

### Primary references

- [Apache Kafka 4.1 consumer group operations](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Apache Kafka 4.1 monitoring](https://kafka.apache.org/41/operations/monitoring/)
- [PostgreSQL 17 replication slot status](https://www.postgresql.org/docs/17/view-pg-replication-slots.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 119, Upgrade and recover the platform](119-upgrade-and-recover-the-platform.md)
