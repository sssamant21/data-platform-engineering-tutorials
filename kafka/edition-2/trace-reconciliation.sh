#!/usr/bin/env bash
# Read-only evidence for the Chapter 016 lab. Run from kafka/edition-2.
set -euo pipefail
bash ./workspace.sh check >/dev/null
k() {
  kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 \
    --namespace kafka-lab --request-timeout=20s get "$@" -o json
}
date -u
for resource in kafkas.kafka.strimzi.io/sre-kafka kafkanodepools.kafka.strimzi.io/dual; do
  k "$resource" | jq -e '{
    kind, name:.metadata.name, uid:.metadata.uid,
    clusterLabel:.metadata.labels["strimzi.io/cluster"],
    clusterId:.status.clusterId, generation:.metadata.generation,
    observed:.status.observedGeneration,
    pauseAnnotation:.metadata.annotations["strimzi.io/pause-reconciliation"],
    conditions:[.status.conditions[]? | {type,status,reason}],
    cpuRequest:.spec.resources.requests.cpu
  }'
done
k strimzipodsets.core.strimzi.io -l strimzi.io/cluster=sre-kafka |
  jq -e '[.items[] | {
    name:.metadata.name, uid:.metadata.uid,
    owners:[.metadata.ownerReferences[]? | {kind,name,uid}],
    desired:[.spec.pods[]? | {
      name:.metadata.name,
      containers:[.spec.containers[]? | {name,cpu:.resources.requests.cpu}]
    }]
  }] | if length>0 then . else error("No matching PodSet") end'
k pods -l 'strimzi.io/cluster=sre-kafka,strimzi.io/pool-name=dual' |
  jq -e '[.items[] | {
    name:.metadata.name, uid:.metadata.uid,
    owners:[.metadata.ownerReferences[]? | {kind,name,uid}],
    ready:[.status.conditions[]? | select(.type=="Ready") | .status],
    containers:[.spec.containers[] | {name,cpu:.resources.requests.cpu}]
  }] | if length>0 then . else error("No matching Pod") end'
date -u
