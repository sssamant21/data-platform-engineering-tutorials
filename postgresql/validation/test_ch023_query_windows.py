#!/usr/bin/env python3
"""Offline Chapter 023 regression tests; all lifecycle/SQL execution mocked."""
import copy
from decimal import Decimal
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

S=Path(__file__).resolve().parents[1]/"scripts"
R=runpy.run_path(str(S/"023-query-window-rank.py"))
L=runpy.run_path(str(S/"023-query-statistics-lab.py"))
G=L["session"].__globals__
ROOT=Path("/tmp/postgresql-dbre-lab.Test123")
TOKEN="c023-"+"a"*24
START=str(R["seconds_between"]("1970-01-01T00:00:00Z","2026-01-01T00:00:00Z"))
RUN={"token":TOKEN,"start":START,"oid":12345,"role_oid":12346,"extension_oid":12347}


def samples():
    before={"schema_version":2,"source_id":TOKEN,"server_addr":"127.0.0.1","server_port":55432,
            "server_version_num":180007,"postmaster_start":"2026-01-01T00:00:00Z","in_recovery":False,
            "database_oid":RUN["oid"],"database_name":"c023_queries","role_oid":RUN["role_oid"],
            "role_name":"lab_app","extension_oid":RUN["extension_oid"],"extension_version":"1.12",
            "policy":dict(L["POLICY"],max=5000),"capture_start":"2026-01-01T00:02:00Z",
            "sampled_at":"2026-01-01T00:02:00.001Z","global_reset":"2026-01-01T00:00:00Z",
            "dealloc":0,"info_before":{"global_reset":"2026-01-01T00:00:00Z","dealloc":0},
            "truncated":False,"entries":[]}
    for q in ("-9223372036854775808","9223372036854775807","10"):
        before["entries"].append(dict(userid=RUN["role_oid"],dbid=RUN["oid"],queryid=q,toplevel=True,
                stats_since="2026-01-01T00:01:00Z",calls=1,total_exec_time=10,rows=1,
                shared_blks_hit=1,shared_blks_read=0,temp_blks_written=0))
    after=copy.deepcopy(before)
    after.update(capture_start="2026-01-01T00:02:10Z",sampled_at="2026-01-01T00:02:10.001Z")
    after["entries"][0].update(calls=41,total_exec_time=110,rows=41,shared_blks_hit=401)
    after["entries"][1].update(calls=11,total_exec_time=90,rows=11,shared_blks_read=90)
    after["entries"][2].update(calls=4,total_exec_time=160,rows=4,temp_blks_written=8)
    return before,after


