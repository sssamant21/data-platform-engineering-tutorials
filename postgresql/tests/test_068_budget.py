import csv
import subprocess
import re
import unittest
from pathlib import Path
from scripts.wal_budget_068 import estimate

labs = Path(__file__).resolve().parents[1] / 'labs'


def scenario(**kwargs):
    data = dict(start=0, end=10, seconds=2, reset_before='a', reset_after='a',
                outage=60, safe_bytes=100, free_bytes=150, reserve=50, disk_growth=2)
    return estimate(**{**data, **kwargs})


class BudgetTests(unittest.TestCase):
    def test_worksheet(self):
        with next((labs / 'monitoring').glob('068*.csv')).open() as f:
            row = next(csv.DictReader(f))
        self.assertNotIn(None, row)
        result = estimate(*[int(row[k]) if 'reset' not in k else row[k] for k in
            'wal_start_bytes wal_end_bytes elapsed_seconds stats_reset_before stats_reset_after outage_seconds safe_wal_size_bytes free_disk_bytes reserve_bytes disk_growth_bytes_per_second'.split()])
        for field, value in result.items():
            self.assertEqual(value, int(row[field]))

    def test_reset(self):
        with self.assertRaises(ValueError):
            scenario(reset_after='b')

    def test_bad_samples(self):
        for case in [dict(start=11), dict(seconds=0), dict(end=float('nan'))]:
            with self.assertRaises(ValueError):
                scenario(**case)

    def test_unknown_slot_budget(self):
        self.assertIsNone(scenario(safe_bytes=None)['slot_seconds'])

    def test_idle(self):
        result = scenario(end=0, disk_growth=0)
        self.assertIsNone(result['slot_seconds'])
        self.assertIsNone(result['disk_seconds'])

    def test_exhausted(self):
        result = scenario(end=0, safe_bytes=0, free_bytes=30, disk_growth=0)
        self.assertEqual((result['slot_seconds'], result['disk_seconds']), (0, 0))

    def test_cleanup_contract(self):
        sql = (labs / 'sql/068-slot-probe.sql').read_text()
        self.assertIn("pg_create_physical_replication_slot(:'probe', true, true)", sql)
        self.assertIn('ROLLBACK;', sql)
        self.assertNotRegex(sql.lower(), 'pg_drop_replication_slot|drop table|if not exists|commit;')

    def test_commands(self):
        blocks = re.findall(r'~~~bash\n(.*?)~~~', next(labs.glob('068*.md')).read_text(), re.S)
        self.assertEqual(len(blocks), 3)
        for block in blocks:
            subprocess.run(['bash', '-n'], input=block, text=True, check=True)
