import unittest
from measure_093 import measure, START, ACCEPTED, CHECKPOINTS


def sample(ids="AC", end=ACCEPTED, rows=CHECKPOINTS, complete=True):
    return measure(START, end, rows, list(ids), complete=complete)


class DrillTests(unittest.TestCase):
    def test_clock_format(self):
        for value in ("2026-01-01X12:08:30Z", "2026-01-01T12:08:30.0000009Z",
                      "2026-01-01T12:08:30+00:00:00.5", None):
            with self.subTest(value=value):
                self.assertRaises(ValueError, measure, value, None, [], [], complete=True)
        self.assertEqual(sample(end="2026-01-01T12:08:30.125+00:00")["recovery_seconds"], 510.125)

    def test_blank_operation(self):
        self.assertRaises(ValueError, sample, ids=[" "], rows=[(" ", START)])

    def test_numeric_aliases(self):
        for alias in (True, 1.0):
            with self.subTest(alias=alias):
                self.assertRaises(ValueError, sample, ids=[alias], rows=[(1, START)])
                self.assertRaises(ValueError, sample, ids=[1], rows=[(alias, START)])

    def test_integer_id(self):
        self.assertEqual(sample(ids=[1], rows=[(1, START)])["point_age_seconds"], 0)
        self.assertRaises(ValueError, sample, ids=["1"], rows=[(1, START)])

    def test_gap(self):
        self.assertEqual(sample(), {"point_age_seconds": 20, "recovery_seconds": 510,
                                    "known_missing": ["B"]})

    def test_missing_tail(self):
        self.assertEqual(sample("AB")["point_age_seconds"], 10)

    def test_checkpoint_age_even_when_no_known_loss(self):
        self.assertEqual(sample("ABC")["point_age_seconds"], 5)

    def test_no_boundary(self):
        self.assertIsNone(sample("BC")["point_age_seconds"])

    def test_unknown_ledger(self):
        self.assertIsNone(sample(complete=False)["point_age_seconds"])

    def test_unrestored(self):
        self.assertIsNone(sample(end=None)["recovery_seconds"])

    def test_negative_duration(self):
        self.assertRaises(ValueError, sample, end=CHECKPOINTS[0][1])

    def test_missing_zone(self):
        self.assertRaises(ValueError, sample, end=ACCEPTED[:-1])

    def test_duplicate(self):
        self.assertRaises(ValueError, sample, rows=CHECKPOINTS + [("A", START)])

    def test_duplicate_recovered(self):
        self.assertRaises(ValueError, sample, "AABC")

    def test_one_pass_export(self):
        result = measure(START, ACCEPTED, CHECKPOINTS, iter(["C", "A"]), complete=True)
        self.assertEqual(result, sample("AC"))
        with self.assertRaises(ValueError):
            measure(START, ACCEPTED, CHECKPOINTS, iter(["X", "A", "B", "C"]), complete=True)

    def test_raw_string_is_not_an_export(self):
        self.assertRaises(ValueError, measure, START, ACCEPTED, CHECKPOINTS, "ABC", complete=True)

    def test_unknown_id(self):
        self.assertRaises(ValueError, sample, ids="AX")

    def test_reversed(self):
        self.assertRaises(ValueError, sample, rows=CHECKPOINTS[::-1])

    def test_late(self):
        self.assertRaises(ValueError, sample, rows=CHECKPOINTS + [("D", ACCEPTED)])


if __name__ == "__main__":
    unittest.main()
