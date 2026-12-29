# Scaling, security and performance review · December 29, 2026

Reviewed 53 timed sections. The [ledger](../../edition-2/source-review.csv) maps 55 teaching points across all 55 chapter and reference pairs, with 36 distinct sources. Checked the passages against the cited versions, including release code for behavior that depends on the Kafka client, broker or Connect implementation. The exercise thresholds and workloads are course assumptions. Mapping a reference does not certify every claim that uses it.

## Evidence by chapter

| Chapter | Checks and conclusions | Limits |
|---|---|---|
| 041 | 252 combinations of rate, free space and window. Net 64 MiB/s clears 200 GiB in 3,200 s. The hour ends at 256.25 GiB. Broker 15 joined with no assignments before P0 and P2 moved. All six assignments and payloads checked. | Small payloads. No production copy rate or Cruise Control test. |
| 042 | Recomputed remaining ISR and stop decisions at eight observations. At 01:20 removing 11 leaves P1 with only 12. At 01:25 the 73-second age requires escalation. Both local partitions accepted writes with ISR 2 and recovered to 3. | Broker process stop only. No eviction, disk attachment or node patch. |
| 043 | Parsed the egress fragment. Both selectors are on one peer for TCP 9093. Rechecked the [hosted test](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52402272778/job/162093458436). DNS succeeded when TCP was blocked. Matching the peer restored metadata. The relevant scripts and manifest match the tested commit. | Earlier single-broker test adapted to port 9092. No new Kubernetes run, application delivery or leader migration. |
| 044 | Ran the local rollover worksheet and checked the Kafka endpoint against the correct IP and an incorrect DNS name. Separate trust-path, purpose and endpoint checks. | No operator CA replacement, revocation or production trust chain. |
| 045 | Checked 802 renewal budgets. At 200 seconds of remaining outage the example has zero slack. Verified SCRAM over TLS for four principals. | Token URL controls and the bearer model were source reviewed. No live issuer, refresh or reauthentication. |
| 046 | Validated the reader fragment against the Strimzi 1.0.1 KafkaUser v1 schema. Reproduced the wildcard exercise failure. Kafka enforced six literal grants with four positive checks and six denials. | No operator reconciliation or live prefix test. Denial does not establish the exact request stage. |
| 047 | Checked the five-copy register and malformed cases. Moving the start offset to 1 left a manual DLQ copy with both repeated headers. | No Connect worker, proof of physical erasure, expired backups or compliance decision. |
| 048 | Two valid row orders, 89 negative ledger tests, 243 combinations and an acknowledgement-only rejection. E01–E12 arrived. The original client lost access. Fresh old logins failed twice. The replacement could write Red and was denied Blue. | Hold retirement. The lab did not consume the final post-retirement Red write or prove every old session closed. Synthetic timing does not measure live continuity. |
| 049 | Checked nearest rank against 500 samples. The synthetic burst p99 is 310 ms even though pooled p99 is 180 ms. Evaluate each phase against generator and latency limits. | The scaled lab uses one host, six brokers and a 60-second observer cutoff from trial start. It does not reproduce the full 480-second schedule and drain period. |
| 050 | Rebuilt both corpora, checked 204 and 48 blocks at the two limits and decompressed each block. The Java harness now applies the unrounded timing tests to A, B and rollback. | Python gzip blocks differ from Kafka record batches. Client byte totals include protocol traffic. CPU headroom, disk savings and rollout remain unresolved. |

## Reproduction

Follow the [runner instructions](../delivery/README.md) on a disposable host. The [local Kafka output](delivery-live.txt) is separate from the hosted network test. Run the following from the repository root.

```bash
python -I kafka/edition-2/check-maintenance-performance.py
python kafka/edition-2/check-edition.py
python -B -m unittest discover -s kafka/edition-2 -p 'test_*.py'
python kafka/qa/sources/source_coverage.py
```

The offline checks passed, including Bash syntax for 11 examples and the listener helper. All 37 edition unit tests passed. The source inventory and structure checks cover 120 chapters.

Kafka 4.1.2 parsed all four properties fragments in Chapters 045 and 050 with the repository's PropertiesCheck restricted to these chapters and its expected count set to four. This checks syntax, names and values only.

**Benchmark decision.** All 16,800 records reconciled with zero reported retries. All nine measured windows exceeded the 5 ms generator p99 limit, including the slower calibration and the restored baseline. The lowest observed scheduling p99 was 22.83 ms. The controller also logged slow processing during setup. Do not attribute the timing to broker capacity or approve gzip. Repeat on isolated resources and check scheduling first.
