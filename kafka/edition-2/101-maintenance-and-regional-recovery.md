# Chapter 101 — Maintenance and regional recovery

[Previous · 100](100-cloudwatch-scaling-and-spend.md) · [Master contents](MASTER-TOC.md#part-17) · Part 17 · AWS and Amazon MSK

**60 minutes** · Professional · [Python 3.11+ offline drill](regional-recovery.py) · No AWS credentials or live changes

## 1. Decide which incident you have · 5 minutes

At 09:00 UTC Amazon MSK starts rolling maintenance on the three Standard brokers from Chapter 100. One broker disconnects. Leadership moves, clients retry and new orders still reach the dashboard within the agreed time.

At 10:00 UTC a separate exercise simulates a primary Region outage. Independent clients lose access, no new order reaches the dashboard and the incident lead activates the regional recovery plan.

In the first case, stay on the primary cluster and watch recovery. In the second, assess whether the standby can safely serve traffic. A single disconnect cannot tell you which response is appropriate. Compare client impact, service events and independent test paths.

## 2. Assign maintenance responsibilities · 10 minutes

AWS patches MSK Provisioned Standard brokers through rolling updates. Kafka can move partition leadership as brokers restart. Your team controls the workload, topic settings and evidence used to judge the result.

| Phase | AWS and Kafka behavior | Customer responsibilities |
|---|---|---|
| Before | AWS manages the broker software maintenance process. | Review notifications, per-broker headroom, leader distribution, client retries and recovery contacts. Verify all expected replicas are in sync. |
| During | MSK restarts one Standard broker at a time. Kafka elects replacement leaders where possible. | Track producer errors, latency, ISR changes, offline partitions, consumer lag and downstream order freshness. Pause competing changes. |
| After | Recovered brokers catch up with their peers. | Verify replica recovery, stable group progress and end-to-end delivery. Escalate persistent impact with the cluster ARN, operation ID and UTC timeline. |

Recall Chapter 097. With three replicas, minimum ISR two and acknowledgments set to all, losing one healthy replica leaves two. If one was already outside the ISR and a different replica goes offline, writes can fail. A low cluster-wide CPU average does not settle that question.

**Decision exercise.** The dashboard is stale, but another consumer reads new orders and the cluster has no offline partitions. Check the affected group's coordinator, permissions, processing and sink. Establish the scope before moving an entire service to another Region.

## 3. Prepare and execute an active-passive drill · 15 minutes

The active Region accepts orders. A second Region has a separate MSK cluster, equivalent capacity and a tested application stack. MSK Replicator copies the twelve-partition `orders` topic asynchronously using identical topic names. The `orders-dashboard` consumer group is included in offset synchronization. Standby consumers for that group remain stopped during normal operation.

**Check the synchronization mode.** A one-way Replicator using legacy offset synchronization cannot translate the group's progress back to the primary automatically. For automatic translation in both directions, verify enhanced offset synchronization on two opposite-direction Replicators using identical topic names. Check that the group passes both filters. A Replicator will not overwrite positions for a group actively consuming on its target. Keep the receiving group stopped until you have checked its starting positions.

Asynchronous replication creates a window in which the primary can acknowledge an order before its copy arrives. Offset translation is approximate because the same record can have different offsets on the two clusters. A resumed consumer can see records again. Use a stable event ID for each transition, with the order ID as its grouping key. Two legitimate updates can share an order ID. Deduplicating on that ID alone could suppress the second update.

### Before the exercise

- The platform owner tests standby DNS, network paths, IAM roles, topic settings and capacity. Verify the target application's database and downstream dependencies independently.
- The data owner checks Replicator health, topic coverage, `MessageLag`, group filters and translated positions. Inspect `ConsumerGroupCount` and `ConsumerGroupOffsetSyncFailure` on both replication paths. Zero data lag alone cannot prove that a group commit was translated. Keep an independently accessible ledger of accepted event IDs, order IDs, source partitions and acceptance times.
- The incident lead defines who can authorize traffic movement. Rehearse **fencing**, a control that prevents old writers from accepting changes after ownership moves. For example, use a single write authority that rejects clients holding an expired ownership token. Test what happens if the old Region returns unexpectedly.

### Planned switch

1. Stop source business producers, drain work to a recorded boundary, commit progress and stop source consumers. Confirm the old writers cannot resume automatically.
2. With source writes quiet, verify that forward replication has caught up. Check current lag readings, partition coverage, boundary IDs and target group positions.
3. Follow the AWS procedure for identical topic names. Establish the reverse replication path for failback, verify its configuration and confirm that the target stack is ready.
4. Authorize the new writer, start the target clients with the approved group and endpoints, then trace synthetic orders through the sink. Keep a record of every transition.

### Unplanned outage

Attempt to stop source clients. A disconnected Region may still accept local writes. If writer ownership is uncertain, hold new writes under this exercise's single-writer rule and escalate. A DNS change alone cannot fence existing connections.

Use the latest independent evidence to bound potential loss. When a source cannot be queried, label gaps explicitly. The incident lead and data owner must decide whether the available evidence meets the agreed recovery policy. Record accepted exceptions. After a switch, reconcile missing or repeated IDs and preserve evidence for failback.

## 4. Measure recovery independently · 20 minutes

The **recovery point objective (RPO)** is the maximum acceptable data loss expressed in time. The **recovery time objective (RTO)** is the maximum acceptable interval from service interruption to restoration. This exercise uses 60 seconds and 15 minutes respectively. These are fictional business targets.

The audit records a complete-through time for each partition. It means that every order accepted through that instant has been verified on the target against the independent ledger. An idle partition needs evidence that there were no additional accepted orders. Its last message timestamp alone cannot establish completeness.

| Evidence | UTC |
|---|---|
| Service interrupted | 10:00:00 |
| Eleven partitions verified through | 10:00:00 |
| Partition 4 verified through | 09:59:15 |
| End-to-end service restored and verified | 10:13:00 |

Use the earliest complete-through time across all twelve partitions. The potential exposure is 45 seconds. The measured interruption is 780 seconds. Both fit the objectives. The 45 seconds describe an interval still at risk. The number of lost orders remains unknown. Reconcile that interval separately.

Save [regional-recovery.py](regional-recovery.py) and run it from its directory.

```bash
python3 regional-recovery.py
```

Expected output

```text
A PASS sample
B HOLD writer control
C HOLD target or group
D HOLD target or group
E UNKNOWN coverage
F UNKNOWN time
G UNKNOWN timeline
H UNKNOWN timeline
I HOLD reconciliation
J MISS RPO
K MISS RTO
L MISS RPO+RTO
PASS 12 scenarios and 9 boundary checks
```

The script evaluates independent retrospective snapshots. It uses simulated readiness flags and three sample sink IDs, each representing one event in this drill. The timestamps are timezone-aware and coverage keys must be integer partition IDs. The three probes do not resolve the exposed interval. It cannot authorize failover or establish that production controls worked.

- **A–D** test the baseline, fencing, target readiness and consumer group evidence.
- **E–H** withhold a decision for missing partition coverage, absent restoration time or inconsistent timestamps.
- **I** catches a duplicate order and a missing order despite a matching total count.
- **J–L** separate a 75-second exposure from a 901-second outage and then combine both failures.

The nine boundary checks pair 59, 60 and 61 seconds of exposure with 899, 900 and 901 seconds of downtime. Exactly meeting either limit is allowed in this exercise.

**Challenge.** In a scratch copy change case J from `sample(75)` to `sample(60)`. The previous expectation should fail. Change its expected result to `PASS sample` and rerun. Explain why the incident still needs an audit of the final minute.

**Recheck a recreated topic.** A topic name can survive deletion and recreation while its offset history changes. AWS documents different handling for legacy and enhanced offset synchronization. Record both topic identities and confirm that the translated group position belongs to the current logs. In the worksheet, set `mapping_verified` to `None` when evidence is missing. Even an on-time recovery then returns `HOLD offset mapping`.

## 5. Plan the return and write the handoff · 10 minutes

**Failback** returns service to the original Region after it has recovered. Treat it as another controlled migration. A healthy primary cluster may be missing every order accepted since the switch.

For the identical-name design, confirm whether reverse replication already exists. If it was absent during an unplanned outage, follow AWS's failback procedure using the secondary as source and the recovered primary as target, with the earliest starting position. Check whether the required history is still retained. Resolve divergent writes and verify boundary IDs before switching back.

Watch reverse `MessageLag` reach zero, fence secondary producers and recheck the final boundary. Record the last secondary-origin event on every partition. AWS’s sequence returns producers before switching consumers. If forward replication carries new primary traffic back to the secondary, those consumers can keep receiving work.

For this bounded drill keep intake paused across the final drain and check the fixed boundary before reopening on the primary. Wait for fresh secondary group `MaxOffsetLag` readings of zero and reconcile the sink against the final boundary. A missing reading is unknown. Stop secondary consumers and verify primary group positions partition by partition before starting primary consumers and transferring producer ownership. If translation is absent or stale, hold the restart until a replay boundary is approved and duplicate handling has been tested. Validate order delivery, restore the intended replication direction and confirm fresh data is reaching the standby. Retire only a temporary reverse path after verification. Keep both paths if the reviewed design relies on continuing bidirectional offset synchronization.

**Write a decision for case J.** Include the objective that failed, the owner and the next action.

> Orders resumed after 13 minutes, within the 15-minute target. Partition 4 is verified only through 09:58:45 UTC. The 75-second exposure exceeds our one-minute limit by 15 seconds. The data owner will reconcile accepted order IDs through 10:00 UTC and report any missing or duplicate effects before we close recovery.

**Historical lab observation.** In an earlier loopback MirrorMaker 2 test, source position 104 translated to 44 on the prefixed target topic. A second group already at 45 stayed there. After the source stopped, the first group read e4 and e5 and committed 46. A later rerun stopped before the replication worker was ready. The earlier offsets illustrate one resume path. Recheck translation, writer fencing, source shutdown and target consumption on a fresh deployment before relying on those results. MSK Replicator and regional recovery times still require independent measurements.

### Primary references

- [AWS — Patching MSK Provisioned brokers](https://docs.aws.amazon.com/msk/latest/developerguide/patching-impact.html)
- [AWS — Active-passive replication](https://docs.aws.amazon.com/msk/latest/developerguide/msk-replicator-active-passive.html) · [Consumer group offset synchronization](https://docs.aws.amazon.com/msk/latest/developerguide/msk-replicator-bidirectional-offset-sync.html)
- [AWS — Planned failover](https://docs.aws.amazon.com/msk/latest/developerguide/msk-replicator-planned-failover.html) · [Unplanned failover](https://docs.aws.amazon.com/msk/latest/developerguide/msk-replicator-unplanned-failover.html) · [Failback](https://docs.aws.amazon.com/msk/latest/developerguide/msk-replicator-failback.html)
- [AWS Well-Architected — Disaster recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/disaster-recovery-dr-objectives.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 102, Review an AWS deployment](102-review-an-aws-deployment.md)
