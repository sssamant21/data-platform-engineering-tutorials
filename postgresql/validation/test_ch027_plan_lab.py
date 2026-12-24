"""Synthetic/offline Chapter 027 checks. No PostgreSQL connection is made."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
S = runpy.run_path(str(SCRIPTS / "027-plan-summary.py"))
L = runpy.run_path(str(SCRIPTS / "027-plan-lab.py"))
summary = S["summarize"]


def plan(**extra):
    return [{"Plan": {"Node Type": "Seq Scan", "Plan Rows": 3, **extra}}]


def executed(rows=3, wal=False):
    node = {"Actual Rows": rows, "Actual Loops": 1, "Shared Hit Blocks": 2}
    if wal:
        node["WAL Records"] = 1
    result = plan(**node)
    result[0]["Execution Time"] = 0.1
    return "1\n" + json.dumps(result)


def fixture():
    return {"owner": "lab_admin", "tag": "c027-" + "a"*24, "schema_oid": 2,
            "relations": {name: {"oid": i + 5, "kind": kind, "owner": "lab_admin",
                           "tag": "c027-" + "a"*24, "persistence": "p", "rls": False,
                           "force_rls": False, "triggers": 0, "rules": 0, "inheritance": 0}
                          for i, (name, kind) in enumerate(L["RELATIONS"].items())}}


class SummaryTests(unittest.TestCase):
    def test_estimate(self):
        n = summary(plan())["nodes"][0]
        self.assertEqual(n["comparison"], "not_measured")
        self.assertIsNone(n["actual_to_estimated_rows"])

    def test_fractional_average(self):
        n = summary(plan(**{"Actual Rows": 2.5, "Actual Loops": 4}))["nodes"][0]
        self.assertEqual(n["approx_rows_across_loops"], 10)
        self.assertAlmostEqual(n["actual_to_estimated_rows"], 2.5/3)

    def test_zero_loops(self):
        n = summary(plan(**{"Actual Rows": 0, "Actual Loops": 0}))["nodes"][0]
        self.assertEqual(n["comparison"], "not_executed")

    def test_zero_estimate(self):
        n = summary(plan(**{"Plan Rows": 0, "Actual Rows": 3, "Actual Loops": 1}))["nodes"][0]
        self.assertEqual(n["comparison"], "positive_output_with_zero_estimate")
        self.assertIsNone(n["actual_to_estimated_rows"])

    def test_nested_inclusive_and_planning(self):
        p = plan(**{"Shared Hit Blocks": 10, "Local Hit Blocks": 2, "WAL Records": 3,
                    "Plans": [{"Node Type": "Index Scan", "Shared Hit Blocks": 8}]})
        p[0]["Planning"] = {"Shared Hit Blocks": 4}
        s = summary(p)
        self.assertEqual(s["schema_version"], 2)
        self.assertEqual(s["planning_buffers"]["Shared Hit Blocks"], 4)
        self.assertEqual([n["buffers_as_reported_inclusive"]["Shared Hit Blocks"]
                          for n in s["nodes"]], [10, 8])
        self.assertEqual(s["nodes"][0]["wal_as_reported_inclusive"]["WAL Records"], 3)

    def test_privacy(self):
        s = json.dumps(summary(plan(**{"Node Type": "private-name", "Relation Name": "SECRET",
                                      "Filter": "SECRET", "Output": ["SECRET"]})))
        self.assertNotIn("SECRET", s)
        self.assertNotIn("private-name", s)

    def test_invalid_fields(self):
        for fields in [{"Actual Rows": 0}, {"Actual Rows": 1, "Actual Loops": 0},
                       {"Actual Rows": 1, "Actual Loops": 1.5}, {"Plan Rows": True},
                       {"Plan Rows": -1}, {"Plan Rows": float("inf")}, {"WAL Bytes": 1.5},
                       {"Shared Hit Blocks": False}, {"Plan Rows": 10**500}]:
            with self.subTest(fields=list(fields)):
                with self.assertRaises(ValueError):
                    summary(plan(**fields))

    def test_duplicate_and_nonfinite_json(self):
        for raw in [b'[{"Plan":{"Node Type":"Seq Scan","Plan Rows":1,"Plan Rows":2}}]',
                    b'[{"Plan":{"Node Type":"Seq Scan","Plan Rows":NaN}}]']:
            with self.assertRaises(ValueError):
                S["parse"](raw)

    def test_invalid_structure(self):
        for p in [[], [{}, {}], [{"Plan": []}], plan(Plans={}),
                  plan(Plans=[{"Node Type": "Seq Scan"}]*1000)]:
            with self.assertRaises(ValueError):
                summary(p)
        p = plan()
        n = p[0]["Plan"]
        for _ in range(66):
            n["Plans"] = [{"Node Type": "Seq Scan"}]
            n = n["Plans"][0]
        with self.assertRaises(ValueError):
            summary(p)

    def test_limit_and_cli(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp) / "private-marker.json"
            p.write_bytes(b"x"*(S["MAX_BYTES"]+1))
            call = subprocess.run(["python3", str(SCRIPTS/"027-plan-summary.py"), str(p)],
                                  capture_output=True, text=True)
            self.assertEqual(call.returncode, 2)
            self.assertNotIn("private-marker", call.stdout+call.stderr)
            link = Path(tmp)/"link"
            link.symlink_to(p)
            with self.assertRaises(OSError):
                S["read_plan"](link)


class ControllerTests(unittest.TestCase):
    def test_error_exact(self):
        def p(code, out="1\n", status=3, extra=""):
            return subprocess.CompletedProcess([], status, out, "psql:lab.sql:5: ERROR:  "+code+": failure\n"+extra)
        self.assertTrue(L["expected_error"](p("55P03"), "55P03"))
        for result in [p("57014"), p("55P03", status=1), p("55P03", out=""),
                       p("55P03", extra="ERROR:  XX000: unexpected")]:
            self.assertFalse(L["expected_error"](result, "55P03"))
        self.assertTrue(L["expected_error"](p("25006"), "25006"))

    def test_plan_matching(self):
        self.assertEqual(L["checked_plan"](executed(), True, rows=3)[1]["execution_time_ms"], 0.1)
        self.assertEqual(L["checked_plan"](executed(1, True), True, rows=1, wal=True)[1]["nodes"][0]["actual_rows_per_loop"], 1)
        L["checked_plan"]("1\n"+json.dumps(plan()), False)
        for out, measured, rows, wal in [(executed(), False, None, False),
                                         (executed(), True, 1, False),
                                         (executed(), True, 3, True),
                                         (executed().replace("1\n", "0\n", 1), True, 3, False)]:
            with self.assertRaises(ValueError):
                L["checked_plan"](out, measured, rows, wal)

    def test_catalog_identity(self):
        original = fixture()
        L["validate_catalog"](original, original["tag"])
        for key, val in [("tag", "other"), ("rls", True), ("triggers", 1), ("kind", "v"),
                         ("owner", "other"), ("inheritance", 1)]:
            cat = deepcopy(original)
            cat["relations"]["items"][key] = val
            with self.assertRaises(ValueError):
                L["validate_catalog"](cat, original["tag"])

    def test_attempt_exclusive(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab = object.__new__(L["Lab"])
            lab.directory = Path(tmp)
            lab.run = {"token": "c027-"+"a"*24}
            lab.identity = {"db_oid": 1, "version": 180000}
            lab.start = "1"
            lab.invoke = Mock(return_value=subprocess.CompletedProcess([], 0, "1\n", ""))
            lab.capture("write-execute", role="lab_app", mode="executed")
            self.assertEqual(lab.invoke.call_count, 1)
            with self.assertRaises(FileExistsError):
                lab.capture("write-execute", role="lab_app", mode="executed")
            self.assertEqual(lab.invoke.call_count, 1)
            self.assertEqual(lab.read("write-execute-result.json")["exit_code"], 0)

    def test_timeout_preserves_attempt(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab = object.__new__(L["Lab"])
            lab.directory = Path(tmp)
            lab.run = {"token": "c027-"+"a"*24}
            lab.identity = {"db_oid": 1, "version": 180000}
            lab.start = "1"
            lab.invoke = Mock(side_effect=subprocess.TimeoutExpired("psql", 1, output=b"partial"))
            with self.assertRaises(ValueError):
                lab.capture("write-execute", role="lab_app")
            self.assertEqual(lab.read("write-execute-result.json")["execution"], "client_timeout")
            self.assertEqual((Path(tmp)/"write-execute.stdout").read_bytes(), b"partial")
            with self.assertRaises(FileExistsError):
                lab.capture("write-execute", role="lab_app")
            self.assertEqual(lab.invoke.call_count, 1)

    def test_holder_identity_change_rejected(self):
        lab = object.__new__(L["Lab"])
        lab.holder_state = Mock(side_effect=[[[123, "start1"]], [[123, "start2"]]])
        lab.capture = Mock(return_value=subprocess.CompletedProcess([], 3, "1\n", "ERROR:  55P03: timeout\n"))
        lab.passed = Mock()
        with self.assertRaises(ValueError):
            lab.read_capture("locked-estimate")
        lab.passed.assert_not_called()

    def test_holder_exact_error_accepted(self):
        lab = object.__new__(L["Lab"])
        lab.holder_state = Mock(return_value=[[123, "start1"]])
        lab.capture = Mock(return_value=subprocess.CompletedProcess([], 3, "1\n", "ERROR:  55P03: timeout\n"))
        lab.passed = Mock()
        lab.read_capture("locked-estimate")
        lab.passed.assert_called_once_with("locked-estimate", sqlstate="55P03", holder=[[123,"start1"]])

    def test_write_requires_pristine_state(self):
        lab = object.__new__(L["Lab"])
        lab.state = Mock(return_value=L["ADVANCED"])
        lab.previous = Mock()
        lab.capture = Mock()
        with self.assertRaises(ValueError):
            lab.mutation("write-execute")
        lab.capture.assert_not_called()

    def test_write_post_state_mismatch(self):
        lab = object.__new__(L["Lab"])
        lab.state = Mock(side_effect=[L["UNTOUCHED"], L["UNTOUCHED"]])
        lab.previous = Mock()
        lab.capture = Mock(return_value=subprocess.CompletedProcess([],0,executed(1, True),""))
        lab.passed = Mock()
        with self.assertRaises(ValueError):
            lab.mutation("write-execute")
        lab.passed.assert_not_called()

    def test_read_only_other_error_rejected(self):
        lab = object.__new__(L["Lab"])
        lab.state = Mock(return_value=L["ADVANCED"])
        lab.previous = Mock()
        lab.capture = Mock(return_value=subprocess.CompletedProcess([],3,"1\n","ERROR:  42501: permission\n"))
        lab.passed = Mock()
        with self.assertRaises(ValueError):
            lab.mutation("read-only-negative")
        lab.passed.assert_not_called()


if __name__ == "__main__":
    unittest.main()
