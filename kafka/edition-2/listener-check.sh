#!/usr/bin/env bash
# Run from the disposable Chapter 016 client network. No cluster changes.
set -eu
seed=sre-kafka-kafka-bootstrap.kafka-lab.svc
case "$#" in
  0) host=$seed ;;
  1) host=$1 ;;
  *) echo "Usage: bash listener-check.sh [advertised-lab-host]" >&2; exit 2 ;;
esac
if [[ $host != "$seed" && ! $host =~ ^sre-kafka-dual-[0-9]+\.sre-kafka-kafka-brokers\.kafka-lab\.svc(\.cluster\.local)?$ ]]; then
  echo "Outside the supported lab naming scheme" >&2
  exit 2
fi
for tool in getent timeout bash kcat; do
  command -v "$tool" >/dev/null || { echo "Missing $tool" >&2; exit 2; }
done
echo "Checking $host:9092"
if ! timeout --kill-after=2s 5s getent ahosts "$host"; then
  echo "HOLD: name lookup failed or timed out" >&2
  exit 3
fi
if ! timeout --kill-after=2s 5s bash -c 'exec 3<>"/dev/tcp/$1/9092"' _ "$host"; then
  echo "HOLD: TCP connection failed or timed out" >&2
  exit 4
fi
echo "TCP connected. Inspect the metadata and originating broker below."
if ! timeout --kill-after=2s 15s kcat -F /dev/null -b "$host:9092" -L; then
  echo "HOLD: metadata request failed or timed out" >&2
  exit 5
fi