class RankTests(unittest.TestCase):
    def test_interval_rankings(self):
        a,b=samples()
        for kind,expected in [("execution","10"),("calls","-9223372036854775808"),
                              ("mean","10"),("shared_reads","9223372036854775807"),("temp_written","10")]:
            with self.subTest(kind=kind):
                r=R["compare"](a,b,rank_by=kind)
                self.assertEqual(r["ranked"][0]["queryid"],expected)
                self.assertEqual(Decimal(r["elapsed_seconds"]),10)
                self.assertFalse(r["partial"])
        out=R["compare"](a,b)
        first=out["ranked"][0]
        self.assertEqual(Decimal(first["interval_mean_exec_ms"]),50)
        self.assertEqual(Decimal(first["interval_rows_per_call"]),1)
        self.assertEqual(Decimal(first["calls_per_second"]),Decimal(".3"))
        threshold=R["compare"](a,b,rank_by="mean",min_calls=5)
        self.assertEqual(len(threshold["below_min_calls"]),1)
        self.assertEqual(len(threshold["ranked"]),2)

    def test_entry_exclusion_and_disappearance(self):
        a,b=samples()
        b["entries"][0]["stats_since"]="2026-01-01T00:02:05Z"
        b["entries"][1]["calls"]=0
        gone=b["entries"].pop()
        new=copy.deepcopy(gone);new["queryid"]="11";b["entries"].append(new)
        r=R["compare"](a,b)
        self.assertTrue(r["valid"]);self.assertTrue(r["partial"])
        self.assertEqual(len(r["ranked"]),0)
        self.assertEqual({e["reason"] for e in r["excluded"]},
                         {"entry epoch changed","counter decreased","new entry: baseline required"})
        self.assertEqual(r["disappeared"],[{"queryid":"10","toplevel":True}])

    def test_zero_call(self):
        a,b=samples();b["entries"]=copy.deepcopy(a["entries"])
        r=R["compare"](a,b)
        self.assertTrue(all(e["interval_mean_exec_ms"] is None for e in r["ranked"]))
        b["entries"][1]["rows"]+=1
        self.assertEqual(R["compare"](a,b)["excluded"][0]["reason"],"execution counters changed without a call")

    def test_identity_boundaries(self):
        a,b=samples()
        for k,v in [("source_id","node-b"),("server_addr","127.0.0.2"),("server_port",55433),
                    ("postmaster_start","2026-01-01T00:00:01Z"),("in_recovery",True),
                    ("extension_oid",5678),("extension_version","1.13"),("database_name","other"),
                    ("server_version_num",180008)]:
            with self.subTest(k=k):
                with self.assertRaisesRegex(ValueError,k): R["compare"](a,dict(b,**{k:v}))
        for k,v in [("global_reset","2026-01-01T00:02:05Z"),("dealloc",1)]:
            changed=copy.deepcopy(b);changed[k]=v;changed["info_before"][k]=v
            with self.subTest(marker=k):
                with self.assertRaisesRegex(ValueError,k): R["compare"](a,changed)
            changed=copy.deepcopy(b);changed[k]=v
            with self.assertRaises(ValueError): R["index"](changed)

    def test_window_and_policy(self):
        a,b=samples()
        for changed in [dict(b,capture_start="2026-01-01T00:02:00Z"),dict(b,sampled_at=a["sampled_at"]),
                        dict(b,sampled_at="2026-01-01T00:03:00Z"),dict(b,truncated=True),
                        dict(b,policy=dict(b["policy"],track="none")),dict(b,schema_version=1),
                        dict(b,policy=dict(b["policy"],track_planning="on"))]:
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError): R["compare"](a,changed)
        with self.assertRaises(ValueError): R["compare"](a,b,5)
        with self.assertRaises(ValueError): R["compare"](a,b,rank_by="bad")
        with self.assertRaises(ValueError): R["compare"](a,b,min_calls=0)

    def test_strict_input_and_privacy(self):
        a,_=samples()
        for k,v in [("queryid","0"),("queryid","01"),("queryid","-0"),("queryid","9223372036854775808"),
                    ("queryid",123),("queryid",None),("calls",True),("calls",-1),("rows",2**63),
                    ("total_exec_time",Decimal("NaN")),("total_exec_time",Decimal("1e400")),
                    ("dbid",3),("userid",3),("toplevel",1),("query","sensitive")]:
            with self.subTest(k=k,v=v):
                changed=copy.deepcopy(a);changed["entries"][0][k]=v
                with self.assertRaises(ValueError): R["index"](changed)
        changed=copy.deepcopy(a);changed["entries"].append(changed["entries"][0])
        with self.assertRaises(ValueError): R["index"](changed)
        for s in ['{"x":1,"x":2}','{"x":NaN}','{"x":Infinity}','{"a":{"x":1,"x":2}}']:
            with self.subTest(s=s):
                with self.assertRaises(ValueError): R["parse_sample"](s)
        self.assertEqual(R["parse_sample"]('{"x":0.1234567890123456789}')["x"],Decimal(".1234567890123456789"))
        with self.assertRaises(ValueError): R["parse_sample"](" "* (R["MAX_BYTES"]+1))

    def test_cli_error_and_success(self):
        a,b=samples()
        with tempfile.TemporaryDirectory() as temp:
            paths=[Path(temp)/i for i in ("a.json","b.json")]
            for p,x in zip(paths,(a,b)): p.write_text(json.dumps(x))
            cmd=["python3",str(S/"023-query-window-rank.py"),*map(str,paths)]
            r=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(r.returncode,0)
            self.assertTrue(json.loads(r.stdout)["valid"])
            b["info_before"]["dealloc"]=1
            paths[1].write_text(json.dumps(b))
            r=subprocess.run(cmd,capture_output=True,text=True)
            self.assertEqual(r.returncode,2)
            self.assertFalse(json.loads(r.stdout)["valid"])


