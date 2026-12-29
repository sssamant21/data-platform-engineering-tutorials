"""Regression checks for the chapter inventory. No lesson commands are run."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from build_chapter_certification import inventory
from validate_code_blocks import extract

QA = Path(__file__).resolve().parent


class Inventory(unittest.TestCase):
    def test_fences(self):
        sample = "````bash\necho ok\n```\n````\n~~~yaml\na: b\n~~~"
        self.assertEqual(list(extract(sample)), [
            (1, 4, "bash", "echo ok\n```", False), (5, 7, "yaml", "a: b", False)])
        self.assertTrue(next(extract("```bash\nwhoami"))[-1])

    def test_cross_check(self):
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "sample.json"
            subprocess.run([sys.executable, "-B", str(QA / "inventory_chapter_labs.py"),
                            "--output", str(output)], cwd=QA.parents[1], check=True)
            rows = json.loads(output.read_text())["chapters"]
        self.assertEqual(len(rows), 120)
        for row, status in zip(rows, inventory(), strict=True):
            chapter = QA.parent / status["path"]
            self.assertEqual(chapter.name, Path(row["chapter"]).name)
            self.assertEqual(row["batch_guide"], status["batch_guide"])
            self.assertEqual(row["certification"], "NOT_CERTIFIED")
            lines = chapter.read_text(encoding="utf-8").splitlines()
            # Edition 2 uses unindented, language-tagged triple backticks.
            self.assertEqual(row["fenced_blocks"], lines.count("```"), chapter.name)
        for number in (13, 18):
            self.assertTrue(rows[number-1]["potentially_destructive_commands"])


if __name__ == "__main__":
    unittest.main()
