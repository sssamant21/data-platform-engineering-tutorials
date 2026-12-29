#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted && ! -e "$HOME/.kafka-ed2" ]]
cd kafka/edition-2
k() { kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 -n kafka-lab "$@"; }
bash workspace.sh create >/dev/null
trap 'bash workspace.sh delete kafka-ed2' EXIT
bash workspace.sh check >/dev/null
bash operator.sh install kafka-ed2
bash operator.sh verify
sed -e 's/orders-lab/kafka-lab/g' -e 's/cpu: "1"/cpu: "200m"/g;s/2Gi/1Gi/g;s/64Gi/5Gi/g' orders-lab.yaml | k create -f -
k wait --for=condition=Ready kafka/orders --timeout=600s
k wait --for=condition=Ready kafkatopic/orders-accepted --timeout=240s
inspect() {
  k exec orders-dual-0 -c kafka -- env KAFKA_HEAP_OPTS="-Xms32m -Xmx160m" /opt/kafka/bin/kafka-topics.sh --bootstrap-server orders-kafka-bootstrap.kafka-lab.svc:9092 --describe --topic orders.accepted > "$RUNNER_TEMP/topic"
  head -1 "$RUNNER_TEMP/topic"
  grep -q 'retention.ms=216000000' "$RUNNER_TEMP/topic"
  grep -q 'min.insync.replicas=2' "$RUNNER_TEMP/topic"
  python3 orders-replicas.py < "$RUNNER_TEMP/topic"
}
inspect
uid=$(k get pvc -o json | jq -er '[.items[].metadata.uid]|sort|if length==3 then join("/") else error("volumes") end')
old=$(k get pod orders-dual-1 -o jsonpath='{.metadata.uid}')
k delete pod orders-dual-1 --timeout=180s
for i in {1..90}; do
  if k get pod orders-dual-1 -o json | jq -e --arg old "$old" '.metadata.uid!=$old and any(.status.conditions[]; .type=="Ready" and .status=="True")' >/dev/null; then break; fi
  sleep 3
done
[[ $i -lt 90 && "$uid" == "$(k get pvc -o json | jq -r '[.items[].metadata.uid]|sort|join("/")')" ]]
inspect
echo 'PASS replaced pod, preserved three PVC identities and recovered full ISR'
