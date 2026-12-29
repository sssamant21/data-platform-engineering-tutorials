# Chapter 072 — Run an on-call simulation

[Previous · 071](071-recovery-verification-and-blameless-reviews.md) · [Master contents](MASTER-TOC.md#part-12) · Part 12 · Troubleshooting and incident response

**60 minutes** · Part 12 practical assessment · [Python 3.11+ simulation](dispatch-on-call.py)

## 1. Take the shift · 5 minutes

You are on call for Dispatch EU. A warehouse accepts shipment updates and publishes events to the Kafka topic `shipments`. Two workers in consumer group `dispatch-eu` update a customer-facing status store. Support reports that some parcels appear to be waiting at the depot after they have left.

Your task is to lead the response. Deliver two status updates, a UTC timeline, a mitigation decision and an evidence-backed root cause. Work alone or ask a partner to play the service owner. No cluster, credentials or external communication are required.

Download [dispatch-on-call.py](dispatch-on-call.py). Run the commands from its directory. On Windows with the Python 3.11 launcher substitute `py -3.11` for `python3`. Each round reprints earlier evidence. The exercise uses simulated time, so you do not have to wait between rounds. Record your answer before opening the next round.

### Service agreement for this exercise

- A transition is late when the customer cannot see it within 60 seconds of acceptance. Each monitor sample covers 100 distinct transitions whose deadlines have elapsed.
- Page after two consecutive one-minute samples with at least five late transitions each. Give a new update every five minutes starting at 14:02 UTC.
- For recovery, require three consecutive one-minute samples with fewer than five late transitions, gaps of at most 10 on **each** partition and no new group denials. A missing observation breaks the streak.
- Before recommending closure, verify stable workers and replicas, the intended access policy, full reconciliation of the affected cohort and customer-visible results. The incident commander records the decision.

The thresholds are local to the exercise. Keep a separate incident log with columns for UTC time, source, confirmed fact, decision, owner and next check.

## 2. Round 1 — Give the first update · 10 minutes

```bash
python3 dispatch-on-call.py --round 1
```

Stop at 14:02 UTC. Write an update in under 60 words. Include the measured impact, uncertainty, investigation owners and next update time. Decide whether the evidence justifies restarting a broker.

Assign an incident commander, an operations lead and a communications owner. When working alone, write the role beside each decision. Keep the service owner involved in assessing business impact.

**Checkpoint** — What can successful producer acknowledgements establish about the customer's view? What evidence would you request from the consumer owner?

## 3. Rounds 2 and 3 — Isolate the cause · 15 minutes

```bash
python3 dispatch-on-call.py --round 2
```

At 14:04, calculate each partition's gap by subtracting the committed next offset from the log end. Record both values and the group member count. Explain why adding the gaps cannot give an exact customer count.

List two plausible explanations for the client error. Identify the evidence that would distinguish them. Two changes happened during the same minute. Avoid selecting a cause from their timestamps alone.

```bash
python3 dispatch-on-call.py --round 3
```

At 14:06, review the audit result, deployment comparison and controlled reproduction. Identify the single change that restored a successful group join in isolation. Identify the approval and execution roles. A group authorization error alone cannot identify the failed request. Even coordinator discovery can fail before a join.

Write down what you will preserve before the change. Include the group identity, committed positions, access policy revision and evidence of the denial. State how you will verify that the next automated synchronization retains the correction.

**Decision** — Choose one response and explain the risk of the others.

1. Change the group ID to start a new group.
2. Restore the previously approved permission in the managed policy source.
3. Reset offsets on the existing group.
4. Restart all brokers.

## 4. Rounds 4 and 5 — Verify recovery · 15 minutes

```bash
python3 dispatch-on-call.py --round 4 --update-only
```

Write the update before revealing the remaining observations.

```bash
python3 dispatch-on-call.py --round 4
```

This round covers 14:07 through 14:10. First write the 14:07 update using only evidence stamped 14:07 or earlier. Then calculate the 14:08 gaps and count qualifying recovery windows through 14:10.

The reconciliation report contains as many rows as expected. Decide whether that proves every expected transition occurred once. Assign a check that can distinguish a repeated business action from a reporting error. Record your decision before proceeding.

```bash
python3 dispatch-on-call.py --round 5
```

At 14:12 write a closing recommendation for the incident commander. State the first minute when the rolling health requirement passed and the first minute when all required evidence was available. If you recommend closure, record who still needs to make the decision.

### Submit before reading the worked answer

- The 14:02 and 14:07 updates plus a 14:12 recommendation.
- A timeline distinguishing detection, intervention, recovery evidence and unresolved questions.
- A causal explanation with one competing hypothesis and the evidence that weakens it.
- One preventive action with an owner, a due date and a test that would have caught this incident.

## 5. Worked answer and scoring · 15 minutes

### Status updates

> **14:02 UTC** — Dispatch EU status updates are delayed. Nineteen of 100 sampled transitions missed the deadline at 14:01. Publishing acknowledgements look normal. The application owner is checking consumer progress and Kafka operations is checking group membership. Total impact and cause remain unknown. Next update by 14:07 UTC.

> **14:07 UTC** — We confirmed that a policy update removed the dispatch workers' group permission. The authorized policy operator restored the approved grant through the managed policy. We are checking group membership, backlog and customer status. Next update by 14:12 UTC.

Notice that the second update makes no claim about worker recovery. The first evidence of reassignment arrives a minute later.

### Incident timeline

| UTC | Evidence | Decision |
| --- | --- | --- |
| 13:58–13:59 | Healthy baseline followed by policy synchronization and worker replacement | Record both changes as leads when the release history becomes available at 14:04 |
| 14:00–14:01 | First observed breach, then page after the second breach | Coordinate the response and measure impact |
| 14:02 | Producer acknowledgements normal, no observed offline or under-replicated partitions | Investigate the status path. No broker restart warranted |
| 14:03–14:04 | SASL succeeds, group access fails, no active members | Engage the access owner and compare the effective identity, group and policy |
| 14:05–14:06 | Audit confirms denial. Isolated policy comparison reproduces and removes the failure | Request a narrowly scoped restoration |
| 14:07–14:08 | Approved correction applied. Two members assigned and gaps shrinking | Continue monitoring and reconcile previous work |
| 14:09–14:10 | Two qualifying windows. Outcome report has one missing ID and one repeated ID | Keep response open. Compare the report with durable evidence |
| 14:11–14:12 | Third, then fourth qualifying window. Independent reconciliation and access checks complete at 14:12 | Recommend closure to the commander |

### Explain the cause and the mitigation

The policy synchronization removed the only matching literal group READ permission for `User:dispatch` on `dispatch-eu`. Replacement workers authenticated but could not join the group. With no assigned workers, shipment events accumulated while publishing continued. Customers saw stale status.

A changed client identity or group name could also explain an authorization failure. The unchanged worker configuration and the broker's observed principal weaken that explanation. In the isolated test, the same client joined under the old policy, failed under the synchronized policy and joined when only the missing grant was restored. This comparison identifies the permission change as the immediate cause. Why the policy generator omitted it remains an open investigation.

Choose option 2. The access owner reviews the exact permission and the authorized operator applies it through the policy source. Preserve the existing group and valid commits. A new group has independent progress and may invoke its offset reset policy. Moving existing commits risks skipping or repeating work. Neither offset changes nor broker restarts repair a denied group operation.

### Verify the arithmetic and the customer outcome

| UTC | Partition 0 gap | Partition 1 gap | Qualifying streak |
| --- | ---: | ---: | ---: |
| 14:04 | 1180 − 1000 = 180 | 2120 − 2000 = 120 | 0 |
| 14:08 | 1210 − 1160 = 50 | 2140 − 2110 = 30 | 0 |
| 14:09 | 8 | 6 | 1 |
| 14:10 | 4 | 2 | 2 |
| 14:11 | 0 | 0 | 3 |
| 14:12 | 2 | 1 | 4 |

Offset distances measure positions. A shipment may generate multiple events, and offsets can have gaps. The 600-transition ledger covers the affected interval independently of the monitor samples. Its size does not tell us how many transitions missed the deadline.

> **14:12 UTC** — Four consecutive checks meet the recovery criteria. Both workers are stable and the approved grant survived synchronization. An independent audit confirmed one correct outcome for each of 600 expected transitions. The reporting join caused the discrepancy. Customer reads are verified. We recommend closing active response and tracking the policy and reporting defects separately.

The health requirement passed at 14:11. Complete evidence arrived at 14:12. The exercise does not supply a formal closure time.

**Preventive action** — Within seven days of the review, the access platform owner will add a policy comparison test for required consumer groups. A fixture that removes the dispatch grant must block promotion and identify the affected principal and group. An approved unchanged policy must pass. The reporting owner should separately test the missing and repeated ID case from [Chapter 071](071-recovery-verification-and-blameless-reviews.md).

### Score your response

Award two points per row for a complete answer, one for a partial answer and zero for missing evidence.

| Skill | Full credit |
| --- | --- |
| Communication | Both updates use only facts available at their timestamps and name the next update |
| Diagnosis | Correctly distinguishes authentication from authorization and cites the controlled comparison |
| Mitigation | Preserves group progress and restores only the reviewed permission |
| Recovery | Calculates both gaps, distinguishes 14:11 from 14:12 and verifies the ledger |
| Prevention | Assigns an owner, deadline and reproducible acceptance test |

Aim for eight out of ten. Repeat any round where you recommended an unverified replay, broader access or closure with unresolved outcomes.

**Lab observation.** With the same SCRAM identity over TLS, a paused join succeeded, failed with a group authorization error after the literal group READ grant was removed, and succeeded again after restoration. Two members then read all 300 pending IDs across both partitions. This measured backlog is separate from the 600 transitions in the incident report.

### Primary references

- [Kafka 4.1.2 · Coordinator discovery](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/clients/consumer/internals/AbstractCoordinator.java)
- [Kafka authorization and consumer permissions](https://kafka.apache.org/41/security/authorization-and-acls/)
- [Kafka consumer positions and commits](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html) and [offset reset behavior](https://kafka.apache.org/41/configuration/consumer-configs/)
- [Google SRE, Managing Incidents](https://sre.google/sre-book/managing-incidents/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 073, Availability zones and correlated failures](073-availability-zones-and-correlated-failures.md)
