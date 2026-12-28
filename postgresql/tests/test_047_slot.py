"""Synthetic LSN observations and mocked PostgreSQL command lifecycle."""
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/047-slot-lab.py"))
ROW = dict(slot="ch047_"+"a"*32, temporary=True, kind="physical", initial_restart="0/FFFFF000",
           restart="0/FFFFF000", initial_insert="0/FFFFFFFE", final_insert="1/2",
           status="reserved", reason=None, confirmed=None, rows=2000)


class Evidence(unittest.TestCase):
    def reject(self, **changes):
        self.assertRaises(ValueError, lab["validate"], json.dumps(dict(ROW, **changes)))

    def test_rollover(self):
        self.assertEqual(lab["validate"](json.dumps(ROW)),
                         {"insert_delta_bytes": 4, "restart_distance_bytes": 4098})

    def test_persistent(self): self.reject(temporary=False)
    def test_logical(self): self.reject(kind="logical")
    def test_wrong_slot(self): self.reject(slot="existing")
    def test_lost(self): self.reject(status="lost")
    def test_unreserved(self): self.reject(status="unreserved")
    def test_invalidation(self): self.reject(reason="idle_timeout")
    def test_confirmed(self): self.reject(confirmed="0/1")
    def test_rows(self): self.reject(rows=1999)
    def test_moved(self): self.reject(restart="0/FFFFF001")
    def test_no_wal(self): self.reject(final_insert=ROW["initial_insert"])


class Lifecycle(unittest.TestCase):
    def simulate(self, fault="", loopback=False):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            calls = []

            def fake(cmd, **kw):
                calls.append(cmd)
                self.assertEqual(kw["cwd"], root)
                self.assertNotIn("PGHOSTADDR", kw["env"])
                self.assertNotIn("PGDATA", kw["env"])
                out = b""
                rc = 0
                pid = root / "data/postmaster.pid"
                if cmd[0] == "initdb":
                    (root / "data").mkdir()
                    if loopback:
                        self.assertIn("--auth-host=scram-sha-256", cmd)
                        self.assertIn("--auth-local=reject", cmd)
                        self.assertEqual((root/"bootstrap").stat().st_mode & 0o777, 0o600)
                        rc = int(fault == "init")
                    else:
                        self.assertIn("--auth-local=peer", cmd)
                elif cmd[-1] == "start":
                    config = (root/"data/postgresql.conf").read_text()
                    self.assertFalse((root/"bootstrap").exists())
                    if loopback:
                        self.assertIn("listen_addresses = '127.0.0.1'", config)
                        self.assertIn("unix_socket_directories = ''", config)
                        self.assertEqual((root/"client.pgpass").stat().st_mode & 0o777, 0o600)
                    else:
                        self.assertIn("listen_addresses = ''", config)
                    pid.touch()
                    rc = int(fault == "startup")
                elif cmd[-1] == "stop":
                    if fault != "stop":
                        pid.unlink()
                    else:
                        rc = 1
                else:
                    self.assertEqual(cmd[cmd.index("-h")+1], "127.0.0.1" if loopback else str(root))
                    self.assertIn(f"loopback={int(loopback)}", cmd)
                    if loopback:
                        self.assertEqual(kw["env"]["PGREQUIREAUTH"], "scram-sha-256")
                    if cmd[-1].endswith("create-lab-slot.sql"):
                        out = json.dumps(ROW).encode()
                        rc = int(fault == "slot")
                    if cmd[-1].endswith("cleanup.sql"):
                        out = b"f" if fault == "cleanup" else b"t"
                return subprocess.CompletedProcess(cmd, rc, out, b"")

            with patch("tempfile.mkdtemp", return_value=tmp), patch("os.geteuid", return_value=1000), \
                 patch("shutil.disk_usage") as disk, patch("time.sleep"), \
                 patch("subprocess.check_output", return_value=b"tool (PostgreSQL) 18.1"), \
                 patch("subprocess.run", fake), patch("builtins.print"):
                disk.return_value.free = 0 if fault == "space" else 2**32
                if fault:
                    with self.assertRaises((ValueError, subprocess.CalledProcessError)):
                        lab["drill"](loopback)
                else:
                    lab["drill"](loopback)
            self.assertEqual((root/"verified.json").exists(), not fault)
            self.assertFalse((root/"client.pgpass").exists())
            self.assertFalse((root/"bootstrap").exists())
            if fault == "init":
                self.assertEqual(len(calls), 1)
            elif fault == "space":
                self.assertFalse(calls)
            else:
                self.assertEqual(calls[-1][-1], "stop")

    def test_success(self): self.simulate()
    def test_stop_failure(self): self.simulate("stop")
    def test_insufficient_space(self): self.simulate("space")
    def test_failed_start(self): self.simulate("startup")
    def test_failed_slot(self): self.simulate("slot")
    def test_cleanup_timeout(self): self.simulate("cleanup")

    def test_loopback_success(self): self.simulate(loopback=True)
    def test_loopback_init_failure(self): self.simulate("init", True)
    def test_loopback_slot_failure(self): self.simulate("slot", True)
    def test_loopback_stop_failure(self): self.simulate("stop", True)
