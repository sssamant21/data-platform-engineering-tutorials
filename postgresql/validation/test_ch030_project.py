"""Offline Chapter 030 regression checks; no live database calls."""
from copy import deepcopy
from datetime import datetime,timedelta,timezone
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock,patch

HERE=Path(__file__).resolve().parents[1]/"scripts"
P=runpy.run_path(str(HERE/"030-request-probe.py"))
L=runpy.run_path(str(HERE/"030-project-lab.py"))
TAG="c030-"+"0"*24
SOURCE={"db_oid":100,"version":180000}
START="1.000000"
T=datetime(2026,12,22,12,tzinfo=timezone.utc)


def at(seconds):
    return (T+timedelta(seconds=seconds)).isoformat()


def req(i=1,phase="incident"):
    return {"pid":100+i,"backend_start":at(i),"server_started_at":at(i+0.1),
            "application_name":TAG+f"-probe-{phase}-{i:02d}"}


def output(i=1,phase="incident",value=None):
    return "1\n"+json.dumps(req(i,phase))+"\n"+(str(value)+"\n" if value is not None else "")


def record(i,phase="incident",success=False):
    name=req(i,phase)["application_name"]
    parsed=P["classify"](output(i,phase,200) if success else output(i,phase),
                          "" if success else "psql:<stdin>:4: ERROR:  55P03: lock timeout\n",
                          0 if success else 3,name)
    return {"phase":phase,"attempt":i,"client_started_at":at(i-0.1),
            "client_ended_at":at(i+0.9),"duration_ms":1000,**parsed}


def observation(i=1):
    r=req(i)
    return {"sample":1,"client_started_at":at(i+0.2),"client_ended_at":at(i+0.4),"edges":[{
            "relation_oid":300,"observed_at":at(i+0.3),"waiter_pid":r["pid"],
            "waiter_start":r["backend_start"],"waiter_application":r["application_name"],
            "holder_pid":50,"holder_start":at(0)}]}


def fixture(stats=False):
    obj={"schema":{"oid":200,"owner":"lab_admin","tag":TAG},
         "relations":{name:{"oid":oid,"kind":kind,"tag":TAG,"owner":"lab_admin","persistence":"p",
                           "rls":False,"force_rls":False,"triggers":0,"rules":0,"inheritance":0}
                      for name,oid,kind in [("requests",300,"r"),("requests_pkey",301,"i")]},
         "targets":{"id":None,"a":None,"b":None},"objects":[]}
    if stats:
        obj["objects"]=[{"oid":400,"name":"request_ab_dependencies","schema_oid":200,"table_oid":300,
                         "owner":"lab_admin","tag":TAG,"keys":"2 3","kinds":["f"],"target":None,"has_expression":False}]
    return obj


def plan(estimate=2,actual=200,root=1):
    return json.dumps([{"Plan":{"Node Type":"Aggregate","Plan Rows":1,"Actual Rows":root,"Actual Loops":1,
                                "Shared Hit Blocks":100,"Plans":[{"Node Type":"Seq Scan","Relation Name":"requests",
                                "Schema":"c030_incident","Actual Rows":actual,"Actual Loops":1,"Plan Rows":estimate}]},
                        "Execution Time":0.9}])


