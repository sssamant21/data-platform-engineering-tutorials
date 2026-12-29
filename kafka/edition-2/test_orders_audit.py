import sqlite3
import unittest
from orders_audit import decode, reconcile


class Audit(unittest.TestCase):
    def setUp(self):
        self.db = sqlite3.connect(":memory:")
        self.addCleanup(self.db.close)
        self.rows = [dict(event_id=f"e{i}", order_id=f"o{i}", amount_cents=a, currency="USD")
                     for i, a in enumerate([2599, 2599, 802])]
        self.events = [dict(key=r["order_id"], value=r.copy()) for r in self.rows]

    def audit(self):
        return reconcile(self.rows, self.events, self.db)

    def test_restart(self):
        self.assertEqual(self.audit(), dict(deliveries=3, orders=3, repeats=0, usd_cents=6000))
        self.assertEqual(self.audit()["repeats"], 3)

    def test_repeat(self):
        self.events.append(self.events[0])
        self.assertEqual(self.audit()["repeats"], 1)

    def test_equal_total_gap(self):
        self.events[1] = self.events[0]
        with self.assertRaisesRegex(ValueError, "missing"):
            self.audit()

    def test_stale_sink_cannot_hide_gap(self):
        self.audit()
        self.events.pop()
        with self.assertRaisesRegex(ValueError, "missing"):
            self.audit()

    def test_delivery_contract(self):
        for extra in [dict(headers=["unexpected"]), dict(offset=2),
                      dict(partition=12, offset=1), dict(partition=1, offset=False),
                      dict(partition=0, offset=-1)]:
            with self.subTest(extra=extra), self.assertRaises(ValueError):
                reconcile(self.rows, [self.events[0] | extra] + self.events[1:], self.db)
        self.events[0].update(partition=11, offset=0)
        self.assertEqual(self.audit()["orders"], 3)

    def test_key(self):
        self.events[0]["key"] = "wrong"
        with self.assertRaisesRegex(ValueError, "key"):
            self.audit()

    def test_contract(self):
        for change in [dict(amount_cents=True), dict(amount_cents=-1), dict(currency="EUR"),
                       dict(extra=1), dict(amount_cents=2600), dict(event_id="unknown")]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                self.events[0]["value"] = self.rows[0] | change
                self.audit()

    def test_duplicate_field(self):
        with self.assertRaises(ValueError):
            decode('{"amount_cents":10,"amount_cents":11}')

    def test_bad_source(self):
        self.rows[1]["order_id"] = "o0"
        with self.assertRaises(ValueError):
            self.audit()

    def test_total_range(self):
        for i, amount in enumerate([2**63 - 1, 1, 0]):
            self.rows[i]["amount_cents"] = self.events[i]["value"]["amount_cents"] = amount
        with self.assertRaisesRegex(ValueError, "integer range"):
            self.audit()
        self.assertEqual(self.db.execute("SELECT count(*) FROM sqlite_master").fetchone(), (0,))
        self.rows[1]["amount_cents"] = self.events[1]["value"]["amount_cents"] = 0
        self.assertEqual(self.audit()["usd_cents"], 2**63 - 1)

    def test_drift(self):
        self.audit()
        self.db.execute("UPDATE dashboard SET n=7")
        with self.assertRaisesRegex(ValueError, "dashboard"):
            self.audit()

    def test_rollback(self):
        self.audit()
        self.db.executescript("""
            DELETE FROM applied;
            UPDATE dashboard SET n=0,cents=0;
            CREATE TRIGGER stop BEFORE UPDATE ON dashboard
            BEGIN SELECT RAISE(ABORT,'interruption'); END;
        """)
        with self.assertRaises(sqlite3.IntegrityError):
            self.audit()
        self.assertEqual(self.db.execute("SELECT count(*) FROM applied").fetchone(), (0,))


if __name__ == "__main__":
    unittest.main()
