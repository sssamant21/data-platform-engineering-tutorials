import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from check import review


class ReviewTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.cwd = os.getcwd()
        os.chdir(self.temp.name)
        self.addCleanup(os.chdir, self.cwd)
        self.git("init", "-q")
        self.git("config", "user.email", "test@example.invalid")
        self.git("config", "user.name", "Test")
        for path in ("portal/COPYRIGHT.md", "THIRD-PARTY-LICENSES.md", "README.md"):
            self.write(path, "Existing policy")
        self.write("kafka/chapter.md", "Existing chapter\nCopyright 2026 Example\n")
        self.base = self.commit()

    def git(self, *args):
        return subprocess.check_output(["git", *args]).decode().strip()

    def write(self, path, content):
        p = Path(path)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content, encoding="utf-8")

    def commit(self):
        self.git("add", "-A")
        self.git("commit", "-qm", "test", "--allow-empty")
        return self.git("rev-parse", "HEAD")

    def result(self):
        return review(self.base, self.commit())

    def record(self, file, kind="original", sources=None, **kwargs):
        p = Path(file)
        item = dict(path=file, sha256=hashlib.sha256(p.read_bytes()).hexdigest() if p.exists() else None,
                    kind=kind, summary="Independently authored teaching example", sources=sources or [])
        item.update(kwargs)
        self.write("qa/attribution/reviews/test.json", json.dumps(dict(schema=1, reviewer="Test reviewer",
                   review_summary="Reviewed provenance declaration", decision="approved", items=[item])))

    def source(self, **kwargs):
        x = dict(url="https://example.invalid/source", revision="release 1.0", material="Example snippet",
                 rights_holder="Example contributor", terms="Apache-2.0", basis="license",
                 evidence="Verified exact source revision license", attribution="Example contributor, sample",
                 modifications="Translated variable names", notice_paths=["kafka/NOTICE.txt"])
        x.update(kwargs)
        return x

    def test_baseline(self):
        self.assertEqual(review(self.base, self.base)["status"], "PASS")

    def test_missing_record(self):
        self.write("snowflake/new.md", "New")
        self.assertIn("missing new provenance", str(self.result()["errors"]))

    def test_original(self):
        self.write("snowflake/new.md", "New")
        self.record("snowflake/new.md")
        self.assertEqual(self.result()["status"], "PASS")

    def test_stale_digest(self):
        self.write("sql-tutorials/example.sql", "SELECT 1;")
        self.record("sql-tutorials/example.sql")
        self.write("sql-tutorials/example.sql", "SELECT 2;")
        self.assertIn("digest", str(self.result()["errors"]))

    def test_reference_only(self):
        self.write("postgresql/new.md", "New")
        self.record("postgresql/new.md", "reference-only", [dict(url="https://example.invalid/doc", revision="v1", material="Concept only")])
        self.assertEqual(self.result()["status"], "PASS")

    def test_third_party_missing_terms(self):
        self.write("mongodb-enterprise/example.js", "New")
        self.record("mongodb-enterprise/example.js", "third-party", [self.source(terms="unknown")])
        self.assertIn("meaningful terms", str(self.result()["errors"]))

    def test_third_party_with_notice(self):
        self.write("redis-enterprise/example.txt", "New")
        self.record("redis-enterprise/example.txt", "third-party",
                    [self.source(notice_paths=["kafka/chapter.md"])])
        self.assertEqual(self.result()["status"], "PASS")

    def test_missing_notice_path(self):
        self.write("redis-enterprise/example.txt", "New")
        self.record("redis-enterprise/example.txt", "third-party", [self.source()])
        self.assertIn("existing tracked files", str(self.result()["errors"]))

    def test_notice_removal(self):
        self.write("kafka/chapter.md", "Edited chapter")
        self.record("kafka/chapter.md")
        self.assertIn("notice", str(self.result()["errors"]))

    def test_notice_removal_documented(self):
        self.write("kafka/chapter.md", "Edited chapter")
        self.record("kafka/chapter.md", notice_change_reason="Rights holder authorized replacement; reviewed evidence")
        self.assertEqual(self.result()["status"], "PASS")

    def test_notice_deletion(self):
        Path("kafka/chapter.md").unlink()
        self.assertIn("missing new provenance", str(self.result()["errors"]))

    def test_root_license(self):
        self.write("LICENSE", "New license")
        self.record("LICENSE")
        self.assertIn("owner-approved", str(self.result()["errors"]))

    def test_policy_deletion(self):
        Path("portal/COPYRIGHT.md").unlink()
        self.record("portal/COPYRIGHT.md", "deletion", notice_change_reason="Attempted removal")
        self.assertIn("required policy file missing", str(self.result()["errors"]))

    def test_out_of_scope(self):
        self.write("qa/evidence/test.json", "{}")
        self.assertEqual(self.result()["status"], "PASS")

    def test_record_append_only(self):
        self.write("snowflake/new.md", "New")
        self.record("snowflake/new.md")
        self.base = self.commit()
        self.write("qa/attribution/reviews/test.json", "{}")
        self.assertIn("append-only", str(self.result()["errors"]))

    def test_reference_missing_revision(self):
        self.write("snowflake/new.md", "New")
        self.record("snowflake/new.md", "reference-only", [dict(url="https://example.invalid/doc", material="Concept")])
        self.assertIn("meaningful revision", str(self.result()["errors"]))


if __name__ == "__main__":
    unittest.main()
