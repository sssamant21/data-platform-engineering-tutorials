"""Offline OpenSSL checks and contracts for the specific IPv4/IPv6 lab fragment."""
import csv
import ipaddress
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

labs = Path(__file__).resolve().parents[1] / 'labs'
lab = next(labs.glob('077*.md')).read_text()
fragment = next((labs/'config').glob('077*.conf')).read_text()
chapter = next((labs.parent/'chapters').glob('077*.md')).read_text()


def match(address, tls, user='ch077_app', database='ch077_lab'):
    for line in fragment.splitlines():
        if not line.strip() or line.startswith('#'):
            continue
        kind, db, role, network, method = line.split()
        if (kind in ('host','hostssl' if tls else 'hostnossl') and db == database
                and role in ('all',user) and ipaddress.ip_address(address) in ipaddress.ip_network(network)):
            return method


class Policy(unittest.TestCase):
    def test_extra_privileges(self):
        sql = (labs/'sql/077-session.sql').read_text()
        self.assertIn('CONNECT WITH GRANT OPTION', sql)
        self.assertIn('pg_auth_members WHERE member=current_user::regrole', sql)
        self.assertIn("split_part(system_user,':',1)='scram-sha-256'", sql)

    def test_consistency(self):
        self.assertIn(fragment[fragment.index('# TYPE'):].strip(), chapter)

    def test_tls(self):
        self.assertEqual(match('10.77.0.25',True),'scram-sha-256')
        self.assertEqual(match('10.77.0.25',False),'reject')

    def test_other_source_and_role(self):
        self.assertEqual(match('10.77.0.26',True),'reject')
        self.assertEqual(match('10.77.0.25',True,'other'),'reject')

    def test_v6(self):
        for tls in (False,True):
            self.assertEqual(match('2001:db8::25',tls),'reject')

    def test_scope(self):
        self.assertIsNone(match('10.77.0.25',True,database='other'))

    def test_sql(self):
        inspect = (labs/'sql/077-authentication-tls-inspect.sql').read_text()
        self.assertIn('ORDER BY rule_number NULLS LAST',inspect)
        session = (labs/'sql/077-session.sql').read_text()
        self.assertIn('pid=pg_backend_pid() AND ssl',session)

    def test_shell(self):
        blocks = re.findall(r'~~~bash\n(.*?)~~~',lab,re.S)
        self.assertEqual(len(blocks),2)
        for block in blocks:
            subprocess.run(['bash','-n'],input=block,text=True,check=True)
        self.assertIn('PGHOSTADDR=',blocks[0])
        self.assertIn('require_auth=scram-sha-256',blocks[0])
        self.assertEqual(blocks[1].count('PGPASSFILE='),3)

    def test_gates(self):
        with next((labs/'acceptance').glob('077*.csv')).open() as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}),14)
        self.assertTrue(all(None not in r and r['result']=='PENDING' for r in rows))


class Certificates(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        tmp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.cwd = tmp.name
        for name in ('lab','other'):
            cls.openssl('req','-new','-x509','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256',
                        '-nodes','-days','1','-subj','/CN='+name,'-keyout',name+'.key',
                        '-addext','basicConstraints=critical,CA:TRUE','-out',name+'.crt')
        cls.openssl('req','-new','-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256','-nodes',
                    '-subj','/CN=server','-keyout','server.key','-out','server.csr')
        Path(cls.cwd,'extensions').write_text('subjectAltName=DNS:db.example.internal\nextendedKeyUsage=serverAuth\n')
        cls.openssl('x509','-req','-in','server.csr','-CA','lab.crt','-CAkey','lab.key',
                    '-days','1','-extfile','extensions','-out','server.crt')

    @classmethod
    def openssl(cls,*args,check=True):
        return subprocess.run(['openssl',*args],cwd=cls.cwd,check=check,
                              capture_output=True,text=True)

    def verify(self,ca='lab',name='db.example.internal'):
        return self.openssl('verify','-trusted',ca+'.crt','-purpose','sslserver',
                            '-verify_hostname',name,'server.crt',check=False)

    def test_trusted(self):
        self.assertEqual(self.verify().returncode,0)

    def test_wrong_name(self):
        result=self.verify(name='wrong.invalid')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('hostname mismatch',result.stderr)

    def test_wrong_ca(self):
        result=self.verify(ca='other')
        self.assertNotEqual(result.returncode,0)
        self.assertIn('unable to get local issuer certificate',result.stderr)
