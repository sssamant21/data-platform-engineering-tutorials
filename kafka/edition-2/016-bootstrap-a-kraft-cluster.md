# Chapter 016 — Bootstrap a KRaft cluster

[Previous · 015](015-install-the-strimzi-cluster-operator.md) · [Master contents](MASTER-TOC.md#part-03) · Part 03 · Installation and first deployment

**60 minutes** · Guided practice · Bash on Linux or WSL 2 · [Lab manifest](kraft-lab.yaml) · [Lab helper](kraft.sh)

The operator is running, but no Kafka broker exists yet. How do you tell Strimzi what to build? How will you know it has finished processing the latest configuration?

By the end of the lab you should be able to trace a Kafka resource to a running Pod, its persistent storage and the network address clients will use. This exercise creates resources only in the disposable Chapter 013 cluster.

## 1. Read the design · 10 minutes

**KRaft** is Kafka’s built-in system for managing cluster metadata. A controller manages metadata such as partition leadership. A broker serves records. For this lab, a single Kafka process performs both roles on one Kubernetes node.

```mermaid
flowchart TD
    A["Kafka · sre-kafka"] --> C["Strimzi Cluster Operator"]
    B["KafkaNodePool · dual"] --> C
    C --> D["Kafka Pod · broker and controller"]
    C --> E["Bootstrap Service"]
    C --> F["Topic Operator"]
    D --> G["PersistentVolumeClaim · 5 Gi"]
    E -->|"Internal port 9092"| D
```

The [two YAML documents](kraft-lab.yaml) have different jobs.

| Resource | What it describes | How to recognize it |
|---|---|---|
| KafkaNodePool | Number of Kafka processes, their roles, compute and storage | Pool `dual` carries the label `strimzi.io/cluster: sre-kafka`. |
| Kafka | Kafka version, metadata level, listeners, broker settings and topic management | Its name `sre-kafka` matches the pool’s cluster label. |

Both resources belong to `kafka-lab`. A pool’s `replicas: 1` requests one Kafka node. A topic replication factor of one means each partition has one copy. If the laptop stops, both the broker and controller disappear from service. This lab cannot demonstrate high availability.

## 2. Review storage, networking and capacity · 10 minutes

Open the manifest alongside the [Strimzi single-node example](https://github.com/strimzi/strimzi-kafka-operator/blob/833dbbd4fc745678f11ad96ed66571704cd73cd0/examples/kafka/kafka-single-node.yaml). The course makes several deliberate changes.

- **Versions.** Kafka 4.1.2 and metadata level 4.1-IV1 match [Chapter 014](014-select-compatible-releases.md). The operator supplies the pinned Kafka image through its release mapping. Check the running Pod’s image ID as well. A platform-specific manifest digest can differ from its parent index, so verify the platform mapping before declaring a mismatch.
- **Storage.** The `jbod` list lets a pool describe separate volumes. Here one 5 Gi claim uses the `standard` class. Volume 0 holds both Kafka records and KRaft metadata. `deleteClaim: false` asks Strimzi to retain the claim when deleting the Kafka cluster. Destroying the kind environment can still destroy the underlying storage.
- **Networking.** The internal listener uses plaintext port 9092 without authentication. Other reachable workloads may access it. Use only synthetic data on the isolated lab. Do not expose this listener externally.
- **Replication.** The broker defaults and internal offset and transaction topic settings use one copy so they can work on one node. These settings offer no replica failover.
- **Topics.** Automatic broker topic creation is disabled. The Topic Operator will reconcile the explicit KafkaTopic in Chapter 017.

| Additional container requests | CPU | Memory |
|---|---:|---:|
| Combined broker and controller | 500m | 2048 Mi |
| Topic Operator | 100m | 512 Mi |
| Total | 600m | 2560 Mi |

Compare those requests with the remaining node headroom after the Cluster Operator is running. Allow additional space for other containers, startup and system activity. Check Docker disk availability separately. A bound claim does not prove the disk has five GiB free.

## 3. Preview and create · 15 minutes

From the Edition 2 directory, keep `workspace.sh`, `operator.sh`, `kraft.sh` and `kraft-lab.yaml` together. Use the original Chapter 013 Docker engine. First check the operator and inspect the exact manifest.

```bash
bash operator.sh verify
cat kraft-lab.yaml
bash -n kraft.sh
bash kraft.sh plan
```

The helper uses the private kubeconfig, context `kind-kafka-ed2` and namespace `kafka-lab`. It compares the manifest with the course checksum after normalizing Windows line endings. It refuses to create objects if the namespace already contains a Kafka resource, node pool or persistent volume claim. That rule protects the fresh lab from accidental reuse of old state.

Expect the server dry run to list the pool and Kafka object, then print `Plan only. No resources created.` The API server evaluates the request. The operator cannot reconcile a dry run.

**Create the resources** only when the target and capacity checks pass.

```bash
bash kraft.sh create kafka-ed2
```

The helper submits the node pool followed by the Kafka resource. Creation can partially succeed. The operator then creates the supporting resources asynchronously. The helper waits up to ten minutes for Kafka readiness and checks the resulting objects. A timeout leaves them in place for inspection.

Expected final lines on success, with the actual bootstrap hostname taken from the status

```text
sre-kafka-kafka-bootstrap.kafka-lab.svc:9092
KRaft lab resource checks passed. Client delivery remains untested.
```

A cluster DNS suffix may vary. Use the address reported by the cluster. An internal Service address is intended for a client inside Kubernetes.

## 4. Verify reconciliation · 15 minutes

A **generation** is a revision number for the desired configuration. The operator reports the revision it processed in `status.observedGeneration`. If the resource generation is 3 and the operator reports 2, a previous Ready condition cannot establish that revision 3 succeeded.

Run the read-only check again. Then inspect the evidence yourself.

```bash
bash kraft.sh verify
lab=(kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 -n kafka-lab)
"${lab[@]}" get kafkas.kafka.strimzi.io sre-kafka -o json |
  jq '{generation:.metadata.generation, status:.status}'
"${lab[@]}" get kafkanodepools.kafka.strimzi.io dual -o json |
  jq '{generation:.metadata.generation, status:.status}'
"${lab[@]}" get pods,services,pvc -o wide
"${lab[@]}" get endpointslices.discovery.k8s.io \
  -l kubernetes.io/service-name=sre-kafka-kafka-bootstrap
"${lab[@]}" get events --sort-by=.metadata.creationTimestamp
"${lab[@]}" logs deployment/strimzi-cluster-operator --tail=100
```

| Evidence | Required observation |
|---|---|
| Kafka status | Current generation observed, Ready=True, expected Kafka and metadata versions, cluster ID and plain listener address |
| Pool status | Same cluster ID, current generation, one node ID and both roles |
| Kafka Pod | One Ready Pod selected by cluster and pool labels, with no deletion pending |
| PersistentVolumeClaim | The claim referenced by that Pod is Bound and uses the standard class |
| Bootstrap Service | TCP port 9092 and a ready, non-terminating endpoint on that port targeting the verified Kafka Pod UID |
| Topic management | Inspect the Entity Operator Pod for readiness and check logs for recurring errors before Chapter 017 |

The script checks the first five rows. Inspect the final row manually. Record sanitized results and the observation time. Compare the endpoint target with the current Pod. Services that publish unready addresses can report ready endpoints early, so the helper checks Pod readiness separately. These checks describe the sampled resources. The next chapter tests whether clients can actually exchange records.

## 5. Investigate a failed check · 5 minutes

| Symptom | Next step |
|---|---|
| Manifest checksum mismatch | Restore the manifest and helper from the same course commit. Review changes before adopting another configuration. |
| Already-existing resource | Inspect both objects and the claims. Use `verify` for an existing installation. Avoid a second create over a partial deployment. |
| Claim Pending | Inspect claim and Pod events together. A class using delayed binding can wait for Pod scheduling. Check the provisioner and node capacity. |
| Generation behind or Ready=False | Read the latest condition reason and operator logs. Check the pool label, namespace and supported versions. |
| Pod repeatedly restarts | Check image pull events, previous container logs and memory limits. Preserve the storage and metadata for diagnosis. |
| No ready endpoint | Compare Service selectors, Pod labels and readiness. Retry verification after reconciliation settles. |

If the wait fails, the manual inspection commands are still available. Avoid deleting a claim or reformatting a metadata directory to clear an error. Keep the lab for Chapter 017. For a full reset of an entirely disposable environment, follow [Chapter 013 cleanup](013-build-a-disposable-kubernetes-workspace.md) after confirming that all local data can be lost.

## 6. Knowledge check · 5 minutes

1. Which field links the pool to its Kafka cluster?
2. Why does a single Pod count as both a controller and a broker here?
3. The status shows Ready=True, generation 4 and observed generation 3. Should you begin the client exercise?

<details>
<summary>Answer key</summary>

1. The pool’s `strimzi.io/cluster` label matches the Kafka resource name in the same namespace.
2. The pool requests both roles on one node. It provides no spare node if that process fails.
3. Wait for revision 4 to be observed and confirm its Ready condition. Inspect the operator if the status stops advancing.

</details>

## Primary references

- [Strimzi 1.0.1 deployment guide](https://strimzi.io/docs/operators/1.0.1/deploying)
- [Kafka schema](https://github.com/strimzi/strimzi-kafka-operator/blob/833dbbd4fc745678f11ad96ed66571704cd73cd0/packaging/install/cluster-operator/040-Crd-kafka.yaml) and [KafkaNodePool schema](https://github.com/strimzi/strimzi-kafka-operator/blob/833dbbd4fc745678f11ad96ed66571704cd73cd0/packaging/install/cluster-operator/045-Crd-kafkanodepool.yaml)
- [Apache Kafka 4.1 KRaft roles](https://kafka.apache.org/41/operations/kraft/)
- [Kubernetes persistent volumes](https://kubernetes.io/docs/concepts/storage/persistent-volumes/) and [EndpointSlice conditions](https://kubernetes.io/docs/concepts/services-networking/endpoint-slices/)

The Linux amd64 lab verified a Ready Kafka resource and node pool, bound storage and a ready bootstrap endpoint. Chapter 017 verified keyed delivery separately. One dual-role Pod cannot demonstrate broker redundancy.

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 017, Create a topic and exchange keyed events](017-create-a-topic-and-exchange-keyed-events.md)
