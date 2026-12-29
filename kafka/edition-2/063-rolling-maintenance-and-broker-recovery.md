# Chapter 063 — Rolling maintenance and broker recovery

[Previous · 062](062-topic-and-consumer-group-administration.md) · [Master contents](MASTER-TOC.md#part-11) · Part 11 · Administration and maintenance

**60 minutes** · [Recovery observations](broker-recovery.csv) · [Python 3.11+ reviewer](recovery-review.py) · No live restart required

## 1. Decide whether to restart the next broker · 5 minutes

Broker 10 has restarted after maintenance. The service manager reports it running and Kafka lists it as active. The operator is ready to stop broker 11. One partition still lists only 11 and 12 as in sync.

**What happens to writes if broker 11 stops now?**

A rolling restart takes one broker out of service, returns it to a verified state and repeats that process for the next broker. This exercise focuses on the decision between two restarts. A running process is the first recovery signal. Replica membership and client outcomes determine whether work can continue.

## 2. Plan the maintenance sequence · 15 minutes

The synthetic Kafka 4.1.2 lab has three broker-only nodes, IDs 10, 11 and 12, in separate zones. Three dedicated KRaft controllers remain outside the maintenance scope. A controller quorum manages metadata. The **in-sync replica set (ISR)** belongs to an individual topic partition. Healthy controllers alone cannot guarantee that the partition has enough replicas to accept writes.

Two orders partitions have replication factor three, `min.insync.replicas=2` and producers using `acks=all`. Each partition starts with all three brokers in sync. Assume other topics, including internal topics, have passed separate checks. In a live review, inventory every affected replica and its effective minimum ISR.

| Partition | Leader before maintenance | Assigned replicas | ISR before maintenance | ISR if 10 stops cleanly and peers stay healthy |
|---|---:|---|---|---|
| orders-0 | 10 | 10, 11, 12 | 10, 11, 12 | 11, 12 |
| orders-1 | 12 | 12, 10, 11 | 12, 10, 11 | 12, 11 |

A graceful shutdown gives Kafka an opportunity to transfer leadership to eligible replicas. Confirm the resulting leaders. The first partition needs another leader. The second can retain its leader. Client metadata refresh and retries can still cause delays.

For each affected partition, remove the proposed broker ID from the **current** ISR on paper. Count the remaining members. With two in sync, both must acknowledge an all-acks write. With only one, the minimum is no longer met. Never infer the remaining set from the assigned replica list alone. If the partition lacks a leader, stop the maintenance sequence even when the last reported ISR looks sufficient. See the [leaderless partition example](068-broker-quorum-and-storage-failures.md).

### Prepare a change record

| Owner | Evidence before the first restart |
|---|---|
| Change lead | Approved target IDs, order, maintenance deadline, stop conditions and recovery owner |
| Kafka operator | Cluster identity, current leaders, healthy quorum, complete ISR, no offline partitions and no overlapping reassignment |
| Infrastructure owner | Correct data mounts and identities, spare CPU, disk and network capacity on survivors, reviewed previous configuration |
| Application owner | Baseline acknowledgement latency, error rate, test write and destination receipt, consumer backlog |
| Monitoring owner | Fresh observations for every expected target and an independent client signal |

Review [configuration ownership](061-configuration-sources-and-dynamic-changes.md). Use the platform’s supported graceful lifecycle procedure. In Strimzi 1.0.1, use the Cluster Operator’s documented rolling update path and verify its scope. Avoid starting a second rollout through another tool. A Kubernetes worker drain also requires the placement and eviction checks in [Chapter 042](042-review-a-maintenance-window.md).

### Read-only preflight

From the Kafka 4.1 distribution directory in an authorized lab, supply the verified broker endpoint and protected reviewer properties file. Save timestamped, sanitized output for comparison after recovery.

```bash
connection=(--bootstrap-server "${LAB_BOOTSTRAP:?set lab endpoint}"
            --command-config "${REVIEWER_CONFIG:?set client file}") &&
bin/kafka-metadata-quorum.sh "${connection[@]}" describe --status &&
bin/kafka-metadata-quorum.sh "${connection[@]}" describe --replication &&
bin/kafka-topics.sh "${connection[@]}" --describe --topic orders &&
bin/kafka-topics.sh "${connection[@]}" --describe --under-replicated-partitions &&
bin/kafka-topics.sh "${connection[@]}" --describe --unavailable-partitions
```

Confirm the expected quorum leader, voters and follower progress. Check topic IDs, partition leaders, replicas and ISR. Verify the command succeeded and the account can see the intended resources. Empty filtered output with incomplete permissions cannot establish cluster health. Inspect effective topic and broker settings separately. No command above restarts a broker.

## 3. Replay the first broker’s return · 20 minutes

### A. Define the decision rules

The exercise starts immediately after broker 10 stops. Brokers 11 and 12 must stay active and in sync on both sampled partitions. The approved sequence is 10, then 11, then 12. Refresh the evidence before each step.

| State | Action |
|---|---|
| CATCH UP | Wait for broker 10 to become active and rejoin both ISRs. Keep 11 and 12 online. |
| CLIENT HOLD | Pause if producer p99 exceeds 50 ms or a synthetic write and receipt probe fails. Investigate the application path. |
| UNKNOWN | Treat incomplete monitoring as a break in the observation period. Restore visibility. |
| ESCALATE | Stop the planned rollout for an offline partition, failed quorum check or unexpected loss of a surviving broker or replica. Require incident review. |
| WATCH | All three brokers are active, both ISRs are complete, client checks pass and telemetry is fresh. Start measuring stability. |
| REVIEW | Two full minutes of qualifying evidence have elapsed. Recheck the wider cluster and maintenance window before authorizing the next step. |

The 50 ms limit and two-minute watch are exercise choices. A real change needs limits based on its service objectives, monitoring resolution and known recovery time. A confirmed incident stays escalated for the rest of this replay even if later rows look healthy.

### B. Interpret the evidence

Read [broker-recovery.csv](broker-recovery.csv) in order. Each minute is a checkpoint. The lab assumes continuous monitoring between rows unless `telemetry_ok` is zero. A zero in that field makes the interval unsuitable for proving stability. For this fixture, the supplied membership lists are confirmed observations even during a wider telemetry gap. A confirmed loss of 11 or 12 from either ISR still triggers escalation. If ISR membership includes an inactive broker, repeat the snapshots before relying on them. Never encode an unavailable membership list as a confirmed empty set. The worksheet rejects blank lists. Collect fresh evidence before resuming the watch.

| Minute | Observation | Question |
|---:|---|---|
| 0 | Only 11 and 12 are active. Both partitions have two in-sync replicas. | Can the remaining replicas still accept all-acks writes? |
| 1 | Broker 10 is active. Both ISRs still contain only 11 and 12. | What has recovered so far? |
| 2 | P0 has all three replicas in sync. P1 still has only 11 and 12. | Which partition would fail the next safety check? |
| 3 | Both ISRs are complete. Producer p99 is 63 ms. | Which service condition is outside the limit? |
| 4 | Producer p99 falls to 45 ms. All checks pass. | When could the next review occur if health persists? |
| 5 | A monitoring interval is incomplete. | Can the first watch continue? |
| 6–8 | All checks pass again. | When have two full minutes elapsed? |

The `active` field lists broker IDs. The two ISR columns list members separated by spaces. `offline` counts offline partitions. `quorum_ok` summarizes an independent controller review. `probe_ok` records the outcome of a unique synthetic order verified at the destination. The reviewer consumes these observations as supplied.

### C. Run the offline check

Save [recovery-review.py](recovery-review.py) and [broker-recovery.csv](broker-recovery.csv) together. Run the script from that directory.

```bash
python3 recovery-review.py
```

```text
+0 min | CATCH UP
+1 min | CATCH UP
+2 min | CATCH UP
+3 min | CLIENT HOLD
+4 min | WATCH
+5 min | UNKNOWN
+6 min | WATCH
+7 min | WATCH
+8 min | REVIEW
```

**Worked answer.** At minute 2, stopping 11 would leave P0 with 10 and 12 in sync. P1 would have only 12. Hold the restart even though every broker process is active. At minute 3 the replication check passes but the client target fails. The first recovery watch begins at minute 4. The gap at minute 5 invalidates it. A new watch runs from minute 6 through minute 8.

At minute 8, stopping 11 would leave 10 and 12 in both observed ISRs. The model now permits a human review. It cannot check unlisted partitions, probe authenticity, physical storage, remaining change time or platform ownership.

**Change one field at a time in a disposable copy.** Restore the baseline before each test.

1. Set `telemetry_ok` to 1 at minute 5. The first REVIEW moves to minute 6.
2. Set `offline` to 1 at minute 5. ESCALATE persists through minute 8.
3. Set `probe_ok` to 0 at minute 8. The final decision becomes CLIENT HOLD.
4. Change `p1_isr` to `10 12` at minute 5. The confirmed loss of 11 triggers ESCALATE despite the monitoring gap. Later healthy rows cannot clear it.

## 4. Recover a broker that falls behind · 10 minutes

| Observation | First investigation | Recovery decision |
|---|---|---|
| Broker fails to start | Inspect startup logs, effective configuration, node identity, cluster ID, disk mount and permissions. | Keep other brokers online. Restore the reviewed prior configuration if the change caused startup failure and rollback is compatible. |
| Broker starts but does not register | Check controller reachability, authentication, advertised endpoints and registration errors. | Hold further changes until the expected broker identity is active. |
| Broker is active but replicas stay outside ISR | Compare replica fetch progress, source load, disk write latency, replication quotas and incoming writes. | Estimate whether catch-up is converging. Escalate if progress stalls or the approved window is at risk. |
| Replication recovers but clients fail | Check leader changes, advertised endpoints, retries, errors and downstream receipts. | Restore service health before another interruption. |

**Catch-up estimate.** A returning replica set has 48 GiB remaining. It receives 96 MiB/s while 32 MiB/s of new writes arrive for that set. The net rate is 64 MiB/s. At constant rates the estimate is 48 × 1,024 ÷ 64 = 768 seconds, or **12 minutes 48 seconds**. With only ten minutes left, defer the next restart. This estimate excludes verification time. See [Chapter 053](053-storage-forecasting-and-cloud-cost.md).

Do not reformat storage, delete a claim, force an unclean election or reduce minimum ISR to make the maintenance checks pass. Unexpected identity or missing disk data requires the broker recovery owner. Preserve evidence and determine whether replacement or restoration is needed.

## 5. Complete the sequence and hand off · 10 minutes

1. After broker 10 recovers, check the [broker and controller dashboard](056-broker-and-controller-dashboards.md), verify direct partition evidence and obtain client confirmation. Recalculate the remaining window.
2. If approved, use the supported maintenance procedure for broker 11 alone. The required survivors are now 10 and 12. Repeat the recovery checks from the beginning. The supplied script is specific to the first restart.
3. Before broker 12, verify 10 and 11 can carry the affected partitions. After the final return, confirm the expected identities, configuration revision, full replication, acceptable leader distribution, client delivery and declining backlog.
4. Record any deferred broker, elapsed recovery time, unresolved service impact and next owner. Remove disposable practice copies. The worksheet makes no cluster changes.

**Example update at minute 2**

> Broker 10 has registered and rejoined the ISR for orders-0. Orders-1 still depends on brokers 11 and 12. Restarting 11 now would leave that partition below minimum ISR. The rollout is paused while Kafka operations verifies catch-up and the application owner monitors delivery.

**Knowledge check**

1. Why might the under-replicated partition count rise during a planned restart?
2. Is a successful client write enough to authorize the next stop?
3. Can this exercise be used unchanged for nodes that also host controller voters?

**Answers**

1. The stopped broker can leave the ISR while the partition remains available through its other replicas.
2. No. One write tests one route. Verify the affected partition set, controller health, client outcomes and stability period.
3. No. Combined nodes also remove a voter during the stop. Assess quorum membership, majority and controller progress for each step.

**Deliverable.** Submit the projected ISR at minutes 2 and 8, the earliest review time, a catch-up estimate and a handoff for a stalled broker.

## Primary references and validation

The Linux reviewer passed 1,296 health combinations, 54 malformed observations and three fault exercises. In the six-process rehearsal, brokers 10, 11 and 12 restarted in sequence. Both orders partitions recovered all three in-sync replicas before the next restart. A consumer read back all six records acknowledged during the outages. The lab used one host and did not test zone failure or application latency.

- [Kafka 4.1 · Graceful shutdown](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Kafka 4.1 · Replication and availability metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Kafka 4.1 · Minimum ISR and acknowledgements](https://kafka.apache.org/41/configuration/topic-configs/)
- [Kafka 4.1 · Metadata quorum inspection](https://kafka.apache.org/41/operations/kraft/)
- [Strimzi 1.0.1 · Manual rolling updates](https://strimzi.io/docs/operators/1.0.1/deploying)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 064, Version upgrades and feature levels](064-version-upgrades-and-feature-levels.md)
