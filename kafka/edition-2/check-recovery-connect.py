"""Offline regression for trusted Chapters 071–080. Python 3.11+ and Bash."""
import re
import runpy
import subprocess
import sys
import textwrap
import unittest
from dataclasses import replace
from itertools import product
from pathlib import Path

ROOT = Path(__file__).resolve().parent
NAMES = "incident-closure dispatch-on-call zone-failure-review recovery-objectives offset-translation regional-ownership consumer-game-day regional-outage connect-worker-restart connector-row-lifecycle".split()


def path(n):
    return ROOT / (NAMES[n-71] + ".py")


def blocks(n, language):
    chapter = next(ROOT.glob(f"{n:03}-*.md")).read_text(encoding="utf-8")
    return re.findall(r"^```" + language + r"\n(.*?)^```$", chapter, re.M | re.S)


def invoke(*args, source=None):
    return subprocess.run([sys.executable, *args], input=source, text=True,
                          capture_output=True, timeout=10, cwd=ROOT)


class Review(unittest.TestCase):
    def test_lessons(self):
        count = 0
        for n in range(71, 81):
            outputs = []
            for block in blocks(n, "bash"):
                subprocess.run(["bash", "-n"], input=block, text=True, check=True)
                for command in block.splitlines():
                    interpreter, filename, *args = command.split()
                    self.assertEqual((interpreter, filename), ("python3", path(n).name))
                    result = invoke(filename, *args)
                    self.assertEqual(result.returncode, 0, result.stderr)
                    outputs.append(result.stdout)
                    count += 1
            if n == 72:
                self.assertEqual(len(outputs), 6)
                self.assertIn("14:07 UTC", outputs[3])
                self.assertNotIn("14:08 UTC", outputs[3])
                self.assertIn("14:10 UTC", outputs[4])
                self.assertTrue(all(b.startswith(a) for a, b in zip(outputs, outputs[1:])))
            else:
                self.assertIn(blocks(n, "text")[0], outputs)
        self.assertEqual(count, 25)

    def test_inline(self):
        for n, expected in [(73, ["no headroom", "quorum, p0, p1, p2, no headroom",
                                  "(2, (2, 2, 2), True, 8)"]),
                            (75, ["start=40 replay=e0,e1,e2,e3 skipped=-",
                                  "start=46 replay=- skipped=e4,e5", "start=44 replay=- skipped=-"]),
                            (76, ["DENIED", "DUPLICATE", "HOLD"]),
                            (77, ["WAIT", "RESUME", "ABORT"])]:
            result = invoke("-", source=path(n).read_text() + "\n" + blocks(n, "python")[0])
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.splitlines()[-3:], expected)
        marker = "            log.append"
        injected = textwrap.indent(blocks(80, "python")[0], " " * 12)
        result = invoke("-", "--case", "source", source=path(80).read_text().replace(marker, injected + marker))
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("ValueError: Same event ID with different content", result.stderr)

    def test_closure(self):
        m = runpy.run_path(str(path(71)))
        w, ids, review = m["WINDOWS"], m["EXPECTED"], m["review"]
        self.assertEqual(review(w, ids, ids, True, 13), (5, 0, 0, "REVIEW"))
        for invalid in ([[]], [" "], ["e1", "e1"]):
            self.assertRaises(ValueError, review, w, invalid, ids, True, 13)
        for rows in (w[:-1], w[:3]+w[4:], [], w[:-1]+[replace(w[-1], gap1=11)],
                     w[:-1]+[replace(w[-1], late=5)]):
            self.assertEqual(review(rows, ids, ids, True, 13)[3], "HOLD")
        self.assertRaises(ValueError, review, w, ids, ids, True, 12)
        self.assertEqual(review(w, ids, ids[:-1]+ids[:1], True, 13)[1:], (1, 1, "HOLD"))

    def test_placement(self):
        m = runpy.run_path(str(path(73)))
        for layout in (m["ORIGINAL"], m["REVISED"]):
            pairs = [(i, b) for i, row in enumerate(layout.replicas) for b in row]
            for lost in ((), ("A",), ("B",), ("C",), ("A", "B"), ("A", "C"), ("B", "C"), ("A", "B", "C")):
                for mask in range(512):
                    stale = [pair for j, pair in enumerate(pairs) if mask & (1 << j)]
                    remaining = [p for p, b in pairs if m["BROKERS"][b] not in lost and (p, b) not in stale]
                    self.assertEqual(m["assess"](layout, lost, stale=iter(stale)),
                                     (3-sum(layout.voters.count(z) for z in lost),
                                      tuple(remaining.count(i) for i in range(3)),
                                      bool(set(layout.resolvers)-set(lost)), 48-40*len(lost)))

    def test_recovery(self):
        a, b = (runpy.run_path(str(path(n))) for n in (74, 78))
        for ages in product((None, 0, 120, 121), repeat=3):
            points = {f"p{i}": x for i, x in enumerate(ages) if x is not None}
            for consistent in (True, False):
                expected = max(ages) if consistent and None not in ages else None
                self.assertEqual(a["assess"]({k: -v for k, v in points.items()}, consistent, None),
                                 (expected, None))
                self.assertEqual(b["coverage"](points, consistent), expected)
                for gates in product((False, True), repeat=4):
                    ok = all(gates) and expected is not None and expected <= 120
                    self.assertEqual(b["activate"](*gates, points, consistent), "REVIEW" if ok else "HOLD")
        for t, verdict in [(None, "UNKNOWN"), (1200, "PASS"), (1201, "MISS")]:
            self.assertTrue(b["objectives"](b["POINTS"], t, True).endswith(verdict))

    def test_translation(self):
        m = runpy.run_path(str(path(75)))
        for i, j in product(range(7), repeat=2):
            actual = m["translate"](100+i, m["Sync"](100+j, 40+j))
            self.assertEqual(actual, None if j > i else 40 + min(i, j+1))
        for bad in [39, 47, True, None]:
            self.assertTrue(m["review"](bad).startswith("HOLD"))

    def test_ownership(self):
        m = runpy.run_path(str(path(76)))
        for flags in product((True, False), repeat=4):
            d = m["Exercise"]()
            d.admit("east", 1, "id")
            self.assertRaises(ValueError, d.admit, "east", True, "bad")
            d.pause("east", 1)
            self.assertRaises(ValueError, d.admit, "paused", 2, "bad")
            self.assertEqual(d.activate("paused", 2, m["Evidence"](*flags)), "HOLD")
            self.assertEqual(d.admit("east", 1, "id"), "DENIED")
            self.assertEqual(d.activate("west", 2, m["Evidence"](*flags)), "ACTIVE" if all(flags) else "HOLD")
            if all(flags):
                self.assertEqual(d.admit("west", 2, "id", "changed"), "CONFLICT")
                self.assertEqual(d.admit("west", 2, "id"), "DUPLICATE")
            else:
                self.assertIsNone(d.owner)

    def test_stop(self):
        m = runpy.run_path(str(path(77)))
        for flags in product((True, False), repeat=4):
            for t, gap in product((29, 30, 31, 60), (74, 75, 76)):
                expected = "ABORT" if gap >= 75 or not all(flags) else "WAIT" if t < 30 else "RESUME"
                self.assertEqual(m["decision"](t, gap, *flags), expected)
        for case in ("normal", "slow", "duplicate"):
            self.assertIn("sampled_peak=60 before_processing_peak=62", m["run"](case))
        self.assertIn("ABORT t=40", m["run"]("blind-recovery"))

    def test_connect(self):
        m = runpy.run_path(str(path(79)))
        self.assertIsNone(m["restart"](3, 5, 8, 5))
        self.assertEqual(m["restart"](5, 5, 8, 6), ([6, 7, 8], []))
        self.assertEqual(m["restart"](3, 5, 8, 4), ([4, 5, 6, 7, 8], [4, 5]))
        props = dict(line.split("=") for line in blocks(79, "properties")[0].splitlines())
        self.assertEqual(props.pop("group.id"), "orders-connect-lab")
        self.assertEqual(set(props), {k+".storage.topic" for k in ("config", "offset", "status")})
        self.assertEqual(len(set(props.values())), 3)
        self.assertEqual(blocks(79, "http")[0].splitlines(),
                         ["GET /connectors/orders-source/"+k for k in ("status", "offsets")])

    def test_sqlite(self):
        m = runpy.run_path(str(path(80)))
        data = blocks(80, "json")[0]
        self.assertEqual(m["decode"]("ord-42", data.encode()), m["ROW"])
        for payload in [data.encode("utf-16"), b"{}", b"\xff", b"{", data.replace("{", '{"revision":2,').encode(),
                        data.replace("2599", "true").encode(), data.replace("2599", str(2**63)).encode()]:
            self.assertRaises(ValueError, m["decode"], "ord-42", payload)
        self.assertRaises(ValueError, m["decode"], "other", data.encode())
        for case, offsets in [("normal", [0]), ("source", [0, 1]), ("sink", [0, 0]), ("both", [0, 0, 1])]:
            cursor, size, attempts, position, rows = m["run"](case)
            self.assertEqual((cursor, size, position, rows), (1, max(offsets)+1, max(offsets)+1, [m["ROW"]]))
            self.assertEqual(attempts, list(zip(offsets, ["insert"] + ["replay"]*(len(offsets)-1))))


if __name__ == "__main__":
    unittest.main()
