# Chapter 077 — Safe failure injection and game days

[Previous · 076](076-cutover-fencing-and-failback.md) · [Master contents](MASTER-TOC.md#part-13) · Part 13 · High availability and disaster recovery

**60 minutes** · [Python 3.11+ game day](consumer-game-day.py) · No Kafka cluster required

## 1. Ask a question the drill can answer · 5 minutes

The orders team expects its status consumer to catch up after a short interruption. A dashboard shows almost no lag during normal traffic. How would you tell whether the consumer has enough spare capacity to recover?

A **game day** is a planned rehearsal in which a team observes a disruption, makes decisions and verifies restoration. **Failure injection** introduces a specific condition so the team can test a prediction. The exercise below models a pause in consumption on one partition. It leaves the brokers, controllers and network alone.

Write your prediction before running the simulation.

> If one consumer stops receiving records for 30 seconds while two events arrive each second, its backlog will reach 60 events. If it then applies five events per second, it should catch up by second 50 and produce one correct result per event.

The prediction assumes a steady arrival rate, an initially empty queue and no other bottleneck. This exercise cannot establish how the service behaves during a broker crash or regional outage.

## 2. Write the game day plan · 15 minutes

Use a disposable environment for any later live rehearsal. The Python program runs entirely in memory. The following plan describes the controls a facilitator would need to verify before translating the exercise to Kafka.

| Item | Exercise agreement |
| --- | --- |
| Target | One dedicated consumer, group `drill-status`, topic `drill-orders`, partition 0 |
| Isolation | Synthetic event IDs, a private test sink and no path to customer notifications, payments or inventory |
| Baseline | Known cluster ID and assignment, no outstanding test work, healthy replicas, current telemetry and a successful test event |
| Intervention | Pause delivery to the assigned partition for at most 30 seconds. Keep the consumer polling |
| Observation | Check stop conditions each second. Record backlog every five seconds. End the planned workload at second 60 |
| Recovery | Restore the assignment and consumption, reconcile event IDs and inspect downstream results |

**Name the people responsible.** The facilitator reads the plan and controls the clock. The consumer operator applies and removes the pause. An independent observer watches the target, telemetry and service health. The application owner checks the test sink. Anyone can call a stop. Agree on a backup operator and a separate communication channel before starting.

### Preflight decision

Read the approved cluster ID, topic, group, partition and sink back to the observer. Compare them with the running workload. A matching topic name can exist in multiple clusters. Cancel if the target differs, isolation is uncertain, recovery access is unavailable or the baseline is already degraded.

Verify an independent time limit and a tested restoration path. A timer running only inside the application being tested may stop when that application stalls. The simulation uses a loop counter. It provides no external watchdog.

### Stop conditions

| Observation | Decision |
| --- | --- |
| Wrong target discovered before starting | Cancel without introducing a fault |
| Target scope changes, assignment changes, telemetry disappears or service health deteriorates | Abort immediately and start restoration |
| Outstanding work reaches 75 events | Abort, including when the time limit is reached simultaneously |
| Pause reaches 30 seconds with no abort signal | Resume normal delivery |
| Recovery evidence is incomplete at second 60 | Hold closure and assign follow-up checks |

These limits are local to the exercise. The five-second samples peak at 60. Stop checks run after arrivals and before processing, even during recovery. At second 31 the queue briefly reaches 62 before five events finish, leaving 13 events of margin to the stop threshold of 75. For a real workload, choose limits from acceptable customer impact, detection delay and the time needed to remove the fault.

## 3. Predict the timeline · 10 minutes

The model accepts two events at the start of each simulated second. Delivery stays paused through second 30. Normal processing begins at second 31. Five events can finish per second while two more arrive, so the backlog falls by three each second.

| Second | Accepted so far | Applied so far | Outstanding | Observation |
| --- | ---: | ---: | ---: | --- |
| 0 | 0 | 0 | 0 | Baseline |
| 30 | 60 | 0 | 60 | End pause |
| 40 | 80 | 50 | 30 | Catching up |
| 50 | 100 | 100 | 0 | First clear sample |
| 55 | 110 | 110 | 0 | Second clear sample |
| 60 | 120 | 120 | 0 | Third clear sample |

The catch-up time is 60 ÷ (5 − 2) = **20 seconds**. If processing capacity falls to three per second, the net drain rate becomes one per second. After 30 seconds of recovery, 30 events remain outstanding. If the consumer can only match incoming traffic, it cannot reduce the backlog until either capacity increases or arrivals slow.

### Relate the model to a Kafka consumer

For a Java consumer, `pause()` stops subsequent polls from returning records for the specified assigned partitions. Records already handed to application workers can still finish. The model starts with no in-flight work. Continue calling `poll()` within the configured interval. Sleeping the entire consumer loop can trigger a different failure involving group membership.

A pause does not itself change the subscription or trigger a rebalance. A rebalance can discard pause state. If ownership changes, stop the experiment and inspect the current assignment before attempting restoration. The previous worker may no longer own partition 0.

## 4. Run eight scenarios · 20 minutes

Download [consumer-game-day.py](consumer-game-day.py) and run it from its directory. On Windows with the Python 3.11 launcher use `py -3.11` in place of `python3`. The program uses synthetic time and completes without waiting a minute.

```bash
python3 consumer-game-day.py
```

Expected output

```text
normal | REVIEW | sampled_peak=60 before_processing_peak=62 final=0 streak=3 missing=0 extra=0
wrong-target | CANCEL | target mismatch
blind | ABORT t=10 | restore and verify separately
blind-recovery | ABORT t=40 | restore and verify separately
reassigned | ABORT t=15 | restore and verify separately
surge | ABORT t=15 | restore and verify separately
slow | HOLD | sampled_peak=60 before_processing_peak=62 final=30 streak=0 missing=30 extra=0
duplicate | HOLD | sampled_peak=60 before_processing_peak=62 final=0 streak=3 missing=1 extra=1
```

Read each result as a decision for the facilitator.

- **normal** — Three consecutive five-second samples show zero outstanding work and the ID counts agree. REVIEW invites a human check of the remaining evidence.
- **wrong-target** — The simulated preflight rejects the target. No events are sent.
- **blind-recovery** — Monitoring fails at second 40 while the backlog is draining. Abort the drill and verify service independently.
- **blind** — Monitoring disappears at second 10. A missing measurement cannot establish that the experiment remains safe.
- **reassigned** — Partition ownership changes at second 15. Locate the current owner and verify its state.
- **surge** — Five arrivals per second push outstanding work to 75 at second 15. The observer stops early.
- **slow** — Thirty expected IDs have no recorded result at the deadline. They may still be waiting to run. Investigate the sink before replaying anything.
- **duplicate** — The final result repeats the preceding ID. Row counts balance, but one ID is missing and another occurs twice.

Run just the duplicate case.

```bash
python3 consumer-game-day.py --case duplicate
```

**Which two IDs need investigation?** The script creates IDs 0 through 119. It replaces the final result with the previous one. ID 118 appears twice and ID 119 is absent. Check the original acceptance record, the durable operation and the report that produced the counts. A repeated report row alone cannot prove that a customer received two notifications.

The worksheet calculates outstanding work from counts of sent and applied rows. It checks identities separately using a frequency table. Kafka's `records-lag-max` uses consumer position and can differ from committed lag. Neither Kafka measurement confirms that the downstream action succeeded.

**Boundary exercise** — In a local copy, add these lines at the end of the file.

```python
print(decision(29, 74, True, True, True, True))
print(decision(30, 74, True, True, True, True))
print(decision(30, 75, True, True, True, True))
```

Expect WAIT, RESUME and ABORT in that order. An abort ends the simulated run immediately. The script leaves restoration unverified so the facilitator must describe the next steps.

## 5. Restore and report · 10 minutes

An early stop begins the recovery procedure. Use this checklist for the planned lab.

1. **End the intervention.** Stop the synthetic workload if the drill is aborted. Disable any mechanism that could reapply the pause. Preserve the event manifest, timestamps and last confirmed assignment.
2. **Restore consumption.** Confirm the current owner. Have the consumer operator resume the affected partition if it is still assigned and paused. Verify new polls and processing progress. Escalate if ownership or recovery cannot be confirmed.
3. **Verify service health.** Recheck broker and replica health, worker stability, throughput and the test sink. If monitoring was lost, restore observation before declaring recovery.
4. **Account for every event.** Compare expected IDs, occurrences and business results. Investigate unresolved effects before considering replay. Use the [recovery checklist from Chapter 071](071-recovery-verification-and-blameless-reviews.md).
5. **Return the lab to baseline.** Remove temporary controls, confirm no scheduled action remains and retain the evidence. Record the recovery owner and actual verification time.

**Example report**

> The largest five-second sample was 60 outstanding events. The backlog briefly reached 62 before processing at second 31. The consumer caught up at second 50. Three clear samples followed the end of the pause, and all 120 IDs matched. The surge scenario reached the abort threshold at second 15. Restoration after that abort remains unverified. The consumer operator will demonstrate recovery under independent observation before the live rehearsal is considered complete.

**Submit** your prediction, the scope boundary, a named observer, the first stop signal and a restoration checklist. Explain which results came from the simulation and what a live test would still need to prove.

**Lab observation.** With a subscribed consumer paused for 30 seconds, the committed gap reached 60 at the sixth sample. After resume it fell to 45, 30, 15 and then zero. All 120 IDs were present in order. These samples reflect a paced lab with continuing arrivals and polling.

### Primary references

- [KafkaConsumer pause, resume and assignment behavior](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html)
- [Consumer polling settings](https://kafka.apache.org/41/configuration/consumer-configs/) and [Kafka lag metrics](https://kafka.apache.org/41/operations/monitoring/)
- [AWS Fault Injection Service stop conditions](https://docs.aws.amazon.com/fis/latest/userguide/stop-conditions.html) for an example of externally monitored experiment limits

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 078, Rehearse a regional outage](078-rehearse-a-regional-outage.md)
