# Edition 2 · Chapters 021–030

The original worksheets remain usable offline. These supplementary tests use a single Kafka 4.1.2 KRaft broker and controller in one JVM. All partitions have one replica. The lab has no external payment service, cloud credentials or target cluster argument.

## Reproduce from the repository root

Use a trusted checkout on a disposable Linux host with Bash, Python 3.12 and JDK 21. The runner executes the chapter's Bash and Java snippets. It checks the binary archive against the foundations SHA-512 and pins the [Kafka test storage JAR](https://repo.maven.apache.org/maven2/org/apache/kafka/kafka-storage/4.1.2/kafka-storage-4.1.2-test.jar) by SHA-256 before use. Keep this test provider out of production.

```bash
python3 -I kafka/edition-2/check-storage-delivery.py
python3 -m venv /tmp/kafka-delivery-venv
source /tmp/kafka-delivery-venv/bin/activate
python -m pip install confluent-kafka==2.12.2
curl -fsSLO https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz
curl -fsSLO https://repo.maven.apache.org/maven2/org/apache/kafka/kafka-storage/4.1.2/kafka-storage-4.1.2-test.jar
python -I kafka/qa/storage/run.py kafka_2.13-4.1.2.tgz kafka-storage-4.1.2-test.jar
```

Only the first command is part of the static QA workflow for this batch. The live runner repeats it, checks the new cluster ID on loopback, pauses only the broker it started and removes the temporary directory on exit. A failed assertion or timeout fails the run. The [captured output](results.txt) follows execution order, allowing cleanup to proceed during producer testing.

## What the checks establish

| Chapter | Observation | Scope |
|---|---|---|
| 021 | Twelve writes rolled six segments. With 1,500,000 bytes of retention, start advanced to 8 and end stayed 12. Offset 0 failed with reset disabled. Offset 11 still matched. | Whole-segment deletion can leave more than the target. The sparse-index and time thresholds use the offline fixture. |
| 022 | Scanning from 0 after cleaning returned exactly 4, 5, 6, 7 before the roll marker. The first record carried a Kafka null for c2. | The reader distinguishes a null value from both empty bytes and a poll timeout. Expiry and stale snapshots remain worksheet cases. |
| 023 | Kafka copied closed segments to LocalTieredStorage. After local eviction, global bounds were 0 and 12. Hiding the remote base-0 file left 11 readable. The broker reported the missing file and returned the original bytes at 0 after restoration. | Separate directories on one filesystem. This tests the broker fetch path. Cloud access controls, latency, resilience and the Strimzi deployment remain separate. |
| 024 | A group committed 43. A manual read returned 42 while the commit stayed 43. | Zero lag cannot prove a receipt exists. Compare with the distinct missing-history mechanisms above. |
| 025 | The Java producer averaged more than one record per produce request to a single partition after warm-up and six rapid sends. | The worksheet's exact timing and byte model remain illustrative. |
| 026 | Explicit idempotence with acks=1 failed configuration. With all acknowledgments, a three-second broker pause increased the retry counter. Reading the entire log showed one A, one B and a second explicitly submitted A after the burst. | The pause does not establish exactly when the broker appended relative to a timeout. No claim of a specific lost acknowledgment or cross-session deduplication. |
| 027 | In the lesson Java loop a receipt failure at 42 left the commit at 40. Restart verified the two existing files and completed through 43. A separate partial commit saved 42 while the reader was at 43. | The file sink is a single-worker fixture. |
| 028 | The chapter CLI reported a stable receipts group, membership and lag 1. A replacement using the consumer protocol started at 42 and saved 43. | Sequential replacement on P0. Mid-flight revocation, concurrent scaling and lost ownership in the P1 timeline remain simulations. |
| 029 | An abort kept the group at 40 and position at 41. After repositioning, the chapter Java fragment committed the result and 41. Only the uncommitted view included the aborted output. | Explicit decisions only. Commit timeouts and fencing remain open. |
| 030 | The worker closed after posting B before committing 42. Reopening SQLite and the Kafka consumer repeated 41. Matching IDs yielded A 1200, B 2500 and C 800 cents with next 44. Changing A to 1500 at 42 held progress there with only A and B posted. | The live group test uses a controlled close. The offline exercise also uses child process exits. A provider would require its own reconciliation evidence. |

The first storage fixture used 4 KiB segments and failed broker configuration. The working lab uses 1 MiB segments with 480,000 bytes of padding per record and byte-based local eviction. The test does not change course cluster defaults.
