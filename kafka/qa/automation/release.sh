#!/usr/bin/env bash
# Only on a fresh GitHub-hosted runner, from kafka/edition-2.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted && ! -e "$HOME/.kafka-ed2" ]]
tmp=$(mktemp -d)
k() { kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 "$@"; }
a() { k -n argocd "$@"; }
lab() { k -n kafka-lab "$@"; }
cleanup() {
  if [[ $1 != 0 ]]; then
    k get pods -A || true
    a get application orders -o json | jq '.status|{sync,conditions,operationState:.operationState.message}' || true
    lab get kafka,kafkatopic || true
  fi
  if [[ -n ${server:-} ]]; then kill "$server" || true; fi
  bash workspace.sh delete kafka-ed2
}
bash workspace.sh create > "$tmp/create"
trap 'cleanup $?' EXIT
bash workspace.sh check >/dev/null
curl -fsSL --retry 3 https://raw.githubusercontent.com/argoproj/argo-cd/v3.2.4/manifests/core-install.yaml -o "$tmp/core"
echo "ed3704edfbe5c39a194591a7dd096352053a4c386cff3319f3430ffdaf0f2eeb  $tmp/core" | sha256sum -c -
k create namespace argocd
a apply --server-side -f "$tmp/core" >/dev/null
openssl rand -base64 32 | tr -d "\n" > "$tmp/key"
k create secret generic argocd-secret --from-file=server.secretkey="$tmp/key" --dry-run=client -o json | a apply --server-side --field-manager=lab-bootstrap -f -
bash operator.sh install kafka-ed2
bash operator.sh verify
# Three small combined nodes. Keep the existing course files unchanged.
sed -e 's/replicas: 1$/replicas: 3/' -e 's/replication.factor: 1/replication.factor: 3/' \
    -e 's/min.insync.replicas: 3/min.insync.replicas: 2/' -e 's/min.isr: 1/min.isr: 2/' \
    -e 's/500m/200m/g;s/2Gi/1Gi/g' kraft-lab.yaml > "$tmp/cluster.yaml"
lab create -f "$tmp/cluster.yaml"
lab wait --for=condition=Ready kafka/sre-kafka --timeout=600s
a rollout status statefulset/argocd-application-controller --timeout=240s
a rollout status deployment/argocd-repo-server --timeout=240s
gw=$(docker network inspect kind | jq -er '.[0].IPAM.Config[].Gateway|select(.!=null and contains(":")==false)' | head -1)
repo="http://$gw:18080/lab.git"
mkdir -p "$tmp/origin"
git init -q -b main "$tmp/origin/lab.git"
g() { git -C "$tmp/origin/lab.git" -c user.email=lab@example.invalid -c user.name=Lab "$@"; }
manifest="$tmp/origin/lab.git/topics/orders.json"
mkdir -p "$(dirname "$manifest")"
python3 ../qa/automation/origin.py "$gw" "$tmp/origin" >"$tmp/http" 2>&1 &
server=$!
render() {
  jq --argjson n "$1" --argjson r "$2" '.metadata.namespace="kafka-lab" | .metadata.labels["strimzi.io/cluster"]="sre-kafka" | .spec.partitions=$n | .spec.config["retention.ms"]=$r' orders-candidate.json > "$manifest"
  g add topics
  g commit -qm "partitions $1 retention $2"
}
render 6 172800000
sleep 1
git ls-remote "$repo" HEAD
a apply -f - <<YAML
apiVersion: argoproj.io/v1alpha1
kind: AppProject
metadata:
  name: rehearsal
spec:
  sourceRepos: ["$repo"]
  destinations:
    - namespace: kafka-lab
      server: https://kubernetes.default.svc
  namespaceResourceWhitelist:
    - group: kafka.strimzi.io
      kind: KafkaTopic
YAML
apply_revision() {
  local rev
  rev=$(g rev-parse HEAD)
  a apply -f - <<YAML
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: orders
spec:
  project: rehearsal
  destination:
    server: https://kubernetes.default.svc
    namespace: kafka-lab
  source:
    repoURL: $repo
    targetRevision: $rev
    path: topics
  syncPolicy:
    automated:
      prune: false
YAML
  for i in {1..90}; do
    if a get application orders -o json | jq -e --arg rev "$rev" '.status.sync.revision==$rev and .status.sync.status=="Synced"' >/dev/null &&
       lab get kafkatopic orders -o json >"$tmp/sample" &&
       jq -e --argjson n "$1" --argjson r "$2" '.spec.partitions==$n and .spec.config["retention.ms"]==$r and .status.observedGeneration==.metadata.generation and any(.status.conditions[]; .type=="Ready" and .status=="True")' "$tmp/sample" >/dev/null
    then break; fi
    sleep 3
  done
  [[ $i -lt 90 ]]
  identity=$(jq -er '[.metadata.uid,.status.topicId] | if all(.[];type=="string" and length>0) then join("/") else error("identity") end' "$tmp/sample")
  [[ ${original:-$identity} == "$identity" ]]
  original=$identity
  lab exec sre-kafka-dual-0 -c kafka -- env KAFKA_HEAP_OPTS="-Xms32m -Xmx160m" /opt/kafka/bin/kafka-topics.sh --bootstrap-server sre-kafka-kafka-bootstrap.kafka-lab.svc:9092 --describe --topic orders > "$tmp/report"
  grep -F "PartitionCount: $1" "$tmp/report" | grep -F "retention.ms=$2"
  [[ $(grep -c 'Partition: ' "$tmp/report") == "$1" ]]
  echo "PASS revision $rev generation $(jq .metadata.generation "$tmp/sample") partitions $1 retention $2 unchanged identity"
}
apply_revision 6 172800000
render 12 172800000
apply_revision 12 172800000
# Negative test before historical fault injection into this empty topic.
rc=0
python3 topic-policy.py orders-candidate.json || rc=$?
[[ $rc == 1 ]]
jq '.spec.config["retention.ms"]=172800000' orders-candidate.json > "$tmp/good"
python3 topic-policy.py "$tmp/good"
render 12 3600000
lab apply --dry-run=server -f "$manifest"
bad=$(g rev-parse HEAD)
apply_revision 12 3600000
echo handoff > "$tmp/origin/lab.git/on-call.txt"
g add on-call.txt
g commit -qm handoff
g revert --no-edit "$bad"
g show HEAD:on-call.txt | grep -x handoff
apply_revision 12 172800000
echo "PASS targeted revert preserved handoff"
