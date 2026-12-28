"""Offline checks for the three-broker order lab."""
import json
import runpy
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
check = runpy.run_path(str(HERE / "orders-replicas.py"))["check"]
brief = json.loads((HERE / "order-brief.json").read_text())


class ReplicaReport(unittest.TestCase):
    def setUp(self):
        self.header = "Topic: orders.accepted\tPartitionCount: 12\tReplicationFactor: 3"
        self.rows = [
            f"\tTopic: orders.accepted\tPartition: {i}\tLeader: 1\tReplicas: 1,2,3"
            "\tIsr: 3,1,2\tElr: \tLastKnownElr: " for i in range(12)
        ]

    def verify(self):
        return check("\n".join([self.header] + self.rows), brief)

    def test_healthy(self):
        self.rows[0] = self.rows[0].replace("1,2,3", "3,2,1")
        self.assertEqual(self.verify(), 12)

    def test_fourth_broker(self):
        self.rows[0] = self.rows[0].replace("1,2,3", "1,2,4").replace("3,1,2", "4,1,2")
        with self.assertRaisesRegex(ValueError, "broker set"):
            self.verify()

    def test_ambiguous(self):
        original = self.rows[0]
        for field in ("Leader: 2", "Adding Replicas: 1,2,3", "Removing Replicas: "):
            with self.subTest(field=field), self.assertRaises(ValueError):
                self.rows[0] = original + "\t" + field
                self.verify()

    def test_deletion(self):
        self.header += "\tMarkedForDeletion: true"
        with self.assertRaises(ValueError):
            self.verify()

    def test_missing_header(self):
        self.header = ""
        with self.assertRaisesRegex(ValueError, "missing topic summary"):
            self.verify()

    def test_summary(self):
        self.header = self.header.replace("12", "11")
        with self.assertRaises(ValueError):
            self.verify()

    def test_missing_partition(self):
        self.rows.pop()
        with self.assertRaises(ValueError):
            self.verify()

    def test_invalid_row(self):
        original = self.rows[0]
        for old, new in [("Leader: 1", "Leader: none"), ("3,1,2", "1,2"),
                         ("3,1,2", ""), ("1,2,3", "1,1,3"), ("Partition: 0", "Partition: 1"),
                         ("orders.accepted", "orders.other")]:
            with self.subTest(new=new), self.assertRaises(ValueError):
                self.rows[0] = original.replace(old, new)
                self.verify()
