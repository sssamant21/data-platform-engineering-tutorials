# Chapter 037 — Reconciliation and resource ownership

[Previous · 036](036-diagnose-a-stalled-metadata-change.md) · [Master contents](MASTER-TOC.md#part-07) · Part 07 · Kubernetes and Strimzi administration

**60 minutes** · Configuration investigation · Paper or [read-only Bash inspection](trace-reconciliation.sh) · Strimzi 1.0.1 and Kafka 4.1.2

A deployment changes the Kafka container’s CPU request from 500m to 750m. The deployment job finishes successfully. The Kafka resource says Ready, but the running Pod still requests 500m. A teammate proposes editing the Pod directly.

**Where did the change stop?** Follow it through the Kubernetes API, the Strimzi Cluster Operator and the generated resources. Decide who owns the correction and how to verify it.

## 1. Identify the source of the change · 10 minutes

A Kubernetes **custom resource** lets you describe an application using an API understood by a controller. A **controller** watches resources and acts to bring the system toward the requested state. Strimzi calls this repeated process **reconciliation**.

The Strimzi Cluster Operator runs in Kubernetes. The KRaft active controller from [Part 06](MASTER-TOC.md#part-06) coordinates Kafka metadata. They have separate jobs. A delayed Kubernetes configuration update by itself gives no reason to restart a KRaft controller.

Open the [Chapter 016 manifest](kraft-lab.yaml). It contains two resources in namespace `kafka-lab`.

| Resource | Name | What to inspect |
|---|---|---|
| `Kafka` | `sre-kafka` | Kafka version, listeners, broker configuration and Entity Operator settings |
| `KafkaNodePool` | `dual` | Replica count, broker and controller roles, storage and compute resources |

The pool label `strimzi.io/cluster: sre-kafka` associates the pool with this Kafka cluster. The CPU request for the Kafka container comes from **KafkaNodePool → spec.resources.requests.cpu**. The Topic Operator has its own CPU request under the Kafka resource. Changing the wrong one could leave the Kafka container untouched.

In Kubernetes, 500m is half a CPU and 750m is three quarters of a CPU. A request contributes to scheduling decisions. You cannot infer current CPU usage from that value.

Use the following hypothetical change for paper study. The checked-in course manifest stays at 500m. The fragment shows only the changed field and is unsuitable for applying as a complete resource.

```yaml
spec:
  resources:
    requests:
      cpu: 750m
```

## 2. Trace the reconciliation path · 10 minutes

```mermaid
flowchart TD
    S["Reviewed deployment source"] --> K["Kafka resource"]
    S --> N["KafkaNodePool resource"]
    K --> O["Strimzi Cluster Operator"]
    N --> O
    O --> P["Generated StrimziPodSet"]
    P --> B["Kafka Pod"]
    O --> T["Resource status"]
```

The arrows show how configuration reaches a Pod. Match each owner reference to the current object UID. A deleted and recreated pool can have the same name and generation number as its predecessor. They do not assert that every arrow is a Kubernetes owner reference.

| Question | Evidence | What it establishes |
|---|---|---|
| What should be deployed? | Approved manifest or the configuration rendered by the deployment system | Intended value for this environment |
| What did Kubernetes accept? | Live pool `spec.resources.requests.cpu` | Stored request |
| Has the operator processed this version? | The same object’s `metadata.generation` and `status.observedGeneration` | Whether its reported observation is current |
| What did the operator generate? | Matching Pod definition under `StrimziPodSet.spec.pods` | Desired resources for that Pod |
| What does the current Pod request? | Kafka container under `Pod.spec.containers` | Current Pod specification |
| Is the application usable? | Pod readiness, Kafka status and workload evidence | Whether the change achieved its operational purpose |

**Three meanings of ownership**

- The deployment owner maintains the approved configuration. In a GitOps environment, verify the branch, revision and rendered overlay that actually feed the cluster.
- The Cluster Operator manages generated resources. Strimzi reserves `StrimziPodSet` for internal use. Do not create, patch or delete it manually.
- A Kubernetes `metadata.ownerReferences` entry identifies an owner by kind, name and UID. Kubernetes uses this relationship for dependent lifecycle management. A label helps find objects but cannot prove an ownership relationship.

An object recreated under the same name receives a new UID. Compare the named owner’s current UID with the dependent’s recorded owner UID before assuming they belong together. A missing owner reference alone cannot establish who maintains the source manifest.

## 3. Diagnose the apparent contradiction · 15 minutes

The following synthetic observations describe one proposed change to pool `dual`. Each pair in the generation column means **current generation / observed generation**. The pool’s UID stays constant. At 10:01 the Kafka resource reports 12 / 12 with Ready=True.

| UTC | Pool generation | Pool request | Generated request | Current Pod request | Evidence |
|---|---|---|---|---|---|
| 10:00 | 4 / 4 | 500m | 500m | 500m | Initial state |
| 10:01 | 5 / 4 | 750m | 500m | 500m | Deployment job completed |
| 10:02 | 5 / 4 | 750m | 500m | 500m | Operator reports reconciliation paused on the Kafka resource |
| 10:05 | 5 / 5 | 750m | 750m | 750m | Approved pause ended, new Pod UID observed, Pod Ready |

**At 10:01**, Kubernetes has accepted the pool change. The pool’s status still refers to generation 4. A Ready condition on the Kafka object describes a different resource. Comparing its generation 12 with the pool’s generation 5 would be meaningless.

**At 10:02**, the change owner confirms an intentional maintenance pause. Check the `strimzi.io/pause-reconciliation` annotation and the `ReconciliationPaused` condition. Compare the current conditions with the earlier Ready report. Preserve the pause until its owner confirms the plan for resuming. A stale generation alone would not have proved a pause.

**At 10:05**, status and both specifications agree. The new UID proves that this Pod was replaced in the scenario. Different configuration changes can have different rollout behavior. Verify application health separately. The course’s single combined node has no spare broker or controller during replacement.

### What if the observations differ?

| Observation | First investigation |
|---|---|
| Reviewed source says 750m, live pool says 500m | Check deployment target, rendered values, revision, admission results and any subsequent writer. |
| Pool says 750m, observed generation is behind, no pause found | Check operator availability, watched namespaces, permissions and reconciliation logs. |
| Generations match, but a current condition reports failure | Read its reason and message privately. Processing a generation does not guarantee success. |
| Generated Pod definition says 750m, live Pod still says 500m | Verify pool and container names, current Pod UID, rollout progress, scheduling events and reported blockers. |
| Both specifications say 750m, Pod remains Pending | Inspect scheduling events and available capacity. A matching request does not establish readiness. |

## 4. Inspect the original course lab · 10 minutes

This section is optional. Use the disposable [Chapter 016 cluster](016-bootstrap-a-kraft-cluster.md) only if it still exists. If you cleaned up the environment, use the supplied observations. Do not create a cluster just to reproduce a status table.

Run in Bash on Linux or WSL 2 from the Edition 2 directory with the course helpers, Docker, kind, kubectl and jq available.

```bash
bash trace-reconciliation.sh
```

The [inspection script](trace-reconciliation.sh) runs the course workspace check, selects the dedicated kubeconfig and context `kind-kafka-ed2`, and reads only namespace `kafka-lab` for the Strimzi resources. The workspace preflight also reads cluster inventory and checks permissions. It issues no apply, edit, restart or delete command. Keep the output private because it includes infrastructure identities.

1. Match the Kafka and pool names, cluster IDs when present, and the pool’s cluster label. Expect a null `cpuRequest` in the Kafka summary because that object does not have the pool’s resource path.
2. Compare generation and observed generation separately for each object. A null observed generation means the script found no value. Record the missing evidence.
3. Find the PodSet entry for the matching Pod name. Compare the Kafka container’s CPU request with the same named container in the current Pod. Inspect all owner references and match UIDs where present.
4. On the unchanged course deployment, expect **500m** for the Kafka container. The paper example’s 750m change was never applied by this script.

A successful exit means the queries returned usable output. It does not certify convergence. The script requires the expected resource identities, Kafka container requests and matching PodSet and Pod names. For this lab, the Pod must have one StrimziPodSet owner reference whose name and UID both match the selected PodSet. A replacement with the same name has a different UID. Matching the kind on one reference and the UID on another would give a false match. Check the other reported ownership links separately. Missing or conflicting observations during a rollout require a new capture. The reads occur at different times. Repeat the inspection if UIDs, generations or conditions change during collection.

## 5. Choose the correction owner · 10 minutes

Return to the proposed direct Pod edit. It would leave the reviewed pool specification and the operator’s desired configuration unresolved. A replacement Pod can be generated from the unchanged source. Correct the earliest verified mismatch instead.

| Finding | Owner to involve | Evidence for closure |
|---|---|---|
| Incorrect environment overlay | Deployment owner | Reviewed revision and accepted pool specification agree. |
| Intentional pause | Maintenance owner | Approved resume completed and the operator observed the new generation. |
| Operator cannot watch the namespace | Platform team | Watched namespace and access verified, reconciliation succeeds. |
| New Pod cannot schedule | Kubernetes infrastructure team | Scheduling problem resolved, expected Pod Ready and Kafka service verified. |

For the lab, use the [Chapter 015 operator checks](015-install-the-strimzi-cluster-operator.md) and the Chapter 016 verification procedure if the deployment remains unchanged. For a production change, follow the system that owns the resource. Avoid an ad hoc patch that a GitOps controller will subsequently overwrite.

**Example handoff**

> At 10:02 UTC, pool dual stored 750m at generation 5 while the operator had observed generation 4. The generated and running Kafka container specifications still requested 500m. The maintenance owner confirmed a reconciliation pause. After the approved resume, we will verify the pool generation, Kafka container request, readiness and application traffic.

## 6. Check your understanding · 5 minutes

1. The Kafka resource is Ready. Does this prove that the latest node pool change reached the Pod?
2. A Pod has the expected cluster label. Does that establish its Kubernetes owner?
3. The operator observed generation 5 and reports a failure. Should the deployment be marked successful?
4. Why should an unchanged Chapter 016 lab still show 500m?

**Answers**

1. No. Inspect the pool’s generation, generated specification and current Pod independently.
2. No. Inspect the actual owner references and match the referenced UID.
3. No. Investigate the current condition and compare the generated and running resources.
4. The 750m value belongs to a hypothetical incident. The helper only reads the deployment.

## Primary references

- [Strimzi 1.0.1 · Generation of per-pool PodSets](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/cluster-operator/src/main/java/io/strimzi/operator/cluster/model/KafkaCluster.java)
- [Strimzi 1.0.1 · Resource status, Pod management and reconciliation pauses](https://strimzi.io/docs/operators/1.0.1/deploying)
- [Strimzi 1.0.1 · KafkaNodePool and StrimziPodSet schemas](https://strimzi.io/docs/operators/1.0.1/configuring)
- [Kubernetes · Owners and dependents](https://kubernetes.io/docs/concepts/overview/working-with-objects/owners-dependents/)
- [Kubernetes · Container CPU requests and scheduling](https://kubernetes.io/docs/concepts/configuration/manage-resources-containers/)

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 038, Node pools, scheduling and rack awareness](038-node-pools-scheduling-and-rack-awareness.md)
