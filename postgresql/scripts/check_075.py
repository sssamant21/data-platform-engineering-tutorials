"""Offline completeness check. Never promotes, connects or grants acceptance."""
import csv
from decimal import Decimal
from pathlib import Path
import re
import sys

TEMPLATE = Path(__file__).resolve().parents[1] / 'labs/acceptance/075-ha-dr-acceptance-scorecard.csv'
TIMED = {'C', 'D', 'E', 'E1', 'F', 'F1', 'G'}


def read(path):
    with open(path, newline='', encoding='utf-8-sig') as f:
        reader = csv.DictReader(f, strict=True)
        return reader.fieldnames, list(reader)


def check(path):
    columns, source = read(TEMPLATE)
    header, rows = read(path)
    expected = {r['gate_id']: r for r in source}
    if header != columns or set(expected) != {f'CAP{i:02}' for i in range(1, 19)}:
        raise ValueError('Wrong template or columns')
    seen, runs, issues, failures = set(), set(), [], []
    for raw in rows:
        if None in raw or None in raw.values():
            raise ValueError('Malformed row')
        row = {k: v.strip() for k, v in raw.items()}
        key = row['gate_id']
        if row['result'] == 'FAIL':
            failures.append(key + ' failed')
        if key in seen or key not in expected:
            issues.append(key + ' duplicate or unknown gate')
            continue
        seen.add(key)
        if row['mandatory'] != 'yes' or any(row[k] != expected[key][k] for k in ('phase','expected')):
            issues.append(key + ' gate definition changed')
        if row['result'] != 'PASS':
            issues.append(key + ' result ' + row['result'])
        if row['execution'] != 'LIVE':
            issues.append(key + ' live evidence missing')
        for k in ('owner','evidence','run_id','approval_ref'):
            if row[k].upper() in {'','-','TBD','N/A','NONE','PENDING','UNKNOWN'}:
                issues.append(key + ' missing ' + k)
        runs.add(row['run_id'])
        for metric in ('rpo','rto'):
            values = (row['measured_'+metric+'_seconds'], row[metric+'_limit_seconds'])
            if expected[key]['phase'] not in TIMED and not any(values):
                continue
            if not all(re.fullmatch(r'[0-9]+(?:[.][0-9]+)?', v) for v in values):
                issues.append(key + ' missing or invalid ' + metric)
            elif Decimal(values[0]) > Decimal(values[1]):
                failures.append(key + ' exceeds ' + metric)
    issues.extend('Missing ' + k for k in sorted(expected.keys() - seen))
    if len(runs) != 1:
        issues.append('Expected one assessment run')
    status = 'FAIL' if failures else 'INCOMPLETE' if issues else 'READY FOR HUMAN REVIEW'
    return status, failures + issues


if __name__ == '__main__':
    if len(sys.argv) != 2:
        sys.exit('Usage: python3 scripts/check_075.py assessment.csv')
    try:
        status, details = check(sys.argv[1])
    except (OSError, ValueError, csv.Error) as exc:
        sys.exit(f'INVALID: {exc}')
    print(status)
    for item in details:
        print(item)
    sys.exit(1 if details else 0)
