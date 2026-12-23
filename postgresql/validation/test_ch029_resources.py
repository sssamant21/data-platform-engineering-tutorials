"""Offline Chapter 029 regression cases. No live PostgreSQL or host polling."""
from copy import deepcopy
from datetime import datetime, timedelta, timezone
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

P=Path(__file__).resolve().parents[1]/"scripts"
L=runpy.run_path(str(P/"029-resource-lab.py"))
IDENT={"db_oid":100,"version":180000}
START="100.000000"
TAG="c029-"+"a"*24
T=datetime(2026,12,22,12,tzinfo=timezone.utc)
RESET=(T-timedelta(days=1)).isoformat()


def row(fields,n):
    return {"stats_reset":RESET,**{key:n for key in fields}}


def sample(i):
    t=T+timedelta(seconds=i)
    return {"schema_version":2,"captured_at":(t+timedelta(milliseconds=1)).isoformat(),
            "stats_snapshot_at":t.isoformat(),"server_version_num":180000,"postmaster_start":RESET,
            "postmaster_epoch":START,"database_oid":100,"observer_pid":900,
            "activity_capped":False,"activity":[],"lock_edges":[],
            "database_stats":row(L["DB_COUNTS"],i),"checkpointer":row(L["CHECK_COUNTS"],i),
            "wal":row(L["WAL_COUNTS"],i),"io":[{"backend_type":"client backend","object":"relation",
            "context":"normal",**row(L["IO_COUNTS"],i)}]}


def window():
    return [sample(i) for i in range(10)]


def report(values):
    return L["summarize"](values,IDENT,START,TAG,"cpu")


class SnapshotTests(unittest.TestCase):
    def test_valid_window_and_elapsed(self):
        r=report(window())
        self.assertEqual(r["cumulative_elapsed_seconds"],9)
        self.assertEqual(r["database"]["fields"]["temp_bytes"],{"status":"comparable","delta":9,"per_second":1})
        self.assertTrue(r["timing_rates"].startswith("not_calculated"))

    def test_different_clock_not_iteration_count(self):
        values=window()
        for i,s in enumerate(values):
            s["stats_snapshot_at"]=(T+timedelta(seconds=2*i)).isoformat()
            s["captured_at"]=s["stats_snapshot_at"]
        self.assertEqual(report(values)["database"]["fields"]["temp_bytes"]["per_second"],0.5)

    def test_identity_change(self):
        for key,value in (("database_oid",999),("server_version_num",180001),("postmaster_epoch","200")):
            values=window();values[5][key]=value
            with self.subTest(key=key),self.assertRaises(ValueError):
                report(values)

    def test_reset_change_mid_window(self):
        values=window()
        values[5]["database_stats"]["stats_reset"]=T.isoformat()
        self.assertEqual(report(values)["database"]["status"],"reset_changed")

    def test_unknown_reset_not_zero(self):
        values=window()
        values[4]["wal"]["stats_reset"]=None
        self.assertEqual(report(values)["wal"]["status"],"unknown_reset")

    def test_reset_after_snapshot(self):
        values=window()
        values[0]["wal"]["stats_reset"]=(T+timedelta(seconds=1)).isoformat()
        with self.assertRaises(ValueError):
            report(values)

    def test_decrease_mid_window(self):
        values=window();values[7]["database_stats"]["blks_read"]=0
        r=report(values)["database"]["fields"]
        self.assertEqual(r["blks_read"]["status"],"counter_decreased")
        self.assertEqual(r["blks_hit"]["status"],"comparable")

    def test_null_unsupported_counter(self):
        values=window();values[4]["io"][0]["fsyncs"]=None
        self.assertEqual(report(values)["io"][0]["fields"]["fsyncs"]["status"],"unavailable")

    def test_missing_io_key(self):
        values=window()
        values[5]["io"].append({"backend_type":"checkpointer","object":"wal","context":"normal",**row(L["IO_COUNTS"],5)})
        rows=report(values)["io"]
        self.assertTrue(any(r["status"]=="missing_row" for r in rows))

    def test_duplicate_io_key(self):
        values=window();values[2]["io"].append(deepcopy(values[2]["io"][0]))
        with self.assertRaises(ValueError):
            report(values)

    def test_incomplete_or_nonmonotonic(self):
        values=window();values[5]["stats_snapshot_at"]=values[4]["stats_snapshot_at"]
        for bad in (values,window()[:-1]):
            with self.assertRaises(ValueError):
                report(bad)

    def test_clipped_activity_explicit(self):
        values=window();values[0]["activity_capped"]=True
        self.assertEqual(report(values)["activity_capped_samples"],1)

    def test_idle_query_age_rejected(self):
        values=window()
        values[0]["activity"]=[{"pid":1,"backend_start":RESET,"state":"idle",
                                "active_query_age_seconds":12,"application_name":TAG+"-cpu"}]
        with self.assertRaises(ValueError):
            report(values)

    def test_active_null_wait_not_cpu_claim(self):
        values=window()
        values[0]["activity"]=[{"pid":1,"backend_start":RESET,"state":"active","active_query_age_seconds":1,
                                "application_name":TAG+"-cpu","wait_event_type":None,"wait_event":None}]
        data=report(values)
        self.assertIsNone(data["fixture_activity"][0]["wait_event"])
        self.assertNotIn("cpu_saturated",data)

    def test_lock_edge_identity(self):
        values=window()
        values[1]["lock_edges"]=[{"holder_pid":10,"holder_start":RESET,"waiter_pid":11,"waiter_start":RESET}]
        self.assertEqual(report(values)["lock_edges"][0]["sample"],2)
        values[1]["lock_edges"].append(deepcopy(values[1]["lock_edges"][0]))
        with self.assertRaises(ValueError):
            report(values)

    def test_negative_or_boolean_counters_rejected(self):
        for value in (-1,True,1.5):
            values=window();values[4]["io"][0]["reads"]=value
            with self.subTest(value=value),self.assertRaises(ValueError):
                report(values)


