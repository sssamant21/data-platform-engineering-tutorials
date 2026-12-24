"""Offline policy cases and Bash wrapper tests against a stub psql."""
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]
CHECK = ROOT / "scripts/046-check-evidence.py"
API = runpy.run_path(str(CHECK))
SHELL = ROOT / "labs/scripts/046-monitor.sh"


class Policy(unittest.TestCase):
    def setUp(self):
        self.now = datetime(2026, 12, 22, 12, tzinfo=timezone.utc)
        self.data = dict(system_id="123", observed="2026-12-22T11:59:00Z",
            backup=dict(system_id="123", backup_id="b1", evidence_id="log1",
                        finished="2026-12-22T10:00:00Z", completed=True, integrity=True, wal_checked=True),
            restore=dict(system_id="123", backup_id="b1", evidence_id="log2",
                         finished="2026-12-22T11:00:00Z", isolated=True, target_reached=True,
                         data_checks=True, application_checks=True))

    def evaluate(self):
        return API["evaluate"](self.data, "123", self.now)

    def test_valid(self): self.assertEqual(self.evaluate(), ([], True))

    def test_another_backup(self):
        self.data["restore"]["backup_id"] = "older"
        self.assertEqual(self.evaluate(), ([], False))

    def test_backup_boundary(self):
        self.data["backup"]["finished"] = "2026-12-21T12:00:00Z"
        self.assertIn("stale backup", self.evaluate()[0])

    def test_restore_boundary(self):
        self.data["restore"].update(backup_id="older", finished="2026-11-22T12:00:00Z")
        self.assertIn("stale restore", self.evaluate()[0])

    def test_old_feed(self):
        self.data["observed"] = "2026-12-22T11:45:00Z"
        self.assertIn("stale snapshot", self.evaluate()[0])

    def test_failed_checks(self):
        self.data["restore"]["application_checks"] = False
        self.data["backup"]["integrity"] = False
        self.assertEqual(len(self.evaluate()[0]), 2)

    def test_missing(self):
        del self.data["backup"]["wal_checked"]
        self.assertRaises(KeyError, self.evaluate)

    def test_fake_boolean(self):
        self.data["restore"]["isolated"] = "false"
        self.assertRaises(ValueError, self.evaluate)

    def test_future(self):
        self.data["observed"] = "2026-12-22T12:01:00Z"
        self.assertRaises(ValueError, self.evaluate)

    def test_wrong_system(self):
        self.data["restore"]["system_id"] = "456"
        self.assertRaises(ValueError, self.evaluate)

    def test_reversed(self):
        self.data["restore"]["finished"] = "2026-12-22T09:10:00Z"
        self.assertRaises(ValueError, self.evaluate)

    def test_duplicate_key(self):
        self.assertRaises(ValueError, json.loads, '{"a":true,"a":false}', object_pairs_hook=API["unique"])

    def test_missing_file(self):
        with tempfile.TemporaryDirectory() as folder:
            p = subprocess.run(["python3", CHECK, Path(folder)/"no-file", "--system-id", "123"],
                               capture_output=True)
            self.assertEqual(p.returncode, 2)


class Wrapper(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name)
        self.pw = self.path / "password"
        self.pw.touch(mode=0o600)
        self.stub = self.path / "psql"
        self.stub.write_text('#!/bin/bash\nprintf "%s\\n" "$@" "$PGOPTIONS" "$PGSSLMODE" "$PGHOSTADDR" "$PGSERVICE"\n')
        self.stub.chmod(0o700)
        self.env = dict(PATH=str(self.path)+":"+os.environ["PATH"], HOME=tmp.name, PGHOST=tmp.name,
                        PGDATABASE="ops_lab", PGPORT="55432", PGUSER="observer", PGPASSFILE=str(self.pw),
                        PGHOSTADDR="unexpected", PGSERVICE="unexpected", PGOPTIONS="unexpected")

    def invoke(self, **changes):
        return subprocess.run(["bash", SHELL], cwd=self.path, env=dict(self.env, **changes),
                              capture_output=True, text=True)

    def test_socket(self):
        p = self.invoke()
        self.assertEqual(p.returncode, 0, p.stderr)
        self.assertIn("default_transaction_read_only=on", p.stdout)
        self.assertIn("ON_ERROR_STOP=1", p.stdout)
        self.assertNotIn("unexpected", p.stdout)
        self.assertIn("046-monitor.sql", p.stdout)

    def test_tls(self):
        ca = self.path / "ca.crt"
        ca.touch()
        self.assertIn("verify-full", self.invoke(PGHOST="db.example", PGSSLROOTCERT=str(ca)).stdout)

    def test_no_ca(self): self.assertNotEqual(self.invoke(PGHOST="db.example").returncode, 0)
    def test_conninfo(self): self.assertNotEqual(self.invoke(PGDATABASE="host=other").returncode, 0)
    def test_bad_port(self): self.assertNotEqual(self.invoke(PGPORT="65536").returncode, 0)

    def test_permissions(self):
        self.pw.chmod(0o644)
        self.assertNotEqual(self.invoke().returncode, 0)

    def test_psql_failure(self):
        self.stub.write_text("#!/bin/bash\nexit 3\n")
        self.assertEqual(self.invoke().returncode, 3)


class Command(unittest.TestCase):
    def invoke(self, failed):
        with tempfile.TemporaryDirectory() as tmp:
            summary = Path(tmp)/"example.json"
            stamp = datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
            data = json.loads((ROOT/"labs/046-example.json").read_text())
            data["observed"] = data["backup"]["finished"] = data["restore"]["finished"] = stamp
            data["restore"]["data_checks"] = not failed
            summary.write_text(json.dumps(data))
            return subprocess.run(["python3", CHECK, summary, "--system-id", "123"],
                                  capture_output=True, text=True)

    def test_other_backup_warning(self):
        p = self.invoke(False)
        self.assertEqual(p.returncode, 0)
        self.assertIn("another backup", p.stdout)

    def test_failed_drill(self):
        p = self.invoke(True)
        self.assertEqual(p.returncode, 1)
        self.assertIn("restore failed data_checks", p.stdout)
