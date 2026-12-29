# Chapters 021–030 · Storage, delivery and recovery follow-up

Reviewed the six numbered sections per lesson, the ten offline worksheets and the broker scenarios. Rechecked 60 existing [ledger](../../edition-2/source-review.csv) locators and added 32 points. The 92 locators cover all 44 chapter and URL pairs across 21 sources. Matched the rendered documentation with case, whitespace and markup normalized and checked the four linked Java files at Kafka 4.1.2. A matching locator identifies a passage to review. It cannot certify every claim on a page.

| Chapter | Evidence | Interpretation and limits |
|---|---|---|
| 021 | Exercised 810 time checks, 103 size targets and 100 sparse-index lookups. The broker advanced the readable start to 8 and kept end 12. | The strict time comparison uses the largest segment timestamp. A 40 MiB removal from 100 MiB meets a 60 MiB target but would undershoot 61 MiB. Physical deletion timing remains illustrative. |
| 022 | The scan retained offsets 4–7 with a null value for c2. The offline replay kept stale c2 when a snapshot missed the tombstone. | Rebuild in an empty view and reconcile at a consistent boundary. Expiry was simulated. |
| 023 | Checked 502 positions under three fault settings. After local eviction, hiding the remote segment blocked offset 0 while 11 remained readable. Restoring it recovered the original bytes. | The remote provider uses local files. Metadata failure is a worksheet case. No cloud storage was accessed. |
| 024 | Compared 1,331 checkpoint combinations. A separate read returned 42 while group progress stayed at 43. | A zero gap provides no proof of a payment. No group was reset. |
| 025 | Verified 84 linger and slot combinations. The Java burst averaged multiple records per request. Rejected fractional or boolean worksheet inputs for integer fields. | Equal slots and ideal readiness times cannot predict actual callback latency. |
| 026 | Java ProducerConfig agreed with the Python policy across 240 settings. The retry counter rose during a pause. The log contained A, B, A after a separate send. | The test did not isolate a lost acknowledgement. A second application submission can duplicate an operation. |
| 027 | Checked 16 completion and restart combinations. A failed receipt left 40 committed. The partial case committed 42 with client position 43. | Advance through completed work per partition. Check ownership before a delayed commit. |
| 028 | Tested eight completion sets and three handoff outcomes. The worksheet validates integer offsets before deduplication. CLI lag was one and the successor resumed at 42 and saved 43. | Sequential replacement was live. Ownership loss and ambiguous commits were simulated. |
| 029 | Checked 32 four-attempt sequences. A Kafka abort left client position 41 and group position 40. After repositioning, the commit saved 41. Both isolation views matched. | The independent SQLite charge survives stream rollback. No live fencing or ambiguous commit timeout was induced. |
| 030 | Five attempts produced three entries and 4,500 cents at 44. The changed amount held at 42 with 3,700 cents. | A synthetic operation ID and a dedicated SQLite ledger model one sequential worker. No payments were sent. |

## Recovery regression

The previous worker verified earlier receipts but allowed unrelated or future rows until final reconciliation. At checkpoint 41, pay-A must exist and pay-B may have committed before a crash. Pay-C cannot already exist in this isolated fixture. The worker now checks the recovery window and manifest amounts before any write.

Tested all eight subsets of the three intended operations at each of five checkpoints, plus an unknown ID and a changed amount at each checkpoint. Eight valid states completed at 44. The other 42 returned HOLD without any database changes. Eight earlier malformed or inconsistent checkpoint cases also passed. A shared ledger would need a worker-specific reconciliation scope.

## Reproduction

Follow the [pinned single-broker instructions](../storage/README.md) on Linux with JDK 21, confluent-kafka 2.12.2 and the Kafka 4.1.2 test storage JAR. The broker test uses the posting function with a real group. The offline test exercises the revised checkpoint worker. Run the independent Java matrix from the repository root after extracting the verified Kafka archive.

```bash
python3 -I kafka/edition-2/check-storage-delivery.py
java -cp "$KAFKA_HOME/libs/*" kafka/qa/storage/ProducerMatrix.java
```

[Captured checker, broker and matrix results](storage-followup-live.txt). The 94 rejected configurations were expected. The remaining 146 yielded 36 enabled and 110 disabled idempotence configurations.
