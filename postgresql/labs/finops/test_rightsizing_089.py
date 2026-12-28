import csv
import io
import unittest
from pathlib import Path
from rightsizing_089 import compare, ITEMS


class Economics(unittest.TestCase):
    def setUp(self):
        path = Path(__file__).with_name("089-rightsizing-scenario-model.csv")
        with path.open(encoding="utf-8", newline="") as stream:
            self.rows = list(csv.DictReader(stream))
        for row in self.rows:
            for key in ITEMS:
                row[key + "_monthly_usd"] = "0"
            row.update(compute_monthly_usd="600", storage_monthly_usd="400",
                       successful_business_operations="2000000", one_time_migration_usd="0")
        self.option = self.rows[1]
        self.option.update(compute_monthly_usd="450", other_operations_monthly_usd="50",
                           one_time_migration_usd="300")

    def model(self):
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=self.rows[0].keys())
        writer.writeheader()
        writer.writerows(self.rows)
        buf.seek(0)
        return compare(buf)["smaller_compute"]

    def test_unclosed_final_quote(self):
        buf = io.StringIO()
        writer = csv.DictWriter(buf, fieldnames=self.rows[0].keys())
        writer.writeheader()
        writer.writerows(self.rows)
        truncated = buf.getvalue().rstrip("\r\n") + '"3'
        with self.assertRaises(csv.Error):
            compare(io.StringIO(truncated))

    def test_net(self):
        self.assertEqual(self.model(), (900, 100, 900, 3, 450))

    def test_loss(self):
        self.option["other_operations_monthly_usd"] = "200"
        self.assertEqual(self.model()[1:4], (-50, -900, None))

    def test_flat(self):
        self.option["other_operations_monthly_usd"] = "150"
        self.assertIsNone(self.model()[3])

    def test_free_transition(self):
        self.option["one_time_migration_usd"] = "0"
        self.assertEqual(self.model()[3], 0)

    def test_bad_amount(self):
        for value in ("", "-1", "NaN", "Infinity"):
            self.option["network_monthly_usd"] = value
            self.assertRaises(ValueError, self.model)

    def test_credit_requires_reconciliation(self):
        self.option["storage_monthly_usd"] = "-20"
        self.assertRaises(ValueError, self.model)

    def test_volume(self):
        for value in ("0", "1.5", "2000001"):
            self.option["successful_business_operations"] = value
            self.assertRaises(ValueError, self.model)

    def test_duplicate(self):
        self.option["scenario"] = "baseline"
        self.assertRaises(ValueError, self.model)

    def test_missing(self):
        self.rows.pop()
        self.assertRaises(ValueError, self.model)

    def test_baseline(self):
        self.rows[0]["one_time_migration_usd"] = "1"
        self.assertRaises(ValueError, self.model)

    def test_stale_total(self):
        self.option["total_monthly_usd"] = "1"
        self.assertEqual(self.model()[0], 900)


if __name__ == "__main__":
    unittest.main()
