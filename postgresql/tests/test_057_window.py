from pathlib import Path
import runpy
import unittest

summarize = runpy.run_path(str(Path(__file__).resolve().parents[1] /
                              "scripts/057-pool-window.py"))["summarize"]


class Window(unittest.TestCase):
    def setUp(self):
        self.a = dict(instance="one", database="app", generation="boot1", time_ms=1000,
                      total_xact_count=3, total_xact_time=200, total_server_assignment_count=2,
                      total_wait_time=100)
        self.b = dict(self.a, time_ms=11000, total_xact_count=1003, total_xact_time=20000200,
                      total_server_assignment_count=502, total_wait_time=1500100)

    def reject(self, **kwargs):
        self.assertRaises(ValueError, summarize, self.a, dict(self.b, **kwargs))

    def test_different_denominators(self):
        self.assertEqual(summarize(self.a, self.b), dict(transactions_per_second=100,
            mean_transaction_ms=20, mean_wait_per_assignment_ms=3,
            completed_transaction_seconds_per_second=2))

    def test_no_activity(self):
        r = summarize(self.a, dict(self.a, time_ms=1200))
        self.assertIsNone(r["mean_transaction_ms"])
        self.assertIsNone(r["mean_wait_per_assignment_ms"])

    def test_pinned_session(self):
        r = summarize(self.a, dict(self.b, total_server_assignment_count=2,total_wait_time=100))
        self.assertEqual(r["transactions_per_second"], 100)
        self.assertIsNone(r["mean_wait_per_assignment_ms"])

    def test_instance(self): self.reject(instance="two")
    def test_generation(self): self.reject(generation="boot2")
    def test_db(self): self.reject(database="other")
    def test_reset(self): self.reject(total_wait_time=0)
    def test_boolean(self): self.reject(total_xact_count=True)
    def test_time(self): self.reject(time_ms=1000)
    def test_reverse(self): self.reject(time_ms=999)
    def test_missing_id(self): self.reject(instance=" ")
    def test_unmatched_wait(self): self.reject(total_server_assignment_count=2)
    def test_unmatched_time(self): self.reject(total_xact_count=3)

    def test_missing_counter(self):
        del self.b["total_server_assignment_count"]
        self.assertRaises(ValueError, summarize, self.a, self.b)
