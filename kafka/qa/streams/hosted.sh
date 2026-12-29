#!/usr/bin/env bash
# Only on a new hosted runner with no existing services.
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
[[ "$1" == cdc || "$1" == registry ]]
work=$(mktemp -d)
prefix="lab-${GITHUB_RUN_ID}-${GITHUB_RUN_ATTEMPT}-$1"
cleanup() {
  docker rm -f "$prefix-app" "$prefix-db" "$prefix-broker" >/dev/null 2>&1 || true
}
trap cleanup EXIT
start() {
  local name="$prefix-$1"
  shift
  docker run --network host -d --name "$name" "$@" >/dev/null
  docker inspect --format '{{.Config.Image}} {{.Image}}' "$name"
}
start broker -e KAFKA_NODE_ID=1 -e KAFKA_PROCESS_ROLES=broker,controller \
 -e KAFKA_LISTENERS=PLAINTEXT://127.0.0.1:9092,CONTROLLER://127.0.0.1:9093 \
 -e KAFKA_ADVERTISED_LISTENERS=PLAINTEXT://127.0.0.1:9092 \
 -e KAFKA_CONTROLLER_QUORUM_VOTERS=1@127.0.0.1:9093 -e KAFKA_CONTROLLER_LISTENER_NAMES=CONTROLLER \
 -e KAFKA_INTER_BROKER_LISTENER_NAME=PLAINTEXT \
 -e KAFKA_LISTENER_SECURITY_PROTOCOL_MAP=CONTROLLER:PLAINTEXT,PLAINTEXT:PLAINTEXT \
 -e KAFKA_OFFSETS_TOPIC_REPLICATION_FACTOR=1 -e KAFKA_GROUP_INITIAL_REBALANCE_DELAY_MS=0 \
 apache/kafka:4.1.2
if [[ "$1" == cdc ]]; then
  export POSTGRES_PASSWORD
  POSTGRES_PASSWORD=$(openssl rand -hex 18)
  echo "::add-mask::$POSTGRES_PASSWORD"
  start db -e POSTGRES_PASSWORD postgres:17 -c wal_level=logical -c listen_addresses=127.0.0.1 -c max_slot_wal_keep_size=64MB
  start app -e BOOTSTRAP_SERVERS=127.0.0.1:9092 -e GROUP_ID=lab -e CONFIG_STORAGE_TOPIC=lab-config \
    -e OFFSET_STORAGE_TOPIC=lab-offset -e STATUS_STORAGE_TOPIC=lab-status \
    -e CONNECT_CONFIG_STORAGE_REPLICATION_FACTOR=1 -e CONNECT_OFFSET_STORAGE_REPLICATION_FACTOR=1 \
    -e CONNECT_STATUS_STORAGE_REPLICATION_FACTOR=1 -e CONNECT_OFFSET_FLUSH_INTERVAL_MS=2000 \
    -e CONNECT_LISTENERS=http://127.0.0.1:8083 -e CONNECT_REST_ADVERTISED_HOST_NAME=127.0.0.1 \
    quay.io/debezium/connect:3.3
else
  start app -e SCHEMA_REGISTRY_HOST_NAME=127.0.0.1 -e SCHEMA_REGISTRY_LISTENERS=http://127.0.0.1:8081 \
    -e SCHEMA_REGISTRY_KAFKASTORE_BOOTSTRAP_SERVERS=PLAINTEXT://127.0.0.1:9092 \
    -e SCHEMA_REGISTRY_KAFKASTORE_TOPIC_REPLICATION_FACTOR=1 confluentinc/cp-schema-registry:8.1.0
fi
if [[ ${2:-} == orders && $1 == cdc ]]; then
  python3 -u kafka/qa/capstone/cdc.py "$1" "$prefix"
else
  python3 -u kafka/qa/streams/hosted.py "$1" "$prefix"
fi
