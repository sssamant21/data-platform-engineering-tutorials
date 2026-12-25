"""Exercise the published shell snippets against temporary fixtures only."""
from pathlib import Path
import re
import subprocess
import tempfile
import unittest

ROOT = Path(__file__).resolve().parents[1]


def snippet(chapter, marker):
    lab, = (ROOT / "labs").glob(f"{chapter:03}-*.md")
    blocks = re.findall(r"^~~~bash\n(.*?)^~~~", lab.read_text(encoding="utf-8"), re.M | re.S)
    block, = [s for s in blocks if marker in s]
    return block


class EvidenceTests(unittest.TestCase):
    def run_bash(self, text, directory):
        return subprocess.run(["bash", "--noprofile", "--norc"], input=text,
                              cwd=directory, text=True, capture_output=True,
                              env={"PATH": "/usr/bin:/bin", "LC_ALL": "C"})

    def test_missing_data_path(self):
        with tempfile.TemporaryDirectory() as folder:
            block = snippet(3, "findmnt -T").replace("/actual/server/data/path", "missing")
            result = self.run_bash(block, folder)
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("missing or inaccessible", result.stderr)

    def test_failed_mount_check(self):
        with tempfile.TemporaryDirectory() as folder:
            block = snippet(3, "findmnt -T").replace("/actual/server/data/path", ".")
            result = self.run_bash("findmnt() { return 32; }\n" + block, folder)
            self.assertEqual(result.returncode, 32)

    def test_preserve_catalog_export(self):
        with tempfile.TemporaryDirectory() as folder:
            out = Path(folder) / "evidence/chapter005/extensions.csv"
            out.parent.mkdir(parents=True)
            block = snippet(5, "extensions.csv")
            first = self.run_bash("psql() { echo original; }\n" + block, folder)
            self.assertEqual(first.returncode, 0, first.stderr)
            second = self.run_bash("psql() { echo changed; }\n" + block, folder)
            self.assertNotEqual(second.returncode, 0)
            self.assertEqual(out.read_text(encoding="utf-8"), "original\n")
