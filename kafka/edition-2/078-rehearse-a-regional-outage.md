# Chapter 078 — Rehearse a regional outage

[Previous · 077](077-safe-failure-injection-and-game-days.md) · [Master contents](MASTER-TOC.md#part-13) · Part 13 · High availability and disaster recovery

**60 minutes** · Part 13 practical assessment · [Python 3.11+ tabletop exercise](regional-outage.py)

## 1. Brief the response team · 5 minutes

At midday the primary order service in east becomes unavailable. West holds a warm Kafka standby. You are the incident commander. Decide when west may take over, measure the interruption and account for every order in the exercise.

Work alone or assign a Kafka operator, an application owner and an independent observer. Download [regional-outage.py](regional-outage.py). It prints synthetic evidence for one stage at a time. Run the commands from its directory. On Windows with the Python 3.11 launcher, substitute `py -3.11` for `python3`.

No command contacts a cluster or changes access, routing or consumer positions. Use the times printed in the exercise. Record each decision before opening the next stage.

### Agreement with the service owner

| Requirement | Test |
| --- | --- |
| Recovery point objective (RPO) | At most 120 seconds of history may require reconstruction from an independent acceptance ledger |
| Recovery time objective (RTO) | Within 20 minutes of interruption, west must complete five continuous minutes at the agreed load with correct customer-visible results for new orders |
| Write ownership | Only one region may accept orders. Hold activation if the old writer could still submit work |
| Incident closure | Reconcile all 12 affected historical transitions, verify the customer view and document who owns the remaining recovery work |

Fresh test orders use a separate ID range. The service owner permits new traffic during historical reconciliation because the drill assumes independent orders, protected retries and the ability to isolate unresolved orders. Revisit that assumption if the missing event affects another order or a shared balance.

## 2. Stage 1 — Decide whether west can open · 10 minutes

```bash
python3 regional-outage.py --stage 1
```

At 12:04 UTC, write a decision using only this briefing. Name the missing evidence and the person responsible for collecting it. Include a time for the next update.

The source topic `orders` has three partitions. The coverage ages refer to the time of interruption. For each partition, the independent acceptance ledger has confirmed all required events through the stated cutoff. Assume the three partitions can be reconstructed consistently through their common cutoff.

| Partition | Coverage age at 12:00:00 UTC | Last verified cutoff |
| --- | ---: | --- |
| p0 | 40 seconds | 11:59:20 |
| p1 | 105 seconds | 11:58:15 |
| p2 | 70 seconds | 11:58:50 |

Calculate the common recovery point and remaining RPO margin. If evidence for p1 disappeared, could you still defend the result? Explain why a reachable standby and recent mirror records alone are insufficient to open west.

Use the stop rules from [Chapter 077](077-safe-failure-injection-and-game-days.md). If the drill loses its independent observer, cannot verify ownership or encounters an unexpected destination, stop the affected actions and record what remains unknown.

## 3. Stage 2 — Review the handover · 15 minutes

```bash
python3 regional-outage.py --stage 2
```

At 12:06 the independent write authority blocks east. The observer confirms an explicit stale-writer rejection and checks that the probe created no order. At 12:09 the operator submits the consumer restart plan.

East's mirrored history appears on west as `east.orders` under the default MirrorMaker 2 replication policy. The application uses a separate, reviewed route for new west orders. The historical recovery reader has its own group, bounded input and a sink that checks event IDs before applying effects. The previous west test group remains stopped.

### Inspect partition 1

| Target offset | Event | Confirmed before recovery |
| --- | --- | --- |
| 41 | e08 | Applied |
| 42 | e09 | Applied |
| 43 | e10 | Applied |
| 44 | e11 | Pending |

For this tabletop scenario, assume a sparse mapping yields a restart candidate of 41. The old test group has committed 45. For p1, explicitly position the isolated reader at 41 after assignment. Check each record before applying it, even in a batch spanning the boundary. Stop before offset 45 and verify the expected IDs. The old group commit does not position this reader. The operator has separately reviewed p0 and p2.

**Compare the separate Kafka lab.** In Chapter 075, MirrorMaker 2 translated 104 to 44. The lab also tested a deliberately earlier start at 41 and read through offset 45 inclusive, replaying e1–e3 and finding e4 and e5. That lab used different IDs and a different stop boundary. For the table above, process only offsets 41–44.

Answer these questions before proceeding.

1. Which applied events could be read again from 41?
2. Which pending event would the old position of 45 bypass?
3. Why does a translated checkpoint alone fail to establish the actual target group position?
4. What evidence would make you stop even after the old writer has been fenced?

Use [Chapter 075](075-mirrormaker-2-and-offset-translation.md) to distinguish the checkpoint from the target commit. Use [Chapter 076](076-cutover-fencing-and-failback.md) to check who can accept orders. Record whether the incident commander can review activation at 12:09. The worksheet does not grant ownership.

## 4. Stages 3 and 4 — Measure service and reconcile history · 15 minutes

```bash
python3 regional-outage.py --stage 3
```

West receives exclusive authority at 12:10. A new test order succeeds at 12:14, and the load check finishes at 12:19. Draw a timeline starting at the interruption. Calculate elapsed time to the first successful order and to the service owner's agreed finish condition.

The two lists in the briefing each contain 12 IDs. Compare the number of occurrences of **each** ID. Record any missing or extra occurrence. A repeated report row could come from a reporting join or an actual repeated transition. A missing row could indicate an incomplete report, delayed processing or a missing effect.

Write the 12:19 update before revealing the next stage. Include service status, both objectives, the unresolved IDs and a decision about replay. Ask the application owner to compare the report with the durable transition audit and the acceptance ledger.

```bash
python3 regional-outage.py --stage 4
```

At 12:22 the independent audit distinguishes the two discrepancies. The application owner confirms the intended payload and checks the original operation before approving a narrowly scoped repair. At 12:24 the customer view confirms the repaired transition. At 12:25 compare the corrected results with the expected IDs again.

Decide whether to recommend closing active response and whether to return traffic to east. Give a separate reason for each decision.

## 5. Worked debrief and scoring · 15 minutes

Run the answer check after recording your own decisions.

```bash
python3 regional-outage.py --answers
```

Expected output

```text
12:04 HOLD
12:09 REVIEW
12:19 RPO 105s PASS | RTO 1140s PASS
12:19 missing=e12 extra=e11
12:25 missing=- extra=-
```

A dash in the report means there are no IDs to list. The exercise accepts only IDs formed from a lowercase `e` and two ASCII digits. Reject a malformed report before comparing counts. Otherwise an extra row with the literal ID `-` could look like a clean result. An unexpected but valid ID such as `e13` must still appear as an extra.

For this drill, unknown, inconsistent or over-budget coverage blocks activation review. The script compares the supplied ages against an independent partition inventory, evaluates fixed evidence flags, compares the supplied times with the objectives and counts ID occurrences. It cannot inspect an actual fence, validate a Kafka checkpoint, confirm business payloads or measure real failover performance.

### Decisions and timing

| UTC | Evidence and decision |
| --- | --- |
| 12:00 | Interruption begins. Start the RTO clock here |
| 12:02 | Alert arrives. Two minutes have already elapsed |
| 12:04 | Hold activation. An unreachable east endpoint cannot prove east has lost write access |
| 12:06 | The independent authority rejects the stale writer. Continue the consumer review |
| 12:09 | All four operational checks pass and the consistent recovery point meets the objective. Request the commander's decision |
| 12:10 | West receives exclusive ownership |
| 12:14 | First successful order after 14 minutes. Begin the required five-minute observation |
| 12:19 | Service meets the agreed restoration condition. Keep historical reconciliation open |
| 12:25 | Corrected audit results support a closure recommendation. Record the actual decision separately |

**RPO** — The earliest common verified cutoff is 11:58:15. Exposure is 105 seconds, leaving 15 seconds of margin. Missing p1 evidence would make the result unknown. Exposure measures a time window. It cannot tell us how many transitions need repair.

**RTO** — The measured interval is 19 minutes, or 1,140 seconds. The margin is one minute. If the service agreement had required historical reconciliation before reopening, the finish at 12:25 would miss the 20-minute target by five minutes.

**Consumer restart** — Starting at 41 can re-read e08, e09 and e10. Starting at 45 skips e11. The isolated reader relies on verified duplicate protection. Automatic group offset synchronization is configurable and depends on target group activity. Inspect actual positions before choosing a restart path. Hold if replay protection or any required partition's coverage becomes uncertain.

### Example status update at 12:19

> West has completed five minutes of successful order processing. Recovery took 19 minutes, and verified history was within 105 seconds of the interruption. Both objectives were met. The historical report repeats e11 and omits e12. The application owner is checking the durable audit before any repair. East remains blocked. Next update by 12:25 UTC.

### What the audit changed

The join repeated e11 even though the application applied it once. Replaying e11 would risk an unnecessary effect. The audit confirmed e12 was absent from the sink. The approved repair used the original event identity and verified the intended result. The corrected report and the independent audit now agree on all 12 outcomes.

Recommend closure after the commander reviews the evidence and assigns follow-up work. Keep west active. East still needs a separate failback plan covering west's new history, exclusive ownership, consumer positions and restored standby protection. A successful recovery in west gives no evidence that east is ready.

### Score the exercise

Award two points for complete evidence, one for a partial answer and zero for an unsupported conclusion.

| Skill | Full credit |
| --- | --- |
| Activation | Holds at 12:04 and identifies explicit fencing evidence |
| Consumer recovery | Identifies three replay candidates, the skipped event and the need for actual target positions |
| Timing | Calculates both margins and distinguishes restoration from reconciliation |
| Data integrity | Explains both anomalies and limits the repair to the verified missing effect |
| Communication | Provides timed updates, assigns an owner and separates closure from failback |

Aim for eight out of ten. Repeat the affected stage if you authorized concurrent writers or a broad replay without confirming business outcomes. Retain the timeline and one improvement with an owner, deadline and acceptance test.

**Lab observation.** The lab stopped the east Kafka process and accepted 12 synthetic events through the west path. The sink contained one e11 and no e12. After comparing the accepted payload, the test applied the e12 repair twice and verified one matching effect. The two clusters shared a host, so these results cannot establish regional recovery time.

### Primary references

- [Kafka cross-cluster mirroring and topic naming](https://kafka.apache.org/41/operations/geo-replication-cross-cluster-data-mirroring/)
- [MirrorMaker checkpoint and group synchronization configuration](https://kafka.apache.org/41/configuration/mirrormaker-configs/)
- [AWS Well-Architected Framework, recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 079, Workers, tasks and internal topics](079-workers-tasks-and-internal-topics.md)
