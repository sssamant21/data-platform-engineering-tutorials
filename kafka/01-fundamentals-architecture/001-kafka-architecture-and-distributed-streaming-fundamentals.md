# Chapter 001 — Kafka Architecture and Distributed Streaming Fundamentals

[Course contents](../README.md) · [Next chapter](../01-fundamentals-architecture/002-kafka-topics-partitions-offsets-and-ordering.md)

## Learning objectives

Trace an order from producer to consumer, distinguish partition leadership from controller leadership, inspect replication and demonstrate recovery from a client configuration error.

## 1. Follow an order through Kafka

An event records something that happened. An order service publishes two records with key `order-42` and values `created` and `paid`. A topic is a named stream divided into partitions. Each partition is an ordered log. With the standard keyed partitioner, unchanged partition count and identical serialized keys, both records go to the same partition. A different order may land on another partition and appear first when reading both. Kafka provides no global order across partitions.

A broker hosts partition replicas. The partition leader accepts writes and normally serves reads. Followers copy the log and can serve reads under configured replica selection. A consumer reading an event leaves it available for replay subject to retention and compaction.

An offset identifies a position within one partition. In a conventional consumer group, each assigned partition has one consumer at a time. With three partitions and four subscribers to this topic alone, at least one subscriber is idle. Another group can independently replay the same data. If the next committed position is 18 and the log end is 23, lag is five offset positions. Gaps can make that different from five deliverable records. Measure event age separately.

### Two kinds of leadership

KRaft controllers replicate the cluster metadata log. The active controller manages metadata changes including partition leader elections. Three voting controllers need two available for quorum. Brokers store the order records. Losing controller quorum can prevent a new leader election even when existing partition leaders still serve traffic.

### When does a write succeed?

Replication factor three means three copies per partition including the leader. The in-sync replica set (ISR) contains the leader and followers meeting Kafka's synchronization criteria. Under standard ISR rules with `acks=all` and `min.insync.replicas=2`, consider a stable ISR during each request.

| ISR size | Write behavior |
|---|---|
| 3 | All three must acknowledge. |
| 2 | Both must acknowledge. Redundancy is reduced. |
| 1 | The broker rejects the write because the ISR is below the minimum. |

An acknowledgement alone cannot establish that a downstream payment completed. Applications also need to handle retries and duplicate processing.

## 2. Prepare a disposable Kubernetes lab

Use Bash, GNU `timeout`, kubectl and the [shared foundation](../kubernetes/README.md). Follow sections 1–2 and the CLI Pod setup in section 3. Skip the shared sample topic and messages. Use three controllers and three brokers with six PVCs, a working Topic Operator, and a compatible release serving `kafka.strimzi.io/v1`. Check the installed CRDs, operator support matrix and CLI help before running. The examples assume Kafka 4.1 CLI syntax. Use only synthetic data on the isolated internal plaintext listener. Production requires authenticated, encrypted listeners and least-privilege access.

## 3. Inspect the architecture

Confirm the context independently against your lab inventory. Set `LAB_CONTEXT` to its approved name.

```bash
kubectl config current-context
export LAB_CONTEXT='replace-with-disposable-context'
kubectl --context "$LAB_CONTEXT" -n kafka-lab get kafka,kafkanodepool,pods,pvc,svc
kubectl --context "$LAB_CONTEXT" -n kafka-lab exec kafka-cli -- \
  /opt/kafka/bin/kafka-metadata-quorum.sh \
  --bootstrap-server sre-kafka-kafka-bootstrap:9092 describe --status
```

Find the two node pools, their six running Kafka Pods, bound claims and bootstrap Service. Identify the quorum leader and three voters. The operator reconciles the desired resources. The bootstrap address lets the client discover brokers, whose advertised addresses must also be reachable. Six Pods alone cannot prove failure-domain isolation.

## 4. Create a topic and verify delivery

Save as `smoke-test.sh` and run `bash smoke-test.sh`. Each attempt creates a fresh topic so old messages cannot satisfy the check. Record the printed name even on failure. The script uses one producer, synchronous sends and a new console consumer.

