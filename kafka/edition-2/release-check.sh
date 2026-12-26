#!/usr/bin/env bash
# Run from kafka/edition-2 in Linux or WSL 2. No cluster mutations.
set -euo pipefail
die() { printf '%s\n' "$*" >&2; exit 1; }
bash ./workspace.sh check >/dev/null || die "Chapter 013 check failed"
lab=(kubectl --kubeconfig "$HOME/.kafka-ed2/kubeconfig" --context kind-kafka-ed2)
server=$("${lab[@]}" version -o json | jq -er '.serverVersion.gitVersion')
[[ "$server" == v1.36.1 ]] || die "Unexpected server version: $server"
arch=$("${lab[@]}" get node kafka-ed2-control-plane -o jsonpath='{.status.nodeInfo.architecture}')
case "$arch" in
  amd64|arm64) ;;
  *) die "Unreviewed node architecture: $arch" ;;
esac

check_image() {
  local repo=$1 tag=$2 expected=$3 report actual
  report=$(docker buildx imagetools inspect "$repo:$tag") || die "Cannot inspect $repo:$tag"
  actual=$(awk '$1 == "Digest:" {print $2; exit}' <<< "$report")
  [[ "$actual" == "$expected" ]] || die "Digest mismatch or missing digest: $repo:$tag ($actual)"
  awk -v target="linux/$arch" '
    $1 == "Platform:" && ($2 == target || index($2, target "/") == 1) {found=1}
    END {exit !found}
  ' <<< "$report" || die "No matching Linux platform for $repo:$tag"
  printf '%s@%s\n' "$repo" "$expected"
}

check_image quay.io/strimzi/operator 1.0.1 sha256:9c32dfe22d8602f43e8d8780706fbf65f023bcde3cef272688f35d1eead2640f
check_image quay.io/strimzi/kafka 1.0.1-kafka-4.1.2 sha256:39bce6f044fe43c62b1355b4e855866899685f316db15cd25a27f7f37fffa99f
echo "PASS: $server linux/$arch and both image indexes match"
