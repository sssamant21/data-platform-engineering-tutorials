#!/usr/bin/env python3
"""Chapter 026 offline regression tests; no PostgreSQL or host incident injected."""
import copy
import hashlib
import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock, patch

S=Path(__file__).resolve().parents[1]/"scripts"
T=runpy.run_path(str(S/"026-triage-lab.py"))
G=T["collect"].__globals__
ROOT=Path("/tmp/postgresql-dbre-lab.Test123")
IDENTITY=dict(source_id=T["SOURCE"],epoch="1767225600.123456",database_oid=16384,server_version_num=180006)
TOKEN="c026-"+"a"*24
RUN=dict(identity=IDENTITY,token=TOKEN,schema_oid=17001,table_oid=17002)
OBSERVED="2026-01-01T00:00:10+00:00"


def row(pid=123,active=True):
    return dict(pid=pid,backend_start="2026-01-01T00:00:02+00:00",usename="lab_app",
                application_name=TOKEN+("-b" if active else "-a"),
                state="active" if active else "idle in transaction",
                xact_start="2026-01-01T00:00:08+00:00",
                query_start="2026-01-01T00:00:09.500+00:00",
                state_change="2026-01-01T00:00:09.750+00:00",
                wait_event_type="Lock" if active else "Client",
                wait_event="transactionid" if active else "ClientRead",
                query_id=str(-(2**63)),backend_xid="4294967295",backend_xmin=None,
                transaction_age_ms=2000.0,active_age_ms=500.0 if active else None,
                idle_age_ms=None if active else 250.0,
                blocker_pids=[0,124] if active else None,
                distinct_blocker_count=2 if active else None,
                blocker_ids_clipped=False if active else None,
                blocker_status="LOOKUP_NONEMPTY" if active else "NOT_OBSERVED_LOCK_WAIT")


def fixture():
    return dict(schema_version=2,source_id=T["SOURCE"],activity_observed_at=OBSERVED,
                sampled_at="2026-01-01T00:00:10.100000+00:00",
                statistics_snapshot_at="2026-01-01T00:00:09.900+00:00",
                server_addr="127.0.0.1",server_port=55432,server_version_num=180006,
                postmaster_start="2026-01-01T00:00:00.123456+00:00",
                postmaster_epoch=IDENTITY["epoch"],in_recovery=False,role="lab_observer",
                session_role="lab_observer",database=dict(datid=16384,datname="ops_lab",
                stats_reset=None,numbackends=3,**{k:str(2**63-1) for k in T["COUNTERS"]}),
                observer_settings={k:{"setting":"on","unit":None} for k in T["SETTINGS"]},
                session_cohort_clipped=False,selected_session_count=2,blocker_lookup_count=1,
                blocker_lookup_budget=10,blocker_id_budget=20,sessions=[row(),row(124,False)],
                prepared_transactions_in_database=1)


