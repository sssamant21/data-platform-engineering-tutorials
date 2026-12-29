# Chapter 014 — Select compatible releases

[Previous · 013](013-build-a-disposable-kubernetes-workspace.md) · [Master contents](MASTER-TOC.md#part-03) · Part 03 · Installation and first deployment

**60 minutes** · Guided practice · Bash on Linux or WSL 2 · [Release checker](release-check.sh)

You open the single-node example shipped with Strimzi 1.0.1. It selects Kafka 4.2.0. Your course uses Kafka 4.1.2. Can you safely copy the example and change just one line?

By the end of this lesson you will be able to read a compatibility matrix, spot a mismatched metadata version and verify two image references before installing an operator. This chapter makes no changes to Kubernetes.

## 1. Understand the moving parts · 10 minutes

A **release** is a particular version of a software component. A **compatibility matrix** lists combinations the maintainers support. Read across one row before combining releases.

| Component | What it controls | Question to answer |
|---|---|---|
| Kubernetes | Runs Pods and exposes the API | Which server version is actually running? |
| Strimzi Cluster Operator | Turns Kafka resource definitions into running workloads | Does this operator support our Kubernetes and Kafka versions together? |
| Custom resource definition (CRD) | Teaches Kubernetes the fields and versions of a resource such as Kafka | Can Kubernetes accept the API version used in our YAML? |
| Apache Kafka | Runs the brokers and KRaft controllers | Which software and metadata versions belong together? |
| Java runtime | Runs the Kafka processes and Java tools | Which Java major version does this image supply? |
| Client | Produces, consumes or administers records | Which client library or CLI will we test? |

The version in `apiVersion: kafka.strimzi.io/v1` belongs to the Kubernetes resource schema. The version in `spec.kafka.version` selects the broker software. A KRaft metadata version determines which cluster metadata features Kafka can use. These numbers change on different schedules.

## 2. Choose the lab combination · 10 minutes

The [Chapter 009 routing exercise](009-keys-and-partition-selection.md) uses the Java 4.1.0 implementation for its precomputed examples. Use the 4.1.2 client below for the cluster lab. Check actual key bytes and partition assignments when changing clients.

Find **Strimzi 1.0.1** in the [official support table](https://strimzi.io/downloads/). Its row covers Kubernetes 1.30 through 1.36 and lists Kafka 4.1.2. The Chapter 013 server, v1.36.1, belongs to the 1.36 minor release.

| Item | Selected for this course | Evidence |
|---|---|---|
| kind and kubectl | v0.32.0 and v1.36.1 respectively | [Chapter 013 helper](workspace.sh) |
| Kubernetes | v1.36.1 | Check the server response in Section 4 |
| Strimzi | 1.0.1 | [Tagged operator deployment](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/packaging/install/cluster-operator/060-Deployment-strimzi-cluster-operator.yaml) |
| Kafka broker and CLI | 4.1.2 | [Strimzi release inventory](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/kafka-versions.yaml) |
| Java client library | `org.apache.kafka:kafka-clients:4.1.2` | Course choice to keep the first client and broker exercise aligned |
| Java | JDK 21 for client development, OpenJDK 21 expected in the Kafka image | [Kafka Java support](https://kafka.apache.org/41/operations/java-version/) and [Strimzi base build](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/docker-images/base/Dockerfile) |
| Kafka resource API | `kafka.strimzi.io/v1` | Tagged [Kafka](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/packaging/install/cluster-operator/040-Crd-kafka.yaml), [KafkaNodePool](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/packaging/install/cluster-operator/045-Crd-kafkanodepool.yaml) and [KafkaTopic](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/packaging/install/cluster-operator/043-Crd-kafkatopic.yaml) CRDs |
| KRaft metadata for this new cluster | `4.1-IV1` | [Kafka 4.1.2 metadata version source](https://github.com/apache/kafka/blob/4.1.2/server-common/src/main/java/org/apache/kafka/server/common/MetadataVersion.java) |

The CRD files mark v1 as served and stored. Chapter 015 will check what the actual Kubernetes API serves after installation. The base image recipe selects Java 21 by default. Record the full runtime build from the pulled image before claiming runtime verification. A workstation JDK is optional when the client CLI runs entirely in the container.

### Find the hidden mismatch

The [tagged single-node example](https://github.com/strimzi/strimzi-kafka-operator/blob/1.0.1/examples/kafka/kafka-single-node.yaml) pairs `4.2.0` with `4.2-IV1`. A learner who edits only the first value leaves the newer metadata level behind. For our **new** 4.1.2 cluster, the relevant fragment is below.

```yaml
spec:
  kafka:
    version: "4.1.2"
    metadataVersion: "4.1-IV1"
```

This fragment belongs inside a complete Kafka resource. Do not apply it by itself or use it as a downgrade procedure for an existing cluster. The CRD also permits omitting the metadata version for a new cluster to use the corresponding default. We show the pair explicitly to make it reviewable.

## 3. Identify the exact container images · 10 minutes

A **tag** is a name a registry can point at an image. A **digest** identifies specific content. A multi-platform index points to separate images for different processor architectures. An index digest and its individual platform digests can therefore differ.

The following references identify the two release indexes for the lab. The Kafka image also supplies the command-line tools. The kind node image is pinned separately in Chapter 013.

| Component | Registry tag | Multi-platform index |
|---|---|---|
| Operator | `quay.io/strimzi/operator:1.0.1` | [`sha256:9c32dfe22d8602f43e8d8780706fbf65f023bcde3cef272688f35d1eead2640f`](https://quay.io/repository/strimzi/operator/manifest/sha256:9c32dfe22d8602f43e8d8780706fbf65f023bcde3cef272688f35d1eead2640f) |
| Kafka | `quay.io/strimzi/kafka:1.0.1-kafka-4.1.2` | [`sha256:39bce6f044fe43c62b1355b4e855866899685f316db15cd25a27f7f37fffa99f`](https://quay.io/repository/strimzi/kafka/manifest/sha256:39bce6f044fe43c62b1355b4e855866899685f316db15cd25a27f7f37fffa99f) |

The release checker prints references of the form `repository@sha256:…`. Retain both full lines for the installation review. Inspect the actual installation manifests for additional image references before deploying. Recording a digest does not modify those manifests or establish that the image has passed a security review.

## 4. Run the read-only checks · 15 minutes

Work from the directory containing both [workspace.sh](workspace.sh) and [release-check.sh](release-check.sh). You need the Chapter 013 lab, Docker Buildx, `jq` for reading JSON and network access to Quay. If you removed the lab, return to Chapter 013 and recreate it first.

```bash
docker buildx version
jq --version
bash workspace.sh check
bash -n release-check.sh
bash release-check.sh
```

The script repeats the workspace checks, reads the Kubernetes server version and node architecture, and inspects the two registry tags. It checks for an advertised Linux amd64 or arm64 image matching the node. Only Linux amd64 has completed the recorded two-build lab. The platform listing alone cannot establish that the image starts. It expects exactly one top-level Digest line in the standard multi-platform report and checks that the registry lists a matching platform. It neither downloads the image layers nor starts containers.

**Expected result on an amd64 node** after the two digest references

```text
PASS: v1.36.1 linux/amd64 and both image indexes match
```

If you want to reproduce the registry checks manually, inspect the top-level Digest and the individual Platform lines.

```bash
docker buildx imagetools inspect quay.io/strimzi/operator:1.0.1
docker buildx imagetools inspect quay.io/strimzi/kafka:1.0.1-kafka-4.1.2
```

Use the [Buildx inspection reference](https://docs.docker.com/reference/cli/docker/buildx/imagetools/inspect/) to interpret the report. Missing or multiple digest lines, or a formatting change, can cause the script to stop. Check the original report before updating the parser.

## 5. Make a deployment decision · 10 minutes

| Observation | Decision |
|---|---|
| The server reports 1.35 instead of 1.36.1 | The matrix covers 1.35. The local environment differs from the course baseline. Identify the reason before proceeding. |
| The tag is correct but the index digest changed | Hold installation. Compare the publisher’s release evidence and current registry entry. Review any replacement before changing the pin. |
| Only a child manifest digest differs from the index | Compare references at the same level and check the node architecture. |
| Quay is unreachable | Record an unresolved registry check. Check DNS, proxy and registry availability. |
| No matching architecture appears | Stop. Verify the Kubernetes node architecture and image support. |
| All checks pass | Save the version record and continue to the operator installation review. Running workloads still require separate checks. |

**Practice.** A colleague proposes Strimzi 1.0.1, Kubernetes 1.36.1 and Kafka 4.3.0 because another row lists 4.3.0. Write down your decision and the row you used to make it.

Save the date, server version, node architecture, both immutable image references, selected API and Kafka metadata version, and the review outcome. Keep kubeconfig files and credentials private. No cleanup is needed because this exercise only reads the existing lab and registry.

## 6. Knowledge check · 5 minutes

1. Does a supported Kafka release automatically validate every example shipped with the operator?
2. What does `java -version` on the laptop establish about a Kafka Pod?
3. Can a successful registry inspection establish that the operator is running?

<details>
<summary>Answers and practice decision</summary>

1. Check the example’s Kafka software and metadata pair together. This release’s example targets 4.2.0.
2. It reports the Java executable selected by the local shell. Check the actual image or running Pod separately.
3. No. Verify the operator Deployment, watched namespace, served CRDs and reconciliation after installation.

For the practice case, hold the proposed combination. Kafka 4.3.0 is absent from the Strimzi 1.0.1 row. Keep 4.1.2 for the lab or review a different operator and the complete combination together.

</details>

**Takeaway** — Select a supported combination, pin the artifacts and verify the running environment separately.

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 015, Install the Strimzi Cluster Operator](015-install-the-strimzi-cluster-operator.md)
