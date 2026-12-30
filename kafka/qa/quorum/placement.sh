#!/usr/bin/env bash
# Only in a fresh disposable GitHub-hosted runner. Run from kafka/edition-2.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ ! -e "$HOME/.kafka-ed2" ]]
tmp=$(mktemp -d)
k() { kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 -n kafka-lab "$@"; }
bash workspace.sh create > "$tmp/create"
trap 'bash workspace.sh delete kafka-ed2' EXIT
bash workspace.sh check >/dev/null
bash release-check.sh
bash operator.sh install kafka-ed2
bash operator.sh verify
bash kraft.sh create kafka-ed2
bash kraft.sh verify
bash events.sh run kafka-ed2 > "$tmp/events"
trace() {
  bash trace-reconciliation.sh | sed '1d;$d' > "$tmp/$1.json"
  jq -e --arg cpu "$2" '
    .pool.cpuRequest==$cpu and .pod.ready==["True"] and
    all((.pool,.kafka); (.generation|type)=="number" and .generation>0 and .generation==.observed) and
    (.podSet as $set | any(.pod.owners[];
      .kind=="StrimziPodSet" and .name==$set.name and .uid==$set.uid)) and
    all((.podSet.desired[0].containers,.pod.containers); any(.[]; .name=="kafka" and .cpu==$cpu))
  ' "$tmp/$1.json"
  bash trace-storage.sh > "$tmp/$1-storage"
  jq -e '.volume.policy=="Delete" and .pvc.storageClass=="standard"' "$tmp/$1-storage"
}
trace before 500m
pod=$(jq -er .pod.name "$tmp/before.json")
k get kafkatopics.kafka.strimzi.io -o json | jq -er '.items[0].status.topicId' > "$tmp/topic"
k patch kafka/sre-kafka --type=merge -p '{"spec":{"kafka":{"template":{"podDisruptionBudget":{"maxUnavailable":0}}}}}'
k patch kafkanodepool/dual --type=merge -p '{"spec":{"resources":{"requests":{"cpu":"750m"}}}}'
for i in {1..120}; do
  if k get pod "$pod" -o json | jq -e '.spec.containers[]|select(.name=="kafka" and .resources.requests.cpu=="750m")' >/dev/null &&
     k get pod "$pod" -o json | jq -e 'any(.status.conditions[]; .type=="Ready" and .status=="True")' >/dev/null &&
     k get kafka/sre-kafka -o json | jq -e '.metadata.generation==.status.observedGeneration and any(.status.conditions[];.type=="Ready" and .status=="True")' >/dev/null; then break; fi
  sleep 5
done
trace after 750m
jq -es '.[0].pod.uid!=.[1].pod.uid and .[0].pool.uid==.[1].pool.uid and
  .[0].kafka.clusterId==.[1].kafka.clusterId and .[1].kafka.clusterId!=null' "$tmp"/{before,after}.json
echo "037 pool and PodSet reconciled 500m to 750m, replacement ready"
node=$(k get pod "$pod" -o jsonpath='{.spec.nodeName}')
k get node "$node" -o json | jq -e '.metadata.labels["kubernetes.io/hostname"]!=null'
k get kafkanodepool/dual -o json | jq -e '(.spec.roles|sort)==["broker","controller"] and .spec.storage.volumes[0].deleteClaim==false'
k patch kafka/sre-kafka --dry-run=server --type=merge -p '{"spec":{"kafka":{"rack":{"type":"topology-label","topologyKey":"topology.kubernetes.io/zone"}}}}'
k patch kafkanodepool/dual --dry-run=server --type=merge -p '{"spec":{"template":{"pod":{"topologySpreadConstraints":[{"maxSkew":1,"minDomains":3,"topologyKey":"topology.kubernetes.io/zone","whenUnsatisfiable":"DoNotSchedule","labelSelector":{"matchLabels":{"strimzi.io/cluster":"sre-kafka","strimzi.io/pool-name":"dual"}}}]}}}}'
echo "038 dual role, scheduled node and server dry runs verified"
jq -es '.[0].pvc==.[1].pvc and .[0].volume==.[1].volume' "$tmp"/{before,after}-storage
k get kafkatopics.kafka.strimzi.io -o json | jq -er '.items[0].status.topicId' | cmp "$tmp/topic" -
echo "039 PVC and PV identity, Delete policy and topic ID preserved"
k get pdb -o json | jq -e 'any(.items[]; .spec.minAvailable==1 and .status.currentHealthy==1 and .status.disruptionsAllowed==0 and .status.observedGeneration==.metadata.generation)'
if k create --raw "/api/v1/namespaces/kafka-lab/pods/$pod/eviction?dryRun=All" -f - > "$tmp/eviction" 2>&1 <<EOF
{"apiVersion":"policy/v1","kind":"Eviction","metadata":{"name":"$pod","namespace":"kafka-lab"}}
EOF
then exit 1; fi
cat "$tmp/eviction"
grep -qi 'disruption budget' "$tmp/eviction"
echo "040 zero allowance and dry-run eviction denial verified"
bash workspace.sh delete kafka-ed2
trap - EXIT
test ! -e "$HOME/.kafka-ed2"
echo "PASS cleanup"
