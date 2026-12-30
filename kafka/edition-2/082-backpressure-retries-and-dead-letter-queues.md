# Chapter 082 — Backpressure, retries and dead-letter queues

[Previous · 081](081-debezium-snapshots-and-transaction-logs.md) · [Master contents](MASTER-TOC.md#part-14) · Part 14 · Kafka Connect and change data capture

**60 minutes** · [Python 3.11+ sink exercise](sink-error-policy.py) · No Kafka cluster required

## 1. Decide what failed · 5 minutes

The orders sink stops advancing at offset 11. One responder wants to skip the record. Another wants to retry it until the database recovers. What evidence would change your decision?

Compare two incidents on the same partition.

| Observation | Incident A | Incident B |
| --- | --- | --- |
| First failure | Value converter cannot parse truncated JSON | Database rejects a connection before the write |
| Scope | One record fails a repeatable offline parsing check | Several tasks using the same database report connection failures |
| Destination probe | Healthy | Unavailable |
| First action | Preserve the original record and check ordering requirements | Investigate destination health and limit retry pressure |

A **retry** repeats an operation that could succeed later. A **dead-letter queue (DLQ)** is a separate topic where failed records can be retained for diagnosis and repair. **Backpressure** occurs when a slower stage limits upstream progress. In a Kafka pipeline, producers may continue publishing while a sink falls behind.

## 2. Measure the backlog · 10 minutes

A source produces 120 records per second. A slow sink applies 80 per second. Assume one destination operation per record, no skips, steady rates and an initially empty backlog.

| Period | Calculation | Result |
| --- | --- | --- |
| Five minutes of degraded service | (120 − 80) × 300 | 12,000 waiting |
| Two more minutes with no writes | 120 × 120 | 14,400 additional |
| Total outstanding | 12,000 + 14,400 | 26,400 records |
| Recovery at 200 writes per second | 26,400 ÷ (200 − 120) | 330 seconds, or 5 minutes 30 seconds |

The sink must process new arrivals while draining old work. Returning to 120 writes per second would leave the backlog unchanged. Check destination capacity before increasing task parallelism. Extra database connections can make an overloaded destination slower.

Compare these observations over the same interval.

- **Consumer group progress** — Check committed offsets and log ends per partition. Offset differences measure positions and can differ from exact business record counts.
- **Connect task activity** — `sink-record-active-count` in Kafka 4.1.2 sums positive differences between consumed and committed positions for tracked partitions. It excludes unread work and can include completed writes awaiting offset commit. Offset gaps can distort the record count.
- **Destination health** — Compare successful operations, pool waits, write latency and errors. Confirm whether timed-out operations actually committed.
- **Error handling** — Compare changes in `total-records-skipped`, `deadletterqueue-produce-requests` and `deadletterqueue-produce-failures`. An attempted DLQ write alone does not establish that a record is available for repair.

Check the age of the oldest outstanding work against source topic retention. If the backlog continues growing, escalate before the required records expire.

## 3. Choose a response by failure stage · 15 minutes

### Conversion or transformation

A converter decodes Kafka bytes into Connect data. A transformation can modify that data before it reaches the sink. If a required JSON value ends halfway through a field, retrying identical bytes with the same parser cannot repair it.

Check the converter configuration and recent producer changes. If every record starts failing after a deployment, suspect an incompatible format or configuration. Stop broad skipping and investigate the common cause. A DLQ can fill rapidly while a dashboard shows apparently healthy consumer progress.

### Destination write

A sink task receives a collection of records in `put()`. A connector can signal a temporary failure with Connect's `RetriableException`, allowing the worker to redeliver the batch. A plugin may also implement its own retries. Check the installed connector's behavior and coordinate retry budgets across the driver, plugin and worker.

A lost response after a database commit is different from a connection refusal before execution. If a batch partly succeeded, replaying it can repeat effects. Use stable event IDs and verify durable outcomes as in [Chapter 080](080-source-and-sink-connector-lifecycles.md).

### Read a proposed sink configuration

The following fragment is for an isolated exercise with independent events and a pre-provisioned DLQ. Review it before deciding whether its skip policy fits your service.

```properties
errors.retry.timeout=30000
errors.retry.delay.max.ms=5000
errors.tolerance=all
errors.deadletterqueue.topic.name=lab.orders.sink.dlq
errors.deadletterqueue.context.headers.enable=true
errors.log.include.messages=false
```

| Setting | Interpretation |
| --- | --- |
| `errors.retry.timeout` | A 30-second retry budget for eligible operations handled by the framework's retry mechanism. The default is zero |
| `errors.retry.delay.max.ms` | Maximum configured delay between retries in that mechanism. Kafka Connect 4.1.2 randomizes the delay only when the calculated backoff exceeds this maximum |
| `errors.tolerance` | The default `none` fails the task on an unhandled record error. Here `all` permits skipping eligible failures |
| DLQ topic and context headers | Specify the reporting topic and attach diagnostic context such as the original topic, partition, offset and failure stage |
| `errors.log.include.messages` | Keeps the optional record details out of Connect's error log messages. Review plugin logs separately |

With the example settings and enough time remaining, consecutive waits start at 300, 600, 1,200, 2,400 and 4,800 ms. The next calculated delay is 9,600 ms, so Connect draws a wait from 0 through 4,999 ms. It shortens any wait that would extend past the retry deadline. Do not use this sequence to predict sink batch redelivery.

The framework retries an operation that throws Connect’s `RetriableException`. Tolerating a conversion error does not make it retriable. At the separate `put()` boundary a retriable batch failure pauses fetching across the task’s assignment during redelivery. Other partitions on that task can stall too.

The 30-second setting does **not** impose a universal deadline on every database call or every batch redelivery. A sink plugin can use `ErrantRecordReporter` to report individual problematic records. Check whether the plugin supports it and which errors it reports. An arbitrary exception from `put()` may still fail the task.

Protect the DLQ as carefully as the source. It can carry the original bytes and sensitive diagnostic headers. Restrict access, set a retention period that allows repair, verify storage capacity and assign an owner to monitor failed reports.

## 4. Run the sink exercise · 20 minutes

Download [sink-error-policy.py](sink-error-policy.py). Run it from its directory. On Windows with the Python 3.11 launcher, substitute `py -3.11` for `python3`.

```bash
python3 sink-error-policy.py
```

The input is one synthetic partition with IDs a, b, c and d at offsets 10 through 13. In malformed cases the bytes at 11 are truncated. The first delivery attempt plus two retries is a local teaching rule. Each failed write in this model occurs before any side effect. The script uses no network, real timer or Kafka client.

```text
malformed REVIEW next=14 applied=acd dlq=[11] retries=0
transient REVIEW next=14 applied=abcd dlq=[] retries=2
outage HOLD next=11 applied=a dlq=[] retries=2
dlq-down HOLD next=11 applied=a dlq=[] retries=0
ordered HOLD next=11 applied=a dlq=[] retries=0
```

The `next` number is the next position the exercise considers safe under its own policy. The script does not commit a group offset. The `dlq` list contains only the offsets of simulated confirmed reports. REVIEW invites a human evidence check.

| Case | Why the decision differs |
| --- | --- |
| malformed | Independent records may continue after confirmed quarantine. Offset 11 still needs repair |
| transient | Two attempts fail before the third succeeds. All four events reach the destination |
| outage | The retry budget is exhausted. Preserve offset 11 for recovery. The record has no demonstrated format problem |
| dlq-down | The exercise cannot confirm quarantine. Advancing would leave an unresolved gap |
| ordered | Later operations depend on the failed record. Hold at 11 even with a healthy DLQ |

Compare the two cases below on their own.

```bash
python3 sink-error-policy.py --case malformed
python3 sink-error-policy.py --case ordered
```

**Why would ordering matter?** Suppose offset 11 creates an order and offset 12 ships it. Replaying creation after shipment can leave an invalid history. If the events are unrelated, the service owner might permit later work to continue. When order matters, choose a policy that preserves the dependent sequence before allowing the connector to skip records.

The model requires UTF-8 JSON with exactly one nonblank string field named `id`. Invalid encoding, duplicate names and missing IDs follow the same quarantine or hold rule as truncated JSON. A simulated destination refusal follows the retry path. It does not validate arbitrary schemas, implement Connect's retry schedule or guarantee that a real connector will hold when a DLQ write fails. Test those behaviors with the exact plugin and worker versions before relying on them.

**Check the reporting path.** A sink task using `ErrantRecordReporter.report()` can wait on the returned future. Investigate a failed report before counting a quarantine as durable. For a batching sink, check what its flush or pre-commit implementation confirms at the destination. Leave `errors.log.include.messages` disabled when payloads must stay out of worker logs.

## 5. Repair and verify · 10 minutes

Write a recovery plan for the malformed case.

1. **Locate the original.** Preserve the source cluster, topic, partition, offset, key and approved diagnostic context. Keep raw payloads out of incident chat.
2. **Establish the intended event.** A truncated record may have no usable event ID. Consult the authoritative source and producer owner. Never invent missing business fields.
3. **Check dependencies.** Determine whether later changes have already superseded this event and whether an earlier attempt reached the destination.
4. **Test the correction.** Validate the repaired event with the intended converter and schema in isolation. Confirm deduplication and expected business state.
5. **Apply a bounded repair.** Use the reviewed repair path for the affected event. Reconcile the destination and retain the original failure reference. Publishing to the end of a topic cannot recreate its earlier position.

**Example handoff**

> The sink advanced to 14 after quarantining the malformed value at offset 11. The destination contains a, c and d. The producer owner will verify the missing event against the order ledger. The sink owner will check ordering and confirm the repaired outcome before closing the incident.

**Self-check** — The consumer group has caught up, but the DLQ contains 500 new records. What recovered? The group advanced. Business completion still depends on classifying those failures and verifying the missing outcomes.

**Lab observation.** A paused FileStream sink accumulated 26,400 independent inputs. After resume, the sink committed 26,400 but wrote 26,399 IDs. The DLQ contained the malformed bytes and identified input offset 1. An empty group backlog would have missed that exception. The backlog was loaded in a burst, so the run did not measure the worksheet’s 330-second drain estimate.

### Primary references

- [Kafka Connect error handling](https://kafka.apache.org/41/kafka-connect/user-guide/) and [connector configuration](https://kafka.apache.org/41/configuration/kafka-connect-configs/)
- [Kafka Connect task and error metrics](https://kafka.apache.org/41/operations/monitoring/)
- Kafka 4.1.2 source for [SinkTask](https://github.com/apache/kafka/blob/4.1.2/connect/api/src/main/java/org/apache/kafka/connect/sink/SinkTask.java), [ErrantRecordReporter](https://github.com/apache/kafka/blob/4.1.2/connect/api/src/main/java/org/apache/kafka/connect/sink/ErrantRecordReporter.java), [batch redelivery](https://github.com/apache/kafka/blob/4.1.2/connect/runtime/src/main/java/org/apache/kafka/connect/runtime/WorkerSinkTask.java) and [retry and tolerance handling](https://github.com/apache/kafka/blob/4.1.2/connect/runtime/src/main/java/org/apache/kafka/connect/runtime/errors/RetryWithToleranceOperator.java)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 083, Database log retention and restart safety](083-database-log-retention-and-restart-safety.md)
