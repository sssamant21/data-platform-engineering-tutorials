import io
from pathlib import Path
import re
import subprocess
import unittest
from scripts.drift_083 import compare, normalize

labs=Path(__file__).resolve().parents[1]/'labs'
base=next((labs/'acceptance').glob('083*baseline.csv')).read_text()
sample='node,database,login,name,setting,unit,source,pending_restart\n'+''.join(
    '192.0.2.83:5432,ch083_lab,ch083_app,'+item+',configuration file,f\n'
    for item in ('work_mem,4096,kB','statement_timeout,2000,ms','shared_buffers,16384,8kB'))


def flags(obs=sample,policy=base):
    return [reason for _,reason in compare(io.StringIO(policy),io.StringIO(obs))]


class Drift(unittest.TestCase):
    def test_normalized(self):
        self.assertEqual(flags(),[])

    def test_local(self):
        self.assertEqual(flags(sample.replace('4096,kB,configuration file','7168,kB,session')),
                         ['VALUE','SOURCE'])

    def test_same_value_override(self):
        self.assertEqual(flags(sample.replace('configuration file','user',1)),['SOURCE'])

    def test_restart(self):
        self.assertEqual(flags(sample.replace(',f\n',',t\n',1)),['PENDING_RESTART'])

    def test_scope(self):
        found=flags(sample.replace('ch083_app','other'))
        self.assertEqual(found.count('MISSING'),3)
        self.assertEqual(found.count('UNEXPECTED_SCOPE'),3)

    def test_missing(self):
        self.assertEqual(flags(sample.rsplit('\n',2)[0]),['MISSING'])

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            flags(sample+sample.splitlines()[1])

    def test_invalid_units(self):
        for name,unit in [('work_mem','ms'),('statement_timeout','MB'),('unknown','s')]:
            with self.assertRaises(ValueError):
                normalize(name,'1',unit)

    def test_invalid_flag(self):
        with self.assertRaises(ValueError):
            flags(sample.replace(',f\n',',unknown\n'))

    def test_incomplete_policy(self):
        with self.assertRaises(ValueError):
            flags(policy=base.rsplit('\n',2)[0])

    def test_shell(self):
        blocks=re.findall(r'~~~bash\n(.*?)~~~',next(labs.glob('083*.md')).read_text(),re.S)
        self.assertEqual(len(blocks),2)
        for block in blocks:
            subprocess.run(['bash','-n'],input=block,text=True,check=True)

    def test_inspection(self):
        sql=next((labs/'sql').glob('083*inspect.sql')).read_text()
        self.assertIn('ORDER BY seqno',sql)
        self.assertNotIn('ALTER SYSTEM',sql)
        self.assertNotIn('SELECT d.datname,r.rolname,s.setconfig',sql)
