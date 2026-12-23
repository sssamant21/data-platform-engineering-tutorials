"""Offline documentation and SQL contracts, without a running server."""
import csv
import re
import subprocess
import unittest
from pathlib import Path

labs = Path(__file__).resolve().parents[1] / 'labs'
lab = next(labs.glob('074*.md')).read_text()
sql = (labs / 'sql/074-check-barrier.sql').read_text()
inspect = next((labs/'sql').glob('074*inspect.sql')).read_text()
blocks = re.findall(r'~~~bash\n(.*?)~~~', lab, re.S)


class TestRegionalDR(unittest.TestCase):
    def test_shell(self):
        self.assertEqual(len(blocks), 2)
        for block in blocks:
            subprocess.run(['bash','-n'], input=block, text=True, check=True)

    def test_inputs(self):
        self.assertEqual(set(re.findall(r":'([a-z_]+)'", sql)),
                         set(re.findall(r'-v ([a-z_]+)=', blocks[1])))

    def test_identity(self):
        for name in ('system_identifier', 'inet_server_addr()', 'inet_server_port()',
                     'sender_host', 'sender_port', 'received_tli'):
            self.assertIn(name, sql.split(r'\if :ready')[0])

    def test_progress(self):
        for name in ('pg_last_wal_receive_lsn()', 'pg_last_wal_replay_lsn()', 'flushed_lsn'):
            self.assertIn(name + " >= :'barrier'::pg_lsn", sql)

    def test_snapshot(self):
        self.assertLess(sql.index(r'\if :ready'), sql.index("id = :'event_id'::uuid"))
        self.assertIn("pg_get_wal_replay_pause_state() = 'not paused'", sql)

    def test_failure(self):
        self.assertIn('ON_ERROR_STOP on', sql)
        self.assertEqual(sql.count('RAISE EXCEPTION'), 2)
        self.assertEqual(sql.count('false) AS'), 2)

    def test_read_only(self):
        self.assertNotRegex((sql+inspect).lower(), r'\b(insert|update|delete|drop|alter|pg_promote)\b')

    def test_role_guard(self):
        self.assertEqual(inspect.count('pg_current_wal_flush_lsn()'),
                         inspect.count('CASE WHEN NOT pg_is_in_recovery()'))

    def test_scorecard(self):
        with next((labs/'acceptance').glob('074*.csv')).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}), 16)
        self.assertTrue(all(None not in r and r['result'] in ('PENDING','NOT VERIFIED')
                            for r in rows))
