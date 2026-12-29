# Chapter 097 — EKS with Strimzi and Amazon MSK

[Previous · 096](096-recover-from-a-failed-release.md) · [Master contents](MASTER-TOC.md#part-17) · Part 17 · AWS and Amazon MSK

**60 minutes** · Professional · [Offline Python 3.11+ lab](replica-zones.py) · No AWS account required

## 1. Choose who will operate Kafka · 5 minutes

The orders team already runs its producers and consumers on Amazon Elastic Kubernetes Service (EKS). It needs Kafka for twelve partitions, a two-day replay window and continuous order processing during planned maintenance. The team can support applications around the clock. It has no rotation for diagnosing broker pods, node drains or volume attachment failures.

A teammate asks, “Since our applications run on Kubernetes, should Kafka run there too?”

The applications can stay on EKS with either choice. The decision is where the brokers run and who can repair them at 03:00. By the end, you will recommend a model, assign the first response during an incident and calculate whether one partition can meet its write threshold after a zone failure.

## 2. Draw the operating boundary · 10 minutes

**Amazon EKS with Strimzi.** AWS operates the Kubernetes control plane, including the API servers. In this lesson the worker machines are EC2 instances in EKS managed node groups. Your team deploys Strimzi, a set of Kubernetes operators. Its Cluster Operator watches Kafka resources and manages the corresponding workloads. Your team owns the deployment choices and investigates when those workloads cannot reach the requested state.

**Amazon Managed Streaming for Apache Kafka (MSK).** AWS operates the Kafka broker infrastructure. We use **MSK Provisioned with Standard brokers** throughout this comparison. Your team selects supported capacity and configuration options, arranges client access and verifies application outcomes. The operating details for Express brokers, Serverless and EKS Auto Mode are outside this exercise.

Keep three layers separate. A functioning Kubernetes API says little about whether a Kafka partition has a leader. A functioning broker says little about whether an order reached the sink. Chapter 096's recovery evidence still matters with either service.

## 3. Assign the work before an outage · 15 minutes

The platform team owns the customer-side infrastructure tasks in this example. The application team owns producer and consumer behavior. Substitute named teams and escalation contacts in a real decision record.

| Task | EKS managed nodes with Strimzi | MSK Provisioned with Standard brokers |
|---|---|---|
| Broker host failure | Platform team checks node replacement, pod scheduling, volume attachment and Strimzi reconciliation. Escalate underlying AWS faults as needed. | MSK detects and mitigates common failures and can replace an unhealthy broker. Platform team checks cluster events, client impact and recovery progress. |
| Patching | AWS supplies patched EKS-optimized images for managed nodes. Platform team rolls out the images and coordinates Kafka disruption. | AWS runs broker infrastructure maintenance. Platform team monitors maintenance events and verifies remaining capacity and client behavior. |
| Kafka version change | Platform team checks the Kubernetes, Strimzi and Kafka compatibility path, stages the change and supervises reconciliation. | Platform team verifies a supported upgrade path and initiates the planned version upgrade. MSK performs the rolling broker workflow. |
| Storage and capacity | Platform team plans worker and volume capacity, placement and expansion. | Platform team sizes the cluster, checks service limits and monitors broker storage and throughput. |
| Topic and client settings | Topic owner reviews replication, retention and placement. Application owner validates acknowledgments, retries and client compatibility. | The same outcome checks apply. Use supported MSK configuration and Kafka administration interfaces. |
| Replay and data recovery | Data owner proves the required records remain readable and reconciles downstream effects. | Data owner performs the same checks, including after AWS restores broker health. |

**Practice the handoff.** A producer reports write failures during maintenance. Start by recording the cluster, affected topic and partition, timestamps, errors, leader, replicas and in-sync replicas. Check whether all clients or just one application are affected.

- On EKS, correlate the timeline with node drains, pending pods, volume events and operator conditions. Identify which broker IDs moved and which replicas are still catching up.
- On MSK, correlate broker and partition metrics with service events and the active cluster operation. If recovery stalls, give AWS Support the cluster ARN, Region, UTC timeline, operation identifier and sanitized evidence. Continue checking client progress while the case is open.

In either model, hold additional customer-initiated disruptions while redundancy is degraded. Do not lower durability requirements simply to make the error disappear.

## 4. Test the one-zone assumption · 20 minutes

An Availability Zone is a failure domain within an AWS Region. The lab calls three zones A, B and C. For partition 4, three distinct brokers hold replicas. **Replication factor** counts assigned copies. The **in-sync replica set (ISR)** tracks replicas that are sufficiently caught up, including the leader.

Assume stable replica assignments, no eligible leader replicas (ELR) feature and producer `acks=all` and `min.insync.replicas=2` unless stated otherwise. All current in-sync replicas must acknowledge the write. The minimum controls how small the ISR may become while still allowing that acknowledgment policy to succeed.

Suppose brokers 0, 1 and 2 are in zones A, B and C respectively. All three start in sync. Losing A leaves brokers 1 and 2. After leader election and ISR adjustment, two surviving in-sync replicas meet the minimum. If broker 2 had already fallen far enough behind to leave the ISR, only broker 1 would remain in sync. That changes the outcome even though the replication factor stays at three.

Predict the result for each row before running the exercise. In the placement column, letters correspond to brokers 0, 1 and 2 in order. AAB is a deliberately poor placement example used to explain the risk. These examples do not describe a particular MSK cluster.

| Case | Placement | ISR before losing A | Minimum | Surviving in-sync brokers |
|---|---|---|---:|---|
| spread | ABC | 0, 1, 2 | 2 | 1, 2 |
| lagging | ABC | 0, 1 | 2 | 1 |
| concentrated | AAB | 0, 1, 2 | 2 | 2 |
| strict | ABC | 0, 1, 2 | 3 | 1, 2 |
| missing | ABC | Unknown | 2 | Unknown |

Download [replica-zones.py](replica-zones.py) and run it from its directory.

```bash
python3 replica-zones.py
```

Expected output

```text
PASS 144 combinations and 6 invalid inputs
spread THRESHOLD_MET
lagging BELOW_MIN
concentrated BELOW_MIN
strict BELOW_MIN
missing UNKNOWN
```

The lagging case means broker 2 is already outside the ISR. A small fetch delay alone does not establish exclusion. The script checks two layouts, eight possible ISR subsets, three unavailable zones and three minimum values. It also tests six invalid inputs. A missing observation yields UNKNOWN. A known empty surviving set yields NO_ISR.

**Challenge.** Change only the lost zone in the lagging scenario from A to C. Broker 2 was already outside the ISR. Both in-sync brokers survive, so the threshold is met. There is still no margin for another in-sync broker to fall behind.

This model assumes no further catch-up or failure during the observation. It calculates one necessary condition for writes. It cannot prove controller quorum, leader election, connectivity, available capacity or successful acknowledgments within a client deadline. In a rehearsal, inspect all twelve partitions and verify application writes and reads before declaring success.

**Before draining an EKS node**, map it to broker IDs and identify every affected partition. Evaluate each partition against its current ISR and minimum, then check controller availability separately. If a second replica is already out of sync, a three-zone layout alone cannot justify maintenance. Require recovery of the affected replicas before proceeding to another node.

## 5. Write the decision record · 10 minutes

Choose a model for the opening scenario. Include who responds, what could change your recommendation and how you would verify resilience.

> I recommend MSK Provisioned with Standard brokers for evaluation. The orders team can keep its EKS applications and delegate broker host recovery to AWS. The platform team will own capacity, service events, connectivity and upgrade coordination. The application team will test retries, ordering and replay. Before approval, verify client compatibility, the supported configuration, projected cost and a maintenance drill under representative load.

A team with a staffed Kafka and Kubernetes rotation and a verified need for broker pod scheduling or storage controls unavailable through MSK could reasonably choose Strimzi. Compare the cost of on-call coverage, upgrades and recovery rehearsals alongside infrastructure charges. Neither recommendation follows from the number of partitions alone.

**Exit exercise.** Explain who deploys a patched managed-node image, who executes an MSK broker upgrade, why three replicas may leave only one usable copy and what evidence proves the two-day replay requirement. A strong answer names the responsible team, shows the ISR calculation and includes a timed replay reconciled against an independent order source.

**Lab observation.** In a local Kafka cluster, stopping the leader of partition 4 left two replicas in sync. With all acknowledgements required, a minimum ISR of two allowed a write. A separate topic requiring three returned NOT_ENOUGH_REPLICAS. Both topics returned to full ISR after restart. A single broker stop does not reproduce a whole Availability Zone failure.

### Primary references

- [Amazon EKS managed node groups](https://docs.aws.amazon.com/eks/latest/userguide/managed-node-groups.html)
- [AWS — Amazon EKS reliability and shared responsibilities](https://docs.aws.amazon.com/eks/latest/best-practices/reliability.html)
- [Strimzi — Deploying and managing Kafka on Kubernetes](https://strimzi.io/docs/operators/latest/deploying.html)
- [AWS — Amazon MSK architecture and broker recovery](https://docs.aws.amazon.com/msk/latest/developerguide/what-is-msk.html)
- [AWS — Kafka version upgrades and client compatibility](https://docs.aws.amazon.com/msk/latest/developerguide/version-upgrades.html)
- [AWS — Standard broker maintenance, capacity and replication](https://docs.aws.amazon.com/msk/latest/developerguide/bestpractices.html)
- [Apache Kafka 4.1 — Minimum in-sync replicas](https://kafka.apache.org/41/configuration/topic-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 098, VPC connectivity and client identity](098-vpc-connectivity-and-client-identity.md)
