"""Offline physical backup control flow with synthetic manifest and mocked binaries."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/043-physical-lab.py"))


class Backup(unittest.TestCase):
    def simulate(self, fault=""):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []
            row = dict(system_id="123", wal_level="replica", full_page_writes="on",
                       slots=int(fault == "slots"), role_ready=fault != "role",
                       extra_tablespaces=int(fault == "tablespace"), active_backups=0,
                       free_senders_estimate=1 if fault == "sender" else 2, database_bytes=100)
            ranges = [{"Timeline": 1, "Start-LSN": "0/FF",
                       "End-LSN": "0/F" if fault == "order" else "0/100"}]
            manifest = {"PostgreSQL-Backup-Manifest-Version": 2,
                        "System-Identifier": 456 if fault == "identity" else 123,
                        "WAL-Ranges": [] if fault == "ranges" else ranges}

            def fake(cmd, **kw):
                tool = cmd[0]
                calls.append(tool)
                path = kw["cwd"] / "base/backup_manifest"
                output = b""
                if tool == "psql":
                    output = b"1\n" + json.dumps(row).encode() + b"\n"
                elif tool == "pg_basebackup":
                    self.assertIn("--no-slot", cmd)
                    self.assertIn("-Xs", cmd)
                    self.assertNotIn("-R", cmd)
                    self.assertEqual(Path(cmd[cmd.index("-D")+1]), path.parent)
                    lab["H"]["private_write"](path, json.dumps(manifest).encode())
                else:
                    self.assertEqual(cmd, ["pg_verifybackup", str(path.parent)])
                    if fault == "changed":
                        path.write_bytes(b"{}")
                return subprocess.CompletedProcess(cmd, int(tool == fault), output,
                    b"warning" if fault == "warning" and tool == "pg_basebackup" else b"")

            guards = dict(guard=lambda r: None, check_client=lambda r,t: None,
                          admin_start=lambda r: "2" if fault == "restart" and calls else "1")
            with patch.dict(lab["H"], guards), patch.object(subprocess, "run", fake), \
                    patch("shutil.disk_usage") as usage:
                usage.return_value.free = 0 if fault == "space" else 2**32
                if fault:
                    with self.assertRaises(ValueError):
                        lab["drill"](root)
                else:
                    lab["drill"](root)
            receipts = list(root.glob("*/integrity.json"))
            self.assertEqual(len(receipts), int(not fault))
            if not fault:
                self.assertEqual(calls, ["psql", "pg_basebackup", "pg_verifybackup"])
                self.assertEqual(json.loads(receipts[0].read_text())["recovery"], "pending")
            if fault in {"role", "slots", "sender", "space", "tablespace", "restart"}:
                self.assertEqual(calls, ["psql"])

    def test_success(self): self.simulate()
    def test_slots(self): self.simulate("slots")
    def test_senders(self): self.simulate("sender")
    def test_space(self): self.simulate("space")
    def test_role(self): self.simulate("role")
    def test_tablespace(self): self.simulate("tablespace")
    def test_restart(self): self.simulate("restart")
    def test_identity(self): self.simulate("identity")
    def test_missing_ranges(self): self.simulate("ranges")
    def test_reversed_range(self): self.simulate("order")
    def test_changed_manifest(self): self.simulate("changed")
    def test_backup_failure(self): self.simulate("pg_basebackup")
    def test_verifier_failure(self): self.simulate("pg_verifybackup")
    def test_warning(self): self.simulate("warning")
