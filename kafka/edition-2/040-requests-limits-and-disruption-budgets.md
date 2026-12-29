# Chapter 040 — Requests, limits and disruption budgets

[Previous · 039](039-persistent-volumes-and-reclaim-policies.md) · [Master contents](MASTER-TOC.md#part-07) · Part 07 · Kubernetes and Strimzi administration

**60 minutes** · Maintenance investigation · Paper or [Python 3.11+ worksheet](drain-review.py) · No cluster required

A platform engineer tries to drain worker w1 for patching. Kubernetes refuses to evict a Ready Kafka Pod. A dashboard shows only 30% CPU usage on another worker. The engineer expects the replacement to fit there.

**Why was the eviction refused? Would the replacement fit if the eviction succeeded?** These questions require different evidence. You will also check whether Kafka could continue acknowledging writes during the move.

## 1. Establish the maintenance target · 10 minutes

A **node drain** marks a Kubernetes worker unschedulable and attempts to remove its workloads so maintenance can proceed. This exercise examines one voluntary eviction through the Kubernetes Eviction API. It uses a synthetic three-node Kafka deployment running Strimzi 1.0.1. The single-node course lab stays unchanged.

| Kafka node | Worker | Zone | Pod Ready | Roles |
|---:|---|---|---|---|
| 10 | w1 | A | Yes | Broker and controller |
| 11 | w2 | B | Yes | Broker and controller |
| 12 | w3 | C | No | Broker and controller |

The target is **node 10’s Pod on w1**. Each combined node is a metadata voter. Independent quorum evidence shows that voter 12 is currently unreachable. For orders partition 0, replicas are 10, 11 and 12, the ISR is 10 and 11, and broker 11 leads. The producer requires `acks=all` with minimum ISR 2.

A **PodDisruptionBudget (PDB)** limits voluntary disruptions of Pods matching its selector. It cannot stop an involuntary worker failure. A Pod already unavailable because of such a failure can consume the remaining disruption allowance.

The first question is whether the eviction can proceed. The second is where the replacement could run. The third is whether the surviving Kafka nodes can do their jobs before that replacement becomes usable.

## 2. Calculate what the scheduler needs · 10 minutes

Kubernetes uses **requests** when deciding whether a Pod fits. **Limits** constrain resource use at runtime. On Linux, a CPU limit can cause throttling. Exceeding a memory limit can result in an out-of-memory kill. A Kafka container needs memory beyond its JVM heap, including native allocations and buffers.

This illustrative `KafkaNodePool` fragment covers the Kafka container. It omits other required fields. Leave the course manifest unchanged.

```yaml
spec:
  resources:
    requests:
      cpu: 2000m
      memory: 4Gi
    limits:
      cpu: 4000m
      memory: 6Gi
```

The admitted Pod also contains a long-running monitoring sidecar. For this calculation, assume no additional Pod overhead or higher effective init-container requirement.

| Container | CPU request | Memory request |
|---|---:|---:|
| Kafka | 2,000m | 4,096 MiB |
| Monitoring sidecar | 250m | 512 MiB |
| **Total** | **2,250m** | **4,608 MiB** |

Use the admitted Pod specification when auditing actual workloads. Inspect added containers, init containers and overhead. Compare effective requests with each candidate worker’s allocatable capacity after subtracting existing scheduling requests. A low utilization graph cannot establish this remaining capacity.

| Candidate worker | Zone | Remaining CPU | Remaining memory | Initial finding |
|---|---|---:|---:|---|
| w4 | A | 2,100m | 5,120 MiB | Short by 150m CPU |
| w5 | B | 4,000m | 8,192 MiB | Enough resources, incompatible disk zone |

The current PV requires zone A, as in [Chapter 039](039-persistent-volumes-and-reclaim-policies.md). Neither candidate works. The zone A worker is short by 150m of CPU. Freeing that amount on the zone B worker cannot make the existing volume attachable there. CPU and memory must fit together on one eligible worker. Capacity across workers cannot be pooled for a single Pod.

## 3. Explain the eviction rejection · 15 minutes

Strimzi 1.0.1 accepts the following illustrative setting in the **Kafka** resource. It controls the generated disruption budget when automatic PDB generation is enabled.

```yaml
spec:
  kafka:
    template:
      podDisruptionBudget:
        maxUnavailable: 1
```

Strimzi converts this setting into a Kubernetes `minAvailable` value for Pods managed through StrimziPodSet. With three selected Pods and one allowed unavailable, the generated minimum is **two**. Inspect the actual PDB selector and status because a deployment can use custom budgets.

The initial eviction response reports that the request would violate the Pod’s disruption budget. The team verified that one current PDB selects the target, its observed generation matches its generation and no other eviction is in progress. Drain Cleaner is absent from this initial case.

| Field | Initial sample | After node 12 recovers |
|---|---:|---:|
| `spec.minAvailable` | 2 | 2 |
| `status.expectedPods` | 3 | 3 |
| `status.currentHealthy` | 2 | 3 |
| `status.desiredHealthy` | 2 | 2 |
| `status.disruptionsAllowed` | 0 | 1 |

**Hold the drain.** The target is Ready. Removing it would leave just one healthy Pod. The PDB already has zero disruptions available because 12 is unhealthy. The CPU shortage on w4 is a separate placement problem. It did not cause the observed PDB rejection.

When 12 recovers, refresh the PDB status. Check the reported allowance immediately before maintenance. Another eviction or readiness change can consume it. If conditions or generations are stale, obtain current evidence. The exercise concerns a healthy target. Kubernetes has separate eviction behavior for unhealthy Pods under `unhealthyPodEvictionPolicy`.

### When a denial comes from Strimzi Drain Cleaner

Strimzi Drain Cleaner, documented in the Strimzi 1.0.1 operator guide, is an optional admission webhook. In its default mode, it denies the Kubernetes eviction and asks the Cluster Operator to move the Pod. A denial can therefore accompany a planned handoff even when the PDB allows one disruption.

Check the denial message, webhook deployment and mode, operator reconciliation progress, replacement Pod UID and readiness. The documented legacy mode instead allows the webhook request through and relies on a zero-eviction PDB while the operator handles movement. Determine which path is installed before interpreting the response.

Do not delete the Pod directly or weaken the PDB to bypass the rejection. Direct Pod deletion bypasses the Eviction API’s PDB check. It leaves the Kafka and placement risks unresolved.

## 4. Test the maintenance plan offline · 10 minutes

From the Edition 2 directory, run the worksheet. On Windows with the Python 3.13 launcher, use `py -3.13 drain-review.py`.

```bash
python3 drain-review.py
```

Expected output follows.

```text
initial | PDB blocks eviction, CPU, ISR, controller majority
recovered | CPU
other-zone | volume zone
cleaner | check Drain Cleaner handoff
review | continue wider review
```

| Trial | What changes? | What you should conclude |
|---|---|---|
| initial | Node 12 is unhealthy. Candidate w4 has 2,100m available. | Both eviction and replacement face obstacles. Orders would also fall below minimum ISR. |
| recovered | Node 12 is Ready, its replica has rejoined the ISR, voters 11 and 12 can communicate and the PDB allows one eviction. | w4 still lacks CPU. |
| other-zone | Consider a zone B candidate with enough resources. | The existing volume requires A. |
| cleaner | A zone A worker now has 2,500m and 5,120 MiB available. Default Drain Cleaner is enabled. | Verify the operator handoff before interpreting a denial. |
| review | The same capacity is available without Drain Cleaner. | The modeled checks pass. Complete the remaining operational checks. |

Run `python3 drain-review.py recovered` to isolate the second trial. The worksheet uses supplied numbers for one healthy target, one PDB and one partition. It cannot authorize a drain. It counts the remaining members of a supplied communicating voter group against the fixed three-voter majority. The voter evidence is independent of readiness and ISR. It cannot predict elections, other workloads, scheduling plugins, attachment timing or operator behavior.

## 5. Check Kafka independently · 10 minutes

Before releasing worker w1, explain what happens during the interval between eviction and recovery.

| Check | Initial evidence | Required follow-up |
|---|---|---|
| Metadata voters | 10 and 11 communicate. Stopping 10 would leave one of three. | Confirm 12 has caught up and can communicate with 11. Verify stable leadership and current membership. |
| Orders partition 0 | ISR is 10 and 11. Removing 10 leaves one in-sync copy. | Verify 12 rejoins, then check surviving ISR counts for all affected partitions. |
| Replacement placement | w4 lacks CPU and w5 cannot use the disk. | Verify eligible zone A resources and attachment constraints. |
| Other workloads | The ticket lists only Kafka node 10. | Inventory every Pod on w1 and all applicable disruption controls. |

Use [Chapter 034](034-inspect-quorum-health.md) for voter evidence and [Chapter 038](038-node-pools-scheduling-and-rack-awareness.md) for replica placement. A Ready Pod can still be catching up. A single available PDB disruption does not prove that every partition can meet its replication requirement.

**Example ticket response**

> Hold the w1 drain. Node 12 is unavailable, leaving zero PDB allowance. Removing node 10 would also break the controller majority and leave orders partition 0 below minimum ISR. The only compatible candidate worker lacks 150m CPU. The platform team will restore zone A capacity and the Kafka team will verify node 12’s replication and quorum health before rescheduling.

After an approved move, verify the replacement’s PVC identity, placement, readiness, voter catch-up, partition ISR and client outcomes before proceeding to any additional disruption.

## 6. Check your understanding · 5 minutes

1. The dashboard shows 30% CPU utilization. Why can w4 still reject the Pod?
2. With three selected Pods and `maxUnavailable: 1`, what minimum does Strimzi generate?
3. A Ready target has one allowed disruption but its eviction is denied by a webhook. What should you inspect?
4. Does node 12 becoming Ready establish that the Kafka replica has rejoined the ISR?

**Answers**

1. The scheduler needs 2,250m of unallocated requested CPU capacity. Only 2,100m remains.
2. Two available Pods.
3. Identify the webhook and its mode. If it is Drain Cleaner, inspect the Cluster Operator’s handoff and rollout evidence.
4. No. Verify actual replica membership and controller progress independently.

## Primary references

- [Strimzi 1.0.1 · Disruption budget generation](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/cluster-operator/src/main/java/io/strimzi/operator/cluster/model/KafkaCluster.java)
- [Strimzi 1.0.1 · Pod disruption budget template and conversion](https://strimzi.io/docs/operators/1.0.1/configuring)
- [Strimzi 1.0.1 · Drain Cleaner modes](https://strimzi.io/docs/operators/1.0.1/deploying)
- [Kubernetes · Container requests, limits and scheduling](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)
- [Kubernetes · Voluntary disruptions and eviction behavior](https://kubernetes.io/docs/concepts/workloads/pods/disruptions/)
- [Kubernetes · Configuring a PodDisruptionBudget](https://kubernetes.io/docs/tasks/run-application/configure-pdb/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 041, Scaling and partition reassignment](041-scaling-and-partition-reassignment.md)
