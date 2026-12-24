import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/062-logical.py"))


class Logical(unittest.TestCase):
    def simulate(self, fault=""):
        restored = []
        created = []

        def command(args, **kwargs):
            tool = args[0]
            out, rc = "", 0
            self.assertNotIn("PGPASSWORD",kwargs["env"])
            if "--version" in args:
                out = tool + " (PostgreSQL) " + ("17.1" if fault=="version" else "18.1")
            elif tool == "psql":
                db = args[args.index("-d")+1].split("=")[1]
                self.assertIn("expected_db="+db,args)
                self.assertIn("expected_id="+("123" if db=="ch062_source" else "456"),args)
                self.assertTrue(Path(args[-1]).is_file())
                task = Path(args[-1]).stem
                if task=="062-empty":
                    out = "occupied" if fault=="collision" else "schema-absent"
                elif task=="062-fixture":
                    created.append(db)
                    out = "fixture-ready"
                elif db=="ch062_source":
                    out = "source-verified" if fault!="source" else "bad"
                else:
                    out = "" if db==fault else "target-verified"
            elif tool == "pg_dump":
                path = Path(args[-1])
                if "--jobs=2" in args:
                    self.assertIn("--format=directory",args)
                    path.mkdir()
                    if fault!="toc_file":
                        (path/"toc.dat").write_bytes(b"toc")
                    (path/"1.dat").write_bytes(b"rows")
                else:
                    self.assertIn("--format=custom",args)
                    path.write_bytes(b"custom")
            elif "--list" in args:
                path = Path(args[-1])
                if path.is_dir() and fault=="changed":
                    (path/"1.dat").write_bytes(b"different")
                if path.is_dir() and fault=="added":
                    (path/"2.dat").write_bytes(b"unexpected")
                out = "TABLE DATA ch062 orders ch062_owner\n"
                if fault!="sequence":
                    out += "SEQUENCE SET ch062 orders_order_id_seq ch062_owner"
            else:
                db = args[args.index("-d")+1]
                restored.append(db)
                self.assertIn("--exit-on-error",args)
                self.assertNotIn("--no-owner",args)
                self.assertNotIn("--no-acl",args)
                self.assertEqual("--single-transaction" in args, db=="service=ch062_custom")
                self.assertEqual("--jobs=2" in args, db=="service=ch062_directory")
                if fault=="parallel" and "--jobs=2" in args:
                    rc=1
            return subprocess.CompletedProcess(args,rc,out,"warning" if fault=="warning" else "")

        with tempfile.TemporaryDirectory() as tmp, patch("subprocess.run",side_effect=command), \
             patch("builtins.print"), patch.dict("os.environ",PGSERVICEFILE="services",
                 PGPASSFILE="private",PGPASSWORD="unused"):
            args = ("123","123" if fault=="same" else "456",Path(tmp))
            if fault:
                self.assertRaises(ValueError, lab["drill"],*args)
            else:
                lab["drill"](*args)
            receipts = list(Path(tmp).glob("*/verified.json"))
            self.assertEqual(len(receipts),int(not fault))
            if receipts:
                self.assertEqual(created,["ch062_source"])
                self.assertEqual(restored,["service=ch062_custom","service=ch062_directory"])
                result = json.loads(receipts[0].read_text())
                self.assertEqual(len(result["formats"]["directory"]["sha256"]),2)
                for key in ("globals_review","independent_reader","service_recovery"):
                    self.assertEqual(result[key],"pending")
            if fault in ("collision","same","version"):
                self.assertFalse(created)
            if fault in ("added","changed","toc_file"):
                self.assertEqual(restored,["service=ch062_custom"])

    def test_both(self): self.simulate()
    def test_collision(self): self.simulate("collision")
    def test_same(self): self.simulate("same")
    def test_version(self): self.simulate("version")
    def test_source(self): self.simulate("source")
    def test_warning(self): self.simulate("warning")
    def test_sequence(self): self.simulate("sequence")
    def test_toc(self): self.simulate("toc_file")
    def test_change(self): self.simulate("changed")
    def test_addition(self): self.simulate("added")
    def test_parallel_failure(self): self.simulate("parallel")
    def test_custom_probe(self): self.simulate("ch062_custom")
    def test_directory_probe(self): self.simulate("ch062_directory")
