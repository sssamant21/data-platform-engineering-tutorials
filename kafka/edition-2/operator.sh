#!/usr/bin/env bash
# Disposable Chapter 013 kind cluster only. Run from kafka/edition-2.
set -euo pipefail
umask 077
action=${1:-}
case "$action" in
  plan|verify) ;;
  install) [[ ${2:-} == kafka-ed2 ]] || { echo "Expected install kafka-ed2" >&2; exit 2; } ;;
  *) echo "Usage: bash operator.sh plan | install kafka-ed2 | verify" >&2; exit 2 ;;
esac
ns=kafka-lab
name=strimzi-cluster-operator
op='quay.io/strimzi/operator:1.0.1@sha256:9c32dfe22d8602f43e8d8780706fbf65f023bcde3cef272688f35d1eead2640f'
kafka='quay.io/strimzi/kafka:1.0.1-kafka-4.1.2@sha256:39bce6f044fe43c62b1355b4e855866899685f316db15cd25a27f7f37fffa99f'
ref=833dbbd4fc745678f11ad96ed66571704cd73cd0
lab=(kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2)
k() { "${lab[@]}" "$@"; }
die() { echo "$*" >&2; exit 1; }

verify() {
  for resource in kafkas kafkanodepools kafkatopics; do
    crd="crd/$resource.kafka.strimzi.io"
    k wait --for=condition=Established "$crd" --timeout=120s
    k get "$crd" -o json | jq -e 'any(.spec.versions[]; .name=="v1" and .served and .storage)' >/dev/null
  done
  k -n "$ns" rollout status "deployment/$name" --timeout=300s
  k -n "$ns" get "deployment/$name" -o json |
    jq -e --arg op "$op" --arg kafka "$kafka" '
      .spec.template.spec as $pod |
      .metadata.deletionTimestamp == null and
      .spec.replicas == 1 and .status.readyReplicas == 1 and
      .status.availableReplicas == 1 and .status.updatedReplicas == 1 and
      .metadata.generation != null and .status.observedGeneration == .metadata.generation and
      $pod.serviceAccountName == "strimzi-cluster-operator" and
      any($pod.containers[];
        .name == "strimzi-cluster-operator" and .image == $op and
        any(.env[]; .name=="STRIMZI_NAMESPACE" and
          .valueFrom.fieldRef.fieldPath=="metadata.namespace") and
        any(.env[]; .name=="STRIMZI_KAFKA_IMAGES" and
          (.value | split("\n") | index("4.1.2=" + $kafka)) != null))' >/dev/null
  k -n "$ns" get pods -l name="$name" -o wide
  k -n "$ns" get kafkas.kafka.strimzi.io
  echo "Operator checks passed. Inspect logs and events before proceeding."
}

if [[ "$action" == verify ]]; then
  bash ./workspace.sh check >/dev/null
  verify
  exit 0
fi
bash ./release-check.sh
existing=$(k get crd -o name)
if grep -q '\.strimzi\.io$' <<< "$existing"; then die "Existing Strimzi CRD. Stop and inspect."; fi
operators=$(k get deployments -A --field-selector "metadata.name=$name" -o name)
[[ -z "$operators" ]] || die "Existing operator"
work=$(mktemp -d)
trap 'rm -rf -- "$work"' EXIT
git clone --quiet --no-checkout --depth 1 --branch 1.0.1 \
  https://github.com/strimzi/strimzi-kafka-operator.git "$work/src"
[[ "$(git -C "$work/src" rev-parse HEAD)" == "$ref" ]] || die "Unexpected release commit"
out="$work/manifests"
mkdir "$out"
git -C "$work/src" archive "$ref:packaging/install/cluster-operator" | tar -xf - -C "$out"
deployment="$out/060-Deployment-strimzi-cluster-operator.yaml"
for binding in "$out"/*RoleBinding*.yaml; do
  sed -i -E 's/^([[:space:]]*namespace: *)myproject[[:space:]]*$/\1kafka-lab/' "$binding"
  grep -Eq '^[[:space:]]*namespace: +kafka-lab$' "$binding" || die "Unexpected binding"
done
if grep -n 'namespace: *myproject' "$out"/*.yaml; then die "Unresolved binding"; fi
sed -i -e "s|quay.io/strimzi/operator:1[.]0[.]1$|$op|" \
  -e "s|quay.io/strimzi/kafka:1[.]0[.]1-kafka-4[.]1[.]2$|$kafka|" "$deployment"
grep -Fq "image: $op" "$deployment" || die "Operator pin missing"
grep -Fq "4.1.2=$kafka" "$deployment" || die "Kafka pin missing"
grep -H -E 'namespace:|^kind:|^  name:' "$out"/*RoleBinding*.yaml
k -n "$ns" create --dry-run=server -f "$out" -o name
if [[ "$action" == plan ]]; then
  echo "Plan only. No objects persisted."
  exit 0
fi
bash ./workspace.sh check >/dev/null
k -n "$ns" create -f "$out"
verify
