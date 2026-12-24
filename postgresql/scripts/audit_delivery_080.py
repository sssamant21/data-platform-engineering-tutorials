"""Reconcile synthetic probe IDs for one drill. Never print raw log records."""
import argparse
import csv
import re
from datetime import datetime
from collections import Counter


def records(stream):
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != ['run_id', 'event_id', 'utc']:
        raise ValueError('Unexpected CSV header')
    for row in reader:
        if len(row) != 3 or not re.fullmatch(r'[A-Za-z0-9_-]{1,48}', row[0]):
            raise ValueError('Invalid record or run ID')
        run, key, stamp = row
        if not re.fullmatch(r'(before|during|after)-[0-9]{3,8}', key):
            raise ValueError('Expected synthetic event ID')
        if not re.fullmatch(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9]{2}:[0-9]{2}:[0-9]{2}Z', stamp):
            raise ValueError('Expected UTC seconds')
        yield run, key, datetime.strptime(stamp, '%Y-%m-%dT%H:%M:%SZ')


def compare(source, receiver, budget):
    if type(budget) is not int or budget < 0:
        raise ValueError('Expected nonnegative integer seconds')
    runs, expected, earliest, counts = set(), {}, {}, Counter()
    for run, key, stamp in records(source):
        runs.add(run)
        if key in expected:
            raise ValueError('Duplicate source ID')
        expected[key] = stamp
    stages = [[t for key,t in expected.items() if key.startswith(stage+'-')]
              for stage in ('before','during','after')]
    if not all(stages) or any(max(a) >= min(b) for a,b in zip(stages, stages[1:])):
        raise ValueError('Missing or overlapping source stages')
    for run, key, stamp in records(receiver):
        runs.add(run)
        counts[key] += 1
        earliest[key] = min(stamp, earliest.get(key,stamp))
    if len(runs) != 1:
        raise ValueError('Mixed assessment runs')
    delay = {k:(earliest[k]-expected[k]).total_seconds()
             for k in expected.keys() & earliest.keys()}
    return dict(missing=sorted(expected.keys()-earliest.keys()),
                unexpected=sorted(earliest.keys()-expected.keys()),
                duplicate=sorted(k for k,n in counts.items() if n>1),
                clock_conflict=sorted(k for k,s in delay.items() if s<0),
                late=sorted(k for k,s in delay.items() if s>budget))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source')
    parser.add_argument('receiver')
    parser.add_argument('budget_seconds',type=int)
    args = parser.parse_args()
    try:
        with open(args.source,newline='') as src, open(args.receiver,newline='') as dst:
            result = compare(src,dst,args.budget_seconds)
    except (OSError, ValueError, csv.Error):
        parser.error('Check files, run IDs, UTC timestamps, stage order and budget')
    for name, keys in result.items():
        print(name, len(keys), *keys)
    raise SystemExit(1 if any(result.values()) else 0)
