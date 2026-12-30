# Chapter 109 — GKE with Strimzi and Managed Service for Apache Kafka

[Previous · 108](108-review-an-azure-migration.md) · [Master contents](MASTER-TOC.md#part-19) · Part 19 · Google Cloud and managed Kafka

**60 minutes** · Professional · [Python 3.11+ offline handoff lab](gcp-handoff.py) · No cloud credentials required

## 1. Find the broker owner · 5 minutes

The orders dashboard runs on Google Kubernetes Engine (GKE). During maintenance, a broker disconnects and one partition temporarily loses an in-sync replica. A teammate opens the application cluster and cannot find a Kafka broker pod.

Is the pod missing, or is the team looking in the wrong place?

Start with the service inventory. Record the client workload, project, Region, bootstrap endpoint and cluster identity. For a Kafka deployment on GKE, also identify its Kubernetes cluster, namespace and Strimzi Kafka resource. For Google's managed service, identify the managed cluster resource and its owning project. An application running on GKE can use either design.

By the end of the lesson you should be able to assign the first investigation, determine who handles an upgrade and state what evidence allows the next maintenance step.

## 2. Compare the operating models · 15 minutes

**GKE Standard with Strimzi.** Google operates the Kubernetes control plane. Your platform team configures node pools and deploys Strimzi's Cluster Operator. The operator reconciles your Kafka resources with the running workloads. Your team owns broker placement, storage, Kafka configuration and the response when reconciliation fails.

**Google Cloud Managed Service for Apache Kafka.** Google runs Apache Kafka on service-managed infrastructure. Your team provisions cluster resources such as vCPU and memory. The service determines the broker count and distributes brokers across three zones. Google selects the zones. Collect managed broker placement separately from the GKE application’s node locations. You still need to verify the placement and health of the replicas for your topics.

| Question | GKE Standard with Strimzi | Managed Service for Apache Kafka |
|---|---|---|
| Where do I inspect a broker failure? | Broker pod, node, volume, operator events and Kafka metadata | Managed cluster state, recent operations, broker metrics and Kafka metadata |
| Who changes the infrastructure? | GKE handles control-plane maintenance and can upgrade node pools. The platform team manages workload readiness and node pool settings. | Google maintains the broker infrastructure. The customer requests supported capacity and configuration changes. |
| Who owns Kafka upgrades? | The Kafka team selects a supported Strimzi and Kafka upgrade path and supervises the rollout. | Google controls available broker software and service maintenance. The customer tracks support and tests compatibility. |
| Who tests the application? | Application and data owners | Application and data owners |
| Who verifies recovery? | Incident lead collects platform, client and business evidence. | Incident lead collects the same evidence and escalates provider issues when needed. |

**Check a capacity change.** Google calculates the initial broker count as the larger of three and the vCPU count divided by 15 rounded up. At 45 vCPUs there are three brokers. At 48 vCPUs the allocation would span four, reducing average vCPUs per broker from 15 to 12. That 20% drop exceeds the default 10% per-broker reduction limit during an upscale. Check memory per broker too. A larger cluster total can still fail the update check.

Reducing compute later does not remove brokers. Use the observed broker inventory when budgeting subnet addresses in Chapter 110.

For the orders workload, check all twelve partitions. A three-zone cluster tells you where brokers can run. It does not prove that every partition has three caught-up copies in separate zones. Verify the actual assignments, leader availability and in-sync replica set (ISR).

**Decision exercise.** The team requires direct control over the broker pod template and disk placement. Who will operate that configuration overnight? If the team only needs to preserve a replay window, translate that requirement into a timed replay test before selecting a deployment model.

## 3. Separate the upgrade paths · 15 minutes

An upgrade ticket says “Kafka is managed, so all versions will stay current.” Split the ticket into the following changes.

### Kubernetes and node maintenance

GKE can automatically update the control plane and node pools. On the Strimzi path, check the upgrade schedule, node capacity, disruption budgets, volume topology and Kafka health before a node drain. Review controller quorum separately from partition replicas. A successful node upgrade does not establish that the Kafka broker version changed.

On the managed path, an upgrade of the **application's** GKE node pool can restart producers and consumers while the managed brokers remain healthy. Correlate pod restarts and group rebalances with the client deployment timeline.

### Kafka broker software

For Strimzi, verify that the installed operator supports the intended Kafka transition. Follow the applicable upgrade procedure for the broker software and KRaft metadata version. Record the point at which downgrade options change. Avoid combining a Kafka upgrade with an unrelated worker rollout during the rehearsal.

Google documents automatic underlying infrastructure updates and critical security patching for its managed service. Its service overview states that the service does **not automatically upgrade Kafka to new minor versions**. Verify the currently supported broker version and migration options before committing to a feature that depends on a newer release. For capacity changes that require rolling restarts, allow for transient request failures on individual brokers.

### Client libraries

The application owner records the deployed library versions, serializers, authentication mechanism, retry settings and required APIs. Rehearse a keyed send, a group restart, an offset commit and a downstream reconciliation. Test any required administration or transaction calls separately. A broker maintenance event does not update the library packaged in an application image.

**Checkpoint.** A dashboard stops receiving orders immediately after a GKE node rollout. An independent consumer is current and the managed cluster shows healthy partitions. Start with the dashboard's pod events, effective identity, network path and group assignment. Preserve the timeline before attributing the failure to the broker service.

## 4. Run the incident handoff drill · 15 minutes

This exercise uses a local on-call policy. The **Kafka platform** team owns the Strimzi broker investigation. The **Cloud platform** team owns the customer response to a managed broker incident and coordinates with Google Cloud support. The **Application** team leads client incidents in either deployment. The program takes an incident category as input. It cannot diagnose the cause from a single metric.

For the next customer-controlled maintenance step, gather four observations from the same cluster and time window.

| Observation | Evidence required for a pass |
|---|---|
| Full ISR | Each orders partition has all three expected replicas in sync. |
| All leaders | Every partition has a reachable leader. |
| Client progress | The expected group advances while known test orders arrive. |
| Sink verified | Independent order IDs and business effects reconcile within the service objective. |

For a known deployment and incident category, a failed check yields HOLD even if another observation is missing. Each check requires an explicit Boolean or an unknown value. A count of 1 cannot substitute for confirmed coverage of twelve partitions. If nothing failed but evidence is incomplete, return UNKNOWN. Both outcomes pause the next discretionary change. REVIEW means all four checks passed and a person can evaluate whether to proceed. The policy does not give the team control over a provider's maintenance schedule.

Save [gcp-handoff.py](gcp-handoff.py) and run it from its directory.

```bash
python3 gcp-handoff.py
```

Expected output

```text
A Kafka platform | HOLD
B Cloud platform | HOLD
C Application | HOLD
D Application | UNKNOWN
E Cloud platform | HOLD
F Unassigned | CHECK inventory
G Kafka platform | REVIEW
H Cloud platform | REVIEW
PASS 8 handoffs and 324 evidence combinations
```

- **A and B** have the same replica deficit. The customer contact changes with the deployment model.
- **C and D** distinguish a stalled consumer from an unverified sink. The application team follows up in both cases.
- **E** retains a known leader failure even when the sink result is missing.
- **F** requires verification of the service inventory before assigning the investigation.
- **G and H** have complete evidence for the four checks. They still require human review.

There are two deployment models, two incident categories and three possible values for each of four observations. The script checks 2 × 2 × 3⁴ = 324 combinations. Only four combinations have complete passing evidence.

**Challenge.** In a scratch copy change case E's `all_leaders=False` to `all_leaders=True`. Keep `sink_verified=None`. The original assertion should fail. Update the expected result for E to `Cloud platform | UNKNOWN` and rerun. Explain which observation is still missing.

**Check both resources at the boundary.** In `gcp-handoff.py`, `upscale(45, 180, 3, 54, 216)` represents current vCPUs, current GiB, observed brokers, target vCPUs and target GiB. Four brokers would average 13.5 vCPUs and 54 GiB each. Both averages fall exactly 10%, within the default limit. At 215 GiB the memory check fails. This whole-unit exercise screens the decrease rule only. Check quotas, disk constraints and actual utilization independently.

## 5. Write the incident update · 10 minutes

Assume case B. All twelve partitions have leaders, but partition 4 has just two of its three replicas in sync. An independent test order reached the dashboard. Write an update identifying the owner, present impact, next action and condition for resuming work.

> Partition 4 has two of three replicas in sync during managed broker maintenance. The latest test order reached the dashboard. The Cloud platform team is checking the cluster operation and replica recovery. We have paused our capacity change. We will reconsider it once all twelve partitions have full ISR, clients continue to progress and the sink reconciles.

For a persistent failure, include the project, Region, managed cluster resource, UTC interval, affected partitions, operation identifier and sanitized errors in the support handoff. For Strimzi, also record the Kafka resource generation, operator conditions, pod events and volume state.

**Exit exercise.** Rewrite the update for case A. Identify one action that now belongs to the Kafka platform team, one task Google still performs and one application check that remains unchanged. Name the owner of the next client library upgrade.

**Lab observation.** The local broker stop reduced the in-sync replica count to two. Both ownership models returned HOLD with different responders. Restoring all replicas changed the result to UNKNOWN because the exercise deliberately withheld sink evidence.

### Primary references

- [Google Cloud — GKE shared responsibility](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/shared-responsibility) · [Standard cluster upgrades](https://docs.cloud.google.com/kubernetes-engine/docs/concepts/cluster-upgrades)
- [Strimzi — Operator deployment and Kafka upgrades](https://strimzi.io/docs/operators/latest/deploying.html)
- [Google Cloud — Managed Kafka upgrades, patches and limitations](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/overview)
- [Google Cloud — Broker allocation and zones](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/brokers) · [Cluster updates and rolling restarts](https://docs.cloud.google.com/managed-service-for-apache-kafka/docs/update-cluster)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 110, GKE placement and networking](110-gke-placement-and-networking.md)
