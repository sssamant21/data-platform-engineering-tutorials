#!/usr/bin/env bash
# Read-only inventory for the single-Pod, single-volume Chapter 016 lab.
set -euo pipefail
bash ./workspace.sh check >/dev/null
k() {
  kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 \
    --namespace kafka-lab --request-timeout=20s get "$@" -o json
}
pod_identity() {
  k pods -l 'strimzi.io/cluster=sre-kafka,strimzi.io/pool-name=dual' |
    jq -ce 'if (.items|length)!=1 then error("Expected one Pod") else .items[0] end |
      [.spec.volumes[]?.persistentVolumeClaim.claimName | strings] as $names |
      if .metadata.deletionTimestamp or (.metadata.uid|not) or ($names|length)!=1
      then error("Expected stable Pod with one claim")
      else {pod:.metadata.name,uid:.metadata.uid,worker:.spec.nodeName,claim:$names[0]} end'
}
pod=$(pod_identity)
claim=$(jq -er '.claim | select(length>0)' <<< "$pod")
pvc_identity() {
  k "pvc/$claim" | jq -ce --arg name "$claim" '
    if .metadata.namespace!="kafka-lab" or .metadata.name!=$name or
       .metadata.deletionTimestamp or .status.phase!="Bound" or
       (.metadata.uid|not) or (.spec.volumeName|not)
    then error("Verify PVC identity and binding")
    else {claim:.metadata.name,uid:.metadata.uid,pv:.spec.volumeName,
          storageClass:.spec.storageClassName,capacity:.status.capacity.storage} end'
}
pvc=$(pvc_identity)
pv=$(jq -er '.pv | select(length>0)' <<< "$pvc")
volume=$(k "pv/$pv" | jq -ce --argjson pvc "$pvc" '
  if .metadata.name!=$pvc.pv or .metadata.deletionTimestamp or
     .status.phase!="Bound" or .spec.claimRef.namespace!="kafka-lab" or
     .spec.claimRef.name!=$pvc.claim or .spec.claimRef.uid!=$pvc.uid
  then error("PV does not confirm this claim")
  else {pv:.metadata.name,uid:.metadata.uid,policy:.spec.persistentVolumeReclaimPolicy,
        driver:.spec.csi.driver,nodeAffinity:.spec.nodeAffinity} end')
again=$(pvc_identity)
last=$(pod_identity)
if [[ "$again" != "$pvc" || "$last" != "$pod" ]]; then
  echo "Inventory changed during collection. Repeat the checks." >&2
  exit 1
fi
jq -n --argjson pod "$pod" --argjson pvc "$pvc" --argjson volume "$volume" \
  '{pod:$pod,pvc:$pvc,volume:$volume}'
