"""Regression coverage for the PR 57 execution evidence inventory."""
from collections import Counter
from pathlib import Path
import runpy
import tempfile
import unittest

audit = runpy.run_path(str(Path(__file__).resolve().parents[1] / 'tools/audit_labs.py'))


class LabAudit(unittest.TestCase):
    def test_inventory(self):
        total, results = audit['audit']()
        self.assertEqual(total, 32)
        self.assertEqual(results, Counter({('yes', 'PENDING'): 315,
                                           ('yes', 'NOT VERIFIED'): 208,
                                           ('no', 'NOT VERIFIED'): 1}))

    def test_grouped_evidence(self):
        self.assertEqual(audit['evidence_ids']('### 035–037 — Maintenance\n- **038**\n| 039 | case |'),
                         {35, 36, 37, 38, 39})

    def test_duplicate_gate(self):
        with tempfile.TemporaryDirectory() as directory:
            p = Path(directory) / 'duplicate.csv'
            p.write_text('gate_id,required,status\nDR01,yes,PENDING\nDR01,yes,PENDING\n')
            with self.assertRaises(ValueError):
                list(audit['gates'](p))
