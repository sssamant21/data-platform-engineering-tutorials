# Chapter 071 — Recovery verification and blameless reviews

[Previous · 070](070-dns-tls-authentication-and-authorization-errors.md) · [Master contents](MASTER-TOC.md#part-12) · Part 12 · Troubleshooting and incident response

**60 minutes** · [Python 3.11+ recovery exercise](incident-closure.py) · No Kafka cluster required

## 1. Decide what recovered · 5 minutes

Return to the Orders EU incident in [Chapter 067](067-triage-escalation-and-incident-command.md). At 10:08 UTC, all 100 orders in the latest sample met the 60-second status deadline. Support asks whether the team can close the incident.

The latest sample tells you about new orders. A customer who placed an order at 10:01 still needs a correct status. Before closing, answer three questions.

1. **Service health** — Are new orders moving through Kafka and the status writer at the expected rate?
2. **Earlier work** — Did the delayed events produce the correct business outcomes?
3. **Coverage** — Which orders, time intervals and downstream systems did the checks actually cover?

By the end of the exercise you will submit a closure recommendation and a short review that explains what happened, what remains uncertain and how the team will test its improvements.

## 2. Set recovery criteria · 10 minutes

Read the [original timeline](incident-timeline.csv). The rollback was reported complete at 10:06. The 10:07 and 10:08 samples met the incident team's threshold for entering recovery monitoring. At 10:08 the offset gaps on partitions 0 and 1 were still 10 and 15 respectively.

For this exercise the service owner agrees to the following stricter closure checks. These thresholds belong to this workload.

| Evidence | Required result |
| --- | --- |
| Customer-visible status | Fewer than five late orders per 100 checked in each of three consecutive one-minute windows |
| Kafka progress | Log end minus committed offset is at most 10 on each partition in the same windows |
| Replica health | Zero offline and zero under-replicated partitions in those windows |
| Earlier events | Exactly one confirmed business outcome per expected event ID in the exercise manifest |
| Scope review | The service owner confirms coverage of the affected interval, including orders outside the monitor samples, and verifies outcome correctness |

A missing minute breaks the streak. Recheck the latest sample time against the incident clock before presenting a decision. The worksheet takes the review minute separately. At minute 13, a file ending at 10:12 resets the streak to zero and returns HOLD. A future observation raises an error. Supply the review time independently of the file.

Kafka's committed position is where the group can resume. The consumer's `records-lag-max` uses current position, which can be ahead of committed progress. Neither measurement verifies a database write. Use the status store and customer-facing read path to verify outcomes. See [Chapter 069](069-producer-errors-and-consumer-stalls.md) for a premature commit example.

## 3. Reconcile the earlier orders · 15 minutes

The original monitor recorded six late orders at 10:00, twelve at 10:01, eighteen at 10:03, eight at 10:06 and one at 10:07. The cohorts were distinct. That gives **45 sampled deadline misses**. The monitor has gaps, so this figure cannot establish the full incident impact or the number of unique customers.

The rest of this case is a synthetic continuation. The exercise assigns IDs `e01` through `e45` to those delayed events. Assume each should produce one durable status transition. In a real investigation, obtain the expected IDs from an independent acceptance ledger. Use event IDs because an order can have several legitimate status transitions.

### Compare identities and counts

At 10:11 the outcome export contains 45 rows. The last two rows both contain `e44`. There is no `e45`.

| Event | Expected occurrences | Reported occurrences | Question |
| --- | ---: | ---: | --- |
| e01 through e43 | 43 total | 43 total | Do the status values and versions match? |
| e44 | 1 | 2 | Did the writer apply the transition twice, or did the export repeat a row? |
| e45 | 1 | 0 | Was the write delayed, skipped or excluded from the export? |

A row count alone would pass. A set comparison would catch the absent ID but discard the duplicate count. The worksheet uses a Python `Counter` to preserve both.

### Investigate before replay

Check the audit trail for e44 and e45 against the original source IDs. Verify the expected state transition, customer view and downstream side effects. If a write is uncertain, involve the service owner before retrying it. Replaying the entire group can repeat actions already completed.

For this continuation, the application owner finds that a reporting join repeated e44 and omitted e45. At 10:12 a corrected export and the underlying audit records show one transition for each ID. No replay was needed. This finding explains the reconciliation discrepancy. The original status delay still needs investigation.

At 10:13 the owner confirms that the acceptance ledger covers the interval from the last known healthy observation through the current check, including unsampled minutes. The team verifies the expected outcomes across that scope, checks for earlier unresolved work and documents the results. The worksheet represents that external decision with a Boolean flag. It has no access to those systems.

## 4. Run the closure exercise · 15 minutes

Download [incident-closure.py](incident-closure.py). Run it from its directory with Python 3.11 or later. On Windows with the Python 3.11 launcher use `py -3.11 incident-closure.py`.

```bash
python3 incident-closure.py
```

Expected output

```text
10:10 streak=2 missing=1 extra=0 scope=False HOLD
10:11 streak=3 missing=1 extra=1 scope=False HOLD
10:12 streak=4 missing=0 extra=0 scope=False HOLD
10:13 streak=5 missing=0 extra=0 scope=True REVIEW
```

The 10:08 gap of 15 fails the partition check. The first qualifying window is 10:09. At 10:11 the third consecutive window qualifies, yet reconciliation fails. At 10:12 the ID counts agree, but the scope review is outstanding. At 10:13 the incident commander can review closure.

**REVIEW** means the supplied checks passed. The incident commander still needs current evidence, service-owner confirmation and a clear handoff for remaining risks. The script does not verify payloads, ordering, event timestamps, the accuracy of the manifest or the truth of the scope flag.

Try each change in a fresh copy.

- Remove the 10:11 window from `WINDOWS`. At 10:13 only two consecutive minutes qualify. Expect HOLD.
- Replace the final observation's partition 1 gap of 5 with 11. The streak resets to zero. Expect HOLD.
- Replace the final `True` scope flag with `False`. The healthy streak and ID match remain intact. Expect HOLD.

**Write the 10:13 update.** Keep the time of rollback, the observation period and the closure recommendation distinct.

> Orders EU has completed five consecutive healthy checks since 10:09 UTC. All 45 sampled delayed events have one confirmed outcome each. The service owner verified the wider order ledger and customer-visible results. We recommend closing active response after the commander's review. The cause of the original write delays remains under investigation.

## 5. Write a blameless review · 15 minutes

A blameless review reconstructs decisions using the information available at the time. Describe the conditions that shaped the response, the safeguards that helped and the evidence the team lacked. Assign responsibility for improving those safeguards.

### Worked review

**Impact** — The monitor observed 45 missed status deadlines across distinct sampled cohorts. The largest observed sample had 18 late orders out of 100. The exact beginning of degradation and the total number of late orders remain unknown. Eventual completion does not erase a missed deadline.

**Detection and response** — The first observed breach was at 10:00 UTC. The alert arrived at 10:01 and the commander declared the incident at 10:02. The application owner reported database write timeouts at 10:04. An approved rollback started at 10:05 and was reported complete at 10:06.

**What helped** — The team kept the incident open while earlier orders were reconciled. Comparing event counts by ID exposed a reporting defect and avoided unnecessary replay.

**Open causal question** — A deployment completed at 09:59. Delays declined after rollback. The timing supports investigating the release. Compare application revisions, connection pool waits, database latency and workload changes before attributing the delay to a specific change. Preserve competing explanations if the evidence is incomplete.

**Decision context** — Replace “the responder missed a duplicate” with “the report displayed a total of 45 and did not expose per-ID counts.” This identifies a change the team can test.

### Assign preventive actions

Use the review date as day zero. These are example commitments for the exercise.

| Action | Accountable owner | Due | Evidence required to close |
| --- | --- | --- | --- |
| Correct the reconciliation report | Reporting engineer | Day 3 | A fixture with 45 rows, a repeated e44 and absent e45 fails. A corrected fixture passes |
| Capture write latency and connection pool waits by release | Status writer owner | Day 7 | A controlled slow-write test shows the affected release and time window |
| Test the response procedure with missing telemetry | On-call lead | Day 10 | A rehearsal with a missing minute blocks closure until three fresh consecutive checks pass |

**Submit** a closure recommendation, the UTC timeline, a supported finding, an unresolved question and two owned actions with acceptance tests. Record the actual closure time only after the decision is made. Track preventive work separately until its acceptance evidence is reviewed.

**Lab observation.** Kafka delivered two reports with 45 rows each. Replacing e45 with a second e44 held the first report even with three healthy windows. The corrected set qualified for review. A report mismatch still requires checking the underlying ledger before replay.

### Primary references

- [Kafka consumer positions and commits](https://kafka.apache.org/41/javadoc/org/apache/kafka/clients/consumer/KafkaConsumer.html) and [client lag metrics](https://kafka.apache.org/41/operations/monitoring/)
- [Google SRE, Postmortem Culture](https://sre.google/sre-book/postmortem-culture/) and [Postmortem Culture in Practice](https://sre.google/workbook/postmortem-culture/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 072, Run an on-call simulation](072-run-an-on-call-simulation.md)
