# Chapter 066 — Execute a controlled change

[Previous · 065](065-backup-scope-and-restore-rehearsal.md) · [Master contents](MASTER-TOC.md#part-11) · Part 11 · Administration and maintenance

**60 minutes** · Part 11 practical assessment · [Python 3.11+ simulation](controlled-change.py)

## 1. Write a change request · 10 minutes

The orders team wants to reduce the number of requests it sends to Kafka. A test producer currently sends 200 produce requests for 1,000 records. An engineer proposes waiting a little longer for records to arrive so that more can travel together. How much extra delay would you accept?

Use two Java producer instances in the design. The **control** keeps its original configuration and helps reveal changes affecting both instances. The **canary** is the only instance that receives the trial setting. The offline exercise models both with synthetic observations. You can complete it without a cluster.

| Change record | Agreement before the trial |
| --- | --- |
| Scope | One disposable orders producer, synthetic records and an isolated test destination |
| Owner | Application engineer operates the canary. Service owner decides whether to expand the change |
| Hypothesis | Raising `linger.ms` from 5 to 20 will reduce produce requests by at least 10% at the same offered load |
| Protected outcome | Successful delivery within the latency limits below |
| Stop authority | Either participant can end the trial on a failed check |
| Exit plan | Restore 5 ms after the trial, even if it passes. Require two consecutive healthy recovery windows |

In the Kafka 4.1 Java producer, records for a partition can accumulate in a batch. A full batch can go out before the linger interval expires. A lightly loaded partition may wait longer for the next record. Backpressure can extend the time spent waiting. The setting is neither a fixed delay on every record nor a deadline for acknowledgement.

Check the producer timeouts before trying a new value. Kafka specifies that `delivery.timeout.ms` should be at least `request.timeout.ms + linger.ms`. With a request timeout of 30,000 ms the trial needs at least 30,020 ms. A delivery timeout of 120,000 ms satisfies that check. Leave acknowledgements, retries, compression and batch size unchanged.

## 2. Agree on evidence · 10 minutes

For this exercise each window represents 60 seconds with 1,000 synthetic sends per producer. Use the same record sizes, partition distribution and send schedule. Assume bursty arrivals. Uniform spacing would put sends 60 ms apart, longer than either linger value, so waiting 20 ms alone would rarely combine them. Capture the actual within-window schedule. Record each producer’s delay from the planned send time to its own call. A slow first call can delay the second even when the scheduler woke on time. Keep the streams distinguishable with separate client IDs and event IDs. Exclude startup and warm-up from the measured windows. Never duplicate real orders to create a control.

Measure elapsed time from immediately before the application calls `send()` until its completion callback. Record synchronous exceptions separately and count them as failures. Compare the producer’s `record-retry-rate` and available buffer capacity across the same windows. Retried records and Produce requests measure different things. One request can carry multiple records. For a complete successful window, sort the 1,000 elapsed times from fastest to slowest. The nearest-rank 95th percentile (p95) is observation 950. It describes producer completion. Downstream order processing needs its own probe.

Apply these **exercise thresholds** to unrounded measurements. A displayed value of 25.00 ms can hide a slight breach. They are local decisions for this workload.

| Check | Rule |
| --- | --- |
| Evidence | Require 1,000 outcomes on each producer. Stop on missing telemetry or any send failure |
| Absolute latency | Both producers must have p95 at or below 25 ms |
| Relative latency | Canary p95 may exceed control p95 by at most 10 ms |
| Trial benefit | At most 180 produce requests for 1,000 records, calculated as 200 × 0.90 |
| Recovery | Repeat the evidence and latency checks twice after reverting. The trial savings target no longer applies |

If the baseline fails, hold the change. If the control degrades during the trial, end the experiment and investigate shared dependencies. If recovery fails, escalate immediately. A single successful window is insufficient to close the change.

For a live trial, isolate produce requests from other API traffic. Compare counter increases over aligned windows and check for resets. Count retries consistently. The worksheet assumes at most one Produce request per record on average in each window. More requests than records can occur with retries and require separate investigation. Inspect `record-queue-time-avg` for time in the producer buffer and `record-error-rate` for send errors. Neither metric supplies the application callback p95. Retain the raw completion counts so a drop in traffic cannot look like improved batching.

## 3. Execute the rehearsal · 15 minutes

Download [controlled-change.py](controlled-change.py). Run it from its directory with Python 3.11 or later. On Windows with the Python 3.11 launcher, use `py -3.11` in place of `python3`.

Before running the script, use the table to decide when to stop.

| Window | Canary linger (ms) | Control p95 (ms) | Canary p95 (ms) | Canary produce requests |
| --- | ---: | ---: | ---: | ---: |
| Baseline | 5 | 14 | 15 | 200 |
| Trial | 20 | 15 | 29 | 160 |
| Recovery 1 | 5 | 14 | 16 | 201 |
| Recovery 2 | 5 | 15 | 15 | 199 |

```bash
python3 controlled-change.py
```

Expected output

```text
baseline linger=5 result=pass
trial linger=20 result=latency
restore-1 linger=5 result=pass
restore-2 linger=5 result=pass
TRIAL STOPPED / RESTORED
```

The trial saves 40 requests, or 20%. Its p95 reaches 29 ms, which exceeds the absolute limit by 4 ms. It also exceeds control by 14 ms, breaching the relative limit by 4 ms. The script prints the first failed rule. Record both violations in the handoff.

Read `run()` to locate the trial and restoration assignments. The script changes a local variable and evaluates predefined observations. The helper `p95()` constructs synthetic samples with the specified percentile. This demonstrates decision logic and cannot predict the performance effect of changing a real producer. The final line reports the simulated outcome. The process can exit normally even when the exercise calls for escalation. If either stream lacks an outcome or reports a send error, the final line keeps the trial on hold even after both recovery windows pass. Match every expected trial ID against the producer result and destination before closing the change.

## 4. Exercise rollback and challenge the decision · 15 minutes

```bash
python3 controlled-change.py --case benefit
python3 controlled-change.py --case missing
python3 controlled-change.py --case control-missing
python3 controlled-change.py --case send-error
python3 controlled-change.py --case relapse
```

| Case | Evidence | Required action |
| --- | --- | --- |
| benefit | Canary p95 is 22 ms against 15 ms control, with 160 requests | Record a passing trial, restore the test setting and request a longer review before expansion |
| control-missing | Only 999 control outcomes | Stop. The comparison lacks a complete control window. |
| missing | Only 999 of 1,000 expected canary outcomes are accounted for | End the trial and reconcile the missing event. A healthy later window cannot settle its outcome |
| send-error | All callbacks returned, but one canary send failed | Restore the setting and keep the change open until the failed event is reconciled. |
| relapse | The second recovery p95 rises to 28 ms | Escalate and keep expansion paused. Verify the running configuration and inspect shared dependencies |

### Translate the simulation to an isolated Kafka lab

1. Confirm the test cluster identity, restricted credentials, synthetic sink and owner. Save the original deployment revision and effective producer settings. Verify that no other rollout is active.
2. Establish a healthy baseline. Pause new canary input at a known event boundary. Drain outstanding sends with a bounded shutdown procedure and check callback failures. If delivery is uncertain, reconcile IDs before resuming.
3. Start a replacement canary producer with the trial configuration. Confirm the running revision and effective setting. Editing a properties file alone does not reconfigure an existing Java producer. Keep the control unchanged.
4. Warm up, repeat the workload and assess the agreed window. Stop early on a safety breach. Avoid flushing after each send because that forces buffered records out and undermines the batching experiment.
5. Pause and drain the canary again. Restore the recorded revision and recreate the producer with the original value. Verify the running setting, then collect both recovery windows. Check the synthetic sink for missing or duplicate IDs before closure.

A rollback changes future behavior. Previously delivered records remain in Kafka. Use the reconciliation approach from [Chapter 065](065-backup-scope-and-restore-rehearsal.md) for ambiguous sends. Do not replay a whole window solely because a callback was lost.

## 5. Submit the change record · 10 minutes

Write a short decision for the default case. Include the target, measured benefit, breached limits, recovery evidence and any unresolved checks.

> We ended the 20 ms orders canary trial. Produce requests fell from 200 to 160 per 1,000 records, but callback p95 reached 29 ms against a 25 ms ceiling and a 15 ms control. After restoring 5 ms, canary p95 measured 16 ms and 15 ms in consecutive windows. Expansion remains paused. The application owner must reconcile event IDs before closing the exercise.

**Assessment** — Award one point each for a scoped change, a like-for-like baseline, a correctly calculated decision, verified recovery and an explicit owner for outstanding evidence. A submission that recommends expansion after a failed safety check needs revision regardless of score.

**Boundary question** — With control at 14 ms, canary at 25 ms and 175 requests, should the trial pass? No. The 11 ms gap exceeds the relative limit even though the absolute latency and request targets pass.

**Measured example.** In a separate Kafka 4.1.2 lab, both producers sent five records together every 300 ms. Each burst fit in one request and the next burst came after either linger interval. The baseline and trial each used 200 canary Produce requests. At 20 ms, canary p95 was 23.27 ms against 9.43 ms for control. The absolute limit passed, but the 13.84 ms gap and unchanged request count both failed. After restoring 5 ms, canary p95 measured 9.02 ms and 8.00 ms. All 8,000 measured IDs reconciled. Keep expansion on hold for this schedule.

### Primary references

- [Kafka 4.1 producer settings, batching and timeouts](https://kafka.apache.org/41/configuration/producer-configs/)
- [Producer monitoring metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Java producer send, flush and close behavior](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/producer/KafkaProducer.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 067, Triage, escalation and incident command](067-triage-escalation-and-incident-command.md)
