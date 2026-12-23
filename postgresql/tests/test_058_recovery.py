import json
import runpy
import unittest
from pathlib import Path

lab = runpy.run_path(str(Path(__file__).resolve().parents[1] / "scripts/058-recovery.py"))


class Recovery(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(run="trial", elapsed_ms=t, pool="ch058_tx", user="ch058_app",
                     cl_waiting=0, sv_active=0, client_backends=3, abandoned_transactions=0,
                     unexpected_errors=0, admin_ok=True, direct_ok=True, pooled_ok=True,
                     lock_free=True) for t in (0, 5000, 15000)]

    def invalid(self, **changes):
        self.rows[1].update(changes)
        self.assertRaises(ValueError, lab["assess"], self.rows, "trial", 3)

    def test_boundaries(self):
        self.assertIn("require review", lab["assess"](self.rows, "trial", 3))

    def test_waiter(self): self.invalid(cl_waiting=1)
    def test_busy(self): self.invalid(sv_active=1)
    def test_abandoned(self): self.invalid(abandoned_transactions=1)
    def test_errors(self): self.invalid(unexpected_errors=1)
    def test_budget(self): self.invalid(client_backends=4)
    def test_no_observer(self): self.invalid(client_backends=0)
    def test_wrong_run(self): self.invalid(run="other")
    def test_pool(self): self.invalid(pool="other")
    def test_login(self): self.invalid(user="other")
    def test_numeric_boolean(self): self.invalid(cl_waiting=False)
    def test_fake_success(self): self.invalid(pooled_ok=1)
    def test_interval(self): self.invalid(elapsed_ms=4000)
    def test_lock(self): self.invalid(lock_free=False)
    def test_admin(self): self.invalid(admin_ok=False)

    def test_missing(self):
        del self.rows[1]["direct_ok"]
        self.invalid()

    def test_incomplete(self):
        self.rows.pop()
        self.invalid()

    def test_duplicate(self):
        self.assertRaises(ValueError, json.loads, '{"a":1,"a":2}', object_pairs_hook=lab["unique"])
