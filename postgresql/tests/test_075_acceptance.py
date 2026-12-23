import csv
from pathlib import Path
import tempfile
import unittest
from scripts.check_075 import TEMPLATE, check, read


class Acceptance(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / 'fixture.csv'
        self.columns, self.rows = read(TEMPLATE)
        for row in self.rows:
            row.update(result='PASS', execution='LIVE', run_id='synthetic',
                       owner='test', evidence='test/log', approval_ref='test/ref',
                       measured_rto_seconds='60', rto_limit_seconds='60',
                       measured_rpo_seconds='0', rpo_limit_seconds='0')

    def status(self):
        with self.path.open('w',newline='') as stream:
            writer = csv.DictWriter(stream, fieldnames=self.columns)
            writer.writeheader()
            writer.writerows(self.rows)
        return check(self.path)[0]

    def test_unexecuted(self):
        self.assertEqual(check(TEMPLATE)[0], 'INCOMPLETE')

    def test_boundary(self):
        self.assertEqual(self.status(), 'READY FOR HUMAN REVIEW')

    def test_rto(self):
        self.rows[3]['measured_rto_seconds']='60.001'
        self.assertEqual(self.status(), 'FAIL')

    def test_rpo(self):
        self.rows[6]['measured_rpo_seconds']='1'
        self.assertEqual(self.status(), 'FAIL')

    def test_unknown(self):
        for bad in ('', '-1', 'NaN', 'inf'):
            self.rows[6]['measured_rpo_seconds']=bad
            self.assertEqual(self.status(), 'INCOMPLETE')

    def test_failure_priority(self):
        self.rows[0]['result']='PENDING'
        self.rows[9]['result']='FAIL'
        self.assertEqual(self.status(), 'FAIL')

    def test_removed(self):
        self.rows.pop()
        self.assertEqual(self.status(), 'INCOMPLETE')

    def test_duplicate(self):
        self.rows.append(self.rows[0])
        self.assertEqual(self.status(), 'INCOMPLETE')

    def test_simulated(self):
        self.rows[4]['execution']='SIMULATED'
        self.assertEqual(self.status(), 'INCOMPLETE')

    def test_evidence(self):
        for field in ('owner','approval_ref','evidence','run_id'):
            self.rows[0][field]=''
            self.assertEqual(self.status(), 'INCOMPLETE')
            self.rows[0][field]='synthetic'

    def test_mixed_runs(self):
        self.rows[7]['run_id']='older'
        self.assertEqual(self.status(), 'INCOMPLETE')

    def test_gate_downgrade(self):
        self.rows[9]['mandatory']='no'
        self.assertEqual(self.status(), 'INCOMPLETE')
