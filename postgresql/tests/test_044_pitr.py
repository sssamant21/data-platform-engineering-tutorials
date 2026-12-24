"""Synthetic evidence and sparse files only. No PostgreSQL activity."""
import json
import runpy
from pathlib import Path
import tempfile
import unittest

api = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/044-pitr-evidence.py"))


class Evidence(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.archive = Path(tmp.name)
        self.size = 2**20
        self.files = []
        for suffix in ("0000000000000FFF", "0000000100000000", "0000000100000001"):
            path = self.archive / ("00000011" + suffix)
            with path.open("wb") as f:
                f.truncate(self.size)
            self.files.append(path)
        point = "ch044_12345678-1234-4123-a123-123456789abc"
        self.manifest = {"PostgreSQL-Backup-Manifest-Version": 2, "System-Identifier": 123,
                         "WAL-Ranges": [{"Timeline": 17, "Start-LSN": "0/FFF00000", "End-LSN": "1/40"}]}
        self.source = dict(system_id="123", point=point, target_lsn="1/200000", switch_lsn="1/300000",
                           markers={"before": point, "after": point}, segment_bytes=self.size,
                           segment=self.files[-1].name)
        self.copy = dict(system_id="123", point=point, database="ops_lab", recovering=True,
                         state="paused", action="pause", timeline="current", replay_lsn="1/200000",
                         markers={"before": point})

    def audit(self):
        return api["inventory"](self.manifest, self.source, self.archive)

    def reject(self, **changes):
        with self.assertRaises(ValueError):
            api["paused"](self.source, dict(self.copy, **changes))

    def test_rollover_and_exact_boundary(self):
        self.assertEqual(self.audit(), 3)
        api["paused"](self.source, self.copy)

    def test_malformed_point_with_matching_markers(self):
        point = "ch044_" + "-" * 36
        self.source.update(point=point, markers={"before": point, "after": point})
        self.assertRaises(ValueError, self.audit)

    def test_gap(self):
        self.files[1].unlink()
        self.assertRaises(ValueError, self.audit)

    def test_short_file(self):
        self.files[0].write_bytes(b"x")
        self.assertRaises(ValueError, self.audit)

    def test_link(self):
        self.files[1].unlink()
        self.files[1].symlink_to(self.files[0])
        self.assertRaises(ValueError, self.audit)

    def test_wrong_branch(self):
        self.manifest["WAL-Ranges"][0]["Timeline"] = 18
        self.assertRaises(ValueError, self.audit)

    def test_wrong_backup(self):
        self.manifest["System-Identifier"] = 222
        self.assertRaises(ValueError, self.audit)

    def test_late_backup(self):
        self.manifest["WAL-Ranges"][0]["End-LSN"] = self.source["target_lsn"]
        self.assertRaises(ValueError, self.audit)

    def test_multiple_ranges(self):
        self.manifest["WAL-Ranges"] *= 2
        self.assertRaises(ValueError, self.audit)

    def test_missing_control(self):
        del self.source["markers"]["after"]
        self.assertRaises(ValueError, self.audit)

    def test_duplicate(self):
        with self.assertRaises(ValueError):
            json.loads('{"state":1,"state":2}', object_pairs_hook=api["unique"])

    def test_requested(self): self.reject(state="pause requested")
    def test_promoted(self): self.reject(recovering=False)
    def test_wrong_point(self): self.reject(point="other")
    def test_wrong_lsn(self): self.reject(replay_lsn="1/200001")
    def test_late_row(self): self.reject(markers=self.source["markers"])
    def test_missing_row(self): self.reject(markers={})
