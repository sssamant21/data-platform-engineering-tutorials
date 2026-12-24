"""Offline regression tests for Chapter 028; no database connections."""
from copy import deepcopy
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock

P = Path(__file__).resolve().parents[1] / "scripts"
L = runpy.run_path(str(P / "028-statistics-lab.py"))
TOKEN = "c028-" + "a"*24


def catalog(phase="baseline"):
    target = 250 if phase == "higher-target" else None
    c = {"schema": {"oid": 100, "owner": "lab_admin", "tag": TOKEN},
         "relations": {name: {"oid": i, "kind": kind, "owner": "lab_admin", "tag": TOKEN,
                              "persistence": "p", "rls": False, "force_rls": False,
                              "triggers": 0, "rules": 0, "inheritance": 0}
                       for name, kind, i in [("correlated", "r", 200), ("correlated_pkey", "i", 201)]},
         "targets": {"id": None, "a": target, "b": target}, "objects": []}
    if phase in L["KINDS"]:
        c["objects"] = [{"oid": 300, "name": "ab_"+phase, "schema_oid": 100, "table_oid": 200,
                         "owner": "lab_admin", "tag": TOKEN, "keys": "2 3", "kinds": [L["KINDS"][phase]],
                         "target": 100 if phase == "mcv" else None, "has_expression": False}]
    return c


def inventory(phase="baseline"):
    out = {"default_statistics_target": 100, "columns":
           {k: {"null_frac": 0, "avg_width": 4, "n_distinct": -1 if k=="id" else 100}
            for k in ("id","a","b")}, "extended": []}
    if phase in L["KINDS"]:
        out["extended"] = [{"name": "ab_"+phase, "owner": "lab_admin", "kinds": [L["KINDS"][phase]],
                            "columns": ["a","b"], "dependencies_present": phase == "dependencies",
                            "ndistinct_present": phase == "ndistinct",
                            "mcv_entries": 100 if phase == "mcv" else None}]
    return out


def plan(est, actual, loops=1, **kwargs):
    return json.dumps([{"Plan": {"Node Type": "Seq Scan", "Plan Rows": est, "Actual Rows": actual,
                                "Actual Loops": loops, "Shared Hit Blocks": 10, **kwargs},
                        "Execution Time": 1.23}])


