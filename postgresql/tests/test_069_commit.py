import csv
from pathlib import Path
import re
import subprocess
import unittest
from scripts.commit_latency_069 import summarize

labs = Path(__file__).resolve().parents[1] / 'labs'
probe = (labs / 'sql/069-commit-probe.sql').read_text()
lab = next(labs.glob('069*.md')).read_text()


class CommitTests(unittest.TestCase):
    def test_nearest_rank(self):
        self.assertEqual(summarize(range(100, 0, -1)), dict(
            sample_count=100, p50_commit_ms=50, p95_commit_ms=95, p99_commit_ms=99))

    def test_fractional_ranks(self):
        self.assertEqual(summarize([6, 1, 2])['p50_commit_ms'], 2)
        self.assertEqual(summarize(range(1, 22))['p95_commit_ms'], 20)

    def test_bad_samples(self):
        for samples in ([], [-1], ['nan'], ['inf'], ['WARNING']):
            with self.assertRaises(ValueError):
                summarize(samples)

    def test_wait(self):
        sql = next((labs / 'sql').glob('069*inspect.sql')).read_text()
        self.assertIn("wait_event_type='IPC' AND wait_event='SyncRep'", sql)

    def test_transaction(self):
        steps = ['expected_id', 'expected_ip', 'expected_port', 'isolated069',
                 'BEGIN;', 'SET LOCAL synchronous_commit', 'gen_random_uuid()',
                 'INSERT INTO', r'\timing on', 'COMMIT;', r'\timing off']
        positions = [probe.index(s) for s in steps]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(probe.count('INSERT INTO'), 1)

    def test_limits(self):
        self.assertIn('statement_timeout', probe)
        self.assertIn('NOT pg_is_in_recovery()', probe)
        self.assertNotIn('ALTER SYSTEM', probe)
        self.assertNotIn('ALTER SYSTEM SET', lab)

    def test_scorecard(self):
        with next((labs / 'monitoring').glob('069*.csv')).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len(rows), 9)
        for row in rows:
            self.assertNotIn(None, row)
            self.assertNotIn(None, row.values())
            self.assertEqual(row['pass_fail'], 'PENDING')
        self.assertEqual({int(r['available_standbys']) for r in rows
                          if r['standby_policy'] == 'ANY 2'}, {1, 2})

    def test_shell(self):
        blocks = re.findall(r'~~~bash\n(.*?)~~~', lab, re.S)
        self.assertEqual(len(blocks), 2)
        for block in blocks:
            subprocess.run(['bash', '-n'], input=block, text=True, check=True)
