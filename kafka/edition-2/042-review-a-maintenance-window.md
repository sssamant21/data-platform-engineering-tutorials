# Chapter 042 — Review a maintenance window

[Previous · 041](041-scaling-and-partition-reassignment.md) · [Master contents](MASTER-TOC.md#part-07) · Part 07 · Kubernetes and Strimzi administration

**60 minutes** · Capstone · Paper or spreadsheet · [Download the synthetic timeline](maintenance-window.csv) · No cluster required

At 01:20 UTC the platform engineer reports that all three Kafka Pods are Ready again. The next worker is due for patching. **If broker 11 goes offline now, can the orders service still write to both partitions?**

Your job is to sign off on each step separately. Submit a placement table, a timed drain sequence, stop conditions and a short handoff. Work through sections 1–4 before reading the answer key.

## 1. Read the change request · 8 minutes

The patch window runs from **01:00 to 02:00 UTC**. The proposed order is w1 followed by w2. Each worker requires 15 minutes for drain, patch and initial recovery, then 10 minutes of continuous healthy observations. Protect the last 10 minutes of the window for contingency. Never overlap moves. The team also suggests running the [Chapter 041 reassignment](041-scaling-and-partition-reassignment.md) during patching.

This is a separate Strimzi 1.0.1 and Kafka 4.1.2 simulation with three broker-only Pods. Three dedicated KRaft controllers on other workers are healthy and progressing throughout. The Cluster Operator reports the expected generation and no pending rollout at preflight. No reassignment is active. Drain Cleaner is absent. The approved process uses the Kubernetes Eviction API with a matching PodDisruptionBudget (PDB). Other workloads have been cleared for this exercise.

Both orders partitions have replicas 10, 11 and 12. Broker 11 leads both partitions at 01:00. By 01:10 broker 12 has rejoined the ISR for partition 1 and taken leadership of that partition. Verify both transitions before proceeding. Broker 11 still leads partition 0. Producers use `acks=all` and the topic has `min.insync.replicas=2`. The **in-sync replica set (ISR)** lists the replicas currently keeping up with the leader. Assume all other partitions, including internal topics, have been checked and can tolerate either single move. In a real review, attach those checks.

## 2. Prove placement before eviction · 12 minutes

| Broker | Current worker | Rack / zone | Claim → volume | Volume allowed zone |
|---|---|---|---|---|
| 10 | w1 | A | data-10 → pv10 | A |
| 11 | w2 | B | data-11 → pv11 | B |
| 12 | w3 | C | data-12 → pv12 | C |

Each Pod requests 2,250 millicores and 5 GiB of memory. The table shows capacity remaining after existing requests. Each spare satisfies all other placement rules. The storage driver supports reattachment within the listed zone after clean detachment.

| Spare | Zone | CPU remaining | Memory remaining |
|---|---|---:|---:|
| w4 | A | 2,500m | 6 GiB |
| w5 | B | 2,300m | 5 GiB |
| w6 | C | 8,000m | 24 GiB |

1. Match each target to a spare. Calculate remaining CPU and memory after placement. Why is choosing the largest worker risky?
2. Record which identities and bindings must survive the move. Explain whether moving the Pod requires assigning its replicas to a new broker ID.
3. Decide whether to include the proposed reassignment. Its estimated copy time alone is 53 minutes 20 seconds.

Use [node pools and racks](038-node-pools-scheduling-and-rack-awareness.md), [volume bindings](039-persistent-volumes-and-reclaim-policies.md) and [resource requests](040-requests-limits-and-disruption-budgets.md) if you get stuck.

## 3. Make a decision at each observation · 15 minutes

Read the [CSV](maintenance-window.csv) one row at a time. Spaces separate broker IDs within each ISR field. Error rates are percentages over the preceding minute. Age measures the oldest order still awaiting processing. The rows summarize continuous monitoring. Assume no unreported breaches between rows. The first qualifying healthy interval begins at 01:30 after the move.

Apply these **fictional change criteria**. Replace them with approved service targets and tested recovery times in an actual plan.

| Decision | Criteria |
|---|---|
| Start a move | Require current evidence, healthy controllers, no conflicting changes, viable placement, three Ready brokers, both ISRs full, PDB allowance at least one, zero offline partitions, errors below 1% and age at most 30 seconds. Check the clock too. |
| Wait during recovery | A single planned absence may reduce each ISR to two and the PDB allowance to zero. Observe continuously. Take no further worker out of service. |
| Stop planned work and escalate | Any offline partition, ISR below two, controller majority loss, unexpected storage binding, errors at least 1% for a full minute or age above 60 seconds. Missing telemetry freezes further action pending verification. |
| Resume eligibility | After a move require all start health checks continuously for 10 minutes. A stop also requires incident-owner clearance and a fresh time check. |

For every partition calculate **remaining ISR = current ISR minus the target broker ID**. Remove the ID only if present. Two remaining replicas meet the minimum count. A leader change, stalled follower or client timeout can still interrupt writes.

Record the earliest safe first start, the first stop signal after that start and the earliest time the health observation period finishes. At 01:20 evaluate the proposed loss of broker 11 on each partition. Determine the latest permissible start for the second worker.

## 4. Write the operator handoff · 10 minutes

Give the platform engineer a numbered plan from preflight to closure. State who watches application health and who owns recovery. Include a response to a denied eviction and a volume that fails to attach. Explain how to check [operator reconciliation](037-reconciliation-and-resource-ownership.md) after the move.

Use this record for each decision. Include source timestamps so another engineer can reconstruct your reasoning.

| UTC | Worker and broker | Evidence and projected ISR | Decision and owner | Next check or deadline |
|---|---|---|---|---|
| 01:00 | w1 / 10 | … | … | … |

## 5. Compare with the worked review · 10 minutes

**Placement.** Broker 10 fits w4 with 250m and 1 GiB left. Broker 11 fits w5 with 50m and zero requested-memory headroom. That tight fit deserves a fresh capacity check and a review of actual memory pressure. Neither target volume permits w6. Preserve the broker ID, PVC identity, bound volume and rack. Record the replacement Pod UID separately. A restart with the same identity and data needs no partition reassignment.

**Scope.** Even a perfectly timed pair of moves consumes 2 × (15 + 10) + 10 = 60 minutes. At 01:00 the first failed check already puts the two-worker plan at risk. At 01:10 explicitly reduce scope to w1 with change-owner agreement or defer both. The timeline assumes agreement for w1. Schedule the replica copy separately. Its 53 minutes 20 seconds exceeds the 50 minutes available before contingency even on an empty schedule.

| UTC | Observation | Reviewer decision |
|---|---|---|
| 01:00 | Removing 10 leaves {11, 12} on P0 and only {11} on P1. | Hold. Investigate broker 12’s absence from the ISR on P1 despite one allowed disruption. |
| 01:10 | Both ISRs full. Removing 10 leaves {11, 12} on each. | Begin w1 only after confirming the revised scope and current checks. |
| 01:15 | Two Ready brokers, two in sync on each partition, no allowance. | Wait through the planned absence. |
| 01:20 | Removing 11 would leave {10, 12} on P0 and only {12} on P1. Age is 33 seconds. | Hold w2. P0 would also need a leader election. Pod readiness alone misses the P1 write risk. |
| 01:25 | Oldest order reaches 73 seconds. | Stop planned work. Escalate to the incident owner and prioritize recovery. |
| 01:30 | Full ISR and age 22 seconds. | Start the stability clock. |
| 01:35 | Five healthy minutes. | Keep observing. |
| 01:40 | Ten healthy minutes. Only 20 minutes remain. | Report recovery evidence. Defer w2 even if cleared. |

The last possible start was **01:25** because a fresh move needs 15 + 10 + 10 = 35 minutes. Starting at 01:40 would require a window through 02:15. Recovery does not extend the approved window.

**Example runbook**

1. The change owner confirms scope, cluster, namespace, time and observers. The Kafka owner records controller progress, assignments, ISR, PDB status and the operator’s observed generation. The application owner records producer errors and order age.
2. The platform owner cordons w1 to prevent new scheduling and uses the approved drain process. If eviction is denied, inspect the budget, admission response and operator events. Leave the Pod intact. Never bypass eviction safeguards to meet the clock.
3. Before patching, verify the drain completed and workloads have a recovery path. Observe the replacement on w4. If attachment stalls, inspect scheduling events, the old attachment and driver status with the storage owner. Preserve the claim and disk. Avoid forced attachment while the old writer may still be active. If patching has not started, consider returning a verified healthy w1 to scheduling under the recovery plan.
4. Verify the patched worker before uncordoning. Check actual Pod placement, broker registration, volume identity, operator conditions and generation, leadership, ISR and client recovery. Uncordoning alone does not move the Pod back. Continue monitoring through the stability interval and record outstanding issues.

**Example update at 01:40 UTC**

> Broker 10 is back in sync on both orders partitions. Order age peaked at 73 seconds and has stayed within the start threshold for ten minutes. We deferred w2 because 20 minutes remain and we need 35. The Kafka and application owners will investigate the catch-up delay and confirm order processing. The platform owner will confirm w1 patch status and arrange a new window for w2.

## 6. Score your submission · 5 minutes

Award one point per demonstrated item in each row.

| Area | First point | Second point |
|---|---|---|
| Causal explanation | Distinguishes PDB from ISR | Explains the P1 risk at 01:20 |
| Analysis | Matches both volumes and computes headroom | Derives the 01:25 cutoff |
| Evidence | Records timestamped decisions | Identifies bindings and operator evidence |
| Failure handling | Escalates at 01:25 | Protects the disk and respects eviction denial |
| Communication | Names recovery owners | Defers w2 and separates reassignment |

Pass with **8/10 and no unresolved unsafe action**. Rework any plan that bypasses a denied eviction, deletes a claim to recover a Pod or starts w2 while P1 would fall below minimum ISR.

**Retry scenario.** Suppose the window ends at 02:30, the incident owner clears the change at 01:45 and w5 now has 2,100m free. Time permits a move, but CPU falls short by 150m. Hold until an eligible zone B placement is verified and all checks are refreshed.

**Lab scope.** A separate Kafka test stopped broker 10 and observed both partitions shrink from three in-sync replicas to two. Both accepted writes and recovered to three replicas. The test did not evict a Pod, reattach a volume or prove that the simulated maintenance window is safe.

## Primary references

- [Kubernetes · Safe node drains and eviction](https://kubernetes.io/docs/tasks/administer-cluster/safely-drain-node/)
- [Kubernetes · Persistent volume node affinity](https://kubernetes.io/docs/concepts/storage/persistent-volumes/)
- [Apache Kafka 4.1 · Minimum in-sync replicas](https://kafka.apache.org/41/configuration/topic-configs/)
- [Strimzi 1.0.1 · Drain Cleaner and operator-managed rolling updates](https://strimzi.io/docs/operators/1.0.1/deploying)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 043, Listeners, DNS and network policies](043-listeners-dns-and-network-policies.md)
