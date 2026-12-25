"""Triage two samples from one direct physical stream. Never elects a leader."""
import json
import re
import sys


def position(value):
    if not isinstance(value, str) or not re.fullmatch(r'[0-9a-fA-F]{1,8}/[0-9a-fA-F]{1,8}', value):
        raise ValueError("Missing or invalid LSN")
    high, low = value.split('/')
    lsn = (int(high, 16) << 32) + int(low, 16)
    if not lsn:
        raise ValueError("Zero is not a usable WAL position")
    return lsn


def assess(before, after, now, budget):
    if not all(isinstance(s, dict) for s in (before, after)):
        return 'UNKNOWN'
    times = [before.get('t'), after.get('t'), now, budget]
    if not all(type(t) is int for t in times) or budget <= 0:
        return 'UNKNOWN'
    start, end = times[:2]
    if not 0 <= start < end <= now or max(now-end, end-start) > budget:
        return 'UNKNOWN'
    if not isinstance(after.get('stream'), str) or not after['stream'].strip():
        return 'UNKNOWN'
    if before.get('stream') != after['stream']:
        return 'UNKNOWN'
    if after.get('state') == 'absent':
        return 'MISSING_STREAM'
    if any(s.get('state') != 'streaming' for s in (before, after)):
        return 'UNKNOWN'
    try:
        a, b = [[position(s.get(k)) for k in ('primary','flush','replay')]
                for s in (before, after)]
    except ValueError:
        return 'UNKNOWN'
    if any(x > y for x, y in zip(a, b)) or any(x != sorted(x, reverse=True) for x in (a,b)):
        return 'UNKNOWN'
    if b[0] == b[2]:
        return 'IDLE_ALIGNED' if a == b else 'ALIGNED'
    flags = []
    if b[0] > b[1] and a[1] == b[1]:
        flags.append('NO_FLUSH_PROGRESS')
    if b[1] > b[2] and a[2] == b[2]:
        flags.append('NO_REPLAY_PROGRESS')
    delta = (b[0]-b[2]) - (a[0]-a[2])
    flags.append('GROWING' if delta > 0 else 'DRAINING' if delta < 0 else 'STEADY_GAP')
    return '+'.join(flags)


if __name__ == '__main__':
    with open(sys.argv[1]) as f:
        print(assess(**json.load(f)))
