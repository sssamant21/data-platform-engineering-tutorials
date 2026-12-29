"""Offline regression for trusted Chapters 101–110. Bash and Python 3.11+."""
import re
import runpy
import subprocess
import sys
import unittest
from dataclasses import replace
from datetime import timedelta
from decimal import Decimal
from itertools import product, permutations
from pathlib import Path

ROOT = Path(__file__).resolve().parent
LABS = ("regional-recovery", "aws-review", "azure-choice", "aks-placement", "azure-access",
        "kafka-migration", "azure-capacity", "azure-fallback", "gcp-handoff", "gke-paths")


def lab(n):
    return runpy.run_path(str(ROOT / (LABS[n-101] + ".py")))


def block(n, language):
    chapter = next(ROOT.glob(f"{n}-*.md")).read_text(encoding="utf-8")
    result, = re.findall(r"^```" + language + r"\n(.*?)^```$", chapter, re.M | re.S)
    return result


class CloudReview(unittest.TestCase):
    def test_examples(self):
        for n, name in enumerate(LABS, 101):
            cmd = block(n, "bash")
            self.assertEqual(cmd.split(), ["python3", name+".py"])
            subprocess.run(["bash", "-n"], input=cmd, text=True, check=True)
            self.assertEqual(subprocess.check_output(["bash"], input=cmd, cwd=ROOT,
                                                     text=True, timeout=15), block(n, "text"))
        result = subprocess.check_output([sys.executable, "-"], input=block(107, "python"),
                                         cwd=ROOT, text=True)
        self.assertEqual(result.strip(), "(2, 2, 6, 7)")

    def test_regional(self):
        m = lab(101)
        a = m["assess"]
        baseline = m["sample"]()
        for p in range(12):
            partial = baseline.through.copy()
            del partial[p]
            self.assertEqual(a(replace(baseline, through=partial)), "UNKNOWN coverage")
            for gap, outage in product((59, 60, 61), (899, 900, 901)):
                data = dict.fromkeys(range(12), m["OUTAGE"])
                data[p] -= timedelta(seconds=gap)
                result = a(replace(m["sample"](0, outage), through=data))
                self.assertEqual(result == "PASS sample", gap <= 60 and outage <= 900)
        self.assertEqual(a(replace(baseline, sink={i: 1 for i in m["EXPECTED"]})), "HOLD reconciliation")
        self.assertRaises(ValueError, m["sample"], True)

    def test_mapping_and_timeline(self):
        m = lab(101)
        base = m["sample"](60, 900)
        for value in (None, False, 1):
            self.assertEqual(m["assess"](replace(base, mapping_verified=value)),
                             "HOLD offset mapping")
        for p in range(12):
            through = base.through | {p: m["OUTAGE"] - timedelta(seconds=60, microseconds=1)}
            self.assertEqual(m["assess"](replace(base, through=through)), "MISS RPO")
        self.assertEqual(m["assess"](replace(base, restored=base.restored + timedelta(microseconds=1))),
                         "MISS RTO")

    def test_aws(self):
        m = lab(102)
        for ok in product((True, False), repeat=5):
            plan = m["Review"]("ok" if ok[1] else "tcp", 811 if ok[2] else 810, 850,
                               60 if ok[4] else 61, 900, ok[3], frozenset(range(3)) if ok[0] else None)
            result = m["review"](plan)
            labels = ("replicas", "connectivity", "storage", "replay evidence", "recovery")
            self.assertEqual(result[-1], [name for name, passed in zip(labels, ok) if not passed])
            self.assertEqual(result[-2], Decimal("1374"))
        self.assertEqual(m["review"](m["Review"]())[-2], Decimal("1284"))

    def test_aws_mapping(self):
        m = lab(102)
        for status in (False, None, 1):
            plan = m["Review"]("ok", 850, 850, 45, 780, True, mapping_verified=status)
            self.assertEqual(m["review"](plan)[-1], ["recovery"])

    def test_choice(self):
        m = lab(103)
        for p,h,control,staffed,client in product((12, 32, 33), (60, 168, 169),
                                                  (False, True), (False, True), ("pass", "fail", "pending")):
            aks, hubs = m["review"](m["Requirements"](p, h, control, staffed, client))
            self.assertEqual(aks == "EVALUATE", staffed)
            self.assertEqual(hubs == "EVALUATE", not control and p <= 32 and h <= 168 and client == "pass")

    def test_existing_standard_hub(self):
        m = lab(103)
        for requested, existing in product(range(1, 33), repeat=2):
            req = m["Requirements"](partitions=requested, existing_partitions=existing,
                                    client_test="pass")
            self.assertEqual(m["review"](req)[1],
                             "EVALUATE" if requested == existing else "HOLD fixed partitions")
        for invalid in (0, True, 12.0, 33, "12"):
            req = m["Requirements"](existing_partitions=invalid, client_test="pass")
            self.assertEqual(m["review"](req)[1], "UNKNOWN")

    def test_placement(self):
        m = lab(104)
        choices = [frozenset(z for i,z in enumerate("ABC") if mask & (1 << i)) for mask in range(8)]
        for sets in product(choices, repeat=5):
            plan = m["Plan"](*sets[:4], reachable=sets[4])
            result = m["inspect"](plan)
            allowed = [z for z in "ABC" if all(z in s for s in sets)]
            if allowed:
                self.assertEqual(result, "CANDIDATE " + ",".join(allowed))
            else:
                self.assertTrue(result.startswith("HOLD"))
        self.assertEqual(m["inspect"](m["Plan"](capacity=m["ZONES"], reachable=None)), "UNKNOWN evidence")

    def test_attachment_and_listener(self):
        m = lab(104)
        for attached, path in product((True, False, None), repeat=2):
            sample = m["Plan"](capacity=m["ZONES"], detached=attached, client_path=path)
            self.assertEqual(m["inspect"](sample).startswith("CANDIDATE"),
                             attached is True and path is True)

    def test_access(self):
        m = lab(105)
        for transport, auth, allowed, denied in product((True, False, None), repeat=4):
            sample = m["Evidence"](server_tls=transport, authenticated=auth,
                                   allowed_probe=allowed, forbidden_probe_denied=denied)
            self.assertEqual(m["review"](sample) == "PASS sample", all((transport, auth, allowed, denied)))
        for changes in (dict(principal="writer-mi"), dict(authenticated=False),
                        dict(server_tls=None), dict(platform=None)):
            evidence = m["Evidence"](forbidden_probe_denied=False, **changes)
            self.assertEqual(m["review"](evidence), "HOLD forbidden operation succeeded")
        self.assertEqual(m["review"](m["Evidence"](platform=[])), "UNKNOWN policy")
        for grants in (None, frozenset(), frozenset({"receive:orders", "send:orders"})):
            self.assertTrue(m["review"](m["Evidence"](grants=grants, forbidden_probe_denied=False)).startswith("HOLD"))

    def test_access_scope(self):
        m = lab(105)
        for (platform, workload), (identity, grants) in m["POLICY"].items():
            baseline = m["Evidence"](platform, workload, identity, grants=grants)
            self.assertEqual(m["review"](baseline), "PASS sample")
            for grant in grants:
                self.assertEqual(m["review"](replace(baseline, grants=grants - {grant})),
                                 "CHECK missing permission")
            self.assertEqual(m["review"](replace(baseline, grants=grants | {"send:other"})),
                             "REVIEW extra permission")

    def test_migration(self):
        m = lab(106)
        for statuses in product(("pass", "fail", "pending", "timeout"), repeat=5):
            evidence = m["Evidence"](*statuses[:4], idle_reconnect=statuses[4])
            self.assertEqual(m["decision"](evidence) == "PASS sample",
                             statuses == ("pass",)*5)
        for effects in (None, (None,), (), m["SOURCE"][::-1]):
            self.assertTrue(m["decision"](m["Evidence"](effects=effects)).startswith("HOLD"))
        self.assertEqual(sum(m["reconcile"](events) == "matched"
                             for events in permutations(m["SOURCE"])), 20)

    def test_cost(self):
        m = lab(107)
        events = 1800 * 3600 * 720
        for hours in range(721):
            peaks = iter([6]*hours + [4]*(720-hours))
            self.assertEqual(m["price"](peaks, events), Decimal("231.84") + Decimal("0.08")*hours)
        self.assertEqual(m["price"]([40]*720, 0), Decimal("1152"))
        self.assertEqual(max(m["minimum"]((40_000_001, 0, 0, 0), seconds=1)), 41)
        for peaks in ([41]*720, [], [4]*719, [4]*721, [4]*719+[True]):
            self.assertRaises(ValueError, m["price"], iter(peaks), events)
        self.assertEqual(1_500_000*60*3600, 324*10**9)
        self.assertAlmostEqual(32400/(8-1.5)/60, 83.08, places=2)

    def test_partial_fallback(self):
        m = lab(108)
        ledger = m["LEDGER"]
        samples = [seq for n in range(4) for seq in permutations(ledger, n)]
        valid = [seq for seq in samples if m["B5"] not in seq or m["B4"] in seq[:seq.index(m["B5"])]]
        for export, previous, applied in product(permutations(ledger), samples, samples):
            actual = m["simulate"](m["Drill"](source_prior=previous, captured=export, applied=applied))
            if export in valid and previous in valid and applied in valid:
                self.assertEqual(actual, f"REVIEW restored={3-len(previous)} new_effects={3-len(applied)}")
            else:
                self.assertTrue(actual.startswith("HOLD"))
        for prior in (None, (m["B4"],)*2, (replace(m["B4"], state="wrong"),)):
            self.assertTrue(m["simulate"](m["Drill"](source_prior=prior)).startswith("HOLD"))

    def test_fallback_conflicts(self):
        m = lab(108)
        for stream, i, field in product(("captured", "source_prior", "applied"),
                                        range(3), ("state", "order")):
            history = list(m["LEDGER"])
            history[i] = replace(history[i], **{field: "wrong"})
            drill = m["Drill"](**{stream: tuple(history)})
            self.assertEqual(m["simulate"](drill), "HOLD identity or content")

    def test_handoff(self):
        m = lab(109)
        for model, incident in product(("strimzi", "managed"), ("broker", "client")):
            owner = "Application" if incident == "client" else "Kafka platform" if model == "strimzi" else "Cloud platform"
            for flags in product((True, False, None), repeat=4):
                status = "HOLD" if False in flags else "UNKNOWN" if None in flags else "REVIEW"
                self.assertEqual(m["assess"](m["Sample"](model, incident, *flags)), owner+" | "+status)

    def test_upscale(self):
        from fractions import Fraction
        check = lab(109)["upscale"]
        ips = lab(110)["endpoint_ips"]
        for cpu, memory in product(range(46, 76), range(180, 241)):
            brokers, held = check(45, 180, 3, cpu, memory)
            self.assertEqual(brokers + 1, ips(cpu, 3))
            expected = [key for key, value, old in (("cpu", cpu, 15), ("memory", memory, 60))
                        if Fraction(value, brokers) < Fraction(9, 10) * old]
            self.assertEqual(held, expected)
        self.assertEqual(check(45, 180, 3, 54, 216), (4, []))
        self.assertEqual(check(45, 180, 5, 54, 216), (5, []))
        for invalid in (True, 0, 2, 46, 3.0):
            self.assertRaises(ValueError, check, 45, 180, invalid, 54, 216)

    def test_paths(self):
        m = lab(110)
        for vcpus, current, expected in ((3, 0, 4), (45, 0, 4), (46, 0, 5),
                                         (60, 0, 5), (60, 5, 6), (75, 0, 6)):
            self.assertEqual(m["endpoint_ips"](vcpus, current), expected)
        for bad in (None, True, -1, 3.5):
            self.assertRaises(ValueError, m["endpoint_ips"], bad)
        for current in (-1, 1, 2, True, None, 3.0):
            self.assertRaises(ValueError, m["endpoint_ips"], 60, current)
        before = {p: p%2*2 for p in range(12)}
        scope = {"before": before}
        exec(block(110, "python"), scope)
        for failure in ("tcp", "tls", "dns"):
            paths = m["HEALTHY"] | {("A", 1): failure}
            self.assertEqual(m["impact"](paths, scope["after"]), {"A":[4, 7], "B":[], "C":[]})
        self.assertRaises(ValueError, m["impact"], {("A", True): "ok"} | m["HEALTHY"], before)
        self.assertRaises(ValueError, m["impact"], m["HEALTHY"], {False:0} | before)


if __name__ == "__main__":
    unittest.main()