class ClassificationTests(unittest.TestCase):
    def test_success_requires_correct_result(self):
        name=req()["application_name"]
        r=P["classify"](output(value=200),"",0,name)
        self.assertTrue(r["correct_result"])
        self.assertEqual(P["classify"](output(value=199),"",0,name)["outcome"],"wrong_result")

    def test_exact_lock_error(self):
        r=P["classify"](output(),"psql:<stdin>:6: ERROR:  55P03: lock not available\n",3,req()["application_name"])
        self.assertEqual((r["outcome"],r["sqlstate"],r["correct_result"]),("lock_unavailable","55P03",False))

    def test_connection_or_guard_error_not_lock(self):
        name=req()["application_name"]
        for out,code in [("",2),("1\n",3),("0\n"+json.dumps(req()),3)]:
            self.assertNotEqual(P["classify"](out,"ERROR:  55P03: failure",code,name)["outcome"],"lock_unavailable")

    def test_multiple_errors_not_lock(self):
        self.assertEqual(P["classify"](output(),"ERROR:  55P03: error\nERROR:  XX000: other\n",3,
                                      req()["application_name"])["outcome"],"unclassified_failure")

    def test_cancellation_separate(self):
        self.assertEqual(P["classify"](output(),"ERROR:  57014: canceled\n",3,
                                      req()["application_name"])["outcome"],"query_canceled")

    def test_timeout_not_lock(self):
        r=P["classify"](output(),"ERROR:  55P03: partial",None,req()["application_name"],True)
        self.assertEqual(r["outcome"],"client_process_timeout")
        self.assertIsNone(r["sqlstate"])

    def test_wrong_application_or_warning(self):
        self.assertEqual(P["classify"](output(value=200),"",0,"other")["outcome"],"guard_or_preamble_failed")
        self.assertEqual(P["classify"](output(value=200),"WARNING: warning",0,
                                      req()["application_name"])["outcome"],"unclassified_failure")

    def test_phase_complete_and_correct(self):
        records=[record(i,"baseline",True) for i in range(1,9)]
        self.assertTrue(P["summarize"](records,"baseline")["acceptable_outcomes"])
        with self.assertRaises(ValueError):
            P["summarize"](records[:-1],"baseline")
        records[0]["phase"]="wrong"
        with self.assertRaises(ValueError):
            P["summarize"](records,"baseline")

    def test_incident_requires_lock_and_no_unrelated_error(self):
        records=[record(i,success=(i>1)) for i in range(1,9)]
        self.assertTrue(P["summarize"](records,"incident")["acceptable_outcomes"])
        records[0]["outcome"]="query_canceled"
        records[0]["sqlstate"]="57014"
        self.assertFalse(P["summarize"](records,"incident")["acceptable_outcomes"])
        self.assertFalse(P["summarize"]([record(i,success=True) for i in range(1,9)],"incident")["acceptable_outcomes"])


class CausalTests(unittest.TestCase):
    def match(self,obs,records=None):
        return P["matched_edges"](records or [record(1)],[obs],{"pid":50,"backend_start":at(0)},300)

    def test_exact_match(self):
        self.assertEqual(self.match(observation())[0]["attempt"],1)

    def test_different_request_not_matched(self):
        self.assertEqual(self.match(observation(2)),[])

    def test_wrong_relation_holder_or_pid_reuse(self):
        for key,value in [("relation_oid",301),("holder_pid",60),("holder_start",at(1)),
                          ("waiter_start",at(0)),("waiter_application","different"),("waiter_pid",999)]:
            o=observation();o["edges"][0][key]=value
            with self.subTest(key=key):
                self.assertEqual(self.match(o),[])

    def test_nonoverlapping_client_interval(self):
        o=observation();o["client_started_at"]=at(4);o["client_ended_at"]=at(5)
        self.assertEqual(self.match(o),[])

    def test_observation_before_preamble(self):
        o=observation();o["edges"][0]["observed_at"]=at(1)
        self.assertEqual(self.match(o),[])

    def test_success_edge_is_not_failed_edge(self):
        self.assertEqual(self.match(observation(),[record(1,success=True)]),[])


