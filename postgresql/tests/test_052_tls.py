"""Stub psql sessions and an optional real, local certificate name check."""
import json
import os
from pathlib import Path
import runpy
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

api = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/052-tls-probe.py"))
ROW = dict(major=18, database="ch052_lab", login="ch052_app", effective="ch052_app",
           address="127.0.0.1", port=55452, auth="scram-sha-256", tls=True,
           protocol="TLSv1.3", cipher="TLS_AES_256_GCM_SHA384", bits=256, read_only=True)


class Session(unittest.TestCase):
    def reject(self, **changes):
        self.assertRaises(ValueError, api["validate"], dict(ROW, **changes))

    def test_version(self): self.reject(major=17)
    def test_database(self): self.reject(database="postgres")
    def test_role(self): self.reject(effective="owner")
    def test_login(self): self.reject(login="other")
    def test_endpoint(self): self.reject(address="127.0.0.2")
    def test_port(self): self.reject(port=5432)
    def test_auth(self): self.reject(auth="trust")
    def test_tls(self): self.reject(tls=False)
    def test_old_protocol(self): self.reject(protocol="TLSv1")
    def test_cipher(self): self.reject(cipher=None)
    def test_bits(self): self.reject(bits=0)
    def test_readonly(self): self.reject(read_only=False)
    def test_output(self):
        self.assertNotIn("extra", api["validate"](dict(ROW, extra="private")))


class Client(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        self.pw = root/"lab.pass"
        self.ca = root/"root.pem"
        self.pw.touch(mode=0o600)
        self.ca.touch()
        change = patch.dict(os.environ, dict(PGPASSFILE=str(self.pw), PGSSLROOTCERT=str(self.ca),
            PGPASSWORD="never-copy", PGSERVICE="other", PGHOSTADDR="other", PGSSLMODE="disable"))
        change.start()
        self.addCleanup(change.stop)

    def test_connection(self):
        replies = [subprocess.CompletedProcess([],0,b"psql (PostgreSQL) 18.1",b""),
                   subprocess.CompletedProcess([],0,json.dumps(ROW).encode(),b"")]
        with patch("subprocess.run", side_effect=replies) as run:
            self.assertEqual(api["probe"]()["protocol"], "TLSv1.3")
        args, kwargs = run.call_args
        cmd = args[0]
        opts = cmd[cmd.index("-d")+1].split()
        for item in ("host=db.ch052.test","hostaddr=127.0.0.1","port=55452","sslmode=verify-full",
                     "gssencmode=disable","channel_binding=require","require_auth=scram-sha-256"):
            self.assertIn(item, opts)
        for key in ("PGPASSWORD","PGSERVICE","PGHOSTADDR","PGSSLMODE"):
            self.assertNotIn(key, kwargs["env"])
        self.assertIn("-w", cmd)
        self.assertIn("ON_ERROR_STOP=1", cmd)

    def test_missing_ca(self):
        self.ca.unlink()
        self.assertRaises(ValueError, api["environment"])

    @unittest.skipUnless(os.name == "posix", "POSIX permissions")
    def test_public_password_file(self):
        self.pw.chmod(0o644)
        self.assertRaises(ValueError, api["environment"])

    def test_old_client(self):
        with patch("subprocess.run", return_value=subprocess.CompletedProcess([],0,b"psql (PostgreSQL) 17",b"")) as run:
            self.assertRaises(ValueError, api["probe"])
            self.assertEqual(run.call_count, 1)

    def test_no_retry_or_secret_output(self):
        replies = [subprocess.CompletedProcess([],0,b"psql (PostgreSQL) 18.1",b""),
                   subprocess.CompletedProcess([],2,b"",b"private diagnostic")]
        with patch("subprocess.run", side_effect=replies) as run:
            with self.assertRaises(ValueError) as caught:
                api["probe"]()
            self.assertNotIn("private diagnostic", str(caught.exception))
            self.assertEqual(run.call_count, 2)


@unittest.skipUnless(shutil.which("openssl"), "Requires OpenSSL with -addext")
class Certificate(unittest.TestCase):
    def test_name_and_trust(self):
        with tempfile.TemporaryDirectory() as tmp:
            def run(*args):
                return subprocess.run(["openssl", *args], cwd=tmp, capture_output=True, timeout=15)
            for name in ("server", "other"):
                cert = run("req","-x509","-newkey","rsa:2048","-nodes","-days","1",
                           "-keyout",name+".key","-out",name+".pem","-subj","/CN="+name+".test",
                           "-addext","subjectAltName=DNS:"+api["HOST"])
                self.assertEqual(cert.returncode, 0, cert.stderr)
            def verify(ca, host):
                return run("verify","-CAfile",ca+".pem","-verify_hostname",host,"server.pem")
            self.assertEqual(verify("server",api["HOST"]).returncode, 0)
            wrong_name = verify("server","wrong.ch052.test")
            self.assertNotEqual(wrong_name.returncode, 0)
            self.assertIn(b"hostname mismatch", wrong_name.stderr.lower())
            self.assertNotEqual(verify("other",api["HOST"]).returncode, 0)
