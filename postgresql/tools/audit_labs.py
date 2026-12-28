"""Reconcile batch evidence and count mandatory gates in the shipped CSV templates."""
from collections import Counter
import csv
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]


def evidence_ids(text):
    result = set()
    for match in re.finditer(r'^(?:\| |### (?:Chapter )?|- \*\*)(\d{3})(?:–(\d{3}))?\b', text, re.M):
        start, stop = match.groups()
        result.update(range(int(start), int(stop or start) + 1))
    return result


def gates(path):
    with path.open(encoding='utf-8-sig', newline='') as stream:
        data = csv.DictReader(stream, strict=True)
        columns = set(data.fieldnames or [])
        flags = columns & {'required', 'mandatory'}
        states = columns & {'result', 'status'}
        if len(flags) != 1 or len(states) != 1 or 'gate_id' not in columns:
            raise ValueError(f'Unrecognized gate columns in {path}')
        flag, state = flags.pop(), states.pop()
        seen = set()
        for row in data:
            if None in row or None in row.values():
                raise ValueError(f'Invalid row width in {path}')
            key = row['gate_id'].strip()
            if not key or key in seen or row[flag] not in ('yes', 'no') or not row[state].strip():
                raise ValueError(f'Invalid or duplicate gate in {path} at row {data.line_num}')
            seen.add(key)
            yield row[flag], row[state]
        if not seen:
            raise ValueError(f'Empty template {path}')


def audit():
    tracker = (ROOT / 'PROGRESS.md').read_text(encoding='utf-8')
    rows = [line.split('|')[1:-1] for line in tracker.splitlines()
            if re.match(r'^\| \[\d{3}\]', line)]
    if len(rows) != 100:
        raise ValueError('Expected 100 tracker rows')
    for start in range(1, 101, 10):
        name = f'REVIEW-{start:03}-{start+9:03}.md'
        report = (ROOT / name).read_text(encoding='utf-8')
        section = report.split('## Isolated lab execution on ', 1)[1].split('\n## ', 1)[0]
        missing = set(range(start, start + 10)) - evidence_ids(section)
        if missing:
            raise ValueError(f'{name} lacks execution references for {sorted(missing)}')
        for n in range(start, start + 10):
            row = rows[n-1]
            if (len(row) != 5 or not row[0].strip().startswith(f'[{n:03}](')
                    or name not in row[2] or not row[3].strip().startswith('Partial.')
                    or len(list((ROOT / 'labs').glob(f'{n:03}-*.md'))) != 1):
                raise ValueError(f'Review audit status and evidence for {n:03}')
    counts = Counter()
    templates = []
    for path in sorted((ROOT / 'labs' / 'acceptance').glob('*.csv')):
        with path.open(encoding='utf-8-sig', newline='') as stream:
            header = set(next(csv.reader(stream), []))
        if 'scorecard' in path.name or ('gate_id' in header and header & {'mandatory', 'required'}):
            templates.append(path)
            counts.update(gates(path))
    return len(templates), counts


if __name__ == '__main__':
    total, counts = audit()
    print(f'100 partial labs, 10 batch reports, {total} templates')
    for (flag, state), count in sorted(counts.items()):
        print(f'mandatory={flag} {state} {count}')