class LabTests(unittest.TestCase):
    def test_same_session_identity_policy(self):
        for purpose,login,db in [("create","lab_admin","ops_lab"),("capture","lab_observer","c023_queries"),
                                ("workload","lab_app","c023_queries"),("reset","lab_admin","c023_queries"),
                                ("cleanup","lab_admin","ops_lab")]:
            with self.subTest(purpose=purpose):
                args,env=L["session"](ROOT,START,RUN,login,purpose,db)
                gate=args[args.index("-c")+1]
                self.assertIn(f"current_database()='{db}'",gate)
                self.assertIn("pg_postmaster_start_time()",gate)
                self.assertEqual("shared_preload_libraries" in gate, login!="lab_app")
                self.assertIn("current_setting('pg_stat_statements.save',true)='off'",gate)
                self.assertEqual(env["PGREQUIREAUTH"],"scram-sha-256")
                if purpose!="create":
                    self.assertIn("shobj_description",gate);self.assertIn(TOKEN,gate)
                if db=="c023_queries":
                    self.assertIn("pg_extension",gate);self.assertIn(str(RUN["extension_oid"]),gate)
                if purpose=="capture": self.assertIn("default_transaction_read_only=on",env["PGOPTIONS"])

    def test_preload_preflight_failure_prevents_app_work(self):
        for command in ("seed", "workload", "failure"):
            with self.subTest(command=command), patch.dict(G["H"], {
                "guard": Mock(return_value=(ROOT, None)), "read_owned": Mock(return_value=b""),
                "current_state": Mock(return_value="original"), "check_client": Mock(),
                "admin_start": Mock(return_value=START)
            }), patch.dict(G, {"read_run": Mock(return_value=RUN), "checked": Mock(
                    side_effect=ValueError("preload mismatch")), command: Mock()}), \
                    patch("sys.argv", ["lab", command]), patch.dict("os.environ", {"PG_LAB_ROOT": str(ROOT)}):
                self.assertNotEqual(L["main"](), 0)
                G["checked"].assert_called_once_with(ROOT, START, RUN, "lab_observer", "preflight", [])
                G[command].assert_not_called()

    def test_capture_exact_identity(self):
        a,_=samples()
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)
            with patch.dict(G,{"checked":Mock(return_value=[json.dumps(a)])}):
                L["capture"](ROOT,START,RUN,d,"a.json")
                self.assertEqual((d/"a.json").stat().st_mode&0o777,0o600)
                with self.assertRaises(ValueError): L["capture"](ROOT,START,RUN,d,"a.json")
            a["extension_oid"]+=1
            with patch.dict(G,{"checked":Mock(return_value=[json.dumps(a)])}):
                with self.assertRaises(ValueError): L["capture"](ROOT,START,RUN,d,"bad.json")
                self.assertFalse((d/"bad.json").exists())

    def test_timeout_exact_command_exit(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)
            reason="ERROR:  57014: canceling statement due to statement timeout\n"
            for status,out,err in [(3,"1\n",reason),(1,"",reason),(1,"1\n","ERROR:  57014: canceling statement due to user request\n")]:
                with self.subTest(status=status,out=out,err=err):
                    with patch.dict(G,{"execute":Mock(return_value=subprocess.CompletedProcess([],status,out,err))}):
                        with self.assertRaises(ValueError): L["failure"](ROOT,START,RUN,d)
            with patch.dict(G,{"execute":Mock(return_value=subprocess.CompletedProcess([],1,"1\n",reason))}):
                L["failure"](ROOT,START,RUN,d)
                self.assertEqual(json.loads((d/"timeout-proof.json").read_text())["sqlstate"],"57014")

    def test_reset_receipt_scope_and_replay(self):
        a,_=samples()
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp);G["H"]["private_write"](d/"pre.json",json.dumps(a).encode())
            def dispatch(*args,**kw):
                self.assertTrue((d/"reset-attempted").exists())
                return ["2026-01-01 00:02:01+00"]
            with patch.dict(G,{"checked":Mock(side_effect=dispatch)}):
                L["reset"](ROOT,START,RUN,d,"pre.json")
                sql=G["checked"].call_args.args[5][0]
                for part in [f"userid=>{RUN['role_oid']}::oid",f"dbid=>{RUN['oid']}::oid",
                             "queryid=>0::bigint","minmax_only=>false","EXCEPT SELECT * FROM actual",
                             "stats_reset IS NOT DISTINCT FROM","interval '300 seconds'","shobj_description"]:
                    self.assertIn(part,sql)
                self.assertTrue((d/"reset-ack.json").exists())
                with self.assertRaises(OSError): L["reset"](ROOT,START,RUN,d,"pre.json")
                self.assertEqual(G["checked"].call_count,1)

    def test_no_ack_no_replay_cleanup(self):
        a,_=samples()
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp);G["H"]["private_write"](d/"pre.json",json.dumps(a).encode())
            with patch.dict(G,{"checked":Mock(return_value=[])}):
                with self.assertRaises(ValueError): L["reset"](ROOT,START,RUN,d,"pre.json")
                self.assertTrue((d/"reset-attempted").exists());self.assertFalse((d/"reset-ack.json").exists())
            with patch.dict(G,{"checked":Mock(return_value=["t"])}):
                L["cleanup"](ROOT,START,RUN,d)
                call=G["checked"].call_args
                self.assertEqual(call.args[5][0],"DROP DATABASE c023_queries;")
                self.assertEqual(call.kwargs["db"],"ops_lab")
                self.assertIn("NOT EXISTS",call.kwargs["extra"])
                self.assertTrue((d/"cleaned").exists())

    def test_provision_receipts(self):
        with tempfile.TemporaryDirectory() as temp:
            d=Path(temp)/"evidence"
            with patch.dict(G,{"checked":Mock(side_effect=[["12345|12346"],["12347"]])}):
                L["provision"](ROOT,START,d)
                receipt=L["read_run"](d,START)
                self.assertEqual(receipt["extension_oid"],12347)
                calls=G["checked"].call_args_list
                self.assertIn("CREATE DATABASE",calls[0].args[5][0])
                self.assertIn("CREATE EXTENSION",calls[1].args[5][0])

    def test_fixed_query_mapping_and_workload(self):
        plan=json.dumps([{"Query Identifier":2**64-1,"Plan":{}}])
        with patch.dict(G,{"checked":Mock(return_value=plan.splitlines())}):
            self.assertEqual(L["explain_id"](ROOT,START,RUN,L["FAMILIES"]["lookup"]),"-1")
            self.assertNotIn("ANALYZE",G["checked"].call_args.args[5][0])
        with patch.dict(G,{"checked":Mock(return_value=["512"]*40+["25600"]*10)}):
            L["workload"](ROOT,START,RUN)
            self.assertEqual(len(G["checked"].call_args.args[5]),53)


