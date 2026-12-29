# Chapter 068 — Broker, quorum and storage failures

[Previous · 067](067-triage-escalation-and-incident-command.md) · [Master contents](MASTER-TOC.md#part-12) · Part 12 · Troubleshooting and incident response

**60 minutes** · [Python 3.11+ diagnostic exercise](failure-triage.py) · No cluster required

## 1. Locate the failure · 5 minutes

A producer reports delivery errors. One broker has a storage warning. A colleague also reports that the controller status command timed out. Should the team restart the broker?

First identify the affected partition, the storage that holds its replicas and the state of the controller quorum. Restarting a broker that holds a remaining in-sync replica can turn reduced redundancy into a write outage.

Use this fixed lab layout throughout the lesson.

- Brokers 10, 11 and 12 each hold a replica of partition 0 of the topic `orders`. Broker 10 starts as its leader.
- Dedicated KRaft controllers 1, 2 and 3 vote on cluster metadata. Two voters form a majority.
- The topic uses replication factor 3 and `min.insync.replicas=2`. The producer uses `acks=all`. Assume Eligible Leader Replicas (ELR) is disabled. Check the feature state before applying these examples elsewhere.

A **partition leader** handles writes for one partition. The **active controller** coordinates cluster metadata changes, including partition leader elections. The two leaders can fail independently.

## 2. Interpret three kinds of evidence · 15 minutes

### A. Capacity pressure

Broker 12 has 6% free on a volume, down from 12% two hours ago. The volume holds 1,000 GiB. The broker reports zero offline log directories. All three replicas remain in the in-sync replica set (ISR).

The volume went from 120 GiB free to 60 GiB free. At the observed net growth rate of 30 GiB per hour, the remaining space would last roughly two hours. This estimate assumes steady growth. Retention, segment deletion, compaction and replica movement can change the rate. Check bytes available to the Kafka process, inode headroom, disk latency and the trend on each volume. A cluster-wide average can conceal one nearly full disk.

The lab flags 10% free or less. Choose real thresholds using growth, response time and expansion lead time. If expansion takes three hours, this example already warrants escalation. Coordinate capacity relief with the storage owner. Avoid deleting Kafka segment files or silently reducing retention to recover space.

### B. A replica drops out

Broker 12 reports an offline log directory. Match the failed path with replica placement and broker I/O errors. Check the affected partition separately.

| Observation | Leader | ISR members | Consequence for this producer |
| --- | --- | --- | --- |
| Baseline | 10 | 10, 11, 12 | All three in-sync replicas must acknowledge |
| B1 | 10 | 10, 11 | Writes can still succeed. Both remaining members must acknowledge |
| B2 | 10 | 10 | The ISR is below the minimum. Writes using `acks=all` cannot succeed in this state |
| Leader unavailable | None | Last reported membership may persist | No leader can accept writes for this partition |

At B1 the partition is under-replicated and exactly at the configured minimum. The minimum is a threshold. It does not let a producer ignore a third replica while that replica remains in the ISR. At B2 investigate what happened to broker 11 as well. One failed directory on broker 12 cannot by itself explain the second missing member.

Check producer errors such as `NotEnoughReplicasException` and `NotEnoughReplicasAfterAppendException`. For an error after append, reconcile the event outcome before manual replay. Keep the durability settings intact during triage.

### C. Controller instability

The partition still has a leader and three in-sync replicas. Over several samples, the metadata leader changes repeatedly, leader epochs increase and controller logs show election timeouts. Metadata requests are slow. Investigate controller connectivity, process pauses and metadata storage latency.

Three configured voters require two communicating voters to make progress. A list of three configured voters says nothing about their current connectivity. Existing partition leaders may continue serving traffic during controller trouble, while changes requiring the controller can stall. Test client impact separately.

One failed status request could reflect a bad endpoint, missing access or a client network problem. Record quorum state as unknown until corroborated. A stationary metadata high watermark during an idle period is also insufficient evidence of a stalled quorum.

## 3. Collect read-only evidence · 15 minutes

These optional Bash commands assume Kafka 4.1.2 tools and an authorized lab. Run from the Kafka distribution directory. Set `BOOTSTRAP` to the lab broker endpoints and `CLIENT_CONFIG` to an existing client properties file. Confirm the expected cluster identity before interpreting the results. Keep credentials and private endpoints out of incident updates.

```bash
failed=0
bin/kafka-topics.sh --bootstrap-server "${BOOTSTRAP:?}" --command-config "${CLIENT_CONFIG:?}" --describe --topic orders || failed=1
bin/kafka-log-dirs.sh --bootstrap-server "${BOOTSTRAP:?}" --command-config "${CLIENT_CONFIG:?}" --describe --broker-list 10,11,12 || failed=1
bin/kafka-metadata-quorum.sh --bootstrap-server "${BOOTSTRAP:?}" --command-config "${CLIENT_CONFIG:?}" describe --status || failed=1
bin/kafka-metadata-quorum.sh --bootstrap-server "${BOOTSTRAP:?}" --command-config "${CLIENT_CONFIG:?}" describe --replication || failed=1
if (( failed )); then echo "HOLD: incomplete diagnostic evidence" >&2; fi
(( failed == 0 ))
```

1. In the topic description, locate partition 0. Compare the leader, assigned replicas and ISR by broker ID. Check the effective minimum ISR, including any inherited broker default.
2. In the directory report, find the paths containing `orders-0` and inspect errors. Kafka 4.1.2 checks the requested broker IDs against discovery before querying directories. A missing ID can prevent the entire listing. Preserve that failure and label any separate inspection of reachable brokers as partial. The command prints progress text before its JSON. An offline directory can have an error and no usable partition listing, so consult the last verified placement too. Use broker logs and host storage telemetry to fill gaps. Inspect `isFuture` when a replica is moving between log directories. A future copy on the same broker does not add an independent ISR member. Replica size alone cannot establish filesystem headroom.
3. In the quorum summary, record the cluster ID, leader ID, epoch, high watermark and voter identities. Compare successive replication reports for voter lag and recent fetches. Separate voters from observers when assessing majority.
4. Timestamp each observation. The commands run sequentially, so a leader change between calls can produce apparently inconsistent results. Repeat the affected checks before deciding what changed.

Use these Kafka monitoring signals to narrow the investigation.

| Metric | Meaning | Follow-up |
| --- | --- | --- |
| `OfflineLogDirectoryCount` | Log directories Kafka has taken offline on a broker | Correlate with path errors, mounts and affected partitions |
| `UnderReplicatedPartitions` | ISR smaller than assigned replica set | Locate missing replicas and check whether they are catching up |
| `AtMinIsrPartitionCount` | Locally led partitions at the effective minimum ISR | Pause work that could remove another in-sync replica |
| `UnderMinIsrPartitionCount` | Locally led partitions below the effective minimum ISR | Check write failures and engage the service owner |

A count identifies scope. Use per-partition evidence to connect it to a customer report.

## 4. Run the diagnostic exercise · 15 minutes

Download [failure-triage.py](failure-triage.py). Open the `CASES` section and predict the findings before running it. Each row describes free space on one sampled volume, the broker's offline directory count, partition leader presence, ISR size and a separately assessed quorum state. These observations need not share a cause.

```bash
python3 failure-triage.py
```

On Windows with the Python 3.11 launcher use `py -3.11 failure-triage.py`. The script uses fixed observations and makes no network calls.

```text
A | capacity pressure
B1 | offline directory / at minimum ISR
B2 | offline directory / below minimum ISR
C | controller instability
D | capacity pressure / offline directory / no partition leader / quorum unverified
```

**Interpret the CLI filters carefully.** In Kafka 4.1.2, `kafka-topics.sh --describe --under-min-isr-partitions` includes a partition with no leader even when its reported ISR count equals the minimum. The separate `--at-min-isr-partitions` filter compares counts alone. With no leader, two reported ISR members and a minimum of two, the same partition can appear in both reports. Do not add the report counts. Check the leader and partition identity first. The worksheet reports the outage directly.

**Investigate D.** The partition has no leader even though the snapshot reports two ISR members. Escalate the partition outage immediately. Ask Kafka operations to repeat the leader check and verify the metadata quorum from a known working administrative path. Ask the storage owner to map the failed directory to replica placement. A timeout alone cannot establish majority loss.

**Change one field at a time** in a local copy.

- Set A's free percentage to 11. The capacity flag clears. Revisit the growth calculation before deciding whether there is enough time to expand.
- Change B1's ISR size from 2 to 3. The directory warning remains. Other partitions could be affected, or the observations could come from different moments.
- Change C's quorum value to `"unknown"`. The output should say `quorum unverified`. The script accepts a human assessment and cannot infer controller health from raw logs.

## 5. Give the incident commander a decision · 10 minutes

For B1 write a handoff that states the remaining margin and names the action to defer.

> Orders partition 0 has a leader on broker 10. Brokers 10 and 11 are in sync, exactly at the minimum of two. Broker 12 reports an offline directory. We are holding further broker restarts. Storage operations is checking the failed path and Kafka operations is verifying replica recovery. The service owner is checking delivery errors and latency.

For B2 add the write impact and escalate immediately. If controller instability is also present, coordinate both investigations under one incident commander. Preserve logs and storage identities. Avoid formatting existing storage, forcing an unclean election or changing voter membership as a diagnostic step.

**Recovery evidence** — Require sustained capacity headroom, resolved directory errors, stable partition leadership, restored expected ISR membership and a stable controller majority. Verify successful application writes and downstream processing over an agreed observation period. Reconcile uncertain deliveries before closure. A single green probe cannot establish that all earlier records arrived.

**Lab observation.** In the disposable cluster, the complete directory report first showed three copies of orders-0 without directory errors. With broker 12 stopped, the request listing all three brokers failed. That failure established an evidence gap. It could not identify a failed disk.

### Primary references

- [Apache Kafka KRaft quorum and metadata inspection](https://kafka.apache.org/41/operations/kraft/)
- [Kafka broker monitoring metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Topic configuration and minimum ISR](https://kafka.apache.org/41/configuration/topic-configs/)
- Kafka 4.1.2 command definitions for [topics](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/TopicCommand.java), [log directories](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/LogDirsCommand.java) and [metadata quorum](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/MetadataQuorumCommand.java)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 069, Producer errors and consumer stalls](069-producer-errors-and-consumer-stalls.md)
