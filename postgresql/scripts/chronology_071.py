"""Check supplied bounds for a single replacement. Never authorizes promotion."""
import csv
import sys


def assess(stream):
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != ['run', 'event', 'node', 'earliest_ms', 'latest_ms']:
        raise ValueError("Unexpected header")
    required = {'excluded', 'authority', 'promoted', 'routed'}
    events = {}
    runs = set()
    for row in reader:
        run, event, node, lo, hi = [v.strip() for v in row]
        if not run or not node or event not in required or event in events:
            raise ValueError("Invalid identity or duplicate/unexpected event")
        runs.add(run)
        lo, hi = int(lo), int(hi)
        if not 0 <= lo <= hi:
            raise ValueError("Invalid time bounds")
        events[event] = (node, lo, hi)
    if len(runs) != 1 or events.keys() != required:
        raise ValueError("Need all four events from one replacement")
    leader = events['promoted'][0]
    if events['excluded'][0] == leader or any(
            events[k][0] != leader for k in ('authority', 'routed')):
        raise ValueError("Inconsistent member identities")
    result = 'ORDERED'
    for first, second in [('excluded', 'promoted'), ('authority', 'promoted'),
                          ('promoted', 'routed')]:
        _, lo, hi = events[first]
        _, start, end = events[second]
        if lo > end:
            return 'REVERSED'
        if hi >= start:
            result = 'INCONCLUSIVE'
    return result


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: chronology_071.py events.csv')
    try:
        with open(sys.argv[1], newline='', encoding='utf-8-sig') as stream:
            result = assess(stream)
    except (OSError, ValueError, csv.Error):
        sys.exit('Invalid chronology file, event identities or time bounds')
    print(result)
    sys.exit(0 if result == 'ORDERED' else 1)
