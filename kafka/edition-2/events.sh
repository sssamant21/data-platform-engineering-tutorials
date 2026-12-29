#!/usr/bin/env bash
# Chapter 017. Use only in the disposable, single-broker lab.
set -euo pipefail
case ${1:-} in
  plan) ;;
  run) [[ ${2:-} == kafka-ed2 ]] || exit 2 ;;
  *) echo "Usage: bash events.sh plan | run kafka-ed2" >&2; exit 2 ;;
esac
bash ./kraft.sh verify
topic="ch017-$(date +%s)-$RANDOM"
pod="$topic-cli"
bootstrap=sre-kafka-kafka-bootstrap:9092
image='quay.io/strimzi/kafka:1.0.1-kafka-4.1.2@sha256:39bce6f044fe43c62b1355b4e855866899685f316db15cd25a27f7f37fffa99f'
lab=(kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 -n kafka-lab)
k() { "${lab[@]}" --request-timeout=190s "$@"; }
cli() { timeout 90s "${lab[@]}" exec "$pod" -- "/opt/kafka/bin/$1.sh" \
  --bootstrap-server "$bootstrap" --topic "$topic" "${@:2}"; }
echo "Topic: $topic"
echo "Client Pod: $pod"
umask 077
tmp=$(mktemp -d)
created=no
cleanup() {
  local status=$?
  rm -rf -- "$tmp"
  if [[ $created == yes ]]; then
    if ! k delete pod "$pod" --wait=true --timeout=90s; then
      echo "Client cleanup failed. Inspect Pod $pod before continuing." >&2
      exit 1
    fi
    echo "Client Pod removed: $pod"
  fi
  exit "$status"
}
trap cleanup EXIT
cat > "$tmp/topic.yaml" <<YAML
apiVersion: kafka.strimzi.io/v1
kind: KafkaTopic
metadata:
  name: $topic
  namespace: kafka-lab
  labels:
    strimzi.io/cluster: sre-kafka
spec:
  partitions: 3
  replicas: 1
  config:
    min.insync.replicas: 1
YAML
cat > "$tmp/client.yaml" <<YAML
apiVersion: v1
kind: Pod
metadata:
  name: $pod
  namespace: kafka-lab
spec:
  automountServiceAccountToken: false
  restartPolicy: Never
  activeDeadlineSeconds: 900
  containers:
    - name: cli
      image: $image
      command: ["/bin/bash", "-c", "sleep 840"]
      resources:
        requests:
          cpu: 100m
          memory: 512Mi
YAML
k create --dry-run=server -f "$tmp" -o name
if [[ $1 == plan ]]; then
  cat "$tmp/topic.yaml"
  echo "---"
  cat "$tmp/client.yaml"
  exit 0
fi
k create -f "$tmp/topic.yaml"
resource="kafkatopics.kafka.strimzi.io/$topic"
k wait --for=condition=Ready "$resource" --timeout=180s
topic_id=$(k get "$resource" -o json | jq -er --arg name "$topic" '
  select(
  .metadata.deletionTimestamp==null and .metadata.generation != null and
  ((.status.topicId // "") | strings | length > 0) and .status.observedGeneration==.metadata.generation and
  .status.topicName==$name and .spec.partitions==3 and .spec.replicas==1 and
  any(.status.conditions[]?; .type=="Ready" and .status=="True")) | .status.topicId')
k create -f "$tmp/client.yaml"
created=yes
k wait --for=condition=Ready "pod/$pod" --timeout=180s
# Match the Kafka 4.1.2 CLI format for this single-broker fixture only.
verify_description() {
  awk -F '\t' -v topic="$topic" -v id="$topic_id" '
    NR==1 {
      if ($1!="Topic: " topic || $2!="TopicId: " id || $3!="PartitionCount: 3" ||
          $4!="ReplicationFactor: 1" || $5!~/^Configs: (.*,)?min.insync.replicas=1(,|$)/) bad=1
      next
    }
    {
      if ($2!="Topic: " topic || $3!~/^Partition: [012]$/ || seen[$3]++ ||
          $4!~/^Leader: [0-9]+$/) bad=1
      if (NR==2) broker=substr($4,9)
      if ($4!="Leader: " broker || $5!="Replicas: " broker || $6!="Isr: " broker) bad=1
    }
    END {exit (bad || NR!=4)}
  '
}
cli kafka-topics --describe > "$tmp/description"
cat "$tmp/description"
verify_description < "$tmp/description" || {
  echo "Unexpected topic identity, configuration or replica state. No records sent." >&2
  exit 1
}
check_ends() {
  local actual expected
  actual=$(cli kafka-get-offsets --time latest | LC_ALL=C sort)
  expected=$(printf '%s:0:0\n%s:1:%s\n%s:2:%s' "$topic" "$topic" "$1" "$topic" "$2")
  [[ "$actual" == "$expected" ]] || { echo "Unexpected end offsets: $actual" >&2; exit 1; }
}
check_ends 0 0
printf '%s\n' 'o42:e1-created' 'o43:e3-created' 'o42:e2-paid' |
  timeout 90s "${lab[@]}" exec -i "$pod" -- /opt/kafka/bin/kafka-console-producer.sh \
    --bootstrap-server "$bootstrap" --topic "$topic" --sync \
    --producer-property acks=all --property parse.key=true --property key.separator=:
cli kafka-console-consumer --group "$topic-reader" --consumer-property enable.auto.commit=false --from-beginning --max-messages 3 --timeout-ms 30000 \
  --property print.partition=true --property print.offset=true --property print.key=true \
  --property 'key.separator=|' > "$tmp/records"
cat "$tmp/records"
awk '
  $0=="Partition:1|Offset:0|o42|e1-created" && a==0 {a=1; next}
  $0=="Partition:1|Offset:1|o42|e2-paid" && a==1 {a=2; next}
  $0=="Partition:2|Offset:0|o43|e3-created" && !b {b=1; next}
  {bad=1}
  END {exit (bad || NR!=3 || a!=2 || b!=1)}
' "$tmp/records" || { echo "Unexpected records or order" >&2; exit 1; }
check_ends 2 1
echo "PASS: $topic delivered three keyed records across two partitions"
