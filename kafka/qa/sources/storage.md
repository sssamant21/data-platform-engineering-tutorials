# Storage and delivery review · December 29, 2026

Reviewed 60 numbered sections, ten worksheets and the embedded client examples. The [ledger](../../edition-2/source-review.csv) maps 49 points to 21 destinations across all 44 chapter and reference pairs. Source search text locates the supporting passage. The timed schedules, traffic budgets and incident records are teaching inputs.

| Chapter | Verified result | Decision or limitation |
|---|---|---|
| 021 | A segment whose latest timestamp is 09:48 fails the strict one-hour test at 10:45 and passes at 10:50. Live size cleanup advanced the start to 8 with end 12. | A whole-segment check can leave excess bytes even after cleanup. The time schedule and sparse index are worksheet cases. |
| 022 | The live scan retained offsets 4–7 including a null value. In the worksheet an expired marker left c2 in the old snapshot. | A fixed end does not preserve prior versions during compaction. Reconcile at a consistent boundary. Tombstone expiry was simulated. |
| 023 | After local eviction, hiding the remote file blocked the cold read. Offset 11 remained readable. Restoring the file recovered offset 0. | The broker used a local test storage provider. The one-remote-partition limit is per fetch request. No cloud service was tested. |
| 024 | The live group stayed committed at 43 as a separate reader fetched 42. The worksheet distinguishes 33 expired positions, a compacted gap, three skipped positions and a 133-position remote interval. | A printed STOP is a finding even when the calculation exits successfully. No live group reset was performed. |
| 025 | A single-partition burst averaged multiple records per request. A later record can inherit a batch deadline. | The six-event worksheet models readiness times. It cannot measure network request count or callback latency. |
| 026 | All 240 producer settings matched the expected enablement or rejection. A broker pause increased retries. The full log showed A, B, A after a new application send. | The pause did not establish an exact lost-reply instant. Producer idempotence does not deduplicate application calls. |
| 027 | Receipt failure left commit 40. The retry completed through 43. In a separate partial test, commit 42 was behind position 43. | Use the first unfinished position per partition and verify ownership before a delayed commit. |
| 028 | The CLI showed lag one. A replacement consumer resumed at 42 and committed 43. | This was a sequential replacement. The partial revocation, lost assignment and unknown commit timelines are simulations. |
| 029 | Abort kept group progress at 40 while the client was at 41. Repositioning and committing advanced the group to 41. Only the uncommitted reader saw aborted output. | The test did not induce fencing or ambiguous commit timeouts. A Kafka transaction cannot reverse an independent provider operation. |
| 030 | Controlled redelivery produced five attempts, three ledger entries and 4,500 cents at 44. A changed amount held at 42 with 3,700 cents. | The lab uses SQLite and synthetic amounts. The new check assumes one sequential worker and a complete four-record input. |

## Reproduction and scope

The [fresh single-broker run](storage-live.txt) used the [pinned runner and dependencies](../storage/README.md) on Linux with JDK 21 and Kafka 4.1.2. It ran before the worksheet edits. The broker phase uses the unchanged posting function and a real group position. The revised worker simulates a separate checkpoint. Rerunning the offline suite exercised its controlled exits and eight new refusal cases, including a checkpoint beyond a conflicting duplicate. These tests require no provider credentials.

Run the following from the repository root with KAFKA_HOME pointing to the extracted 4.1.2 distribution.

```bash
python3 -I kafka/edition-2/check-storage-delivery.py
java -cp "$KAFKA_HOME/libs/*" kafka/qa/storage/ProducerMatrix.java
```

The Java check constructs ProducerConfig for the same combinations as the Python checker. Across three idempotence modes, four acknowledgement choices, four retry counts and five in-flight limits, the client rejected 94 configurations, enabled idempotence for 36 and disabled it for 110. The Java check does not send records.
