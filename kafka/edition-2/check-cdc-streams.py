"""Offline regression for trusted Chapters 081–090. Python 3.11+, Bash, jsonschema 4.26.0."""
import json
import re
import runpy
import sqlite3
import subprocess
import sys
import unittest
from contextlib import closing
from importlib.metadata import version
from itertools import combinations, product
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent
NAMES = ("snapshot-handoff", "sink-error-policy", "wal-retention-review", "cdc-recovery-lab",
         "order-contract", "reader-matrix", "streams-partition-trace", "window-join-trace",
         "streams-commit-lab", "stateful-recovery")


def path(n):
    return ROOT / (NAMES[n - 81] + ".py")


def lab(n):
    return runpy.run_path(str(path(n)))


def blocks(n, language):
    chapter = next(ROOT.glob(f"{n:03}-*.md")).read_text(encoding="utf-8")
    return re.findall(r"^```" + language + r"\n(.*?)^```$", chapter, re.M | re.S)


class Review(unittest.TestCase):
    def test_transcripts(self):
        count = 0
        for n in range(81, 91):
            outputs = []
            for block in blocks(n, "bash"):
                subprocess.run(["bash", "-n"], input=block, text=True, check=True)
                for line in block.splitlines():
                    if line == 'python3 -m pip install "jsonschema==4.26.0"':
                        self.assertEqual(version("jsonschema"), "4.26.0")
                        continue
                    command, file, *args = line.split()
                    self.assertEqual((command, file), ("python3", path(n).name))
                    outputs.append(subprocess.check_output([sys.executable, file, *args],
                                                           cwd=ROOT, text=True, timeout=15))
                    count += 1
            for transcript in blocks(n, "text"):
                self.assertIn(transcript, outputs)
        self.assertEqual(count, 27)

    def test_inline(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "order-accepted.schema.json").write_bytes((ROOT / "order-accepted.schema.json").read_bytes())
            for n in (83, 85):
                src = path(n).read_text()
                exercise, = blocks(n, "python")
                marker = '    return "ACCEPT"'
                src = src + "\n" + exercise if n == 83 else src.replace(marker, exercise + marker)
                script = root / path(n).name
                script.write_text(src, encoding="utf-8")
                output = subprocess.check_output([sys.executable, str(script)], text=True).splitlines()
                if n == 83:
                    self.assertEqual(output[-3:], ["ESCALATE: slot 48 min, margin 0 min",
                                                   "ESCALATE: disk 16 min, margin -24 min",
                                                   "REVIEW: disk 64 min, margin 24 min"])
                else:
                    self.assertEqual([x for x in output if x.endswith("ledger mismatch")],
                                     ["zero | REJECT ledger mismatch", "wrong-unit | REJECT ledger mismatch"])
                    self.assertIn("original | ACCEPT", output)

    def test_snapshot(self):
        for case, seqs in (("normal", [3, 4, 5]), ("late", [5]), ("replay", [3, 3, 4, 5])):
            b, start, snap, events, repeats, view, truth = lab(81)["run"](case)
            self.assertEqual((b, start, snap), (2, 4 if case == "late" else 2, [(42, "NEW"), (43, "NEW")]))
            self.assertEqual([e[0] for e in events], seqs)
            self.assertTrue(all(row[-1] != "VOID" for row in events))
            self.assertEqual(repeats, [3] if case == "replay" else [])
            self.assertEqual(truth, {42: "PAID", 44: "NEW"})
            self.assertEqual(view, {42: "NEW"} if case == "late" else truth)

    def test_sink(self):
        m = lab(82)
        for i, failures in product(range(4), range(6)):
            r = m["simulate"](fail_at=10+i, failures=failures)
            self.assertEqual((r.next_offset, r.retries, r.dlq), (14 if failures < 3 else 10+i, min(failures, 2), ()))
        for raw, ordered, ok in product([b'{"id":', b'{}', b'null', b'{"id":" "}', b'{"id":1}',
                                         b'{"id":"x","id":"y"}', b'\xff'], [False, True], [False, True]):
            r = m["simulate"](rows=(m["ROWS"][0], raw, *m["ROWS"][2:]), ordered=ordered, dlq_ok=ok)
            self.assertEqual((r.next_offset, r.dlq), (14, (11,)) if ok and not ordered else (11, ()))
        self.assertEqual(((120-80)*300 + 120*120)/(200-120), 330)

    def test_retention(self):
        m = lab(83)
        for safe, free, needed in product(range(0, 129, 8), range(0, 129, 8), range(0, 65, 4)):
            sample = m["Sample"](safe=safe, free=free, reserve=8, needed=needed, wal_rate=2, disk_rate=3)
            ready = safe >= (needed+1)*2 and free-8 >= (needed+1)*3
            self.assertEqual(m["assess"](sample).startswith("REVIEW"), ready)
        self.assertTrue(m["assess"](m["Sample"](invalidated=True)).startswith("HOLD"))

    def test_receipts(self):
        m = lab(84)
        with closing(sqlite3.connect(":memory:")) as db:
            db.executescript(m["TARGET"])
            original = (3, "c", 43, "NEW")
            for bad in [(None, "c", 43, "NEW"), (True, "c", 43, "NEW"),
                        (3, "c", None, "NEW"), (3, "c", 43, " "), (3, "d", 43, "NEW")]:
                self.assertRaises(ValueError, m["apply"], db, bad)
            self.assertEqual(db.execute("SELECT * FROM receipts").fetchall(), [])
            self.assertEqual(m["rows"](db), [])
            self.assertRaises(InterruptedError, m["apply"], db, original, True)
            self.assertEqual(m["rows"](db), [])
            self.assertEqual(m["apply"](db, original), "applied")
            self.assertEqual(m["apply"](db, original), "duplicate")
            self.assertRaises(ValueError, m["apply"], db, (3, "c", 43, "PAID"))
            self.assertEqual(m["rows"](db), [(43, "NEW")])

    def test_contract(self):
        m = lab(85)
        self.assertEqual(json.loads(blocks(85, "json")[0]), m["ORDER"])
        self.assertEqual(blocks(85, "proto")[0].split(), (ROOT / "order-accepted.proto").read_text().split())
        self.assertIn(json.loads(blocks(85, "json")[1]), json.loads((ROOT / "order-accepted.avsc").read_text())["fields"])
        for value in [0, -1, 2**63-1, 2**63, 1.5, True, None, "10", float(2**53+1)]:
            valid = type(value) is int and 0 <= value < 2**63
            self.assertEqual(m["classify"]("ord-42", dict(m["ORDER"], amount_cents=value)) == "ACCEPT", valid)

    def test_compatibility(self):
        m = lab(86)
        old, new = m["readers"]()
        required = m["readers"](True)[1]
        copy = json.loads(json.dumps(new.schema))
        self.assertEqual(copy["properties"].pop("coupon"), json.loads(blocks(86, "json")[0])["coupon"])
        self.assertEqual(copy, old.schema)
        for value in [None, "", " ", 42, "SAVE5", False]:
            event = dict(m["V1"], coupon=value)
            self.assertFalse(old.is_valid(event))
            for reader in new, required:
                self.assertEqual(reader.is_valid(event), isinstance(value, str) and len(value) > 0)

    def test_retained_coupon(self):
        # Hypothetical history after a policy change, separate from the registry lab.
        m = lab(86)
        latest, earliest = m["readers"]()
        schema = json.loads(json.dumps(earliest.schema))
        schema["properties"]["coupon"] = {"type": "integer"}
        candidate = earliest.evolve(schema=schema)
        retained = dict(m["V1"], coupon="SAVE5")
        for reader, expected in ((earliest, True), (latest, False), (candidate, False)):
            self.assertTrue(reader.is_valid(m["V1"]))
            self.assertEqual(reader.is_valid(retained), expected)
        self.assertTrue(candidate.is_valid(dict(m["V1"], coupon=5)))

    def test_partition(self):
        m = lab(87)
        rows = m["ORDERS"]
        for indexes in combinations(range(5), 2):
            queues = [iter([row for row in rows if row[0] == i]) for i in (0, 1)]
            mixed = [next(queues[int(i in indexes)]) for i in range(5)]
            self.assertEqual(m["trace"](mixed)[1], [{"Bo": 1}, {"Ada": 3, "Cy": 1}])
        self.assertEqual(m["trace"]([(*r[:3], "Ada") for r in rows])[1], [{}, {"Ada": 5}])
        self.assertEqual(m["trace"](rows, False)[1], [{"Ada": 2, "Bo": 1}, {"Ada": 1, "Cy": 1}])

    def test_time(self):
        m = lab(88)
        cap = 2**63 - 1
        with self.assertRaises(OverflowError):
            m["aggregate"]([(0, cap + 1)], 0)
        with self.assertRaises(OverflowError):
            m["aggregate"]([(0, cap), (1, 1)], 0)
        totals, trace = m["aggregate"]([(0, cap), (300, cap), (1, 1)], 0)
        self.assertEqual(totals, {0: cap, 300: cap})
        self.assertFalse(trace[-1][-1])
        for g in range(301):
            totals, _ = m["aggregate"](m["ORDERS"], g)
            self.assertEqual(totals, {0: 3000+700*(g > 0)+300*(g > 120), 300: 1400})
        for before, delta in product((0, 120), range(-121, 122)):
            self.assertEqual(m["eligible"]("o7", 300, "o7", 300+delta, before), -before <= delta <= 120)
        for key in ("", " ", None, 1, True):
            self.assertFalse(m["eligible"](key, 300, key, 300))
        self.assertFalse(m["eligible"]("o7", 300, "o8", 300))

    def test_transaction(self):
        m = lab(89)
        events = m["EVENTS"]
        for pos, phase, protect in product(range(3), ("before", "after"), (True, False)):
            resume, attempts, output, state, effects = m["simulate"](events, pos, phase, protect)
            self.assertEqual(resume[0], pos + int(phase == "after"))
            self.assertEqual(len(attempts), 3 + (phase == "before"))
            self.assertEqual(len(effects), 3 + (phase == "before" and not protect))
            self.assertEqual([o[0] for o in output], [0, 1, 2])
            self.assertEqual(state, {"Ada": 1700, "Bo": 500})
        self.assertRaises(ValueError, m["simulate"], events + (("e1", "Bo", 1),), protected=True)

    def test_restoration(self):
        m = lab(90)
        rows, changes, verify = m["INPUT"], m["CHANGES"], m["verify"]
        chapter = next(ROOT.glob("090-*.md")).read_text(encoding="utf-8")
        manifest = re.findall(r"^\| (\d+) \| (e\d+) \| (\w+) \| ([0-9,]+) \|", chapter, re.M)
        self.assertEqual(rows, tuple((int(i), e, k, int(v.replace(",", ""))) for i, e, k, v in manifest))
        for bad in [(5, "e6", "Ada", 900), (5, "e7", "Ada", 100), (), None]:
            self.assertTrue(verify(rows[:-1]+(bad,), changes, 4).startswith("HOLD"))
        self.assertTrue(verify(rows, changes+((),), 4).startswith("HOLD"))
        self.assertTrue(verify(rows[:4], changes, 4, end=4).startswith("HOLD"))
        for pos in range(7):
            self.assertEqual(verify(rows, changes, pos).startswith("REVIEW"), pos == 4)
        for i in range(6):
            self.assertTrue(verify(rows[:i]+rows[i+1:], changes, 4).startswith("HOLD"))
        for last in [(5, "e5", "Ada", 100), (5, "", "Ada", 100), (5, "e6", "Ada", True)]:
            self.assertTrue(verify(rows[:-1]+(last,), changes, 4).startswith("HOLD"))
        huge = rows[:-1]+((5, "e6", "Ada", 2**63-1),)
        self.assertEqual(verify(huge, changes, 4), "HOLD | SQLite sum overflow")
        with closing(sqlite3.connect(":memory:")) as db:
            db.execute("CREATE TABLE orders(pos, event, customer, cents)")
            db.executemany("INSERT INTO orders VALUES(?,?,?,?)", rows)
            for end, expected in [(4, (1700, 500, 300)), (6, (1800, 700, 300))]:
                self.assertEqual(dict(db.execute(blocks(90, "sql")[0], (end,))), dict(zip(["Ada", "Bo", "Cy"], expected)))


if __name__ == "__main__":
    unittest.main()
