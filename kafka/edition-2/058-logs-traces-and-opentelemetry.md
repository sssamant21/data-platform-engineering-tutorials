# Chapter 058 — Logs, traces and OpenTelemetry

[Previous · 057](057-client-lag-and-event-freshness.md) · [Master contents](MASTER-TOC.md#part-10) · Part 10 · Observability and service reliability

**60 minutes** · [Synthetic log records](order-trace.jsonl) · [Python 3.11+ reviewer](trace-review.py) · No cluster or SDK required

## 1. Find the missing order · 5 minutes

In [Chapter 057](057-client-lag-and-event-freshness.md), the orders group committed offset 104 on partition 0. Event E02 at offset 101 still lacked a confirmed destination result. A customer is waiting, and a teammate wants to replay it immediately.

**Did the producer send the event? Did the consumer attempt to index it? Could a replay apply the update twice?**

Reconstruct the timeline using only synthetic identifiers and operational metadata. The lab adds four observations to the earlier incident. Keep the same clock, with creation at second 20 and review at second 120.

## 2. Connect logs, metrics and traces · 15 minutes

A **metric** summarizes many observations. A **log record** describes an occurrence at a point in time. A **span** represents a timed operation, such as a producer send or an indexing request. A **trace** groups related spans under a trace ID. A **span link** records a causal relationship to another span, which may belong to a different trace.

OpenTelemetry provides APIs, SDKs and conventions for generating and carrying telemetry. An application can export telemetry through a Collector to a backend for searching and visualization. Context propagation between applications and telemetry export to the backend are separate paths. One can work while the other fails.

| Identifier | What it answers | Limitation |
|---|---|---|
| Synthetic event ID | Which business event are we investigating? | Republished copies may share the same ID. |
| Cluster, topic identity, partition and offset | Which Kafka record was observed? | Republishing assigns another position. Partition and offset alone are ambiguous across topics. |
| Trace ID | Which recorded operations belong to this trace? | A downstream service can start a new trace. |
| Span ID | Which operation within the trace emitted this log? | Interpret it together with the trace ID. |

### Pass context across the Kafka boundary

```mermaid
sequenceDiagram
    participant P as Orders producer
    participant K as Kafka
    participant C as Index consumer
    participant I as Search index
    P->>K: Send E02 with trace context
    K-->>P: Acknowledge partition 0 offset 101
    K-->>C: Deliver record and headers
    C->>C: Extract context and link process span
    C->>I: Index E02 under a child span
    I--xC: No response before deadline
    C->>C: Record pending retry
```

1. Start the send operation. Use the configured OpenTelemetry propagator to inject its current context into a carrier. Adapt the carrier to your Kafka client’s record headers. The final partition and offset can be logged when the producer receives its acknowledgement.
2. Extract the creation context from the individual record on the consumer side. In this exercise the processing span starts a new trace and links to the producer context. OpenTelemetry messaging conventions use links by default for producer-to-consumer correlation. A batch can have several distinct creation contexts.
3. Make the processing span current while handling the event. Start a child span for the index request. Ensure the correct context follows work handed to another thread and is cleared when the task ends.
4. Attach trace and span IDs to structured logs emitted in the active context. Check whether the client library already instruments Kafka before adding manual spans or injecting duplicate headers.

A synthetic W3C Trace Context version 00 `traceparent` header for the producer looks like this.

```text
00-1234567890abcdef1234567890abcdef-1111111111111111-01
```

The four fields are the version, 32-hex-digit trace ID, 16-hex-digit parent ID and trace flags. Here the parent ID identifies the sending span and the sampled bit is set. It does not guarantee storage in the tracing backend. Use a standard propagator in an application. Never use an incoming trace identifier to grant access.

## 3. Reconstruct E02 without opening its payload · 20 minutes

### A. Read the evidence

Open [order-trace.jsonl](order-trace.jsonl). JSON Lines stores one JSON object per line. The fixture is a simplified projection of logs and span relationships for one lab cluster and one orders topic. The field names are local to the exercise. A real backend may store span links separately from logs. The file is not an OTLP export.

| Second | Observation | Trace | Span | Relationship |
|---:|---|---|---|---|
| 20 | Event created, from the Chapter 057 ledger | — | — | Start of freshness clock |
| 21 | Producer acknowledgement | A | P | Kafka position confirmed |
| 23 | Processing starts | B | C | C links to A/P |
| 28 | Index request times out | B | D | D is a child of C |
| 29 | Retry reported pending | B | C | Same processing span |
| 120 | Incident review | — | — | No later evidence supplied |

Match the actual identifiers in the file with the shorthand above. Which observation would a search limited to trace A miss? What evidence supports the conclusion that the consumer processed the same Kafka record?

**Worked search.** Begin with the restricted event reference E02. Confirm partition 0 and offset 101 in the producer acknowledgement. Find the processing span whose link references both the producer trace ID and span ID. Switch to trace B, locate the child operation and check the retry observation. All four records match the event reference and Kafka coordinates. A trace-A-only search would miss all three consumer-side observations.

The acknowledgement precedes the processing observation in this fixture. A consumer can see a record before the producer callback runs. Treat this ordering as a fixture assumption when adapting the checker.

The two seconds between producer acknowledgement and processing start are an observed interval. They can include scheduling, client buffering and transport. They do not isolate broker latency. The index request start time is absent, so its exact duration cannot be calculated from the timeout timestamp alone.

### B. Check the timeline

Save [trace-review.py](trace-review.py) beside the JSON Lines file. Run the following command.

```bash
python3 trace-review.py
```

Expected output follows.

```text
E02 | producer linked to consumer | index timeout | retry pending at last observation
Event age: 100 s | since last observation: 91 s
Destination outcome unknown. Reconcile before replay.
```

E02 is 120 − 20 = **100 seconds old**. The last observation is 120 − 29 = **91 seconds old**. The first number measures event age. The second measures how long the incident record has been silent. Neither measures time continuously spent in a retry queue.

The checker validates this specific four-record scenario. It checks expected fields, identifier shape, event and offset agreement, link direction, parent relationships and chronological consistency. It reconstructs the sequence from stage names so that file order can vary. Successful validation means the observations fit the scenario. It cannot prove whether the index applied the write.

### C. Break the evidence safely

Work only on disposable copies containing synthetic data. Restore the original between experiments.

1. Change the first digit of `link_span` on the processing record from 1 to 9. The resulting ID has the correct length but points to the wrong span. Expect a hold.
2. Add an extra field named `payload` with the harmless value `DO_NOT_LOG` to the first object. Expect a hold without the value appearing in the diagnostic output.
3. Remove the timeout row. Expect a hold because the supplied timeline is incomplete. A missing trace observation cannot prove that no request was made.

The reviewer rejects unexpected fields for this fixture. It is not a general-purpose redaction tool. Prevent collection of sensitive values at the source.

## 4. Troubleshoot missing telemetry · 10 minutes

| Symptom | First check | Evidence to collect |
|---|---|---|
| Producer span exists, consumer trace appears unrelated | Inspect propagation and per-record extraction | Approved trace context field presence and the actual span link |
| Consumer logs have no trace IDs | Check active context and logging integration on the worker thread | A synthetic test log inside the processing span |
| Individual spans are absent | Inspect sampling, SDK export errors, Collector queues and backend retention | Export counters and a controlled synthetic trace |
| Retry appears as a separate send | Determine whether a new record was published | Stable event reference, attempt number and new Kafka coordinates |
| Events appear to finish before creation | Compare clock sources and units | UTC timestamps, synchronization error and locally measured durations |

**Lab observation.** The first synthetic run inherited a sampling configuration and exported no spans. A repeat with sampling enabled on the isolated lab tracer produced three spans. Check whether the SDK is recording before diagnosing transport loss. Keep sampling changes local to the test and verify the actual receiver output.

**Privacy review.** Use the field inventory from [Chapter 047](047-privacy-retention-and-audit-evidence.md). Allow only the identifiers and outcomes needed for diagnosis. Avoid full record keys, values, exception bodies, authentication tokens and raw header dumps. Baggage can propagate application data across service boundaries. Keep customer data out of it. Restrict access to trace identifiers and avoid using them as Prometheus labels.

In a monitored lab, send one approved synthetic event through the normal instrumented client. Confirm that the producer and consumer can be connected through the backend, verify the destination independently and inspect exported fields for unintended content. If instrumentation increases latency or exports sensitive data, stop the trial, contain access and restore the reviewed telemetry configuration. Preserve required incident evidence under the applicable handling process.

## 5. Decide whether to replay · 10 minutes

A timeout means the caller did not receive a timely result. The destination may have completed the operation before the response was lost.

1. Ask the search owner to check the applied event ID and destination version. Check for a later update to the same order.
2. Ask the consumer owner to locate the retry in a durable store and determine whether another worker is already handling it.
3. If the update is already present, reconcile the retry state and prevent duplicate effects. If it is confirmed missing, use the approved idempotent repair workflow with version checks. If uncertain, keep the case open and avoid concurrent replay.
4. Confirm customer-visible state and preserve the original confirmation gap. A late confirmation alone cannot establish when visibility began. Remove only the disposable local fixture copies.

**Example incident handoff**

> Kafka acknowledged E02 at second 21. A linked processing span shows an index timeout at second 28. The last retry observation was at second 29. At second 120 we still lack a confirmed destination result. Search will verify the applied version, and the consumer owner will check retry durability before replay.

**Knowledge check**

1. Why can the same event have two trace IDs?
2. Can a sampled trace flag prove that the backend stored every span?
3. If a retry is republished, which identifiers should you compare?

**Answers**

1. The consumer can start a separate trace linked to the producer’s creation context.
2. No. Export, ingestion and retention can each leave gaps.
3. Compare the stable event reference with each attempt’s trace context and Kafka coordinates. The new record can have a different offset.

**Deliverable.** Submit the four-stage timeline, the two age calculations, a redacted handoff and the conditions for safe repair.

## Primary references and validation

The Linux reviewer passed 24 record orderings and 52 invalid fixture cases. A Kafka record at offset 101 carried the trace context to an instrumented consumer. A local OTLP/HTTP receiver verified the three exported spans and their relationships. Collector processing and backend lookup remain open. Messaging semantic conventions can evolve. Check the version used by your instrumentation.

- [OpenTelemetry · Messaging spans and links](https://opentelemetry.io/docs/specs/semconv/messaging/messaging-spans/)
- [OpenTelemetry · Kafka conventions](https://opentelemetry.io/docs/specs/semconv/messaging/kafka/)
- [OpenTelemetry · Log data model and trace fields](https://opentelemetry.io/docs/specs/otel/logs/data-model/)
- [W3C · Trace Context](https://www.w3.org/TR/trace-context/)
- [OpenTelemetry · Handling sensitive data](https://opentelemetry.io/docs/security/handling-sensitive-data/)
- [OpenTelemetry · Python propagation examples](https://opentelemetry.io/docs/languages/python/propagation/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 059, Service objectives, error budgets and burn rates](059-service-objectives-error-budgets-and-burn-rates.md)
