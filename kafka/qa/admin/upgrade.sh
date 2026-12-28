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
bash events.sh run kafka-ed2 | tee "$tmp/events"
topic=$(k get kafkatopics.kafka.strimzi.io -o json | jq -er '.items | if length==1 then .[0].metadata.name else error("topic count") end')
cluster=$(k get kafka/sre-kafka -o json | jq -er '.status.clusterId')
pod=sre-kafka-dual-0
bootstrap=sre-kafka-kafka-bootstrap.kafka-lab.svc:9092
probe() {
  local version=$1 level=$2
  local option=--consumer-property fmt=--property
  if [[ $version == 4.2.0 ]]; then option=--command-property; fmt=--formatter-property; fi
  for i in {1..150}; do
    if k get kafka/sre-kafka -o json | jq -e --arg v "$version" --arg m "$level" --arg id "$cluster" '
      .metadata.generation==.status.observedGeneration and .status.clusterId==$id and
      .spec.kafka.metadataVersion==$m and .status.kafkaMetadataVersion==$m and
      .status.kafkaVersion==$v and any(.status.conditions[]; .type=="Ready" and .status=="True")' >/dev/null
    then break; fi
    sleep 5
  done
  [[ $i -lt 150 ]]
  k get pod "$pod" -o json | jq -er '.status.containerStatuses[] | select(.name=="kafka" and .ready) | .imageID'
  k exec "$pod" -c kafka -- /opt/kafka/bin/kafka-topics.sh --version | grep -F "$version"
  k exec "$pod" -c kafka -- /opt/kafka/bin/kafka-features.sh --bootstrap-server "$bootstrap" describe > "$tmp/features"
  cat "$tmp/features"
  grep 'metadata.version' "$tmp/features" | grep -F "FinalizedVersionLevel: $level"
  k exec "$pod" -c kafka -- /opt/kafka/bin/kafka-console-consumer.sh --bootstrap-server "$bootstrap" \
    --topic "$topic" --from-beginning --max-messages 3 --timeout-ms 30000 "$option" enable.auto.commit=false \
    "$fmt" print.partition=true "$fmt" print.offset=true "$fmt" print.key=true "$fmt" 'key.separator=|' > "$tmp/replay"
  diff -u <(grep "^Partition:" "$tmp/events" | LC_ALL=C sort) <(grep "^Partition:" "$tmp/replay" | LC_ALL=C sort)
  echo "PASS Kafka $version level $level cluster identity and three keyed records"
}
probe 4.1.2 4.1-IV1
k patch kafka/sre-kafka --type=merge -p '{"spec":{"kafka":{"version":"4.2.0","metadataVersion":"4.1-IV1"}}}'
probe 4.2.0 4.1-IV1
k patch kafka/sre-kafka --type=merge -p '{"spec":{"kafka":{"metadataVersion":"4.2-IV1"}}}'
probe 4.2.0 4.2-IV1
bash workspace.sh delete kafka-ed2
trap - EXIT
test ! -e "$HOME/.kafka-ed2"
echo "PASS cleanup"
