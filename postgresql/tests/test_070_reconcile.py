import csv
import io
import re
import subprocess
import unittest
from pathlib import Path
from uuid import UUID
from scripts.reconcile_070 import compare

labs = Path(__file__).resolve().parents[1] / "labs"
a, b, c = [str(UUID(int=i)) for i in (1, 2, 3)]


def run_case(rows, ids):
    ledger = io.StringIO("id,outcome\n" + "".join(f"{k},{v}\n" for k, v in rows))
    export = io.StringIO("id\n" + "".join(f"{k}\n" for k in ids))
    return compare(ledger, export)


class TestRecovery(unittest.TestCase):
    def test_complete(self):
        self.assertFalse(any(run_case([(a,'ack'), (b,'ack')], [b,a]).values()))

    def test_earlier_gap(self):
        self.assertEqual(run_case([(a,'ack'), (b,'ack')], [b])['missing_ack'], [a])

    def test_unknown(self):
        result = run_case([(a,'ack'), (b,'unknown'), (c,'unknown')], [a,b])
        self.assertEqual(result['unknown_present'], [b])
        self.assertEqual(result['unknown_absent'], [c])

    def test_unexpected(self):
        self.assertEqual(run_case([(a,'ack')], [a,c])['unexpected'], [c])

    def test_duplicates(self):
        with self.assertRaises(ValueError):
            run_case([(a,'ack'), (a,'unknown')], [a])
        with self.assertRaises(ValueError):
            run_case([(a,'ack')], [a,a])

    def test_insufficient_evidence(self):
        for rows in ([], [(a,'unknown')], [(a,'bad')], [('invalid','ack')]):
            with self.assertRaises(ValueError):
                run_case(rows, [])

    def test_truncated_ledger(self):
        with self.assertRaises(csv.Error):
            compare(io.StringIO(f'id,outcome\n{a},"ack'), io.StringIO(f'id\n{a}'))

    def test_truncated_export(self):
        with self.assertRaises(csv.Error):
            compare(io.StringIO(f'id,outcome\n{a},ack'), io.StringIO(f'id\n"{a}'))

    def test_quoted_records_without_final_newline(self):
        result = compare(io.StringIO(f'id,outcome\n"{a}","ack"'), io.StringIO(f'id\n"{a}"'))
        self.assertFalse(any(result.values()))

    def test_marker_contract(self):
        sql = (labs / 'sql/070-marker.sql').read_text()
        self.assertLess(sql.index('COMMIT;'), sql.index('pg_current_wal_flush_lsn()'))
        self.assertNotIn('ON CONFLICT', sql)
        for check in ('system_identifier', 'inet_server_addr()', 'NOT pg_is_in_recovery()'):
            self.assertLess(sql.index(check), sql.index('INSERT INTO'))

    def test_preflight(self):
        sql = (labs / 'sql/070-ha-preflight.sql').read_text()
        self.assertIn('pg_prepared_xacts', sql)
        self.assertIn('CASE WHEN NOT pg_is_in_recovery() THEN pg_current_wal_flush_lsn()', sql)
        self.assertNotIn('LIMIT 20', sql)

    def test_scorecard(self):
        with next((labs / 'acceptance').glob('070*.csv')).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}), 15)
        self.assertTrue(all(r['result']=='PENDING' and None not in r for r in rows))

    def test_commands(self):
        lab = next(labs.glob('070*.md')).read_text()
        self.assertIn('\n\\copy (SELECT', lab)
        block = re.search(r'~~~bash\n(.*?)~~~', lab, re.S).group(1)
        subprocess.run(['bash','-n'], input=block, text=True, check=True)
