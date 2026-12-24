"""Synthetic failover evidence tests. No connections or cluster management."""
import json
from pathlib import Path
import runpy
import unittest

ROOT = Path(__file__).resolve().parents[1]
api = runpy.run_path(str(ROOT / "scripts/049-failover-evidence.py"))


class Evidence(unittest.TestCase):
    def setUp(self):
        self.report = json.loads((ROOT/"labs/049-tabletop.json").read_text())

    def reject(self, section=None, **change):
        row = self.report[section] if section else self.report
        row.update(change)
        self.assertRaises(ValueError, api["validate"], self.report)

    def test_planned(self): api["validate"](self.report)

    def test_unknown_accepted(self):
        self.report.update(mode="unplanned", reference_lsn=None, unknown_loss_accepted=True)
        api["validate"](self.report)

    def test_unknown_unresolved(self):
        self.reject(mode="unplanned", reference_lsn=None, unknown_loss_accepted=False)

    def test_missing_fence(self): self.reject(fence_confirmed=False)
    def test_string_fence(self): self.reject(fence_confirmed="false")
    def test_no_decision(self): self.reject(decision_recorded=False)
    def test_same_node(self): self.reject(candidate="A")
    def test_different_cluster(self): self.reject("before", system_id="987")
    def test_behind(self): self.reject("before", replay_lsn="0/4FFFFFF")
    def test_no_marker(self): self.reject("before", good_marker=False)
    def test_paused(self): self.reject("before", pause="paused")
    def test_no_promotion(self): self.reject("after", recovery=True)
    def test_two_writers(self): self.reject("after", writers=["B","A"])
    def test_probe_missing(self): self.reject("after", write_probe=False)
    def test_wrong_ancestor(self): self.reject("after", parent=6)
    def test_early_fork(self): self.reject("after", fork_lsn="0/FF")
    def test_wrong_timeline(self): self.reject("rejoined", timeline=7)
    def test_bad_upstream(self): self.reject("rejoined", upstream="A")
    def test_old_writer(self): self.reject("rejoined", recovery=False)
    def test_missing_probe(self): self.reject("rejoined", probe_visible=False)
    def test_old_position(self): self.reject("rejoined", replay_lsn="0/5FFFFFF")
    def test_invalid_lsn(self): self.reject("rejoined", replay_lsn="0/100000000")
    def test_duplicate_field(self):
        self.assertRaises(ValueError, json.loads, '{"node":"A","node":"B"}', object_pairs_hook=api["unique"])
