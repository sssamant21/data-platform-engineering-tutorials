# Chapter 060 — Detect a delayed order pipeline

[Previous · 059](059-service-objectives-error-budgets-and-burn-rates.md) · [Master contents](MASTER-TOC.md#part-10) · Part 10 · Observability and service reliability

**60 minutes** · Capstone · [Incident timeline](delay-slots.csv) · [Python 3.11+ replay](delay-review.py) · [Required Chapter 059 calculator](budget-burn.py)

## 1. Take the on-call shift · 5 minutes

The first missed visibility deadlines occur during the 30 seconds immediately after 09:00 UTC. Brokers look healthy. A few minutes later the orders team receives a freshness page. When the alert clears, the incident lead asks whether every missing order has been restored.

**Your task is to establish three times** — when to page, when the last overdue order is confirmed visible and when the evidence supports a closure review.

This is a synthetic incident on the Kafka 4.1.2 course architecture. The offline replay evaluates exact counts and sends no notifications. Write a short incident log with UTC times, observations, decisions, owners and unresolved questions. Complete Sections 2 and 3 before checking the replay.

## 2. Evaluate the alert · 12 minutes

Use the [Chapter 059 objective](059-service-objectives-error-budgets-and-burn-rates.md). At least 99.9% of eligible order updates must become visible in the search index within 60 seconds of acceptance over a rolling 30-day window. Count each logical update once when its deadline passes.

| Exercise input | Value |
|---|---|
| Evaluation interval | 30 seconds |
| Eligible deadlines | 500 per interval, including six hours of healthy history before 09:00 |
| Previous misses and outstanding orders | Zero at 09:00 |
| First ten intervals | 100 newly missed deadlines per interval |
| Remaining intervals | No new misses |
| Fast page | Both 5-minute and 1-hour burn exceed 14.4× |
| Sustained page | Both 30-minute and 6-hour burn exceed 6× |
| Data quality | Scrape succeeds and the latest complete reconciliation is between 0 and 90 seconds old |

Each slot represents the preceding 30 seconds. Slot 1 ends at 09:00:30. At each evaluation, use only the slots in the relevant window. An order that becomes visible late leaves the outstanding queue but still counts as a missed deadline.

**Burn rate** = (misses ÷ eligible deadlines) ÷ 0.001. Use unrounded values for comparisons.

1. How many eligible deadlines fall in five minutes, one hour and six hours?
2. Compare the fast pair after eight and nine slots. Which evaluation first meets both thresholds?
3. Could the sustained pair fire during this incident? Calculate the maximum possible six-hour burn.
4. Work out the five-minute count at 09:09:30 and 09:10:00. What changed?

The page condition uses either complete pair. The [example Prometheus rules](order-freshness.rules.yml) have no additional pending duration. Actual Prometheus rates use sampled counters and extrapolation. Evaluation alignment, export delay and notification routing can shift real firing and receipt times.

If the burn page clears, check `LabOrdersReconciliationUnknown` and compare discovered targets with inventory. A changed label or a late total above the due total can suppress the page while orders are still delayed. Restore consistent measurements and confirm destination visibility against the ledger before declaring recovery.

## 3. Diagnose the incident · 13 minutes

Read the evidence in order. For each observation, record what it establishes and one uncertainty that remains.

| UTC | Evidence from the exercise |
|---|---|
| 08:58 | Search writer deployment completes. Its connection pool limit changes from 24 to 4. |
| 09:01 | All six broker and three controller scrapes succeed. The active controller reports six brokers. No offline or under-replicated partitions are reported. |
| 09:02 | Group lag is zero on partition 0. The oldest unfinished order there is 145 seconds old. |
| 09:03 | Writer pool usage is 4 of 4. Waiters rise from 0 to 86. Linked processing spans show connection acquisition delays and index timeouts. |
| 09:04:30 | The incident lead requests a paging decision. The reconciler’s last complete observation is ten seconds old. |
| 09:05 | The application owner restores the reviewed pool configuration after checking downstream connection capacity. Waiters begin to fall. |
| 09:05:30 onward | The recovery worker checks destination versions and repairs confirmed gaps. The ledger records unique updates verified visible after their deadlines. |

Use these checks to narrow the cause.

- **Collection.** Compare the [target inventory](055-jmx-prometheus-and-metric-collection.md) with observed targets. Check independent source demand, counter continuity and reconciliation time.
- **Kafka.** Use the [broker and controller dashboard](056-broker-and-controller-dashboards.md) to examine replication, leadership and missing telemetry. Healthy broker metrics cannot certify search visibility.
- **Consumer.** Compare [committed offsets and unfinished events](057-client-lag-and-event-freshness.md). Inspect whether work was durably handed off before offsets advanced.
- **Destination.** Follow [linked spans and sanitized logs](058-logs-traces-and-opentelemetry.md). Separate waiting for a connection from waiting for a reply to an issued request. An ambiguous write needs a destination check before replay.

**Decision exercise.** Choose a first action at 09:04:30. Explain why a group offset reset could repeat updates that were already applied. Decide what evidence you need before expanding a pool shared with other applications.

## 4. Replay recovery and test a blind spot · 15 minutes

Save [delay-review.py](delay-review.py), [delay-slots.csv](delay-slots.csv) and [budget-burn.py](budget-burn.py) together. The replay loads the preceding chapter’s calculation function. Use the supplied course files in a practice directory.

| CSV column | Meaning |
|---|---|
| slot | Consecutive half-minute interval number |
| late | New missed deadlines during the interval |
| repaired | Previously overdue updates verified visible during the interval |
| up | 1 for successful reconciler scrape, 0 for failed scrape |
| reconcile_age_s | Age of the last complete reconciliation in seconds |

The exact replay assumes a complete independent deadline ledger through each slot boundary. A scrape with a ten-second-old reconciliation cannot by itself establish coverage through that boundary. Treat actual firing times as separate measurements. The fixture assumes repairs apply only to the opening backlog. Outstanding at the end of a slot equals the previous outstanding count plus new misses minus repairs. A positive count keeps the incident open even when the burn alert is inactive.

```bash
python3 delay-review.py
```

The script prints state transitions only. The four burn columns are ordered from shortest to longest window.

```text
UTC state outstanding burn(5m/30m/1h/6h)
09:00:30 OPEN 100 20.00/3.33/1.67/0.28
09:04:30 FIRING 900 180.00/30.00/15.00/2.50
09:10:00 OPEN 250 0.00/33.33/16.67/2.78
09:12:00 WATCH 0 0.00/33.33/16.67/2.78
09:17:00 REVIEW 0 0.00/33.33/16.67/2.78
```

| State | Meaning for the incident lead |
|---|---|
| FIRING | The exact-count page condition is active with usable telemetry. |
| OPEN | There is unresolved work or a new deadline miss, even though neither page condition is active. |
| UNKNOWN | Scrape or reconciliation evidence is unreliable. Investigate monitoring and restart the recovery watch. |
| WATCH | Outstanding work is zero, the page is inactive and telemetry is fresh. Continue observing. |
| REVIEW | Five uninterrupted minutes have elapsed since entry into WATCH. Review the evidence before closure. |

If `LabOrdersReconciliationUnknown` fires, record UNKNOWN and reset the watch even if the budget alert has cleared. If both alerts are absent, verify the expected reconciler is still present before starting WATCH. The watch period is an exercise policy. It is independent of the Prometheus alert expression. A telemetry failure can suppress that expression. The reviewer explicitly marks such intervals UNKNOWN. A real system needs independent collection alerts. The offline ledger retains the underlying deadline counts for retrospective analysis even when a simulated scrape fails.

### Fault exercises

1. In a disposable copy, change the age in slot 29 from 10 to 91 seconds. At 09:14:30 the review becomes UNKNOWN. Fresh evidence at 09:15 restarts WATCH. The file ends before another five minutes pass. Hold closure.
2. Restore the original file. Change the repaired count in slot 24 from 100 to 99. The alert still clears, but one overdue update remains. The replay never reaches WATCH.
3. Restore the original file. Set the repaired count in slot 24 to 101. The script must reject an attempt to repair more events than were outstanding.

The reviewer checks totals. A real audit must also reconcile unique IDs and destination versions so that two repairs of the same update cannot hide a missing one.

## 5. Defend the timeline · 10 minutes

**First firing.** Five minutes contain 5,000 deadlines, one hour contains 60,000 and six hours contain 360,000. After eight slots the one-hour burn is 800 ÷ 60,000 ÷ 0.001 ≈ 13.33×. At 09:04:30 the one-hour rate reaches 15× and the five-minute rate reaches 180×. The fast pair fires. The six-hour rate peaks at 1,000 ÷ 360,000 ÷ 0.001 ≈ 2.78×, so the sustained pair never fires.

**First action at 09:04:30.** Page the orders responder. Have the search owner confirm downstream headroom and the application owner prepare the known-good pool configuration. Preserve retry state and check ambiguous writes before repair. A broad rewind could apply already visible updates twice.

**Alert clearance.** At 09:09:30 the five-minute window still includes the last 100 misses, a burn of 20×. At 09:10:00 those misses leave the window. The short burn reaches zero while the one-hour burn remains 16.67×. Ten repair intervals have processed 750 of 1,000 misses. **250 orders remain overdue.**

**Compare the sampled result.** Run the [Chapter 059 Promtool tests](order-freshness.test.yml) with time zero representing 03:00 UTC. The first test supplies one counter sample per 30 seconds. The alert is active at 09:04:30 and clears at 09:09:30, one evaluation earlier than the ledger decision. At 09:09:30 the five-minute range excludes the sample at 09:04:30. Its first included sample at 09:05 already includes the last 100 misses. The remaining counter samples are flat, so the rate sees no increase. The ledger still counts the slot ending at 09:05. Use deadline records to report actual impact.

**Application recovery.** Twelve intervals at 75 repairs each remove 900 orders by 09:11. No repair is recorded at 09:11:30. The final 100 are verified at 09:12. Five more minutes of uninterrupted observation lead to review at 09:17. All 1,000 historical misses remain in the 30-day calculation until their deadlines age out.

**Working diagnosis.** The reduced writer pool, growing connection queue, trace evidence and improvement after rollback support a destination-side bottleneck. Verify connection wait distributions, database or index service latency, concurrent workload changes and retry durability before assigning a final cause. Keep the pool within downstream limits. If restoring concurrency causes saturation, stop expanding traffic and coordinate a bounded recovery rate with the destination owner.

**Example update at 09:10 UTC**

> The freshness alert cleared after five minutes without new deadline misses. We have confirmed 750 late updates are visible and 250 remain outstanding. The search team is checking the remaining versions. The application team is monitoring connection waits and retry durability. We will start the recovery watch when all affected IDs are reconciled.

**Closure evidence.** Require healthy collection, an empty verified backlog, no duplicate effects, stable new traffic, a successful end-to-end probe and a named owner for the follow-up. The worksheet establishes eligibility for review. It cannot verify the live probe or side effects.

## 6. Score the capstone · 5 minutes

Award one point per demonstrated item in each row.

| Area | First point | Second point |
|---|---|---|
| Detection | Derives the first firing time | Explains why the sustained pair stays inactive |
| Diagnosis | Distinguishes group progress from visibility | Connects writer contention to trace evidence |
| Recovery | Reconciles 250 remaining orders at clearance | Separates final repair from closure review |
| Safety | Verifies ambiguous writes before replay | Holds closure when telemetry goes stale |
| Communication | Names an owner and next checkpoint | Preserves the historical deadline misses |

Pass with **8/10 and no unresolved unsafe action**. Rework any response that treats silence as recovery, resets offsets without reconciliation or records a timeout as proof of a failed write.

## Primary references and validation

Linux checks covered the 34-slot timeline, all four rolling windows, telemetry boundaries and malformed observations. A separate live Prometheus lab verified firing and stale-evidence suppression. An accelerated SQLite replay reconciled 17,000 synthetic IDs and caught a wrong destination version with unchanged totals. Alertmanager delivery and production destination recovery remain unverified.

- [Prometheus · Querying basics](https://prometheus.io/docs/prometheus/latest/querying/basics/)
- [Google SRE Workbook · Multi-window burn rates](https://sre.google/workbook/alerting-on-slos/)
- [Prometheus · Alert evaluation and pending duration](https://prometheus.io/docs/prometheus/latest/configuration/alerting_rules/)
- [Prometheus · Rate calculations and extrapolation](https://prometheus.io/docs/prometheus/latest/querying/functions/)
- [Kafka 4.1 · Committed position and restart behavior](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 061, Configuration sources and dynamic changes](061-configuration-sources-and-dynamic-changes.md)
