import json
from pathlib import Path
import runpy
import unittest

lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/055-security-review.py"))


class Review(unittest.TestCase):
    def setUp(self):
        self.doc = lab["template"]()
        self.doc.update(system_id="123", run="lab-01", reviewer="reviewer", risks="clear")
        for key, row in self.doc["checks"].items():
            row.update(status="pass", evidence="ref/" + key, owner="team")

    def reject(self):
        self.assertRaises(ValueError, lab["review"], self.doc, "123", "lab-01")

    def test_review_only(self):
        self.assertIn("unverified", lab["review"](self.doc, "123", "lab-01"))

    def test_empty(self):
        self.doc = lab["template"]()
        self.reject()

    def test_duplicate(self):
        self.assertRaises(ValueError, json.loads, '{"a":{"x":1,"x":2}}',
                          object_pairs_hook=lab["unique"])

    def test_every_gate(self):
        self.assertEqual(len(self.doc["checks"]), 37)
        for key in list(self.doc["checks"]):
            with self.subTest(key=key):
                row = self.doc["checks"].pop(key)
                self.reject()
                self.doc["checks"][key] = row

    def test_extra(self):
        self.doc["checks"]["override"] = True
        self.reject()

    def test_cluster(self):
        self.doc["system_id"] = "124"
        self.reject()

    def test_database(self):
        self.doc["database"] = "postgres"
        self.reject()

    def test_run(self):
        self.doc["run"] = "stale"
        self.reject()

    def test_reviewer(self):
        self.doc["reviewer"] = " "
        self.reject()

    def test_risks(self):
        self.doc["risks"] = "exception"
        self.reject()

    def test_status(self):
        for status in ("fail", "pending", True, "exception"):
            self.doc["checks"]["restore"]["status"] = status
            self.reject()

    def test_evidence(self):
        self.doc["checks"]["delivery"]["evidence"] = "TBD"
        self.reject()

    def test_owner(self):
        self.doc["checks"]["metadata"]["owner"] = []
        self.reject()

    def test_row(self):
        self.doc["checks"]["metadata"] = None
        self.reject()
