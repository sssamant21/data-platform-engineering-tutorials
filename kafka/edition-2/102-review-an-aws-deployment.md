# Chapter 102 — Review an AWS deployment

[Previous · 101](101-maintenance-and-regional-recovery.md) · [Master contents](MASTER-TOC.md#part-17) · Part 17 · AWS and Amazon MSK

**60 minutes** · Part 17 practical assessment · [Python 3.11+ review lab](aws-review.py) · Offline exercise

## 1. Take the change request · 5 minutes

The orders team wants approval to launch its dashboard in two AWS Regions. A reviewer points out that one broker can go offline without breaking the minimum replica threshold. Is that enough to sign off?

Prepare a one-page decision with a **connectivity test plan, incident response and monthly cost estimate**. Give each unresolved item an owner and a measurable condition for reconsideration. Work through the case before opening the answer key in section 5.

| Design input | Proposed deployment |
|---|---|
| Service | MSK Provisioned with Standard brokers, active-passive, three brokers across three zones in each Region |
| Topic | orders, twelve partitions, three replicas, minimum ISR two, producer acknowledgments set to all |
| Clients | EKS workloads in each cluster's local VPC, private IAM listener, orders-reader role and orders-dashboard consumer group |
| Storage | 700 GiB per broker in both Regions, no tiered storage |
| Recovery | 48 hours of replay history plus 12 hours of recovery margin, RPO 60 seconds and RTO 15 minutes |
| Replication | Asynchronous MSK Replicator with identical topic names and group offset synchronization |

Assume the team has already verified the Kafka version and client compatibility. Treat every observation below as synthetic evidence from a separate rehearsal. No live changes are required.

## 2. Submit the connectivity plan · 15 minutes

The consumer retrieves metadata from broker 1 and joins its group through broker 3. After partition 4 moves to broker 2, consumption stalls for that partition. The pod resolves broker 2's private name, but its connection to TCP 9098 times out. No authorization denial appears in the supplied logs.

Complete a test plan with these five rows. For each row, specify the source, the destination or identity, the expected observation and the response to failure.

| Check | Evidence to collect |
|---|---|
| Workload identity | Record the Region, namespace, service account and effective IAM role from the actual workload. Omit credentials. |
| Broker path | Compare all returned broker names from the affected pod. Record DNS, TCP and TLS results separately. |
| Authentication and authorization | Confirm the IAM mechanism and access to the intended cluster, topic and group. Include a negative test against an unapproved lab group. |
| Kafka behavior | Trace bootstrap, group join and a fetch from each partition leader. Repeat after a controlled leadership change in the lab. |
| End-to-end delivery | Trace a unique synthetic order through the intended sink. Check its ID, processing time and number of downstream effects. |

Use the [client identity lesson](098-vpc-connectivity-and-client-identity.md) to identify which security groups and subnet rules to compare. Explain why a successful group join cannot establish reachability to every leader.

Test the standby with an isolated probe group and test sink. Preserve the production standby group's inactivity until the planned exercise. Verify its translated positions independently before client activation.

## 3. Respond to three incident reports · 15 minutes

**Maintenance.** Partition 4 has one in-sync replica in each of zones A, B and C. Zone A becomes unavailable in the simulation. How many in-sync replicas survive? Repeat the calculation assuming the replica in C was already outside the ISR. Use the [zone exercise](097-eks-with-strimzi-and-amazon-msk.md) to distinguish a write threshold from a verified client write.

**Replay contention.** The [CloudWatch exercise](100-cloudwatch-scaling-and-spend.md) shows client ingress steady at 2.5 MiB/s. Client egress rises from 2.5 to 6.5 MiB/s, with the whole increase on broker 2. Broker 2 reaches 74% CPU while mean CPU is 47.3%. Dashboard lag grows during the historical replay. Propose a reversible test. Define what would justify more capacity and how you would protect the recovery deadline.

**Regional outage.** The primary stops serving orders at 10:00:00 UTC. The standby serves verified orders at 10:13:00. Eleven partitions have complete audit evidence through 10:00:00. Partition 4 is complete only through 09:58:45. Calculate both objectives using the [recovery drill](101-maintenance-and-regional-recovery.md). Identify who must control the old writers, how to validate the missing interval and what must happen before returning traffic.

Record which findings require immediate containment and which require a new rehearsal. Do not combine the three incidents into a single outage timeline.

## 4. Estimate capacity and spend · 15 minutes

Use [Chapter 099's storage assumptions](099-provisioning-and-configuration.md). The sustained compressed input across leaders is 2.5 MiB/s. Each broker carries one full copy of the topic. Allow 40 GiB per broker for additional data and keep the modeled footprint within 70% of provisioned capacity.

1. Calculate the payload for 60 hours and the minimum whole GiB per broker. Evaluate both 700 GiB and a proposed 850 GiB alternative.
2. Separately price two fictional full-month quotes. Each Region has three brokers at USD 0.20 per broker-hour for 720 hours. Each broker has either 700 or 850 **billing GB** at USD 0.10 per GB-month. Use the quoted billing quantities directly. The exercise supplies them independently of the GiB sizing inputs.
3. Report the monthly difference and identify the costs still missing. Standby brokers and storage incur charges throughout the month.

### Run the combined review

Place [aws-review.py](aws-review.py) and the following five files from this edition in one directory. Keep their filenames unchanged.

- [replica-zones.py](replica-zones.py) — replica placement
- [client-path.py](client-path.py) — client evidence
- [msk-storage.py](msk-storage.py) — storage sizing
- [msk-spend.py](msk-spend.py) — traffic and cost
- [regional-recovery.py](regional-recovery.py) — regional recovery

The revised scenario assumes a successful leader fetch, 850 GiB per broker, a separate 850 GB billing quote, 45 seconds of potential data exposure and a successful replay retest. The retest flag means the reviewer has accepted new evidence for both dashboard freshness and replay completion. The script still displays the original CPU measurement for comparison.

```bash
python3 aws-review.py
```

Expected output

```text
original THRESHOLD_MET CHECK leader tcp
minimum=811 GiB margin=-77.344 GiB
original replay broker=2 CPU=74% | recovery=MISS RPO
two-region subtotal USD 1284.00
HOLD connectivity, storage, replay evidence, recovery
revised THRESHOLD_MET PASS sample
minimum=811 GiB margin=+27.656 GiB
original replay broker=2 CPU=74% | recovery=PASS sample
two-region subtotal USD 1374.00
READY FOR HUMAN REVIEW
PASS 11 decisions and 2 subtotals
```

The script checks the supplied facts and assumptions. Two additional tests remove broker 2 from the pre-failure ISR or withhold ISR evidence. Both block review. The other eleven partitions are assumed healthy. A replay retest is required regardless of CPU because dashboard freshness and replay completion are separate requirements. It cannot verify real IAM policies, Replicator health, client writes or the evidence behind the retest flag. A clean result advances the proposal to human review.

The example assumes the offset mapping is verified. Set `mapping_verified=None` in the revised review to see why the recovery decision stays open even with sufficient storage and a successful replay benchmark.

**Keep the two clocks separate.** Recovery at 10:13 is within the 15-minute RTO. Coverage through 09:58:45 on partition 4 leaves 75 seconds of exposure, exceeding the RPO by 15 seconds. That gap measures uncertainty. Use accepted event IDs to determine actual loss. A lower storage quote or a healthy replica count cannot close this finding.

## 5. Defend the decision · 10 minutes

### Worked review

**Hold the original deployment.** The four findings below remain open even though the healthy replica example meets its threshold.

| Finding | Owner | Evidence required to reconsider |
|---|---|---|
| Partition 4 unreachable | Network and platform teams | Compare broker 2's endpoint health, routing, client egress, broker ingress and subnet return path with working brokers. Demonstrate TLS, IAM and successful fetches from the affected workload in both Regions. |
| Insufficient storage margin | Kafka platform owner | Verify the revised volume, effective 60-hour retention and any size limit. Rehearse a timed replay with known records near the recovery boundary. |
| Replay competes with dashboard reads | Application owner | Test an approved replay rate limit. Record per-broker CPU, dashboard freshness, replica health and completion before history expires. Benchmark scaling if both workloads cannot meet their objectives together. |
| Regional data exposure exceeds policy | Incident lead and data owner | Establish single-writer control, reconcile the affected interval by event ID and order sequence, investigate replication delay and repeat the exercise within both objectives. |

**Incident calculations.** Losing A leaves two in-sync replicas when all three were healthy. If C was already outside the ISR, only B remains in sync. Hold further disruption in the second case. Verify leadership, client acknowledgments and restored replication before closing maintenance.

Regional recovery took 780 seconds, within the 900-second target. The oldest complete audit boundary leaves 75 seconds exposed, exceeding the 60-second objective by 15 seconds. Exposure does not establish a lost-order count. Before failback, confirm reverse replication, reconcile the final write boundary, transfer writer authority and verify group progress and downstream effects.

**Capacity calculation.** One copy needs 2.5 × 60 × 3,600 ÷ 1,024 = 527.34375 GiB. Add 40 GiB and divide by 0.70. Rounding upward gives 811 GiB. The original size misses the utilization target by 77.344 GiB. At 850 GiB the modeled margin is 27.656 GiB per broker.

| Monthly component | Original | Revised |
|---|---:|---:|
| Six brokers × 720 hours × USD 0.20 | $864 | $864 |
| Storage across six brokers | $420 | $510 |
| Two-Region subtotal | **$1,284** | **$1,374** |

The increase is **$90 per month** at the fictional rates. Obtain current regional quotes for broker and storage usage, Replicator, applicable cross-Region transfer, throughput, observability, client compute and supporting network services before seeking budget approval.

### Score your submission

Award two points per row for a correct decision backed by evidence, one for an incomplete explanation and zero for an omission.

| Area | Full-credit evidence |
|---|---|
| Connectivity | Tests the affected pod, every broker role and the intended group without widening permissions |
| Maintenance | Calculates both ISR outcomes and checks real application effects |
| Replay | Proposes a reversible experiment with two measurable service outcomes |
| Regional recovery | Computes RPO and RTO separately and specifies fencing, reconciliation and failback |
| Spending | Shows both storage margins, both subtotals and the missing cost categories |

A strong submission explains what remains unverified even after a perfect score. Carry this distinction between managed infrastructure and application outcomes into the Azure comparison.

**Lab observation.** The AWS worksheet held the deployment when the local test partition had two in-sync replicas. The hold cleared after the third replica returned. Only ISR membership came from the running cluster. Storage, connectivity, replay evidence and recovery times were controlled worksheet inputs.

### Primary references

- [AWS — MSK listener ports](https://docs.aws.amazon.com/msk/latest/developerguide/port-info.html) · [IAM client permissions](https://docs.aws.amazon.com/msk/latest/developerguide/iam-access-control-use-cases.html)
- [AWS — Standard broker capacity guidance](https://docs.aws.amazon.com/msk/latest/developerguide/bestpractices.html)
- [AWS — Unplanned regional failover](https://docs.aws.amazon.com/msk/latest/developerguide/msk-replicator-unplanned-failover.html)
- [AWS — MSK billing components](https://aws.amazon.com/msk/pricing/)

If this is your chosen cloud track, continue to [Chapter 115 and the final project](115-business-requirements-and-architecture-decisions.md). To compare providers, follow the numbered sequence.

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 103, AKS with Strimzi and Azure Event Hubs](103-aks-with-strimzi-and-azure-event-hubs.md)
