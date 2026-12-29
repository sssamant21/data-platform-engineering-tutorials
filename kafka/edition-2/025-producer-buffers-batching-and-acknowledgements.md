# Chapter 025 — Producer buffers, batching and acknowledgements

[Previous · 024](024-investigate-missing-history.md) · [Master contents](MASTER-TOC.md#part-05) · Part 05 · Producers, consumers and delivery semantics

**60 minutes** · Producer investigation · Paper or [Python 3.11+ worksheet](producer-batches.py) · No cluster required

An order service logs “published” as soon as Java’s `send()` returns. Nine milliseconds later, its callback reports a successful write. During a traffic spike, some callbacks arrive hundreds of milliseconds later. The producer uses `linger.ms=5`. **Which timestamp belongs in the delivery report, and what explains the delay?**

Follow one event from the application to Kafka, predict how six events form batches and investigate a slow producer. Assume the Apache Kafka 4.1 Java client, a nontransactional producer and `acks=all` unless a question says otherwise.

## 1. Trace a single send · 10 minutes

The application creates event `e1` for order `o42`. The order ID is the key. The event ID stays in the payload so the team can reconcile uncertain outcomes later.

| Stage | What happens | Evidence available |
|---|---|---|
| Prepare | The producer obtains topic metadata, serializes the key and value into bytes and determines the partition. | The application can measure time spent inside the call and capture immediate errors. |
| Buffer | The producer appends the record to a pending batch for that topic and partition. | On the normal asynchronous path, `send()` returns a future that represents the eventual result. |
| Send | A background sender selects ready batches and builds requests for their destination brokers. | A batch can be ready while the sender is still waiting for a connection. |
| Replicate | The partition leader appends the batch. In-sync followers fetch the records. | The leader evaluates the requested acknowledgement conditions. |
| Complete | The client processes the response and completes the send result. | On success the callback receives record metadata. On failure it receives an exception. |

A **future** is a handle for checking a result later. A **callback** is code the producer invokes when the result is available. An application can use either mechanism to track completion. A returned future can already contain a failure. Inspect the result.

Use three distinct application observations. Record the send attempt, the final producer outcome and the downstream business outcome separately. For a successful acknowledged write, capture the event ID, topic, partition, offset and elapsed time. A shipping confirmation still requires evidence from the fulfillment system.

Keep callbacks short. Blocking database or network work on the producer’s I/O thread can delay other sends. Handle immediate call failures as well as asynchronous failures. At shutdown, stop accepting new work, allow outstanding sends to complete within the shutdown budget and account for unresolved IDs.

## 2. Distinguish a batch from a request · 10 minutes

A **batch** groups records for one topic-partition. A **produce request** goes to one broker and can carry batches for several partitions led by that broker. Two records sharing a broker can belong to different batches.

Suppose broker 3 leads P1 and P2 of the same topic. If both batches are ready together, the sender may include both in one request.

```mermaid
flowchart TD
    A["e1 and e3 for P1"] --> B["P1 batch"]
    C["e2 for P2"] --> D["P2 batch"]
    B --> E["One possible request to broker 3"]
    D --> E
    E --> F["P1 result"]
    E --> G["P2 result"]
```

Each partition has its own response status. If P1 meets its replication requirement and P2 falls below its minimum ISR, the request can produce different outcomes. Check each record’s completion.

| Java producer setting | Question it answers |
|---|---|
| `batch.size` | How many bytes should the producer normally allocate for a partition batch? |
| `linger.ms` | How long may the producer intentionally wait for more records to join an incomplete batch? |
| `buffer.memory` | How much memory is budgeted for buffered records across the producer? Compression and in-flight work can require additional memory. |
| `max.request.size` | How large can a client request be? Broker and topic limits also matter. |

The Kafka 4.1 Java producer defaults to a 16,384-byte batch size and a five-millisecond linger. A full batch can become ready sooner. At zero linger, records can still share a batch if they arrive before the sender drains it. A single large record may need its own larger allocation. Check request and broker limits before concluding that a record exceeds an allowed size.

## 3. Predict six arrivals · 15 minutes

Use a simplified model with whole milliseconds, integer partition IDs and a positive integer slot count. Each batch holds three equal-sized records. Its timer starts when the first record enters the empty batch. A full batch becomes ready immediately. Otherwise it becomes ready five milliseconds after the first arrival. At an exact tie the worksheet expires the previous batch first.

The model assumes instantaneous draining at readiness. Real Kafka uses bytes, record overhead, sender scheduling and broker conditions. The worksheet’s `--slots` option is a teaching aid. Kafka has no corresponding record-count setting.

| Admission time | Event | Partition |
|---:|---|---|
| 0 ms | e1 | P1 |
| 1 ms | e2 | P2 |
| 2 ms | e3 | P1 |
| 3 ms | e4 | P1 |
| 7 ms | e5 | P2 |
| 8 ms | e6 | P1 |

**Try it on paper.** Draw one queue per partition. When e3 arrives at 2 ms, does it restart P1’s timer? Which event fills P1’s first batch? Can e5 join e2?

Run from the Edition 2 directory. Windows users with the Python 3.13 launcher can substitute `py -3.13` for `python3`.

```bash
python3 producer-batches.py
python3 producer-batches.py --linger 10
python3 producer-batches.py --slots 2
```

The first command produces the following readiness times.

```text
3 ms | P1 | full | e1,e3,e4
6 ms | P2 | timer | e2
12 ms | P2 | timer | e5
13 ms | P1 | timer | e6
```

P1’s original deadline stays at 5 ms. Event e4 fills the batch at 3 ms. Event e1 waits three milliseconds, e3 waits one and e4 waits zero. All three share one batch. P2’s timer expires at 6 ms, one millisecond before e5 arrives.

| Trial | Batches | What changed? |
|---|---:|---|
| Three slots, 5 ms | 4 | P2 sends two separate batches in the model. |
| Three slots, 10 ms | 3 | e2 and e5 become ready together at 11 ms. The final P1 batch waits until 18 ms. |
| Two slots, 5 ms | 5 | P1 fills at 2 ms. The next P1 timer expires exactly when e6 arrives at 8 ms, so e6 starts a fresh batch under the tie rule. |

A longer linger reduced the batch count here. The simulation cannot establish how many network requests were issued or whether the change improved application latency.

## 4. Follow the acknowledgement clock · 10 minutes

Use this synthetic trace for e1. Times are elapsed milliseconds from the start of the application call. The record enters its batch at 1 ms, so the worksheet’s three-millisecond wait ends at 4 ms on this clock.

| Time | Observation |
|---:|---|
| 0 ms | The application calls `send()`. |
| 1 ms | The record enters the buffer and the call returns a future. |
| 4 ms | The batch fills and becomes ready. |
| 6 ms | The sender transmits the request. |
| 10 ms | The producer processes a successful broker response and invokes the callback. |

From the caller’s perspective, completion took **10 ms**. The call took 1 ms, the batch needed 3 ms to fill, the ready batch waited another 2 ms and the remaining 4 ms covered transmission, broker work and response handling. The nine milliseconds after return include all three later intervals.

[Chapter 020](020-replica-placement-and-in-sync-replicas.md) explains the replication condition. With three stable in-sync replicas, a minimum ISR of two and `acks=all`, all three must participate. With `acks=1`, the leader can reply after its local append. With `acks=0`, the client requests no broker acknowledgement and the returned metadata uses offset -1. An explicitly idempotent producer requires `acks=all`.

### Which timeout applies?

| Setting | Scope for a normal send |
|---|---|
| `max.block.ms` | Combined wait inside `send()` for metadata and buffer allocation. Time inside user serializers and partitioners is excluded. |
| `request.timeout.ms` | How long the client waits for a response to an individual request before taking the next action. |
| `delivery.timeout.ms` | Upper bound on reporting the delivery result after `send()` returns, including queueing, acknowledgement waits and retries. A record can fail earlier. |

For `request.timeout.ms=30000` and `linger.ms=5`, the delivery timeout must be at least **30,005 ms**. An explicitly configured 30,000 ms fails the configuration rule. Kafka 4.1.2 can raise an omitted delivery timeout when the default is too short for the configured request timeout and linger. Check the effective budget. The minimum valid value leaves little room for retries. A record can also join an older batch and inherit its earlier expiry, so a newly returned future does not guarantee a fresh full timeout. Choose a budget that fits the application’s recovery requirements.

## 5. Diagnose the traffic spike · 10 minutes

Compare two one-minute windows from the same producer client. These values are illustrative. The configured linger stayed at 5 ms.

| Producer metric | Baseline | Incident |
|---|---:|---:|
| `batch-size-avg` | 8,000 bytes | 15,800 bytes |
| `record-queue-time-avg` | 4 ms | 180 ms |
| `request-latency-avg` | 12 ms | 210 ms |
| `buffer-available-bytes` | 24 MiB | 1 MiB |
| `bufferpool-wait-ratio` | 0 | 0.18 |
| `record-retry-rate` | 0/s | 22/s |

**Would you change linger first?** The 0.18 wait ratio measures waiting time for buffer allocation, not the percentage of failed records. The producer is running short of buffer space while requests take longer and retries increase. Batches can remain queued beyond linger under backpressure. These averages describe different samples. Adding 180 and 210 cannot establish an individual event’s latency.

1. Compare application input rate, send-call duration, callback duration and final failures by client and destination. Check for slow callbacks or a change in record sizes.
2. Correlate slow requests with broker throttling, network errors, leader changes, replication health and disk latency. A single hot partition may explain a skewed result.
3. If pressure persists, use the application’s approved flow control. Preserve pending event IDs. A larger buffer can absorb a short burst but eventually fills if arrivals continuously exceed delivery capacity.
4. Reproduce with representative data in an isolated test. Change one setting at a time. Compare throughput, tail latency, retries, memory use and final delivery results under the same load.

For a timeout after transmission, preserve the event ID. The broker may have appended the batch before the response was lost. Chapter 026 examines why resubmitting the business event can duplicate work.

## 6. Check your understanding · 5 minutes

1. The service logs success immediately after `send()` returns. What evidence is missing?
2. P1 and P2 share a leader. Can their records occupy one record batch?
3. A producer spends 40 ms waiting for metadata before buffering. Which setting covers that wait?
4. The batch fills at 3 ms and the callback arrives at 20 ms. Does this prove the producer ignored its five-millisecond linger?

**Answers**

1. The application needs the completed result. With acknowledgements enabled, record the successful metadata or the failure. Downstream processing requires its own confirmation.
2. No. The sender may combine their separate batches in one broker request.
3. `max.block.ms` covers the metadata and buffer allocation waits inside the call.
4. No. Readiness, transmission and completion are distinct observations. Inspect queueing, request latency and retry evidence.

## Primary references

- [Kafka 4.1.2 · Delivery timeout validation](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/clients/producer/KafkaProducer.java)
- [Apache Kafka 4.1 · Java producer API, futures and callbacks](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/KafkaProducer.html)
- [Apache Kafka 4.1 · Producer configuration, defaults and timeout constraints](https://kafka.apache.org/41/configuration/producer-configs/)
- [Apache Kafka 4.1 · Producer monitoring metrics](https://kafka.apache.org/41/operations/monitoring/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 026, Retries, idempotence and ordering](026-retries-idempotence-and-ordering.md)
