import csv
import json
from pathlib import Path
import re
import subprocess
import unittest
from scripts.replica_072 import assess, position

labs = Path(__file__).resolve().parents[1] / 'labs'
lab = next(labs.glob('072*.md')).read_text()
sample = json.loads(re.search(r'~~~json\n(.*?)~~~', lab, re.S).group(1))


def change(**values):
    return assess(**{**sample, 'after': {**sample['after'], **values}})


class StreamTests(unittest.TestCase):
    def test_example(self):
        self.assertEqual(assess(**sample), 'NO_REPLAY_PROGRESS+GROWING')

    def test_idle(self):
        self.assertEqual(change(primary='0/100',flush='0/100'), 'IDLE_ALIGNED')

    def test_absent(self):
        self.assertEqual(change(state='absent'), 'MISSING_STREAM')
        self.assertEqual(change(state='unknown'), 'UNKNOWN')

    def test_stale(self):
        self.assertEqual(assess(**{**sample,'now':126}), 'UNKNOWN')
        self.assertEqual(change(t=100), 'UNKNOWN')

    def test_discontinuity(self):
        self.assertEqual(change(stream='other'), 'UNKNOWN')
        self.assertEqual(change(replay='0/FF'), 'UNKNOWN')

    def test_bad_lsn(self):
        for v in [None,'','0/100000000','0/xyz','0/400']:
            self.assertEqual(change(replay=v), 'UNKNOWN')

    def test_boundary(self):
        self.assertEqual(position('1/0')-position('0/FFFFFFFF'), 1)

    def test_transport(self):
        self.assertEqual(change(flush='0/100'), 'NO_FLUSH_PROGRESS+GROWING')

    def test_backlog(self):
        self.assertEqual(change(replay='0/200'), 'GROWING')
        self.assertEqual(change(replay='0/300'), 'ALIGNED')
        later = dict(sample['after'],t=120,replay='0/200')
        self.assertEqual(assess(sample['after'],later,122,15), 'DRAINING')

    def test_lab(self):
        subprocess.run(['bash','-n'], input=re.search(r'~~~bash\n(.*?)~~~', lab, re.S).group(1),
                       text=True, check=True)
        with next((labs/'acceptance').glob('072*.csv')).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}), 16)
        self.assertTrue(all(None not in r and r['result']=='PENDING' for r in rows))

    def test_sql(self):
        sql = next((labs/'sql').glob('072*.sql')).read_text()
        self.assertEqual(sql.count('client_addr'), 1)
        self.assertIn("wait_event_type='IPC' AND wait_event='SyncRep'", sql)
        self.assertIn('last_msg_receipt_time', sql)
