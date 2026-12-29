# Chapter 115 — Business requirements and architecture decisions

[Previous · 114](114-review-a-google-cloud-deployment.md) · [Master contents](MASTER-TOC.md#part-20) · Part 20 · Enterprise architecture and final project

**60 minutes** · Professional · [Project brief](order-brief.json) · [Python 3.11+ calculator](order-brief.py)

## 1. Turn a business promise into a test · 5 minutes

Checkout has accepted an order for $25.99. The dashboard still shows yesterday's total. A support engineer asks whether replaying the order could count the sale twice.

Your final project is to answer that question with evidence. Build a pipeline from a committed order to a dashboard, interrupt it, replay the input and demonstrate that every accepted order contributes exactly once to the reported count and value. The dashboard has no authority to charge a customer.

Use the platform you studied in Part 17, 18 or 19. This worked design uses Apache Kafka with Strimzi on Kubernetes. A managed implementation must identify the equivalent controls and any unmet requirements. All numbers below are proposed teaching targets. Record deviations before testing.

## 2. Write the acceptance agreement · 15 minutes

Treat the source database transaction as the point of acceptance. Give each order one immutable acceptance event. Use UTC throughout and verify clock synchronization before measuring delay. Record the owner who can accept or reject each result.

| Accountable team | Requirement | How to decide |
|---|---|---|
| Checkout | One acceptance per order | Enforce a unique order ID and stable event ID. Compare accepted rows with outbox entries. |
| Data engineering | Accurate analytics after retries and replay | Reconcile IDs, order count and sum of USD cents over the same closed interval. Investigate every difference. |
| Dashboard | Peak p95 visibility delay at most 2,000 ms and oldest outstanding order age at most 30 seconds | Measure from source commit to first visible sink effect. Include pending orders in the freshness check. |
| Security | Synthetic internal data only | Inspect sample records, keys, headers, logs and exported evidence for fields outside the approved contract. |
| Platform | Replay 48 hours in one hour while live orders continue | Fix the source boundary at replay start, time the isolated rebuild and reconcile its results. |
| Platform | Regional RPO of 60 seconds and RTO of 15 minutes | Compare the oldest complete recovery boundary across partitions and the time to verified service restoration with the outage time. |
| Product owner | Decide whether to release | Review results, missing evidence, risk owners and fallback conditions in Chapter 120. |

For the peak measurement, collect every order committed in the 15-minute burst. Sort the completed delays and take the observation at rank ⌈0.95 × count⌉, counting from one. Keep measuring until the cohort is accounted for. A missing order blocks a pass even if the completed subset looks fast. Sample the oldest outstanding order every second and record the maximum observed age. Report any monitoring gaps. Treat missing samples as incomplete evidence. The one-second check can miss a short excursion between observations, so retain the individual delays as well.

**Example.** One missing $25.99 acceptance and one duplicate $25.99 acceptance leave both count and total unchanged. Compare stable event IDs and their payloads before trusting either aggregate.

### Classify the data

Reuse [Chapter 085's event contract](085-event-contracts-and-schema-registries.md). The Kafka key is the UTF-8 order ID. The value contains only the following synthetic fields.

```json
{
  "event_id": "evt-42-1",
  "order_id": "ord-42",
  "amount_cents": 2599,
  "currency": "USD"
}
```

Keep source commit times in a separate test ledger keyed by event ID. Keep names, addresses, payment details and credentials out of the workload. Only the CDC publisher writes to the acceptance topic. The analytics identity reads through its approved group. Give the replay job a separate group and an isolated output. Document evidence retention and the person responsible for removing the lab data.

## 3. Record the architecture decisions · 15 minutes

An architecture decision record captures a choice, the reason for it, its cost and the condition that would cause the team to revisit it. Save the following decisions with your deployment revision.

| Decision | Reason | Failure or tradeoff to test |
|---|---|---|
| Commit the order and an outbox row in one PostgreSQL transaction | A committed acceptance leaves a durable publication record even if the publisher is down. | Stop capture, accept synthetic orders and verify that the backlog clears after restart. Monitor retained source logs and disk use. |
| Use change data capture (CDC) to publish outbox inserts to `orders.accepted` | The connector can resume from its recorded position. | A restart can repeat delivery. Map the outbox to the agreed key and payload, then check for missing or changed IDs. |
| Start with twelve partitions keyed by order ID | Keep related records together and allow parallel processing. | Measure skew and hot keys before changing the partition count. |
| Use replication factor three, minimum ISR two and producer `acks=all` | Preserve a write threshold with one replica unavailable when all three began in sync. | Check placement, leader availability and actual acknowledgments. A second unavailable replica can stop writes. |
| Store processed event IDs and update dashboard totals in one sink transaction | A repeat after a crash can be identified before it changes the total again. | Commit the sink, interrupt the consumer before its offset commit and verify exactly one effect on restart. |
| Retain 60 hours of events for a 48-hour replay requirement | The nominal 12-hour margin must cover capture timestamp skew, detection, startup and replay delays. | Verify effective time and size limits, available disk and the oldest readable order during peak load. |

The **outbox** is a table of events waiting for publication. CDC reads committed changes from the source. A consumer can see the same event again, so the sink must compare a repeated ID with the original content. An exact repeat leaves the aggregate unchanged. A different amount under the same ID requires investigation. A new event ID for an already accepted order also violates this project's business rule.

The ledger of applied IDs must cover every supported retry and replay path. An isolated rebuild starts with its own empty ledger and totals. Compare the rebuild against the source before any replacement of live results.

**Regional recovery remains a separate decision.** Three replicas in one Region cannot prove the regional objectives. Identify a recovery location, independent source of history, writer fencing mechanism and owner for the return to service. If the lab has one Region, label regional evidence simulated or pending.

## 4. Derive the load profile · 15 minutes

Download [order-brief.json](order-brief.json) and [order-brief.py](order-brief.py) into one directory. The brief is a versioned input for Chapters 116–120. Keep a copy of the exact revision used by each test.

The synthetic workload averages 100 events/s outside a single 15-minute peak of 400 events/s. The peak replaces the baseline for those 900 seconds. Assume 1,024 bytes per record for capacity planning. Measure the actual serialized size later. Do not pad the business payload with unapproved fields.

```bash
python3 order-brief.py
```

Expected output

```text
Peak events: 360,000
Replay events: 17,550,000
Replay payload: 16.737 GiB
Minimum whole replay rate: 4,875 events/s
Concurrent replay and peak live reads: 5,275 events/s
```

| Calculation | Result |
|---|---:|
| Peak cohort, 400 × 900 | 360,000 events |
| Baseline outside the peak, 100 × (172,800 − 900) | 17,190,000 events |
| Replay input, baseline plus peak | 17,550,000 events |
| Replay consumption over 3,600 seconds | 4,875 events/s |
| Replay plus one live consumer group at peak | 5,275 events/s |

The one-hour clock includes setup and reconciliation. Reserving five minutes for those steps raises the minimum processing rate to 5,319 events/s (17,550,000 divided by 3,300, rounded up). The last figure assumes a steady replay while another live peak occurs. It counts reads by two groups. Producer traffic, protocol overhead, replication and other consumers require separate accounting. The payload figure covers one logical copy of the 48-hour input. It cannot size a broker disk by itself.

**Challenge.** In a copy of the brief change `replay_deadline_seconds` from 3600 to 1800. The required replay rate doubles to 9,750 events/s while the historical event count stays fixed. Combined peak reads rise to 10,150 events/s. Restore the original brief before continuing.

The calculator checks the example contract, owner fields and selected arithmetic constraints. It never sends records. A small development run can test correctness, but record its actual scale and leave the full performance objective pending.

**Ordering decision.** This fixture permits one acceptance per order. A repeated event ID with the same payload can be ignored after its effect commits. A second event ID for that order violates the fixture. If updates are introduced, define a per-order sequence and a gap policy at the source before changing the sink. Partition order cannot repair an out-of-order relay.

## 5. Hand the design to the build team · 10 minutes

Submit your brief, the decision table and one example of a requirement you would refuse to mark complete without more evidence. Keep a record with the requirement, owner, expected value, observed value, environment, UTC interval, revision, evidence location and status.

| Chapter | Evidence to collect |
|---|---|
| 116 | Version-controlled manifests, component versions, effective topic settings and baseline health |
| 117 | Source orders, outbox rows, published IDs, sink effects and reconciled totals |
| 118 | Peak cohort, p95 delay, oldest pending age, replay rate and incident timeline |
| 119 | Upgrade record, recovery timestamps, integrity checks and unresolved recovery risks |
| 120 | Release or hold decision, evidence gaps, fallback owner and conditions for reconsideration |

**Worked decision.** Proceed to the isolated build. The proposed workload and ownership are documented. Throughput, fault tolerance and recovery remain unverified. A successful calculator run establishes the test inputs only.

**Lab observation.** The replay-only floor was 4,875 events per second. Adding 400 live events per second gives a peak demand of 5,275. That peak and the 5,050 hourly average in Chapter 120 answer different questions. The average assumes only fifteen minutes at peak.

### Primary references

- [AWS Prescriptive Guidance — Transactional outbox and duplicate delivery](https://docs.aws.amazon.com/prescriptive-guidance/latest/cloud-design-patterns/transactional-outbox.html)
- [Apache Kafka — Replication and topic retention settings](https://kafka.apache.org/41/configuration/topic-configs/)
- [Apache Kafka — Delivery semantics and external systems](https://kafka.apache.org/41/design/design/)
- [AWS Well-Architected — Recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/reliability-pillar/disaster-recovery-dr-objectives.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 116, Build the order platform](116-build-the-order-platform.md)
