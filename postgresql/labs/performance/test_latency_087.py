import tempfile
import unittest
from pathlib import Path
from latency_087 import summarize


class LogTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        self.a = self.root / "txn.123"
        self.b = self.root / "txn.123.1"
        self.a.write_text("0 1 2000 0 123 10\n")
        self.b.write_text("1 1 4000 0 123 20\n")

    def test_units(self):
        self.assertEqual(summarize(self.root)["p50_ms"], 2)

    def test_rank(self):
        self.a.write_text("".join(f"0 {i} {i*1000} 0 123 1\n" for i in range(1,100)))
        self.b.write_text("1 1 100000 0 123 2\n")
        r = summarize(self.root)
        self.assertEqual((r["p95_ms"], r["p99_ms"]), (95, 99))

    def test_failures(self):
        self.b.write_text("".join(f"1 {i} {x} 0 123 1\n" for i,x in
                                  enumerate(["failed","deadlock","serialization"])))
        self.assertEqual(summarize(self.root)["attempt_error_pct"], 75)

    def test_rate(self):
        self.a.write_text("0 1 5000 0 123 1 1000\n0 2 failed 0 123 3 100\n")
        self.b.write_text("1 1 skipped 0 123 1 500\n1 2 3000 0 123 2 100\n")
        self.assertRaises(ValueError, summarize, self.root)
        r = summarize(self.root, rate=True)
        self.assertEqual(r["successful_schedule_lag_p95_ms"], 1)
        self.assertEqual((r["skipped"], r["unserved_pct"], r["p99_ms"]), (1,50,5))

    def test_rate_mode_requires_lag(self):
        self.assertRaises(ValueError, summarize, self.root, rate=True)

    def test_seven_fields_require_explicit_mode(self):
        for path in (self.a, self.b):
            path.write_text("0 1 2000 0 123 1 2\n")
        self.assertRaises(ValueError, summarize, self.root)

    def test_copied_worker(self):
        self.b.write_bytes(self.a.read_bytes())
        self.assertRaisesRegex(ValueError, "multiple worker", summarize, self.root)

    def test_cut_final_field(self):
        self.b.write_text("1 1 4000 0 123 2")
        self.assertRaisesRegex(ValueError, "Incomplete", summarize, self.root)

    def test_missing(self):
        self.a.unlink()
        self.assertRaises(ValueError, summarize, self.root)

    def test_mixed(self):
        self.b.rename(self.root / "txn.456.1")
        self.assertRaises(ValueError, summarize, self.root)

    def test_empty(self):
        self.b.write_text("")
        self.assertRaises(ValueError, summarize, self.root)

    def test_invalid(self):
        for value in ("skipped", "-2", "bad", "3 4 5"):
            self.b.write_text(f"1 1 {value} 0 123 1\n")
            self.assertRaises(ValueError, summarize, self.root)

    def test_no_success(self):
        for log in (self.a, self.b):
            log.write_text("0 1 failed 0 123 1\n")
        self.assertRaises(ValueError, summarize, self.root)


if __name__ == "__main__":
    unittest.main()
