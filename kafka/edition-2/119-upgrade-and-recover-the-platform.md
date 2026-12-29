# Chapter 119 — Upgrade and recover the platform

[Previous · 118](118-operate-under-peak-load.md) · [Master contents](MASTER-TOC.md#part-20) · Part 20 · Enterprise architecture and final project

**60 minutes** · Professional · [Recovery scenarios](orders-recovery.json) · [Python evaluator](orders_recovery.py) · [Tests](test_orders_recovery.py)

## 1. Separate the two decisions · 5 minutes

The brokers are running the new binaries. A dashboard query works in the standby Region. Can you finalize the upgrade? Could the standby safely accept orders if the primary failed now?

Treat these as separate exercises. First rehearse a controlled version change. Restore a known healthy baseline before the regional outage exercise. Never introduce an outage during a rolling change in this lab. The [Chapter 116 cluster](116-build-the-order-platform.md) has three combined controller and broker processes in one cluster. It can illustrate a rollout. It cannot demonstrate regional recovery by itself.

Your deliverables are an upgrade record and a timed recovery decision. Use the [project brief](order-brief.json) for both. The offline exercise needs Python 3.11+ and no cluster.

## 2. Rehearse the upgrade · 15 minutes

Reuse the historical version pair from [Chapter 064](064-version-upgrades-and-feature-levels.md). Strimzi 1.0.1 lists Kafka 4.1.2 and 4.2.0. Verify the installed operator, supported versions, image digests and client compatibility for any actual change. Keep classic-to-Streams group migration out of this 4.2.0 exercise. Apache documents an offline migration defect (KAFKA-20254) fixed in 4.2.1. Check operator support before selecting a patched release. Here each process restart affects both broker and controller capacity.

| Stage | Kafka binaries | Desired metadata level | Evidence needed to advance |
|---|---|---|---|
| Baseline | 4.1.2 | 4.1-IV1 | Healthy quorum, full ISR, recoverable source and sink, working CDC and dashboard |
| Operator-managed Kafka rollout | Mixed during transition | 4.1-IV1 | Check each replacement's image, quorum progress, leader availability and replica recovery |
| Observation | All 4.2.0 | 4.1-IV1 | Verify actual feature level, reconcile orders and repeat the healthy load exercise |
| Separate finalization decision | All 4.2.0 | 4.2-IV1 if approved | Confirm downgrade limits, recovery plan and a new feature-level report |

In a scratch copy of [orders-lab.yaml](orders-lab.yaml), change only the Kafka resource's `spec.kafka.version` for the first rollout. Keep `metadataVersion` explicitly pinned. Review the diff before any lab change. Use Strimzi's supported procedure and let the operator manage restarts. The following commands inspect the running lab using a verified lab context and the Chapter 116 broker client.

```bash
set -euo pipefail
k=(kubectl --context "${LAB_CONTEXT:?}" -n orders-lab)
"${k[@]}" get kafka orders -o yaml
"${k[@]}" get pods -l strimzi.io/pool-name=dual -o wide
pod=$("${k[@]}" get pods -l strimzi.io/pool-name=dual -o jsonpath='{.items[0].metadata.name}')
cli=("${k[@]}" exec "$pod" -c kafka --)
server=orders-kafka-bootstrap:9092
"${cli[@]}" /opt/kafka/bin/kafka-features.sh --bootstrap-server "$server" describe
"${cli[@]}" /opt/kafka/bin/kafka-metadata-quorum.sh --bootstrap-server "$server" describe --status
"${cli[@]}" /opt/kafka/bin/kafka-metadata-quorum.sh --bootstrap-server "$server" describe --replication
"${cli[@]}" /opt/kafka/bin/kafka-topics.sh --bootstrap-server "$server" \
  --describe --topic 'orders[.]accepted' | python3 orders-replicas.py
```

Run the checks as a Bash script. A failed inspection stops the script. Treat the stage as unverified until the missing evidence is collected. Capture results before and after the roll. Select a Ready Pod if the first one is restarting. Inspect actual image IDs on all three Pods using Chapter 116. Compare the finalized metadata level with the manifest. A quorum leader alone cannot establish that all voters are caught up. Check follower progress with the quorum tool's `describe --replication` output.

**Stop condition.** If replicas fail to rejoin, the controller quorum is unstable or orders disappear, halt further planned changes and investigate operator conditions. Before finalization, confirm the documented downgrade path for the actual feature levels and software. After finalization, an older image may be unable to read the metadata. Keep a tested forward repair or isolated restore available. A Git revert alone cannot undo an on-disk format change.

## 3. Find the last complete recovery point · 15 minutes

Set outage time to 12:00:00 UTC. The **recovery point objective (RPO)** allows at most 60 seconds of exposure. For every partition, establish the latest source time through which all expected orders are recoverable. Use independent source manifests with event IDs, commit times and partition assignments. Check content as well as IDs against recovered history.

Suppose partition 7 contains a record committed at 11:59:58, but an earlier order is missing. The last complete, reconciled checkpoint is 11:58:45. The recent record cannot close that gap. If all other partitions are complete through 11:59:50, the common boundary is 11:58:45. Exposure is 75 seconds.

- Record boundaries as seconds relative to the outage. In this example, partition 7 has −75 and the others have −10.
- Take the earliest verified boundary and subtract it from outage time. The result measures potential exposure. Count actual missing orders separately.
- For an idle partition, use a verified source checkpoint proving no earlier omissions. Use `null` when evidence is unavailable. Never infer completeness from the newest timestamp or matching offset numbers across clusters.

A missing milestone prevents verified restoration. If the recorded verification time already exceeds 900 seconds, report the overrun even when other evidence is missing. The evaluator assumes the boundaries already account for recoverable source history and sink reconstruction. It cannot establish those facts from Kafka offsets. If a required database or ledger is unavailable, withhold the affected evidence.

## 4. Time restoration and test the decision · 15 minutes

The **recovery time objective (RTO)** allows 900 seconds from disruption to verified service. Detection consumes part of that budget. Read the baseline timeline in [orders-recovery.json](orders-recovery.json). Each value is elapsed seconds from the same outage.

| Elapsed | Evidence |
|---:|---|
| 45 s | The incident is detected. |
| 120 s | Old writers are fenced. Verify they can no longer commit, including through stale connections. |
| 380 s | The isolated candidate is ready for inspection. |
| 600 s | The team reconciles recoverable orders through the agreed boundary and accounts for the remaining tail. |
| 655 s | An authorized synthetic order appears exactly once on the candidate dashboard. |
| 720 s | Traffic returns to the selected writer. |
| 840 s | Independent checks confirm successful writes, dashboard freshness and correct totals under resumed traffic. |

These are simulated observations. In a live drill, require confirmed fencing, reconciled data and explicit acceptance of any exposure before reopening traffic. Stop if a prerequisite fails. Do not treat later timestamps in a flawed report as authorization to proceed.

```bash
python3 -m unittest -v test_orders_recovery
python3 orders_recovery.py
```

| Scenario | Exposure | Verified restoration | Exercise decision |
|---|---:|---:|---|
| baseline | 45 s | 840 s | PASS |
| stale | 75 s | 840 s | HOLD for RPO |
| slow | 45 s | 930 s | HOLD for RTO |
| unknown | Unverified | Unverified | HOLD for missing partition 7 evidence |

The slow case routes traffic at 720 seconds. Ending the clock there would hide a 30-second overrun. The unknown case records a service timestamp, but the checker withholds verified recovery because the data boundary is incomplete. The script prints every scenario, including expected holds. Read the individual decisions.

**Exercise.** In a scratch copy, set partition 7 to −60 and service verification to 900. Both limits are inclusive. Now remove proof of fencing by setting `fenced` to `null`. The decision changes to HOLD even though the final timestamp is unchanged.

## 5. Plan the return and document residual risks · 10 minutes

Keep the returning Region isolated. Rebuild its history from the current authority, reconcile divergent IDs and verify consumer positions against target data. Rehearse [fencing and failback](076-cutover-fencing-and-failback.md) before a separate switch. A recovered primary must never resume writes automatically while the standby owns them.

Hand the release reviewer two independent results. Include the last verified reversible step, actual versions, replication evidence, outage clock, partition boundaries, missing IDs, canary receipt, freshness samples and owner for each open issue. The baseline has only 15 seconds of RPO margin and 60 seconds of RTO margin. Record uncertainty from clocks and checkpoints if it could change the decision.

A simulated PASS leaves the actual upgrade, regional writer isolation, independent backups, replay under live traffic and failback unverified. Carry each gap into Chapter 120.

**Lab observation.** The local lab verified all 36,000 numbered payloads on replay, including 12,000 written while a broker was down. In separate timeline simulations, 75 seconds of exposure and 930 seconds to verified restoration each triggered HOLD. A broker restart cannot establish regional recovery or upgrade safety.

### Primary references

- [Strimzi 1.0.1 supported Kafka versions](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/kafka-versions.yaml)
- [Strimzi upgrade and downgrade procedures](https://strimzi.io/docs/operators/1.0.1/deploying)
- [Apache Kafka 4.2 upgrade guide](https://kafka.apache.org/42/getting-started/upgrade/)
- [Apache Kafka KRaft operations](https://kafka.apache.org/41/operations/kraft/)
- [AWS Well-Architected recovery objectives](https://docs.aws.amazon.com/wellarchitected/latest/framework/rel13-bp01.html)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 120, Defend the production readiness decision](120-defend-the-production-readiness-decision.md)
