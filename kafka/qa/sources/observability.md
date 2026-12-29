# Capacity and observability review · December 29, 2026

Reviewed 52 numbered sections, nine Python worksheets, 14 shell blocks, eight PromQL examples, 12 dashboard panels and the incident fixtures. The [source ledger](../../edition-2/source-review.csv) maps 70 points across all 55 chapter and reference pairs, using 37 distinct sources. Repeated references have separate entries where the passage or behavior differs. Pricing, machine capacity and service targets in the exercises are illustrative. Reference coverage describes the documented points and does not establish production readiness.

## Findings

| Chapter | Verification and decision |
|---|---|
| 051 | Confirmed six Java consumer defaults with the 4.1.2 client. The worksheet checked 512 combinations of assignment size, service time and traffic. The Java fixture now checks payload contents and reports the unrounded 5 ms scheduling decision separately from receipt latency. Two partitions per consumer are assigned manually. No group rebalance or external handler is exercised. |
| 052 | Compared queue, local and remote request timing with Kafka metrics and RequestChannel. The 32 to 4 ms change in average write latency makes storage contention a lead. The matched windows alone cannot isolate causality. The lab uses memory-backed storage. |
| 053 | Checked the largest-broker estimate, 8 MiB/s ongoing growth, 25% reserve and rounding. The baseline costs a fictional $5,436 per month and misses the four-hour objective. Kept the hypothetical transfer charge separate from MSK intra-cluster replication. No provider bill was measured. |
| 054 | Tested 324 combinations at the ISR, latency, drain and copy-rate boundaries. At 313 MiB/s gross the deadline fails. At 314 the projection passes. Timing and data integrity still require separate evidence. The supplied trials support holding the rollout. |
| 055 | Distinguished an unsuccessful scrape, a dropped target, an absent row and a missing counter. The active-only API result excludes dropped targets. Deduplicate observations by choosing the intended scrape job before summing per-series rates. |
| 056 | Checked unique panel IDs, layout, query mode, data source and the controller metric definitions. A target count below inventory leaves the remaining sums incomplete. A metadata high watermark of minus one is unknown. |
| 057 | Checked all 128 allowed completion patterns. On P0 the synthetic group commit is 104 and the first unfinished offset is 101. Zero committed lag cannot prove destination visibility. Reject future timestamps as freshness evidence. |
| 058 | All 24 event orderings reconstructed the same incident. Negative controls rejected a missing stage, an unexpected payload field and a changed span link. Correlation with the producer does not prove a destination write. No external tracing backend was queried. |
| 059 | Evaluated 4,096 nested deadline combinations. Promtool checked six rules and 40 alert expectations in nine scenarios. The new warning covers failed scrapes, missing counters and invalid or missing reconciliation time. A disappeared target requires inventory monitoring. No notification route was tested. |
| 060 | Checked all 34 half-minute slots and the 90/91-second boundary. SQLite reconciled 17,000 IDs, retained 1,000 misses after repair and detected the wrong-version control. At 09:10 UTC the page cleared with 250 updates still pending. At 09:17 the case was eligible for review only. |

## Reproduce

Follow the [isolated runner instructions](../observability/README.md) for the monitoring stack. Use JDK 21 and set KAFKA_HOME to the extracted Kafka 4.1.2 distribution. Run from the repository root.

```bash
java -cp "$KAFKA_HOME/libs/*" kafka/qa/sources/FetchDefaults.java
python -I kafka/edition-2/check-capacity-observability.py --promtool
python -I kafka/qa/observability/incident.py
python kafka/qa/sources/source_coverage.py
python kafka/edition-2/check-edition.py
python -B -m unittest discover -s kafka/edition-2 -p 'test_*.py'
```

The six defaults matched. Promtool 3.5.0 parsed all 20 dashboard and lesson expressions and both rule test files passed. All 37 edition tests passed. The structure check covered 120 chapters.

## Fresh isolated run

The [sanitized output](observability-live.txt) is from Kafka 4.1.2 with six brokers and three controllers, JMX Exporter 1.0.1, Prometheus 3.5.0 and Grafana 11.6.0. The initial Chromium launcher lacked its executable. A replacement browser crashed. A temporary wrapper recorded the render failure and continued the independent tests. The repository runner still fails on render errors. The earlier [historical results](../observability/results.txt) remain separate.

- The two fetch trials delivered all 1,200 IDs each. Generator p99 was 153.281 ms at the one-byte minimum and 30.120 ms at 65,536 bytes. Both exceed 5 ms. Repeat with isolated resources before choosing a minimum.
- Observed six heap gauges, process CPU, Produce timing and 60 iostat intervals. Six segment lengths matched the JMX log sizes at 10,530 bytes total. Broker 12 returned to full ISR across the 26 application partitions in 13.55 seconds with a new directory ID. This small test does not validate the four-hour capacity projection.
- Reconciled 308 messages. The dashboard imported and all 12 queries returned data. First-row values were 6, 3, 1 and 6. Both quorum commands verified cluster identity and follower replication. Three local OTLP spans verified the link, child relationship and retry event. The test did not deploy the Strimzi monitoring stack.
- With accelerated deadlines, a 180-second-old timestamp suppressed the budget alert and activated the warning. Fresh reconciliation cleared the warning and restored the burn alert. This short run exercises rule transitions. The sampled six-hour history and precise incident timeline were checked separately in Promtool and SQLite.

**Dashboard limitation.** A separate Grafana import against a local copy of the Prometheus data at 12:31:35 UTC reproduced the same first-row query values. Headless Chromium still crashed before the first title was verified. The earlier render result stands as historical evidence only. A fresh visual check remains pending.
