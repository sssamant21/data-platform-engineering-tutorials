"""Mocked PostgreSQL 18 commands. No database or server required."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/042-logical-lab.py"))


class Drill(unittest.TestCase):
    def simulate(self, fault=""):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []
            archive = b"PGDMPmock"
            verified = b"1\n10000|499950.00|3333|0|1|1|2|10001\n"
            outputs = dict(preflight=b"1\n", source_db=b"", target_db=b"", fixture=b"1\n10000\n",
                           before=verified, dump=archive, toc=b"42; 0 1 TABLE DATA public ch042_orders lab_admin\n",
                           globals=b"CREATE ROLE lab_admin;\n", target=b"1\n", restore=b"",
                           restored=verified, after=verified)

            def fake(cmd, **kw):
                stage = list(outputs)[len(calls)]
                calls.append(stage)
                data = outputs[stage]
                if stage.endswith("_db"):
                    self.assertEqual(cmd[0], "createdb")
                    self.assertEqual(cmd[-2], "template0")
                if stage == "dump":
                    self.assertEqual(cmd[-1], "ch042_source")
                    self.assertNotIn("--no-owner", cmd)
                if stage == "globals":
                    self.assertIn("--no-role-passwords", cmd)
                    self.assertIn("--globals-only", cmd)
                if stage == "toc" and fault == "changed":
                    (kw["cwd"] / "dump.stdout").write_bytes(b"bad")
                if stage == "restore":
                    self.assertEqual(kw["input"], archive)
                    self.assertIn("--single-transaction", cmd)
                    self.assertEqual(cmd[-1], "ch042_restore")
                if stage == "restored":
                    if fault == "sequence":
                        data = data.replace(b"10001", b"10000")
                    if fault == "rows":
                        data = data.replace(b"|0|", b"|2|")
                    if fault == "index":
                        data = data.replace(b"|1|1|", b"|1|0|")
                if stage == fault:
                    data = b""
                return subprocess.CompletedProcess(cmd, int(stage == fault == "restore"), data,
                    b"warning" if fault == "warning" and stage == "dump" else b"")

            guards = dict(guard=lambda r: None, check_client=lambda r,t: None,
                          admin_start=lambda r: "2" if fault == "restart" and calls else "1")
            with patch.dict(lab["H"], guards), patch.object(subprocess, "run", fake):
                if fault:
                    with self.assertRaises(ValueError):
                        lab["drill"](root)
                else:
                    lab["drill"](root)
            receipts = list(root.glob("*/verified.json"))
            self.assertEqual(len(receipts), int(not fault))
            if not fault:
                self.assertEqual(len(json.loads(receipts[0].read_text())["steps"]), len(outputs))
            if fault in {"restart", "changed", "target", "warning", "toc", "globals", "preflight"}:
                self.assertNotIn("restore", calls)
            if fault == "preflight":
                self.assertEqual(calls, ["preflight"])

    def test_success(self): self.simulate()
    def test_preflight(self): self.simulate("preflight")
    def test_restart(self): self.simulate("restart")
    def test_archive_change(self): self.simulate("changed")
    def test_toc(self): self.simulate("toc")
    def test_target(self): self.simulate("target")
    def test_warning(self): self.simulate("warning")
    def test_restore(self): self.simulate("restore")
    def test_rows(self): self.simulate("rows")
    def test_index(self): self.simulate("index")
    def test_source(self): self.simulate("after")
    def test_globals(self): self.simulate("globals")
    def test_identity(self): self.simulate("sequence")
