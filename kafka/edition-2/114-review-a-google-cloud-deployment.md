# Chapter 114 — Review a Google Cloud deployment

[Previous · 113](113-cloud-monitoring-capacity-and-cost.md) · [Master contents](MASTER-TOC.md#part-19) · Part 19 · Google Cloud and managed Kafka

**60 minutes** · Part 19 practical assessment · [Python 3.11+ offline drill](gcp-review.py) · No Google Cloud account required

## 1. Take the change request · 5 minutes

The orders team wants to repeat a peak-load test on a private Google Cloud Managed Service for Apache Kafka cluster. Its dashboard runs on GKE. The release lead needs three things before signing off on the rehearsal.

1. A timed incident response with owners and stop conditions.
2. A partition-level assessment of losing each zone.
3. Evidence that temporary resources are gone and shared resources remain available after the exercise.

Prepare one page covering those three items. Mark the evidence as simulated, observed or pending. This exercise uses fictional observations throughout. Do not interrupt a real zone or delete cloud resources.

| Input | Rehearsal record |
|---|---|
| Capacity | Six vCPUs, 24 GiB RAM, three brokers in three zones |
| Topic | Twelve partitions, three replicas each, minimum ISR two, producer acks=all |
| Placement | One replica per partition per zone, verified in the fictional inventory |
| Objective | Oldest unprocessed order no older than 30 seconds, replay finished within one hour |
| Change | Increase to nine vCPUs and 36 GiB. Four vCPUs are already allocated elsewhere against a regional quota of twelve. |

## 2. Run the incident drill · 15 minutes

Read the observations in sequence. After each entry, write down what you know, what you still need and who owns the next check.

| UTC | Observation | Decision to make |
|---|---|---|
| 10:00 | Replay starts. All twelve partitions have full ISR. | Which client and broker measurements establish the baseline? |
| 10:05 | Broker 1 reaches 90% CPU while cluster CPU averages 53.3%. The oldest unprocessed order is 67 seconds old. | What should the replay owner do before requesting more compute? |
| 10:07 | Partition 4 has in-sync replicas in A and B. Its replica in C has fallen behind. All partitions still have leaders. | Should the team continue the disruptive portion of the test? |
| 10:10 | One dashboard pod reaches bootstrap but times out connecting to the new leader. A second pod can fetch from it. | Which evidence separates a client path issue from an access denial? |

Record both the measurement time and when each sample became visible. Use the application timer for the 30-second decision. Compare group `offset_lag` with follower `consumer_lag` when investigating the delay. A three-zone broker inventory alone cannot establish replica placement or current ISR.

Use the following review prompts. The observations could have different causes.

- [109 · Ownership](109-gke-with-strimzi-and-managed-service-for-apache-kafka.md) — Assign the managed cluster investigation and the application investigation separately. Identify who can stop the load generator.
- [110 · Network paths](110-gke-placement-and-networking.md) — Compare the same advertised broker endpoint from both client locations. Record DNS, TCP, TLS and Kafka operation results.
- [111 · Permissions](111-iam-tls-and-kafka-permissions.md) — Check the effective identity and group access if an authenticated request receives a denial. A timeout alone cannot justify a broader role.
- [112 · Provisioning](112-managed-provisioning-and-client-compatibility.md) — Confirm the exact client build, subnet address budget, group restart behavior and replacement for any direct broker JMX dependency.
- [113 · Capacity](113-cloud-monitoring-capacity-and-cost.md) — Calculate the quota gap. Estimate the monthly compute difference using 720 hours and a fictional USD 0.10 per DCU-hour.

**Stop rule.** Pause the discretionary disruption if any partition loses full ISR. Protect live orders first. If reducing replay traffic threatens the one-hour deadline, report that conflict and record a failed rehearsal. Do not silently extend the objective.

## 3. Analyze one zone loss at a time · 15 minutes

At 10:07 every partition except 4 has in-sync replicas in A, B and C. Partition 4 has only A and B. For each zone, remove that zone from the original snapshot and count the remaining in-sync replicas. Start each trial from the same snapshot.

Write the affected partition IDs before running the script. Then repeat the calculation after C catches up. Assume ordinary leader-based replication, no additional failures and no further catch-up during each trial.

Save [gcp-review.py](gcp-review.py) and run it from its directory. It uses only the Python standard library.

```bash
python3 gcp-review.py
```

Expected output

```text
loss A: before=[4] restored=[]
loss B: before=[4] restored=[]
loss C: before=[] restored=[]
UNKNOWN inventory
HOLD operation
HOLD remaining test-grant
ESCALATE shared resource missing
REVIEW evidence
PASS 288 zone combinations and 5 cleanup scenarios
```

A list shows partitions that would fall below the minimum ISR. An empty list means the count meets the threshold under the model. It cannot establish leader election, controller quorum, client reachability, write latency or downstream delivery.

| Unavailable zone | Partition 4 survivors before repair | After repair |
|---|---|---|
| A | B only | B and C |
| B | A only | A and C |
| C | A and B | A and B |

Losing C removes a replica already outside the ISR. A and B still meet the minimum but have no remaining margin. Even this successful threshold calculation leaves the original degradation unresolved.

The script varies the affected partition across twelve choices, its in-sync membership across eight subsets and the unavailable zone across three choices. That makes 288 combinations. A separate test checks whether both surviving zones were in sync. The fixture assumes exactly one replica per zone. Rebuild the model from broker-level assignments for a different topology.

**Challenge.** Change the degraded set for partition 4 from AB to AC in a scratch copy. Predict which losses now put writes at risk. Update the corresponding expected pair in the first assertion and rerun. Explain why the risk follows ISR membership even when the replication factor stays at three.

## 4. Audit the cleanup evidence · 15 minutes

A temporary cluster, a replay job and a test-only access grant were approved for this exercise. The VPC and subnet are shared with another team. The following table is a **simulated closeout record**. A real record needs full resource identifiers, project, location, change owner, UTC timestamps and links to sanitized evidence.

| Tracked item | Intended end state | Evidence received |
|---|---|---|
| lab-cluster | Absent | Deletion operation succeeded and a fresh cluster inventory confirms absence |
| replay-job | Absent | Job inventory and schedule review show no remaining execution |
| test-grant | Absent | An effective access review still shows the temporary binding |
| shared-vpc | Preserved | Original network identity still present |
| shared-subnet | Preserved | Original subnet identity still present |

**Question.** Can the reviewer close the change? Match the table to the script output. Decide what to do if the inventory query failed instead.

For an authorized live rehearsal, stop scheduled work, preserve approved evidence and confirm that the lab holds no required data before any teardown. Google documents managed cluster deletion as irreversible. It erases stored data and can return an asynchronous operation. Record the final operation result and independently verify the intended resource's absence with sufficient read permissions.

Have the access owner review the exact temporary binding and any inherited permissions. If testing Kafka ACLs, consider the effect of removing the last applicable ACL on a resource. Verify shared dependencies and investigate unexpected changes. Review residual costs after billing data arrives.

A misspelled grant such as `test-grnat` also returns UNKNOWN. Match the approved inventory to the actual resource identifiers, resolve discrepancies and collect a fresh snapshot before concluding that access was removed.

The script compares short labels for five tracked objects. It cannot detect unrelated resources or verify actual permissions. Presence alone cannot prove shared services are available. Repeat a permitted connectivity check from the dependent workload and compare it with the baseline. A missing shared object triggers escalation. A missing inventory yields UNKNOWN. A successful deletion with a remaining test grant still yields HOLD. Even REVIEW requires a person to examine the evidence.

## 5. Submit the decision · 10 minutes

### Worked handoff

> Hold the next disruptive test. The dashboard exceeded its freshness objective by 37 seconds, and partition 4 would drop below minimum ISR if either A or B became unavailable. The application owner will control replay load and verify order delivery. The cloud platform team will investigate replica recovery and compare both client paths to the new leader. Reconsider the test after all twelve partitions have full ISR, all leaders are reachable and the sink reconciles.

The proposed resize needs 9 + 4 = 13 regional vCPUs, one above the sample quota. At four GiB of RAM per vCPU the cluster would move from six to nine DCUs. The fictional compute increase is 3 × 720 × USD 0.10 = **USD 216 per month**. The quota explains the resize obstacle. It does not identify the cause of the slowdown.

The cleanup record matches **HOLD remaining test-grant**. Keep closeout open until the owner supplies a fresh access review. If the temporary cluster has already been removed, any repeat test needs a newly approved environment. The incident record and cleanup record describe separate stages.

### Score the review

Award two points for a supported decision with a named owner, one for an incomplete explanation and zero for an omission.

| Area | Full-credit evidence |
|---|---|
| Incident response | Timed observations, stop condition and safe next measurement |
| Connectivity | A comparison of the failing and working paths without unnecessary access changes |
| Zone failure | All three independent cases before and after replica recovery |
| Capacity | Correct quota gap, compute delta and workload retest criteria |
| Cleanup | Final operation status, verified inventory, outstanding grant and protected shared resources |

For the final project, carry forward a named owner for each unresolved risk and the evidence needed to close it.

**Lab observation.** With one replica in each of three logical zones, stopping broker C left all twelve partitions with two in-sync replicas. Applying the loss model to that measured state identified twelve partitions at risk for loss of A or B. Restoring C reduced each count to zero. The test did not remove a physical zone.

### Primary references

- [Google Cloud — Broker allocation across zones](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/brokers)
- [Apache Kafka — Minimum in-sync replicas](https://kafka.apache.org/41/configuration/topic-configs/)
- [Google Cloud — Broker and consumer monitoring](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/monitor-cluster)
- [Google Cloud — Kafka ACL defaults](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/access-control-kafka-acls)
- [Google Cloud — Cluster deletion and operation tracking](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/delete-cluster)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 115, Business requirements and architecture decisions](115-business-requirements-and-architecture-decisions.md)
