# Chapter 096 — Recover from a failed release

[Previous · 095](095-ci-policy-checks-and-progressive-delivery.md) · [Master contents](MASTER-TOC.md#part-16) · Part 16 · Automation, Terraform and GitOps

**60 minutes** · Part 16 practical assessment · [Python 3.11+ recovery lab](release-recovery.py) · [Chapter 095 fixture](orders-candidate.json) · Git required

## 1. Take command of the incident · 5 minutes

Assume the storage team resolved Chapter 095's capacity problem and verified the two-day retention window. Weeks later, an older release path bypasses the policy check. The effective `retention.ms` on `orders` falls from 172,800,000 to 3,600,000. A separate on-call handoff was committed after the faulty change. New orders still appear in the dashboard.

The recovery team needs to replay from offset 1,000 on each of twelve partitions. Decide how to restore the approved configuration, preserve the handoff and determine whether the requested history remains available.

Assign an incident lead, a GitOps owner and a data owner. Pause further promotions through the affected path. Capture the target, faulty revision, deployment time, observed topic settings and per-partition offsets while the GitOps owner prepares the correction. Avoid delaying containment for a lengthy audit.

## 2. Revert only the faulty change · 10 minutes

A **revert** creates a new commit that reverses an earlier change. Here the latest commit updates the handoff. Reverting the latest commit would remove the wrong change. Returning the whole repository to its earlier snapshot could also discard unrelated work.

Open [release-recovery.py](release-recovery.py) and inspect `rehearse()`. The lab creates a temporary local repository with four commits.

| Commit | What changes | Retention |
|---|---|---:|
| Approved baseline | Add the orders manifest | 48 hours |
| Faulty release | Change one setting | 1 hour |
| Independent handoff | Add an on-call note | 1 hour |
| Targeted revert | Reverse the faulty commit by its saved ID | 48 hours |

The script runs `git revert --no-edit` with the faulty commit ID. It compares the restored manifest with the baseline, verifies that only the manifest changed in the revert, checks that the handoff is intact and confirms a clean working tree.

In a shared environment, inspect the original diff and all intervening changes. Prepare a reviewed correction on the delivery branch through the authorized incident process. If another change touched the same setting, resolve the intended value with its owner before proceeding. Re-run the policy and capacity checks. Argo CD does not permit application rollback while automated sync is enabled. A reviewed Git correction gives the controller an explicit desired revision.

## 3. Prove that the change reached the service · 15 minutes

**Convergence** means that the relevant systems agree on the approved change. Use a single target and timestamp each observation. Record the Kubernetes resource identity, Kafka cluster identity and topic ID so a recreated topic cannot silently pass as the original.

| Check | Acceptance evidence | Failure response |
|---|---|---|
| Git and Argo CD | Correct revert revision selected, Synced, live KafkaTopic requests 172,800,000 ms | Inspect the rendered diff, destination and sync history |
| Strimzi | Observed generation equals current generation and Ready is true | Inspect conditions and operator events |
| Kafka | Effective retention is 172,800,000 ms on the intended topic | Check the effective config source and operator logs |
| Service | Three consecutive test orders reach the expected sink within the agreed objective | Trace the first failed order and keep the incident open |
| Replay | All twelve ranges include the requested position under the replay reader’s isolation level | Escalate unavailable ranges and verify an independent recovery source |
| Business data | Source and sink IDs and multiplicities agree for the sample | Reconcile missing and duplicate records |

This drill expects historical input on each partition. Require `beginning ≤ 1000 < end`, where the end is exclusive. With read_committed, an open transaction may hold the visible end back. If it is at or below 1,000, hold and inspect the cutoff and transaction state. Even a position inside the range can be a gap. Read and reconcile the actual records before claiming recovery. The three probes are a local exercise rule. During a real recovery, select an observation window that covers normal load and check error rates, latency, lag, replica health and storage headroom. Track current service health and historical recovery separately.

## 4. Run the recovery drill · 20 minutes

Save [release-recovery.py](release-recovery.py) and [orders-candidate.json](orders-candidate.json) together. From that directory run the following commands. The script creates and removes its own temporary repository. It does not push changes, contact a cluster or modify the supplied JSON.

```bash
git --version
python3 --version
python3 release-recovery.py
```

Expected output after the version lines

```text
Git revert verified, handoff preserved
A HOLD desired state
B HOLD desired state
C HOLD desired state
D HOLD operator
E HOLD operator
F HOLD Kafka
G HOLD service
H HOLD incomplete evidence
I ESCALATE p4 [1000,1250)
J HOLD reconciliation
K PASS sampled recovery
L HOLD replay end
M HOLD target identity
```

The Git operations are real. The cluster observations are simulated. A through M are independent scenarios, each starting from the same baseline. The first failed check determines the printed result. Check every partition independently during an incident. A service failure must not delay investigation of a confirmed history gap. A successful script exit means the scenarios behaved as expected.

### Interpret the evidence

- **A–C** cover an old revision, an unsynchronized application and a wrong live value. Check the desired state before investigating broker behavior.
- **D–F** distinguish stale operator status, a current readiness failure and an incorrect effective Kafka value.
- **G–H** demonstrate a failed service probe and incomplete partition coverage. Missing evidence prevents closure.
- **I** shows a healthy current service with an unavailable replay range. Partition 4 begins at 1,250. The requested positions from 1,000 through 1,249 are below that boundary. The difference is 250 offset positions. It does not establish how many business orders are missing.
- **J** has three sink records, the same count as the source. Order 1 occurs twice and order 2 is missing. Comparing counts per ID catches both errors.
- **K** places the earliest offset exactly at 1,000 on partition 4. The boundary check and three sample IDs pass. This cannot prove completeness across the full recovery window.
- **L** has an exclusive end of 1,000 on partition 4. The required historical position is outside the visible interval.

- **M** shows the same topic name with a different Kafka topic ID. Stop before comparing offsets. The three synthetic identifiers represent the KafkaTopic UID, Kafka cluster ID and Kafka topic ID. Collect them independently before and after the release. If an object was recreated, establish a new mapping to the recovery source before proceeding.

**Challenge.** In a scratch copy, change the start in K from 1,000 to 1,001. Predict the result before running it. The test should raise an assertion because the old expectation still says PASS. Update only K's expected result to `ESCALATE p4 [1000,1001)` and rerun. Explain why even this small gap requires investigation.

**Build a partition-by-partition handoff.** Collect both boundaries under the replay reader's isolation level. For the lab's half-open interval, a start of 1,000 includes the requested position, while an end of 1,000 leaves nothing to read there. A missing boundary on even one partition keeps the result open. The worksheet reports the first unavailable range, so inspect the remaining partitions before estimating total exposure.

## 5. Hand off or close · 10 minutes

For case I, preserve the original consumer positions. Do not reset offsets just to clear the alert. Identify affected consumers and reconcile the requested interval against an authoritative source. If records are missing, validate a replay in isolation, check duplicate handling and obtain owner approval before writing to a shared sink. Restoring the retention setting cannot recreate deleted segments.

A handoff for the incident channel could read as follows.

> The two-day setting is effective again and all three current-order probes passed. Historical recovery remains open. Partition 4 starts at offset 1,250, while replay requires 1,000. The data owner is comparing source IDs against the sink and checking archive coverage. We will update the incident in 15 minutes.

### Assessment

Award one point for each demonstrated outcome.

1. Identify the faulty commit and show that the independent handoff survived.
2. Verify the revision, live manifest, operator status and effective Kafka setting.
3. Explain why healthy probes alone cannot clear case I.
4. Calculate the unavailable interval and identify the duplicate and missing IDs in J.
5. Write a decision with an owner, next verification step and update time.

A complete submission includes the script output and a written decision for I and K. For K, limit the claim to the sample. Before resuming the failed release path, require the same manifest policy on that path and verify that the one-hour candidate is rejected.

**Lab observation.** In a separate replay test, all twelve partitions initially covered offsets 900 through 1,499. Reading from 1,000 returned 6,000 distinct records. Moving partition 4’s start to 1,250 forced escalation for the missing interval [1,000, 1,250). The lab deliberately trimmed synthetic records to create the gap. It did not wait for retention expiry.

### Primary references

- [Git — Reverting earlier commits](https://git-scm.com/docs/git-revert)
- [Argo CD — Automated sync and rollback](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Strimzi — Checking topic reconciliation](https://strimzi.io/docs/operators/latest/deploying.html)
- [Apache Kafka — Retention and segment deletion](https://kafka.apache.org/41/configuration/topic-configs/)
- [Apache Kafka — Consumer beginning offsets](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)

Choose one cloud track for the final project. Start with [AWS](097-eks-with-strimzi-and-amazon-msk.md), [Azure](103-aks-with-strimzi-and-azure-event-hubs.md), [Google Cloud](109-gke-with-strimzi-and-managed-service-for-apache-kafka.md). To compare all three, follow the numbered sequence.

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 097, EKS with Strimzi and Amazon MSK](097-eks-with-strimzi-and-amazon-msk.md)
