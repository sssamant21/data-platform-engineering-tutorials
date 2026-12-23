"""Offline replay evidence and mocked psql sessions for the Chapter 004 topology."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/048-replay-lab.py"))
ROW = dict(identity=["standby1", "start", 1], streaming=True, pause="not paused",
           schema_clear=True, probe="match", position="1/2")


class Observation(unittest.TestCase):
    def reject(self, **changes):
        self.assertRaises(ValueError, lab["ready"], dict(ROW, **changes), ROW, "1/2", "match")

    def test_rollover(self):
        self.assertTrue(lab["ready"](ROW, ROW, "0/FFFFFFFF", "match"))

    def test_wait(self):
        self.assertFalse(lab["ready"](dict(ROW, probe="absent"), ROW, "1/3", "match"))

    def test_timeline(self): self.reject(identity=["standby1","start",2])
    def test_restart(self): self.reject(identity=["standby1","another",1])
    def test_disconnect(self): self.reject(streaming=False)
    def test_pause(self): self.reject(pause="paused")
    def test_request(self): self.reject(pause="pause requested")
    def test_missing(self): self.reject(probe="absent")
    def test_collision(self): self.reject(probe="collision")
    def test_schema(self): self.reject(schema_clear=False)
    def test_null(self): self.reject(position=None)
    def test_invalid(self): self.reject(position="1/100000000")


class Drill(unittest.TestCase):
    def simulate(self, fault=""):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []
            def fake(cmd, **kw):
                port = cmd[cmd.index("-p")+1]
                gate = cmd[cmd.index("-c")+1]
                self.assertIn("inet_server_port()="+port, gate)
                self.assertIn("system_identifier", gate)
                self.assertEqual("NOT pg_is_in_recovery()" in gate, port == "55432")
                self.assertIn("ON_ERROR_STOP=1", cmd)
                body = ""
                if "-f" in cmd:
                    name = Path(cmd[-1]).stem
                    if name in ("048-workload", "048-cleanup"):
                        self.assertEqual(port, "55432")
                        calls.append(name)
                        body = "1/2" if len(calls) == 1 or fault == "old" else "1/3"
                else:
                    row = dict(ROW, identity=[port,"start",1],
                               probe="match" if len(calls) == 1 else "absent")
                    pos = ["1/1","1/2","1/3"][len(calls)]
                    if port == "55434":
                        if fault == "paused": row["pause"] = "paused"
                        if fault == "lag" and calls: pos = "1/1"
                        if fault == "missing" and calls: row["probe"] = "absent"
                        if fault == "leftover" and len(calls) == 2: row["probe"] = "match"
                    body = pos+"\n"+json.dumps(row)
                return subprocess.CompletedProcess(cmd, int(fault == "error"), ("1\n"+body+"\n").encode(), b"")

            guards = dict(guard=lambda r: None, check_client=lambda r: None,
                          admin_start=lambda r: "123", admin_value=lambda *args: "456")
            with patch.dict(lab["H"],guards), patch("subprocess.run", fake), \
                    patch("time.sleep"), patch("builtins.print"):
                if fault:
                    self.assertRaises(ValueError, lab["drill"], root)
                else:
                    lab["drill"](root)
            self.assertEqual(bool(list(root.glob("*/verified.json"))), not fault)
            if fault in ("paused","error"): self.assertEqual(calls, [])
            elif fault in ("lag","missing"): self.assertEqual(calls, ["048-workload"])
            else: self.assertEqual(calls, ["048-workload","048-cleanup"])

    def test_both_standbys(self): self.simulate()
    def test_initial_pause(self): self.simulate("paused")
    def test_client_error(self): self.simulate("error")
    def test_lag_timeout(self): self.simulate("lag")
    def test_missing_row(self): self.simulate("missing")
    def test_stale_target(self): self.simulate("old")
    def test_cleanup_incomplete(self): self.simulate("leftover")
