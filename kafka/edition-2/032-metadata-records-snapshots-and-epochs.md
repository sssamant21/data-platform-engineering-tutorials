# Chapter 032 — Metadata records, snapshots and epochs

[Previous · 031](031-controller-roles-and-quorum-membership.md) · [Master contents](MASTER-TOC.md#part-06) · Part 06 · KRaft metadata and controller operations

**60 minutes** · Recovery investigation · Paper or [Python 3.11+ replay lab](metadata-replay.py) · No cluster required

Controller 103 from [Chapter 031](031-controller-roles-and-quorum-membership.md) is back online. Before the outage, broker 201 led the orders partition. The current leader is also 201. An engineer says the controller must already have the right state. **What changed while it was away, and how can you tell?**

You will rebuild two fields from a metadata snapshot, decide which later records count and explain why seeing a controller process running is insufficient evidence for a restart decision.

## 1. Identify the log you are reading · 10 minutes

Kafka stores cluster decisions in the KRaft metadata log, commonly seen in the directory `__cluster_metadata-0`. A **metadata record** describes a change to the cluster. Examples include a topic’s identity, a partition’s replica assignment and a topic configuration override.

| Question | Evidence to inspect |
|---|---|
| Which broker leads partition 0 of orders? | Partition metadata |
| What retention override applies to orders? | Topic configuration metadata |
| What did customer c2 purchase? | An authorized application data source |
| Where should the receipts worker resume? | Its consumer group’s committed position for the input partition |

A metadata offset counts positions in the metadata log. Offset 120 there has no relationship to offset 120 in the orders topic. A metadata snapshot cannot restore a deleted payment event or tell you whether a provider settled a charge.

A controller maintains an in-memory view of the cluster. To understand that view, think of an initial state followed by ordered changes. A **snapshot** saves the state at a known boundary so a recovering node can continue from that point. It need not replay the entire history of the cluster.

## 2. Decode a snapshot identity · 10 minutes

Consider a synthetic snapshot file in the metadata directory.

```text
00000000000000000120-0000000007.checkpoint
```

| Field | Meaning for this example |
|---|---|
| First number, 120 | Exclusive end offset. The snapshot represents state through offset 119. |
| Second number, 7 | Metadata leader epoch associated with that last included record. |
| First offset to replay | 120. Replaying from 121 would omit a position. |

An **epoch** is a numbered term in the metadata election protocol. Kafka uses the epoch together with the offset to check whether replicas share the same history. A later election can advance the term. The epoch is neither a wall-clock timestamp nor a controller ID.

Keep these numbers separate during an incident.

- **Controller ID 102** identifies the current active controller in our example.
- **Metadata leader epoch 8** identifies its current term. The older snapshot still says 7.
- **Broker ID 201** identifies a data broker. A topic partition has its own leadership history and leader epoch.

A snapshot from epoch 7 can be a valid starting point during epoch 8. Kafka must establish that the snapshot and later records belong to the correct history. Matching an offset alone cannot prove that.

**Bootstrap exception.** Kafka 4.1 can create an initial all-zero checkpoint while formatting a dynamic quorum. It contains bootstrap control information. Choose a populated metadata snapshot when examining topic state with the metadata shell.

## 3. Rebuild the committed state · 15 minutes

Return to voter 103. Its next fetch position is 95. The active controller’s retained metadata log starts at 110. The missing range beginning at 95 is no longer available as ordinary log records. In this scenario Kafka supplies the snapshot ending at 120. After loading it, the recovering controller can fetch the later records beginning at 120.

If the required records were still available and the histories agreed, the controller could catch up by fetching them directly. If histories diverge, Kafka uses epoch and offset information to reconcile them. Let the replication protocol manage that process.

The snapshot contains many fields. We will track only two.

| Field | Snapshot state |
|---|---:|
| orders partition 0 leader | Broker 201 |
| orders topic retention override | 86,400,000 ms, or 24 hours |

The next table is a simplified interpretation of a synthetic log. Each row represents one position. The exercise assumes no unfinished metadata transaction. The exclusive committed boundary is **124** and the log end is **125**. In this snapshot of the incident, records through 123 are committed.

| Offset | Metadata epoch | Observed change |
|---:|---:|---|
| 120 | 8 | Leadership marker for the new term. Neither tracked topic field changes. |
| 121 | 8 | Orders partition 0 moves to broker 202 as leader. |
| 122 | 8 | Orders retention changes to 172,800,000 ms. |
| 123 | 8 | Orders partition 0 returns to broker 201 as leader. |
| 124 | 8 | A proposed retention change sets 3,600,000 ms. This record is beyond the committed prefix. |

**Try it first.** Which offsets should 103 apply to the snapshot? What are the resulting leader and retention? What would an operator conclude by examining only the last row on disk?

Use the interval `[120, 124)`. It includes 120, 121, 122 and 123. The result is **broker 201 and 48 hours of retention**. The leader moved twice and returned to its initial value. The retention override doubled. Reading the final row as committed would incorrectly report one hour.

There are four metadata positions to replay and only three changes to the tracked topic fields. Never equate a difference in offsets with a count of user configuration changes.

## 4. Test the recovery boundary · 10 minutes

Run from the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`.

```bash
python3 metadata-replay.py
```

Expected output follows.

```text
snapshot end=120 epoch=7
applied=[120, 121, 122, 123]
orders leader=201 retention.ms=172800000
```

Run these independent trials. The last two deliberately return exit code 2.

```bash
python3 metadata-replay.py --end 125
python3 metadata-replay.py --fault gap
python3 metadata-replay.py --fault epoch
```

| Trial | Expected result | Interpretation |
|---|---|---|
| End 125 | Retention becomes 3,600,000 ms. | Assume the final record subsequently committed with the same history. |
| Gap | Expected offset 122, found 123. | The supplied trace lacks a required record. Stop the reconstruction. |
| Epoch | Epoch decreased at 122. | A record from term 7 appears after term 8 in the proposed canonical sequence. Investigate the source of the trace. |

The worksheet reads its own fixed rows. Its continuity checks assume a complete trace, including the leadership marker. Filtered diagnostic output can omit control records. A gap in a filtered report alone does not establish on-disk corruption.

The Python model does not decode Kafka binaries, verify a snapshot checksum, compare two competing histories or implement Raft. It deliberately ignores records beyond the chosen boundary.

## 5. Gather operational evidence · 10 minutes

For a Kafka 4.1 review, obtain an authorized, consistent copy of a populated snapshot. Restrict the copy and decoded output to the incident team. The output can reveal internal topology, identities and configuration. Keep the live metadata directory unchanged.

The following optional Bash commands use the Kafka 4.1 distribution. Set `SNAPSHOT` to the absolute path of the copied checkpoint, preserving the original filename. The dump tool splits its file argument on commas even when Bash quotes the path. Run the first command to decode records. The second opens an interactive shell for examining the snapshot’s state.

```bash
(
  : "${SNAPSHOT:?Set the path of a copied metadata snapshot}"
  [[ "$SNAPSHOT" == /* && "$SNAPSHOT" != *,* && -f "$SNAPSHOT" && -r "$SNAPSHOT" ]] || exit 1
  [[ ${SNAPSHOT##*/} =~ ^[0-9]{20}-[0-9]{10}\.checkpoint$ ]] || exit 1
  [[ ${SNAPSHOT##*/} != 00000000000000000000-0000000000.checkpoint ]] || exit 1
  bin/kafka-dump-log.sh --cluster-metadata-decoder --files "$SNAPSHOT" &&
  bin/kafka-metadata-shell.sh --snapshot "$SNAPSHOT"
)
```

At the shell prompt, enter `ls /image/topics/byName` and compare the names with the decoded `TOPIC_RECORD` entries. Enter `exit` to leave. During a Kafka 4.1.2 lab the shell logged that it ignored control records such as `KRAFT_VOTERS` while still listing the expected topic. Verify the records and shell results separately. A successful exit alone cannot establish that every record was interpreted. Investigate unexpected errors and use the live quorum report for current voter membership.

A snapshot alone establishes historical state. To explain the current state, compare its boundary with the later committed metadata and the effective topic configuration. Capture timestamps and confirm the same cluster identity and topic ID throughout.

Two Kafka settings help explain why snapshot age varies.

| Setting | Meaning |
|---|---|
| `metadata.log.max.record.bytes.between.snapshots` | A volume threshold for committed metadata accumulated since the previous snapshot. |
| `metadata.log.max.snapshot.interval.ms` | A time threshold when new committed records exist. Zero disables time-based generation. |

An older snapshot can be normal on a quiet cluster. Check whether new committed metadata exists and whether the recovering node is making progress. Preserve evidence if recovery stalls. Do not format storage, delete checkpoints or copy another voter’s directory into place as an experiment.

**Maintenance update**

> Controller 103 is running. Our reconstruction predicts broker 201 and a 48-hour retention override at committed boundary 124. The matching broker ID alone does not establish recovery. Keep the restart of 101 on hold until we verify 103’s voter identity, replication progress and stable communication against current quorum evidence.

## 6. Check your understanding · 5 minutes

1. A snapshot ends at 600. Which position starts the replay?
2. The latest snapshot is from epoch 12 and the leader is in epoch 14. Must the snapshot be discarded?
3. A follower needs offset 95, but the leader’s retained log begins at 110. Why is starting directly at 110 unsafe?
4. Does the one-hour proposal at 124 prove that old order events have been removed?

**Answers**

1. Start at 600. The snapshot already represents the state through 599. If the exclusive committed boundary is also 600, the replay interval is empty.
2. No. It can provide a valid earlier state if the history is compatible.
3. Changes at positions 95 through 109 would be missing. A suitable snapshot supplies the state needed before later replay.
4. No. The record is outside the original committed interval. Even after commitment, actual removal depends on segment eligibility and cleanup, as shown in [Chapter 021](021-log-segments-indexes-and-retention.md).

## Primary references

- [Kafka 4.1.2 · Snapshot decoding and file list parsing](https://github.com/apache/kafka/blob/4.1.2/core/src/main/scala/kafka/tools/DumpLogSegments.scala)
- [Apache Kafka 4.1 · KRaft snapshots and metadata inspection tools](https://kafka.apache.org/41/operations/kraft/)
- [Apache Kafka 4.1 · Metadata log and snapshot configuration](https://kafka.apache.org/41/configuration/broker-configs/)
- [Apache Kafka KIP-630 · Snapshot identity and follower recovery](https://cwiki.apache.org/confluence/spaces/KAFKA/pages/158864763/KIP-630+Kafka+Raft+Snapshot)
- [Apache Kafka KIP-595 · Leader epochs and log reconciliation](https://cwiki.apache.org/confluence/spaces/KAFKA/pages/148647470/KIP-595+A+Raft+Protocol+for+the+Metadata+Quorum)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 033, Quorum elections and majority loss](033-quorum-elections-and-majority-loss.md)
