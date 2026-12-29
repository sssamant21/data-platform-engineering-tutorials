#!/usr/bin/env bash
# Read-only evidence for the original single-node Chapter 016 lab.
set -euo pipefail
bash ./workspace.sh check >/dev/null
k() {
  kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 \
    --namespace kafka-lab --request-timeout=20s get "$@" -o json
}

date -u
# Collect all four results before printing a comparison. Require one JSON value per query.
{
  k kafkas.kafka.strimzi.io/sre-kafka &&
  k kafkanodepools.kafka.strimzi.io/dual &&
  k strimzipodsets.core.strimzi.io -l 'strimzi.io/cluster=sre-kafka,strimzi.io/pool-name=dual' &&
  k pods -l 'strimzi.io/cluster=sre-kafka,strimzi.io/pool-name=dual'
} | jq -se '
  def present: type=="string" and test("\\S");
  def identity($kind):
    if .kind==$kind and .metadata.namespace=="kafka-lab" and
       (.metadata.uid|present) and (.metadata.name|present) and (.metadata.deletionTimestamp|not)
    then . else error("Missing, terminating or unexpected " + $kind) end;
  def owners: [.metadata.ownerReferences[]? | {kind,name,uid}];
  def summary: {
    kind, name:.metadata.name, uid:.metadata.uid, owners:owners,
    clusterLabel:.metadata.labels["strimzi.io/cluster"],
    clusterId:.status.clusterId, generation:.metadata.generation,
    observed:.status.observedGeneration,
    pauseAnnotation:.metadata.annotations["strimzi.io/pause-reconciliation"],
    conditions:[.status.conditions[]? | {type,status,reason}],
    cpuRequest:.spec.resources.requests.cpu
  };
  def one($kind):
    if (.items|length)!=1 then error("Expected one " + $kind) else .items[0] end |
    identity($kind) |
    if .metadata.labels["strimzi.io/cluster"]=="sre-kafka" and
       .metadata.labels["strimzi.io/pool-name"]=="dual"
    then . else error("Unexpected pool labels") end;
  def containers:
    [.spec.containers[] | {name,cpu:.resources.requests.cpu}] |
    if ([.[] | select(.name=="kafka")] | length)==1 and
       any(.[]; .name=="kafka" and (.cpu|present))
    then . else error("Expected one Kafka container with a CPU request") end;
  if length!=4 then error("Incomplete collection") else . end |
  (.[0] | identity("Kafka") | summary) as $k |
  (.[1] | identity("KafkaNodePool") | summary) as $pool |
  (.[2] | one("StrimziPodSet")) as $set |
  (.[3] | one("Pod")) as $pod |
  if $k.name!="sre-kafka" or $pool.name!="dual" or $pool.clusterLabel!=$k.name or
     ($pool.cpuRequest|present|not) or
     ($k.clusterId and $pool.clusterId and $k.clusterId!=$pool.clusterId) or
     ($set.spec.pods|length)!=1 or $set.spec.pods[0].metadata.name!=$pod.metadata.name
  then error("Verify resource identity, desired Pod and CPU evidence")
  elif ([$pod.metadata.ownerReferences[]? | select(.kind=="StrimziPodSet")] |
        length!=1 or .[0].name!=$set.metadata.name or .[0].uid!=$set.metadata.uid)
  then error("Verify the Pod owner against the current StrimziPodSet name and UID") else
    {kafka:$k,pool:$pool,
     podSet:($set | {name:.metadata.name,uid:.metadata.uid,owners:owners,
       desired:[.spec.pods[] | {name:.metadata.name,containers:containers}]}),
     pod:($pod | {name:.metadata.name,uid:.metadata.uid,owners:owners,
       ready:[.status.conditions[]? | select(.type=="Ready") | .status],containers:containers})}
  end'
date -u
