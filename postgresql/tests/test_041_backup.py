"""Offline command and evidence tests. No PostgreSQL connections."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/041-backup-lab.py"))


class Drill(unittest.TestCase):
    def simulate(self, fault=""):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []
            archive = b"PGDMPmock"
            outputs = [b"1\n", b"1\n10000\n", lab["EXPECTED"], archive,
                       b"42; 0 1 TABLE DATA ch041 ch041_orders lab_admin\n",
                       b"1\n", b"", lab["EXPECTED"], lab["EXPECTED"]]

            def fake(cmd, **kw):
                n = len(calls)
                calls.append(cmd)
                data = outputs[n]
                if n == 4:
                    self.assertEqual(kw["input"], archive)
                    if fault == "changed":
                        (kw["cwd"] / "dump.stdout").write_bytes(b"bad")
                if n == 6:
                    self.assertEqual(kw["input"], archive)
                    self.assertIn("--single-transaction", cmd)
                    self.assertEqual(cmd[-1], "postgres")
                if fault == "rows" and n == 7:
                    data = data.replace(b"|0|", b"|2|")
                if fault == "index" and n == 7:
                    data = data.replace(b"|1|1|", b"|1|0|")
                if fault == "toc" and n == 4 or fault == "source" and n == 8:
                    data = b""
                if fault == "target" and n == 5:
                    data = b"0\n"
                return subprocess.CompletedProcess(cmd, int(fault == "restore" and n == 6),
                    data, b"warning" if fault == "warning" and n == 3 else b"")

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
                self.assertEqual(len(json.loads(receipts[0].read_text())["steps"]), 9)
            if fault in {"restart", "changed", "target", "warning", "toc"}:
                self.assertLess(len(calls), 7)

    def test_success(self): self.simulate()
    def test_restart(self): self.simulate("restart")
    def test_archive_change(self): self.simulate("changed")
    def test_toc(self): self.simulate("toc")
    def test_target(self): self.simulate("target")
    def test_warning(self): self.simulate("warning")
    def test_restore(self): self.simulate("restore")
    def test_rows(self): self.simulate("rows")
    def test_index(self): self.simulate("index")
    def test_source(self): self.simulate("source")
