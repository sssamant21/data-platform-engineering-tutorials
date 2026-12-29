# Chapter 094 — Argo CD reconciliation and drift

[Previous · 093](093-terraform-state-and-infrastructure-ownership.md) · [Master contents](MASTER-TOC.md#part-16) · Part 16 · Automation, Terraform and GitOps

**60 minutes** · Advanced · [Python 3.11+ offline lab](reconciliation-trace.py) · No cluster access required

## 1. Read the incident · 5 minutes

The teams from Chapter 093 have resolved the ownership conflict. Argo CD now manages the Kubernetes manifest for the `orders` topic. The application owner approved a change from six partitions to twelve in a disposable lab after reviewing key routing and capacity.

At 09:04 Argo CD reports **Synced**. The topic resource says **Ready**. A Kafka administrator still sees six partitions. Can you close the change?

Your job is to identify the first piece of evidence that fails to confirm the rollout. By the end you should be able to distinguish an old Git revision, a Kubernetes difference, a delayed operator, a broker discrepancy and a failing application.

## 2. Follow two reconciliation loops · 10 minutes

**Reconciliation** means repeatedly comparing an intended state with an observed state and working to close the gap. **Drift** is a difference between those states. A brief difference during rollout can be expected. A persistent difference requires investigation.

| Component | What it compares | Evidence to collect |
|---|---|---|
| Argo CD | Rendered manifests at the selected Git revision against live Kubernetes resources | Destination, revision, sync status and resource diff |
| Strimzi Topic Operator | Managed KafkaTopic specification against the Kafka topic | Resource generation, observed generation and conditions |
| Service owner | Intended behavior against the actual client experience | Kafka metadata and an approved application probe |

The first two rows are separate controllers. The third is an independent acceptance check. Argo CD can finish its comparison before Strimzi processes a new specification. Argo CD application health is another signal whose meaning depends on resource health checks.

If someone edits a live manifest, Argo CD may report `OutOfSync`. Whether it corrects the change automatically depends on the application's sync policy, including self-healing. If someone changes only the broker-side topic, the Kubernetes manifest can still match Git. Inspect the Topic Operator and Kafka directly in that case.

## 3. Trace the approved change · 15 minutes

In this exercise `r6` and `r12` are short labels for two Git revisions. In an actual review record the exact commit, rendered output, destination cluster and namespace. The only intended difference in this resource is the partition count.

```diff
 spec:
-  partitions: 6
+  partitions: 12
   replicas: 3
```

The following **simulated live resource** represents 09:04 using the Strimzi 1.4.0 resource format. The lab's Kafka cluster resource is named `lab-7`. The topic name defaults to the resource name here. This standalone example uses a later schema reference than the Chapter 015 installation. Verify the installed CRD and operator support before adapting it. Keep the server-generated generation and status out of the desired Git manifest.

```yaml
apiVersion: kafka.strimzi.io/v1
kind: KafkaTopic
metadata:
  name: orders
  namespace: streaming
  generation: 8
  labels:
    strimzi.io/cluster: lab-7
spec:
  partitions: 12
  replicas: 3
status:
  observedGeneration: 7
  conditions:
    - type: Ready
      status: "True"
```

Read the evidence in order.

1. Confirm that Argo CD compared the approved revision with the intended destination. Inspect the rendered partition count and live field even when the summary is green. Review configured diff exclusions if they disagree.
2. Compare `metadata.generation` with `status.observedGeneration` on the same resource. Record its Kubernetes UID across samples. Recreating a resource with the same name can restart generation numbering. Generation 8 contains the new request. The operator has reported only generation 7. **The Ready condition cannot confirm generation 8.**
3. Resample within the agreed rollout window. If the gap persists, check the cluster label, watched namespace, any reconciliation pause, operator availability and logs. When the generations match, inspect the current conditions and any reason or message. An observed request can still fail.
4. Independently describe the intended Kafka topic. Check the cluster identity, topic name, partition count, leaders and in-sync replicas. A cluster resource name alone cannot authenticate a broker endpoint. If observations conflict, collect fresh time-aligned evidence before assigning a cause.
5. Check that an approved synthetic order reached the expected downstream view within the service objective. Use a unique test ID and a disposable environment. The exercise supplies this result without producing data.

**Incident answer.** Keep the change open. Record the revision, generations 8 and 7, and the six-partition observation. Set a follow-up time with the operator owner. Repeatedly forcing Argo CD to sync would not explain why the operator has yet to report generation 8.

## 4. Diagnose seven snapshots · 20 minutes

Download [reconciliation-trace.py](reconciliation-trace.py). The rows below are independent snapshots. The script uses a common passing sample and changes individual fields to isolate each failure. The probe is pending for A through E.

| Case | Revision | Argo CD | Live partitions | Generation / observed | Ready | Kafka partitions | Probe |
|---|---|---|---:|---|---|---:|---|
| A | r6 | Synced | 6 | 7 / 7 | True | 6 | pending |
| B | r12 | OutOfSync | 6 | 7 / 7 | True | 6 | pending |
| C | r12 | Synced | 12 | 8 / 7 | True | 6 | pending |
| D | r12 | Synced | 12 | 8 / 8 | False | 6 | pending |
| E | r12 | Synced | 12 | 8 / 8 | True | 6 | pending |
| F | r12 | Synced | 12 | 8 / 8 | True | 12 | fail |
| G | r12 | Synced | 12 | 8 / 8 | True | 12 | pass |

Cover the output. For each row, name the first check you would investigate and one piece of evidence you would request. Then run the script from its directory.

```bash
python3 reconciliation-trace.py
```

Expected output

```text
A CHECK REVISION
B CHECK ARGO DIFF
C CHECK GENERATION
D CHECK CONDITION
E CHECK KAFKA
F CHECK APPLICATION
G VERIFIED SAMPLE
PASS 7 snapshots and 8 additional checks
```

- **A and B** — A is synchronized to the older revision. Check Git selection and refresh timing. B has the desired revision but a live difference. Inspect the diff, sync policy and operation history.
- **C and D** — C has old status. D has current status indicating failure. Read the condition details before choosing a remedy.
- **E** — Verify broker identity, metadata freshness and operator events. The evidence alone cannot distinguish a stale observation from a subsequent change.
- **F and G** — F needs application investigation even though the partition count is correct. G verifies only the sampled fields and one probe.

The extra checks cover a wrong target, unexpected rendered value, hidden live difference, missing or inconsistent generation, unknown readiness, missing Kafka metadata and a pending probe. The script expects normalized synthetic inputs. It does not query controllers, enforce a time budget or authorize a release.

**Test a same-name replacement.** Imagine that the generation and observed generation both read 8 but the topic ID changed since approval. The updated worksheet returns `CHECK TARGET` for a changed topic ID or Kubernetes UID. Obtain a new baseline and verify data continuity before using that resource's status to approve the release.

## 5. Decide how to recover · 10 minutes

A teammate suggests reverting Git to six partitions. First establish whether Kafka has already expanded the topic. Kafka cannot reduce the partition count in place. A Git revert after expansion can leave the desired and actual counts permanently different.

Increasing the count can also change the partition selected for future records under key-based hashing. Existing records stay in their original partitions. If order-sensitive clients are affected, engage the application owner, assess per-key processing and agree on a forward fix. If six partitions are essential, design a separate topic migration with replay, deduplication, verification and a controlled client cutover. Avoid deleting the managed topic as a shortcut.

**Exit exercise.** Write a handoff for F. Include the approved revision, what you verified, what remains uncertain and the next owner.

> Revision r12 is synced. Strimzi reports generation 8 ready and Kafka shows twelve partitions. The synthetic order failed the downstream check. Keep the change open. The orders team will trace the test ID through producer acknowledgments, consumer processing and the sink before we reassess.

**Lab observation.** Argo CD synchronized two pinned revisions in a disposable cluster. The first produced six partitions and the second produced twelve. Strimzi reported the matching generation and Ready condition each time. The Kafka CLI confirmed both counts. The Kubernetes UID and Kafka topic ID remained stable. This test used an empty topic, so downstream delivery still needs a separate probe.

### Primary references

- [Strimzi 1.4.0 KafkaTopic CRD](https://github.com/strimzi/strimzi-kafka-operator/blob/1.4.0/install/cluster-operator/043-Crd-kafkatopic.yaml)
- [Argo CD — Target state, sync status and health](https://argo-cd.readthedocs.io/en/stable/core_concepts/)
- [Argo CD — Automated sync and self-healing](https://argo-cd.readthedocs.io/en/stable/user-guide/auto_sync/)
- [Strimzi — Managing Kafka topics and checking reconciliation](https://strimzi.io/docs/operators/latest/deploying.html)
- [Strimzi — KafkaTopic status schema](https://strimzi.io/docs/operators/latest/configuring.html)
- [Apache Kafka 4.1 — Modifying topics and partition limits](https://kafka.apache.org/41/operations/basic-kafka-operations/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 095, CI policy checks and progressive delivery](095-ci-policy-checks-and-progressive-delivery.md)
