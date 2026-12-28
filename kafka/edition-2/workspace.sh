#!/usr/bin/env bash
# Local Linux or WSL 2 only. Run with Bash, never source this file.
set -euo pipefail
umask 077
name=kafka-ed2
ctx="kind-$name"
dir="$HOME/.kafka-ed2"
cfg="$dir/kubeconfig"
node="$name-control-plane"
image='kindest/node:v1.36.1@sha256:3489c7674813ba5d8b1a9977baea8a6e553784dab7b84759d1014dbd78f7ebd5'
export KIND_EXPERIMENTAL_PROVIDER=docker
die() { printf '%s\n' "$*" >&2; exit 1; }
k() { kubectl --kubeconfig "$cfg" --context "$ctx" "$@"; }
node_id() { docker inspect --type container --format '{{.Id}}' "$node"; }
verify_target() {
  [[ -s "$cfg" && -s "$dir/node-id" ]] || die "Missing lab identity"
  actual=$(node_id)
  [[ -n "$actual" && "$actual" == "$(<"$dir/node-id")" ]] || die "Node changed"
  nodes=$(kind get nodes --name "$name")
  [[ "$nodes" == "$node" ]] || die "Expected exactly the original kind node"
  # Compare privately before using the saved credentials. Ignore trailing newlines.
  (
    set +x
    fresh=$(kind get kubeconfig --name "$name") || exit 1
    [[ -n "$fresh" && "$fresh" == "$(<"$cfg")" ]]
  ) || die "Private kubeconfig differs from the local kind cluster"
  current=$(kubectl --kubeconfig "$cfg" config current-context)
  [[ "$current" == "$ctx" ]] || die "Unexpected context"
  k get node "$node" -o name
}

action=${1:-}
case "$action" in
  create|check|delete) ;;
  *) die "Usage: bash workspace.sh create|check|delete" ;;
esac
[[ -z ${DOCKER_HOST:-} ]] || die "DOCKER_HOST override detected"
endpoint=$(docker context inspect --format '{{.Endpoints.docker.Host}}')
[[ "$endpoint" == unix:///* ]] || die "Expected a local Docker socket"
[[ "$(docker info --format '{{.OSType}}')" == linux ]] || die "Linux containers required"
kind_version=$(kind version)
[[ "$kind_version" == "kind v0.32.0 "* ]] || die "Expected kind v0.32.0"
client=$(kubectl version --client -o json)
[[ "$client" =~ \"gitVersion\"[[:space:]]*:[[:space:]]*\"v1\.36\.1\" ]] || die "Expected kubectl v1.36.1"

if [[ "$action" == create ]]; then
  clusters=$(kind get clusters)
  if grep -Fxq "$name" <<< "$clusters"; then die "Cluster already exists"; fi
  mkdir "$dir" || die "State directory already exists or cannot be created"
  kind create cluster --name "$name" --image "$image" --kubeconfig "$cfg" --wait 180s
  node_id > "$dir/node-id"
fi
verify_target

if [[ "$action" == delete ]]; then
  [[ ${2:-} == "$name" ]] || die "To erase the lab, append kafka-ed2"
  kind delete cluster --name "$name" --kubeconfig "$cfg"
  clusters=$(kind get clusters)
  if grep -Fxq "$name" <<< "$clusters"; then die "Cluster still listed"; fi
  remaining=$(docker ps -a --filter "name=^/$node$" --format '{{.Names}}')
  [[ -z "$remaining" ]] || die "Node still exists. Preserve lab identity."
  rm -f -- "$cfg" "$dir/node-id"
  rmdir "$dir" || die "Cluster deleted. Review remaining local files."
  echo "Deleted local lab $name"
  exit 0
fi

k wait --for=condition=Ready "node/$node" --timeout=120s
if [[ "$action" == create ]]; then
  k auth can-i create namespaces --quiet
  k create -f - <<'YAML'
apiVersion: v1
kind: Namespace
metadata:
  name: kafka-lab
YAML
fi
k get namespace kafka-lab
[[ "$(k get namespace kafka-lab -o jsonpath='{.status.phase}')" == Active ]] || die "Namespace is not Active"
k auth can-i create pods -n kafka-lab --quiet
k auth can-i create persistentvolumeclaims -n kafka-lab --quiet
k auth can-i create customresourcedefinitions.apiextensions.k8s.io --quiet
k get storageclass
k get storageclass standard -o name
k get nodes -o custom-columns='NAME:.metadata.name,CPU:.status.allocatable.cpu,MEMORY:.status.allocatable.memory,EPHEMERAL:.status.allocatable.ephemeral-storage'
k describe node "$node"
k get pods -A
echo "Basic checks passed. Review storage, resource requests and system Pods."
