"""Offline fixture contracts only. Real authorization requires PostgreSQL 18."""
from pathlib import Path
import csv
import re
import subprocess
import unittest

labs = Path(__file__).resolve().parents[1] / 'labs'
fixture = (labs/'sql/076-security-role-fixture.sql').read_text()
checks = (labs/'sql/076-security-login-tests.sql').read_text()
audit = (labs/'sql/076-security-roles-and-privileges-inspect.sql').read_text()
lab = next(labs.glob('076*.md')).read_text()


class Roles(unittest.TestCase):
    def test_extra_privileges(self):
        self.assertIn('CREATE,TEMP,CONNECT WITH GRANT OPTION', checks)
        self.assertIn("current_user='ch076_monitor_login' AND has_schema_privilege(current_user,'app','USAGE')", checks)
        self.assertIn('admin_option OR set_option OR NOT inherit_option', checks)

    def test_preflight(self):
        for term in ('system_identifier', 'ch076_lab', 'server_version_num', 'disposable076'):
            self.assertLess(fixture.index(term), fixture.index('CREATE ROLE'))
        self.assertNotIn('CREATE DATABASE',fixture)

    def test_memberships(self):
        self.assertEqual(fixture.count('LOGIN INHERIT;'),3)
        self.assertEqual(fixture.count('WITH SET FALSE;'),3)
        self.assertNotIn('ADMIN TRUE',fixture)

    def test_owner_controls(self):
        steps = ['SET LOCAL ROLE', 'CREATE TABLE app.orders', 'ALTER DEFAULT PRIVILEGES',
                 'CREATE TABLE app.future_orders', 'RESET ROLE', 'CREATE TABLE app.other_creator']
        positions = [fixture.index(s) for s in steps]
        self.assertEqual(positions,sorted(positions))
        self.assertNotIn('ALL TABLES IN SCHEMA',fixture)

    def test_sequences(self):
        self.assertIn('GENERATED ALWAYS AS IDENTITY',fixture)
        self.assertIn("DEFAULT nextval('app.future_id'",fixture)
        self.assertNotIn('ALL SEQUENCES IN SCHEMA', fixture)
        self.assertIn('orders_id_seq',checks)

    def test_login(self):
        for term in ('session_user=current_user','expected_login','expected_ip','expected_port'):
            self.assertLess(checks.index(term),checks.index('DO $verify$'))

    def test_denial(self):
        self.assertIn('WHEN insufficient_privilege THEN',checks)
        self.assertIn("RAISE EXCEPTION 'Unexpected success",checks)
        self.assertNotIn('WHEN OTHERS',checks)
        self.assertNotIn('COMMIT;',checks)

    def test_audit(self):
        for term in ('m.set_option','m.admin_option','m.inherit_option',
                     'has_sequence_privilege','pg_default_acl','pg_has_role'):
            self.assertIn(term,audit)

    def test_revocation(self):
        self.assertLess(lab.index('REVOKE SELECT'),lab.index('GRANT SELECT'))

    def test_shell(self):
        blocks = re.findall(r'~~~bash\n(.*?)~~~', lab, re.S)
        self.assertEqual(len(blocks),2)
        for block in blocks:
            subprocess.run(['bash','-n'],input=block,text=True,check=True)

    def test_scorecard(self):
        with next((labs/'acceptance').glob('076*.csv')).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}),14)
        self.assertTrue(all(None not in r and r['result']=='PENDING' for r in rows))
