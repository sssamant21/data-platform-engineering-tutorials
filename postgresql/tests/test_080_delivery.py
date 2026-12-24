import csv
import io
from pathlib import Path
import re
import subprocess
import unittest
from scripts.audit_delivery_080 import compare

labs = Path(__file__).resolve().parents[1] / 'labs'
lab = next(labs.glob('080*.md')).read_text()
src, dst = re.findall(r'~~~csv\n(.*?)~~~', lab, re.S)


def run_case(receiver=dst, source=src, budget=30):
    return compare(io.StringIO(source),io.StringIO(receiver),budget)


class Delivery(unittest.TestCase):
    def test_lab_example(self):
        self.assertEqual(run_case()['late'], ['during-001'])

    def test_boundary(self):
        self.assertFalse(any(run_case(budget=32).values()))

    def test_missing(self):
        self.assertEqual(run_case(dst.rsplit('lab080',1)[0])['missing'],['during-001'])

    def test_extra(self):
        self.assertEqual(run_case(dst.replace('after-001','after-002'))['unexpected'],['after-002'])

    def test_duplicate(self):
        result = run_case(dst + dst.splitlines()[-1].replace('42Z','12Z')+'\n')
        self.assertEqual(result['duplicate'],['during-001'])
        self.assertEqual(result['late'],[])

    def test_clock(self):
        self.assertEqual(run_case(dst.replace('21Z','19Z'))['clock_conflict'],['after-001'])

    def test_run_mismatch(self):
        with self.assertRaises(ValueError):
            run_case(dst.replace('lab080','different'))

    def test_bad_source(self):
        for value in [src.split('lab080,after')[0],src+src.splitlines()[-1],
                      src.replace('10Z','24Z'),src.replace('utc','password')]:
            with self.assertRaises(ValueError):
                run_case(source=value)

    def test_invalid_budget(self):
        with self.assertRaises(ValueError):
            run_case(budget=-1)

    def test_shell(self):
        blocks=re.findall(r'~~~bash\n(.*?)~~~',lab,re.S)
        self.assertEqual(len(blocks),2)
        for block in blocks:
            subprocess.run(['bash','-n'],input=block,text=True,check=True)

    def test_inspection(self):
        sql=next((labs/'sql').glob('080*.sql')).read_text()
        self.assertIn('BEGIN READ ONLY',sql)
        self.assertIn('ORDER BY rule_number',sql)
        self.assertNotRegex(sql.lower(),r'pg_authid|rolpassword|a\.query\b')

    def test_gates(self):
        with next((labs/'acceptance').glob('080*.csv')).open() as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}),18)
        self.assertTrue(all(None not in r and r['result'] in ('PENDING','NOT VERIFIED') for r in rows))
