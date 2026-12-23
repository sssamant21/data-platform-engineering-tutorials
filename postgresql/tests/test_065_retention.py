import csv
import io
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
lab = runpy.run_path(str(ROOT/"scripts/065-retention.py"))
DATA = ROOT/"labs/retention/065-retention-decision-template.csv"


class Retention(unittest.TestCase):
    def setUp(self):
        with DATA.open(newline="") as f:
            self.rows = {r["artifact"]:r for r in csv.DictReader(f)}

    def run_report(self):
        text = io.StringIO()
        writer = csv.DictWriter(text,fieldnames=lab["FIELDS"])
        writer.writeheader()
        writer.writerows(self.rows.values())
        text.seek(0)
        return lab["review"](text,"lab1","2026-12-23T00:00:00Z",["oldest","branch","recent"])

    def reject(self, name, **fields):
        self.rows[name].update(fields)
        self.assertRaises(ValueError,self.run_report)

    def test_example(self):
        r = self.run_report()
        self.assertFalse(r["deletion_authorized"])
        self.assertEqual(r["manual_review_only"],["old-export"])
        self.assertEqual(set(r["protected"]),set(self.rows)-{"old-export"})

    def test_expired_parent(self):
        self.assertEqual(self.run_report()["protected"]["full1"],["required by inc2"])

    def test_hold_propagates(self):
        self.rows["newkey"]=dict(self.rows["key1"],artifact="newkey")
        self.rows["held"]["depends_on"]="newkey"
        self.assertIn("newkey",self.run_report()["protected"])

    def test_expiry_boundary(self):
        self.rows["locked"]["immutable_until_utc"]="2026-12-23T00:00:00Z"
        self.assertIn("locked",self.run_report()["manual_review_only"])

    def test_missing_root(self):
        del self.rows["oldest"]
        self.assertRaises(ValueError,self.run_report)

    def test_missing_member(self):
        del self.rows["wal1"]
        self.assertRaises(ValueError,self.run_report)

    def test_mixed_cluster(self): self.reject("held",cluster="lab2")
    def test_cycle(self): self.reject("inc2",depends_on="inc2|wal1|key1")
    def test_no_parent(self): self.reject("inc2",depends_on="wal1|key1")
    def test_no_history(self): self.reject("branch",depends_on="inc2|wal1|wal2|key1")
    def test_no_child_wal(self): self.reject("branch",depends_on="inc2|wal1|history2|key1")
    def test_no_parent_wal(self): self.reject("branch",depends_on="inc2|history2|wal2|key1")
    def test_no_key(self): self.reject("full1",depends_on="wal1")
    def test_unknown_hold(self): self.reject("old-export",legal_hold="")
    def test_missing_offsite(self): self.reject("inc2",offsite_verified="no")
    def test_unverified(self): self.reject("wal2",verified="no")
    def test_evidence(self): self.reject("held",evidence="")
    def test_invalid_time(self): self.reject("locked",expires_utc="2026-12-23")
    def test_unknown_lock(self): self.reject("held",immutable_until_utc="")
    def test_duplicate(self): self.reject("held",artifact="full1")
    def test_wrong_kind(self): self.reject("wal1",kind="logical",timeline="0")
    def test_later_timeline(self): self.reject("inc2",depends_on="full3|wal1|wal2|key1")
