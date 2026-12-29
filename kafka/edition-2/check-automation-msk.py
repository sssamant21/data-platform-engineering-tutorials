"""Offline checks for trusted Chapters 091–100. Linux, Bash, Coreutils, Git and Python 3.11+."""
import re
import runpy
import subprocess
import unittest
from dataclasses import replace
from decimal import Decimal
from itertools import product
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parent


def blocks(n, language):
    doc = next(ROOT.glob(f"{n:03}-*.md")).read_text(encoding="utf-8")
    return re.findall(r"^```" + language + r"\n(.*?)^```$", doc, re.M | re.S)


def lesson(name):
    return runpy.run_path(str(ROOT / (name + ".py")))


def shell(block, cwd=ROOT):
    return subprocess.run(["bash"], input=block, capture_output=True, text=True, timeout=30, cwd=cwd)


class Review(unittest.TestCase):
    def test_examples(self):
        count = 0
        for n in range(92, 101):
            outputs = []
            for block in blocks(n, "bash"):
                subprocess.run(["bash", "-n"], input=block, text=True, check=True)
                count += 1
                if block.lstrip().startswith("aws "):
                    continue  # Regional version query needs an authorized account.
                result = shell(block)
                self.assertEqual(result.returncode, 0, result.stderr)
                outputs.append(result.stdout)
            for transcript in blocks(n, "text"):
                if transcript.startswith("2 MiB/s"):
                    self.assertEqual(2 * 86400 * 3 / 1024, 506.25)
                    self.assertEqual(506.25 / 3 - 150, 18.75)
                else:
                    self.assertTrue(any(out.endswith(transcript) for out in outputs), transcript)
            if n == 92:
                self.assertEqual(re.findall(r"exit=(\d+)", outputs[1]), list("012223"))
        self.assertEqual(count, 13)

    def test_toil(self):
        self.assertEqual([n * (6-1)-15 for n in (20, 5)], [85, 10])
        self.assertEqual((round(240/85, 1), 240/10), (2.8, 24))

    def test_inventory(self):
        m = lesson("terraform-review")
        address, row = m["DISK"], m["CHANGES"][0]
        for identity, writers, actions in product(
                ("disk", "", " ", None), (["tf-lab"], ["tf-lab", "other"]),
                (["no-op"], ["update"], ["delete", "create"], ["create", "delete"], ["forget"])):
            change = row | {"change": {"actions": actions}}
            found = m["review"]([change], {address: (identity, "tf-lab", writers)})
            self.assertEqual(not found, identity == "disk" and len(writers) == 1 and actions[0] in ("no-op", "update"))
        self.assertTrue(m["review"]([row], {address: ()}))

    def test_ownership_aliases(self):
        m = lesson("terraform-review")
        for address, identity in [("", "disk"), (" disk", "disk"), ("disk", "disk ")]:
            self.assertTrue(m["review"](
                [{"address": address, "change": {"actions": ["no-op"]}}],
                {address: (identity, "tf-lab", ["tf-lab"])}))

    def test_generations(self):
        m = lesson("reconciliation-trace")
        for field in ("uid", "topic_id"):
            for value in (None, "", "recreated"):
                self.assertEqual(m["diagnose"](replace(m["BASE"], **{field: value})), "CHECK TARGET")
        for a, b in product((None, 0, True, 1, 8, 8.0), repeat=2):
            result = m["diagnose"](replace(m["BASE"], generation=a, observed=b))
            valid = type(a) is int and type(b) is int and a == b and a > 0
            self.assertEqual(result == "VERIFIED SAMPLE", valid)

    def test_correction(self):
        correction = blocks(95, "bash")[1]
        with TemporaryDirectory() as tmp:
            copyfile(ROOT / "topic-policy.py", Path(tmp) / "topic-policy.py")
            fixture = Path(tmp) / "orders-candidate.json"
            raw = (ROOT / fixture.name).read_text()
            fixture.write_text(raw)
            changed = correction.replace("with TemporaryDirectory()", 'candidate["spec"]["replicas"] = 1\nwith TemporaryDirectory()')
            failure = shell(changed, tmp)
            self.assertNotEqual(failure.returncode, 0)
            self.assertIn("REJECT root.spec.replicas value", failure.stdout)
            fixture.write_text(raw.replace('"replicas": 3', '"replicas": 1, "replicas": 3'))
            failure = shell(correction, tmp)
            self.assertNotEqual(failure.returncode, 0)
            self.assertIn("duplicate key", failure.stderr)

    def test_policy_fields(self):
        import json
        m = lesson("topic-policy")
        raw = json.dumps(m["APPROVED"])
        for old, replacement in [
                ('"retention.ms": 172800000', '"retention.ms": 3600000, "retention.ms": 172800000'),
                ('"partitions": 12', '"partitions": NaN'),
                ('"replicas": 3', '"replicas": Infinity')]:
            self.assertEqual(m["check"](raw.replace(old, replacement))[0], 2)

    def test_release(self):
        m = lesson("release-recovery")
        base = dict(target=m["TARGET"], revision="test", sync="Synced", live_ms=172800000,
                    generation=11, observed=11, ready="True", effective_ms=172800000,
                    probes=[True]*3, earliest=dict.fromkeys(range(12), 900),
                    ends=dict.fromkeys(range(12), 1500), sink=["order-1", "order-2", "order-3"])
        for p, first, end in product(range(12), (999, 1000, 1001), (999, 1000, 1001)):
            s = base | {"earliest": base["earliest"] | {p: first}, "ends": base["ends"] | {p: end}}
            expected = ("HOLD incomplete evidence" if first > end else
                        f"ESCALATE p{p} [1000,{first})" if first > 1000 else
                        "HOLD replay end" if end <= 1000 else "PASS sampled recovery")
            self.assertEqual(m["decision"]("test", s), expected)
        for p in range(12):
            for field in ("earliest", "ends"):
                offsets = {k: v for k, v in base[field].items() if k != p}
                self.assertEqual(m["decision"]("test", base | {field: offsets}),
                                 "HOLD incomplete evidence")
        for index in range(3):
            target = list(base["target"])
            target[index] = "recreated"
            self.assertEqual(m["decision"]("test", base | {"target": tuple(target)}), "HOLD target identity")
        for field in base:
            self.assertTrue(m["decision"]("test", {k:v for k,v in base.items() if k != field}).startswith("HOLD"))
        for invalid in ({"generation": None, "observed": None}, {"probes": [1, 1, 1]},
                        {"ends": {}}, {"sink": ["order-1"] * 3}):
            self.assertTrue(m["decision"]("test", base | invalid).startswith("HOLD"))

    def test_isr(self):
        assess = lesson("replica-zones")["assess"]
        for placement, mask, lost, minimum in product(product("ABC", repeat=3), range(8), "ABC", (1, 2, 3)):
            isr = {i for i in range(3) if mask & (1 << i)}
            remaining = isr - {i for i, z in enumerate(placement) if z == lost}
            expected = "NO_ISR" if not remaining else "THRESHOLD_MET" if len(remaining) >= minimum else "BELOW_MIN"
            self.assertEqual(assess("".join(placement), isr, lost, minimum), expected)

    def test_permissions(self):
        m = lesson("client-path")
        pairs = sorted(m["REQUIRED"])
        for mask in range(32):
            grants = frozenset(pair for i, pair in enumerate(pairs) if mask & (1 << i))
            sample = m["Evidence"](grants=grants)
            result = m["diagnose"](sample)
            self.assertEqual(result == "PASS sample", mask == 31)
            self.assertEqual(m["diagnose"](replace(sample, leader="tcp")), "CHECK leader tcp")
        self.assertEqual(m["diagnose"](m["Evidence"](grants=None)), "UNKNOWN permissions")

    def test_volume(self):
        size = lesson("msk-storage")["size"]
        self.assertEqual(size(2560, 48, 660)[2], Decimal("0.125"))
        for hours, minimum in ((48, 660), (60, 811)):
            for volume in range(500, 901):
                self.assertEqual(size(2560, hours, volume)[2] >= 0, volume >= minimum)

    def test_spend(self):
        m = lesson("msk-spend")
        sample = m["DURING"].copy()
        sample[2] = sample[2]._replace(user=65.125, system=9.25)
        self.assertEqual(m["summarize"](sample)[3:], (2, 74.375))
        for bad in (float("nan"), float("inf"), -0.5, True, None, "1"):
            self.assertRaises(ValueError, m["summarize"], sample | {2:sample[2]._replace(user=bad)})
        self.assertEqual((6.5 - 2.5) / 2.5, 1.6)
        for hour in range(1, 720):
            subtotal = m["monthly_cost"](3, Decimal("0.20"), [(hour, 700), (720-hour, 800)])
            expected = Decimal(672) - Decimal(hour) / 24
            self.assertLess(abs(subtotal-expected), Decimal("0.000001"))
        self.assertRaises(ValueError, m["summarize"], {True:m["BEFORE"][1], 2:m["BEFORE"][2], 3:m["BEFORE"][3]})


if __name__ == "__main__":
    unittest.main()
