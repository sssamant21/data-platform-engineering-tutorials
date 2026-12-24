import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/054-audit-lab.py"))


class Audit(unittest.TestCase):
    def simulate(self, fault=""):
        data = dict(login="lab_admin", database="ops_lab", pid=83, at="2026-12-23",
                    application="chapter054-abc", version="18.1",
                    settings=[dict(name=n) for n in ("log_statement", "log_destination",
                              "logging_collector", "log_connections", "shared_preload_libraries")])
        if fault in data:
            data[fault] = [] if fault == "settings" else "unexpected"
        lines = [json.dumps(data), "grant-ok", "revoke-ok", "rollback-ok"]
        if fault in lines:
            lines.remove(fault)
        if fault == "extra":
            lines.append("rollback-ok")
        response = subprocess.CompletedProcess([], int(fault == "sql"),
                  "\n".join(lines).encode(), b"warning" if fault == "warning" else b"")
        clean = iter(["f" if fault == "collision" else "t", "f" if fault == "leftover" else "t"])
        guards = dict(guard=lambda r: None, check_client=lambda r: None,
                      admin_start=lambda r: "1.2", admin_value=lambda *args: next(clean))
        with tempfile.TemporaryDirectory() as tmp, patch.dict(lab["H"], guards), \
                patch("secrets.token_hex", return_value="abc"), patch("builtins.print"), \
                patch("subprocess.run", return_value=response) as call:
            root = Path(tmp)
            if fault:
                self.assertRaises(ValueError, lab["drill"], root)
            else:
                lab["drill"](root)
            self.assertEqual(call.call_count, int(fault != "collision"))
            if call.called:
                self.assertIn("started=1.2", call.call_args.args[0])
                self.assertEqual(call.call_args.kwargs["env"]["PGAPPNAME"], "chapter054-abc")
            receipts = list(root.glob("*/generation.json"))
            self.assertEqual(len(receipts), int(not fault))
            if receipts:
                receipt = json.loads(receipts[0].read_text())
                for key in ("server_logs", "pgaudit", "central_delivery", "alerts"):
                    self.assertEqual(receipt[key], "pending")

    def test_sql_only(self): self.simulate()
    def test_collision(self): self.simulate("collision")
    def test_leftover(self): self.simulate("leftover")
    def test_warning(self): self.simulate("warning")
    def test_failure(self): self.simulate("sql")
    def test_missing_grant(self): self.simulate("grant-ok")
    def test_missing_revoke(self): self.simulate("revoke-ok")
    def test_missing_rollback(self): self.simulate("rollback-ok")
    def test_extra(self): self.simulate("extra")
    def test_settings(self): self.simulate("settings")
    def test_pid(self): self.simulate("pid")
    def test_application(self): self.simulate("application")
    def test_database(self): self.simulate("database")
    def test_login(self): self.simulate("login")
    def test_version(self): self.simulate("version")