class WorkloadTests(unittest.TestCase):
    def test_checksum_and_sleep(self):
        self.assertEqual(L["workload_result"]("64000000\n","cpu"),{"checksum":64000000})
        self.assertTrue(L["workload_result"]("\n","sleep")["completed"])
        for raw,phase in [("123","cpu"),("unexpected","sleep")]:
            with self.assertRaises(ValueError):
                L["workload_result"](raw,phase)

    def plan(self,space="Disk",rows=30000):
        return json.dumps([{"Plan":{"Node Type":"Sort","Actual Rows":rows,"Actual Loops":1,"Plan Rows":30000,
                                   "Shared Hit Blocks":0,"Temp Written Blocks":2,
                                   "Sort Method":"external merge" if space=="Disk" else "quicksort",
                                   "Sort Space Type":space,"Sort Space Used":1234},
                            "Execution Time":123}])

    def test_sort_actual_evidence_not_fixed_outcome(self):
        for space in ("Disk","Memory"):
            result=L["workload_result"](self.plan(space),"spill-low")
            self.assertEqual(result["sorts"][0]["space_type"],space)

    def test_sort_wrong_cardinality_or_space(self):
        for raw in (self.plan(rows=29999),self.plan(space="Unknown")):
            with self.assertRaises(ValueError):
                L["workload_result"](raw,"spill-high")


class ControllerTests(unittest.TestCase):
    def lab(self,tmp):
        lab=object.__new__(L["Lab"])
        lab.out=Path(tmp);lab.directory=Path(tmp)
        lab.identity=IDENT;lab.start=START;lab.tag=TAG;lab.catalog=None
        lab.root=Path(tmp)
        lab.monitor_only=False
        lab.gate=Mock(return_value="SELECT 1;")
        return lab

    def test_exclusive_directory_lock(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)
            with L["exclusive"](p):
                with self.assertRaises(BlockingIOError):
                    with L["exclusive"](p):
                        pass

    def test_capture_timeout_receipt_no_replay(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=self.lab(tmp)
            with patch("subprocess.run",side_effect=subprocess.TimeoutExpired("psql",10,output=b"partial")) as run:
                with self.assertRaises(ValueError):
                    lab.capture("workload","lab_admin","cpu",sql="SELECT 1;")
                self.assertEqual(json.loads((Path(tmp)/"workload-result.json").read_text())["execution"],"client_timeout")
                self.assertEqual((Path(tmp)/"workload.stdout").read_bytes(),b"partial")
                with self.assertRaises(FileExistsError):
                    lab.capture("workload","lab_admin","cpu",sql="SELECT 1;")
                run.assert_called_once()

    def test_bad_guard_or_warning_rejected(self):
        for rc,out,err in ((0,"0\n",""),(3,"1\n",""),(0,"1\n","WARNING: skipped")):
            with tempfile.TemporaryDirectory() as tmp,patch("subprocess.run",return_value=subprocess.CompletedProcess([],rc,out,err)):
                lab=self.lab(tmp)
                with self.assertRaises(ValueError):
                    lab.capture("sample","lab_observer","observer",sql="SELECT 1;")

    def test_before_and_after_workload(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=self.lab(tmp)
            events=[]
            lab.sample=Mock(side_effect=lambda i:(events.append(("sample",i)),sample(i-1))[1])
            lab.host_snapshot=Mock()
            lab.host_command=Mock()
            lab.workload=Mock(side_effect=lambda phase:events.append(("workload",phase)))
            lab.snapshot_catalog=Mock(return_value=None)
            with patch("time.sleep",return_value=None):
                lab.window("cpu")
            self.assertEqual(events[0],("sample",1))
            self.assertEqual(events[-1],("sample",10))
            self.assertIn(("workload","cpu"),events[1:-1])
            self.assertTrue((Path(tmp)/"cpu"/"window-complete.json").exists())

    def test_external_observer_does_not_dispatch_workload(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=self.lab(tmp);lab.monitor_only=True
            lab.sample=Mock(side_effect=lambda i:sample(i-1))
            lab.host_snapshot=Mock();lab.host_command=Mock();lab.workload=Mock();lab.snapshot_catalog=Mock()
            with patch("time.sleep",return_value=None):
                lab.window("c030-baseline")
            lab.workload.assert_not_called();lab.snapshot_catalog.assert_not_called()
            self.assertTrue((lab.out/"collection-status.txt").exists())
            with self.assertRaises(ValueError):
                lab.capture("bad","lab_admin","bad",sql="DROP TABLE x;")

    def test_failed_workload_has_no_completion_receipt(self):
        with tempfile.TemporaryDirectory() as tmp:
            lab=self.lab(tmp)
            lab.sample=Mock(side_effect=lambda i:sample(i-1))
            lab.host_snapshot=Mock();lab.host_command=Mock()
            lab.workload=Mock(side_effect=ValueError("failed"))
            with patch("time.sleep",return_value=None),self.assertRaises(ValueError):
                lab.window("cpu")
            self.assertFalse((Path(tmp)/"cpu"/"window-complete.json").exists())
            self.assertTrue((Path(tmp)/"cpu"/"phase-attempt.json").exists())


if __name__=="__main__":
    unittest.main()
