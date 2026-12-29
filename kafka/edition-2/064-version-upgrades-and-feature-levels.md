# Chapter 064 — Version upgrades and feature levels

[Previous · 063](063-rolling-maintenance-and-broker-recovery.md) · [Master contents](MASTER-TOC.md#part-11) · Part 11 · Administration and maintenance

**60 minutes** · [Python 3.11+ worksheet](upgrade-review.py) · No cluster required

## 1. Can we still go back? · 5 minutes

All six Kafka processes have restarted. Orders are flowing again. The payment consumer now reports errors, and the incident lead asks whether the team can put the old images back. What would you check first?

A **binary version** tells you which software a process runs. A **feature level** tells you which revision of a capability the cluster has enabled. During a rolling upgrade, newer software can run while the cluster continues using an older metadata format. Once the cluster adopts a format the old software cannot read, reverting an image can leave a node unable to start.

By the end of this lesson you will be able to read a compatibility record, distinguish an incomplete rollout from a finalized feature change and name the evidence needed for a downgrade decision.

## 2. Build a compatibility record · 15 minutes

Use a fixed teaching example with three dedicated KRaft controllers (c1–c3) and three brokers (b10–b12). Controllers maintain the cluster metadata log. Brokers store and serve the order records. Strimzi 1.0.1 already manages the cluster. These versions illustrate one documented path. Check the supported releases and fixes for your own environment before selecting a target.

| Layer | Starting evidence | Planned change |
| --- | --- | --- |
| Cluster Operator | Strimzi 1.0.1 supports both releases in its version table | Keep the operator fixed for this exercise |
| Kafka binaries | All six processes run 4.1.2 | Roll to 4.2.0 under operator control |
| Metadata | Desired and observed levels both equal `4.1-IV1` | Hold through the roll, then review `4.2-IV1` separately |
| Other features | Record every finalized level, including `kraft.version`, `group.version` and `transaction.version` where present | Investigate any unexpected change |
| Applications | Record library versions and baseline results for each critical path | Repeat the same probes against the new cluster |

The suffix **IV** identifies an internal version within a Kafka release. Kafka 4.2.0 defines `4.1-IV1` as level 27 and `4.2-IV1` as level 29. A patch number such as the 2 in 4.1.2 does not identify a metadata level.

Read three separate pieces of evidence.

1. **Desired state** comes from the Kafka custom resource. An omitted `metadataVersion` can let Strimzi update metadata automatically. A blank field gives you no assurance that the old level will remain in use. Compare the live custom resource with the rendered change before applying it. If the planned pin is absent from either, stop and verify the current finalized level before proceeding.
2. **Running software** comes from the actual process versions and image identities on every node. Check custom image contents against the release record. A changed specification can coexist with an old pod.
3. **Finalized state** comes from the cluster. A supported maximum describes a capability. The finalized level tells you what is active. Record both, together with the cluster ID and observation time.

Keep consumer protocol migrations separate too. Kafka’s 4.2 upgrade guide warns against migrating classic groups to Streams groups on 4.2.0 because of KAFKA-20254. It identifies 4.2.1 as the fix. The version pair here is a compatibility exercise. Select a supported patched release and matching operator for an actual rollout.

Keep quorum membership changes out of this exercise. In the Kafka 4.1 KRaft guide an absent or zero `kraft.version` indicates a static quorum and level 1 indicates a dynamic quorum. Determine this separately from the metadata level.

## 3. Walk through the change · 20 minutes

### Capture the baseline

The commands below are optional read-only checks for an authorized lab with Kafka tools installed. Run from the Kafka distribution directory. Set `BOOTSTRAP` to the broker endpoints and `CLIENT_CONFIG` to the path of an existing authorized client properties file. Keep credentials out of the change record.

```bash
bin/kafka-features.sh --bootstrap-server "${BOOTSTRAP:?}" --command-config "${CLIENT_CONFIG:?}" describe &&
bin/kafka-metadata-quorum.sh --bootstrap-server "${BOOTSTRAP:?}" --command-config "${CLIENT_CONFIG:?}" describe --status &&
bin/kafka-metadata-quorum.sh --bootstrap-server "${BOOTSTRAP:?}" --command-config "${CLIENT_CONFIG:?}" describe --replication
```

Use the matching Kafka distribution for each phase and record the CLI version. If the feature tool displays `UNKNOWN` followed by a number, preserve that number and use a tool that recognizes the level before deciding. Compare `FinalizedVersionLevel` with the operator’s `status.kafkaMetadataVersion` and desired pin. Confirm the expected cluster ID, elected leader and voter set. Compare successive replication observations for followers falling behind. Check partition leaders, in-sync replicas, offline partitions and application latency using the maintenance checks from Chapter 063. Resolve unexplained degradation before starting.

Record a known order ID in an isolated test stream. Confirm its delivery acknowledgement, downstream processing and committed consumer progress. For transactional workloads include an aborted transaction and verify that a `read_committed` consumer sees only the committed test records. Define acceptable latency, error rate and observation duration with the service owner before the change.

### Separate the two decisions

Review these partial specifications on paper. They omit the rest of the resource and must never replace a complete manifest.

**Starting state** — Confirm the explicit pin matches the actual finalized level. If the actual level differs in either direction, stop and investigate.

```yaml
spec:
  kafka:
    version: "4.1.2"
    metadataVersion: "4.1-IV1"
```

**Binary rollout** — The version field changes while the pin stays in place.

```yaml
spec:
  kafka:
    version: "4.2.0"
    metadataVersion: "4.1-IV1"
```

Let the Cluster Operator manage the rolling update. Watch reconciliation conditions, pod readiness, quorum progress and replica recovery throughout. Avoid a second restart loop or a separate feature command. If recovery stalls, stop further planned changes and follow the operator incident procedure. A running reconciliation may still progress.

Once the roll finishes, reconcile all six running versions with the inventory. Repeat the feature and quorum checks. Test producers, consumers, group rebalances and any stateful stream applications. Check Kafka Connect tasks and MirrorMaker 2 replication where deployed. Include their required version changes and compatibility tests in the plan. A green broker dashboard cannot tell you whether a sink still writes orders.

**Last downgrade review** — With all binaries upgraded and metadata still pinned and observed at `4.1-IV1`, the team can evaluate a rehearsed return to 4.1.2. Verify the old software supports every active feature and data format, confirm operator support and review any new application dependencies. Capture the evidence before authorizing a higher level. If support is uncertain, hold. A saved manifest alone cannot restore a previous metadata log.

**Feature finalization** — After a separate decision, the intended target would be the following.

```yaml
spec:
  kafka:
    version: "4.2.0"
    metadataVersion: "4.2-IV1"
```

Once this change is submitted, treat the transition as in progress until fresh evidence resolves it. When level 29 is active, exclude 4.1.2 from the binary rollback plan. Escalate failures for a supported forward fix or rehearsed recovery. Do not assume a metadata downgrade is available. Repeat the inventory, feature, quorum and application checks before closing the change.

## 4. Classify five observations · 10 minutes

Download [upgrade-review.py](upgrade-review.py) and run it from its directory with `python3 upgrade-review.py` on Linux or `py -3.11 upgrade-review.py` on Windows. The script reads synthetic evidence and makes no network calls.

Before running it, predict which case warrants a finalization discussion.

| Case | Evidence |
| --- | --- |
| A | b12 still runs 4.1.2 |
| B | All nodes upgraded, old level observed, desired pin missing |
| C | All nodes upgraded, old pin confirmed, client evidence incomplete |
| D | All nodes upgraded, old pin confirmed, health, client and recovery checks pass |
| E | All checks pass and the target metadata level is both requested and observed |

```text
A HOLD: binary rollout incomplete
B HOLD: confirm metadata intent and actual level
C HOLD: client evidence incomplete
D REVIEW: finalization decision required
E VERIFY: target metadata active, old binary rollback excluded
```

Only D reaches review. The flags summarize evidence supplied by the operator. The script cannot discover compatibility, verify recovery or authorize a change.

**Fault exercise** — In a local copy, change the last value in case E from `True` to `False`. Predict the result and rerun. Expect `ESCALATE` because the client evidence is incomplete after the target became active. Now remove b12 from the inventory. Expect a `ValueError` because a missing broker leaves the rollout unverified.

## 5. Write the incident handoff · 10 minutes

Return to the payment failure. Suppose all nodes run 4.2.0, the pin and observed level agree at 27 and the payment probe fails. Write a handoff that names the impact, the next owner and the action being held.

> Payment processing failed the post-upgrade probe. All six nodes report 4.2.0. Metadata remains at 4.1-IV1. Hold finalization. The payments owner will compare client errors and committed offsets with the baseline. The Kafka operator will verify all other feature levels and the rehearsed downgrade path before a rollback decision.

**What changes if level 29 is already active?** Remove the old binary option from the handoff. Preserve the evidence and involve the recovery owner. Verify order IDs and downstream effects before replaying any records to avoid duplicate payments.

**What if the requested level is 29 but the last observation was 27?** Obtain fresh cluster and reconciliation state. The earlier observation may predate finalization. Keep independent changes on hold.

**Lab observation.** The single-node Strimzi rehearsal preserved three keyed records through both transitions. Kafka 4.2.0 also printed warnings for the old console consumer flags. In that release, use `--command-property` for client settings and `--formatter-property` for display options. Verify the record rows separately from CLI diagnostics.

### Primary references

- [Kafka 4.1.2 · Feature reporting](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/FeatureCommand.java)
- [Apache Kafka 4.1 upgrade guidance](https://kafka.apache.org/41/getting-started/upgrade/) and [Kafka 4.2 upgrade guidance](https://kafka.apache.org/42/getting-started/upgrade/)
- [Kafka KRaft operations and feature inspection](https://kafka.apache.org/41/operations/kraft/)
- [Kafka 4.2.0 metadata level definitions](https://github.com/apache/kafka/blob/4.2.0/server-common/src/main/java/org/apache/kafka/server/common/MetadataVersion.java)
- [Strimzi 1.0.1 upgrade and downgrade procedures](https://strimzi.io/docs/operators/1.0.1/deploying) and [supported Kafka versions](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/kafka-versions.yaml)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 065, Backup scope and restore rehearsal](065-backup-scope-and-restore-rehearsal.md)
