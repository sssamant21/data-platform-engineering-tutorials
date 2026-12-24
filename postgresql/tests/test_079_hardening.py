"""Offline certificate-file and documentation tests. No live service access."""
import csv
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

labs = Path(__file__).resolve().parents[1] / 'labs'
sql = next((labs/'sql').glob('079*.sql')).read_text()


class TrustRotation(unittest.TestCase):
    @classmethod
    def openssl(cls, *args, check=True):
        return subprocess.run(['openssl', *args], cwd=cls.root, text=True,
                              capture_output=True, check=check)

    @classmethod
    def setUpClass(cls):
        temp = tempfile.TemporaryDirectory()
        cls.addClassCleanup(temp.cleanup)
        cls.root = Path(temp.name)
        key = ['-newkey','ec','-pkeyopt','ec_paramgen_curve:P-256','-nodes']
        for ca in ('old','new'):
            cls.openssl('req','-new','-x509',*key,'-days','1','-subj','/CN='+ca,
                        '-addext','basicConstraints=critical,CA:TRUE',
                        '-keyout',ca+'.key','-out',ca+'.crt')
        (cls.root/'both.crt').write_bytes(b''.join(
            (cls.root/(ca+'.crt')).read_bytes() for ca in ('old','new')))
        (cls.root/'ext').write_text('subjectAltName=DNS:db.test\nextendedKeyUsage=serverAuth\n')
        for leaf, ca in [('first','old'),('renewed','old'),('replacement','new')]:
            cls.openssl('req','-new',*key,'-subj','/CN=db.test',
                        '-keyout',leaf+'.key','-out',leaf+'.csr')
            cls.openssl('x509','-req','-in',leaf+'.csr','-CA',ca+'.crt',
                        '-CAkey',ca+'.key','-days','1','-extfile','ext','-out',leaf+'.crt')

    def verify(self, trust, leaf, name='db.test'):
        return self.openssl('verify','-trusted',trust+'.crt','-purpose','sslserver',
                            '-verify_hostname',name,leaf+'.crt',check=False)

    def test_old_leaf(self):
        self.assertEqual(self.verify('old','first').returncode,0)

    def test_renewal(self):
        self.assertEqual(self.verify('old','renewed').returncode,0)
        self.assertNotEqual((self.root/'first.crt').read_bytes(),(self.root/'renewed.crt').read_bytes())

    def test_before_distribution(self):
        self.assertIn('unable to get local issuer',self.verify('old','replacement').stderr)

    def test_overlap(self):
        for leaf in ('first','renewed','replacement'):
            self.assertEqual(self.verify('both',leaf).returncode,0)

    def test_new_leaf(self):
        self.assertEqual(self.verify('new','replacement').returncode,0)

    def test_retirement(self):
        self.assertIn('unable to get local issuer',self.verify('new','first').stderr)

    def test_hostname(self):
        self.assertIn('hostname mismatch',self.verify('new','replacement','wrong.test').stderr)


class Inspection(unittest.TestCase):
    def test_sensitive_output(self):
        for field in ('rolpassword','pg_authid','prosrc','pg_get_functiondef','primary_conninfo'):
            self.assertNotIn(field,sql.lower())

    def test_scope(self):
        for term in ('walsender','backend_start','prosecdef','acldefault','pg_has_role','pg_tablespace'):
            self.assertIn(term,sql)

    def test_shell(self):
        blocks = re.findall(r'~~~bash\n(.*?)~~~',next(labs.glob('079*.md')).read_text(),re.S)
        self.assertEqual(len(blocks),2)
        for block in blocks:
            subprocess.run(['bash','-n'],input=block,text=True,check=True)

    def test_gates(self):
        with next((labs/'acceptance').glob('079*.csv')).open() as f:
            rows = list(csv.DictReader(f))
        self.assertEqual(len({r['gate_id'] for r in rows}),16)
        self.assertTrue(all(None not in r and r['result'] in ('PENDING','NOT VERIFIED') for r in rows))
