import json
import unittest
from orders_recovery import HERE, evaluate, unique


class Recovery(unittest.TestCase):
    def setUp(self):
        self.runs = json.loads((HERE / "orders-recovery.json").read_text(), object_pairs_hook=unique)
        self.run_data = self.runs["baseline"]
        self.parts = self.run_data["complete_through"]
        self.times = self.run_data["timeline"]

    def test_scenarios(self):
        for case, expected in {"baseline": (45, 840, "PASS"), "stale": (75, 840, "HOLD"),
                               "slow": (45, 930, "HOLD"), "unknown": (None, None, "HOLD")}.items():
            r = evaluate(self.runs[case])
            self.assertEqual((r["exposure_s"], r["verified_restore_s"], r["decision"]), expected)

    def test_exact_limits_and_tie(self):
        self.parts["1"] = self.parts["7"] = -60
        self.times["service_verified"] = 900
        r = evaluate(self.run_data)
        self.assertEqual((r["limiting_partitions"], r["decision"]), ([1, 7], "PASS"))

    def test_both_missed(self):
        self.parts["7"] = -61
        self.times["service_verified"] = 901
        self.assertEqual(evaluate(self.run_data)["reasons"], ["RPO exceeded", "RTO exceeded"])

    def test_late_and_incomplete(self):
        self.times["fenced"] = None
        self.times["service_verified"] = 901
        result = evaluate(self.run_data)
        self.assertIsNone(result["verified_restore_s"])
        self.assertEqual(result["reasons"], ["unverified fenced", "RTO exceeded"])

    def test_missing_gate(self):
        for step in self.times:
            with self.subTest(step=step):
                data = dict(self.run_data, timeline=self.times | {step: None})
                self.assertIsNone(evaluate(data)["verified_restore_s"])
                self.assertEqual(evaluate(data)["decision"], "HOLD")

    def test_wrong_partition_set(self):
        self.parts["12"] = self.parts.pop("7")
        with self.assertRaises(ValueError):
            evaluate(self.run_data)

    def test_invalid_boundary(self):
        for invalid in (1, False, -1.2, "-5"):
            self.parts["7"] = invalid
            with self.assertRaises(ValueError):
                evaluate(self.run_data)

    def test_sequence(self):
        for invalid in (-1, 500, True):
            self.times["fenced"] = invalid
            with self.assertRaises(ValueError):
                evaluate(self.run_data)

    def test_duplicate_evidence(self):
        with self.assertRaises(ValueError):
            json.loads('{"7":-80,"7":-5}', object_pairs_hook=unique)
