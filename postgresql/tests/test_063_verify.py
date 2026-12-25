import hashlib
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1]/"scripts/063-verify.py"))


class Verify(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        for d in ("pg_wal","pg_tblspc"):
            (self.root/d).mkdir()
        (self.root/"PG_VERSION").write_text("18\n")
        self.manifest = {"PostgreSQL-Backup-Manifest-Version":2, "System-Identifier":123,
            "Files":[{"Path":"PG_VERSION","Checksum-Algorithm":"SHA256","Checksum":"a"*64}],
            "WAL-Ranges":[{"Timeline":1,"Start-LSN":"0/FFFF0000","End-LSN":"1/100"}]}

    def exercise(self, fault="", prior=None):
        raw=json.dumps(self.manifest).encode()
        path=self.root/"backup_manifest"
        path.write_bytes(raw)

        def command(args, **kwargs):
            if "--version" in args:
                out=b"17.1" if fault=="version" else b"18.1"
                return subprocess.CompletedProcess(args,0,b"tool (PostgreSQL) "+out,b"")
            self.assertEqual(args,["pg_verifybackup",str(self.root)])
            if fault=="race":
                path.write_bytes(b"changed")
            return subprocess.CompletedProcess(args,int(fault=="native"),b"verified",
                                                b"warning" if fault=="warning" else b"")

        with patch("shutil.which",side_effect=lambda t: None if fault==t else t), \
                patch("subprocess.run",side_effect=command):
            return lab["verify"](self.root,"123",prior)

    def reject(self, fault="", prior=None):
        self.assertRaises(ValueError,self.exercise,fault,prior)

    def test_preflight_identity_source(self):
        sql = (Path(__file__).resolve().parents[1] / "labs/sql/063-preflight.sql").read_text()
        gate = sql.split("-- Fixed disposable profile.")[1].split(r"\gset")[0]
        self.assertIn("system_identifier::text=:'expected_id'", gate)
        self.assertIn("FROM pg_control_system()", gate)

    def test_verification_only(self):
        receipt=self.exercise()
        self.assertEqual(receipt["manifest_sha256"],
                         hashlib.sha256((self.root/"backup_manifest").read_bytes()).hexdigest())
        for key in ("startup","application","pitr"):
            self.assertEqual(receipt[key],"pending")

    def test_wrong_source(self):
        self.manifest["System-Identifier"]=124
        self.reject()

    def test_missing_wal(self):
        self.manifest["WAL-Ranges"]=[]
        self.reject()

    def test_bad_lsn(self):
        self.manifest["WAL-Ranges"][0]["End-LSN"]="bad"
        self.reject()

    def test_reversed_range(self):
        self.manifest["WAL-Ranges"][0]["End-LSN"]="0/1"
        self.reject()

    def test_bad_timeline(self):
        self.manifest["WAL-Ranges"][0]["Timeline"]=0
        self.reject()

    def test_wrong_checksum_type(self):
        self.manifest["Files"][0]["Checksum-Algorithm"]="CRC32C"
        self.reject()

    def test_missing_files(self):
        self.manifest["Files"]=[]
        self.reject()

    def test_standby(self):
        (self.root/"standby.signal").touch()
        self.reject()

    def test_active(self):
        (self.root/"postmaster.pid").touch()
        self.reject()

    def test_tablespace(self):
        (self.root/"pg_tblspc"/"123").mkdir()
        self.reject()

    def test_missing_parser(self): self.reject("pg_waldump")
    def test_version(self): self.reject("version")
    def test_native_failure(self): self.reject("native")
    def test_diagnostics(self): self.reject("warning")
    def test_race(self): self.reject("race")
    def test_protected_digest(self): self.reject(prior="0"*64)
