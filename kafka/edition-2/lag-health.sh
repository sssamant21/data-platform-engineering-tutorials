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
# Bash cannot store NUL bytes. Turn each into a newline before capture so
# even a hidden byte at the end invalidates the single-line protocol.
result=$(
    timeout -k 1s 5s python3 "$here/lag-health.py" "$1" | tr '\000' '\n'
    statuses=("${PIPESTATUS[@]}")
    (( statuses[1] == 0 )) || exit 125
    printf .
    exit "${statuses[0]}"
)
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
    2:UNKNOWN\ usage|2:UNKNOWN\ schema|2:UNKNOWN\ case|2:UNKNOWN\ cluster|\
    2:UNKNOWN\ resource|2:UNKNOWN\ timing|2:UNKNOWN\ deadline|2:UNKNOWN\ stale|\
    2:UNKNOWN\ partitions|2:UNKNOWN\ offsets|2:UNKNOWN\ input|3:BLOCKED\ action)
        printf '%s\n' "$result"
        exit "$rc" ;;
esac
echo 'UNKNOWN runner'
exit 2
