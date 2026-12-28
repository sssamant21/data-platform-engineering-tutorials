"""Simulated source, manifest, WAL inventory and paused evidence."""
from decimal import Decimal
import hashlib
import json
from pathlib import Path
import runpy
import tempfile
import unittest

api = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/045-dr-evidence.py"))


class Drill(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.archive = Path(tmp.name)
        size = 2**20
        for n in range(3):
            self.segment = f"0000000100000000{n:08X}"
            with (self.archive / self.segment).open("wb") as f:
                f.truncate(size)
        ranges = [{"Timeline": 1, "Start-LSN": "0/40", "End-LSN": "0/FF"}]
        self.raw = json.dumps({"PostgreSQL-Backup-Manifest-Version": 2, "System-Identifier": 42,
                               "WAL-Ranges": ranges}).encode()
        self.receipt = dict(manifest_sha256=hashlib.sha256(self.raw).hexdigest(), wal_ranges=ranges,
                            primary_start="123", system_id="42", steps={"verify":{"exit":0},"backup":{"exit":0}})
        p = "ch045_12345678-1234-4123-a123-123456789abc"
        rows = [[i, "valid", f"{Decimal(i%1000)/100:.2f}"] for i in range(1,1001)]
        bad = [[i, "corrupted" if i < 101 else status, amount] for i,status,amount in rows]
        self.src = dict(system_id="42", primary_start="123", point=p, segment_bytes=size,
                        segment=self.segment, target_lsn="0/200001", incident_flush="0/200100",
                        late_flush="0/200200", switch_lsn="0/200300", markers={"before":p,"after":p},
                        orders=bad+[[1001,"valid","12.34"]])
        self.copy = dict(system_id="42", database="ops_lab", point=p, timeline="current",
                         recovering=True, state="paused", action="pause", replay_lsn="0/200001",
                         markers={"before":p}, orders=rows)

    def test_restore_point_ends_at_segment_boundary(self):
        self.src.update(target_lsn="0/200000", segment="000000010000000000000001")
        self.copy["replay_lsn"] = self.src["target_lsn"]
        self.assertEqual(self.audit(), 2)
        api["recovered"](self.src, self.copy)
        self.src["segment"] = self.segment
        self.assertRaises(ValueError, self.audit)

    def test_non_integer_status(self):
        for phase in ("backup", "verify"):
            for value in (False, 0.0):
                with self.subTest(phase=phase, value=value):
                    self.receipt["steps"][phase]["exit"] = value
                    self.assertRaises(ValueError, self.audit)
            self.receipt["steps"][phase]["exit"] = 0

    def audit(self):
        return api["audit"](self.raw, self.receipt, self.src, self.archive)

    def reject(self, **changes):
        self.assertRaises(ValueError, api["recovered"], self.src, dict(self.copy, **changes))

    def test_match(self):
        self.assertEqual(self.audit(), 3)
        api["recovered"](self.src, self.copy)
        self.assertEqual(sum(Decimal(r[2]) for r in self.copy["orders"]), Decimal("4995.00"))

    def test_gap(self):
        (self.archive / "000000010000000000000001").unlink()
        self.assertRaises(ValueError, self.audit)

    def test_manifest_change(self):
        self.raw += b" "
        self.assertRaises(ValueError, self.audit)

    def test_primary_restart(self):
        self.src["primary_start"] = "456"
        self.assertRaises(ValueError, self.audit)

    def test_unverified(self):
        self.receipt["steps"]["verify"]["exit"] = 1
        self.assertRaises(ValueError, self.audit)

    def test_ordering(self):
        self.src["incident_flush"] = self.src["target_lsn"]
        self.assertRaises(ValueError, self.audit)

    def test_late_missing(self):
        self.src["orders"].pop()
        self.assertRaises(ValueError, self.audit)

    def test_wrong_incident(self):
        self.src["orders"][99][1] = "valid"
        self.assertRaises(ValueError, self.audit)

    def test_same_total(self):
        a, b = self.copy["orders"][:2]
        a[2], b[2] = b[2], a[2]
        self.reject()

    def test_unexpected_status(self):
        self.copy["orders"][499][1] = "pending"
        self.reject()

    def test_late_included(self): self.reject(orders=self.copy["orders"] + [self.src["orders"][-1]])
    def test_wrong_lsn(self): self.reject(replay_lsn="0/200002")
    def test_wrong_branch(self): self.reject(timeline="latest")
    def test_wrong_cluster(self): self.reject(system_id="43")
    def test_requested(self): self.reject(state="pause requested")
    def test_promoted(self): self.reject(recovering=False)
    def test_bad_marker(self): self.reject(markers=self.src["markers"])
    def test_missing_marker(self): self.reject(markers={})
