# Chapter 095 — CI policy checks and progressive delivery

[Previous · 094](094-argo-cd-reconciliation-and-drift.md) · [Master contents](MASTER-TOC.md#part-16) · Part 16 · Automation, Terraform and GitOps

**60 minutes** · Advanced · Python 3.11+ · [Policy checker](topic-policy.py) · [Unsafe practice manifest](orders-candidate.json)

## 1. Catch a dangerous number · 5 minutes

The `orders` topic from Chapter 094 now has twelve partitions and three replicas per partition. The recovery team wants two days to replay orders after an outage. The approved change extends time-based retention from 24 hours to 48 hours. A reviewer sees this line in the rendered KafkaTopic JSON.

```json
{"retention.ms": 3600000}
```

What would happen if the team approved it? Divide by 1,000, then by 60 twice. The candidate requests **one hour**. Under the topic's delete policy, older log segments could become eligible for deletion. Increasing retention later cannot restore deleted records.

By the end you will reject this request with a command, correct it in a disposable copy and decide whether the team has enough evidence to expand the rollout.

## 2. Define what CI can prove · 10 minutes

**Continuous integration (CI)** runs repeatable checks when someone proposes a change. A syntax check asks whether a parser can read the file. A schema check asks whether the resource has a valid structure. A policy check asks whether this particular change is authorized. A valid integer can still violate a recovery requirement.

The lab uses one rendered JSON document and one independent approval record. The previous manifest contains an explicit `retention.bytes` of −1. Keep that setting unchanged. For a delete-policy topic a finite byte limit can shorten the available history on a busy partition even when the time limit is generous.

| Evidence | Required value for this lab |
|---|---|
| Resource | kafka.strimzi.io/v1 KafkaTopic named orders |
| Target | Namespace streaming, Strimzi cluster label lab-7 |
| Layout | 12 partitions, 3 replicas |
| Cleanup and size | delete, retention.bytes = −1 |
| Requested time | 48 × 60 × 60 × 1,000 = 172,800,000 ms |

The checker accepts exactly these fields and types. It rejects extra fields, a changed target and a quoted number. This strictness is a local teaching policy. It intentionally rejects the previous 24-hour value as well. No production approval follows from passing this comparison.

## 3. Run the rejection and correction · 20 minutes

Save [topic-policy.py](topic-policy.py) and [orders-candidate.json](orders-candidate.json) together. Use Bash in that directory. The commands run locally without credentials. Never apply the practice manifest.

```bash
(
set -e
python3 topic-policy.py --test
if python3 topic-policy.py orders-candidate.json; then
    echo "Unexpected acceptance"
    exit 1
else
    rc=$?
    echo "exit=$rc"
    test "$rc" -eq 1
fi
)
```

Expected output

```text
PASS 20 policy checks
REJECT root.spec.config.retention.ms value
exit=1
```

The outer parentheses keep failures inside a subshell. The block returns success only after the self-test and expected rejection. For a candidate file, exit 0 means the document matches the approval record. Exit 1 identifies a policy mismatch. Exit 2 indicates an input or usage error. The test mode checks the checker itself. A release job must also run the checker on the rendered candidate and stop on any nonzero result. The exercise above deliberately expects a rejection.

Read `unique()` and `compare()`. A duplicate JSON key could hide an earlier value if a parser silently keeps only the last occurrence. The checker rejects duplicates while parsing. It compares types before values so that an integer and an equal floating-point number remain distinct.

Create a temporary correction. Use the same strict decoder before making any edits so that duplicate fields cannot disappear during reserialization. This command verifies the one-hour fixture, changes only the retention value in memory, runs the same checker on a temporary file and removes that file when the block finishes.

```bash
python3 - <<'PY'
import json
import subprocess
import sys
from pathlib import Path
from runpy import run_path
from tempfile import TemporaryDirectory

policy = run_path("topic-policy.py")
raw = Path("orders-candidate.json").read_text(encoding="utf-8")
candidate = json.loads(raw, object_pairs_hook=policy["unique"],
                       parse_constant=policy["invalid_constant"])
if policy["compare"](candidate, policy["APPROVED"]) != "root.spec.config.retention.ms value":
    raise ValueError("Expected the retention mismatch")
if candidate["spec"]["config"]["retention.ms"] != 3600000:
    raise ValueError("Expected the one-hour fixture")
candidate["spec"]["config"]["retention.ms"] = 48 * 60 * 60 * 1000
with TemporaryDirectory() as folder:
    path = Path(folder) / "corrected.json"
    path.write_text(json.dumps(candidate), encoding="utf-8")
    subprocess.run([sys.executable, "topic-policy.py", str(path)], check=True)
PY
```

Expected output

```text
PASS manifest only
```

**Try a second failure.** In the temporary correction block, add `candidate["spec"]["replicas"] = 1` before the temporary directory opens. The checker rejects the replica count. Python raises a process error because the example requires a successful check. Restore the original block before continuing.

In a real pipeline, protect the checker and approval record from unreviewed edits. Render the exact revision for each destination. Compare the full resource inventory against the approved baseline, including removals. Validate the installed custom resource schema and use an authorized server-side dry run to exercise admission without persisting the change. Use the deployment identity and the same API operation planned for rollout. A dry run requires the same authorization as the real request. If an admission webhook blocks the dry run, check its side-effect declaration and dry-run handling with its owner before proceeding. Check the actual destination independently of the label. A dry run cannot prove how the Topic Operator or Kafka will behave.

## 4. Decide how far to roll out · 15 minutes

**Progressive delivery** exposes a limited target to a change, measures the outcome and expands only after the evidence meets agreed criteria. A **canary** is that first limited target. Retention applies to the topic. Sending 5% of clients to a new application version cannot limit the effect of changing retention on their shared topic.

Start with capacity. Assume 2 MiB/s of compressed log data across all leaders, steady traffic, three copies and no tiered storage. Extending history by one day adds approximately

```text
2 MiB/s × 86,400 s × 3 copies ÷ 1,024 = 506.25 GiB
```

This is incremental cluster storage. With three brokers and perfectly balanced replicas, each needs about 168.75 GiB more. One broker has only 150 GiB available after the team's reserve. **Hold the change.** That broker is short by 18.75 GiB even before accounting for segment overhead, traffic peaks and recovery activity. Cluster-wide free space can hide a local limit.

Once the storage owner demonstrates sufficient headroom on each broker, use this sequence. The lab checker targets lab-7 only. Additional environments require separately reviewed target identities and rendered artifacts.

| Stage | Evidence to advance | When to hold |
|---|---|---|
| Isolated lab | Approved revision, current Strimzi generation, Ready condition and effective Kafka settings agree | Missing identity, drift or an operator error |
| Representative isolated canary | Compare disk growth, lag and request errors with an unchanged control under similar traffic | Missing measurements, projected reserve breach or service regression |
| Replay exercise | After sufficient history accumulates, read a known test record older than 24 hours within the new window and reconcile its ID | Missing record or failed reconciliation |
| First approved service environment | Verify per-broker headroom, effective settings and end-to-end probes again | Any failed check or incomplete evidence |
| Remaining independent environments | Review each target separately and retain evidence for its owner | Pause expansion on the first failed target |

A five-minute observation can reveal immediate errors. It cannot demonstrate that a record remains readable after 30 hours. A successful 30-hour replay establishes one observation. To evaluate the full recovery objective, test across partitions near the required boundary under representative load and budget a safety margin for replay time. If only one production topic exists, rehearse on a separate representative topic and treat the production change as a single shared event.

**Keep admission and rollout evidence separate.** A duplicate retention key can conceal two conflicting values. Reject the raw candidate before any parser rewrites it. Then run the server dry run on the exact approved artifact. During a staged rollout, compare equivalent workloads over the same interval and allow time to observe delayed effects. A short canary cannot establish a two-day replay window.

## 5. Make the release decision · 10 minutes

The corrected candidate passes CI. Argo CD shows the lab revision as Synced. The service owner wants to proceed immediately. Write a decision that names the blocking evidence, who owns it and what happens next.

> Hold production promotion. The corrected file requests 48 hours, but one broker lacks at least 18.75 GiB of projected capacity. The storage owner will recheck usable space against peak ingest and recovery needs. The application owner will provide replay evidence from the isolated canary before we schedule the shared topic change.

If the unsafe one-hour setting reached Kafka, stop further promotion, establish the effective configuration and compare earliest available offsets with the offsets needed for recovery. Escalate gaps to the data owner and assess independent recovery sources. Reverting Git alone cannot recover lost history. Similarly, shortening a successfully extended window may discard data that consumers now depend on.

**Exit check.** Explain why a schema-valid manifest can be unsafe, why the first canary must be isolated and why a passing policy check cannot override a capacity shortfall.

**Lab observation.** The policy rejected the one-hour candidate and accepted the 48-hour correction. A Kubernetes server dry run accepted the one-hour setting after the namespace and cluster label were changed for the lab. An isolated fault injection then reproduced the regression on an empty topic. A targeted Git revert restored 48 hours and preserved an unrelated handoff commit.

### Primary references

- [Apache Kafka 4.1 — Topic retention settings](https://kafka.apache.org/41/configuration/topic-configs/)
- [Strimzi — KafkaTopicSpec fields](https://strimzi.io/docs/operators/latest/configuring.html)
- [Google SRE Workbook — Canarying releases](https://sre.google/workbook/canarying-releases/)
- [Kubernetes — API dry-run behavior](https://kubernetes.io/docs/reference/using-api/api-concepts/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 096, Recover from a failed release](096-recover-from-a-failed-release.md)
