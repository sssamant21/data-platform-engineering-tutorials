import csv
import io
from pathlib import Path
import unittest
from check_orr_095 import blockers

NOW = "2026-12-23T12:00:00Z"
TEMPLATE = Path(__file__).with_name("095-enterprise-readiness-scorecard.csv")


class Readiness(unittest.TestCase):
    def setUp(self):
        with TEMPLATE.open(encoding="utf-8", newline="") as stream:
            self.rows = list(csv.reader(stream))
        for row in self.rows[1:]:
            row[4:] = ["synthetic", "PASS", "owner", "reviewer", NOW,
                       "2026-12-24T00:00:00Z", "v1"]

    def check(self):
        buf = io.StringIO()
        csv.writer(buf).writerows(self.rows)
        buf.seek(0)
        return blockers(buf, NOW, "v1")

    def test_invalid_evidence_clock(self):
        for bad in ("2026-12-23X12:00:00Z", "2026-12-23T12:00:00.0000001Z",
                    "2026-12-23T12:00:00+00:00:00.5"):
            with self.subTest(value=bad):
                self.rows[1][8] = bad
                self.assertIn("ORR01 invalid UTC timestamp", self.check())
        self.rows[1][8] = "2026-12-23T12:00:00.000000+00:00"
        self.assertEqual(self.check(), [])

    def test_template(self):
        with TEMPLATE.open(encoding="utf-8") as stream:
            self.assertEqual(len(blockers(stream, NOW, "v1")), 19)

    def test_complete(self):
        self.assertEqual(self.check(), [])

    def test_weakened_restore(self):
        self.rows[8][3] = "Backup job finished"
        self.assertIn("ORR08 changed control definition", self.check())

    def test_changed_domain(self):
        self.rows[8][1] = "Availability"
        self.assertTrue(self.check())

    def test_placeholders(self):
        for index, value in [(4, " TBD "), (6, "n/a"), (7, "Pending")]:
            with self.subTest(value=value):
                old = self.rows[8][index]
                self.rows[8][index] = value
                self.assertTrue(self.check())
                self.rows[8][index] = old

    def test_reordered_rows(self):
        self.rows[1:] = self.rows[:0:-1]
        self.assertEqual(self.check(), [])

    def test_missing(self):
        self.rows.pop()
        self.assertTrue(self.check())

    def test_duplicate(self):
        self.rows.append(self.rows[1])
        self.assertTrue(self.check())

    def test_width(self):
        self.rows[1].pop()
        self.assertTrue(self.check())

    def test_individual_blockers(self):
        for field, value in [
            ("result", "FAIL"), ("result", "NOT VERIFIED"), ("mandatory", "no"),
            ("evidence", " "), ("reviewer", " OWNER "), ("scope_revision", "v2"),
            ("expires_utc", NOW), ("collected_utc", "2026-12-23T12:00:01Z"),
            ("collected_utc", "2026-12-23T12:00:00"), ("gate_id", "ORR99")
        ]:
            with self.subTest(field=field, value=value):
                index = self.rows[0].index(field)
                original = self.rows[1][index]
                self.rows[1][index] = value
                self.assertTrue(self.check())
                self.rows[1][index] = original


if __name__ == "__main__":
    unittest.main()