class PlanCatalogTests(unittest.TestCase):
    def test_count_plan_scan_not_aggregate(self):
        _,r=L["checked_plan"](plan(estimate=2))
        self.assertEqual(r["estimated_rows"],2)
        self.assertEqual(r["actual_rows"],200)
        self.assertEqual(r["q_error"],100)

    def test_no_expected_estimate_required(self):
        self.assertEqual(L["checked_plan"](plan(estimate=200))[1]["q_error"],1)

    def test_wrong_scan_or_root_rejected(self):
        for raw in (plan(actual=199),plan(root=200),plan().replace("c030_incident","other")):
            with self.assertRaises(ValueError):
                L["checked_plan"](raw)

    def test_recovery_no_statistics(self):
        L["validate_catalog"](fixture(),TAG,False)
        L["validate_catalog"](fixture(True),TAG,True)
        with self.assertRaises(ValueError):
            L["validate_catalog"](fixture(True),TAG,False)

    def test_statistics_object_wrong_target_or_oid(self):
        for key,value in [("target",100),("table_oid",301),("tag","wrong"),("kinds",["m"])]:
            obj=fixture(True);obj["objects"][0][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                L["validate_catalog"](obj,TAG,True)

    def test_schema_trigger_and_target_drift(self):
        for key,value in [("triggers",1),("rls",True),("inheritance",1)]:
            obj=fixture();obj["relations"]["requests"][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                L["validate_catalog"](obj,TAG,False)


class ControllerTests(unittest.TestCase):
    def lab(self,tmp):
        lab=object.__new__(L["Lab"])
        lab.root=Path(tmp);lab.directory=Path(tmp);lab.out=Path(tmp)
        lab.identity=SOURCE;lab.start=START;lab.tag=TAG;lab.catalog=fixture()
        return lab

    def test_recovery_gate_rejects_prior_fixture_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=self.lab(tmp)
            lab.write("incident-verified.json",{"phase":"incident","validated":True,"source":SOURCE,
                      "start":START,"tag":TAG,"catalog":fixture()})
            lab.snapshot=Mock(return_value=fixture(True))
            with self.assertRaises(ValueError):
                lab.previous("recovered")

    def test_statistics_experiment_requires_verified_recovery(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=self.lab(tmp)
            lab.maintenance=Mock()
            with self.assertRaises(FileNotFoundError):
                lab.phase("after-stats")
            lab.maintenance.assert_not_called()

    def test_incident_missing_edge_blocks_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=self.lab(tmp)
            lab.previous=Mock();lab.active_actors=Mock(return_value="0")
            lab.with_resource=Mock(return_value=([record(i,success=(i>1)) for i in range(1,9)],[]))
            with self.assertRaises(ValueError):
                lab.phase("incident")
            self.assertTrue((Path(tmp)/"incident"/"request-summary.json").exists())
            self.assertFalse((Path(tmp)/"incident-verified.json").exists())

    def test_cleanup_lock_before_scoped_drop(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=self.lab(tmp)
            lab.active_actors=Mock(return_value="0")
            lab.gate=Mock(return_value="SELECT guard;")
            lab.capture=Mock(return_value="")
            lab.snapshot=Mock(return_value=None)
            lab.cleanup()
            sql=lab.capture.call_args.kwargs["sql"]
            self.assertIn("ACCESS EXCLUSIVE MODE NOWAIT",sql)
            self.assertLess(sql.index("SELECT guard;"),sql.index("DROP TABLE"))
            self.assertNotIn("CASCADE",sql)

    def test_timeout_preserves_receipt_and_prevents_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=self.lab(tmp);lab.gate=Mock(return_value="SELECT 1;")
            with patch("subprocess.run",side_effect=subprocess.TimeoutExpired("psql",6,output=b"partial")) as run:
                result=lab.execute("request-01","lab_app","probe-incident-01",sql=P["REQUEST_SQL"])
                self.assertTrue(result[3])
                self.assertEqual((Path(tmp)/"request-01.stdout").read_bytes(),b"partial")
                with self.assertRaises(FileExistsError):
                    lab.execute("request-01","lab_app","probe-incident-01",sql=P["REQUEST_SQL"])
                run.assert_called_once()

    def test_request_guard_failure_stops_phase(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=self.lab(tmp)
            lab.execute=Mock(return_value=("", "error", 2,False,{"client_started_at":at(0),
                "client_ended_at":at(1),"duration_ms":1000}))
            with self.assertRaises(ValueError):
                lab.request_phase("baseline")
            lab.execute.assert_called_once()

    def test_resource_first_and_final_barrier(self):
        resource=object.__new__(L["ResourceWindow"])
        resource.first=Mock();resource.done=Mock()
        parent=L["R"]["Lab"]
        resource.done.wait.return_value=True
        with patch.object(parent,"sample",return_value={"sample":1}) as base:
            resource.sample(1)
            resource.first.set.assert_called_once()
            resource.sample(10)
            resource.done.wait.assert_called_once_with(80)
            self.assertEqual(base.call_count,2)
        resource.done.wait.return_value=False
        with patch.object(parent,"sample") as base, self.assertRaises(ValueError):
            resource.sample(10)
        base.assert_not_called()


if __name__=="__main__":
    unittest.main()
