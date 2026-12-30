# Chapter 065 — Backup scope and restore rehearsal

[Previous · 064](064-version-upgrades-and-feature-levels.md) · [Master contents](MASTER-TOC.md#part-11) · Part 11 · Administration and maintenance

**60 minutes** · [Python 3.11+ rehearsal](restore-rehearsal.py) · No Kafka installation required

## 1. What must survive? · 5 minutes

An operator accidentally deletes the orders topic. The brokers are healthy. A colleague recreates the topic and a replay job reports four records restored. The support team still sees an active order that the customer cancelled.

**Would you reopen order processing?** First establish which four events came back, how the restored topic handles them and whether processing them again could send a second payment or shipment.

Kafka keeps replicas of a partition on different brokers to tolerate failures. A successful topic deletion affects the topic across the cluster. A replica follows the cluster's current state. For this scenario you need an independently retained copy from before the deletion, or an authoritative upstream history that can reproduce those events.

By the end of this lesson you will be able to define a recovery boundary, check configuration and records separately, and explain what evidence is still missing before a service can reopen.

## 2. Define the recovery boundary · 15 minutes

Start with the service owner. Ask which business action must work again, how much recent work can be lost and how long the service can be unavailable.

| Item | Capture before the incident | Evidence to collect during recovery |
| --- | --- | --- |
| Topic definition | Source cluster ID, topic ID, topic name, partition count, replication factor, explicit overrides and effective defaults | Describe the target and compare settings, assignments and replica health |
| Event history | Partition, source position, key, payload, headers, timestamp, schema identity and a stable event ID where available | Verify coverage per partition, content, ordering and business outcomes |
| Consumers | Group IDs, committed positions, processing checkpoints and downstream acknowledgements | Map source progress to the recovered stream and reconcile external effects |
| Dependencies | Schema versions, connector definitions, application versions, permissions and secret references | Confirm decoding, authorized access and safe sink destinations |
| Platform | Deployment manifests, operator versions, storage layout and identity recovery procedures | Verify the supported recovery procedure for the actual deployment |

KRaft controllers keep cluster metadata. A controller metadata snapshot alone cannot supply the order records stored on brokers. Rebuilding a logical topic from an export also leaves cluster identity, internal topics and transaction state outside the exercise. For a full cluster loss, use the recovery procedure supported by your platform and storage system. Avoid copying arbitrary live log directories into a new cluster.

**Record the recovery point per partition.** Define the boundary as an exclusive upper offset so two teams interpret it the same way. In this synthetic export the approved source manifest lists every expected event in each interval.

| Partition | Source interval | Expected source offsets | Expected event IDs |
| --- | --- | --- | --- |
| 0 | [70, 73) | 70, 72 | e1, e2 |
| 1 | [15, 17) | 15, 16 | e3, e4 |

Offset 71 is absent from the approved sample. Kafka offsets can have gaps. Subtracting the boundaries would predict five records across both partitions, while the manifest lists four. In a real incident, investigate any unexplained gap using independent evidence. A manifest made from an already incomplete export cannot establish completeness on its own.

For a production plan, retain the manifest and export under separate protection from the source, test access with the recovery identity, and establish a consistent cut across dependent systems. Document the visibility rules for transactional records. A pair of partition offsets alone cannot establish business consistency across services.

## 3. Restore configuration, then records · 20 minutes

Download [restore-rehearsal.py](restore-rehearsal.py). It uses the Python standard library and creates fresh temporary backup and target directories for each run. It removes them on exit. All data is synthetic. The expected values are embedded in the script so you can examine the comparison directly.

Run from the directory containing the script. On Windows, substitute `py -3.11` for `python3` if using the Python launcher with 3.11 installed.

```bash
python3 restore-rehearsal.py
```

Expected output

```text
CONFIG PASS | DATA PASS | 4 events across 2 partitions
```

### Stage A — Restore the topic definition

Find `TOPIC` in the script. The exercise uses two partitions, a replication factor of three, the delete cleanup policy and a retention interval of 86,400,000 milliseconds (24 hours). Kafka applies time-based deletion to eligible log segments. Other limits, including size-based retention, can shorten the available history.

The script reads the saved topic definition, writes the target file and reads it back. It compares the parsed configuration with the expected definition. If the comparison fails, the script stops before writing target events.

Try a retention error.

```bash
python3 restore-rehearsal.py --fault config
```

Expect `CONFIG FAIL | DATA SKIPPED` and exit code 1. The target would keep a one-hour time setting instead of the planned 24 hours. Even if every record could be loaded now, the service might lose the replay window it needs later.

On a real target, also inspect inherited broker defaults and verify that at least three eligible brokers exist for the requested replication factor. This file comparison cannot measure replica placement or availability.

### Stage B — Restore and read back the sample

Find `EVENTS`. Partition 0 contains order A, created and then paid. Partition 1 contains order B, created and then cancelled. The script compares the full ordered list within each partition. It ignores JSON object member order, rejects repeated member names and preserves list order. For example, a second `value` field could otherwise hide a conflicting status during parsing. There is no global ordering assertion across the two partitions.

A recreated topic can have the same name and a different topic ID. Record both source and destination identities. A source offset here is a label in the exported evidence. When replaying with a producer, Kafka assigns offsets on the target. Preserve a mapping or a stable event identity for reconciliation. Copying the original group's committed offset to a newly populated topic can skip work or repeat effects.

**Check the export before replay.** Comparing a restored topic only with the file used to populate it can miss a changed or truncated export. The Kafka lab retains the source cluster ID and topic ID in memory, separately from the export. Before creating the target topic it rejects a mismatch in either ID, checks the definition and ordered events against the original exercise fixtures and requires a different target cluster. It then verifies that the new topic ID differs before writing records. It keeps source offsets intact when calculating expected target offsets. In a real rehearsal, retain an independently approved inventory from the same recovery point and verify source identity separately. The fixture check cannot authenticate an archive.

## 4. Break the restore · 10 minutes

Run each command separately. Each fault should produce `CONFIG PASS | DATA FAIL` and exit code 1. A failed check is the intended outcome for these cases.

```bash
python3 restore-rehearsal.py --fault missing
python3 restore-rehearsal.py --fault duplicate
python3 restore-rehearsal.py --fault order
python3 restore-rehearsal.py --fault value
```

| Fault | What changed | Would a total count detect it? |
| --- | --- | --- |
| missing | Payment e2 disappears | Yes, three remain |
| duplicate | A second e3 replaces cancellation e4 | No, four remain |
| order | Payment precedes creation in partition 0 | No, four remain |
| value | e2 retains its ID but changes from paid to cancelled | No, four remain |

**Resolve the opening incident.** The duplicate case reproduces the symptom. Order B has two creation events and no cancellation. Keep fulfillment paused, compare e4 with the independent source and rebuild the disposable target from verified input. Reconcile what the fulfillment system already did before resuming. Sending a cancellation blindly could create another incorrect side effect.

## 5. Decide whether to reopen · 10 minutes

The **recovery point objective (RPO)** is the tolerated loss of recent data measured in time. The **recovery time objective (RTO)** is the tolerated duration of service disruption. Use the same clock and agree on the start and finish events before a rehearsal.

Assume an RPO of five minutes and an RTO of 30 minutes. In this example the source confirms continuous activity and complete coverage through 09:56 UTC for all required partitions.

| UTC | Evidence |
| --- | --- |
| 09:56 | Last verified consistent recovery point |
| 10:00 | Service becomes unavailable |
| 10:18 | Topic configuration verified |
| 10:24 | Replay finishes |
| 10:34 | Reconciliation succeeds and service resumes |

**Score the exercise.** The potential loss window is four minutes, within the RPO. Service disruption lasts 34 minutes, exceeding the RTO by four minutes. Reporting 24 minutes would omit reconciliation. Track the ten minutes spent on reconciliation and rehearse faster comparisons while retaining the checks.

For a live rehearsal use a separate authorized cluster, distinct credentials and consumer groups, blocked production sinks and a synthetic workload. Capture the target identity, restore source, partition evidence, timing, probe results and named decision owner. Stop if the target is ambiguous or external writes are possible. After sign-off remove only the disposable resources listed in the rehearsal inventory.

**Handoff exercise** — Write one sentence identifying what passed and what remains unproven. A suitable answer for the Python run is “The topic definition and all four synthetic events matched the expected files. Broker recovery, application behavior, downstream safety and recovery times still require a live rehearsal.”

**Lab observation.** In the Kafka rehearsal, a transaction marker occupied offset 71. The harness waited for the log end to reach 72 before sending the next event through another producer. For a real export, use the offsets returned with the records. A successful transaction call alone does not tell a second producer the offset of its next write.

### Primary references

- [Apache Kafka basic operations and replication](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Topic configuration, cleanup and retention](https://kafka.apache.org/41/configuration/topic-configs/)
- [KafkaConsumer offsets and committed positions](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [KRaft metadata and storage](https://kafka.apache.org/41/operations/kraft/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 066, Execute a controlled change](066-execute-a-controlled-change.md)
