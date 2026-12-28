#!/usr/bin/env bash
# Run only from kafka/edition-2 on the disposable Chapter 013 lab.
set -euo pipefail
die() { echo "$*" >&2; exit 1; }
action=${1:-}
case "$action" in
  plan|verify) ;;
  create) [[ ${2:-} == kafka-ed2 ]] || die "Expected create kafka-ed2" ;;
  *) die "Usage: bash kraft.sh plan | create kafka-ed2 | verify" ;;
esac
k() {
  kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 \
    --request-timeout=30s -n kafka-lab "$@"
}
bash ./operator.sh verify
cluster=kafkas.kafka.strimzi.io
pool=kafkanodepools.kafka.strimzi.io
bootstrap=sre-kafka-kafka-bootstrap
if [[ "$action" != verify ]]; then
  # Use one private copy for both dry run and creation. Accept Windows line endings.
  umask 077
  work=$(mktemp -d)
  trap 'rm -rf -- "$work"' EXIT
  file="$work/kraft-lab.yaml"
  sed 's/\r$//' kraft-lab.yaml > "$file"
  echo "e8bc0bbca5dc15b00a2ec93bf61a4732ed9039e89376d8e38ba76dbdf106e5b4  $file" | sha256sum -c -
  for resource in "$cluster" "$pool" pvc; do
    existing=$(k get "$resource" -o name)
    [[ -z "$existing" ]] || die "Expected empty lab. Found $existing"
  done
  k create --dry-run=server -f "$file" -o name
  if [[ "$action" == plan ]]; then
    echo "Plan only. No resources created."
    exit 0
  fi
  k create -f "$file"
fi

# Check current status after the bounded wait, including the generation.
k wait --for=condition=Ready "$cluster/sre-kafka" --timeout=600s --request-timeout=620s
state=$(k get "$cluster/sre-kafka" -o json)
jq -e '
  .metadata.deletionTimestamp==null and .metadata.generation != null and
  .status.observedGeneration == .metadata.generation and
  any(.status.conditions[]?; .type=="Ready" and .status=="True") and
  .status.kafkaVersion=="4.1.2" and .status.kafkaMetadataVersion=="4.1-IV1" and
  ((.status.clusterId // "") | length > 0) and
  any(.status.listeners[]?; .name=="plain" and
    ((.bootstrapServers // "") | test("^sre-kafka-kafka-bootstrap([.]kafka-lab[.]svc([.][A-Za-z0-9.-]+)?)?:9092$")))
' <<< "$state" >/dev/null || die "Kafka status stale or unexpected"
id=$(jq -r '.status.clusterId' <<< "$state")
k get "$pool/dual" -o json | jq -e --arg id "$id" '
  .metadata.labels["strimzi.io/cluster"]=="sre-kafka" and
  .metadata.deletionTimestamp==null and .metadata.generation != null and .status.observedGeneration==.metadata.generation and
  .status.clusterId==$id and .status.replicas==1 and
  (.status.nodeIds | length)==1 and (.status.roles | sort)==["broker","controller"]
' >/dev/null || die "Node pool has not converged"
pods=$(k get pods -l 'strimzi.io/cluster=sre-kafka,strimzi.io/pool-name=dual' -o json)
jq -e '(.items | length)==1 and
  .items[0].metadata.deletionTimestamp==null and
  any(.items[0].status.conditions[]?; .type=="Ready" and .status=="True")' \
  <<< "$pods" >/dev/null || die "Expected one ready Kafka Pod"
pod_uid=$(jq -er '.items[0].metadata.uid | strings | select(length>0)' <<< "$pods")
claim=$(jq -er '[.items[0].spec.volumes[].persistentVolumeClaim.claimName | select(. != null)]
  | if length==1 then .[0] else error("Expected one claim") end' <<< "$pods")
k get "pvc/$claim" -o json | jq -e '.metadata.deletionTimestamp==null and .status.phase=="Bound" and .spec.storageClassName=="standard"' \
  >/dev/null || die "Unexpected claim status or storage class"
k get "service/$bootstrap" -o json | jq -e '.metadata.deletionTimestamp==null and any(.spec.ports[]; .port==9092 and .protocol=="TCP")' \
  >/dev/null || die "Bootstrap port missing"
k get endpointslices.discovery.k8s.io -l "kubernetes.io/service-name=$bootstrap" -o json |
  jq -e --arg uid "$pod_uid" 'any(.items[]; .metadata.deletionTimestamp==null and
    any(.ports[]?; .port==9092 and .protocol=="TCP") and
    any(.endpoints[]?; .targetRef.kind=="Pod" and .targetRef.uid==$uid and
      .conditions.ready==true and .conditions.terminating!=true))' \
  >/dev/null || die "No ready bootstrap endpoint"
jq -r '.status.listeners[] | select(.name=="plain") | .bootstrapServers' <<< "$state"
echo "KRaft lab resource checks passed. Client delivery remains untested."
