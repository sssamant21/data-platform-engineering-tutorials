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
docker build -t lab-reader:043 - <<'EOF'
FROM debian:bookworm-slim
RUN apt-get -o Acquire::Retries=3 update && apt-get -o Acquire::Retries=3 install -y --no-install-recommends kcat && command -v kcat
USER 10001
CMD ["sleep", "1800"]
EOF
kind load docker-image lab-reader:043 --name kafka-ed2
k run reader043 --image=lab-reader:043 --image-pull-policy=Never --labels=app=reader043
k wait pod/reader043 --for=condition=Ready --timeout=120s
probe() { k exec -i reader043 -- bash -s -- "$@" < listener-check.sh; }
probe 2>&1 | tee "$tmp/metadata"
host=$(sed -nE 's/.*broker [0-9]+ at ([^: ]+):9092.*/\1/p' "$tmp/metadata" | head -1)
[[ -n "$host" ]]
probe "$host"
echo "PASS bootstrap and advertised broker DNS, TCP and Kafka metadata"
policy() {
  cat <<EOF | k apply -f -
apiVersion: networking.k8s.io/v1
kind: NetworkPolicy
metadata:
  name: lab-reader
spec:
  podSelector:
    matchLabels:
      app: reader043
  policyTypes: [Egress]
  egress:
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: kube-system
      ports:
        - {protocol: UDP, port: 53}
        - {protocol: TCP, port: 53}
    - to:
        - namespaceSelector:
            matchLabels:
              kubernetes.io/metadata.name: kafka-lab
          podSelector:
            matchLabels:
              strimzi.io/pool-name: "$1"
      ports:
        - {protocol: TCP, port: 9092}
EOF
}
policy absent
sleep 8
if probe "$host" > "$tmp/blocked" 2>&1; then
  echo "LIMIT negative control remained reachable, enforcement unverified"
else
  cat "$tmp/blocked"
  grep -q 'HOLD: TCP connection failed' "$tmp/blocked"
  echo "PASS negative control resolved DNS and blocked TCP"
fi
policy dual
sleep 8
probe "$host"
echo "PASS matching namespace and pool"
bash workspace.sh delete kafka-ed2
trap - EXIT
test ! -e "$HOME/.kafka-ed2"
echo "PASS cleanup"