class ControllerTests(unittest.TestCase):
    def test_start_options_and_refusals(self):
        controller=(S/"004-operations-lab.sh").read_text()
        fn=re.search(r"^start_node\(\) \{[\s\S]*?^\}",controller,re.M).group()
        with tempfile.TemporaryDirectory() as temp:
            shell=fn+"\n"+r'''
PG_LAB_ROOT="$1"
postgres_bin=/fake/postgres
unset PG_LAB_CONFIRM_PGSS
preflight_start_node(){ return 0; }
no_untracked_postgres(){ return 0; }
live_pid(){ return 0; }
identity(){ return 0; }
fail(){ return 1; }
pg_ctl(){ printf '%s\n' "$*"; }
exec 9>/dev/null
start_node primary
if start_node primary pgss; then exit 9; fi
PG_LAB_CONFIRM_PGSS=yes
if start_node standby1 pgss; then exit 10; fi
start_node primary pgss
'''
            p=subprocess.run(["bash","-e","-c",shell,"test",temp],capture_output=True,text=True)
            self.assertEqual(p.returncode,0,p.stderr)
            out=p.stdout.splitlines()
            self.assertEqual(len(out),2)
            self.assertNotIn("shared_preload_libraries",out[0])
            self.assertIn("shared_preload_libraries=pg_stat_statements",out[1])
            self.assertIn("pg_stat_statements.save=off",out[1])

    def test_restart_guards(self):
        controller=(S/"004-operations-lab.sh").read_text()
        fn=re.search(r"^restart_primary\(\) \{[\s\S]*?^\}",controller,re.M).group()
        with tempfile.TemporaryDirectory() as temp:
            shell=fn+"\n"+r'''
PG_LAB_ROOT="$1"
postgres_bin=fake_postgres
unset PG_LAB_CONFIRM_PGSS
disk_preload=
no_clients=t
fake_postgres(){
  case "$*" in
    *shared_preload_libraries*) printf '%s\n' "$disk_preload" ;;
    *compute_query_id*) echo auto ;;
    *shared_buffers*) echo 64MB ;;
  esac
}
node_dir(){ return 0; }
live_pid(){ return 0; }
identity(){ return 0; }
preflight_start_node(){ return 0; }
verify(){ return 0; }
no_untracked_postgres(){ return 0; }
fail(){ return 1; }
sql(){
  case "$*" in
    *pg_is_in_recovery*) echo f ;;
    *pg_postmaster_start_time*) if [[ -f "$PG_LAB_ROOT/started" ]]; then echo after; else echo before; fi ;;
    *NOT\ EXISTS*) echo "$no_clients" ;;
    *) echo t ;;
  esac
}
pg_ctl(){ printf '%s\n' "stop called"; }
start_node(){ touch "$PG_LAB_ROOT/started"; printf 'start %s\n' "$*"; }
if restart_primary pgss; then exit 9; fi
PG_LAB_CONFIRM_PGSS=yes
disk_preload=other
if restart_primary pgss; then exit 10; fi
disk_preload=
no_clients=f
if restart_primary pgss; then exit 11; fi
no_clients=t
restart_primary pgss
rm "$PG_LAB_ROOT/started"
restart_primary restore-pgss
'''
            p=subprocess.run(["bash","-e","-c",shell,"test",temp],capture_output=True,text=True)
            self.assertEqual(p.returncode,0,p.stderr)
            self.assertEqual(p.stdout.count("stop called"),2)
            self.assertIn("start primary pgss",p.stdout)
            self.assertIn("start primary\n",p.stdout)


if __name__=="__main__":
    unittest.main()
