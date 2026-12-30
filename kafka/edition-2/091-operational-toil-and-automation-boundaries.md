# Chapter 091 — Operational toil and automation boundaries

[Previous · 090](090-recover-a-stateful-application.md) · [Master contents](MASTER-TOC.md#part-16) · Part 16 · Automation, Terraform and GitOps

**60 minutes** · Advanced · [Download the ten practice cases](lag-review-cases.csv) · No broker or credentials required

## 1. Start with the on-call shift · 5 minutes

Every morning an engineer checks the consumer group that builds the order dashboard. They copy offsets into a ticket, calculate the backlog and decide whether to call the application owner. Yesterday someone suggested moving the group to the end of the topic whenever the backlog gets large.

That would make the lag graph look better. It could also skip orders the dashboard still needs. Chapter 090 showed how to reconcile customer totals. Here you decide which steps a program may perform before a person investigates.

By the end, you should be able to estimate the time saved by one recurring task, write a precise stop rule and defend that rule with counterexamples.

## 2. Find the repetitive work · 10 minutes

**Operational toil** is recurring hands-on work that keeps a service running and leaves little lasting improvement. A useful clue is how the workload changes when the team adds another ten consumer groups. Copying ten more reports scales with that growth. Designing a reusable check can reduce future work.

Use these fictional figures for one team. Count active operator time only.

| Task | Runs per week | Minutes per run | Weekly minutes | First decision |
|---|---:|---:|---:|---|
| Collect lag and format tickets | 20 | 6 | 120 | Automate collection and arithmetic |
| Investigate unusually slow orders | 3 | 25 | 75 | Collect evidence and retain human diagnosis |
| Decide whether to replay orders | 1 | 30 | 30 | Require the application owner to assess downstream effects |

If reviewing each generated report takes one minute and maintaining the check takes 15 minutes a week, the net saving is **120 − 20 − 15 = 85 minutes per week**. A four-hour implementation breaks even in 240 ÷ 85 ≈ 2.8 weeks. If an existing dashboard already collects reliable evidence, reuse it and recalculate the benefit.

**Try it.** At five runs per week, what changes? The saving falls to 5 × (6 − 1) − 15 = 10 minutes a week. The same build now needs 24 weeks to pay back. A frequent task can justify engineering time, but frequency alone cannot justify giving a tool permission to change Kafka.

## 3. Write the automation contract · 15 minutes

An **automation boundary** states what the program can observe, what it may do and exactly when it must stop. Start with one ordinary Kafka consumer group, `orders-dashboard`, reading topic `orders` on the fictional cluster `lab-7`. The approved inventory lists partitions 0 and 1.

In Kafka's consumer group description, `CURRENT-OFFSET` is the group's committed next position and `LOG-END-OFFSET` is the end position reported for that partition. For this exercise subtract the first from the second. A committed position of 810 and an end of 1,000 give a lag of 190 offset positions. An expired commit can remain numerically below the end even when its record is no longer retained. Check the earliest readable position separately before planning replay. Gaps can exist in a log. This difference alone cannot tell you the number of missing business orders, their age or whether the sink is correct.

Use these **local practice rules**. The timing and lag limits are examples you would calibrate against service objectives, normal traffic and commit frequency.

| Order | Check | Decision |
|---|---|---|
| 1 | Is the requested action exactly `report`? | Otherwise return BLOCKED before contacting Kafka. |
| 2 | Do the observed cluster ID, group and topic match the approved inventory? | Any mismatch or unknown identity gives UNKNOWN. Stop before collecting further data. |
| 3 | Did collection finish in under 5 seconds with a sample age of 0 through 60 seconds and identical timing fields across rows? | Timeout, stale data, negative age or a collection error gives UNKNOWN. |
| 4 | Is each expected partition present exactly once, with no extras and integer offsets satisfying 0 ≤ current ≤ end? | Otherwise return UNKNOWN. Never fill a missing commit with zero. |
| 5 | Is the largest individual partition lag at least 100? | If yes, return REVIEW with the affected partitions. Otherwise return OK. |

The first applicable stop wins. **OK** covers only this sample. **REVIEW** sends the evidence to the application owner. **UNKNOWN** tells the operator to investigate the check and obtain fresh evidence. **BLOCKED** records an out-of-scope request. None of these results authorizes a change.

Enforce the boundary twice. Restrict the program to reporting, and give its identity only the Kafka permissions needed to describe the approved resources and read the required metadata. Keep credentials for changing offsets, configuration or deployments out of the job. Verify those restrictions in an isolated environment before rollout.

## 4. Run a paper incident drill · 20 minutes

Open [lag-review-cases.csv](lag-review-cases.csv) in a spreadsheet or text editor. Each letter represents one independent request. Check the group and topic columns on every row against the independent inventory. The supplied rows match both. Times are whole seconds. Rows supplied for a blocked request are synthetic and must be ignored.

1. Cover the answer key. Group rows by case and apply the checks in order.
2. For valid reports, calculate lag separately for each partition. Record the maximum and decision. Leave the maximum blank for rejected or incomplete requests.
3. Write a one-sentence handoff for B and C. Explain why the remaining data in C cannot establish group health.
4. Change H's first committed offset from 900 to 901. Predict the result before recalculating.

### Answer key

| Case | Maximum lag | Decision | Decisive evidence |
|---|---:|---|---|
| A | 20 | OK | Partition lags are 20 and 5. |
| B | 190 | REVIEW | Partition 0 has 190. Partition 1 has 10. |
| C | — | UNKNOWN | Partition 1 is missing. |
| D | — | UNKNOWN | The observed cluster is lab-8. |
| E | — | UNKNOWN | The sample is 61 seconds old. |
| F | — | UNKNOWN | Collection reached the five-second deadline. |
| G | — | BLOCKED | The caller requested an offset reset. |
| H | 100 | REVIEW | Age 60 is accepted. Lag 100 reaches the threshold. |
| I | — | UNKNOWN | Partition 0 has no committed offset in the sample. |
| J | — | UNKNOWN | The committed position exceeds the reported end. Recheck the source and timing. |

With H changed, the partition lags become 99 and 1. The maximum is 99, so the result is OK. Summing the partitions would incorrectly trigger REVIEW under this policy.

**Example handoff for B.** Orders dashboard partition 0 is 190 positions behind. Please compare recent commit progress, incoming traffic and dashboard freshness before proposing a recovery action.

**Example handoff for C.** Partition 0 is caught up, but partition 1 is absent. Please verify inventory and collection permissions, then collect a complete sample.

**Find the break-even volume.** With five minutes saved per report and 15 minutes of weekly upkeep, three reports cover only the upkeep. At four reports the net saving is five minutes per week, so a four-hour build takes 48 weeks to recover. Recalculate if reviews or recurring false alarms consume more time. Keep offset resets outside the reporting identity regardless of the savings.

## 5. Decide whether to roll out · 10 minutes

Run the check alongside the manual process for a representative set of shifts. Keep automatic notifications disabled during comparison. Record the request ID, UTC sample time, target identity, policy version, per-partition evidence, duration, result and reason. Omit credentials and event payloads.

Compare decisions from the same samples. Investigate every case where the program reports OK and the operator lacks complete evidence. If an identity mismatch passes, disable the schedule, return to manual checks and add the failing sample to the regression suite. Measure actual time saved, false alarms and UNKNOWN results before expanding coverage.

**Why keep resets separate?** Moving a committed position forward can skip work. Moving it backward can repeat external effects. Kafka's group reset procedure requires inactive consumers. Even with an inactive group, the owner must establish the intended positions, review a preview and plan downstream reconciliation. This reporting job has no reset path.

### Exit exercise

Choose a recurring Kafka task from your own team. Write a short proposal that another engineer could test. Award one point for each item.

- A weekly time estimate including maintenance.
- An exact target and permitted action.
- A stop condition with a boundary value and expected result.
- A named owner for incomplete evidence or unexpected behavior.
- A way to disable automation and verify the manual fallback.

Before moving to Chapter 092, explain how a zero-lag result could hide both an incomplete sample and a real downstream error. A missing partition can disappear from the report, and a consumer may commit before its external write succeeds. Completeness checks address the first risk. Independent business reconciliation addresses the second.

**Lab observation.** Four scheduled checks read actual Kafka positions. Partition 0 had an end of 1,000. A commit of 900 triggered REVIEW and 901 returned OK because the other partition’s gap was only one. The harness changed the inputs between samples and confirmed the checker left both commits unchanged.

### Primary references

- [Google SRE — Eliminating Toil](https://sre.google/sre-book/eliminating-toil/)
- [Apache Kafka 4.1 — Basic Kafka Operations, consumer group descriptions and offset resets](https://kafka.apache.org/41/operations/basic-kafka-operations/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 092, Bash and Python health checks](092-bash-and-python-health-checks.md)
