# Chapter 006 — Design an order event stream

[Previous · 005](005-partial-failures-time-and-event-ordering.md) · [Master contents](MASTER-TOC.md#part-01) · Part 01 assessment

**90 minutes** · Beginner · Paper and calculator · No software or accounts required

The store’s dashboard shows two payment notifications for one order. A developer suggests replaying yesterday’s orders through every application. The payments team asks you to review that plan before anybody acts.

**Your assignment** is to draw a design that lets the dashboard rebuild its history safely. Explain what happened to order `o42`, estimate when the dashboard will recover and write a short update for support. Use the evidence below. Open the worked solution after you have made your own decisions.

## 1. Read the case · 10 minutes

Checkout saves an order and returns an order number. The warehouse and the dashboard both need to see every order creation. The dashboard also displays payment status. A separate payment worker handles authorized requests to capture a payment.

There are two streams in this exercise.

| Topic | What a record means | Who reads it? |
|---|---|---|
| `orders.events` | A business fact, such as an order being created or a payment being captured | Warehouse and dashboard |
| `payments.requests` | An instruction to attempt one authorized payment | Payment worker |

A **capture** is the step that collects an authorized payment. A **capture ID** identifies the resulting operation in the payment provider’s records. An event reporting a completed capture gives the dashboard information. Processing that report must never initiate another charge.

### Evidence A · Dashboard input

This is a separate training snapshot from Chapter 002. The table contains all three arrivals for this order on the same date. Each row shows the complete business fields for this exercise. All timestamps are in UTC.

| Partition | Offset | Event ID | Order | State | Version | Business time | Capture ID |
|---:|---:|---|---|---|---:|---|---|
| 0 | 18 | e1 | o42 | Created | 1 | 12:00 | — |
| 0 | 19 | e2 | o42 | Paid | 2 | 12:01 | c7 |
| 0 | 20 | e2 | o42 | Paid | 2 | 12:01 | c7 |

### Evidence B · Payment worker

- In `payments.requests`, partition 1, offset 77 contains request `r9` for order `o42`. The worker’s committed next position is 77.
- The provider accepted the capture. The worker crashed before saving its result locally or committing further progress. Assume manual commits, one request processed at a time, a valid saved position, retained input and no other failures.
- The provider supports status lookup by request ID and protects identical retries under the same ID for 24 hours. These are assumptions about this fictional provider.
- The complete provider ledger for this order shows one successful capture, `c7`, for request `r9`. The order service later reconciled the status and recorded the Paid fact. The publisher’s attempt logs are unavailable.

### Evidence C · Dashboard recovery

Across all orders, the dashboard stopped processing for 120 seconds. It had no backlog before stopping. Arrivals stayed at 450 records per second. After restart, the dashboard can complete 750 records per second while work is waiting. Assume steady rates and evenly distributed work.

A separate reporting requirement calls for the previous 24 hours of events. A rebuild can start up to two hours late and take one additional hour. Preserve the entire requested input until the rebuild completes.

## 2. Draw the design · 20 minutes

Draw the order service, both topics, the payment worker, the provider, the warehouse and the dashboard. Label each arrow with the fact or instruction it carries.

1. Choose the key for `orders.events`. Explain why the same order can have several different event IDs.
2. Give the warehouse and dashboard independent consumer groups. Explain what happens if they share a single conventional group.
3. Add an isolated report reader. Mark the connections it must never use.
4. Explain what the customer can conclude from receiving an order number while the dashboard is offline.

## 3. Reconcile the evidence · 20 minutes

Write one answer per row. Include the offset, request ID or other evidence that supports each conclusion.

| Question | Your answer and evidence |
|---|---|
| How many stored order records, distinct business events and successful captures are there? | |
| Which two rows describe the same fact? Can you prove why they were published twice? | |
| What payment request can the worker read after restarting? | |
| How should it recover the result and when should it commit progress? | |
| What changes if the provider cannot confirm the result after its retry protection expires? | |

**Challenge:** A fourth row arrives with event ID `e2` and state Refunded. Decide whether to discard, apply or investigate it. Explain why.

## 4. Calculate recovery and plan the replay · 20 minutes

Calculate the backlog at restart, the rate at which it shrinks and the time to catch up while arrivals continue. Give the elapsed time from the beginning of the outage separately. Then repeat the prediction with processing capacity reduced to 450 records per second.

Work out the minimum history window for the reporting requirement. Name two reasons a topic might fail to provide all the required events even if the configured time window looks long enough.

Write a replay plan with a starting position, stopping point, comparison against an authoritative source and a condition for stopping the rebuild. Keep this historical replay separate from the live dashboard recovery calculation.

## 5. Communicate the decision · 10 minutes

Write three sentences for support. State what the evidence confirms, what remains uncertain and how the team will recover safely. Include a recovery estimate measured from a clearly named starting point.

## 6. Review and score · 10 minutes

<details>
<summary>Worked solution · open after completing the assignment</summary>

### Design

```mermaid
flowchart TD
    A["Order service"] -->|"OrderCreated and reconciled PaymentCaptured"| B["orders.events"]
    A -->|"Authorized request r9"| C["payments.requests"]
    C --> D["Payment worker"]
    D -->|"Capture or look up r9"| E["Payment provider"]
    E -->|"Reconciled status for c7"| A
    B --> F["Warehouse group"]
    B --> G["Dashboard group"]
    B --> H["Isolated report group"]
    H --> I["Temporary report table"]
```

Use `o42` as the order key. With stable key serialization, the same deterministic key-based rule, a fixed partition count and no overrides, the order’s events go to the same partition. The two state changes have separate identities, `e1` and `e2`. The event ID survives a retry.

Use separate groups such as `warehouse` and `dashboard`. In a shared conventional group, members divide the partitions. One application could miss events assigned to the other. The warehouse acts only on relevant facts and protects its packing operation against repeats. The report reader has read access to the order stream and writes only to a temporary table. It has no payment credentials, notification destination or permission to publish payment requests.

An order number confirms a saved order under this checkout contract. It says nothing about whether a capture succeeded or the dashboard has refreshed.

### Reconciliation

| Finding | Evidence and action |
|---|---|
| Three records | Offsets 18, 19 and 20 are distinct positions in partition 0. |
| Two distinct events | e1 created the order. Both e2 rows report the same version, state, timestamp and capture ID. Apply that fact once. |
| One successful capture | The complete provider ledger shows c7 for r9. The two notifications alone could never establish that count. |
| Cause remains open | The two offsets establish two stored copies. Without publisher evidence, a particular retry mechanism cannot be identified. |
| Restart at 77 | The worker can read r9 again. Its committed position belongs to the request topic, independent of the dashboard offsets. |

Look up `r9`. Since the ledger already confirms `c7`, save that result durably under `r9` without issuing another capture. Make repeated handling return the saved result. With the stated sequential processing and successful durable save, commit **78** explicitly as the next position for request partition 1. A poll may have returned later requests too. Committing the entire batch now could skip them. If the worker crashes again before committing, the durable mapping lets it recognize the completed operation.

Keep the request parameters with the saved result. If the same request ID arrives with a different order or amount, stop and investigate the conflict before reusing a result or calling the provider. If the provider cannot confirm the outcome and its protection window has expired, pause the affected work and escalate for reconciliation. Preserve the request and attempt evidence. Avoid a new request ID or a blind retry. Kafka offset commits alone cannot make an external payment and a local write atomic.

A Refunded row using `e2` conflicts with the existing fact. Preserve both observations and check the source. A genuine refund needs its own event ID and a later order version.

### Recovery calculation

| Quantity | Calculation | Result |
|---|---|---:|
| Backlog at restart | 450 × 120 | 54,000 records |
| Spare processing capacity | 750 − 450 | 300 records/s |
| Catch-up time after restart | 54,000 ÷ 300 | 180 seconds |
| Total time since outage began | 120 + 180 | 300 seconds |

The dashboard catches up three minutes after restart, five minutes after the outage began. At a capacity of 450 records per second, the backlog stays at 54,000 while arrivals continue at that rate. No finite catch-up estimate is justified in that case.

### Historical replay

The oldest required record can be **27 hours old** at completion, from 24 hours of input plus two hours of delay and one hour to finish. This is a planning minimum for a fixed report cutoff with aligned business and retention clocks. If timestamps differ or publication is delayed, account for that separately. A 27-hour retention setting alone cannot guarantee a complete report. Allow margin for operational delays and verify actual history before starting. A size limit can remove segments early. Compaction can remove earlier values for an order key. A complete history requirement calls for a source that preserves every required transition.

1. Define the report interval in UTC. Use a separate group and a fresh output table. Disable all external actions.
2. Verify the earliest available position for each partition against the required history. Capture an exclusive end offset per partition and protect the entire input range until verification finishes. Boundaries alone cannot prevent cleanup during the run. If reporting by business time, allow for late publications and reconcile against the source before declaring the interval complete.
3. Read from verified start positions, excluding the end offsets even when a poll crosses the boundary. Filter by business time within the UTC interval. If late events change the input, capture updated boundaries and reconcile again. For example, an order created at 23:59 UTC can be appended after a 00:01 order. Include the former in the earlier day’s report and exclude the latter. Compare unique event IDs, order states and capture IDs against source records. For the sample, expect one Created order and one Paid transition referencing c7.
4. Stop if source history is incomplete, facts conflict or live processing degrades. Keep the existing report in service until the rebuilt result passes comparison.

### Support update

> The payment provider confirms one successful capture for order o42. We found two copies of its payment event and are investigating why both were published. We expect the dashboard to catch up three minutes after restart at current rates and will rebuild the report separately with payment actions disabled.

</details>

### Scoring rubric

Award one point for each criterion met. Record the missing item when taking a deduction.

| Area | First point | Second point |
|---|---|---|
| Causal explanation | Explains the order key and event ID | Explains why readers need separate groups |
| Correct analysis | Computes backlog and recovery with units | Handles equal rates and calculates the replay window |
| Reproducible evidence | Reconciles records, events and captures using IDs | Defines replay boundaries and source comparisons |
| Failure handling | Recovers r9 safely and explains the next offset | Handles uncertain payment status and conflicting facts safely |
| Communication | Diagram separates facts, instructions and replay | Support update distinguishes confirmed facts, uncertainty and estimate |

**Pass with 8/10 or higher and no unresolved unsafe action.** A proposal to charge again solely because of a timeout, replay live payment instructions for reporting or skip an unresolved request needs correction before passing. Revise the affected step and explain how the revised design prevents harm.

For extra practice, revisit [cluster basics](001-what-is-apache-kafka.md), [event identity](002-when-a-business-event-becomes-a-record.md), [independent replay](003-requests-queues-and-replayable-logs.md), [backlog calculations](004-latency-throughput-and-backlog.md) or [uncertain outcomes](005-partial-failures-time-and-event-ordering.md).

## References

- [Apache Kafka 4.1 · Keyed events and partition order](https://kafka.apache.org/41/getting-started/introduction/)
- [Apache Kafka 4.1 · Consumer groups and committed positions](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Apache Kafka 4.1 · Delivery semantics and external systems](https://kafka.apache.org/41/design/design/)
- [AWS Builders’ Library · Request identifiers and safe retries](https://aws.amazon.com/builders-library/making-retries-safe-with-idempotent-APIs/)
- [Apache Kafka 4.1 · Retention limits and cleanup policies](https://kafka.apache.org/41/configuration/topic-configs/)

The provider contract, records and workload figures are synthetic. This assessment requires no live payment or Kafka activity.

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 007, Clusters, brokers and client discovery](007-clusters-brokers-and-client-discovery.md)
