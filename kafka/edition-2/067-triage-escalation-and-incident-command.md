# Chapter 067 — Triage, escalation and incident command

[Previous · 066](066-execute-a-controlled-change.md) · [Master contents](MASTER-TOC.md#part-12) · Part 12 · Troubleshooting and incident response

**60 minutes** · [Synthetic evidence](incident-timeline.csv) · [Python 3.11+ timeline reader](incident-triage.py)

## 1. Take the page · 5 minutes

At 10:01 UTC your phone displays an alert.

> Orders EU · Order status updates late for two consecutive checks. Latest sample 12/100. Consumer group orders-status is falling behind.

A teammate suggests restarting Kafka. Customer support asks how many orders have been lost. What can you responsibly say in the next two minutes?

**Triage** means determining the impact and urgency of a problem, then assigning the next investigation. **Escalation** brings in the authority or expertise needed to act. **Incident command** coordinates those decisions while responders investigate.

By the end of this exercise you will deliver a timestamped impact statement, an escalation decision and an incident timeline. The case uses synthetic observations. No tools contact Kafka, send pages or change a deployment.

## 2. Establish impact and ownership · 10 minutes

An order service publishes events to the two-partition topic `orders`. A consumer group called `orders-status` reads the events and writes customer-visible status to a database. A separate monitor checks whether that status becomes visible within 60 seconds of order acceptance.

Each monitor row summarizes a distinct cohort of 100 sampled orders whose deadlines have elapsed. A late order missed its deadline. It might have appeared since then. Each timestamp marks when the evidence became available. Some minutes have no monitor sample in the file. Only samples exactly one minute apart qualify as consecutive. The 10:01 and 10:03 samples cannot establish a continuous breach through 10:02.

Use these local exercise rules. Replace them with the service's agreed response policy in a real incident.

| Evidence | Response |
| --- | --- |
| At least five late orders per 100 in two consecutive one-minute checks | Page the on-call responder and open a coordinated investigation |
| One affected workflow with delayed updates | Assign an incident commander, engage the application owner and involve Kafka operations |
| Evidence of lost or duplicate writes, wider service failure or unavailable partitions | Escalate immediately to the corresponding service and platform leads. Apply the organization's severity policy |
| Two consecutive checks below five late orders per 100 | Consider moving to recovery monitoring. Reconcile earlier cohorts before closure |

At 10:01 the latest cohort has a 12% deadline miss rate. That figure describes sampled orders in one workflow. It cannot establish how many customers were affected across the region, how many orders are still pending or whether any order was lost.

### Give each responder a job

| Role | First assignment |
| --- | --- |
| Incident commander | Confirm scope, select the next decision time and coordinate changes |
| Kafka operator | Compare partition progress, consumer assignments and broker health |
| Application owner | Trace delayed IDs through processing and database writes. Review the release |
| Communications lead or scribe | Maintain the UTC log, record owners and send agreed updates |

One person can cover several roles on a small team. Name the owner of each action. Keep a single incident record so responders do not independently restart components while someone else is collecting evidence.

## 3. Build the first timeline · 15 minutes

Save [incident-triage.py](incident-triage.py) and [incident-timeline.csv](incident-timeline.csv) in the same directory. Run the command there. On Windows with the Python 3.11 launcher use `py -3.11` in place of `python3`. You can also work directly from the CSV by covering rows after the cutoff.

```bash
python3 incident-triage.py --as-of 10:03
```

Expected output

```text
09:58 monitor late=0/100 gaps=5,5 offline=0 urp=0 | Last scheduled baseline
09:59 release | Status writer deployment completes
10:00 monitor late=6/100 gaps=10,65 offline=0 urp=0 | First observed breach
10:01 monitor late=12/100 gaps=10,145 offline=0 urp=0 | Alert delivered to on-call
10:02 commander | Incident declared and application owner paged
10:03 monitor late=18/100 gaps=10,305 offline=0 urp=0 | Delayed updates continue
```

The first gap belongs to partition 0 and the second to partition 1. The final two gauges show offline and under-replicated partitions across the lab cluster. An offline partition has no active leader. An under-replicated partition has fewer in-sync replicas than assigned replicas. Zero readings at sample time leave other problems, such as request delays, possible.

### Read the Kafka evidence

For each partition subtract the group's committed offset from the log end offset. In the synthetic file both values are present and comparable. A committed offset identifies the next position from which the group can resume. For this aligned exercise assume full replication and no open transactions. In production, distinguish a leader’s next append offset from the high watermark and a transactional reader’s last stable offset.

| UTC | Partition 1 committed | Partition 1 log end | Gap |
| --- | ---: | ---: | ---: |
| 10:01 | 560 | 705 | 145 |
| 10:03 | 600 | 905 | 305 |

In two minutes the log end advances by 200 positions and the committed position advances by 40. The gap grows by 160. Partition 0 stays at a gap of 10. Start with the consumer handling partition 1 and its downstream dependencies. Check assignment history before attributing the entire interval to one process.

A gap of 305 offset positions does not mean 305 delayed orders. Offsets may have gaps, one order may generate several events and the application may commit in batches. Kafka's consumer metric `records-lag-max` uses the consumer's current position, which can advance ahead of its committed position. Compare like measurements over time. Treat missing commits or an unexpected offset range as a reason to verify the source before calculating a gap.

### Write the 10:03 update

Pause before reading ahead. Include the workflow, latest measured impact, first known breach, actions, unknowns and next update time. A suitable internal update follows.

> **10:03 UTC · Investigating** — In Orders EU, 18 of 100 sampled orders missed the 60-second status deadline. We first observed a breach at 10:00. Kafka operations is checking partition 1 progress. The application owner is tracing delayed updates and reviewing the recent release. The cause and total affected population remain unknown. Next update by 10:08 UTC.

The release at 09:59 is a lead. The timeline establishes its sequence relative to the alert. It does not establish causation.

## 4. Decide what to escalate · 15 minutes

Reveal the next two minutes.

```bash
python3 incident-triage.py --as-of 10:05
```

At 10:04 the application owner reports database write timeouts. At 10:05 the commander records an approved rollback starting. Keep the observations and the decisions in separate columns.

| Evidence | Question to resolve | Owner and next check |
| --- | --- | --- |
| Database write timeouts | Did the database commit any timed-out requests? | Application and database owners reconcile affected IDs against durable writes before retries |
| Rising gap on partition 1 | Is the consumer processing slowly or delaying commits? | Kafka operator compares assignment changes, fetch progress and commit behavior with application processing times |
| Recent deployment | Did the release alter write concurrency or timeouts? | Release owner compares the two revisions and records the exact rollback target |

A timeout can leave the outcome of a write uncertain. If duplicate effects are possible, engage the owner of the affected operation before replay. Avoid resetting group offsets to make the graph look healthy. Advancing the committed position can skip work on restart. Rewinding can repeat writes.

For the rehearsal, assume the application owner verified rollback compatibility and had approval under the change procedure in [Chapter 066](066-execute-a-controlled-change.md). The timeline records that action. The reader performs no rollback.

**Decision exercise** — Suppose the operator also reports an offline partition and a second consumer group losing progress. Escalate to the Kafka platform lead immediately, reassess scope and record the new evidence. Keep the application investigation active until the wider symptom is explained.

## 5. Hand off the incident · 15 minutes

Display the full incident log.

```bash
python3 incident-triage.py
```

| UTC | Facts to enter in the incident record | Decision |
| --- | --- | --- |
| 10:06 | Rollback reported complete. Eight late orders per 100. Partition 1 gap 185 | Continue active investigation |
| 10:07 | One late order per 100. Gap 95 | First check below threshold |
| 10:08 | Zero late orders per 100. Gap 15 | Move to recovery monitoring and keep reconciliation open |

Run `python3 incident-triage.py --pairs` to mark consecutive samples. The pair ending at 10:01 meets the page threshold. The 10:02 declaration supplies no monitor sample, so 10:03 cannot form a pair with 10:01. The pair ending at 10:08 qualifies for recovery monitoring. These flags cover only the sample rule. An offline partition still calls for immediate escalation.

At 10:08 the latest cohort meets the deadline and the gap has narrowed. Partition 1 still exceeds its 09:58 baseline gap of five. The monitor checks new cohorts, so a clean sample cannot confirm the fate of earlier orders.

> **10:08 UTC · Monitoring** — Both recent samples fell below the alert threshold after the status writer rollback. The latest sample had zero late updates out of 100. The application owner is reconciling earlier delayed orders. Kafka operations is tracking the remaining partition 1 gap. The cause remains under investigation. Next update by 10:13 UTC.

**Submit your timeline** with UTC time, source, observation, decision, owner and next check. Mark the first observed breach at 10:00, page at 10:01, declaration at 10:02 and reported rollback completion at 10:06. State why the actual start time and final resolution time are still unknown. If command changes hands, obtain an explicit acknowledgement from the incoming commander and record it.

**Self-check** — Can another responder tell which service is affected, what was measured, who can act and what evidence is still needed? If the timeline declares the deployment to be the proven cause or the incident closed at 10:08, revise it.

**Lab observation.** In a replay of the two monitoring snapshots at 10:01 and 10:03, P1’s committed position advanced by 40 while its end advanced by 200. A growing gap of 160 was consistent with ongoing progress. The gap by itself could not establish how many orders missed a deadline.

### Primary references

- [Apache Kafka consumer group inspection](https://kafka.apache.org/41/operations/basic-kafka-operations/)
- [Kafka consumer monitoring and lag metrics](https://kafka.apache.org/41/operations/monitoring/)
- [KafkaConsumer positions and commits](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Google SRE, Managing Incidents](https://sre.google/sre-book/managing-incidents/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 068, Broker, quorum and storage failures](068-broker-quorum-and-storage-failures.md)
