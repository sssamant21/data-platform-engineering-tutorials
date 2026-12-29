# Chapter 021 — Log segments, indexes and retention

[Previous · 020](020-replica-placement-and-in-sync-replicas.md) · [Master contents](MASTER-TOC.md#part-04) · Part 04 · Topics, replication and storage

**60 minutes** · Storage investigation · Paper or [Python 3.11+ worksheet](retention-worksheet.py) · No cluster required

At 10:30 UTC an engineer reads an order event written at 09:10. The topic has a one-hour retention setting. At 10:50 the same offset is out of range, yet disk usage has barely changed. Did cleanup fail?

You will trace a read from offset to file, identify the timestamp that matters for deletion and decide what to tell a consumer owner who needs to replay that order.

## 1. Draw the partition boundary · 10 minutes

[Chapter 008](008-topics-partitions-and-offsets.md) located a record by topic, partition and offset. Zoom in on one replica of partition 1 of `orders.lifecycle.v1`. A broker divides its ordered log into files called **segments**. It appends incoming batches to the active segment. When the log **rolls**, a new segment becomes active and the previous one closes.

Use this synthetic snapshot at 10:30 UTC. All times are on the same day. Assume local storage, successful replication, no transactions, contiguous offsets and no further writes. Earlier segments have already expired.

| Segment base offset | Records present | Largest record timestamp | Data size | State |
|---:|---|---|---:|---|
| 100 | 100–199 | 09:48 | 40 MiB | Closed |
| 200 | 200–299 | 10:28 | 40 MiB | Closed |
| 300 | 300–339 | 10:30 | 20 MiB | Active |

The **log start offset** is 100. The **log end offset** is 340, the next append position. A reader at 340 is caught up. A reader asking for 99 wants history that has already disappeared. An offset is a position in a partition, so removing the first segment leaves offset 200 numbered 200.

The order event at offset **167** has timestamp **09:10**. Another record in the same file has timestamp **09:48**. Keep both times handy.

## 2. Find the event using sparse indexes · 10 minutes

A file name begins with the segment base offset padded with zeros. For the first row, the broker uses files such as the following.

| File | Purpose |
|---|---|
| `00000000000000000100.log` | Stores record batches |
| `00000000000000000100.index` | Maps selected relative offsets to byte positions in the data file |
| `00000000000000000100.timeindex` | Helps find a starting offset for a timestamp search |

A **sparse index** stores selected entries. Kafka can skip much of the file, then scan batches to locate the requested data. The topic setting `index.interval.bytes` influences how frequently entries are added. Denser indexes take more space.

For this paper lookup, assume single-record batches at the indexed positions. The table includes absolute offsets for readability. A real offset index entry can pair the last offset of a multi-record batch with the byte position where that batch starts. The numbers below illustrate the lookup independently of the segment sizes.

| Relative offset | Absolute offset | Byte position |
|---:|---:|---:|
| 20 | 120 | 8,192 |
| 50 | 150 | 20,480 |
| 80 | 180 | 32,768 |

1. Choose the greatest base offset at or below 167. That gives segment 100.
2. Subtract the base. The relative target is 67.
3. Choose the largest indexed relative offset at or below 67. Entry 50 points to byte 20,480.
4. Scan forward from that position to the batch containing offset 167. Starting at entry 80 would skip the requested record.

For offset 110, no listed entry precedes the target. Start at byte zero. A timestamp lookup also needs a scan to refine the index result. Neither index contains a copy of the order payload.

## 3. Reconstruct the cleanup timeline · 15 minutes

Use these effective settings for the exercise. Treat them as supplied observations. Leave the cluster unchanged.

| Setting | Example value | What it controls |
|---|---|---|
| `cleanup.policy` | `delete` | Removes old segments |
| `message.timestamp.type` | `LogAppendTime` | Uses broker append timestamps |
| `retention.ms` | `3600000` | One hour of time-based retention |
| `retention.bytes` | `-1` | Disables the size limit in this trial |
| `log.retention.check.interval.ms` | `300000` | Broker checks every five minutes in our schedule |
| `file.delete.delay.ms` | `60000` | Delays physical file removal by one minute after scheduling |

For time-based deletion Kafka evaluates the **largest record timestamp in the segment**. The order of timestamps within the file does not matter. With `CreateTime`, producer timestamps can differ from arrival time. Inspect timestamp policy and clock accuracy before explaining a surprising result.

For this example, assume successful checks every five minutes on the clock, a high watermark of 340, and no other cleanup activity. Start at the oldest segment. A segment passes the time test once its largest timestamp is more than 60 minutes old.

| UTC check | What the broker evaluates | Result |
|---|---|---|
| 10:30 | Offset 167 is 80 minutes old. The segment maximum is only 42 minutes old. | Offset 167 remains readable. |
| 10:45 | The segment maximum is 57 minutes old. | Log start remains 100. |
| 10:50 | The segment maximum is 62 minutes old. The next segment maximum is 22 minutes old. | Segment 100 leaves the readable log. Log start advances to 200. |
| 11:30 | Segment 200 now has a maximum timestamp 62 minutes old. | Log start advances to 300. |

At 10:50 the order is **100 minutes old**. Its individual one-hour mark was 10:10. The later record in its segment accounts for 38 extra minutes, and the next scheduled check adds another two.

**Why is the disk still full at 10:50?** Kafka can remove the segment from the readable log before the filesystem releases its space. A deletion scheduled at 10:50 with this delay can leave files on disk until roughly 10:51 or later. Check each replica separately. The schedule is an illustration, and a precise physical erasure deadline cannot be inferred from it.

## 4. Change one retention rule · 10 minutes

Restart from the 10:30 snapshot. Now suppose `retention.bytes` is **62,914,560 bytes**, or 60 MiB, per partition. The three data segments together occupy 100 MiB. Removing the oldest 40 MiB brings the total to 60 MiB.

**Predict the outcome.** Kafka 4.1.2 checks whether removing the entire oldest eligible segment would leave at least the target size. Here 100 − 40 = 60 MiB, so the size rule can remove segment 100 at this check, even though its largest timestamp is only 42 minutes old. With a 61 MiB target the same removal would leave too little data. The size check alone would keep all 100 MiB even after the check. Either enabled limit can drive deletion. A consumer that needs a full hour of replay can lose part of that window during a traffic spike.

| Question | Setting to examine |
|---|---|
| When does Kafka start another file? | `segment.bytes` and `segment.ms` influence rolling. Retention can also trigger a roll. |
| How much log history fits on one partition? | `retention.bytes` limits partition data in whole-segment increments. Disk use can remain above the target even after a check if removing the next whole segment would leave less than the target. |
| What if time retention is unlimited? | `retention.ms=-1` disables the time limit. An enabled size limit can still remove data. |
| What if a group has fallen behind? | Consumer progress does not prevent segment deletion. Compare its committed next offset with the partition start. |

Smaller segments can make cleanup more granular and create more files and indexes. Before adjusting them, measure segment sizes, roll frequency, peak bytes per partition and recovery requirements. Avoid using a topic-wide average to size a busy partition.

## 5. Verify the evidence offline · 10 minutes

From the Edition 2 directory run the following command. Windows users with the Python 3.13 launcher can use `py -3.13 retention-worksheet.py`.

```bash
python3 retention-worksheet.py
```

Expected output follows.

```text
Seek 167 from offset 150 at byte 20480
10:30 UTC | start 100 | position 167 available
10:45 UTC | start 100 | position 167 available
10:50 UTC | start 200 | position 167 outside range
11:30 UTC | start 300 | position 167 outside range
```

The worksheet checks the original snapshot oldest first. With the one-hour limit, segment 300 stays through 11:30 because its maximum timestamp is exactly 60 minutes old. At 11:35 the fully replicated log can roll to an empty segment at 340 and remove the last data segment without another write. The time trial uses whole-minute timestamps.

To check the last roll and the size trial, run this from the same directory. Expect `340 200 100`.

```python
import runpy

model = runpy.run_path("retention-worksheet.py")
print(model["log_start"](695), model["size_start"](60), model["size_start"](61))
```

The worksheet does not open Kafka files or measure disk usage.

### Incident decision

At 10:50 a group has committed **167** as its next position. The earliest available offset is **200**. With contiguous offsets, that leaves 33 positions from 167 through 199 outside the readable range. A stale commit alone cannot tell you how many business operations completed.

1. Preserve the timestamped partition bounds, group position, effective topic settings, broker check interval and application errors.
2. Check the group’s offset reset behavior. An automatic move to the earliest retained offset can resume work at 200 while leaving a gap. A reset cannot restore deleted records.
3. Verify downstream order IDs against the authoritative source. If the missing work matters, coordinate a deduplicated replay from an archive or source system. Keep the original evidence before changing offsets.
4. Inspect storage metrics and broker deletion errors separately. Never remove individual log or index files manually from a running broker.

## 6. Check your understanding · 5 minutes

1. Which index entry would you use to start a read at offset 180?
2. At 10:45, why can a 95-minute-old record still be available?
3. Is the 33-position gap proof of 33 lost orders?

**Answers**

1. Relative offset 80 points to byte 32,768 in segment 100.
2. The segment also contains a record timestamped 09:48. At 10:45 its age is only 57 minutes, and the first trial has no size limit.
3. No. Multiple events can describe one order, and completed work may have an older stored commit. Reconcile event IDs and downstream state.

## Primary references

- [Kafka 4.1.2 · Retention checks and segment deletion](https://github.com/apache/kafka/blob/4.1.2/storage/src/main/java/org/apache/kafka/storage/internals/log/UnifiedLog.java)
- [Kafka 4.1.2 · Sparse offset indexing](https://github.com/apache/kafka/blob/4.1.2/storage/src/main/java/org/apache/kafka/storage/internals/log/LogSegment.java)
- [Apache Kafka 4.1 · Log reads and segment deletion](https://kafka.apache.org/41/implementation/log/)
- [Apache Kafka 4.1 · Topic retention, timestamps, indexes and rolling](https://kafka.apache.org/41/configuration/topic-configs/)
- [Apache Kafka 4.1 · Broker retention checks](https://kafka.apache.org/41/configuration/broker-configs/)
- [Apache Kafka 4.1 · Consumer offset reset behavior](https://kafka.apache.org/41/configuration/consumer-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 022, Compaction, tombstones and state reconstruction](022-compaction-tombstones-and-state-reconstruction.md)
