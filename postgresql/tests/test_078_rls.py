"""Offline SQL and lab contracts. No PostgreSQL session is opened."""
import csv
from pathlib import Path
import re
import subprocess
import unittest

labs = Path(__file__).resolve().parents[1] / 'labs'
fixture = (labs/'sql/078-rls-fixture.sql').read_text()
checks = (labs/'sql/078-tenant-tests.sql').read_text()
lab = next(labs.glob('078*.md')).read_text()


class TenantContracts(unittest.TestCase):
    def test_extra_privileges(self):
        self.assertIn("NOT has_column_privilege('app.tenant_orders','id','INSERT,UPDATE')", checks)

    def test_preflight(self):
        for word in ('system_identifier', 'disposable078', 'server_version_num', 'ch078_lab'):
            self.assertLess(fixture.index(word), fixture.index('CREATE ROLE'))
        self.assertNotIn('CREATE DATABASE', fixture)

    def test_policies(self):
        policies = re.findall(r'CREATE POLICY tenant_(\w+) ON app.tenant_orders FOR (\w+)\s+TO ch078_tenant_a,ch078_tenant_b\s+([^;]+);', fixture)
        self.assertEqual(len(policies), 4)
        for label, cmd, predicates in policies:
            self.assertEqual(label,cmd.lower())
            self.assertEqual('USING (tenant_role=current_user)' in predicates,cmd!='INSERT')
            self.assertEqual('WITH CHECK (tenant_role=current_user)' in predicates,cmd in ('INSERT','UPDATE'))

    def test_owner(self):
        steps = ['SET LOCAL ROLE ch078_owner','ENABLE ROW LEVEL','Unexpected owner baseline',
                 'FORCE ROW LEVEL','Forced owner should','GRANT SELECT','COMMIT;']
        positions = [fixture.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))
        self.assertEqual(fixture.count('DO $$'),fixture.count('END $$;'))
        self.assertEqual(fixture.count('DO $$'),3)

    def test_grant_scope(self):
        self.assertNotIn('secret_note', fixture.split('GRANT SELECT')[1])
        self.assertNotIn('GRANT USAGE ON SEQUENCE',fixture)
        self.assertNotIn('BYPASSRLS',fixture)

    def test_real_login(self):
        for word in ('session_user=current_user','expected_ip','expected_port',
                     'row_security_active','pg_has_role'):
            self.assertLess(checks.index(word),checks.index('INSERT INTO'))
        self.assertNotIn('SET ROLE',checks)

    def test_hidden_rows(self):
        for action in ('update','delete'):
            self.assertIn(':hidden_'+action+'=0',checks)
            self.assertIn(':own_'+action+'=1',checks)

    def test_savepoints(self):
        self.assertEqual(checks.count(r'\set ON_ERROR_STOP off'),3)
        for name,code in [('wrong_insert','insert_code'),('move_row','move_code'),('private_column','secret_code')]:
            section = checks.split('SAVEPOINT '+name+';')[1].split('ROLLBACK TO '+name+';')[0]
            self.assertIn('\\set '+code+' :SQLSTATE',section)
            self.assertIn(r'\set ON_ERROR_STOP on',section)
            self.assertIn(":'"+code+"'='42501'",checks)

    def test_no_persistence(self):
        self.assertNotIn('COMMIT;',checks)
        self.assertIn('ROLLBACK;',checks)
        self.assertIn('SELECT secret_note FROM app.tenant_orders LIMIT 0',checks)

    def test_shell(self):
        blocks = re.findall(r'~~~bash\n(.*?)~~~',lab,re.S)
        self.assertEqual(len(blocks),2)
        for block in blocks:
            subprocess.run(['bash','-n'], input=block, text=True, check=True)
        self.assertIn('ch078_tenant_a ch078_tenant_b',blocks[1])

    def test_scorecard(self):
        with next((labs/'acceptance').glob('078*.csv')).open() as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}),16)
        self.assertTrue(all(None not in r and r['result'] in ('PENDING','NOT VERIFIED') for r in rows))
