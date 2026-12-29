# Chapters 051–060 · Capacity, telemetry and incident detection

Rechecked 75 existing [ledger entries](../../edition-2/source-review.csv) and added 31. The 106 points cover 55 chapter and URL pairs at 37 destinations. Matched passages with whitespace, case and markup normalized where necessary and checked pinned Kafka 4.1.2 implementation locators against the corresponding files. The edition now has 1,056 mapped points. Further claims can share a source. These counts describe the scope of the review.

| Chapter | Decision and evidence |
|---|---|
| 051 | A limit on records returned by poll leaves cached fetches possible. Verified the Java default of 500 and checked 512 combinations of members, service time, peak and baseline. Adding members beyond 12 partitions leaves idle members in this assignment. |
| 052 | Compared dequeue time, local handling and remote wait against RequestChannel. Read device busy time alongside queue depth and write latency. Rejected three inconsistent or invalid measurement rows. Memory-backed storage cannot establish physical disk performance. |
| 053 | Checked four storage and cost projections and two impossible inputs. A byte limit can constrain the replay window. Account for IOPS separately where priced. The 6,700 GiB and $5,436 baseline uses exercise prices. |
| 054 | Distinguished acknowledgement by all current ISR members from the minimum admission threshold. Checked 324 combinations including 313 versus 314 MiB/s gross copy throughput. Retain the hold pending measured recovery and integrity evidence. |
| 055 | Checked active versus dropped targets, up values, resets and missing observations. A missing slot breaks the worksheet baseline. Successful scraping alone cannot establish that application metrics can be joined. |
| 056 | Verified 12 panel IDs, layout, query modes and data source, and parsed all 20 panel and lesson queries. Reviewed the high watermark and below-minimum ISR implementations. Cross-check inventory before interpreting sums. |
| 057 | Verified 128 completion patterns. P0 has a zero group gap and unfinished work at offset 101. The CSV reader now rejects signs, separators and non-ASCII numeric fields. An empty completion is still valid. |
| 058 | Checked all 24 trace orderings and invalid link, missing stage and extra payload cases. Cross-checked every stage with the unmodified Chapter 057 ledger, including event identity, location, pending state and age. Reordering the ledger passes. Changed identity, swapped IDs, altered creation and unexpected completion fail. A timeout still needs destination reconciliation. |
| 059 | Checked 4,096 burn combinations and the no-traffic case. The old rules failed four alert expectations across three new scenarios. An extra label hid both alerts, an impossible late total produced a page without a warning, and a negative value failed to warn. The revised evidence rule requires exact target labels, sane current totals, successful scraping and an age of 0–90 seconds. Promtool 3.5.0 passed seven rules and 46 alert expectations across 12 scenarios. |
| 060 | The 34-slot incident replay retained 1,000 deadline misses among 17,000 IDs and detected a wrong destination version. A cleared page at 09:10 still left 250 pending. Check the evidence warning and target inventory before deciding that service recovered. |

## Reproduction and limits

Use the [lab instructions](../observability/README.md) and [sanitized output](observability-followup-live.txt). The separate loopback Prometheus test accelerates evaluation to one second. It requires exactly one firing alert after each transition, including returns to healthy evidence while burn continues. It tests the rule state, without routing to Alertmanager. The snapshot gate cannot establish a common reset history, detect every partial export or discover an absent target.

The 120-chapter static audit, 38 regression tests and local 126-page preview passed with 1,465 local links and 302 download links. This was a local build. The published site was unchanged.

## Fresh Kafka checks

The standard six-broker run did not complete. Controllers or a broker stopped on startup in several attempts. One run registered six brokers and scraped the targets but failed to confirm the expected producer offset within the check. An initial smaller run exported the spans but timed out in the group CLI.

For the isolated retry, used the [runtime harness](../observability/run.py) with in-memory overrides on Linux and JDK 21. Restricted the broker list to 10–12, retained three dedicated controllers and RF 3, set heap to 24–112 MiB with 512 KiB stacks, limited tiered compilation to level 1, and used a 10-second scrape interval with a 9-second timeout. Increased producer flush, watermark, poll and CLI timeouts. Queried the 12 saved panel expressions directly against Prometheus with three brokers expected instead of six. Grafana import, browser rendering and the original six-broker profile remain unconfirmed in this pass. Earlier [lab output](../observability/results.txt) is historical.

Kafka 4.1.2 and JMX Exporter 1.0.1 exposed the expected target and topic counts. The group CLI showed gaps of 0 and 2 after the test consumer closed. E02 was deliberately left pending behind the first commit in this isolated example. The OTLP receiver verified the producer link, child error and retry event. Both quorum commands confirmed cluster identity and two followers.

Each Java trial reconciled 1,200 IDs. Generator p99 delays of 52.395 and 40.441 ms both exceeded 5 ms. **Reject the comparison.** The timings cannot support selecting either fetch minimum. Measured three JVM heaps and 60 iostat intervals and reconciled six replica logs to 10,530 bytes. The pending-age series differed by 90 seconds. Stopping broker 12 produced a failed scrape, under-replication and partitions at minimum ISR with none below minimum.

After an empty-directory restart, all 26 exercise partitions regained full ISR in 16.54 seconds. This tiny synthetic sample cannot establish a production rebuild rate. With the published 30-second rule interval, stale evidence replaced the burn page with a warning. Fresh evidence restored the burn page because synthetic misses continued. No production destination, physical disk, cloud bill or notification receiver was tested.
