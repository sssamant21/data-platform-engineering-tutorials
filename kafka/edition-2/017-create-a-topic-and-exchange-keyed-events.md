# Chapter 017 — Create a topic and exchange keyed events

[Previous · 016](016-bootstrap-a-kraft-cluster.md) · [Master contents](MASTER-TOC.md#part-03) · Part 03 · Installation and first deployment

**60 minutes** · Guided practice · Linux or WSL 2 · [Companion script](events.sh)

The broker is Ready. Can the order service write a record, and can a reader recover its key and value? In this exercise you will create a fresh topic, publish three events for two orders and collect evidence of where they landed.

Use the disposable Chapter 016 cluster only. Its internal listener is plaintext and unauthenticated. Use the supplied synthetic data.

## 1. Predict the route · 10 minutes

The Topic Operator watches for a Kubernetes object called a **KafkaTopic** and reconciles its specification with Kafka. A temporary client Pod runs the producer and consumer commands from inside the cluster.

```mermaid
flowchart TD
    T["KafkaTopic resource"] --> O["Topic Operator"]
    O --> K["Kafka topic · three partitions"]
    P["Console producer"] -->|"Key and value"| K
    K --> A["Partition 0 · empty"]
    K --> B["Partition 1 · o42"]
    K --> C["Partition 2 · o43"]
    B --> R["Console consumer"]
    C --> R
```

The three partitions share one broker. The topic has one replica per partition. This exercise demonstrates routing and ordering on one node. It cannot demonstrate recovery from broker loss.

| Input line | Key | Value | Expected partition | Expected offset |
|---|---|---|---:|---:|
| `o42:e1-created` | o42 | e1-created | 1 | 0 |
| `o43:e3-created` | o43 | e3-created | 2 | 0 |
| `o42:e2-paid` | o42 | e2-paid | 1 | 1 |

The expected locations assume a new, empty topic, one producer, the Kafka 4.1.2 Java client and its default keyed routing. [Chapter 009](009-keys-and-partition-selection.md) explains why o42 and o43 choose different partitions. A second producer or a reused topic would invalidate the offset predictions.

**Before running anything**, decide whether the consumer may print o43 before either o42 event. Keep your prediction for Section 4.

## 2. Preview both resources · 10 minutes

Keep the helper scripts from Chapters 013–016 and [events.sh](events.sh) together in the Edition 2 directory. The commands require Bash, GNU timeout, awk, sort, jq and kubectl. Confirm the Entity Operator Pod is Ready and the Topic Operator has no recurring errors. Allow room for the temporary client’s additional CPU request of 100m and memory request of 512 Mi.

```bash
bash -n events.sh
bash kraft.sh verify
lab=(kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 -n kafka-lab)
"${lab[@]}" get pods
"${lab[@]}" logs deployment/sre-kafka-entity-operator -c topic-operator --tail=40
bash events.sh plan
```

The plan sends both objects to Kubernetes for a server dry run and prints their YAML. It does not persist them. Each invocation generates a candidate name from the time and a random suffix. The run performs its own server dry run. If creation reports an existing name, stop and inspect the collision. Never reuse an existing topic for the zero-offset test.

| Field to inspect | Expected value | Purpose |
|---|---|---|
| KafkaTopic label `strimzi.io/cluster` | `sre-kafka` | Selects the cluster from Chapter 016. |
| Partitions and replicas | 3 and 1 | Provides three ordered logs on one broker. |
| `min.insync.replicas` | 1 | Allows this single-replica lab to accept writes with all acknowledgements. |
| Client image | Chapter 014 Kafka 4.1.2 digest | Uses the reviewed CLI build. |
| Client Pod | Token automount disabled, restart policy Never, deadline 900 seconds | Limits the lifetime of a client that needs no Kubernetes API credentials. |

Verify that the generated resources use `kafka-lab`. Stop on a failed dry run, unexpected image or wrong namespace.

## 3. Publish and read the records · 15 minutes

Run the full exercise once. Record the **Topic** and **Client Pod** names printed near the beginning. The helper creates a topic that remains in the lab for inspection.

```bash
bash events.sh run kafka-ed2
```

Read the [script](events.sh) alongside the output. Follow these steps.

1. **Create the KafkaTopic.** The helper waits for Ready=True and checks the observed generation, topic name and nonempty Kafka topic ID. This confirms the operator processed the current request.
2. **Start the client.** The helper runs commands in a temporary Pod. The address `sre-kafka-kafka-bootstrap:9092` resolves inside the same namespace. The broker addresses returned in metadata must also be reachable.
3. **Check the starting point.** Compare the operator’s topic ID with the ID returned by Kafka. The helper stops before producing if the IDs differ, if the Kafka 4.1.2 description format is unexpected or if the topic differs from the lab plan. It requires three distinct partitions, replication factor one, minimum ISR one and the same single broker as leader, assigned replica and ISR member for each partition. This snapshot cannot prevent a later change. The helper requires all three latest offsets to be zero before sending anything.
4. **Publish the lines.** The producer reads standard input through `kubectl exec -i`. The option `parse.key=true` splits each line at the first colon because `key.separator=:` is set. The colon is a separator and is excluded from the key. Without parsing, the whole line would become the value.
5. **Read from the beginning.** The console consumer uses a dedicated group named after the generated topic with automatic commits disabled, stops after three records and prints partition, offset, key and value. The helper checks the results and the final end offsets.

`--from-beginning` selects the earliest reset policy. It cannot rewind an existing valid commit. This lab assumes a new topic and an unused group ID. The producer uses synchronous sends and `acks=all`. With only one in-sync replica, a successful acknowledgement comes from the leader alone. No additional copy exists on another broker.

If the command stops, preserve the output before retrying. Once client creation succeeds, the exit handler requests deletion and waits up to 90 seconds for the temporary Pod to disappear. A cleanup failure makes the run fail even when delivery passed. It leaves the KafkaTopic in place, including on a later check failure.

## 4. Interpret the evidence · 15 minutes

One valid output sequence is shown below. Kubernetes status lines, topic descriptions and client diagnostics are omitted.

```text
Partition:2|Offset:0|o43|e3-created
Partition:1|Offset:0|o42|e1-created
Partition:1|Offset:1|o42|e2-paid
```

The o43 record may appear first, between the two o42 records or last. Kafka preserves log order within partition 1. The checker rejects Paid before Created for o42 in this particular trace. It accepts all three placements of o43.

| Partition | Records observed | Final exclusive end |
|---|---|---:|
| 0 | None | 0 |
| 1 | Offsets 0 and 1 | 2 |
| 2 | Offset 0 | 1 |

**Why check the end offsets too?** A consumer limited to three records could stop before reading an unexpected fourth record. Checking the end positions catches extra appends that are already visible at the final check. This is a bounded test of one run. It cannot establish exactly-once processing or rule out future writes.

Look for the delivery `PASS` line with the generated topic name, the `Client Pod removed` line and a zero exit status. A delivery line alone cannot establish successful cleanup. Then inspect the retained resource. Use the same Bash session as Section 2.

```bash
"${lab[@]}" get kafkatopics.kafka.strimzi.io
read -r -p 'Paste the topic name printed by the run: ' topic
"${lab[@]}" get "kafkatopics.kafka.strimzi.io/$topic" -o json |
  jq '{name:.metadata.name, generation:.metadata.generation, spec:.spec, status:.status}'
"${lab[@]}" get pods
```

Save the topic name, Ready condition, three record lines and final result. If the generated Pod is still present, stop before rebuilding and inspect the cleanup error and Pod conditions. Keep the topic for the Chapter 018 inventory. Repeating the run creates another topic and consumes additional resources.

## 5. Troubleshoot a failed run · 5 minutes

| Symptom | First investigation |
|---|---|
| Topic wait expires | Inspect the KafkaTopic conditions and Topic Operator logs. Compare the cluster label and available broker count. |
| Client Pod does not become Ready | Inspect namespace events for image pull, architecture or scheduling errors. The helper may already have requested Pod deletion. |
| Bootstrap succeeds but the producer times out | Check advertised broker addresses from the client network. Record the topic name and investigate the outcome before sending again. |
| Key appears as null or in the value | Check the producer’s input parser and separator. The consumer’s output separator controls formatting only. |
| A record is missing or end offsets differ | Preserve the actual lines, check for additional writers and compare the latest offsets with the table. Avoid resetting any shared group. |

A KafkaTopic with Ready=True confirms topic reconciliation. The keyed records provide separate client evidence. Report both results if the application check fails.

## 6. Knowledge check · 5 minutes

1. Why is partition 0 empty even though there are three records?
2. Why can two different orders both have offset zero?
3. What would change if the operator requested three replicas per partition on the one-broker lab?

<details>
<summary>Answer key</summary>

1. The producer hashes the two keys to partitions 1 and 2. Repeating o42 uses partition 1 again.
2. Each partition has its own offsets. Use the topic and partition together with the offset to identify a record.
3. A fresh topic requesting replication factor three cannot be created on one broker. Inspect the KafkaTopic condition and correct the lab specification.

</details>

## Primary references

- [Strimzi 1.0.1 topic management](https://strimzi.io/docs/operators/1.0.1/deploying) and [KafkaTopic schema](https://github.com/strimzi/strimzi-kafka-operator/blob/833dbbd4fc745678f11ad96ed66571704cd73cd0/packaging/install/cluster-operator/043-Crd-kafkatopic.yaml)
- [Kafka producer configuration](https://kafka.apache.org/41/configuration/producer-configs/) and [Kafka 4.1.2 key routing](https://github.com/apache/kafka/blob/4.1.2/clients/src/main/java/org/apache/kafka/clients/producer/internals/BuiltInPartitioner.java)
- [Console producer](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/ConsoleProducer.java) and [line parser](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/LineMessageReader.java)
- [Consumer options](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/consumer/ConsoleConsumerOptions.java), [record formatter](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/consumer/DefaultMessageFormatter.java) and [offset inspection](https://github.com/apache/kafka/blob/4.1.2/tools/src/main/java/org/apache/kafka/tools/GetOffsetShell.java)
- [Kubernetes exec and standard input](https://kubernetes.io/docs/reference/kubectl/generated/kubectl_exec/)

The Linux amd64 lab reproduced the three keyed records and final end offsets. The tracker distinguishes delivery from the client removal check.

[Validation evidence](VALIDATION.md) · [Course map](MASTER-TOC.md) · [Next · 018, Rebuild the lab from a clean environment](018-rebuild-the-lab-from-a-clean-environment.md)
