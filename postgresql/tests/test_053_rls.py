"""Synthetic RLS evidence and simulated psql outcomes only."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/053-rls-lab.py"))


def output(fault=""):
    rows = ["tenant_isolation"]
    for role, tenant in (("ch053_tenant_a",101), ("ch053_tenant_b",202)):
        data = dict(login=role, effective=role, tenant=tenant, active=True, visible=1)
        if tenant == 202:
            data.update({"wrong_mapping":{"tenant":101}, "privileged":{"effective":"lab_admin"},
                         "inactive":{"active":False}, "empty":{"visible":0},
                         "extra":{"visible":2}, "boolean":{"visible":True}}.get(fault, {}))
        rows.append(json.dumps(data))
    rows.extend(["unmapped-ok","owner-forced","seeds-intact","rollback-ok"])
    if fault in rows:
        rows.remove(fault)
    if fault == "repeated":
        rows[2] = rows[1]
    if fault == "unexpected_policy":
        rows.insert(0, "other_policy")
    return ("\n".join(rows)+"\n").encode()


class Evidence(unittest.TestCase):
    def reject(self, fault):
        self.assertRaises(ValueError, lab["validate"], output(fault))

    def test_policy(self): self.reject("tenant_isolation")
    def test_extra_policy(self): self.reject("unexpected_policy")
    def test_mapping(self): self.reject("wrong_mapping")
    def test_admin_context(self): self.reject("privileged")
    def test_inactive(self): self.reject("inactive")
    def test_no_rows(self): self.reject("empty")
    def test_extra_row(self): self.reject("extra")
    def test_boolean_count(self): self.reject("boolean")
    def test_tenant_repeated(self): self.reject("repeated")
    def test_unmapped(self): self.reject("unmapped-ok")
    def test_owner(self): self.reject("owner-forced")
    def test_original_rows(self): self.reject("seeds-intact")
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
                for key in ("independent_login","pool_reuse"):
                    self.assertEqual(json.loads(receipts[0].read_text())[key], "pending")

    def test_success(self): self.simulate()
    def test_collision(self): self.simulate("collision")
    def test_sql_error(self): self.simulate("sql")
    def test_diagnostics(self): self.simulate("warning")
    def test_missing_verification(self): self.simulate("seeds-intact")
    def test_independent_check(self): self.simulate("leftover")

