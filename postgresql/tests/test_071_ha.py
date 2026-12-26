import csv
import io
from pathlib import Path
import re
import subprocess
import unittest
from scripts.chronology_071 import assess

labs = Path(__file__).resolve().parents[1] / 'labs'
lab = next(labs.glob('071*.md')).read_text()
example = re.search(r'~~~csv\n(.*?)~~~', lab, re.S).group(1)


def check(old='', new=''):
    return assess(io.StringIO(example.replace(old, new)))


class ChronologyTests(unittest.TestCase):
    def test_example(self):
        self.assertEqual(check(), 'ORDERED')

    def test_fence_after_promotion(self):
        self.assertEqual(check('1010,1100', '1300,1400'), 'REVERSED')

    def test_late_authority(self):
        self.assertEqual(check('1050,1120', '1251,1252'), 'REVERSED')

    def test_early_routing(self):
        self.assertEqual(check('1400,1500', '1111,1112'), 'REVERSED')

    def test_uncertain(self):
        for high in ['1200', '1201', '1300']:
            self.assertEqual(check('1100', high), 'INCONCLUSIVE')

    def test_missing_or_duplicate(self):
        for rows in (example.splitlines()[:-1], example.splitlines() + [example.splitlines()[1]]):
            with self.assertRaises(ValueError):
                assess(io.StringIO('\n'.join(rows)))

    def test_incomplete_final_timestamp(self):
        with self.assertRaises(csv.Error):
            check('1500', '"1500')

    def test_quoted_timestamp(self):
        self.assertEqual(check('1500', '"1500"'), 'ORDERED')

    def test_member_identity(self):
        for old, new in [('excluded,A','excluded,B'), ('routed,B','routed,C'),
                         ('example,authority','other,authority')]:
            with self.assertRaises(ValueError):
                check(old, new)

    def test_invalid_bounds(self):
        for value in ['-1', '1101', 'NaN']:
            with self.assertRaises(ValueError):
                check('1010', value)

    def test_shell(self):
        block = re.search(r'~~~bash\n(.*?)~~~', lab, re.S).group(1)
        subprocess.run(['bash','-n'], input=block, text=True, check=True)

    def test_scorecard(self):
        with next((labs / 'acceptance').glob('071*.csv')).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}), 16)
        self.assertTrue(all(None not in r and r['result']=='PENDING' for r in rows))
