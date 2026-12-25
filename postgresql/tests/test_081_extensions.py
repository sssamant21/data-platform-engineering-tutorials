"""Offline documentation and SQL contracts. No extension is installed."""
import csv
from pathlib import Path
import re
import subprocess
import unittest

labs = Path(__file__).resolve().parents[1] / 'labs'
run = (labs/'sql/081-lifecycle.sql').read_text()
verify = (labs/'sql/081-verify.sql').read_text()
inspect = next((labs/'sql').glob('081*inspect.sql')).read_text()
lab = next(labs.glob('081*.md')).read_text()


class ExtensionTests(unittest.TestCase):
    def test_identity(self):
        for token in ('system_identifier','inet_server_addr()', 'ch081_lab', 'isolated081',
                      'NOT pg_is_in_recovery()', 'pg_available_extension_versions'):
            self.assertLess(run.index(token), run.index('CREATE EXTENSION'))

    def test_exact_version(self):
        self.assertIn("WITH SCHEMA ext081 VERSION :'expected_version'",run)
        self.assertNotIn('IF NOT EXISTS',run)

    def test_path(self):
        for token in ("u.source=e.extversion","u.target=:'expected_version'",
                      "u.source<>u.target","u.path IS NOT NULL","u.path=:'approved_path'",
                      "e.extversion=:'source_version'"):
            self.assertLess(run.index(token),run.index('ALTER EXTENSION'))

    def test_transaction(self):
        self.assertLess(run.index('ALTER EXTENSION'), run.index(r'\ir 081-verify.sql'))
        self.assertLess(run.index(r'\ir 081-verify.sql'),run.index('COMMIT;'))
        self.assertIn('ON_ERROR_STOP on',verify)
        self.assertIn('RAISE EXCEPTION',verify)

    def test_smoke(self):
        for token in ('ext081.similarity','indisvalid','indisready','gin_trgm_ops',
                      "e.extversion=:'expected_version'"):
            self.assertIn(token,verify)

    def test_dependencies(self):
        self.assertIn("m.deptype='e'",inspect)
        self.assertIn('d.refclassid=m.classid AND d.refobjid=m.objid',inspect)
        self.assertIn('LEFT JOIN pg_available_extensions',inspect)

    def test_cleanup(self):
        self.assertNotRegex(run+inspect+verify,r'(?i)DROP EXTENSION|UPDATE pg_extension|CASCADE')

    def test_shell(self):
        blocks = re.findall(r'~~~bash\n(.*?)~~~',lab,re.S)
        self.assertEqual(len(blocks), 5)
        inspect_archive, restore = blocks[2:4]
        self.assertIn('pg_restore --list', inspect_archive)
        self.assertIn('pg_restore --schema-only', inspect_archive)
        self.assertNotIn('service=lab081_restore', inspect_archive)
        self.assertIn('pg_restore --single-transaction', restore)
        self.assertIn('081-verify.sql', restore)
        pause = lab.split(inspect_archive, 1)[1].split(restore, 1)[0]
        self.assertIn('Stop here.', pause)
        for block in blocks:
            subprocess.run(['bash','-n'],input=block,text=True,check=True)

    def test_matrix(self):
        with next((labs/'acceptance').glob('081*matrix.csv')).open() as f:
            rows = list(csv.DictReader(f))
        for row in rows:
            self.assertNotIn(None,row)
            self.assertNotIn(None,row.values())
            self.assertEqual(row['library_test'],'NOT VERIFIED')

    def test_scorecard(self):
        with next((labs/'acceptance').glob('081*scorecard.csv')).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}),15)
        self.assertTrue(all(None not in r and r['result'] in ('PENDING','NOT VERIFIED') for r in rows))