```bash
#!/usr/bin/env bash
set -euo pipefail
: "${LAB_CONTEXT:?Set LAB_CONTEXT to the reviewed disposable context}"
[[ $(kubectl config current-context) == "$LAB_CONTEXT" ]] || exit 2
k=(kubectl --context "$LAB_CONTEXT" -n kafka-lab)
topic="ch001-$(date +%s)-$RANDOM"
bootstrap=sre-kafka-kafka-bootstrap:9092
echo "Topic $topic"
"${k[@]}" wait kafka/sre-kafka --for=condition=Ready --timeout=300s
"${k[@]}" wait pod/kafka-cli --for=condition=Ready --timeout=90s
"${k[@]}" create -f - <<YAML
apiVersion: kafka.strimzi.io/v1
kind: KafkaTopic
metadata:
  name: $topic
  namespace: kafka-lab
  labels:
    strimzi.io/cluster: sre-kafka
spec:
  partitions: 3
  replicas: 3
  config:
    min.insync.replicas: 2
YAML
"${k[@]}" wait "kafkatopic/$topic" --for=condition=Ready --timeout=180s
cli=(timeout 60s "${k[@]}" exec kafka-cli --)
"${cli[@]}" /opt/kafka/bin/kafka-topics.sh --bootstrap-server "$bootstrap" \
  --describe --topic "$topic"
printf 'order-42:created\norder-42:paid\n' |
  timeout 60s "${k[@]}" exec -i kafka-cli -- /opt/kafka/bin/kafka-console-producer.sh \
    --bootstrap-server "$bootstrap" --topic "$topic" --sync \
    --producer-property acks=all --property parse.key=true --property key.separator=:
actual=$("${cli[@]}" /opt/kafka/bin/kafka-console-consumer.sh \
  --bootstrap-server "$bootstrap" --topic "$topic" --from-beginning \
  --max-messages 2 --timeout-ms 30000 --property print.key=true --property key.separator=:)
[[ "$actual" == $'order-42:created\norder-42:paid' ]] || {
  echo 'FAIL — expected both keyed events in order' >&2
  exit 1
}
echo "PASS — both events read in order from $topic"
```

## 5. Interpret the evidence

Check the describe output separately. Expect three partitions, each with a leader, three distinct replicas and all three in sync after convergence. Stop if any leader is missing or the ISR remains reduced. The automated result checks the first two keyed records. It cannot prove durability under failure, absence of later duplicates or end-to-end exactly-once processing.

## 6. Diagnose a client incident

From the CLI Pod, try a deliberately invalid bootstrap host. Repeat with the actual Service. This drill leaves broker state unchanged.

```bash
for host in missing.invalid sre-kafka-kafka-bootstrap; do
  echo "$host"
  timeout 30s kubectl --context "$LAB_CONTEXT" -n kafka-lab exec kafka-cli -- \
    /opt/kafka/bin/kafka-topics.sh --bootstrap-server "$host:9092" --list
  echo "exit=$?"
done
```

Use an interactive shell with errexit disabled for this expected failure. Require a DNS or bootstrap error first, then exit zero and the new topic in the list. A timeout alone is inconclusive. Record elapsed recovery time and sanitized output.

| Symptom | Check before acting |
|---|---|
| Kafka resource stays unready | Inspect status conditions, operator logs, Pod events and PVC binding. |
| Topic never becomes ready | Check cluster label, Topic Operator reconciliation and broker count. |
| Bootstrap works but reads fail | Check advertised broker DNS, listener security and network policies from the client Pod. |
| Missing event | Check the producer error, topic name, ISR and consumer timeout. Preserve evidence before retrying. |

## 7. Production runbook: broker unreachable

**Trigger:** failed client requests, broker unavailable alert, or controller metadata instability.

1. Declare severity according to customer impact; note cluster, region, broker ID, and first alert time.
2. Check broker reachability, listener/DNS configuration, TLS/SASL errors, disk space, JVM health, and network connectivity.
3. Review controller quorum health and offline partitions; avoid simultaneous controller or broker restarts.
4. Evaluate replication health and availability before restarting a broker or changing placement.
5. Follow approved change and incident processes. Do not delete logs, reformat storage, or force unsafe leader elections.
6. Verify produce/consume success, ISR recovery, consumer lag trends, and customer-facing SLIs.
7. Record incident timeline, evidence, contributing factors, and follow-up actions.

## 8. Assessment

Award two points each for explaining per-partition order, distinguishing the two leaders, predicting all three ISR outcomes, showing healthy topic metadata with a passing delivery check, and demonstrating the failed and corrected client lookup. Require 8/10 including both practical tasks.

## 9. Cleanup

List topics with `kubectl --context "$LAB_CONTEXT" -n kafka-lab get kafkatopic`. Match each generated name to your run log. Delete only those disposable KafkaTopic resources after evidence collection. Topic deletion can remove the underlying records. Leave shared infrastructure and PVCs intact.

## References and validation

- [Kafka design and replication](https://kafka.apache.org/41/design/design/)
- [Kafka topic configuration](https://kafka.apache.org/41/configuration/topic-configs/)
- [Strimzi deployment and node pools](https://strimzi.io/docs/operators/latest/deploying)
- [KRaft controller quorum](https://kafka.apache.org/41/operations/kraft/)
- [Kafka console quickstart](https://kafka.apache.org/41/getting-started/quickstart/)

[Review evidence](../VALIDATION-TRACKER.md) · Live execution, installed CRD compatibility and security review pending.
