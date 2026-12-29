# Chapters 001–010 · December 29, 2026

Reviewed the six numbered sections in each lesson, including worked answers, operational advice and inline examples. The [ledger](../../edition-2/source-review.csv) identifies 54 representative checks against 24 destinations. All 49 chapter and reference pairs are mapped. A point can cover a group of related statements. The fictional provider contract, rates, identifiers and failure schedules are exercise inputs, not Kafka guarantees.

| Chapter | Source interpretation and exercise result | Limit or operational decision |
|---|---|---|
| 001 | Two partitions at replication factor two give four copies. After stopping broker 2, partition 0 stayed on 1 and partition 1 moved to 3. | Leadership needs an eligible copy and working control plane. One host does not demonstrate independent failure domains. |
| 002 | Three arrivals at 18–20 represent two IDs. The decoder rejects conflicting payloads. Compare decoded data separately from Kafka metadata. | An outbox requires one database transaction. The lab did not execute that transaction or a payment. |
| 003 | The two groups recovered at 19 and 21. A rebuild from 18 left existing progress alone. HTTP 201 and 202 have different completion semantics. | Queue redelivery and history loss are models. Check the source cutoff and reject invalid starts. A valid position alone cannot prove completeness. |
| 004 | The synthetic spike leaves 90,000. Net drainage of 300/s takes 300 s. A 180 s deadline requires 1,100/s. Live offset distance declined from three to zero. | Client lag, committed distance and end-to-end latency have different boundaries. No sustained throughput benchmark. |
| 005 | Five observations, four event IDs. Version two preceded one in the live log. The Python model tests all 120 permutations. | A repeated ID requires a payload check. Source versions establish business order under the stated contract. No conclusion about actual charges. |
| 006 | Request 77 was redelivered and the worker committed 78. Catch-up takes 180 s after the 120 s outage. Preserve at least 24 + 2 + 1 hours plus margin. | Provider protection is fictional. Resolve the original request before retrying. Reconcile late business events even with fixed offset bounds. |
| 007 | A seed exposed three brokers. An unusable alternate endpoint blocked partition 1 while the primary route worked. | Test the same broker and listener. The local fault tests reachability, not production DNS or TLS. |
| 008 | Both partitions had an 18. A read-committed seek to zero returned two across an aborted transaction and a marker. | The compacted 18 to 20 gap is a separate paper example. The live test did not run the cleaner. |
| 009 | The 4.1.2 client reproduced the 4.1.0 source calculation for four sample IDs and the empty string at three and four partitions. | The mask is not absolute value. Do not generalize these routes to another serializer or partitioner. |
| 010 | With minimum two, all-ISR writes succeeded at two and failed at one. Restoring three in-sync replicas preserved all three receipts in order. | Check leadership before interpreting broker counts. No unclean election, physical disk loss or controller majority loss was tested. |

## Reproduction

Use the [foundation runner](../foundations/README.md) with the pinned Kafka 4.1.2 distribution. The live run started at cf4a95b before prose edits. The embedded programs and Java fixtures were unchanged. The offline suite was repeated against the revised lessons. Tests ran on Linux with Python 3.12.16 and OpenJDK 21. Windows launcher examples were inspected only. The live runner also exercises later chapters. Those results do not extend this source review beyond Chapter 010.

[Live output](foundations-live.txt) · [Revised lesson digests and offline results](foundations-offline.txt)
