"""Exercise the published Chapter 012 transport branches without a database."""
import re
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
LAB = next((ROOT / "labs").glob("012-*.md")).read_text()
BLOCKS = re.findall(r"^~~~bash\n(.*?)^~~~", LAB, re.M | re.S)


class TransportTests(unittest.TestCase):
    def run_route(self, tcp_only, server):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            evidence = root / "evidence-012"
            evidence.mkdir()
            (evidence / "baseline.txt").write_text("1\n" + server + "\n")
            if tcp_only:
                (root / "TCP_ONLY").touch()
            mode = BLOCKS[0].split("hba012 prepare\n", 1)[1]
            check, = [line for line in LAB.splitlines() if line.startswith("grep -Fxq ") and "socket_mode_012" in line]
            branches = re.findall(r'^if \[\[ "\$socket_mode_012".*?^fi$', LAB, re.M | re.S)
            self.assertEqual(len(branches), 3)
            stub = 'set -eu\nPG_LAB_ROOT=$1\ncapture012(){ echo "$1"; cat >/dev/null; touch "$1"; }\n'
            return subprocess.run(["bash", "-c", stub + mode + check + "\n" + "\n".join(branches),
                                   "check", tmp], cwd=evidence, text=True, capture_output=True)

    def test_default_requires_all_probes(self):
        result = self.run_route(False, "SOCKET")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout.splitlines(),
                         ["socket.txt", "socket-after-reject.txt", "reconnect-socket.txt"])

    def test_loopback_skips_socket_only(self):
        result = self.run_route(True, "TCP_ONLY")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_mode_mismatch_stops(self):
        for flag, server in [(False, "TCP_ONLY"), (True, "SOCKET")]:
            self.assertNotEqual(self.run_route(flag, server).returncode, 0)
