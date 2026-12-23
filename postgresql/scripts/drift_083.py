"""Compare the three lab settings for each expected endpoint/database/login."""
import csv
import re
import sys

KEY = ['node','database','login','name']
BASE = KEY + ['expected_setting','unit','expected_source','environment','owner',
              'change_ticket','apply_requirement','reason']
OBS = KEY + ['setting','unit','source','pending_restart']
MEM = {'B':1,'kB':1024,'MB':1024**2,'GB':1024**3}
TIME = {'ms':1,'s':1000,'min':60000,'h':3600000}
NAMES = {'work_mem','statement_timeout','shared_buffers'}


def normalize(name, value, unit):
    if name not in NAMES or not re.fullmatch(r'[0-9]+',value):
        raise ValueError('Unknown parameter or non-integer sample')
    if name == 'statement_timeout':
        scale = TIME.get(unit)
    elif name == 'shared_buffers' and unit in {'1kB','2kB','4kB','8kB','16kB','32kB'}:
        scale = int(unit[:-2])*1024
    else:
        scale = MEM.get(unit)
    if not scale:
        raise ValueError('Unsupported or incompatible unit')
    return int(value)*scale


def parse(stream, fields):
    reader = csv.reader(stream, strict=True)
    if next(reader, None) != fields:
        raise ValueError('Unexpected header')
    result = {}
    for values in reader:
        if len(values) != len(fields) or any(not x.strip() for x in values):
            raise ValueError('Incomplete row')
        row = dict(zip(fields,values))
        key = tuple(row[k] for k in KEY)
        if key in result or key[-1] not in NAMES:
            raise ValueError('Duplicate key or unknown setting')
        result[key] = row
    return result


def compare(baseline, observed):
    expected, actual = parse(baseline, BASE), parse(observed, OBS)
    if not expected or len({r['environment'] for r in expected.values()}) != 1:
        raise ValueError('Expected one nonempty environment')
    for scope in {key[:3] for key in expected}:
        if any(scope+(name,) not in expected for name in NAMES):
            raise ValueError('Incomplete baseline scope')
    findings = []
    for key in sorted(expected.keys() | actual.keys()):
        want, got = expected.get(key), actual.get(key)
        if want is None or got is None:
            findings.append((key, 'UNEXPECTED_SCOPE' if want is None else 'MISSING'))
            continue
        if normalize(key[-1],want['expected_setting'],want['unit']) != normalize(
                key[-1],got['setting'],got['unit']):
            findings.append((key,'VALUE'))
        if got['source'] != want['expected_source']:
            findings.append((key,'SOURCE'))
        if got['pending_restart'] not in ('t','f'):
            raise ValueError('Invalid restart flag')
        if got['pending_restart']=='t':
            findings.append((key,'PENDING_RESTART'))
    return findings


if __name__ == '__main__':
    if len(sys.argv)!=3:
        sys.exit('Usage: python3 scripts/drift_083.py baseline.csv observed.csv')
    try:
        with open(sys.argv[1],newline='') as base, open(sys.argv[2],newline='') as obs:
            issues = compare(base,obs)
    except (ValueError,OSError,csv.Error):
        print('INVALID INPUT: inspect file, header, scope, units and completeness')
        sys.exit(2)
    for identity, reason in issues:
        print(*identity,reason)
    if not issues:
        print('MATCH for supplied settings and scopes')
    sys.exit(1 if issues else 0)
