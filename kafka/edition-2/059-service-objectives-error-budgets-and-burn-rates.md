# Chapter 059 — Service objectives, error budgets and burn rates

[Previous · 058](058-logs-traces-and-opentelemetry.md) · [Master contents](MASTER-TOC.md#part-10) · Part 10 · Observability and service reliability

**60 minutes** · [Python 3.11+ worksheet](budget-burn.py) · [Prometheus rule example](order-freshness.rules.yml) · No cluster required for the worksheet

## 1. Decide when to wake someone · 5 minutes

In [Chapter 057](057-client-lag-and-event-freshness.md), order E02 lacked confirmation 100 seconds after creation even though Kafka reported zero committed lag on its partition. In [Chapter 058](058-logs-traces-and-opentelemetry.md), a trace linked the event to a destination timeout.

**Does one late order justify an overnight page?** The order still needs reconciliation. The decision to interrupt an on-call engineer also depends on the service objective, how quickly the problem is spreading and what the responder can do.

In this exercise, measure the customer-visible outcome, calculate the remaining budget and evaluate two alert conditions. The traffic and thresholds are fictional.

## 2. Define the service contract · 15 minutes

| Term | Meaning | Orders example |
|---|---|---|
| Service level indicator (SLI) | Measured fraction of eligible events meeting a requirement | Fraction of accepted updates visible in the index within 60 seconds |
| Service level objective (SLO) | Target for the indicator over a defined window | At least 99.9% over a rolling 30 days |
| Error budget | Amount of failure the objective permits | 0.1% of eligible events |
| Burn rate | Observed bad-event fraction divided by the allowed bad-event fraction | 1% late on a 0.1% budget means 10× burn |

### Count each event once

Use a durable source ledger of accepted logical updates. For this exercise, acceptance time starts the clock. The visibility deadline is acceptance time plus 60 seconds. Group events by **deadline time** so that every counted update has had its full opportunity to complete.

1. Count a unique update once when its deadline passes. A retry of the same update adds no new eligible event.
2. Count it as good if reliable destination evidence shows visibility at or before the deadline. A result visible exactly at 60 seconds qualifies.
3. Count it as late if reliable observations establish that it missed the deadline. A repair 98 seconds after acceptance restores the customer outcome but preserves the original miss.
4. If source coverage or destination observations are incomplete, flag the interval as unknown. Preserve the affected cohort for reconciliation. Do not silently discard those events or publish a healthy score for that interval.

Chapter 057 starts its clock at creation. For E02, verify the acceptance time and check destination history before scoring a miss here. A timeout and missing confirmation alone leave the result unknown.

A source outage before acceptance needs a separate availability indicator. A deadline-based SLI can also miss an upstream failure that prevents all demand from reaching the ledger. Monitor source demand, heartbeats and oldest unfinished age alongside the budget.

### Work through a rolling window

Assume 43,200,000 deadlines in 30 days and 32,400 confirmed misses.

- Allowed misses = 43,200,000 × 0.001 = **43,200**.
- Good fraction = 1 − 32,400 ÷ 43,200,000 = **99.925%**.
- Budget consumed = 32,400 ÷ 43,200 = **75%**.
- Remaining allowance at this snapshot = 43,200 − 32,400 = **10,800 events**.

The rolling denominator and the misses change as older events leave the window. The remaining allowance is a snapshot. An event-based budget cannot be converted directly into minutes of downtime when traffic varies.

## 3. Calculate burn and evaluate a page · 20 minutes

A burn rate of 1× uses the allowed error fraction. A rate of 0× means no observed misses in a nonempty, fully measured window. A rate of 16× means the late fraction is sixteen times the allowance. An empty denominator has no defined burn rate.

The exercise follows the multi-window approach in the Google SRE Workbook. Evaluate each pair together. Either complete pair can trigger the page.

| Path | Long window | Short window | Both must exceed | Late fraction equivalent |
|---|---|---|---:|---:|
| Fast | 1 hour | 5 minutes | 14.4× | 1.44% |
| Sustained | 6 hours | 30 minutes | 6× | 0.60% |

The long window establishes impact. The short window checks whether the problem is still active. The comparisons are strict. Equality alone does not trigger either path.

**Where do those thresholds come from?** A 30-day window has 720 hours. With constant event volume, 14.4 × 1 ÷ 720 = 2% of the budget in one hour. Likewise, 6 × 6 ÷ 720 = 5% in six hours. At variable volume, use actual counts to estimate the budget share. A busy hour can consume much more than the time-based approximation.

### Score the spike by hand

All four windows end at the same instant. The short windows are already included in the long windows. Never add their misses together.

| Window | Eligible | Late | Late fraction | Burn |
|---|---:|---:|---:|---:|
| 5 minutes | 5,000 | 90 | 1.8% | 18× |
| 30 minutes | 30,000 | 480 | 1.6% | 16× |
| 1 hour | 60,000 | 960 | 1.6% | 16× |
| 6 hours | 360,000 | 1,440 | 0.4% | 4× |

The fast pair passes both comparisons. The sustained pair fails its six-hour comparison. **Page the orders on-call engineer.** The 960 misses in the last hour represent 960 ÷ 43,200 ≈ 2.22% of the 30-day allowance. If the hour is already included in the snapshot above, those misses are already part of the 32,400.

### Run the worksheet

Save [budget-burn.py](budget-burn.py) and run it locally.

```bash
python3 budget-burn.py
```

The worksheet uses exact fractions for comparisons. All four cases use the same eligible counts in the same window order.

```text
case | 5m 30m 1h 6h | decision
spike | 18 16 16 4 | PAGE
sustained | 7 7 7 7 | PAGE
subsiding | 1 10 16 4 | NO PAGE
boundary | 14.4 14.4 14.4 6 | NO PAGE
```

- **Spike** triggers the fast path.
- **Sustained** triggers the six-hour and 30-minute pair despite staying below the fast threshold.
- **Subsiding** has a high one-hour burn, but the five-minute rate has fallen to 1×. The six-hour rate is also below its threshold. Continue investigating open orders.
- **Boundary** is exactly at 14.4× for the fast pair and 6× for the long sustained window. Neither path fires.

**Fault exercise.** In a disposable copy change the boundary counts from `(72, 432, 864, 2160)` to `(73, 432, 865, 2160)`. The extra miss in each fast window moves both above threshold. Next set the first count to 433 while leaving the 30-minute count at 432. Expect a validation error. A five-minute subset cannot contain more misses than its enclosing 30-minute window.

## 4. Translate the decision into Prometheus · 10 minutes

The [example rule group](order-freshness.rules.yml) defines five recording rules (four burn rates and one evidence check), a budget alert and a reconciliation warning. A recording rule saves a query result as a new series. The budget alert evaluates the two pairs every 30 seconds. No extra `for` delay is configured. Actual notification timing also depends on collection, evaluation and Alertmanager routing.

This lab assumes one authoritative reconciler per pipeline, a stable instance and identical `job`, `instance`, `cluster` and `pipeline` labels on the two counters, the freshness gauge and `up`. Use job `order-reconciler`. Set the target labels during discovery. Keep event IDs out of metric labels.

| Application metric | Required behavior |
|---|---|
| `lab_orders_due_total` | Counter of unique deadlines evaluated with complete evidence |
| `lab_orders_late_total` | Counter of misses from the same population, initialized to zero even when no events are late |
| `lab_last_reconcile_seconds` | One pipeline-wide Unix timestamp of the last complete reconciliation across all expected partitions, refreshed on successful empty checks too |

The one-hour calculation uses the rate of late events divided by the rate of eligible events, then divides by 0.001. The example requires a positive denominator. Prometheus estimates counter rates from observed samples and handles resets. Exact ledger counts and extrapolated rates can differ around boundaries. Keep the ledger for reporting and use the rules for timely detection.

The recording rule `lab:orders_reconciliation:valid` returns 1 only for targets that pass all its checks. Publish both counters from the same starting point and reset them together. Current totals must be finite and satisfy `0 ≤ late ≤ due`. This snapshot check cannot prove that earlier samples shared a reset or that each increment was correct. Compare the increments with the deadline ledger when the rates look inconsistent.

Prometheus matches all labels except the metric name here. For example, adding a partition label only to the late counter breaks the division even if both counters exist. The evidence check requires both counters and the timestamp to match the target in `up` exactly. Fix the exporter or the aggregation contract before interpreting the result. A range can still contain usable old samples after a metric disappears. The rule also requires a successful scrape and a reconciliation timestamp between zero and 90 seconds old. An unhealthy reconciler can therefore suppress the burn alert. **Pair it with independent monitoring of missing targets, stale reconciliation, missing counters and unexpected loss of source traffic.** Review [Chapter 055](055-jmx-prometheus-and-metric-collection.md). A recovering reconciler that publishes a large backlog of counts at once can shift apparent burn into the wrong interval. Rebuild historical impact from deadline timestamps.

**When the page clears, check the warning.** `LabOrdersReconciliationUnknown` starts with the discovered targets in `up` and removes only those that passed the evidence check. A failed scrape still produces a series with value zero. Prometheus activates an alert for each remaining series, even one with value zero.

At 91 seconds, or with a future timestamp, treat the outcome as unknown. A fresh empty check with both counters present should raise neither alert when the windows have no traffic. The warning cannot detect a target after its `up` series disappears, a frozen counter behind a fresh timestamp or a failure of Prometheus itself. Monitor expected targets and independent demand separately.

Save the [synthetic rule tests](order-freshness.test.yml) alongside the rules. Run both checks with Prometheus 3.5.0 tools in that directory before adapting the example.

```bash
promtool check rules order-freshness.rules.yml &&
promtool test rules order-freshness.test.yml
```

Use a test notification receiver for any subsequent evaluation. A `severity: page` label only supplies routing information. Test the receiver and the recovery notification separately. For low-volume pipelines, model the effect of one failure and add an independent liveness check before adopting this policy.

## 5. Write an actionable page · 10 minutes

A useful notification tells the responder which service is affected, what changed and what to check first.

> **Orders freshness — fast burn.** In the last hour 960 of 60,000 updates missed the 60-second visibility objective. Burn is 16× over one hour and 18× over five minutes. Orders on-call should confirm reconciliation coverage, inspect the oldest unfinished event and check destination retries before replaying any records.

This example message includes counts from the ledger. The supplied rule emits a shorter summary and investigation instructions. Add links to your own restricted dashboards and runbook before routing it.

1. Confirm the alert and collection path. Compare acceptance rate, deadline counts, pending age and current deployment changes.
2. Identify the affected partitions and destination. Use the [trace investigation](058-logs-traces-and-opentelemetry.md) to check ambiguous writes.
3. Mitigate the confirmed bottleneck. Preserve pending work and reconcile event IDs. Avoid resetting offsets just to clear the graph.
4. Verify that both alert paths have cleared with fresh telemetry. Confirm the backlog is draining, separately track unresolved orders and update the 30-day budget.

**Knowledge check**

1. Can the service meet its 30-day objective while a fast-burn page fires?
2. What does a zero eligible count tell you about reliability?
3. Why can a resolved alert coexist with a customer still waiting for an order?

**Answers**

1. Yes. The exercise has 75% of the allowance consumed and a recent spike severe enough to page.
2. The fraction is undefined. Confirm whether the service is idle, the source has failed or collection is incomplete.
3. Recent deadlines may be healthy while an earlier missed update remains unfinished. Track the outstanding work independently.

**Deliverable.** Submit the deadline definition, budget calculation, four alert decisions and a short on-call handoff. Restore any edited practice copy. The worksheet sends no notifications.

## Primary references and validation

Linux checks covered 4,096 synthetic window combinations, three empty or partial traffic cases and six invalid inputs. Promtool 3.5.0 checked the rules and evaluated synthetic series. A live Prometheus server evaluated the rule group against accelerated synthetic counters. The burn alert fired. When reconciliation went stale, the warning fired and the burn alert cleared. Fresh evidence cleared the warning and restored the burn alert. This tests the data-quality gate. Notification routing remains unverified.

- [Prometheus · Unit testing rules](https://prometheus.io/docs/prometheus/latest/configuration/unit_testing_rules/)
- [Google SRE Workbook · Implementing SLOs](https://sre.google/workbook/implementing-slos/)
- [Google SRE Workbook · Multi-window burn-rate alerts](https://sre.google/workbook/alerting-on-slos/)
- [Prometheus · Alerting rules and the optional pending period](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Prometheus · Counter rates and evaluation time](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Prometheus · Logical operators and label matching](https://prometheus.io/docs/prometheus/latest/querying/operators/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 060, Detect a delayed order pipeline](060-detect-a-delayed-order-pipeline.md)
