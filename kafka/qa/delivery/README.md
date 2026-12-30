# Kafka Edition 2 · Chapters 041–050

## Reproduction

Use a trusted checkout on disposable Linux with Bash, OpenSSL 3, JDK 21, Python 3.12 and enough memory for seven server JVMs plus clients. The first command is in curriculum CI. The live benchmark needs java on PATH with the JDK 21 compiler module available. It compiles Benchmark.java into a temporary directory before launching the measured JVM. The live runner verifies the binary archive against the foundations SHA-512. It accepts no target cluster and runs commands from these lessons.

```bash
python3 -I kafka/edition-2/check-maintenance-performance.py
python3 -m venv /tmp/ed2-delivery-venv
source /tmp/ed2-delivery-venv/bin/activate
python -m pip install confluent-kafka==2.12.2
curl -fsSLO https://archive.apache.org/dist/kafka/4.1.2/kafka_2.13-4.1.2.tgz
python -I kafka/qa/delivery/run.py kafka_2.13-4.1.2.tgz
```

The self-managed lab uses one controller and six brokers on loopback. The internal listeners require mutual TLS. An ephemeral lab certificate serves both the administrative client and servers. Sharing this certificate is specific to the isolated fixture. The application listener uses SCRAM-SHA-512 over TLS. Credentials and keys stay inside the test processes and temporary directory. Preserve only the sanitized results. Never deploy these settings or use real personal data.

## Observed scope

| Chapter | Evidence | Limitation |
|---|---|---|
| 041 | Broker 15 registered without changing any of six assignments. Explicit reassignment replaced 10 with 15 on P0 and P2. Verified full ISR, all assignments and values. | KiB payloads stand in for GiB replicas. The disk and transfer calculations remain offline. |
| 042 | Broker 10 stopped and returned. Both partitions served writes with two in sync and recovered to three. | This process stop does not exercise Kubernetes eviction or volume scheduling. |
| 043 | [Hosted listener run](https://github.com/sssamant21/data-platform-engineering-tutorials/actions/runs/52402272778) used the Chapter 016 Strimzi cluster. The reader reached bootstrap and the advertised host. With a nonmatching pool, DNS worked while TCP failed. The matching pool restored metadata access. | Adapted the peer to kafka-lab, dual and 9092. Single broker, no leader migration. |
| 044 | A Kafka listener accepted the expected IP and failed verification for a mismatched hostname. The separate rollover exercise covers two roots and three leaves. | No rolling Kafka CA change. |
| 045 | Fresh SCRAM clients authenticated over TLS. The retired credential failed with explicit authentication errors on two endpoints. | OAuth renewal and outages remain worksheet scenarios. |
| 046 | The six literal ACLs came from the lesson matrix. Ran both ACL listing commands, two allowed writes, two allowed reads and both directions of writer, reader-topic and reader-group denials. | A client authorization error cannot identify the rejecting protocol stage by itself. |
| 047 | Manually copied a synthetic record and its ordered headers to an independent DLQ. Advancing source log start to the end left both same-name headers readable in the DLQ. | No Connect worker, physical erasure, log purge or backup expiry verification. |
| 048 | Read E01–E12 in order with v1 owning the first two. Revoked its ACL and tested the original client before credential deletion. The follow-up matched the new Red write at the acknowledged offset 14, checked the end at 15 and confirmed Blue denial. Earlier logs cover the acknowledgement only. | Direct Admin API, accelerated sends. No User Operator, session inventory or production handoff SLA claim. |

For 043 the [isolated workflow](https://github.com/sssamant21/data-platform-engineering-tutorials/blob/5f4035fb8ca09915f71c97c527661c4d41eef469/.github/workflows/listener.yml) runs listener.sh from the course directory on a fresh hosted runner. Check for both the negative and positive controls in the log. A LIMIT line leaves enforcement unverified. The cluster was deleted after the test.

## 049–050 · Integrity and performance are separate decisions

[First run](first.txt) · [Repeat with calibration](repeat.txt) · [Listener checks](listener.txt)

The first local run used Linux, Python 3.12.16, confluent-kafka 2.12.2, OpenSSL 3, JDK 21 and Kafka 4.1.2. The six brokers and one controller share a host with the clients. The server JVMs each use two active processors and a 256 MiB maximum heap. The Java harness uses one monotonic clock and a separate thread for receipt. Inputs are the worksheet's 1,200 random or structured values in original sequence order, reused cyclically. The reported SHA-256 covers each value prefixed by a four-byte big-endian length. Every trial starts with a new topic, 12 partitions, three replicas, minimum ISR two and an empty end position. Records use explicit round-robin partitions. One observer reads all partitions. This differs from the lesson's production-sized test plan.

- **049.** Schedule 600 warm-up events, then 3,000 steady, 1,800 burst and 1,200 recovery events. Use 1,000 events/s except for a 3,000 events/s burst. The extra calibration trial in the second run uses four times the spacing with the same counts. A send runs late if the generator falls behind. No IDs are dropped to keep up. For each phase compute nearest-rank p99 for scheduling delay, send to callback and scheduled send to receipt. Above 5 ms generator p99, treat the phase as invalid even if every ID matches. Otherwise hold at acknowledgement p99 above 50 ms or receipt p99 above 200 ms.
- **050.** Run the two chapter property blocks on identical structured values at a scheduled 2,000 events/s, then restore A. Check every header ID, key, partition, payload, acknowledgement and partition end. The Java client metric counts outgoing bytes including protocol overhead. The tests do not measure physical disk savings or isolate producer CPU. There is no capacity or codec approval.

A successful program exit means the functional assertions passed. Inspect the phase labels even on exit zero. The revised runner also labels baseline, compressed and rollback using the unrounded timing limits. For historical logs lacking these labels check each delay first. A timing pass still leaves CPU and traffic limits to verify. Rerunning a slower workload cannot validate a faster one. A production decision still needs the full workload, isolated load generation, declared repetitions, resource telemetry and a valid schedule.

### Decision from the captured runs

The first run reconciled 10,200 records and the second reconciled 16,800, including the added calibration trial. The producer reported zero retries. All nine measured profile phases exceeded the scheduling limit. At quarter rate the steady, burst and recovery p99 delays were 28.07, 20.13 and 8.51 ms. Even the recovery receipt p99 of 59.35 ms cannot rescue this trial. Treat capacity as unresolved. Use isolated client resources and verify scheduling accuracy before increasing load.
