# Chapter 062 — Topic and consumer group administration

[Previous · 061](061-configuration-sources-and-dynamic-changes.md) · [Master contents](MASTER-TOC.md#part-11) · Part 11 · Administration and maintenance

**60 minutes** · Preview only · [Original offsets](before.csv) · [Proposed offsets](preview.csv) · [Python 3.11+ reviewer](offset-review.py)

## 1. Define the request · 5 minutes

The search team wants to revisit an order at partition 0, offset 101. The consumer group has already committed 104 on that partition. A colleague suggests resetting the entire group to the earliest available records.

**What is the smallest offset change that would include 101, and what else could it replay?**

Prepare a review packet for Kafka 4.1.2. Identify the topic and group, preserve the current positions, preview a single-partition rewind and decide whether replay is justified. All Kafka commands in this lesson describe or preview state. The offline exercise needs no cluster.

## 2. Read the topic and group separately · 15 minutes

The topic owns the partition logs. The group stores a restart position for each topic partition it has committed. Moving a group’s position leaves the topic records and other groups’ offsets unchanged. It can still affect shared databases, notifications or payments when the restarted application processes older events.

Use the following synthetic snapshot. The cluster is `training-east`, the topic is `orders-lab` and the group is `orders-index-lab`. The topic has two partitions with replication factor three and all replicas in sync. All application instances are stopped. The coordinator reports state `Empty` and zero members.

| Partition | Earliest retained | Current commit | End offset | Proposed commit |
|---|---:|---:|---:|---:|
| 0 | 90 | 104 | 108 | 101 |
| 1 | 180 | 202 | 204 | Unchanged |

The commit identifies the next position to resume from. In this example, end offset 108 means the last record is at 107. Assume consecutive offsets, no transactions, no concurrent writes and no retention changes during the exercise.

- **Replay span on P0** = 104 − 101 = 3 positions, covering offsets 101, 102 and 103.
- **Existing gap on P0** = 108 − 104 = 4 positions, covering 104 through 107.
- **Proposed gap on P0** = 108 − 101 = 7 positions.
- **P1** stays at 202, with its existing gap of two positions.

A reset changes the starting point. It does not stop the consumer after one record. The proposed group gap rises from six to nine positions. If the service resumes normally, both partitions can deliver work. In real logs, compaction, transaction visibility and retention can make the number of returned records differ from the offset span.

Review [offset commits](027-consumer-polling-and-offset-commits.md) and [event freshness](057-client-lag-and-event-freshness.md). A commit of 104 cannot establish whether 101 reached the destination.

### Establish ownership

The Kafka owner verifies the cluster ID, topic ID, partition set and current group offsets. The application owner confirms that consumers, restart automation and any manual-assignment clients capable of committing to the group are stopped. The destination owner checks the event ID, later versions and duplicate handling. An empty coordinator membership list alone cannot rule out every writer of offsets.

## 3. Preserve and preview · 20 minutes

### A. Run the offline exercise

Save [offset-review.py](offset-review.py), [before.csv](before.csv) and [preview.csv](preview.csv) together. The two files contain synthetic single-group CSV rows without a header. The fields are topic, partition and offset.

**Original positions**

```csv
orders-lab,0,104
orders-lab,1,202
```

**Proposed change**

```csv
orders-lab,0,101
```

Run the reviewer from the same directory.

```bash
python3 offset-review.py before.csv preview.csv --state Empty --members 0
```

```text
P0: replay span 3 | existing gap 4 | proposed gap 7
P1: unchanged at 202
Preview matches the exercise. No offsets changed.
```

The checker compares the files with the fixed exercise snapshot. It accepts only the original two commits and the proposed P0 target. The supplied group state and member count are assertions by the learner. The script cannot verify the live cluster, group identity, topic ID, retention or downstream safety.

### B. Inspect a disposable Kafka lab

This optional walkthrough assumes an existing isolated lab matching the fixture. Use Bash from the Kafka distribution directory with an approved endpoint and a protected client properties file. Confirm the cluster ID against your inventory and check that the exact topic and group belong to this exercise. If the lab differs, stay with the offline files.

Use a dedicated Bash session from the distribution directory and create a private directory for the observations. Keep the session open for the following blocks. These examples exit the session on command failure and refuse to overwrite files. The generated files are separate from the supplied examples.

```bash
umask 077 || exit 1
set -o noclobber || exit 1
review_dir=$(mktemp -d) || exit 1
printf 'Review directory: %s\n' "$review_dir" || exit 1
connection=(--bootstrap-server "${LAB_BOOTSTRAP:?set lab endpoint}"
            --command-config "${REVIEWER_CONFIG:?set client file}")
group=(--group orders-index-lab)

bin/kafka-topics.sh "${connection[@]}" --describe --topic orders-lab || exit 1
bin/kafka-consumer-groups.sh "${connection[@]}" "${group[@]}" --describe --state || exit 1
bin/kafka-consumer-groups.sh "${connection[@]}" "${group[@]}" --describe --members || exit 1
bin/kafka-consumer-groups.sh "${connection[@]}" "${group[@]}" --describe --offsets \
  > "${review_dir:?run preflight first}/group-before.txt" || exit 1
cat "$review_dir/group-before.txt" || exit 1
```

Kafka 4.1.2 can report an error on standard output without a nonzero exit status. Read both output streams. Stop on an error message, empty or incomplete evidence, unexpected group state, missing partition, absent commit or identity mismatch. Check the topic description for the topic ID, partition leaders, replica sets and ISR. Record the UTC capture time, cluster ID and group name alongside the files. Confirm the retained bounds with the lab owner before relying on the numeric example.

The independent description matters. In Kafka 4.1.2, the `--to-current` plan can use the log end for a selected partition with no committed offset. An exported number alone cannot establish that the group previously committed it.

### C. Export the verified baseline and the narrow proposal

Proceed only after verifying the exercise group is inactive, both commits exist and the description matches the snapshot. Use a new review directory for every attempt. Do not overwrite earlier evidence.

```bash
bin/kafka-consumer-groups.sh "${connection[@]}" "${group[@]}" \
  --reset-offsets --topic orders-lab:0,1 --to-current --dry-run --export \
  > "${review_dir:?run preflight first}/original.csv" || exit 1

bin/kafka-consumer-groups.sh "${connection[@]}" "${group[@]}" \
  --reset-offsets --topic orders-lab:0 --to-offset 101 --dry-run --export \
  > "${review_dir:?run preflight first}/proposed.csv" || exit 1

cat "$review_dir/original.csv" || exit 1
cat "$review_dir/proposed.csv" || exit 1
```

The explicit dry run prepares positions without applying them. The command can prepare a plan even for a missing group. Require the verified existing group, Empty state and both prior commits in this lab. Export produces CSV for inspection. Compare rows by topic and partition because their order can differ. The original must contain exactly P0 at 104 and P1 at 202. The proposal must contain only P0 at 101. The single-group format omits the group and cluster identities, so keep the context record with it.

Use the Chapter 062 reviewer to check the exported files as well. Set `OFFSET_REVIEW` to the absolute path of the trusted course script. Supply the state and member count only after checking those observations yourself.

```bash
python3 "${OFFSET_REVIEW:?set reviewer path}" "$review_dir/original.csv" \
  "$review_dir/proposed.csv" --state Empty --members 0 || exit 1
```

The Kafka CLI prints the serialized rows with a final line break. The reviewer permits one extra blank line at the end. It rejects embedded blank lines and diagnostic text. Never edit away a failed export to make the review pass.

Kafka can adjust an out-of-range request to a retained boundary. If the tool returns a different target, stop and investigate. A successful preview cannot restore an expired record. Repeat the group description after the preview and confirm the commits remain unchanged.

## 4. Challenge the change · 10 minutes

Use disposable copies of the synthetic files for the following exercises. Keep the originals intact.

| Change one condition | Expected decision | Reason |
|---|---|---|
| Run with `--state Stable --members 1` | Hold | A running consumer could commit again. |
| Add `orders-lab,1,201` to the proposal | Hold | The request covers P0 only. |
| Replace 101 with 90 in the proposal | Hold | It is retained but falls outside the requested scope. |
| Replace the original P1 commit with 204 | Hold | The baseline differs from the confirmed description. |
| Discover that the earliest P0 offset has advanced to 102 | Hold even if the offline check passes | The fixed snapshot is stale. Offset 101 is no longer available through this log. |

**Decision point.** The destination team confirms that 102 and 103 already produced successful updates. The result for 101 remains ambiguous. A targeted, version-aware repair may be safer than rewinding the group. Ask whether the destination can recognize the event ID, reject stale versions and avoid repeating external side effects. Keep the reset on hold until the outcome and repair path are understood.

Avoid changing partition count as a replay technique. It can alter key placement for future records. See [Chapter 019](019-topic-design-and-partition-growth.md).

## 5. Write the recovery plan · 10 minutes

The lab ends at preview. For a separate approved change, document what must be true before and after application.

1. **Revalidate.** Check the current cluster and topic identities, group inactivity, partition scope, earliest and end offsets, latest commits and destination readiness. Regenerate the preview if anything changed.
2. **Verify before restart.** Kafka’s Admin operation `alterConsumerGroupOffsets` requires an empty group and ignores partitions omitted from the map. A multi-partition change can succeed for only some partitions. Inspect per-partition results and fetch the committed offsets again before retrying. Compare every affected position and the untouched partitions with the reviewed plan. If any result is unexpected, keep consumers stopped and reconcile each partition individually.
3. **Bound rollback.** While consumers remain stopped and no work has resumed, the original positions can support a separately reviewed restoration plan if still retained. After processing resumes, moving offsets back cannot undo database writes or notifications. Reconcile new progress before considering another offset change.
4. **Verify the outcome.** Confirm the intended event is visible exactly as required, check for duplicate effects and monitor lag and oldest pending age. Preserve sanitized evidence according to the lab’s retention policy.

**Example handoff**

> The inactive orders-index-lab group has commits 104 and 202. The dry run proposes P0 at 101 and leaves P1 untouched. This could revisit three positions, including two confirmed updates. No offsets changed. The search owner will confirm the outcome for 101 and whether a targeted repair is available.

**Knowledge check**

1. Why is a reset to 101 more precise than a reset to the earliest P0 position?
2. Can a stored CSV prove which cluster produced it?
3. If the group restarts between preview and review, what should happen?

**Answers**

1. It avoids revisiting positions 90 through 100. It still includes later positions.
2. No. Record the cluster ID, topic ID, group and timestamp separately.
3. Discard the stale proposal as a basis for action. Preserve the evidence, coordinate another stop and capture a fresh baseline.

**Deliverable.** Submit the original positions, the one-row preview, the replay span and a go-or-hold recommendation. Keep reviewed evidence separate from disposable practice copies.

## Primary references and validation

Linux tests covered 828 combinations of state, membership, target and baseline, plus 14 invalid file pairs. A disposable Kafka 4.1.2 group reported Empty with zero members. The CLI previews left the commits at 104 and 202. In a separate test step, explicit commits moved P0 to 101 and back to 104 after reading 101–103. P1 stayed at 202. The test used synthetic data without external side effects.

- [Kafka 4.1 · Topic and consumer group operations](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Kafka 4.1 · Consumer position and committed offsets](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Kafka 4.1 · Admin group offset operations](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/admin/Admin.html)
- [Kafka 4.1.2 · Consumer group command implementation](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/consumer/group/ConsumerGroupCommand.java)
- [Kafka 4.1.2 · Consumer group command options](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/consumer/group/ConsumerGroupCommandOptions.java)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 063, Rolling maintenance and broker recovery](063-rolling-maintenance-and-broker-recovery.md)
