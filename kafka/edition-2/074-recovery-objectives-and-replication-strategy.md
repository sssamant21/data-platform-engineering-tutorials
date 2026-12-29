# Chapter 074 — Recovery objectives and replication strategy

[Previous · 073](073-availability-zones-and-correlated-failures.md) · [Master contents](MASTER-TOC.md#part-13) · Part 13 · High availability and disaster recovery

**60 minutes** · [Python 3.11+ recovery worksheet](recovery-objectives.py) · No cluster required

## 1. Turn a business request into a test · 10 minutes

The order service owner asks, “If we lose the primary region, can we accept orders again within 20 minutes? We can reconstruct at most two minutes of recent order history from the independent acceptance ledger.”

The team needs two measurements.

| Objective | Question | Agreed limit |
| --- | --- | --- |
| Recovery point objective (RPO) | How far back from the interruption might the team need to reconstruct accepted orders? | 2 minutes, or 120 seconds |
| Recovery time objective (RTO) | How long can the agreed service remain unavailable? | 20 minutes, or 1,200 seconds |

The ledger is independently available in this scenario. The two-minute allowance applies to the Kafka-backed order history. Every accepted order must ultimately be accounted for. A two-minute exposure window does not authorize discarding orders.

Write the test contract before choosing a replication tool.

- **Start** — Use the first confirmed service interruption in UTC. Include detection and decision time.
- **Recovery point** — Verify a consistent prefix of accepted orders across all three required partitions on the recovery side. A prefix includes every expected event through a stated cutoff.
- **Service restored** — Confirm that only the approved writer can submit orders, then verify sustained acceptance and customer-visible status at the agreed test load. Include the verification interval in elapsed time.
- **Incident closure** — Reconcile earlier orders and investigate unexpected duplicates. The owner permits new traffic while historical reconciliation continues only when duplicate effects are controlled and the recovery plan allows it.

If an application's service contract requires all earlier work to be reconciled before reopening, move that check inside the RTO clock. Record the decision in advance.

## 2. Measure the recovery point · 15 minutes

Assume the primary region becomes unavailable at **12:00:00 UTC**. The order acceptance ledger records a stable event ID, source partition, acceptance time and expected outcome. The recovery team compares it with durable records on the target. The exercise assumes a common clock, complete coverage from an agreed starting point and a validated way to reconstruct state at the common cutoff.

| Partition | Verified complete through, UTC | Exposure at interruption |
| --- | --- | ---: |
| p0 | 11:59:30 | 30 seconds |
| p1 | 11:58:30 | 90 seconds |
| p2 | 11:59:00 | 60 seconds |

**Which time can the whole service defend?** At 11:58:30 all three partitions have complete coverage. At 11:59:00 the team cannot make that claim for p1. The earliest verified cutoff is therefore 11:58:30. Subtract it from 12:00:00 to obtain 90 seconds of potential exposure, within the 120-second limit.

Averaging the three ages would give 60 seconds and conceal the weakest partition. Taking the newest event on the target could hide missing earlier events. For example, seeing a record accepted at 11:59:55 tells you little about an absent order from 11:57.

### What counts as evidence?

1. Establish the expected partition inventory and acceptance history independently of the destination.
2. Compare event identities and required content through each cutoff. For a quiet partition, establish that no events were expected during the idle interval. An old last record alone cannot tell you whether replication stalled.
3. Check relationships between records. If one business action spans several partitions, confirm that the recovery procedure can preserve its required effects together. Later records already present on some partitions need an explicit reconciliation plan.
4. Record missing evidence as unknown. Do not infer a complete recovery point from a healthy connector or two of three partitions.

The 90-second window measures the history exposed to reconstruction. Count actual missing events by comparing IDs. The window alone cannot establish a loss count.

## 3. Choose a replication strategy · 15 minutes

[Chapter 073](073-availability-zones-and-correlated-failures.md) covered failure within a region. A complete regional outage can make every local replica unreachable. Determine separately whether any persisted data was destroyed. With `acks=all`, the source partition leader waits for its in-sync replicas. An independent MirrorMaker 2 destination is outside that acknowledgement path.

| Option | What it provides | Evidence required for this service |
| --- | --- | --- |
| Multi-zone source cluster only | Local redundancy and leader recovery | Identify what remains accessible if the entire source region disappears |
| Periodic export and restore | Retained historical recovery points | Measure the oldest exposure between exports and time the complete restore |
| Asynchronous cross-cluster replication with a warm standby | A second cluster that receives selected events continuously | Verify coverage under load and test writer control, application startup and routing |
| Reconstruction from an independent ledger | A way to rebuild missing business events | Verify completeness, replay safety, throughput and downstream effects |

For this exercise, start with a warm standby fed by MirrorMaker 2 and retain the independent ledger for reconciliation. Keep the recovery writer inactive until the old writer has been prevented from accepting conflicting work. Maintain target capacity, schemas, permissions, credentials and application configuration. A working data copy alone cannot start the service.

### Can the mirror catch up?

During a five-minute link interruption, the source accepts 20 MiB/s. Assume the source remains accessible afterward and retains all required records. The backlog grows to 20 × 300 = **6,000 MiB**. When the link returns, the mirror sustains 30 MiB/s while new traffic continues at 20 MiB/s.

Only 10 MiB/s is available to reduce the backlog. Catch-up takes approximately 6,000 ÷ 10 = **600 seconds**, or ten minutes. At 20 MiB/s of mirror throughput the backlog would remain constant. These figures assume steady rates measured on the same byte basis and no partition bottleneck.

The five-minute interruption can already exceed the two-minute exposure budget. If the source disappears before copying resumes, the ten-minute estimate no longer applies. Independently verify whether the ledger can close the gap within the service contract. Escalate excessive exposure to the service owner under the agreed incident procedure. Asynchronous mirroring alone cannot promise a fixed upper bound during an unbounded interruption.

## 4. Time the recovery and run the worksheet · 15 minutes

The following drill uses the 90-second recovery point from Section 2.

| UTC | Milestone | Elapsed minutes |
| --- | --- | ---: |
| 12:00 | Service interruption begins | 0 |
| 12:02 | Alert reaches on-call | 2 |
| 12:05 | Incident commander authorizes recovery | 5 |
| 12:09 | Original writer confirmed inactive and blocked from returning | 9 |
| 12:14 | Target dependencies and consumer starting positions verified | 14 |
| 12:18 | Routing switches and the first test order succeeds | 18 |
| 12:23 | Five-minute load and customer-status verification completes | 23 |

The first successful order arrives inside the objective. The agreed service check finishes three minutes late. Starting the clock at authorization would omit five minutes of actual downtime.

Download [recovery-objectives.py](recovery-objectives.py) and run it from its directory. On Windows with the Python 3.11 launcher use `py -3.11 recovery-objectives.py`.

```bash
python3 recovery-objectives.py
```

The worksheet places the interruption at time zero. A coverage value of −90 means 90 seconds before interruption. A restoration value of 1,380 means 23 minutes afterward. The Boolean flag represents independent confirmation of cross-partition consistency. The script cannot supply that evidence itself.

```text
A | RPO 90s PASS | RTO 1380s MISS
B | RPO 180s MISS | RTO 900s PASS
C | RPO UNKNOWN | RTO 1080s PASS
D | RPO 120s PASS | RTO 1200s PASS
```

| Case | Decision |
| --- | --- |
| A | Shorten recovery by at least three minutes. Prevalidate target dependencies and repeat the timed drill |
| B | Service returns in 15 minutes, but p1 is three minutes behind. Investigate replication capacity and source coverage |
| C | The measured service interval is 18 minutes. Missing p1 evidence prevents an RPO conclusion or overall acceptance |
| D | Both measures meet their limits exactly. There is no spare time for unexpected delay |

Try these edits separately in a local copy.

- Change D's p1 value to `-121`. The recovery point misses by one second.
- Change A's consistency flag to `False`. All timestamps remain present, but the RPO result becomes unknown.
- Replace B's restoration time with `None`. The RTO result becomes unknown. In an ongoing incident, a known elapsed time beyond the limit already establishes a breach even before restoration.

## 5. Present the decision · 5 minutes

Submit the business tolerances, the weakest verified recovery point, the timed milestones and one improvement with an owner and a retest.

> The warm standby drill demonstrated 90 seconds of exposure against a 120-second objective. Service verification finished at 23 minutes against a 20-minute objective. The platform owner will move dependency checks into continuous readiness monitoring and repeat the drill at peak load. The service owner will review how to handle a link interruption longer than two minutes. We cannot yet accept this design against both objectives.

**Review question** — If the business changes the requirement to zero loss of accepted orders, what changes? Identify a durable record that survives the specified failure before acceptance is acknowledged. Verify its failure behavior and reconstruction path. Faster asynchronous copying alone cannot establish that guarantee.

**Lab observation.** MirrorMaker 2 copied four ordered records in each of three partitions with synthetic coverage ages of 30, 90 and 60 seconds. The oldest verified boundary determined the 90-second exposure. The timestamps were supplied by the exercise. Measuring replication performance requires independently timed observations.

### Primary references

- [AWS Well-Architected Framework, defining recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html)
- [Apache Kafka cross-cluster mirroring](https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/)
- [Kafka producer acknowledgement settings](https://kafka.apache.org/41/configuration/producer-configs/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 075, MirrorMaker 2 and offset translation](075-mirrormaker-2-and-offset-translation.md)
