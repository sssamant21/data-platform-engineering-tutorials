#!/usr/bin/env bash
# Read-only inventory for the single-Pod, single-volume Chapter 016 lab.
set -euo pipefail
bash ./workspace.sh check >/dev/null
k() {
  kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2 \
    --namespace kafka-lab --request-timeout=20s get "$@" -o json |
    jq -se 'if length==1 then .[0] else error("Expected one response") end'
}
pod_identity() {
  k pods -l 'strimzi.io/cluster=sre-kafka,strimzi.io/pool-name=dual' |
    jq -ce 'def present: type=="string" and test("\\S");
      if (.items|length)!=1 then error("Expected one Pod") else .items[0] end |
      [.spec.volumes[] | select(.persistentVolumeClaim!=null)] as $v |
      [.spec.containers[] | select(.name=="kafka")] as $c |
      [$c[0].volumeMounts[]? | select(.name==$v[0].name)] as $m |
      if .kind!="Pod" or .metadata.namespace!="kafka-lab" or .metadata.deletionTimestamp or
         .metadata.labels["strimzi.io/cluster"]!="sre-kafka" or .metadata.labels["strimzi.io/pool-name"]!="dual" or
         ($v|length)!=1 or ($c|length)!=1 or ($m|length)!=1 or
         ([.metadata.name,.metadata.uid,$v[0].name,$v[0].persistentVolumeClaim.claimName,
           $m[0].mountPath] | all(.[]; present) | not)
      then error("Expected stable lab Pod with one Kafka-mounted claim")
      else {pod:.metadata.name,uid:.metadata.uid,worker:.spec.nodeName,
            mount:$m[0].mountPath,claim:$v[0].persistentVolumeClaim.claimName} end'
}
pod=$(pod_identity)
claim=$(jq -er '.claim' <<< "$pod")
pvc_identity() {
  k "pvc/$claim" | jq -ce --arg name "$claim" '
    if .kind!="PersistentVolumeClaim" or .metadata.namespace!="kafka-lab" or .metadata.name!=$name or
       .metadata.deletionTimestamp or .status.phase!="Bound" or
       ([.metadata.uid,.spec.volumeName,.spec.storageClassName,.status.capacity.storage] | all(.[]; type=="string" and test("\\S")) | not)
    then error("Verify PVC identity and binding")
    else {claim:.metadata.name,uid:.metadata.uid,pv:.spec.volumeName,
          storageClass:.spec.storageClassName,capacity:.status.capacity.storage} end'
}
pvc=$(pvc_identity)
pv=$(jq -er '.pv' <<< "$pvc")
volume_identity() {
  k "pv/$pv" | jq -ceS --argjson pvc "$pvc" '
    if .kind!="PersistentVolume" or .metadata.name!=$pvc.pv or .metadata.deletionTimestamp or
       (.metadata.uid|type!="string" or (test("\\S")|not)) or
       (.spec.persistentVolumeReclaimPolicy|IN("Retain","Delete","Recycle")|not) or
       .spec.storageClassName!=$pvc.storageClass or
       .status.phase!="Bound" or .spec.claimRef.namespace!="kafka-lab" or
       .spec.claimRef.name!=$pvc.claim or .spec.claimRef.uid!=$pvc.uid
    then error("PV does not confirm this claim or its policy")
    else {pv:.metadata.name,uid:.metadata.uid,policy:.spec.persistentVolumeReclaimPolicy,
          driver:.spec.csi.driver,nodeAffinity:.spec.nodeAffinity} end'
}
volume=$(volume_identity)
again=$(pvc_identity)
last=$(pod_identity)
final_volume=$(volume_identity)
if [[ "$again" != "$pvc" || "$last" != "$pod" || "$volume" != "$final_volume" ]]; then
  echo "Inventory changed during collection. Repeat the checks." >&2
  exit 1
fi
jq -n --argjson pod "$pod" --argjson pvc "$pvc" --argjson volume "$volume" \
  '{pod:$pod,pvc:$pvc,volume:$volume}'
