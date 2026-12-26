#!/usr/bin/env bash
# Read-only inventory of the disposable Chapter 013 lab. Keep output private.
set -euo pipefail
bash ./workspace.sh check >/dev/null
k() {
  kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 \
    --request-timeout=30s "$@"
}
node_id() { docker inspect --type container --format '{{.Id}}' kafka-ed2-control-plane; }
uid() { k get namespace kube-system -o jsonpath='{.metadata.uid}'; }
node=$(node_id)
identity=$(uid)
[[ -n "$node" && "$node" == "$(<"$HOME/.kafka-ed2/node-id")" && -n "$identity" ]] || exit 1
printf 'Inventory UTC %s\nNode %s\nSystem namespace UID %s\n' \
  "$(date -u +%FT%TZ)" "$node" "$identity"
echo 'Docker mounts (type, volume name and destination)'
docker inspect --type container --format \
  '{{range .Mounts}}{{println .Type .Name .Destination}}{{end}}' kafka-ed2-control-plane

for scoped in true false; do
  types=$(k api-resources --verbs=list --namespaced="$scoped" -o name | LC_ALL=C sort -u)
  [[ -n "$types" ]] || { echo "Empty discovery result" >&2; exit 1; }
  args=()
  if [[ "$scoped" == true ]]; then args=(-A); fi
  while IFS= read -r resource; do
    printf '\nResource %s namespaced=%s\n' "$resource" "$scoped"
    k get "$resource" "${args[@]}" --no-headers \
      -o custom-columns='NAMESPACE:.metadata.namespace,NAME:.metadata.name,UID:.metadata.uid'
  done <<< "$types"
done
echo 'Persistent volume claims and reclaim policies'
k get pv -o custom-columns='NAME:.metadata.name,NAMESPACE:.spec.claimRef.namespace,CLAIM:.spec.claimRef.name,POLICY:.spec.persistentVolumeReclaimPolicy,PHASE:.status.phase'
[[ "$node" == "$(node_id)" && "$identity" == "$(uid)" ]] || {
  echo "Lab changed during inventory" >&2
  exit 1
}
echo "Inventory complete. Review ownership and storage before any cleanup."
