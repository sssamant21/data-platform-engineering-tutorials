"""Offline regression for 111–120. Run only from a trusted checkout."""
import json
import os
import re
import runpy
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent
os.chdir(ROOT)
os.environ["PYTHONDONTWRITEBYTECODE"] = "1"
docs = {n: next(ROOT.glob(f"{n}-*.md")).read_text() for n in range(111, 121)}
blocks = {n: re.findall(r"^```bash\n(.*?)^```", doc, re.M | re.S)
          for n, doc in docs.items()}


def shell(code):
    return subprocess.run(["bash", "-eu", "-o", "pipefail"], input=code,
                          capture_output=True, text=True, check=True).stdout


class Capstone(unittest.TestCase):
    def test_shell(self):
        self.assertEqual(sum(map(len, blocks.values())), 20)
        for group in blocks.values():
            for code in group:
                subprocess.run(["bash", "-n"], input=code, text=True, check=True)
        for n in range(111, 116):
            expected = re.search(r"```text\n(.*?)```", docs[n], re.S)[1]
            self.assertEqual(shell(blocks[n][0]), expected)

    def test_permissions(self):
        m = runpy.run_path("gcp-access.py")
        rules = m["Rules"](True, frozenset({"Read", "Describe"}), frozenset({"Describe"}))
        self.assertEqual(m["review"](m["Sample"](group=rules)), "DENY group Describe")

    def test_untyped_acl(self):
        m = runpy.run_path("gcp-access.py")
        for covered, allow in [("false", m["GROUP"].allow), (1, m["GROUP"].allow),
                               (True, "Read Describe")]:
            rules = m["Rules"](covered, allow)
            self.assertEqual(m["review"](m["Sample"](group=rules)), "UNKNOWN group Describe")

    def test_unresolved_evidence(self):
        a = runpy.run_path("gcp-access.py")
        for bad in ("WRITE", "All", 1):
            rules = a["Rules"](True, a["TOPIC"].allow | {bad})
            self.assertEqual(a["review"](a["Sample"](topic=rules)), "UNKNOWN topic Describe")
        r = runpy.run_path("gcp-review.py")
        self.assertEqual(r["cleanup"](r["SHARED"] | {"test-grnat"}, True, "succeeded"),
                         "UNKNOWN inventory")
        with self.assertRaises(ValueError):
            r["at_risk"]({False: r["ZONES"], **dict(list(r["HEALTHY"].items())[1:])}, "A")
        m = runpy.run_path("gcp-capacity.py")
        with self.assertRaises(ValueError):
            m["summarize"]({False: m["BEFORE"][0], 1: m["BEFORE"][1], 2: m["BEFORE"][2]})

    def test_inventory(self):
        m = runpy.run_path("gcp-provision.py")
        for count in range(12):
            result = m["review"](m["Plan"](free_ips=(4,) * count))
            self.assertEqual(result == "REVIEW", 1 <= count <= 10)
        self.assertEqual(m["review"](m["Plan"](45, 184, (5, 4))), "REVIEW")
        self.assertEqual(runpy.run_path("gcp-capacity.py")["quota_gap"](9, 4, 13), 0)
        r = runpy.run_path("gcp-review.py")
        self.assertEqual([z for z in "ABC" if r["at_risk"](
            r["HEALTHY"] | {4: frozenset("AC")}, z)], ["A", "C"])

    def test_budget(self):
        p = json.loads(Path("order-brief.json").read_text())
        calc = runpy.run_path("order-brief.py")["calculate"]
        _, events, _, rate = calc(p)
        self.assertEqual(rate, 4875)
        for seconds, minimum in [(1800, 9750), (3300, 5319)]:
            self.assertEqual(calc(p | {"replay_deadline_seconds": seconds})[-1], minimum)
        reads = events + 900 * p["peak_eps"] + 2700 * p["baseline_eps"]
        self.assertEqual(reads - 5000 * 3600, 180000)
        self.assertEqual(reads, 5050 * 3600)
        available = p["replay_deadline_seconds"] - 300
        live = p["peak_seconds"] * p["peak_eps"] + (
            available - p["peak_seconds"]) * p["baseline_eps"]
        self.assertEqual(events + live, 5500 * available)
        self.assertIn("5,500 reads/s", docs[120])

    def test_cdc(self):
        from orders_audit import fields
        row = json.loads(re.search(r"```json\n(.*?)```", docs[115], re.S)[1])
        self.assertEqual(fields(row), ("evt-42-1", "ord-42", 2599))
        c = json.loads(Path("orders-cdc.json").read_text())["config"]
        self.assertEqual(c["transforms"], "unwrap,key,scalar,route,dropContext")
        self.assertEqual(c["transforms.dropContext.type"],
                         "org.apache.kafka.connect.transforms.DropHeaders")
        self.assertCountEqual(c["transforms.dropContext.headers"].split(","), [
            "__debezium.context.connectorLogicalName",
            "__debezium.context.taskId",
            "__debezium.context.connectorName",
        ])
        self.assertEqual(c["producer.override.acks"], "all")
        self.assertTrue(re.fullmatch(c["table.include.list"], "checkout.outbox"))
        self.assertFalse(re.fullmatch(c["table.include.list"], "checkoutXoutbox"))
        topic = c["topic.prefix"] + ".checkout.outbox"
        self.assertEqual(re.sub(c["transforms.route.regex"],
                                c["transforms.route.replacement"], topic), "orders.accepted")
        self.assertIn("CREATE PUBLICATION " + c["publication.name"] + " FOR TABLE checkout.outbox",
                      Path("orders-source.sql").read_text())

    def test_stall(self):
        for n in (118, 120):
            r = json.loads(shell(blocks[n][1]))
            self.assertEqual((r["orders"], r["p95_ms"], r["max_sampled_age_ms"],
                              r["first_breach_ms"], r["decision"]),
                             (360000, 250, 40000, 331000, "HOLD"))


if __name__ == "__main__":
    unittest.main()
