#!/usr/bin/env bash
set -euo pipefail
[[ ${GITHUB_ACTIONS:-} == true && ${RUNNER_ENVIRONMENT:-} == github-hosted ]]
export KUBECONFIG="$RUNNER_TEMP/placement-config"
[[ ! -e "$KUBECONFIG" ]]
kind create cluster --name placement --image kindest/node:v1.36.1 --wait 150s --config=- <<YAML
kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
nodes:
- role: control-plane
- role: worker
- role: worker
YAML
trap 'kind delete cluster --name placement' EXIT
k() { kubectl --context kind-placement "$@"; }
k label node placement-worker topology.kubernetes.io/zone=a
k label node placement-worker2 topology.kubernetes.io/zone=b
k apply -f - <<YAML
apiVersion: v1
kind: PersistentVolumeClaim
metadata:
  name: log
spec:
  storageClassName: standard
  accessModes: [ReadWriteOnce]
  resources:
    requests:
      storage: 1Gi
YAML
pod() {
  k create -f - <<YAML
apiVersion: v1
kind: Pod
metadata:
  name: reader
spec:
  nodeSelector:
    topology.kubernetes.io/zone: $1
  containers:
  - name: probe
    image: busybox:1.37.0
    command: ["sleep","900"]
    volumeMounts:
    - name: log
      mountPath: /log
  volumes:
  - name: log
    persistentVolumeClaim:
      claimName: log
YAML
}
ready() {
  k wait --for=condition=Ready pod/reader --timeout=150s
  [[ $(k get pod reader -o jsonpath='{.spec.nodeName}') == placement-worker2 ]]
}
pod b
ready
k exec reader -- sh -c 'echo offset-104 >/log/cursor'
pv=$(k get pvc log -o jsonpath='{.spec.volumeName}')
k get pv "$pv" -o json | jq -e '.spec.nodeAffinity.required.nodeSelectorTerms[].matchExpressions[].values | index("placement-worker2") != null'
k delete pod reader --grace-period=2
pod a
k wait --for=condition=PodScheduled=False pod/reader --timeout=60s
k get pod reader -o json | jq -er '.status.conditions[] | select(.type=="PodScheduled" and .reason=="Unschedulable") | .message' | grep -Ei 'volume.*affinity'
echo 'PASS incompatible placement blocked'
k delete pod reader
pod b
ready
[[ $(k get pvc log -o jsonpath='{.spec.volumeName}') == "$pv" ]]
k exec reader -- cat /log/cursor | grep -x offset-104
echo 'PASS same PV and cursor recovered on worker B'