class CatalogInventoryTests(unittest.TestCase):
    def test_all_phases(self):
        for phase in L["PHASES"][:-1]:
            with self.subTest(phase=phase):
                L["validate_catalog"](catalog(phase), TOKEN, phase)
                L["validate_inventory"](inventory(phase), phase)

    def test_pg18_inherited_target_null_not_minus_one(self):
        c = catalog()
        c["targets"]["a"] = -1
        with self.assertRaises(ValueError):
            L["validate_catalog"](c, TOKEN, "baseline")

    def test_higher_target_not_restored(self):
        with self.assertRaises(ValueError):
            L["validate_catalog"](catalog("higher-target"), TOKEN, "restore-target")

    def test_mixed_kinds_rejected(self):
        c = catalog("mcv")
        c["objects"].append(catalog("dependencies")["objects"][0])
        with self.assertRaises(ValueError):
            L["validate_catalog"](c, TOKEN, "mcv")

    def test_unexpected_object_metadata(self):
        for key, value in (("tag","other"), ("table_oid",900), ("keys","1 2"),
                           ("target",None), ("has_expression",True), ("owner","lab_app"),
                           ("kinds",["f","m"])):
            c = catalog("mcv")
            c["objects"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                L["validate_catalog"](c,TOKEN,"mcv")

    def test_relation_safety(self):
        for key, value in (("tag","other"), ("rls",True), ("triggers",1),
                           ("inheritance",1), ("kind","v")):
            c = catalog()
            c["relations"]["correlated"][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                L["validate_catalog"](c,TOKEN,"baseline")

    def test_missing_extended_data(self):
        for phase, key, value in (("dependencies","dependencies_present",False),
                                  ("ndistinct","ndistinct_present",False),
                                  ("mcv","mcv_entries",None), ("mcv","mcv_entries",0),
                                  ("mcv","mcv_entries",101)):
            data = inventory(phase)
            data["extended"][0][key] = value
            with self.subTest(key=key,value=value), self.assertRaises(ValueError):
                L["validate_inventory"](data,phase)

    def test_not_require_full_mcv(self):
        data = inventory("mcv")
        data["extended"][0]["mcv_entries"] = 37
        L["validate_inventory"](data,"mcv")

    def test_missing_single_column_statistics(self):
        data = inventory()
        del data["columns"]["b"]
        with self.assertRaises(ValueError):
            L["validate_inventory"](data,"baseline")


class PlanTests(unittest.TestCase):
    def test_q_error_both_directions(self):
        for estimate in (2,20000):
            _, result = L["checked_plan"](plan(estimate,200),"compatible")
            self.assertEqual(result["q_error"],100)

    def test_zero_actual_is_not_divided(self):
        _, result = L["checked_plan"](plan(1,0),"incompatible")
        self.assertIsNone(result["q_error"])
        self.assertEqual(result["comparison"],"zero_count")

    def test_group_root_and_no_fixed_estimate(self):
        for est in (1,100,20000):
            _, result = L["checked_plan"](plan(est,100),"groups")
            self.assertEqual(result["actual"],100)
            self.assertEqual(result["estimated"],est)

    def test_wrong_counts_loops_or_timing(self):
        for raw in [plan(2,199), plan(2,200,2), plan(2,200,**{"Actual Total Time": 1})]:
            with self.assertRaises(ValueError):
                L["checked_plan"](raw,"compatible")

    def test_unexecuted_plan_rejected(self):
        with self.assertRaises(ValueError):
            L["checked_plan"](json.dumps([{"Plan":{"Node Type":"Seq Scan","Plan Rows":2}}]),"compatible")

    def test_redacted_summary(self):
        summary, _ = L["checked_plan"](plan(2,200,**{"Filter":"PRIVATE","Relation Name":"PRIVATE"}),"compatible")
        self.assertNotIn("PRIVATE",json.dumps(summary))


class TransitionTests(unittest.TestCase):
    def test_restore_default_spelling(self):
        sql = L["phase_sql"]("restore-target",TOKEN,"SELECT guard;")
        self.assertEqual(sql.count("SET STATISTICS DEFAULT"),2)
        self.assertNotIn("SET STATISTICS -1",sql)
        self.assertLess(sql.index("SELECT guard;"),sql.index("ALTER TABLE"))

    def test_replace_only_prior_kind(self):
        for phase, old in (("mcv","dependencies"),("ndistinct","mcv")):
            sql = L["phase_sql"](phase,TOKEN,"SELECT guard;")
            self.assertIn("DROP STATISTICS c028_stats.ab_"+old,sql)
            self.assertIn("CREATE STATISTICS c028_stats.ab_"+phase+" ("+phase+")",sql)
            self.assertLess(sql.index("DROP STATISTICS"),sql.index("CREATE STATISTICS"))
            self.assertLess(sql.index("SELECT guard;"),sql.index("DROP STATISTICS"))

    def test_cleanup_nowait_and_guard(self):
        sql = L["phase_sql"]("cleanup",TOKEN,"SELECT guard;")
        self.assertIn("ACCESS EXCLUSIVE MODE NOWAIT",sql)
        self.assertNotIn("CASCADE",sql)
        self.assertLess(sql.index("SELECT guard;"),sql.index("DROP STATISTICS"))
        self.assertIn("DROP SCHEMA c028_stats;",sql)

    def test_uncertain_capture_attempt_not_replayed(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab = object.__new__(L["Lab"])
            lab.directory = Path(tmp)
            lab.identity = {"db_oid": 1,"version":180000}
            lab.start = "123"
            lab.token = TOKEN
            lab.invoke = Mock(side_effect=subprocess.TimeoutExpired("psql",40,output=b"partial"))
            with self.assertRaises(ValueError):
                lab.capture("baseline-maintenance",role="lab_admin")
            self.assertEqual(json.loads((Path(tmp)/"baseline-maintenance-result.json").read_text())["execution"],
                             "client_timeout")
            self.assertEqual((Path(tmp)/"baseline-maintenance.stdout").read_bytes(),b"partial")
            with self.assertRaises(FileExistsError):
                lab.capture("baseline-maintenance",role="lab_admin")
            lab.invoke.assert_called_once()

    def test_guard_and_warnings_required(self):
        for status,out,err in [(0,"0\n",""),(0,"1\n","WARNING: skipped"),(3,"1\n",""),
                               (0,"1\n0\n","")]:
            with self.subTest(status=status,out=out,err=err), tempfile.TemporaryDirectory() as tmp:
                lab = object.__new__(L["Lab"])
                lab.directory=Path(tmp); lab.identity={}; lab.start="123"; lab.token=TOKEN
                lab.invoke=Mock(return_value=subprocess.CompletedProcess([],status,out,err))
                with self.assertRaises(ValueError):
                    lab.capture("mcv-maintenance",role="lab_admin",guard_lines=2)

    def test_previous_catalog_drift_refuses(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=object.__new__(L["Lab"])
            lab.directory=Path(tmp); lab.identity={"db_oid":1,"version":180000}; lab.start="123"
            old=catalog("dependencies")
            lab.write("dependencies-verified.json",{"validated":True,"phase":"dependencies","source":lab.identity,
                      "start":lab.start,"token":TOKEN,"catalog":old})
            changed=deepcopy(old); changed["objects"][0]["oid"]=999
            lab.snapshot=Mock(return_value=changed)
            with self.assertRaises(ValueError):
                lab.previous("mcv")

    def test_phase_rejects_failed_truth_without_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=object.__new__(L["Lab"])
            lab.directory=Path(tmp)/"evidence"; lab.identity={"db_oid":1,"version":180000}; lab.start="123"
            lab.token=None; lab.catalog=None
            # Baseline uses a generated tag; mirror that tag in synthetic snapshot.
            def snapshot():
                if lab.token is None:
                    return None
                result=catalog()
                result["schema"]["tag"]=lab.token
                for rel in result["relations"].values():
                    rel["tag"]=lab.token
                return result
            lab.snapshot=Mock(side_effect=snapshot)
            lab.capture=Mock(side_effect=["",json.dumps({"rows":19999})])
            with self.assertRaises(ValueError):
                lab.phase("baseline")
            self.assertFalse((lab.directory/"baseline-verified.json").exists())
            self.assertTrue((lab.directory/"baseline-phase-attempt.json").exists())


if __name__ == "__main__":
    unittest.main()
