from pathlib import Path
import runpy
import unittest

budget = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                            "scripts/056-connection-budget.py"))["budget"]


class Budget(unittest.TestCase):
    def calc(self, *pools):
        return budget(300, 3, 5, 32, 20, pools)

    def test_example(self):
        self.assertEqual(self.calc((2, 4, 20, 5)), dict(ordinary_slots=292,
            pooled_budget=240, normal_bound=160, reserve_extra=40, pooled_bound=200,
            margin=40, within_bound=True))

    def test_rollout(self):
        self.assertEqual(self.calc((3, 4, 20, 5))["margin"], -60)

    def test_mixed(self):
        self.assertEqual(self.calc((2, 2, 10, 1), (1, 1, 7, 0))["pooled_bound"], 51)

    def test_boundary(self):
        self.assertTrue(self.calc((2, 4, 30, 0))["within_bound"])

    def test_reserve_excess(self):
        self.assertFalse(self.calc((2, 4, 30, 1))["within_bound"])

    def test_direct_excess(self):
        self.assertFalse(budget(10, 1, 0, 1, 9, [(1, 1, 1, 0)])["within_bound"])

    def test_empty(self):
        self.assertRaises(ValueError, self.calc)

    def test_invalid_pools(self):
        for row in [(0, 1, 1, 0), (1, 0, 1, 0), (1, 1, 0, 0), (1, 1, 1, -1)]:
            with self.subTest(row=row):
                self.assertRaises(ValueError, self.calc, row)

    def test_invalid_slots(self):
        for args in [(3, 2, 1, 0, 0), (10, -1, 0, 0, 0), (10, 1, 0, -1, 0),
                     (10, 1, 0, 0, -1), (10, 1, 0, 0, True)]:
            with self.subTest(args=args):
                self.assertRaises(ValueError, budget, *args, [(1, 1, 1, 0)])
