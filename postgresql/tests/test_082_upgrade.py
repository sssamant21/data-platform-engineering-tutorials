"""Offline path and command construction checks, without starting a server."""
import csv
from pathlib import Path
import re
import subprocess
import tempfile
import unittest
from scripts.upgrade_check_082 import plan

labs = Path(__file__).resolve().parents[1]/'labs'


class UpgradeChecks(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.ob,self.nb,self.old,self.new = [Path(temp.name)/name for name in
                                           ('old bin','new bin','old data','new data')]
        for binaries, data, major in [(self.ob,self.old,'17'),(self.nb,self.new,'18')]:
            binaries.mkdir()
            (binaries/'postgres').touch()
            (data/'global').mkdir(parents=True)
            (data/'global/pg_control').touch()
            (data/'PG_VERSION').write_text(major)
        (self.nb/'pg_upgrade').touch()

    def command(self):
        return plan(self.ob,self.nb,self.old,self.new)

    def test_check_only(self):
        argv=self.command()
        self.assertEqual(argv[:3],[str(self.nb/'pg_upgrade'),'--check','--copy'])
        self.assertFalse({'--link','--swap','--clone','--no-sync'} & set(argv))

    def test_paths_with_spaces(self):
        self.assertIn(str(self.old),self.command())

    def test_wrong_version(self):
        (self.new/'PG_VERSION').write_text('17')
        with self.assertRaises(ValueError):
            self.command()

    def test_active_marker(self):
        for directory in (self.old,self.new):
            pid=directory/'postmaster.pid'
            pid.touch()
            with self.assertRaises(ValueError):
                self.command()
            self.assertTrue(pid.exists())
            pid.unlink()

    def test_nested(self):
        with self.assertRaises(ValueError):
            plan(self.ob,self.nb,self.old,self.old/'global')

    def test_alias(self):
        alias=self.old.parent/'alias'
        alias.symlink_to(self.old,target_is_directory=True)
        with self.assertRaises(ValueError):
            plan(self.ob,self.nb,self.old,alias)

    def test_missing_control(self):
        (self.old/'global/pg_control').unlink()
        with self.assertRaises(ValueError):
            self.command()

    def test_missing_tool(self):
        (self.nb/'pg_upgrade').unlink()
        with self.assertRaises(ValueError):
            self.command()

    def test_lab_commands(self):
        lab=next(labs.glob('082*.md')).read_text()
        blocks=re.findall(r'~~~bash\n(.*?)~~~',lab,re.S)
        self.assertEqual(len(blocks),3)
        for block in blocks:
            subprocess.run(['bash','-n'],input=block,text=True,check=True)

    def test_preflight(self):
        sql=next((labs/'sql').glob('082*.sql')).read_text()
        self.assertIn('BEGIN READ ONLY',sql)
        self.assertIn('data_checksums',sql)
        self.assertNotIn('archive_command',sql)
        self.assertNotIn('subconninfo',sql)

    def test_scorecard(self):
        with next((labs/'acceptance').glob('082*scorecard.csv')).open() as f:
            rows=list(csv.DictReader(f))
        self.assertEqual(len({row['gate_id'] for row in rows}),18)
        self.assertTrue(all(None not in row and row['result'] in ('PENDING','NOT VERIFIED') for row in rows))
