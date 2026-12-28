import unittest
from orders_peak import measure, simulate


class Peak(unittest.TestCase):
    def setUp(self):
        self.b = dict(peak_seconds=1, peak_eps=20, peak_p95_ms=2000,
                      max_freshness_seconds=30)
        self.source = dict.fromkeys(range(20), 0)
        self.done = dict.fromkeys(range(20), 2000)

    def run_case(self):
        return measure(self.source, self.done, 32_000, self.b)

    def test_equal_limits(self):
        self.done[19] = 30_001
        r = self.run_case()
        self.assertEqual((r["p95_ms"], r["max_sampled_age_ms"], r["decision"]),
                         (2000, 30000, "PASS"))

    def test_rank(self):
        self.done[18] = self.done[19] = 2001
        self.assertEqual(self.run_case()["decision"], "HOLD")

    def test_incomplete(self):
        del self.done[12]
        r = self.run_case()
        self.assertEqual((r["pending"], r["p95_ms"], r["decision"]), (1, None, "HOLD"))

    def test_visible_at_tick(self):
        self.done[0] = 31000
        self.assertEqual(self.run_case()["max_sampled_age_ms"], 30000)

    def test_late_oldest(self):
        self.done[0] = 31001
        self.assertEqual(self.run_case()["first_breach_ms"], 31000)

    def test_short_load(self):
        del self.source[0], self.done[0]
        self.assertEqual(self.run_case()["decision"], "HOLD")

    def test_unknown(self):
        self.done[22] = 2000
        with self.assertRaises(ValueError):
            self.run_case()

    def test_bad_clock(self):
        for value in (-1, 32001, True):
            self.done[0] = value
            with self.assertRaises(ValueError):
                self.run_case()

    def test_full_peak(self):
        for stall in (False, True):
            r = measure(*simulate(stall), 901000)
            self.assertEqual((r["orders"], r["p95_ms"], r["pending"]), (360000, 250, 0))
            self.assertEqual(r["decision"], "HOLD" if stall else "PASS")
            self.assertEqual(r["first_breach_ms"], 331000 if stall else None)
