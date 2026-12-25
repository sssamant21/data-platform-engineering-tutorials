"""Synthetic evidence and stubbed psql tests. No real role operations."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/051-role-lab.py"))


def output(fault=""):
    rows = ["matrix-ok"]
    for role in ("ch051_reader", "ch051_writer"):
        data = {"member":role, "group":role+"_group", "inherit":True, "set":False, "admin":False}
        if fault in data:
            data[fault] = not data[fault]
        rows.append(json.dumps(data))
    defaults = dict(creator="ch051_owner", schema="ch051", kind="r",
                    grants=[["ch051_reader_group","SELECT",False,"ch051_owner"]] +
                    [["ch051_writer_group",op,False,"ch051_owner"]
                     for op in ("DELETE","INSERT","SELECT","UPDATE")])
    if fault in defaults:
        defaults[fault] = "unexpected"
    rows.extend([json.dumps(defaults), "reader-ok", "writer-ok", "rollback-ok"])
    if fault in rows:
        rows.remove(fault)
    return ("\n".join(rows)+"\n").encode()


class Evidence(unittest.TestCase):
    def reject(self, fault):
        self.assertRaises(ValueError, lab["validate"], output(fault))

    def test_default_privilege_drift(self):
        for old, new in [(b'ch051_reader_group', b'other_ch051_reader_group'),
                         (b'SELECT', b'INSERT'), (b'false', b'true'),
                         (b'UPDATE', b'TRUNCATE')]:
            lines = output().splitlines()
            lines[3] = lines[3].replace(old, new)
            self.assertRaises(ValueError, lab["validate"], b"\n".join(lines))

    def test_matrix(self): self.reject("matrix-ok")
    def test_member(self): self.reject("member")
    def test_group(self): self.reject("group")
    def test_inherit(self): self.reject("inherit")
    def test_set(self): self.reject("set")
    def test_admin(self): self.reject("admin")
    def test_creator(self): self.reject("creator")
    def test_schema(self): self.reject("schema")
    def test_kind(self): self.reject("kind")
    def test_grants(self): self.reject("grants")
    def test_reader(self): self.reject("reader-ok")
    def test_writer(self): self.reject("writer-ok")
    def test_rollback(self): self.reject("rollback-ok")


class Runner(unittest.TestCase):
    def simulate(self, fault=""):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            clean = iter(["f" if fault == "collision" else "t",
                          "f" if fault == "leftover" else "t"])
            guards = dict(guard=lambda r: None, check_client=lambda r: None,
                          admin_start=lambda r: "1.2", admin_value=lambda *args: next(clean))
            response = subprocess.CompletedProcess([], int(fault == "sql"), output(fault),
                                                   b"warning" if fault == "warning" else b"")
            with patch.dict(lab["H"], guards), patch("builtins.print"), \
                    patch("subprocess.run", return_value=response) as call:
                if fault:
                    self.assertRaises(ValueError, lab["drill"], root)
                else:
                    lab["drill"](root)
            self.assertEqual(call.call_count, int(fault != "collision"))
            if call.called:
                cmd = call.call_args.args[0]
                self.assertIn("ON_ERROR_STOP=1", cmd)
                self.assertIn("started=1.2", cmd)
                self.assertEqual(cmd[-1], str(lab["SQL"]))
            receipts = list(root.glob("*/verified.json"))
            self.assertEqual(len(receipts), int(not fault))
            if receipts:
                self.assertEqual(json.loads(receipts[0].read_text())["independent_login"], "pending")

    def test_success(self): self.simulate()
    def test_collision(self): self.simulate("collision")
    def test_sql_error(self): self.simulate("sql")
    def test_diagnostics(self): self.simulate("warning")
    def test_missing_verification(self): self.simulate("reader-ok")
    def test_independent_check(self): self.simulate("leftover")
