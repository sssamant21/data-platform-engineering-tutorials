# Chapter 075 — MirrorMaker 2 and offset translation

[Previous · 074](074-recovery-objectives-and-replication-strategy.md) · [Master contents](MASTER-TOC.md#part-13) · Part 13 · High availability and disaster recovery

**60 minutes** · [Python 3.11+ offset worksheet](offset-translation.py) · No cluster required

## 1. Where should the consumer restart? · 5 minutes

The order status consumer has committed offset 104 on the primary cluster. The standby cluster contains all six events from the exercise, but the last target record is at 45 and the exclusive end is 46. An engineer proposes copying 104 into the target consumer group.

An **offset** is a position within one topic partition on one cluster. The same business event can occupy a different position when another cluster writes its copy. A **committed offset** is the position from which a consumer group expects to resume. After processing offset 103, a consumer might commit 104.

Your task is to compare a proposed restart position with the actual records and the application's durable results. You will identify possible replay, skipped work and situations where there is too little evidence to choose a position.

## 2. Follow the records and the group · 15 minutes

Apache Kafka MirrorMaker 2 (MM2) uses Kafka Connect to replicate records between clusters. In this exercise, data flows from the source alias `east` to the target alias `west`. With the default replication policy, source topic `orders` appears as `east.orders` on west. We follow partition 0 and group `status-writer` throughout.

| Component | What it contributes | What to check |
| --- | --- | --- |
| MirrorSourceConnector | Copies selected records and can emit pairs of source and target record offsets | Topic selection, replication progress and offset-sync availability |
| MirrorCheckpointConnector | Reads selected group commits and uses offset mappings to produce translated checkpoints | Group selection, checkpoint age and partition coverage |
| MirrorHeartbeatConnector | Emits periodic heartbeat records | Whether heartbeats traverse the intended path |

A heartbeat can arrive while a required topic is excluded. A mirrored event can arrive before a checkpoint describing group progress. Inspect each stream separately.

### Three records to distinguish

1. An **offset sync** associates a particular source record offset with its target record offset. The pair can serve multiple groups reading the same partition.
2. A **checkpoint** associates a consumer group's source commit with a translated target position for a partition.
3. A **target group commit** is the position actually stored for that group on the destination. A checkpoint alone does not establish that the destination group will resume there.

For Kafka 4.1.2, inspect `emit.offset-syncs.enabled`, `emit.checkpoints.enabled` and `sync.group.offsets.enabled`. Offset translation needs offset syncs. Automatic group offset synchronization is disabled by default. When enabled, it is intended for groups without active target consumers. Checkpoint emission can filter candidates against prior checkpoints. During group synchronization, the task skips an equal or later target offset found in its idle-group snapshot. With no snapshot it can attempt synchronization as for a new group. Inspection and alteration are separate requests. Keep other writers to group offsets stopped and verify the actual per-partition results before starting consumers.

Check the actual target commit again before switching consumers. A different replication policy, an old test consumer or a stale checkpoint can change what the group will read.

## 3. Translate one source commit · 15 minutes

The following is a complete synthetic target interval. The application ledger independently confirms that status transitions e0 through e3 were applied once. The remaining two were accepted but still need processing.

| Event ID | East offset | West offset | Durable status |
| --- | ---: | ---: | --- |
| e0 | 100 | 40 | Applied |
| e1 | 101 | 41 | Applied |
| e2 | 102 | 42 | Applied |
| e3 | 103 | 43 | Applied |
| e4 | 104 | 44 | Pending |
| e5 | 105 | 45 | Pending |

The source commit is 104. The first pending event is e4 at target offset 44. The target's earliest retained offset is 40 and its log end is 46. A consumer at 46 waits for new records and bypasses both pending events in this snapshot.

### What Kafka 4.1.2 does with a selected mapping

For this exercise, assume the offset-sync store has completed its initial read. The mapping below is the one selected by that store for the requested partition and commit. The examples represent different available mapping histories.

| Selected source → target pair | Source commit | Candidate target position | Consequence |
| --- | ---: | ---: | --- |
| 104 → 44 | 104 | 44 | Exact match. Start with e4 |
| 100 → 40 | 104 | 41 | Re-read e1, e2 and e3 before reaching e4 |
| 105 → 45 | 104 | Unavailable | The available mapping lies ahead of the commit |
| No mapping | 104 | Unavailable | Investigate mapping coverage |

For an exact match, Kafka uses the mapped target position. If the selected source offset is earlier than the commit, the implementation advances **one** position beyond the mapped target record. It cannot assume that each intervening source offset created a corresponding target record. This conservative choice can produce replay.

In the older mapping example, adding the source difference of four to 40 happens to yield 44. That arithmetic depends on a continuous one-to-one relationship. Gaps in the source log can break it. For example, if source offsets 101 through 103 were absent and 104 followed 100 directly in the copied stream, the next target record could be at 41. Starting at 44 could bypass it.

The initial read may still be in progress, the store may lack a mapping, or the available mapping may be too new. The worksheet treats these cases as unavailable. The Kafka implementation distinguishes empty results from a negative sentinel and filters unusable translations before checkpoint emission.

## 4. Test replay and skipped work · 15 minutes

Download [offset-translation.py](offset-translation.py) and run it from its directory. On Windows with the Python 3.11 launcher use `py -3.11 offset-translation.py`.

```bash
python3 offset-translation.py
```

Expected output

```text
exact | start=44 replay=- skipped=-
older | start=41 replay=e1,e2,e3 skipped=-
ahead | HOLD: no usable translation
missing | HOLD: no usable translation
loading | HOLD: no usable translation
existing target commit | start=45 replay=- skipped=e4
copied source number | HOLD: outside retained range
```

The Python function `translate()` models the decision after mapping selection. It does not implement MM2's mapping storage, checkpoint scheduling or group synchronization. The separate `review()` function compares a target position with the synthetic event ledger. A dash means there are no matching IDs in this sample. A replay means the consumer could receive an already applied event. Whether that causes a duplicate business effect depends on application safeguards.

### What if the mapping history changes?

Kafka 4.1.2 searches retained mappings from newest to oldest for a source offset at or below the commit. Consider a separate example with two retained pairs, 100 → 40 and 104 → 43. Source commit 103 selects the older pair and translates to 41. Commit 104 translates to 43. The change in the candidate comes from the second mapping.

If the next offset sync reports a lower source offset than the latest one, the store replaces its retained history for that partition. This is a rewind in the mapping stream. A consumer resetting its own commit does not by itself send a new offset sync. Recheck the available mappings, target boundaries and application ledger before relying on a previous start.

### Investigate the existing target commit

Suppose a previous standby test left the target group at 45. A fresh checkpoint suggests 44. Starting at 45 reads e5 and leaves e4 behind. Both numbers are valid target positions. The ledger tells you which pending effect is at risk.

Hold the cutover. Identify the owner of the previous target run, check whether e4 was applied elsewhere, and reconcile the target group history. Do not assume automatic synchronization will move the group backward. Any correction needs a reviewed recovery procedure with exclusive control of the affected consumer group.

### Try three variations

Add these lines at the end of the script and run it again.

```python
print(review(40))
print(review(46))
print(review(translate(104, Sync(103, 43))))
```

- At 40, all four applied events can replay.
- At 46, e4 and e5 would be skipped.
- With mapping 103 → 43, the one-step rule gives 44. The worksheet finds no replay or skipped work in the supplied interval.

In a real incident, records may have expired or the target may still be catching up. If the target is missing required events, changing a consumer's offset cannot recreate them. Return to the [recovery point assessment](074-recovery-objectives-and-replication-strategy.md).

## 5. Write a failover recommendation · 10 minutes

Before approving a consumer restart, collect the following evidence for **every required partition**.

| Owner | Evidence |
| --- | --- |
| Replication operator | Source and target cluster identities, topic names, mapping coverage, checkpoint time and translated position |
| Consumer owner | Final source commit, target group activity and actual target commit |
| Kafka operator | Earliest retained target offset, target log end and any changes since the snapshot |
| Service owner | Confirmed outcomes by stable event ID, replay protection and a plan for missing effects |

Use the same observation boundary across evidence sources. If source processing continues after the checkpoint, additional work may already have been applied. A quiet source group alone cannot prove that a destination consumer is inactive.

**Example handoff**

> Source group status-writer committed 104 on orders partition 0. The target ledger places the first pending transition, e4, at 44 on east.orders partition 0. The existing target commit of 45 would skip e4. Hold activation while the consumer owner reconciles its history. If the only usable checkpoint gives 41, verify duplicate protection for e1 through e3 before considering replay.

**Self-check** — Why can a successful mirror still produce an incorrect restart? Replication can deliver the required records while the target group retains a position inconsistent with application progress. Verify both before allowing customer-facing effects.

**Lab observation.** Two idle groups had source commit 104 and emitted checkpoints mapping it to 44. With group synchronization enabled, the new target group received 44. The group already at 45 retained 45. Its first fetch would miss e4 even though the copy and checkpoint were correct. Inspect the actual group before allowing it to resume.

### Primary references

- [Kafka cross-cluster mirroring and replication policies](https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/) and [MirrorMaker configuration](https://kafka.apache.org/41/configuration/mirrormaker-configs/)
- [Kafka consumer position and commit semantics](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- Kafka 4.1.2 source for [offset translation](https://github.com/apache/kafka/blob/4.1.2/connect/mirror/src/main/java/org/apache/kafka/connect/mirror/OffsetSyncStore.java), [checkpoint processing](https://github.com/apache/kafka/blob/4.1.2/connect/mirror/src/main/java/org/apache/kafka/connect/mirror/MirrorCheckpointTask.java) and [group synchronization defaults](https://github.com/apache/kafka/blob/4.1.2/connect/mirror/src/main/java/org/apache/kafka/connect/mirror/MirrorCheckpointConfig.java)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 076, Cutover, fencing and failback](076-cutover-fencing-and-failback.md)
