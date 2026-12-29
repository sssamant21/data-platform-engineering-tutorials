# Chapter 026 — Retries, idempotence and ordering

[Previous · 025](025-producer-buffers-batching-and-acknowledgements.md) · [Master contents](MASTER-TOC.md#part-05) · Part 05 · Producers, consumers and delivery semantics

**60 minutes** · Delivery investigation · Paper or [Python 3.11+ worksheet](retry-traces.py) · No cluster required

A payment service sends event `pay-42`. The broker appends it, but the response disappears. The producer retries. Later the support team finds two Kafka records carrying the same event ID. **Did the retry create the second record?**

You will compare two histories that can look identical to a consumer, predict when records can arrive out of order and decide what evidence to collect before replaying a payment.

## 1. Separate the three identities · 10 minutes

Use a nontransactional Apache Kafka 4.1 Java producer. Assume one producer session, one partition, one record per batch, stable routing and successful replication unless a trace says otherwise.

| Identity | Example | What it identifies |
|---|---|---|
| Business event ID | `pay-42` | The logical payment event, assigned by the application |
| Kafka key | `order-42` | The bytes used for keyed routing in this example |
| Producer batch identity | Producer ID 71, epoch 0, partition 1, sequence 12 | A particular batch in this producer’s sequence for the topic-partition |

A **retry** occurs when the Kafka client sends an existing batch again after a retriable failure. A **resubmission** occurs when application code calls `send()` again. A button click, a scheduled job and an application retry wrapper can all cause resubmissions.

**Idempotence** means repeating an operation has the same effect as performing it once. For this producer, Kafka uses producer identity and sequence information to recognize retries. An epoch identifies a generation of the producer’s protocol state. A multi-record batch covers a sequence range. We use one sequence number per example batch to keep the arithmetic simple.

Two successful calls can carry identical keys, event IDs and payloads. Kafka can append both because the producer assigned separate sequences. Neither key equality nor matching payloads instructs Kafka to remove one.

## 2. Trace a lost acknowledgement · 10 minutes

Recall from [Chapter 025](025-producer-buffers-batching-and-acknowledgements.md) that a successful return from `send()` can precede the broker’s reply. Assume idempotence is enabled, the broker retains the relevant producer state and the retry succeeds before the delivery deadline.

| Step | Observation | Partition 1 after the step |
|---|---|---|
| 1 | The application calls `send()` once for pay-42. | Next available offset is 800. |
| 2 | The broker appends sequence 12. Its response is lost. | Offset 800 contains pay-42. |
| 3 | The producer retries the same batch with sequence 12. | The broker recognizes the retry. Offset 800 remains the only copy. |
| 4 | The producer receives success. | The next available offset is 801. |
| 5 | A recovery job using the same producer calls `send()` again for pay-42. It gets sequence 13. | Offset 801 now also contains pay-42. |

Cover step 5. How many application calls, transmission attempts and stored records occurred through step 4? **One call, two attempts and one record.** Including step 5 gives two calls, three attempts and two records.

Now disable idempotence and omit step 5. If the first append succeeds and the retry appends again, offsets 800 and 801 can still carry the same event. The consumer’s two records alone cannot distinguish these histories.

A restarted nontransactional producer starts a new session. Do not rely on it to recognize a send from a previous process. A stable business event ID lets the application reconcile work across restarts.

## 3. Investigate an ordering failure · 10 minutes

Use a separate incident. Batch A contains **Payment authorized**. Batch B contains **Payment captured**. Both target the same partition in that order. Unlike the previous trace, A’s first attempt fails **before** it is appended. B is already in flight.

An **in-flight request** has been sent and is awaiting a response. With idempotence disabled, retries enabled and more than one request allowed in flight on the connection, the following outcome is possible.

| Time | Broker observation | Log order |
|---|---|---|
| 1 | A encounters a retriable failure before append. | Empty |
| 2 | B succeeds while A waits for a retry. | B |
| 3 | A succeeds on retry. | B, A |

The consumer reads the partition in its stored order. The business sequence was reversed before consumption.

| Producer conditions | What happens to this risk? |
|---|---|
| Idempotence off, in-flight limit 1 | A second request waits. If both eventually succeed, this retry path preserves A, B. Lost replies can still lead to duplicates. |
| Idempotence off, in-flight limit 2 | B can overtake A in this failure scenario. |
| Idempotence on, supported in-flight limit 1–5 | Kafka preserves the producer’s order within the partition for successful sends, including retries. |

These conclusions assume the same producer and partition. They do not establish an order across producers or partitions. If an application abandons A and submits it again after B, that new call has a later position in the submission sequence.

## 4. Review the producer settings and run the worksheet · 15 minutes

The Java client enables idempotence by default when its settings are compatible. Review the effective configuration after application frameworks and deployment overrides have applied their values.

| Setting | Requirement for idempotence |
|---|---|
| `acks` | `all`, also represented by `-1` in Kafka |
| `retries` | Greater than zero |
| `max.in.flight.requests.per.connection` | Between 1 and 5 inclusive |

If `enable.idempotence=true` is explicit, a conflicting setting raises a configuration error. With idempotence unspecified in Java 4.1.2, zero retries or `acks=1` or `acks=0` disables it if the in-flight limit is valid. **An in-flight limit above five raises a configuration error even with idempotence unspecified.** The client checks this limit before applying automatic disablement. Only explicit `enable.idempotence=false` skips that check in this nontransactional exercise. Explicitly enabling the feature helps surface a conflicting override during initialization. For example, with six requests in flight and `acks=1`, leaving idempotence unspecified still fails this client’s validation. Do not assume the acknowledgement setting disables that check first.

Retries consume time. Prefer controlling the overall send budget with `delivery.timeout.ms` and leaving the retry count at the client default unless a measured requirement calls for a different policy. Even a large retry count cannot extend an expired delivery deadline. A serialization error requires correcting the input or serializer.

### Run five comparisons

Run from the Edition 2 directory. On Windows with the Python 3.13 launcher, substitute `py -3.13` for `python3`.

```bash
python3 retry-traces.py
python3 retry-traces.py --resubmit
python3 retry-traces.py --mode off
python3 retry-traces.py --mode off --inflight 1
python3 retry-traces.py --acks 1
```

The first command prints the following.

```text
Idempotence: on
Lost reply trace: pay-42
Separate ordering trace: A,B if both succeed
```

The worksheet uses three retries as a budget, two allowed in-flight requests and `acks=all` unless overridden. These are exercise inputs. It models one immediate retry and an optional new submission. The ordering line evaluates the independent A/B incident from Section 3.

| Run | Idempotence | Stored pay-42 copies in this trace | Can B overtake A here? |
|---|---|---:|---|
| 1. Compatible settings | On | 1 | No |
| 2. Application resubmits | On | 2 | No |
| 3. Explicitly off | Off | 2 | Yes |
| 4. Off with one in flight | Off | 2 | No |
| 5. Only `acks=1` overridden | Off | 2 | Yes |

**Check the boundary.** Run `python3 retry-traces.py --inflight 6` and expect an error. Compare with `python3 retry-traces.py --mode off --inflight 6`, which allows the reordering trace. Use `--acks=-1` to check the alias for `all`.

**Negative test.** Run `python3 retry-traces.py --mode on --acks 1`. Expect a nonzero exit and a conflict message. The worksheet rejects the incompatible settings locally. It has no broker connection and does not implement Kafka’s full sequence tracking, producer recovery or transaction protocol.

## 5. Decide whether to replay the payment · 10 minutes

The on-call engineer finds the following synthetic evidence. The application assigns a separate call ID immediately before each invocation of `send()`. Both invocations used the same producer session.

| Evidence | Observation |
|---|---|
| Producer initialization | Explicit idempotence enabled, `acks=all`, in-flight limit 2 |
| Call journal | Call K17 for pay-42 came from checkout. Call K18 for pay-42 came from a recovery job. |
| Completion records | K17 succeeded at partition 1 offset 800. K18 succeeded at partition 1 offset 801. |
| Payment processor | Only one confirmation is currently visible. The second request’s outcome has yet to be reconciled. |

**Hold further payment submissions.** The two distinct calls and successful offsets establish an application resubmission. A producer retry counter alone could never establish that link. Two Kafka records do not prove that two charges settled.

1. Preserve redacted event IDs, application call IDs, client identity, completion metadata and the recovery job’s decision. Avoid storing payment credentials or raw payloads in incident notes.
2. Reconcile the business operation against the payment provider and the application ledger. Check whether both attempts used the same provider idempotency key and whether its validity window covers the incident.
3. Correct the recovery job so that an uncertain outcome enters reconciliation before a new submission. A database uniqueness constraint can protect a local effect when the ID and effect commit together. An external charge needs its own duplicate protection and outcome check.
4. In an isolated test, lose a reply after append, restart the application and submit the same event twice. Verify Kafka records separately from the number of completed business effects.

**Handoff example**

> Two application calls wrote pay-42 to offsets 800 and 801. We paused further submissions while the payments team reconciles the provider’s results. The recovery job owner will verify the original outcome before allowing another attempt.

## 6. Check your understanding · 5 minutes

1. A timeout occurs after transmission. Does it prove the broker rejected the batch?
2. A service enables idempotence explicitly and allows six in-flight requests per connection. What should happen?
3. Why can the same key appear twice even with idempotence enabled?
4. Would an in-flight limit of one prevent the lost-reply duplicate with idempotence disabled?

**Answers**

1. No. The broker may have appended it before the reply was lost. Preserve the event ID and reconcile the outcome.
2. The Java producer rejects the incompatible configuration.
3. A key routes records. Distinct sends can legitimately carry the same key and receive different sequences.
4. No. A retry of a single outstanding request can append another copy.

## Primary references

- [Kafka 4.1.2 · Idempotence validation order](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/clients/producer/ProducerConfig.java)
- [Apache Kafka 4.1 · Producer retries, idempotence and in-flight limits](https://kafka.apache.org/41/configuration/producer-configs/)
- [Apache Kafka 4.1 · Java producer session scope and application resends](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/KafkaProducer.html)
- [Apache Kafka 4.1 · Record batch fields and duplicate checking](https://kafka.apache.org/41/implementation/message-format/)
- [Apache Kafka 4.1 · Delivery semantics](https://kafka.apache.org/41/design/design/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 027, Consumer polling and offset commits](027-consumer-polling-and-offset-commits.md)
