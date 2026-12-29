# Chapter 052 — Broker CPU, JVM, network and disk

[Previous · 051](051-consumer-fetch-tuning-and-parallelism.md) · [Master contents](MASTER-TOC.md#part-09) · Part 09 · Performance, capacity and cost

**60 minutes** · Incident exercise · [Synthetic measurements](broker-windows.csv) · [Python 3.11+ reviewer](broker-review.py)

## 1. Start with the symptom · 5 minutes

During an orders promotion, producer acknowledgement p99 rises from 22 ms to 96 ms. Average CPU across three Kafka brokers is 61% of their allocated capacity. An engineer suggests increasing every broker’s Java heap.

**Which broker would you investigate first, and what would justify changing its memory allocation?**

Your task is to locate the delay, compare two bursts at the same offered rate and propose one reversible experiment. Use the 50 ms acknowledgement target from [Chapter 049](049-workload-profiles-and-benchmark-design.md). All observations in this chapter are fictional.

## 2. Separate the stages of a Produce request · 15 minutes

A Kafka broker runs in a Java Virtual Machine (JVM). Network processors receive requests and send responses. Request handlers take work from a queue and perform operations such as appending records to the leader’s log. With `acks=all`, a successful write also requires acknowledgement from the in-sync replicas, subject to the minimum ISR setting.

A slow response can originate at several stages. Start with the Kafka 4.1 request metrics for **Produce** on each broker. Java Management Extensions (JMX) exposes these measurements. Your monitoring exporter may rename them.

| Metric | What it measures | Next question |
|---|---|---|
| `RequestQueueTimeMs` | Wait before a handler takes the request | Are handlers busy or unable to run? |
| `LocalTimeMs` | Time processing the request locally at the leader | Did append work, CPU demand or storage latency increase? |
| `RemoteTimeMs` | For Produce with all acknowledgements, a delay that can include waiting for followers | Are followers falling behind or experiencing network trouble? |
| `ResponseQueueTimeMs` | Wait for a network processor to pick up the response | Are network processors busy? |
| `ResponseSendTimeMs` | Time sending the response | Can the network and client accept data promptly? |
| `TotalTimeMs` | Overall broker request time | Does broker timing move with the client symptom? |

Kafka 4.1.2 calculates remote time from local completion to response completion after subtracting callback request time. Check `ThrottleTimeMs` and follower progress separately before attributing the entire interval to replication. A producer callback also reflects client queueing, transport and possible retries. Never add stage p99 values to reconstruct a request p99. Different requests can occupy the 99th percentile at different stages. Use the measured total or a correlated trace.

### Read four resource signals together

**CPU.** Express usage relative to an explicit denominator. A process using 2.48 core-seconds each second uses 62% of a four-core allocation. Check individual cores, runnable threads, container throttling and competing workloads. A busy handler can also be blocked on I/O. Low handler idle time alone cannot distinguish waiting from computation.

**JVM and memory.** The heap holds Java objects. Garbage collection (GC) reclaims unused objects and can pause application threads. Compare timestamped pauses, allocation rate, heap occupancy after collection, native memory and container pressure. Kafka also relies on the operating system’s filesystem page cache. Enlarging the heap inside a fixed memory budget can reduce space for that cache. An append can enter the page cache before physical writeback, so one acknowledgement does not imply one synchronous disk flush.

**Network.** Compare interface transmit and receive rates separately with usable bandwidth, packet drops, retransmissions and any provider limits. Include replication and consumer traffic. The Kafka metric `NetworkProcessorAvgIdlePercent` reports a fraction between 0 and 1. A reading of 0.44 means 44% idle time for that processor pool. It is not a measurement of available link bandwidth.

**Disk.** Match the Kafka log directory to its actual backing device. Linux `w_await` is average write request time in milliseconds, including queueing and service. `aqu-sz` is average device queue length. Examine both alongside throughput, IOPS, available space and any storage limits. A busy device with rising queue depth and rising latency deserves investigation. A single utilization percentage can mislead on devices that handle requests concurrently.

## 3. Compare matched windows · 20 minutes

### A. Inspect the evidence

The [CSV](broker-windows.csv) contains three 60-second windows, each with one row per broker. The test uses three brokers, 12 partitions, replication factor three, all replicas in sync and the same four-core allocation per broker. The two burst runs start from equivalent conditions with identical leader placement, keys, payloads, producer settings, TLS and consumer work.

- **steady** offers 10,000 events/s with no background job.
- **overlap** offers 30,000 events/s while a synthetic report job writes temporary files on broker 10’s backing volume.
- **isolated** repeats 30,000 events/s with the report job scheduled outside the measurement window.

The offered rate and producer acknowledgement p99 describe the whole run. They repeat on each broker row for convenience. Counting them three times would overstate the traffic. The remaining measurements are broker-specific. The exercise assumes aligned windows and fresh latency samples. In a live dashboard, verify histogram windows, collection timestamps and reset behavior before comparing charts.

| CSV field | Scope and unit |
|---|---|
| `events_s`, `ack_p99_ms` | Offered events per second and producer callback p99 in milliseconds |
| `queue_p99_ms`, `local_p99_ms`, `remote_p99_ms` | Broker Produce stage p99 values in milliseconds |
| `handler_idle`, `network_idle` | Request handler and network processor idle fractions |
| `cpu_pct`, `gc_max_ms` | Mean broker CPU as percentage of allocation and longest recorded GC pause in milliseconds |
| `tx_mib_s` | Mean interface transmit rate in MiB/s |
| `w_await_ms`, `aqu_sz` | Mean write latency and device queue length |

Before opening the answer, compare the three brokers during overlap. Identify the outlier and calculate how many events the harness schedules during one burst. Which CPU, GC and network observations weaken alternative explanations?

### B. Run the worksheet

Save [broker-review.py](broker-review.py) and [broker-windows.csv](broker-windows.csv) together. Run the following command from that directory.

```bash
python3 broker-review.py
```

Expected output follows. The last four lines compare the overlap window with the isolated window. The first comparison is client-wide. The remaining three concern broker 10.

```text
steady: ack p99 22 ms PASS | highest queue p99: broker 10 (2 ms, ties use lowest ID)
overlap: ack p99 96 ms HOLD | highest queue p99: broker 10 (34 ms, ties use lowest ID)
isolated: ack p99 39 ms PASS | highest queue p99: broker 10 (4 ms, ties use lowest ID)
ack_p99_ms: 96 -> 39 ms (-59.4%)
queue_p99_ms: 34 -> 4 ms (-88.2%)
local_p99_ms: 41 -> 8 ms (-80.5%)
w_await_ms: 32 -> 4 ms (-87.5%)
```

The script checks the expected identities, row counts, rates and units. PASS covers only the producer acknowledgement threshold. It does not evaluate the separate 200 ms delivery target, event reconciliation or replication safety.

### C. Defend the diagnosis

**First compare peers.** Each burst schedules 30,000 × 60 = 1,800,000 events. During overlap, broker 10’s queue p99 is 34 ms versus 4 ms on both peers. Its request handlers average 4% idle versus 38% and 37%. Local p99 reaches 41 ms versus 8 and 9 ms. Remote p99 stays within 9–10 ms across brokers.

**Then compare the same broker at equal load.** Broker 10’s device queue falls from 21 to 2 and its average write latency falls from 32 to 4 ms. Handler idle time recovers from 4% to 36%. Producer p99 falls by (96 − 39) ÷ 96 = 59.4%. Broker 10’s CPU changes only from 62% to 61%, its longest recorded GC pause stays at 6 ms and interface transmit rate changes from 90 to 91 MiB/s.

**Working diagnosis.** Shared storage contention on broker 10 is the strongest lead. The rise in write latency coincides with slower local processing and a growing request wait. The matched run supports separating the report job. It cannot establish the exact mechanism. The job also uses CPU and memory. The CSV lacks writeback stalls, throttling, receive rates, packet loss, broker total time and per-request traces.

**Fault exercise.** In a disposable CSV copy, change broker 10’s overlap `handler_idle` from 0.04 to 4. The reviewer should reject the units. Restore the original file. Next, change just one repeated overlap acknowledgement from 96 to 39. The reviewer should report conflicting producer observations. Never silently average inconsistent measurements.

## 4. Test the leading explanation · 10 minutes

In an approved isolated Linux lab with the sysstat tools installed, sample the mapped broker device during the test. The following command reads device statistics without generating a disk workload.

```bash
iostat -x -y 1 60
```

The first option selects extended statistics. The second skips the initial report covering time since boot. Capture the UTC start time and device mapping. A container view may hide host devices or show unrelated activity. Use infrastructure telemetry when the mapping is unclear.

Repeat the burst with the same report job running on independent storage. Keep its input, CPU allocation and schedule fixed. Confirm that the alternate volume does not share the original throughput cap. Compare three matched pairs in alternating order. Check the actual completed rate, producer retries, broker request timing, device queues, writeback stalls, GC pauses, CPU throttling and network errors.

| If the next run shows… | Investigate next |
|---|---|
| Device latency improves and the request queue recovers repeatedly | Storage contention. Compare a separate volume with a schedule change. |
| Device latency stays low but long pauses align with the spikes | JVM allocation, live heap after GC and memory pressure. |
| Remote time dominates and followers lag | Follower disk, replication throughput, packet loss and ISR changes. |
| Producer latency rises while broker timings remain flat | Client queueing, compression CPU, retries and the network path. |

Review [producer batching](050-producer-batching-and-compression.md) and [consumer processing](051-consumer-fetch-tuning-and-parallelism.md) when client measurements diverge from broker behavior.

## 5. Respond and verify · 10 minutes

1. **Contain.** Stop increasing test load if a partition goes offline, the ISR shrinks or a predefined resource limit is reached. In the exercise, coordinate with the report owner to pause or reschedule the competing job safely.
2. **Protect durability.** Keep producer acknowledgements and minimum ISR unchanged. Avoid deleting log segments, dropping filesystem caches or restarting brokers as diagnostic shortcuts.
3. **Verify.** Check that replication is healthy and handler idle time, write latency and queue depth approach their matched baseline. Confirm p99 acknowledgement at or below 50 ms, then check end-to-end latency and reconcile event IDs separately.
4. **Close or roll back.** If moving the job introduces a new bottleneck, stop the trial and restore its prior approved placement outside the peak window. Record any missed reporting deadline and the owner of the next test. Remove only disposable lab files.

**Example handoff**

> During the overlap test, broker 10’s average write latency reached 32 ms and producer p99 reached 96 ms. With the report job outside the burst, those values fell to 4 ms and 39 ms. Keep the jobs separated for the next test. The storage owner will check shared limits, and the application owner will verify delivery latency and event counts.

**Knowledge check**

1. Why does 61% average CPU fail to rule out a broker bottleneck?
2. Why can a larger heap make matters worse under a fixed memory limit?
3. Can the isolated run be declared a complete benchmark pass?

**Answers**

1. An average can hide a saturated core, throttling or a single busy broker. Threads waiting on I/O can also leave CPU available.
2. More heap can leave less memory for page cache and native allocations. Inspect GC and memory evidence first.
3. No. Only the acknowledgement target is scored. Completion, delivery latency and repeatability remain open.

**Deliverable.** Submit the outlier comparison, one alternative explanation, the next controlled test and a short handoff that separates observed facts from the proposed cause.

## Primary references and validation

The course uses Kafka 4.1.2. The local reviewer processed the synthetic windows on Linux. The lab collected JVM heap, process CPU time and Produce timing through JMX and ran the 60-interval iostat command. The data directory used memory-backed storage. Physical device behavior and production remediation remain unverified.

- [Kafka 4.1.2 · Request timing](https://github.com/apache/kafka/blob/4.1.2/core/src/main/scala/kafka/network/RequestChannel.scala)
- [Kafka 4.1 · Broker request metrics and idle fractions](https://kafka.apache.org/41/operations/monitoring/)
- [Kafka 4.1 · Filesystem caching and persistence](https://kafka.apache.org/41/design/design/)
- [Linux sysstat · iostat options and device statistics](https://man7.org/linux/man-pages/man1/iostat.1.html)
- [Oracle JDK 21 · Diagnosing G1 pauses when G1 is in use](https://docs.oracle.com/en/java/javase/21/gctuning/garbage-first-garbage-collector-tuning.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 053, Storage forecasting and cloud cost](053-storage-forecasting-and-cloud-cost.md)
