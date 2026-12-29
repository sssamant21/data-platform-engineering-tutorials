# Chapter 050 — Producer batching and compression

[Previous · 049](049-workload-profiles-and-benchmark-design.md) · [Master contents](MASTER-TOC.md#part-09) · Part 09 · Performance, capacity and cost

**60 minutes** · [Python 3.11+ compression lab](batch-compression.py) · No Kafka cluster required

## 1. Decide what to optimize · 5 minutes

During a promotion, the orders producer sends 30,000 events per second. The network team wants fewer bytes on the wire. The application team has little CPU capacity left. Both teams want to keep the p99 acknowledgement time at or below 50 ms and p99 delivery time at or below 200 ms.

**If compression cuts outbound traffic in half but producer acknowledgements get slower, should you enable it?**

You will estimate how quickly a partition accumulates data, compress two synthetic datasets locally and score a separate Kafka benchmark scenario. Keep the local measurements and the illustrative Kafka results separate.

## 2. Follow a record into a batch · 15 minutes

A **record batch** groups records for one topic partition. The Java producer can accumulate records while earlier requests are in flight. When it sends data, one Produce request can carry several batches for different partitions led by the same broker.

```mermaid
flowchart TD
    P["Producer"] --> A["Partition 0 batch"]
    P --> B["Partition 1 batch"]
    P --> C["Partition 2 batch"]
    A --> R["Produce request to broker 10"]
    B --> R
    C --> S["Produce request to broker 11"]
```

Compression operates on batches. Repeated field names and similar values in a batch can reduce the bytes needed to represent the data. Pooling records into fewer requests can also reduce request overhead. The producer spends CPU compressing and the consumer spends CPU decompressing.

| Kafka 4.1 Java producer setting | What it controls | What to watch |
|---|---|---|
| `batch.size` | Default batch size in bytes, 16,384 by default | Larger buffers can waste memory when many partitions receive little traffic. A large individual record can use its own batch. |
| `linger.ms` | Time the producer can wait for more data in a partially filled batch, 5 ms by default | A full batch can leave sooner. Backpressure can extend actual queue time. |
| `compression.type` | Producer codec, with choices including none, gzip, snappy, lz4 and zstd | Compare byte savings, CPU cost and latency on the same input. |
| `buffer.memory` | Approximate pool available for queued producer records | Memory pressure can block sends. Other producer allocations also consume memory. |

A batch size is not a maximum record-size policy. In this workload the 16 KiB values already consume the entire default target before keys, headers and framing. Expect individual oversized batches even with the default target. Check producer `max.request.size` and broker or topic size limits separately. Topic `compression.type=producer` retains the producer’s codec. Forcing another final codec can add broker work. Record the effective topic setting before comparing CPU.

### Estimate the fill time

Use the [Chapter 049 workload](049-workload-profiles-and-benchmark-design.md). Mean serialized value size is 2.2 KiB. Assume one producer, 12 evenly loaded partitions and no compression. Ignore keys, headers and framing for this estimate.

| Phase | Events/s per partition | KiB/s per partition | Time to accumulate 16 KiB | Time to accumulate 64 KiB |
|---|---:|---:|---:|---:|
| Steady, 10,000 events/s | 833.3 | 1,833.3 | 8.73 ms | 34.91 ms |
| Burst, 30,000 events/s | 2,500 | 5,500 | 2.91 ms | 11.64 ms |

For the steady phase, divide 16 KiB by 1,833.3 KiB/s and multiply by 1,000. At 5 ms, the average incoming volume per partition is only 9.17 KiB. Raising the buffer target to 64 KiB alone gives a lightly loaded partition little opportunity to fill it.

This is a continuous-rate estimate. Real records arrive in discrete sizes. The first record starts the wait, a 16 KiB value may fill a batch by itself, and a hot key can skew the rate. Multiple independent producers maintain separate accumulators. Verify the estimate against observed batch sizes and queue times.

## 3. Run the compression experiment · 20 minutes

Save [batch-compression.py](batch-compression.py) locally. Predict which input benefits most from grouping more records together.

```bash
python3 batch-compression.py
```

The script creates 1,200 values per dataset. Both contain 960 one-KiB values, 180 four-KiB values and 60 sixteen-KiB values. Each dataset totals 2,640 KiB. The first repeats a product code in synthetic JSON. The second uses deterministic random bytes. These are deliberately different extremes.

The script assigns values round-robin to 12 lists. Within each list it groups whole values up to a 16 or 64 KiB target. Each group is compressed independently with gzip level 6. It decompresses the warm-up output and checks the original bytes, then reports median process CPU time for five compression passes.

One Linux run with Python 3.12.16 produced the following output. CPU time varies by machine and run. Compressed sizes can vary by library version.

```text
input limit_KiB blocks ratio median_CPU_ms
orders 16 204 0.0104 7.77
orders 64 48 0.0057 7.62
random 16 204 1.0017 41.62
random 64 48 1.0006 53.80
```

Read the columns from left to right.

- **Blocks** counts gzip inputs. Moving from 204 to 48 blocks reduces the number of separate compression operations by about 76.5%.
- **Ratio** is total compressed bytes divided by total input bytes. A ratio of 0.0104 means approximately 1.04% of the original bytes remain. A ratio of 1.0017 means the output grew by approximately 0.17%.
- **Median CPU** measures process time spent encoding one entire dataset. Input construction and decompression checks run outside the timed section.

The repeated product code makes this example unusually compressible. Random input still costs CPU even though it barely changes size. In this run the larger random blocks used more CPU despite requiring fewer compression operations.

**Limits of the experiment.** The local script has no sender clock, Kafka framing, network, broker or consumer. It can always wait for the next value. Its byte targets and round-robin assignment simplify the real producer. Its overall ratio weights by bytes. Kafka’s `compression-rate-avg` averages batch ratios, so the two numbers can differ even on the same content.

**Check your reasoning.** Suppose a 1 KiB batch compresses to 0.8 KiB and a 9 KiB batch compresses to 1.8 KiB. Their ratios are 0.8 and 0.2. The simple average is 0.5, while the combined ratio is 2.6 ÷ 10 = 0.26. Use byte totals when estimating traffic savings.

## 4. Compare two producer configurations · 10 minutes

The following Kafka results are **fictional practice data**. Use a representative synthetic order corpus with the Chapter 049 size distribution, schedule, key sequence and phase boundaries. Keep the same input checksum across configurations. Hold partition count, TLS, quotas, producer count, consumer work, replication and durability fixed.

The first experiment changes the codec alone. These Java producer fragments show the settings under review. Keep the rest of the approved client configuration unchanged.

**Configuration A**

```properties
batch.size=16384
linger.ms=5
compression.type=none
acks=all
enable.idempotence=true
```

**Configuration B**

```properties
batch.size=16384
linger.ms=5
compression.type=gzip
compression.gzip.level=6
acks=all
enable.idempotence=true
```

Assume all scheduled IDs were reconciled, generator delay was within target and the steady and recovery phases passed. The table shows one matched 60-second burst for each configuration. Producer CPU is average process CPU seconds per wall second, expressed in cores. Outbound traffic is measured at the producer network interface dedicated to the exercise.

| Burst measure | A | B | Exercise target |
|---|---:|---:|---:|
| Acknowledged events/s | 30,000 | 30,000 | 30,000 |
| Outbound MiB/s | 66 | 30 | At most 40 |
| Producer CPU cores | 1.2 | 2.1 | At most 2.0 |
| p99 send to acknowledgement | 42 ms | 54 ms | At most 50 ms |
| p99 scheduled send to receipt | 175 ms | 192 ms | At most 200 ms |

**Worked decision — hold both configurations.** A exceeds the traffic budget. B reduces traffic by (66 − 30) ÷ 66 = 54.5%, but CPU use rises by 75% and p99 acknowledgement exceeds its limit by 4 ms. Here the acknowledged rate counts successful IDs scheduled in the burst divided by 60 seconds, including late callbacks before the drain deadline. Both configurations account for the offered cohort. This measure alone cannot show whether a backlog formed during the burst. These results reveal no maximum throughput because the generator never requested more.

For a follow-up, keep the codec fixed and compare 16,384 with 65,536 bytes at the same linger. Then test a different codec at a fixed batch size. Run three matched pairs per experiment, alternating order as in Chapter 049. Preserve each phase and repetition. Avoid selecting a winner from the best run alone.

## 5. Investigate and recover · 10 minutes

| Symptom | Evidence to collect | Decision |
|---|---|---|
| Larger buffers, unchanged throughput | `batch-size-avg`, `records-per-request-avg`, per-partition ingress | Check whether partitions receive enough traffic during the wait. |
| Rising acknowledgement latency | `record-queue-time-avg`, request latency, retries, throttling and CPU | Separate producer queueing from broker response time. Check tail samples too. |
| Producer calls blocking | `buffer-available-bytes`, `waiting-threads`, send call duration | Check active partitions, slow brokers and memory pressure before enlarging buffers. |
| Producer traffic falls, broker CPU rises | Effective topic codec, broker CPU and request timings | Investigate recompression and other concurrent broker work. |
| Acknowledgements healthy, receipts slow | Observer CPU, partition lag and processing time | Investigate the consumer before changing producer settings again. |

**Measured example.** In a separate 1,200-record trial with the repetitive orders corpus, the Java producer reported 2,794,917 outgoing bytes with A, 102,838 with B and 2,788,049 after restoring A. All records matched, but the gzip run had 44.78 ms of p99 generator delay. The baseline and rollback also missed the 5 ms scheduling limit at 16.19 and 7.36 ms respectively. Treat all three timing samples as invalid. A lower byte count cannot justify rollout. These are client totals across a short trial, including protocol overhead. They do not measure compressed log size or a sustained traffic rate.

**Rollback drill.** In a controlled canary, stop expanding the change if any agreed limit is breached. Restore the last approved producer settings through the application deployment process. If the earlier configuration also violates a hard limit, keep the promotion on hold and use the agreed traffic controls. Drain outstanding sends, reconcile uncertain event IDs and verify fresh metrics before reopening traffic. Never weaken acknowledgements to make a latency chart pass.

**Knowledge check**

1. If two producers split the same traffic equally and each sends to every partition, what happens to the estimated 16 KiB steady fill time per producer?
2. Why can a producer with `linger.ms=5` report 20 ms of queue time?
3. Does reducing bytes by 54.5% establish the same reduction in storage cost?

**Answers**

1. Each producer sees half the partition rate. The estimate doubles to about 17.45 ms using the unrounded rate.
2. The sender can face broker backpressure, throttling or other delays after a batch becomes eligible to send.
3. No. Storage depends on the final stored codec, replication, retention, indexes and other overhead. Measure stored bytes separately.

**Deliverable.** Submit your local results, the two failed configuration decisions and one follow-up experiment with a single changed variable. The Python lab generates values in memory and leaves no cluster resources.

## Primary references and validation

The course uses Kafka 4.1.2. The Python gzip lab ran locally on Linux. The 60-second comparison is a worked scenario. The separate 1,200-record runs verified delivery and a return to configuration A. All three missed the generator timing limit. Repeat the benchmark and rollback under a valid load profile before using the timing results.

- [Kafka 4.1.2 · Producer batch metrics](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/clients/producer/internals/Sender.java)
- [Apache Kafka 4.1 · Java producer settings](https://kafka.apache.org/41/configuration/producer-configs/)
- [Apache Kafka 4.1 · Producer metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Apache Kafka 4.1 · Topic compression and batch limits](https://kafka.apache.org/41/configuration/topic-configs/)
- [Python · gzip compression and decompression](https://docs.python.org/3/library/gzip.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 051, Consumer fetch tuning and parallelism](051-consumer-fetch-tuning-and-parallelism.md)
