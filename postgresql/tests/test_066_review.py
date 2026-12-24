import csv
import io
import json
from pathlib import Path
import runpy
import unittest

ROOT=Path(__file__).resolve().parents[1]
lab=runpy.run_path(str(ROOT/"scripts/066-dr-review.py"))


class Review(unittest.TestCase):
    def setUp(self):
        with (ROOT/"labs/acceptance/066-dr-acceptance-scorecard.csv").open(newline="") as f:
            self.rows=list(csv.DictReader(f))
        for row in self.rows:
            row.update(run_id="run1",observed="synthetic",evidence_ref=row["gate_id"]+".log",
                       result="PASS",owner="reviewer")
        self.t=dict(run_id="run1",first_ack="2026-12-23T09:49:59Z",
                    target_utc="2026-12-23T09:50:00Z",second_start="2026-12-23T09:50:01Z",
                    second_ack="2026-12-23T09:50:02Z",incident_utc="2026-12-23T10:00:00Z",
                    verified_through_utc="2026-12-23T09:55:00Z",
                    incident_ms=1000,stable_start_ms=91000,validated_ms=121000)

    def report(self):
        f=io.StringIO()
        w=csv.DictWriter(f,fieldnames=lab["HEADER"])
        w.writeheader()
        w.writerows(self.rows)
        f.seek(0)
        return lab["review"](f,self.t,"run1",300,120,30)

    def reject(self,**updates):
        self.t.update(updates)
        self.assertRaises(ValueError,self.report)

    def test_exact_limits(self):
        result=self.report()
        self.assertEqual(result["gap_seconds"],300)
        self.assertEqual(result["elapsed_ms"],120000)
        self.assertIn("signoff",result["decision"])

    def test_each_gate_required(self):
        for n in range(12):
            row=self.rows.pop(n)
            with self.subTest(key=row["gate_id"]):
                self.reject()
            self.rows.insert(n,row)

    def test_duplicate(self):
        self.rows.append(self.rows[0])
        self.reject()

    def test_mandatory(self):
        self.rows[0]["mandatory"]="no"
        self.reject()

    def test_gate_statuses(self):
        for value in ("FAIL","PENDING","N/A",""):
            self.rows[2]["result"]=value
            self.reject()

    def test_missing_evidence(self):
        self.rows[3]["evidence_ref"]="TBD"
        self.reject()

    def test_wrong_row_run(self):
        self.rows[11]["run_id"]="old"
        self.reject()

    def test_wrong_timing_run(self): self.reject(run_id="old")
    def test_no_offset(self): self.reject(incident_utc="2026-12-23T10:00:00")
    def test_gap(self): self.reject(verified_through_utc="2026-12-23T09:54:59.999999Z")
    def test_first_marker_alone_is_insufficient(self):
        # The gap meets the five-minute objective, but the second write is missing.
        self.reject(second_ack="2026-12-23T09:55:01Z")

    def test_future(self): self.reject(verified_through_utc="2026-12-23T10:00:01Z")
    def test_early_target(self): self.reject(target_utc=self.t["first_ack"])
    def test_late_target(self): self.reject(target_utc=self.t["second_start"])
    def test_incident_order(self): self.reject(incident_utc=self.t["target_utc"])
    def test_short_window(self): self.reject(stable_start_ms=91001)
    def test_time_overrun(self): self.reject(validated_ms=121001)
    def test_wrong_order(self): self.reject(stable_start_ms=999)
    def test_bool(self): self.reject(incident_ms=True)
    def test_unexpected(self): self.reject(override=True)
    def test_missing_time(self):
        del self.t["first_ack"]
        self.reject()

    def test_duplicate_key(self):
        self.assertRaises(ValueError,json.loads,'{"run_id":"x","run_id":"y"}',
                          object_pairs_hook=lab["unique"])
