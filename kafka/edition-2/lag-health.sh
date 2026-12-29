#!/usr/bin/env bash
# Run the offline evaluator and publish only a complete result.
set -u
export LC_ALL=C
valid_lag() {
    [[ $1 == 0 || $1 =~ ^[1-9][0-9]{0,18}$ ]] &&
        [[ ${#1} -lt 19 || $1 < 9223372036854775808 ]]
}
if (( $# != 1 )); then
    echo 'UNKNOWN usage'
    exit 2
fi
here=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd) || { echo 'UNKNOWN path'; exit 2; }
# Preserve trailing newlines in command substitution until framing is checked.
result=$(timeout -k 1s 5s python3 "$here/lag-health.py" "$1"; status=$?; printf .; exit "$status")
rc=$?
if (( rc == 124 )); then
    echo 'UNKNOWN timeout'
    exit 2
fi
if [[ $result != *$'\n.' ]]; then
    echo 'UNKNOWN runner'
    exit 2
fi
result=${result%$'\n.'}
if [[ $result == *$'\n'* ]]; then
    echo 'UNKNOWN runner'
    exit 2
fi
case "$rc:$result" in
    0:OK\ *|1:REVIEW\ *)
        if [[ $result =~ ^(OK|REVIEW)\ p0=([0-9]+)\ p1=([0-9]+)\ max=([0-9]+)$ ]]; then
            p0=${BASH_REMATCH[2]} p1=${BASH_REMATCH[3]} peak=${BASH_REMATCH[4]}
            if valid_lag "$p0" && valid_lag "$p1" && valid_lag "$peak" &&
                (( peak == (p0 > p1 ? p0 : p1) && rc == (peak >= 100) )); then
                printf '%s\n' "$result"
                exit "$rc"
            fi
        fi ;;
    2:UNKNOWN\ ?*|3:BLOCKED\ ?*)
        printf '%s\n' "$result"
        exit "$rc" ;;
esac
echo 'UNKNOWN runner'
exit 2
