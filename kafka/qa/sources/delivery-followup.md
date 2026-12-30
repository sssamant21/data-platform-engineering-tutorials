# Chapters 041–050 · Scaling, security and performance follow-up

Rechecked the 59 existing [source locators](../../edition-2/source-review.csv) and added 32 for a total of 91 across 55 chapter and URL pairs and 36 destinations. Compared passages using normalized whitespace, markup and case and checked implementation details against the linked Kafka 4.1.2, kcat 1.7.1 and Strimzi 1.0.1 files. These are scoped checks across the 53 timed sections. The capacity assumptions, incident inputs and decision thresholds belong to the exercises.

| Chapter | Verification and decision |
|---|---|
| 041 | Adding broker 15 left assignments unchanged. The native tool moved P0 and P2 and the lab verified all six assignments, ISR and payloads. The worksheet now rejects missing, duplicated or mismatched source moves. Checked 252 budgets. At 64 MiB/s net, 200 GiB takes 3,200 seconds. The destination needs 256.25 GiB by the hour. The live payloads were KiB scale. |
| 042 | Recomputed all eight observations. At 01:20, taking down broker 11 leaves only 12 in sync on P1. At 01:25 the oldest item is 73 seconds old. Hold maintenance. In the separate process-stop test, both partitions accepted writes at ISR two and recovered to three. No node drain was attempted. |
| 043 | Parsed the TCP 9093 egress fragment and verified both selectors share one peer. The [earlier hosted run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52402272778/job/162093458436) used 9092. Its log confirms DNS succeeded with TCP blocked, then metadata worked after the peer matched. No new Kubernetes run or broker leader migration. |
| 044 | Nine local handshake cases and two purpose tests passed. The Kafka listener accepted the loopback IP and rejected an incorrect DNS identity. Operator CA rotation, revocation and intermediate-chain delivery remain open. |
| 045 | Kafka parsed both client fragments. Four principals used SCRAM-SHA-512 over TLS. Checked 802 renewal budgets. Zero slack at 200 seconds of remaining outage means HOLD. No OAuth issuer was contacted. |
| 046 | Validated the KafkaUser fragment against the pinned served and stored v1 schema. The worksheet reuses one rule snapshot across topic and group checks and validates unsupported rules even after a matching deny. Checked 16 writes and 64 topic/group combinations. The broker enforced six literal grants with four positive controls and six explicit denials. Prefix and wildcard tests were offline. |
| 047 | The source start reached the end at 1. The independent DLQ copy still had both same-name headers. The register correctly held the DLQ, worker logs and index backup for review. This was a manual synthetic copy. No Connect deployment or physical erasure was verified. |
| 048 | The original access phase verified E01–E12, rejection of the former client, fresh login failures on two brokers, a new Red acknowledgement and Blue denial. The revised phase also requires a matching receipt at the acknowledged Red offset with the expected log bounds. The fixture cannot certify real-time continuity or account for every pre-existing session. |
| 049 | Verified 500 nearest-rank samples and 100 payload totals. The worksheet now ends with HOLD for the 310 ms burst even though the pooled receipt p99 is 180 ms. A pooled result cannot clear a failing phase. |
| 050 | Kafka parsed both producer fragments. Round-trip checks covered both input corpora at 16 and 64 KiB, producing 204 and 48 value blocks per corpus. Python gzip blocks omit Kafka framing and timing. The live comparison uses the pinned Java producer. |

## Execution record

The [sanitized output](delivery-followup-live.txt) separates the initial run, the fresh access check and the benchmark retry. The tests used disposable loopback clusters, generated identities and synthetic data. No credentials or customer data are included.

- The initial run completed movement, maintenance, access and privacy. Profile and calibration reconciled 6,600 records each. Calibration reported 81 retries. All six measured intervals exceeded the 5 ms scheduling requirement. The Java source launcher then exited with an IllegalArgumentException from javac.launcher.Main. It provided no usable baseline, compressed or rollback results. The underlying cause was not established.
- The revised access scenario ran on a fresh cluster with five brokers. A new Red reader matched the exact synthetic value at partition 0, offset 14 after the v1 credential was removed. Bounds were 0 and 15. A fresh v2 Blue write was explicitly denied. The membership and session inventory remains outside the test.
- The first retry stopped before any measurement because the standalone javac executable was absent. The next isolated retry exposed a relative source path after changing the working directory. Both stopped before sending benchmark traffic. The benchmark now resolves the source path first, invokes the JDK compiler module with an explicit JAR classpath, compiles into a temporary class directory and runs the resulting class in its own JVM. For the retry, started broker 15 on a fresh five-broker fixture, waited for all six registrations and ran the benchmark phase with the same corpus and trial definitions. No reassignment or maintenance ran on the retry cluster.

Use the [delivery instructions](../delivery/README.md) to run the complete suite. The four Java property fragments were also parsed offline with PropertiesCheck.java restricted to Chapters 045 and 050 and an expected count of four. The read-only configuration check cannot validate endpoint availability, issuer behavior or authorization.

## Benchmark decision

The completed retry reconciled 16,800 records across five trials. All nine measured windows exceeded the 5 ms generator p99 limit, including the quarter-rate calibration. The initial and retry corpus hashes matched. The retry used two active JVM processors and TieredStopAtLevel=1. The first run and the retry are separate observations, not comparable repetitions.

| Trial | Records | Outgoing client bytes | Generator p99 (ms) |
|---|---:|---:|---:|
| Baseline | 1,200 | 2,774,294 | 46.61 |
| Gzip | 1,200 | 69,400 | 26.78 |
| Restored baseline | 1,200 | 2,774,330 | 71.34 |

**Hold promotion.** The smaller outgoing byte count on repetitive data cannot establish a latency or capacity win. Isolate the generator and observer from the brokers, check scheduling at the intended rate, then repeat the full workload with CPU and traffic measurements. The revised access and benchmark phases ran independently of each other. A single uninterrupted run of the revised suite remains open.
