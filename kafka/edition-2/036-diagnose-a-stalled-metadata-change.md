# Chapter 036 — Diagnose a stalled metadata change

[Previous · 035](035-controller-maintenance-and-membership-changes.md) · [Master contents](MASTER-TOC.md#part-06) · Part 06 · KRaft metadata and controller operations

**90 minutes** · Part 06 capstone · Paper or [Python 3.11+ worksheet](metadata-incident.py) · Optional Kafka 4.1 read-only inspection

A deployment requests a new topic. The pipeline reports a timeout, an existing orders dashboard still updates and a controller restart is scheduled. A teammate suggests retrying the deployment and restarting the active controller together.

**What evidence would justify either action?** Investigate four independent training clusters. Submit a diagnosis, the first safe action and the evidence needed to close each incident. Work through Sections 1–4 before reading the answer key.

## 1. Define three separate questions · 10 minutes

Each deployment requests a new topic named `receipts-v2` with three partitions, replication factor three and `min.insync.replicas=2`. Topic names repeat across the four environments. The reports below are synthetic. No live changes are required.

| Question | Evidence to collect | Common mistake |
|---|---|---|
| Can the metadata quorum commit changes? | Current voters, communication between them, leadership history and committed metadata progress | Counting running processes as communicating voters |
| Did the requested change take effect? | Correct cluster, topic identity, partition count, replica assignments and effective configuration | Assuming any increase in the metadata high watermark proves this request succeeded |
| Can the affected application use its partition? | Partition leader, ISR, client errors and observed reads or writes | Treating an active controller as proof of a working partition leader |

A **controller leader** coordinates cluster metadata. A **partition leader** is the broker serving a particular application partition. The same word appears in both reports. Record the object and ID beside every reference to a leader.

For this exercise, a **match** means the requested topic exists with the verified identity and requested settings. It says nothing about current replica availability. If the topic’s identity or settings have not been verified, record the result as **unverified**.

## 2. Reconstruct four incidents · 25 minutes

Use a separate timeline for each cluster. All times are UTC. Record which observations are direct measurements and which are deductions.

### A · Existing orders still flow

| Time | Evidence |
|---|---|
| 09:00 | Last healthy status lists voters 101, 102 and 103, observer 104, active controller 101 and epoch 10. |
| 09:02 | Network and controller logs confirm all three voters are isolated from one another for the entire observation interval. Broker-to-broker communication remains available. |
| 09:03 | Deployment requests receipts-v2. The request times out. No new metadata commit occurs during isolation. |
| 09:04 | Broker 201 still leads **orders partition 0**. An existing producer gets an acknowledgement for that partition. The deployment’s final topic state has not been verified. |

How many votes can one candidate collect? Why does the acknowledgement at 09:04 fail to resolve the deployment question? In this case the partition evidence is for **orders**, the existing traffic used as a control.

### B · A new topic exists but writes fail

The deployment’s readiness check times out. Two consistent observations from cluster B show controller 102 in epoch 14, three communicating voters and a metadata high watermark advancing from 310 to 318. The new topic ID matches the creation result. Its effective minimum ISR is two.

| receipts-v2 partition | Leader | Assigned brokers | Reported ISR |
|---|---|---|---|
| 0 | 201 | 201, 202, 203 | 201, 202, 203 |
| 1 | None | 204, 205, 206 | Empty |
| 2 | 202 | 202, 203, 201 | 202, 203, 201 |

Brokers 204–206 have become unreachable since creation. The active controller reports one offline application partition. Producers targeting partition 1 cannot obtain a usable leader.

Does the high watermark prove the topic was created? Which other evidence does? Which team should investigate first?

### C · The first description was empty

| Time | Evidence |
|---|---|
| 11:00:00 | The create operation returns success with the new topic ID. |
| 11:00:01 | A readiness check through another broker cannot yet describe the topic. The pipeline declares failure. |
| 11:00:05 | A bounded follow-up check returns the expected topic ID, all three assignments, the requested minimum ISR and leaders for every partition. |
| 11:00:10 | The same voter set and leader epoch remain stable. All three partitions report the intended three replicas in sync. The metadata high watermark has increased. An approved test record is acknowledged on receipts-v2 partition 1. |

Kafka’s Admin API documents a delay between successful creation and visibility on every broker. Is another create request necessary? What should the readiness check do differently?

### D · The only evidence is a client timeout

An administrator’s workstation times out while describing the quorum. The endpoint came from an old ticket. There is no confirmed cluster ID, no second vantage point, no verified topic description and no current controller telemetry.

A screenshot from yesterday shows three healthy voters. Decide whether to report majority loss, an unavailable partition or insufficient evidence. List the first two checks you would request.

## 3. Collect evidence without changing the cluster · 15 minutes

For paper study, use the tables above. For an authorized Kafka 4.1 environment, use the following optional Bash block from the distribution root. Set `BOOTSTRAP` to the approved broker endpoint and `CLIENT_CONFIG` to a readable client properties file. The fixed topic name refers to the training request.

```bash
(
  : "${BOOTSTRAP:?Set the reviewed broker endpoint}"
  : "${CLIENT_CONFIG:?Set the approved client properties path}"
  test -r "$CLIENT_CONFIG" || exit 1
  common=(--bootstrap-server "$BOOTSTRAP" --command-config "$CLIENT_CONFIG")
  date -u &&
  bin/kafka-metadata-quorum.sh "${common[@]}" describe --status &&
  date -u &&
  bin/kafka-metadata-quorum.sh "${common[@]}" describe --replication &&
  date -u &&
  bin/kafka-topics.sh "${common[@]}" --describe --topic receipts-v2
)
```

The block stops at the first failed command. Mark later checks **uncollected**. A failed quorum query does not establish that a topic is absent. After a create timeout, allow for metadata propagation and repeat the description against the intended cluster. Compare the topic ID, partition count, replica assignments and minimum ISR with the request before any retry or test write. Preserve the error and obtain independent evidence from an authorized operator if needed.

**Lab observation.** In a separate Kafka 4.1.2 run, two of three controller voters were stopped. A request to create `receipts-v2` timed out while an existing orders partition still acknowledged a write. After quorum recovery the topic existed with three partitions, replication factor three and `min.insync.replicas=2`. The operator skipped a second create and verified all three in-sync replicas on each partition. These observations establish the outcome after recovery. They do not tell us when the original request committed.

Repeat successful observations with timestamps. Verify topic configuration through the approved configuration inventory or an authorized configuration description if a value is inherited. Do not assume an omitted topic override means the effective value is zero.

| Evidence source | Use it to check |
|---|---|
| [Chapter 031](031-controller-roles-and-quorum-membership.md) | Voter IDs, observer roles and the actual majority requirement |
| [Chapter 032](032-metadata-records-snapshots-and-epochs.md) | Whether a record belongs to committed history |
| [Chapter 033](033-quorum-elections-and-majority-loss.md) | Which existing traffic can continue without a controller majority |
| [Chapter 034](034-inspect-quorum-health.md) | Comparable leadership and follower lag samples |
| [Chapter 035](035-controller-maintenance-and-membership-changes.md) | Restart conditions and the last verified membership |

Keep the scheduled restart on hold while leadership, voter identity or the scope of failure remains uncertain. A failed readiness check is insufficient reason to change membership.

## 4. Check your classifications offline · 10 minutes

Complete one row per case before running the worksheet.

| Case | Quorum evidence | Partition examined | Requested state | First safe action |
|---|---|---|---|---|
| A | | | | |
| B | | | | |
| C | | | | |
| D | | | | |

Run from the Edition 2 directory. Windows users with the Python 3.13 launcher can substitute `py -3.13` for `python3`.

```bash
python3 metadata-incident.py
```

The output columns are case, quorum evidence, partition leadership and requested state.

```text
A | NO MAJORITY | LEADER PRESENT | UNVERIFIED
B | COMMIT OBSERVED | LEADER ABSENT | MATCH
C | COMMIT OBSERVED | LEADER PRESENT | MATCH
D | PROGRESS UNKNOWN | LEADER UNKNOWN | UNVERIFIED
```

The worksheet evaluates supplied observations. It does not infer connectivity from CLI errors, parse Kafka output or authorize recovery. A commit observed in an interval establishes some metadata progress. Identifying the requested topic still requires a separate check.

Try two additional cases.

```bash
python3 metadata-incident.py mixed
python3 metadata-incident.py conflict
```

The mixed case has both majority loss and an unavailable partition leader. The conflict case claims continuous majority loss and a newly committed metadata change in the same interval. Recheck cluster identity, time alignment, measurement freshness and the distinction between a new commit and a late observation of an earlier commit.

## 5. Compare your response with the answer key · 20 minutes

### A · Restore voter communication

A candidate can collect only its own vote. Two are required. The successful orders acknowledgement is consistent with continued service from an existing partition leader. It cannot confirm a new topic.

Restore communication among a majority of the original voters while preserving their metadata. Verify stable leadership, replication and committed progress. Then reconcile the original request against the correct cluster. If the intended topic already exists, verify its identity and configuration. If it remains absent, confirm the prior request is resolved before the deployment owner considers a controlled retry.

### B · Recover the affected partition

The watermark increased by eight metadata positions. Other changes could account for that movement. The topic ID and configuration evidence establish the requested state. Partition 1 still lacks a leader. The aggregate offline count supports the diagnosis, while the partition description identifies the affected object.

The broker and infrastructure owners should investigate connectivity, storage and process health for 204–206. Restore eligible replicas using the established recovery procedure. Restarting the active controller cannot make unreachable replicas healthy. Avoid forcing an out-of-sync replica into leadership to clear the alarm.

Before closing, verify a leader for partition 1, expected ISR recovery and successful approved application checks on that partition. A successful write to partition 0 would miss the failure.

### C · Correct the readiness check

Delayed propagation is consistent with the first failed check. Without the original error and broker evidence, that observation alone cannot rule out a temporary client or authorization failure. The later observation confirms the expected identity and settings. Do not issue another create request.

Replace the single immediate check with bounded polling, a delay between attempts and a deadline based on the deployment’s requirements. Verify identity, configuration and partition readiness separately. Acknowledgement on partition 1 tests that path only. Check every partition required by the rollout. An existing topic with a different identity or unexpected configuration warrants investigation. Choose the deadline using measured deployment times.

### D · Preserve uncertainty

First verify the endpoint, credentials and expected cluster identity against the current inventory. Next repeat the read-only checks from another authorized location or obtain timestamped controller and broker telemetry. Establish whether the client failed to connect, authenticate or finish a request before assigning a cause.

Neither a historical screenshot nor a single timeout establishes current voter connectivity. Keep the incident open with a named evidence owner.

### Handoff exercise

Write three sentences for the incident lead. Include a confirmed observation, an unresolved question and the next owner. Here is one example for cluster B.

> The requested receipts-v2 topic exists with the expected configuration, but partition 1 has no leader. Brokers 204–206 are unreachable, and the cause of that loss of connectivity is still under investigation. The infrastructure team will restore broker access, then the application team will verify processing on partition 1 before resuming the rollout.

## 6. Score the assessment · 10 minutes

Award one point for each criterion demonstrated.

| Area | First point | Second point |
|---|---|---|
| A | Calculates the missing majority | Separates existing traffic from the new request |
| B | Identifies the leaderless partition | Specifies a partition-specific recovery check |
| C | Explains delayed visibility | Designs a bounded readiness check without blind recreation |
| D | Keeps unknown observations explicit | Requests current evidence from a verified target |
| Handoff | Names an owner and unresolved question | Defines the evidence needed to resume safely |

Aim for **8/10**. Rework any answer that treats an unknown outcome as permission to retry, deletes metadata or recommends a controller restart without checking quorum health. This capstone assesses incident reasoning. The offline worksheet does not establish live operational readiness.

## Primary references

- [Apache Kafka 4.1 · KRaft majority requirements and inspection](https://kafka.apache.org/41/operations/kraft/)
- [Apache Kafka 4.1 · Topic descriptions and partition fields](https://kafka.apache.org/41/getting-started/quickstart/)
- [Apache Kafka 4.1 · Admin API and delayed topic visibility](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/admin/Admin.html)
- [Apache Kafka 4.1 · Controller monitoring and offline partitions](https://kafka.apache.org/41/operations/monitoring/)
- [Confluent Platform · Existing traffic during controller quorum loss](https://docs.confluent.io/platform/current/kafka-metadata/kraft.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 037, Reconciliation and resource ownership](037-reconciliation-and-resource-ownership.md)
