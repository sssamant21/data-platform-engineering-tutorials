#!/usr/bin/env bash
# Run the offline evaluator and publish only a complete result.
set -u
if (( $# != 1 )); then
    echo 'UNKNOWN usage'
    exit 2
fi
here=$(cd -- "$(dirname -- "$0")" && pwd) || { echo 'UNKNOWN path'; exit 2; }
result=$(timeout -k 1s 5s python3 "$here/lag-health.py" "$1")
rc=$?
case "$rc:$result" in
    0:OK\ *|1:REVIEW\ *|2:UNKNOWN\ *|3:BLOCKED\ *)
        if [[ $result != *$'\n'* ]]; then
            printf '%s\n' "$result"
            exit "$rc"
        fi ;;
    124:*) echo 'UNKNOWN timeout'; exit 2 ;;
esac
echo 'UNKNOWN runner'
exit 2
