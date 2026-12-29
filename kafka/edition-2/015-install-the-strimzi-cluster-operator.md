# Chapter 015 — Install the Strimzi Cluster Operator

[Previous · 014](014-select-compatible-releases.md) · [Master contents](MASTER-TOC.md#part-03) · Part 03 · Installation and first deployment

**60 minutes** · Guided practice · Bash on Linux or WSL 2 · [Companion installer](operator.sh)

You have a disposable Kubernetes cluster and a release selection. How can you tell whether Kubernetes understands a Kafka resource and whether a running operator is watching the namespace where you plan to create it?

By the end of this lab you will have a plan for the installation, a way to verify the operator and a record of what still needs testing. This chapter installs Strimzi 1.0.1. Chapter 016 creates the first Kafka cluster.

## 1. Understand what you are installing · 10 minutes

An **operator** is a program that runs inside Kubernetes and manages an application. You describe the desired state in a Kubernetes resource. The operator compares that description with the current state and makes changes to bring them together. This process is called **reconciliation**.

| Resource | What it does in this lab |
|---|---|
| CustomResourceDefinition (CRD) | Registers a resource type such as Kafka with the Kubernetes API. |
| ServiceAccount | Gives the operator a Kubernetes identity. |
| RoleBinding and ClusterRoleBinding | Connect that identity to permissions in a namespace or across the cluster. |
| ConfigMap | Supplies operator configuration, including logging settings. |
| Deployment | Keeps the operator Pod running. |

The Cluster Operator watches `kafka-lab`. The CRDs and some permissions apply across the entire Kubernetes cluster. For this reason, use only the dedicated Chapter 013 kind cluster. A separate namespace on a shared cluster is insufficient isolation for this exercise.

```mermaid
flowchart TD
    A["Chapter 015 · Install CRDs"] --> B["Kubernetes recognizes Kafka resources"]
    C["Chapter 015 · Start operator"] --> D["Watch kafka-lab"]
    B --> E["Chapter 016 · Submit Kafka and KafkaNodePool"]
    E --> F["Operator compares desired and actual state"]
    D --> F
    F --> G["Manage Pods and Services"]
    F --> H["Update Kafka status"]
```

A running operator and an empty list of Kafka clusters are compatible results. No broker should be created just by installing the operator.

## 2. Prepare the installation · 10 minutes

Work in the Edition 2 directory containing [workspace.sh](workspace.sh), [release-check.sh](release-check.sh) and [operator.sh](operator.sh). Use Bash with Git, GNU sed, grep, tar, jq, Docker Buildx, kind and kubectl. Allow outbound access to GitHub and Quay. Review the scripts before running them.

```bash
pwd
ls -l workspace.sh release-check.sh operator.sh
bash -n operator.sh
bash workspace.sh check
bash release-check.sh
```

Stop if either helper fails. Confirm the cluster is disposable, the node is Ready and the namespace is Active. The tagged Deployment requests **200m CPU and 384 MiB of memory** for the operator container. Reserve additional room for Kubernetes and future Kafka workloads. Use the [Chapter 013 calculation](013-build-a-disposable-kubernetes-workspace.md) to review headroom.

### Inspect the release before trusting it

The installer uses the [Strimzi 1.0.1 installation directory](https://github.com/strimzi/strimzi-kafka-operator/tree/833dbbd4fc745678f11ad96ed66571704cd73cd0/packaging/install/cluster-operator) at commit `833dbbd4fc745678f11ad96ed66571704cd73cd0`. It clones the release into a private temporary directory, verifies the commit and extracts only the operator manifests. The local copy is removed when the helper exits.

Open the tagged files and identify these three details.

1. The [namespaced binding](https://github.com/strimzi/strimzi-kafka-operator/blob/833dbbd4fc745678f11ad96ed66571704cd73cd0/packaging/install/cluster-operator/020-RoleBinding-strimzi-cluster-operator.yaml) and [cluster-wide binding](https://github.com/strimzi/strimzi-kafka-operator/blob/833dbbd4fc745678f11ad96ed66571704cd73cd0/packaging/install/cluster-operator/021-ClusterRoleBinding-strimzi-cluster-operator.yaml) reference the service account in `myproject`. The helper changes the subject namespace to `kafka-lab`. Passing `-n kafka-lab` alone does not rewrite a subject inside a binding.
2. The [operator Deployment](https://github.com/strimzi/strimzi-kafka-operator/blob/833dbbd4fc745678f11ad96ed66571704cd73cd0/packaging/install/cluster-operator/060-Deployment-strimzi-cluster-operator.yaml) reads `STRIMZI_NAMESPACE` from the Pod’s own `metadata.namespace`. Deploying it in `kafka-lab` selects that namespace. The installer leaves this setting intact.
3. The helper adds the Chapter 014 digests to matching operator image references and the Kafka 4.1.2 image mappings. Other Kafka versions and optional components retain their upstream references. Review them separately before enabling additional features.

## 3. Preview and install · 15 minutes

First request a server-side dry run. Kubernetes checks the submitted resources without persisting them. The command also prints binding details and resource names.

```bash
bash operator.sh plan
```

Expect the service account namespace to be `kafka-lab` in the bindings. Look for the Kafka, KafkaNodePool and KafkaTopic CRDs, the operator ServiceAccount, the RBAC objects, ConfigMap and Deployment. The release includes additional CRDs. The final line should read `Plan only. No objects persisted.`

If the target, permissions or object list are unexpected, stop. The helper refuses an existing Strimzi CRD or a Deployment named `strimzi-cluster-operator`. It is designed for a fresh lab. It cannot upgrade an existing installation.

**Installation changes the cluster.** After reviewing the plan, run the following command only on the original disposable lab.

```bash
bash operator.sh install kafka-ed2
```

The second argument confirms the expected cluster name. The helper checks the pinned source and images again, repeats the server dry run, rechecks the workspace and uses `kubectl create`. A conflicting resource can cause creation to stop after earlier resources were created. The operation is not atomic. If it fails, follow Section 5 before retrying.

The helper waits for the three course CRDs to become Established and the Deployment rollout to finish. It checks that the Deployment has observed the current generation and reports one requested, updated, ready and available replica. A scaled-to-zero Deployment fails this check even if rollout status returns success. It also checks the v1 API, service account, configured watch namespace and image references. A successful run ends with the following message.

```text
Operator checks passed. Inspect logs and events before proceeding.
```

## 4. Gather evidence independently · 15 minutes

Use the verification command again after installation. It performs no installation or upgrade.

```bash
bash operator.sh verify
```

In the same Bash session, define an array that explicitly targets the private course kubeconfig. Use it for every inspection command.

```bash
lab=(kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2)
"${lab[@]}" -n kafka-lab get deployment strimzi-cluster-operator
"${lab[@]}" -n kafka-lab get pods -l name=strimzi-cluster-operator -o wide
"${lab[@]}" api-resources --api-group=kafka.strimzi.io
"${lab[@]}" -n kafka-lab get kafkas.kafka.strimzi.io
"${lab[@]}" -n kafka-lab logs deployment/strimzi-cluster-operator --tail=100
"${lab[@]}" -n kafka-lab get events --sort-by=.metadata.creationTimestamp
```

| Evidence | Expected observation | What remains unproven |
|---|---|---|
| Deployment and Pod | One desired and one ready operator replica, with stable restart count | Whether a future Kafka cluster will reconcile |
| API discovery | Kafka, KafkaNodePool and KafkaTopic served at `kafka.strimzi.io/v1` | Broker startup and storage |
| Namespace | Operator Pod in `kafka-lab`, with the watch setting inherited from its namespace | Permissions required by every optional feature |
| Logs and events | No recurring access, startup or image errors | An empty event list alone proves little |
| Kafka resource list | Empty on a fresh install | Readiness of a Kafka resource that has yet to be created |

Record the time, namespace, operator image, rollout status, served versions and any warnings. A successful rollout checks the Deployment. Verify the watched namespace and service account separately. A running operator can still lack permission to reconcile a particular resource. Redact sensitive values before sharing logs. In Chapter 016, compare the Kafka resource’s desired generation with its observed generation, inspect conditions and correlate them with operator logs and Kubernetes events. That is where the first broker reconciliation can be evaluated.

## 5. Troubleshoot and recover · 5 minutes

| Symptom | Investigation and next action |
|---|---|
| `Forbidden` during planning | Identify the denied verb and resource. Check that this is the intended kind cluster. Avoid granting broad permissions to bypass the error. |
| A CRD or operator already exists | Inspect the existing installation. For a previous successful course installation, use `verify`. |
| `ImagePullBackOff` | Inspect Pod events for the registry, digest, network or platform error. Preserve the verified image pin. |
| Pod stays Pending | Inspect scheduling events and compare requested resources with allocatable capacity. |
| Operator logs show access failures | Compare the service account, binding subject namespace and watched namespace. |
| Installation stopped partway through | Save the failure output and inventory existing resources. Avoid deleting individual CRDs, which can remove all resources of those types. |

**Continuing to Chapter 016?** Keep the operator running. If an incomplete installation requires a clean start, confirm that all data in this dedicated cluster is disposable. Use the [Chapter 013 teardown procedure](013-build-a-disposable-kubernetes-workspace.md) to remove the whole lab, then recreate it and repeat Chapters 014–015. This recovery route is specific to the disposable course cluster.

## 6. Knowledge check · 5 minutes

1. Why can a role binding live in the right namespace but give permissions to the wrong account?
2. Does an Established CRD imply that a controller is running?
3. What evidence would you collect before saying that Kafka itself is healthy?

<details>
<summary>Answer key</summary>

1. The subject includes an independent namespace field. A reference to `myproject` identifies a different service account from one with the same name in `kafka-lab`.
2. No. The API can recognize a type while the operator is unavailable.
3. Inspect the Kafka resource’s current generation and readiness conditions, broker and controller health, and a successful producer-to-consumer exercise. Those checks follow in Chapters 016 and 017.

</details>

## Primary references

- [Strimzi 1.0.1 deployment and namespace configuration](https://strimzi.io/docs/operators/1.0.1/deploying)
- [Tagged installation resources](https://github.com/strimzi/strimzi-kafka-operator/tree/833dbbd4fc745678f11ad96ed66571704cd73cd0/packaging/install/cluster-operator)
- [Kubernetes create and server-side dry run](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_create/)
- [Kubernetes rollout status](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_rollout/kubectl_rollout_status/)
- [Kubernetes image tags and digests](https://kubernetes.io/docs/concepts/containers/images/)

The Linux amd64 lab verified the tagged release, server-side preview, CRD establishment and operator rollout. Independent security review remains open.

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 016, Bootstrap a KRaft cluster](016-bootstrap-a-kraft-cluster.md)
