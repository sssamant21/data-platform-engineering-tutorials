import csv
import re
import subprocess
import unittest
from pathlib import Path
from scripts.zone_073 import model

labs = Path(__file__).resolve().parents[1] / "labs"


class ZoneTests(unittest.TestCase):
    def test_balanced(self):
        self.assertEqual({r['live_voters'] for r in model()}, {2})
        self.assertTrue(all(r['majority_possible'] for r in model()))

    def test_primary_loss(self):
        self.assertEqual({r['hypothetical_writer'] for r in model()
                          if r['replacement_needed']}, {'B', 'C'})

    def test_distinct_nodes(self):
        for r in model():
            self.assertEqual({r['lost_zone'], r['hypothetical_writer'], r['follower']},
                             set('ABC'))

    def test_one_remote(self):
        self.assertTrue(all(r['remote_count_possible'] for r in model()))

    def test_two_remotes(self):
        self.assertFalse(any(r['remote_count_possible'] for r in model(required=2)))

    def test_correlated_loss(self):
        self.assertEqual({r['lost_zone'] for r in model('AAB')
                          if not r['majority_possible']}, {'A'})

    def test_voters_independent_of_replication(self):
        row = next(r for r in model('BBB') if r['lost_zone'] == 'B')
        self.assertEqual(row['live_voters'], 0)
        self.assertTrue(row['remote_count_possible'])

    def test_bad_inputs(self):
        for args in [('AB',1), ('ABD',1), ('ABC',0), ('ABC',True), ('ABC',3)]:
            with self.assertRaises(ValueError):
                model(*args)

    def test_lab_blocks(self):
        lab = next(labs.glob('073*.md')).read_text()
        blocks = re.findall(r'~~~bash\n(.*?)~~~', lab, re.S)
        self.assertEqual(len(blocks), 2)
        for block in blocks:
            subprocess.run(['bash','-n'],input=block,text=True,check=True)

    def test_scorecard(self):
        with next((labs/'acceptance').glob('073*.csv')).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}),17)
        self.assertTrue(all(None not in r and r['result'] in ('PENDING','NOT VERIFIED')
                            for r in rows))
