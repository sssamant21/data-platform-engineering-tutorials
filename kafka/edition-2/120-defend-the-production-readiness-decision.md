# Chapter 120 — Defend the production readiness decision

[Previous · 119](119-upgrade-and-recover-the-platform.md) · [Master contents](MASTER-TOC.md#part-20) · Part 20 · Enterprise architecture and final project

**90 minutes** · Professional checkpoint · [Decision record](orders-release-decision.md) · [Project brief](order-brief.json)

## 1. Define the decision · 10 minutes

Checkout wants to send tomorrow's orders through the new pipeline. The dashboard team reports a 250 ms p95. Support asks why some orders took 40 seconds to appear. The platform team has a successful recovery simulation. The product owner asks, “Would you move traffic today?”

Your task is to recommend **release or hold** for a specific version, environment and traffic scope. Give the product owner enough evidence to challenge your answer. You can earn full credit for stopping an unsafe change.

Copy the [decision record](orders-release-decision.md). Identify the candidate, the cloud track you chose, the current service that would remain in use and the impact on customers if your choice is wrong. State whether the project brief's proposed targets have been accepted for that environment. Use them as the grading thresholds for this exercise.

## 2. Reproduce the evidence · 20 minutes

From the edition directory, run the following with Python 3.11+ and SQLite support. Save the revision, runtime version and output with your review. These commands use local examples only.

```bash
git rev-parse HEAD
python3 --version
python3 order-brief.py
python3 -m unittest test_orders_replicas test_orders_audit test_orders_peak test_orders_recovery
python3 orders_peak.py normal
python3 orders_recovery.py
```

Run the incident separately. Expect a JSON decision of HOLD and exit status 1. A traceback is a failed exercise.

```bash
rc=0
report=$(python3 orders_peak.py stall) || rc=$?
printf '%s\n' "$report"
test "$rc" -eq 1
python3 -c 'import json,sys; sys.exit(json.load(sys.stdin)["decision"] != "HOLD")' <<< "$report"
```

Classify each claim by what the evidence can establish. A passing test can mean that a checker correctly rejected an unsafe situation.

| Evidence | Supported conclusion | Question still open |
|---|---|---|
| [115 · Brief](115-business-requirements-and-architecture-decisions.md) | The modeled replay contains 17,550,000 events. | Can the installation sustain the required rate? |
| [116 · Deployment](116-build-the-order-platform.md) | The manifest requests three replicas and a minimum ISR of two. | Are the replicas in sync on distinct hosts with effective access controls? |
| [117 · Reconciliation](117-integrate-cdc-and-streaming-analytics.md) | The local ledger handles exact repeats and detects an equal-value substitution. | Does the running consumer recover from a crash after sink commit and before offset commit? |
| [118 · Peak](118-operate-under-peak-load.md) | Both simulations finish with 360,000 visible orders and 250 ms p95. The stall reaches 40 seconds of sampled age. | Can the real pipeline keep every observation within 30 seconds? |
| [119 · Recovery](119-upgrade-and-recover-the-platform.md) | The baseline timeline gives 45 seconds of exposure and 840 seconds to verified service. | Can an independently deployed recovery site fence the old writer and reproduce those results? |

For live evidence, confirm that the revision, workload, configuration and environment match the proposed candidate. Explain differences. An old run can inform a hypothesis while leaving the current claim open.

## 3. Challenge the strongest claims · 25 minutes

Have a partner choose one question from each group. Working alone, write your answers before opening the worked decision.

### Data integrity

Two $25.99 orders and one $8.02 order total $60.00. A duplicate replaces one of the equal-value orders. Which check detects the error?

Compare the source event IDs with the unique delivered IDs in both directions. Compare order IDs, keys, amounts and currency for each match. Then compare the applied ledger and dashboard totals. Report repeated deliveries separately from repeated business effects. A single missing ID blocks the integrity claim even when count and value match.

### Capacity and freshness

Why did the percentile stay green? At rank 342,000 of 360,000, the p95 can exclude 18,000 slower observations. The first breach at second 331 matters even after the backlog clears. Keep the breach and any successful retest as separate evidence.

Can a replay reader processing 5,000 events/s meet the deadline? The rebuild alone requires 17,550,000 ÷ 3,600 = 4,875 events/s on average. A shared capacity of 5,000 leaves only 4,600 for replay during a 400 events/s peak. That falls short of a steady replay pace during the burst. The final outcome depends on time available to catch up.

**Work the full hour.** Assume one 900-second peak and 2,700 seconds at 100 live events/s. With constant shared capacity and live traffic served first, the replay could process 4,600 × 900 + 4,900 × 2,700 = 17,370,000 events. That leaves 180,000 unfinished at the deadline, even before retries. At least 5,050 shared events/s are needed on average for these two groups if all 3,600 seconds are available. At 5,000 shared reads/s with live traffic back at 100/s, clearing the remaining 180,000 would take at least another 37 whole seconds. A review at 5,050/s leaves no time for reconciliation inside the hour if reads consume that full budget. Allow additional capacity for startup, reconciliation and variability. Time a real isolated rebuild and reconcile its contents.

**Reserve five minutes for reconciliation.** Suppose the full 900-second peak falls within the first 3,300 seconds. Live orders consume 900 × 400 + 2,400 × 100 = 600,000 reads in that interval. The shared floor becomes (17,550,000 + 600,000) ÷ 3,300 = **5,500 reads/s**. Live orders continue during the last 300 seconds. Measure the cost of comparing the frozen cohort while serving them. If the comparison needs the same constrained reader, include that work in the budget.

### Recovery and access

If traffic resumes after 720 seconds but verification ends after 930 seconds, the 900-second objective is missed by 30 seconds. If partition 7 has no completeness evidence, withhold the recovery point claim. Explain who can stop promotion if the original writer still accepts orders.

The Chapter 116 lab uses an unauthenticated plaintext listener. Before proposing production access, demonstrate the intended client identities and permissions, protected connections and rejected unauthorized operations in a representative environment. Check that replay writes only to its isolated output.

## 4. Present the decision · 20 minutes

Use three minutes for the recommendation, seven for questions and ten to revise the record. Start with the decision and customer consequence. Give one measurement that supports release and the strongest reason to stop. End with an owner and the next decision point.

### Worked decision for the supplied evidence

> **HOLD production traffic.** Keep the existing checkout path in service. The modeled dashboard met the 2,000 ms p95 target, but the stalled partition left an order outstanding for 40 seconds at a sample, 10 seconds over the limit. Customers could see stale order status. We have no live proof that replay finishes within an hour or that the recovery site can take over safely. Continue in the isolated lab.

| Owner | Evidence required to reopen review |
|---|---|
| Checkout and Data engineering | Reconcile the closed cohort across source, Kafka and sink after restart. Explain all repeats and show zero missing, changed or double-applied orders. |
| Dashboard | Repeat the peak and the controlled incident after mitigation. Show complete observations, p95 at most 2,000 ms and maximum sampled age at most 30 seconds. |
| Platform | Demonstrate replay under live load, upgrade fallback, writer fencing, regional recovery within both limits and reconciled failback. |
| Security | Review authorized and denied requests, data fields, logs and evidence handling. |
| Product owner | Review the same candidate's results, assign remaining risks and record the scope and date of a new decision. |

If your own evidence supports release, specify the first traffic increment, observation window and named authority to stop it. For example, on a duplicate sink effect, stop expansion, isolate the affected output, preserve offsets and receipts, and invoke the tested fallback. Verify the authoritative writer and reconcile every order accepted during the transition before resuming. Do not switch writers on the strength of a dashboard screenshot.

## 5. Score the defense · 15 minutes

Submit the decision record, a redacted evidence index and the revised recommendation. Award two points for a complete demonstration, one for a partial answer and zero for an unsupported claim.

| Criterion | Full-credit demonstration |
|---|---|
| Causal explanation | Explains how a healthy p95 and a stale order coexist. |
| Execution or analysis | Reproduces the scenarios and computes the replay deficit and recovery margins. |
| Reproducible evidence | Identifies the candidate, methods, commands, boundaries, observations and gaps. |
| Failure handling | Stops on unsafe evidence and specifies fallback, reconciliation and retest conditions. |
| Communication | Makes a clear recommendation with customer impact, owners and a decision point. |

Pass at **8/10 or higher with no unresolved unsafe action**. A learner who identifies missing fencing evidence and stops promotion has handled that risk correctly. A high score establishes the quality of the defense. Only the accountable owner can authorize the actual release.

**Lab observation.** The release recommendation remains HOLD. The short broker and CDC runs exercised separate paths. Neither establishes the full one-hour replay target. At the proposed shared rate, the modeled deficit is 180,000 events. Reopen the decision after timed end-to-end replay, freshness and fenced recovery checks.

### References

- [Course assessment and review](CURRICULUM.md#assessment-and-review)
- [Apache Kafka design and delivery semantics](https://kafka.apache.org/41/design/design/)
- [Google SRE · Reliable Product Launches](https://sre.google/sre-book/reliable-product-launches/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Return to the first lesson](001-what-is-apache-kafka.md)
