"""Synthetic worksheet checks only. No PostgreSQL or infrastructure actions."""
import json
from pathlib import Path
import runpy
import subprocess
import sys
import unittest

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/050-acceptance.py"
EXAMPLE = ROOT / "labs/050-tabletop.json"
api = runpy.run_path(str(SCRIPT))


class Acceptance(unittest.TestCase):
    def setUp(self):
        self.data = json.loads(EXAMPLE.read_text())
        # Exercise the live-record code path using an in-memory test double.
        self.data["kind"] = "live"
        self.data["ha"]["reopened"] = "2026-12-01T10:15:00Z"
        self.data["pitr"]["reopened"] = "2026-12-02T11:00:00Z"
        self.data["checks"]["pitr_service"] = {"result":"pass","ref":"mock-reopen"}

    def result(self):
        return api["evaluate"](self.data)

    def test_boundary(self):
        self.data["ha"]["recovered_through"] = "2026-12-01T09:55:00Z"
        self.assertEqual(self.result()["points"], 100)
        self.assertEqual(self.result()["status"], "REVIEW_REQUIRED")

    def test_every_mandatory_check(self):
        for name, row in self.data["checks"].items():
            with self.subTest(name=name):
                row["result"] = "fail"
                self.assertEqual(self.result()["status"], "FAIL")
                row["result"] = "pending"
                self.assertEqual(self.result()["status"], "PENDING")
                row["result"] = "pass"

    def test_no_waiver(self):
        self.data["checks"]["audit_review"]["result"] = "fail"
        self.assertEqual(self.result()["points"], 90)
        self.assertEqual(self.result()["status"], "FAIL")

    def test_tabletop(self):
        self.data["kind"] = "tabletop"
        self.assertEqual(self.result()["points"], 0)
        self.assertEqual(self.result()["status"], "PENDING")

    def test_wrong_order(self):
        self.data["ha"]["fenced"] = "2026-12-01T10:09:00Z"
        self.assertIn("fencing", self.result()["failed"])

    def test_fence_missing(self):
        self.data["ha"]["fenced"] = None
        self.assertIn("fencing", self.result()["failed"])

    def test_equal_fence_timestamp(self):
        self.data["ha"]["fenced"] = self.data["ha"]["promoted"]
        self.assertIn("fencing", self.result()["failed"])

    def test_paused_drill(self):
        self.data["pitr"]["reopened"] = None
        self.assertIn("objectives", self.result()["pending"])
        self.assertIsNone(self.result()["measurements"]["pitr_rto_s"])

    def test_unknown_commits(self):
        self.data["ha"]["recovered_through"] = None
        self.assertEqual(self.result()["status"], "PENDING")

    def test_elapsed_from_disruption(self):
        self.data["ha"]["reopened"] = "2026-12-01T10:16:00Z"
        self.assertEqual(self.result()["measurements"]["ha_rto_s"], 960)
        self.assertEqual(self.result()["status"], "FAIL")

    def test_pitr_loss(self):
        self.data["pitr"]["recovered_through"] = "2026-12-02T09:54:59Z"
        self.assertIn("objectives", self.result()["failed"])

    def test_no_reference(self):
        self.data["checks"]["manifest"]["ref"] = " "
        self.assertRaises(ValueError, self.result)

    def test_missing_check(self):
        del self.data["checks"]["alerts"]
        self.assertRaises(ValueError, self.result)

    def test_boolean_limit(self):
        self.data["ha"]["rto_limit_s"] = True
        self.assertRaises(ValueError, self.result)

    def test_naive_time(self):
        self.data["ha"]["detected"] = "2026-12-01T10:03:00"
        self.assertRaises(ValueError, self.result)

    def test_impossible_commit(self):
        self.data["ha"]["recovered_through"] = "2026-12-01T10:00:01Z"
        self.assertRaises(ValueError, self.result)

    def test_impossible_reopening(self):
        self.data["ha"]["reopened"] = "2026-12-01T10:05:00Z"
        self.assertRaises(ValueError, self.result)

    def test_duplicate(self):
        self.assertRaises(ValueError, json.loads, '{"ha":1,"ha":2}', object_pairs_hook=api["unique"])

    def test_cli(self):
        p = subprocess.run([sys.executable, SCRIPT, EXAMPLE], capture_output=True)
        self.assertEqual(p.returncode, 1)
        self.assertEqual(json.loads(p.stdout)["status"], "FAIL")