class SnapshotTests(unittest.TestCase):
    def test_valid_boundary_and_exact_counters(self):
        a=fixture()
        result=T["validate_sample"](a,IDENTITY)
        self.assertEqual(result["sessions"][0]["blocker_pids"],[0,124])
        self.assertIsNone(result["sessions"][1]["active_age_ms"])
        self.assertEqual(int(result["database"]["xact_commit"]),2**63-1)
        self.assertEqual(result["sessions"][0]["query_id"],str(-(2**63)))

    def test_identity_and_clock_rejections(self):
        for k,v in [("schema_version",1),("schema_version",2.0),("source_id","wrong"),
                    ("server_addr","127.0.0.2"),("server_port",55433),("server_version_num",180007),
                    ("role","lab_admin"),("session_role","lab_app"),("postmaster_epoch","1767225601.123456"),
                    ("postmaster_start","2026-01-01T00:00:00.123457Z"),("in_recovery",True),
                    ("activity_observed_at","2026-01-01T00:00:11Z"),("sampled_at","2026-01-01T00:00:10")]:
            with self.subTest(key=k,value=v),self.assertRaises(ValueError):
                T["validate_sample"](dict(fixture(),**{k:v}),IDENTITY)
        for k,v in [("datid",16385),("datname","other"),("xact_commit",3),("blks_hit","9223372036854775808"),
                    ("temp_bytes","-1"),("numbackends",True)]:
            a=fixture();a["database"][k]=v
            with self.subTest(db=k),self.assertRaises(ValueError):
                T["validate_sample"](a,IDENTITY)

    def test_ages_and_visibility(self):
        for index,k,v in [(0,"active_age_ms",499.0),(0,"transaction_age_ms",-1),
                          (0,"transaction_age_ms",float("nan")),(0,"idle_age_ms",0),
                          (1,"active_age_ms",0),(1,"idle_age_ms",None),(0,"xact_start",None),
                          (0,"query_id",2),(0,"backend_xid","4294967296")]:
            a=fixture();a["sessions"][index][k]=v
            with self.subTest(index=index,key=k),self.assertRaises(ValueError):
                T["validate_sample"](a,IDENTITY)
        a=fixture()
        a["sessions"][0].update(query_start="2026-01-01T00:00:11Z",active_age_ms=None)
        T["validate_sample"](a,IDENTITY)

    def test_lookup_semantics_and_clipping(self):
        a=fixture()
        a["sessions"][0].update(blocker_pids=[],distinct_blocker_count=0,blocker_ids_clipped=False,
                                blocker_status="LOOKUP_EMPTY_OR_CHANGED")
        T["validate_sample"](a,IDENTITY)
        a["sessions"][0].update(blocker_pids=list(range(20)),distinct_blocker_count=21,
                                 blocker_ids_clipped=True,blocker_status="LOOKUP_NONEMPTY")
        T["validate_sample"](a,IDENTITY)
        for changed in [dict(blocker_pids=[124,124]),dict(blocker_pids=[124,0]),
                        dict(distinct_blocker_count=19),dict(blocker_ids_clipped=False),
                        dict(blocker_status="SKIPPED_BUDGET"),dict(blocker_pids=None)]:
            b=copy.deepcopy(a);b["sessions"][0].update(changed)
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                T["validate_sample"](b,IDENTITY)

    def test_lookup_and_cohort_budgets(self):
        a=fixture()
        rows=[row(200+i) for i in range(10)]
        rows.append(dict(row(210),blocker_status="SKIPPED_BUDGET",blocker_pids=None,
                         distinct_blocker_count=None,blocker_ids_clipped=None))
        a.update(sessions=rows,selected_session_count=len(rows),blocker_lookup_count=10)
        T["validate_sample"](a,IDENTITY)
        for key,value in [("blocker_lookup_count",9),("selected_session_count",50),
                          ("blocker_lookup_budget",11),("blocker_id_budget",21),("session_cohort_clipped",True)]:
            with self.subTest(key=key),self.assertRaises(ValueError):
                T["validate_sample"](dict(a,**{key:value}),IDENTITY)
        b=copy.deepcopy(a);b["sessions"][1]["pid"]=b["sessions"][0]["pid"]
        with self.assertRaises(ValueError):
            T["validate_sample"](b,IDENTITY)
        b=copy.deepcopy(a);b["sessions"].extend(row(300+i,False) for i in range(40))
        b["selected_session_count"]=len(b["sessions"])
        with self.assertRaises(ValueError):
            T["validate_sample"](b,IDENTITY)

    def test_duplicate_and_nonfinite_json(self):
        for raw in ('{"x":1,"x":2}','{"x":NaN}','{"x":Infinity}'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                T["parse_json"](raw)


class GuardTests(unittest.TestCase):
    def test_same_connection_guard_and_isolation(self):
        with patch.dict(os.environ,{"PGHOST":"prod","PGPASSWORD":"secret","PGSERVICE":"other"}):
            args,env=T["session"](ROOT,IDENTITY,"lab_observer","collect")
        gate=args[args.index("-c")+1]
        for term in ["current_database()='ops_lab'","current_user='lab_observer'","session_user='lab_observer'",
                     "inet_server_port()=55432","pg_postmaster_start_time()",IDENTITY["epoch"],"16384::oid",
                     "server_version_num')::int=180006","pg_read_all_stats","pg_read_all_settings"]:
            self.assertIn(term,gate)
        self.assertEqual(env["PGREQUIREAUTH"],"scram-sha-256")
        self.assertIn("default_transaction_read_only=on",env["PGOPTIONS"])
        self.assertIn("transaction_timeout=6s",env["PGOPTIONS"])
        self.assertNotIn("PGHOST",env)
        self.assertNotIn("PGPASSWORD",env)
        with self.assertRaises(ValueError):
            T["session"](ROOT,IDENTITY,"lab_admin","collect")

    def test_actor_is_least_privilege_and_fixed_fixture(self):
        for action in T["ACTOR_SUFFIXES"]:
            with self.subTest(actor=action):
                args,env=T["session"](ROOT,IDENTITY,"lab_app",action,RUN)
                gate=args[args.index("-c")+1]
                self.assertIn("current_user='lab_app'",gate)
                self.assertIn("n.oid=17001::oid",gate)
                self.assertIn("c.oid=17002::oid",gate)
                self.assertIn(TOKEN,gate)
                self.assertEqual(env["PGAPPNAME"],TOKEN+"-"+action)
                self.assertIn("transaction_timeout=120s",env["PGOPTIONS"])
                self.assertNotIn("default_transaction_read_only",env["PGOPTIONS"])
        strong_args,_=T["session"](ROOT,IDENTITY,"lab_app","strong",RUN)
        self.assertIn("xact_start IS NOT NULL",strong_args[strong_args.index("-c")+1])
        with self.assertRaises(ValueError):
            T["fixture_predicate"](dict(RUN,token="'unsafe"))
        with self.assertRaises(ValueError):
            T["fixture_predicate"](dict(RUN,table_oid=True))

    def test_fixture_receipt_provision_and_cleanup(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            fixed=Mock(return_value='{"schema_oid":17001,"table_oid":17002}')
            with patch.dict(G,{"fixed":fixed}),patch.dict(G["H"],{"admin_value":Mock(return_value="verified")}):
                T["provision"](ROOT,IDENTITY,p)
                run=T["read_run"](p,IDENTITY)
                self.assertEqual(run["table_oid"],17002)
                sql=fixed.call_args.args[4]
                self.assertIn("CREATE SCHEMA c026_triage AUTHORIZATION lab_admin",sql)
                self.assertIn("COMMENT ON TABLE c026_triage.probe",sql)
                self.assertIn("GRANT SELECT,UPDATE",sql)
                with self.assertRaises(OSError):
                    T["provision"](ROOT,IDENTITY,p)
                self.assertEqual(fixed.call_count,1)
            with self.assertRaises(ValueError):
                T["read_run"](p,dict(IDENTITY,epoch="1767225601"))
            fixed=Mock(return_value="1")
            with patch.dict(G,{"fixed":fixed}),patch.dict(G["H"],{"admin_value":Mock(return_value="t")}):
                T["cleanup"](ROOT,IDENTITY,p,run)
            command=fixed.call_args.args[4]
            self.assertTrue(command.startswith("BEGIN;\nLOCK TABLE c026_triage.probe IN ACCESS EXCLUSIVE MODE;"))
            self.assertIn("c.oid=17002::oid",command)
            self.assertIn("NOT EXISTS (SELECT 1 FROM pg_stat_activity",command)
            self.assertIn("DROP TABLE c026_triage.probe;\nDROP SCHEMA c026_triage;",command)
            self.assertNotIn("CASCADE",command)
            self.assertTrue((p/"cleaned.json").is_file())
            with self.assertRaises(ValueError):
                T["read_run"](p,IDENTITY)

    def test_fixed_sql_refuses_wrong_guard(self):
        for code,out,err in [(1,"","denied"),(0,"0\n100\n",""),(0,"1\n100\n","warning")]:
            with patch.object(G["subprocess"],"run",return_value=subprocess.CompletedProcess([],code,out,err)):
                with self.assertRaises(ValueError):
                    T["fixed"](ROOT,IDENTITY,"lab_observer","data","SELECT 100;",RUN)

    def test_sql_shape_and_budgets(self):
        sql=(S/"026-triage-snapshot.sql").read_text()
        for term in ["BEGIN READ ONLY","LIMIT 51","LIMIT 50","LIMIT 10","LIMIT 20",
                     "CASE WHEN EXISTS","pg_stat_get_snapshot_timestamp()","count(DISTINCT b)",
                     "SKIPPED_BUDGET","LOOKUP_EMPTY_OR_CHANGED"]:
            self.assertIn(term,sql)
        self.assertEqual(sql.count("pg_blocking_pids("),1)
        self.assertNotIn("c026_triage.probe",sql)
        self.assertNotIn("client_addr",sql)
        self.assertNotIn("EXPLAIN ANALYZE",sql)


class CaptureTests(unittest.TestCase):
    def result(self,outcome="exited",code=0,stdout=b"",stderr=b"",clipped=False):
        return (dict(outcome=outcome,exit_code=code,started_at=OBSERVED,completed_at=OBSERVED,
                     stdout_truncated=clipped,stderr_truncated=False),stdout,stderr)

    def test_valid_private_bundle_and_optional_failure(self):
        raw=("1\n"+json.dumps(fixture())+"\n").encode()
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            captured=Mock(side_effect=[self.result(stdout=raw),self.result(stdout=b"df output"),
                                       self.result("unavailable",None),self.result(code=1)])
            with patch.dict(G,{"captured":captured}):
                self.assertEqual(T["collect"](ROOT,IDENTITY,p,"blocked"),0)
            bundle=next(p.iterdir())
            manifest=json.loads((bundle/"manifest.json").read_text())
            self.assertTrue(manifest["database_valid"])
            self.assertEqual(manifest["captures"]["database"]["validation"],"PASSED")
            self.assertEqual(manifest["captures"]["vmstat"]["outcome"],"unavailable")
            self.assertEqual(manifest["captures"]["processes"]["exit_code"],1)
            self.assertEqual(bundle.stat().st_mode&0o777,0o700)
            for file in bundle.iterdir():
                self.assertEqual(file.stat().st_mode&0o777,0o600)
            data=(bundle/"database.json").read_bytes()
            self.assertEqual(hashlib.sha256(data).hexdigest(),
                             manifest["captures"]["database"]["validated_json"]["sha256"])

    def test_incomplete_capture_never_publishes_validated_json(self):
        for result,validation in [
                (self.result("deadline",None,stdout=b"1\n{"),"NOT_RUN"),
                (self.result(code=1,stderr=b"denied"),"NOT_RUN"),
                (self.result(stdout=b"1\n{}",clipped=True),"NOT_RUN"),
                (self.result(stdout=b"0\n{}"),"FAILED"),
                (self.result(stdout=b"1\n{}",stderr=b"unexpected"),"FAILED")]:
            with self.subTest(result=result),tempfile.TemporaryDirectory() as tmp:
                p=Path(tmp)
                with patch.dict(G,{"captured":Mock(side_effect=[copy.deepcopy(result),
                                     self.result(),self.result(),self.result()])}):
                    self.assertEqual(T["collect"](ROOT,IDENTITY,p,"failed"),1)
                bundle=next(p.iterdir())
                self.assertFalse((bundle/"database.json").exists())
                self.assertTrue((bundle/"database.stdout").is_file())
                value=json.loads((bundle/"manifest.json").read_bytes())
                self.assertFalse(value["database_valid"])
                self.assertEqual(value["captures"]["database"]["validation"],validation)

    def test_real_subprocess_deadline_and_output_cap(self):
        env={"PATH":os.environ["PATH"],"LC_ALL":"C"}
        result,out,err=T["captured"]([sys.executable,"-c","print('x'*100)"],env,3)
        self.assertEqual(result["exit_code"],0)
        self.assertEqual(len(out),101)
        with patch.dict(G,{"MAX_BYTES":10}):
            result,out,err=T["captured"]([sys.executable,"-c","print('x'*100)"],env,3)
        self.assertEqual(len(out),10)
        self.assertTrue(result["stdout_truncated"])
        result,out,err=T["captured"]([sys.executable,"-c","import time; time.sleep(2)"],env,0.05)
        self.assertEqual(result["outcome"],"deadline")
        self.assertIsNone(result["exit_code"])
        result,out,err=T["captured"](["chapter026-nonexistent-executable"],env,1)
        self.assertEqual(result["outcome"],"unavailable")


if __name__=="__main__":
    unittest.main()
