import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/061-restore-drill.py"))


class Drill(unittest.TestCase):
    def simulate(self, fault=""):
        calls = []

        def command(args, env, **kwargs):
            calls.append(args)
            tool = args[0]
            out = ""
            if "--version" in args:
                out = tool+" (PostgreSQL) "+("17.2" if fault=="version" else "18.1")
            elif tool == "psql":
                target = "service=ch061_target" in args
                self.assertIn("ON_ERROR_STOP=1", args)
                self.assertIn("system_identifier::text=", args[-5])
                statement = args[-3]
                if statement == "SELECT 1":
                    out = "1\n0" if fault=="collision" else "1\n1"
                elif "json_build_object" in statement:
                    rows = [[1,"before-test"],[2,"verified-test"]]
                    if not target and any(c[0]=="pg_dump" and "-Fc" in c for c in calls):
                        if fault!="source": rows.append([3,"after-test"])
                    if target and fault=="later": rows.append([3,"after-test"])
                    if target and fault=="value": rows[0][1]="wrong"
                    columns = [["id","integer",True],["note","text",fault!="nullable"]]
                    out = "1\n"+json.dumps(dict(rows=rows,columns=columns,pk=fault!="pk"))
            elif tool == "pg_dump":
                Path(args[-1]).write_bytes(b"fixture")
            elif "--list" in args:
                out = "" if fault=="toc" else "1; 0 2 TABLE DATA ch061 probe ch061_owner"
                if fault=="changed": Path(args[-1]).write_bytes(b"altered")
            else:
                self.assertIn("--single-transaction",args)
                self.assertIn("--exit-on-error",args)
                self.assertIn("service=ch061_target",args)
            rc = int(fault=="restore" and "--single-transaction" in args)
            return subprocess.CompletedProcess(args,rc,out,"warning" if fault=="warning" else "")

        with tempfile.TemporaryDirectory() as tmp, patch("subprocess.run",side_effect=command), \
             patch("secrets.token_hex",return_value="test"), patch("builtins.print"), \
             patch.dict("os.environ",PGSERVICEFILE="/private/services",PGPASSFILE="/private/pass"):
            args = ("123","123" if fault=="same" else "456",Path(tmp))
            if fault:
                self.assertRaises(ValueError,lab["drill"],*args)
            else:
                lab["drill"](*args)
            receipts = list(Path(tmp).glob("*/verified.json"))
            self.assertEqual(len(receipts),int(not fault))
            if receipts:
                result=json.loads(receipts[0].read_text())
                for key in ("service_rto","recovery_point_gap","physical_pitr"):
                    self.assertEqual(result[key],"pending")
            if fault in ("same","collision","changed","toc","source"):
                self.assertFalse(any("--single-transaction" in c for c in calls))

    def test_success(self): self.simulate()
    def test_same_cluster(self): self.simulate("same")
    def test_collision(self): self.simulate("collision")
    def test_wrong_client(self): self.simulate("version")
    def test_diagnostic(self): self.simulate("warning")
    def test_changed_archive(self): self.simulate("changed")
    def test_missing_data(self): self.simulate("toc")
    def test_missing_after_marker(self): self.simulate("source")
    def test_restore_error(self): self.simulate("restore")
    def test_same_count_wrong_value(self): self.simulate("value")
    def test_late_write_restored(self): self.simulate("later")
    def test_missing_pk(self): self.simulate("pk")
    def test_nullable(self): self.simulate("nullable")
    def test_invalid_id(self): self.assertRaises(ValueError,lab["check_ids"],"1x","2")
