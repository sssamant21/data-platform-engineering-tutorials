"""Chapter numbers are unique within an edition, not across editions."""
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, mock

import audit_curriculum
import build_chapter_certification as certification
from select_changed_chapters import select


class Editions(TestCase):
    def test_separate_numbering_and_shared_link_audit(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            second = root / "edition-2"
            second.mkdir()
            (root / "README.md").write_text("# Index")
            (root / "001-first.md").write_text("# First")
            (second / "001-new.md").write_text("# New\n\n[Missing](missing.md)")
            with mock.patch.object(certification, "ROOT", root):
                self.assertEqual(certification.inventory()[0]["title"], "First")
                self.assertEqual(certification.inventory("edition-2")[0]["title"], "New")
                report = audit_curriculum.audit(root)
                self.assertEqual(report["actual_numbered_chapter_files"], 1)
                self.assertEqual(report["edition_2_numbered_chapter_files"], 1)
                self.assertNotIn("DUPLICATE_CHAPTER_NUMBER", {i["code"] for i in report["issues"]})
                self.assertIn("BROKEN_RELATIVE_LINK", {i["code"] for i in report["issues"]})
                for directory, edition in [(root, "edition-1"), (second, "edition-2")]:
                    (directory / "001-duplicate.md").write_text("# Duplicate")
                    with self.assertRaisesRegex(ValueError, "Duplicate chapter 001"):
                        certification.inventory(edition)
                duplicates = [i for i in audit_curriculum.audit(root)["issues"]
                              if i["code"] == "DUPLICATE_CHAPTER_NUMBER"]
                self.assertEqual(len(duplicates), 2)

    def test_runtime_selection(self):
        new = "kafka/edition-2/001-what-is-apache-kafka.md"
        self.assertEqual(select([new]), [])
        self.assertEqual(select([new, "kafka/01-fundamentals/002-example.md"]), ["002"])
