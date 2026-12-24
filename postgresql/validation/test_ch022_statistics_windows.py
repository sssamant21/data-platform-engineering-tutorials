#!/usr/bin/env python3
"""Offline tests: no PostgreSQL processes, connections or real reset/drop actions."""
import copy
from decimal import Decimal
import json
from pathlib import Path
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "scripts"
D = runpy.run_path(str(SCRIPTS / "022-statistics-window-delta.py"))
L = runpy.run_path(str(SCRIPTS / "022-statistics-lab.py"))
G = L["session"].__globals__
ROOT = Path("/tmp/postgresql-dbre-lab.Test123")
TOKEN = "c022-" + "a"*24
START = str(D["seconds_between"]("1970-01-01T00:00:00Z", "2026-01-01T00:00:00Z"))
RUN = {"token": TOKEN, "start": START, "oid": 12345}


def samples():
    before = {
        "schema_version": 2, "source_id": TOKEN, "server_addr": "127.0.0.1",
        "server_port": 55432, "server_version_num": 180007,
        "postmaster_start": "2026-01-01T00:00:00Z", "in_recovery": False,
        "database_oid": 12345, "database_name": "c022_stats",
        "track_counts": "on", "stats_fetch_consistency": "snapshot",
        "stats_reset": "2026-01-01T00:01:00Z",
        "snapshot_at": "2026-01-01T00:02:00Z", "sampled_at": "2026-01-01T00:02:00.001Z",
        "counters": dict.fromkeys(D["COUNTERS"], 0), "gauges": {"numbackends": 2}
    }
    after = copy.deepcopy(before)
    after.update(snapshot_at="2026-01-01T00:02:10Z", sampled_at="2026-01-01T00:02:10.001Z")
    after["counters"].update(xact_commit=120, blks_read=100, blks_hit=900)
    after["gauges"]["numbackends"] = 1
    return before, after


class DeltaTests(unittest.TestCase):
    def test_arithmetic_and_gauge(self):
        before, after = samples()
        out = D["compare"](before, after)
        self.assertTrue(out["valid"])
        self.assertEqual(Decimal(out["snapshot_elapsed_seconds"]), 10)
        self.assertEqual(Decimal(out["rates_per_second"]["xact_commit"]), 12)
        self.assertEqual(Decimal(out["interval_buffer_hit_ratio"]), Decimal(".9"))
        self.assertEqual(out["numbackends_points"], {"before": 2, "after": 1})
        self.assertEqual(out["reset_marker_status"], "present")
        self.assertEqual(out["database_oid"], RUN["oid"])

    def test_zero_access_and_null_marker(self):
        before, after = samples()
        after["counters"] = copy.deepcopy(before["counters"])
        before["stats_reset"] = after["stats_reset"] = None
        out = D["compare"](before, after)
        self.assertIsNone(out["interval_buffer_hit_ratio"])
        self.assertEqual(out["reset_marker_status"], "not recorded")
        after["stats_reset"] = "2026-01-01T00:02:05Z"
        with self.assertRaisesRegex(ValueError, "stats_reset"):
            D["compare"](before, after)

    def test_reset_refill_and_decrease(self):
        before, after = samples()
        after["stats_reset"] = "2026-01-01T00:02:05Z"
        with self.assertRaisesRegex(ValueError, "stats_reset"):
            D["compare"](before, after)
        after["stats_reset"] = before["stats_reset"]
        before["counters"]["temp_bytes"] = 1
        with self.assertRaisesRegex(ValueError, "temp_bytes decreased"):
            D["compare"](before, after)

    def test_identity_change(self):
        before, after = samples()
        for field, value in [
            ("source_id", "node-b"), ("database_oid", 12346),
            ("database_name", "other"), ("server_addr", "127.0.0.2"),
            ("server_port", 55433), ("server_version_num", 180008),
            ("postmaster_start", "2026-01-01T00:00:01Z"), ("in_recovery", True),
        ]:
            with self.subTest(field=field):
                changed = dict(after, **{field:value})
                with self.assertRaisesRegex(ValueError, field):
                    D["compare"](before, changed)

    def test_time_and_gap(self):
        before, after = samples()
        for changed in [
            dict(after, snapshot_at=before["snapshot_at"]),
            dict(after, sampled_at="2026-01-01T00:02:09Z"),
            dict(after, sampled_at="2026-01-01T00:02:21Z"),
            dict(after, snapshot_at="2026-01-01T00:02:00.000500Z"),
            dict(after, stats_reset="2026-01-01T00:02:10.000500Z"),
            dict(after, snapshot_at="2026-01-01T00:10:00Z", sampled_at="2026-01-01T00:10:00Z"),
        ]:
            with self.subTest(changed=changed):
                with self.assertRaises(ValueError):
                    D["compare"](before, changed)
        with self.assertRaises(ValueError):
            D["compare"](before, after, 5)
        with self.assertRaises(ValueError):
            D["compare"](before, after, 0)

    def test_normalize_timezone_and_ipv6(self):
        before, after = samples()
        before["server_addr"] = "2001:db8::1"
        after["server_addr"] = "2001:0db8:0:0:0:0:0:1"
        after["postmaster_start"] = "2025-12-31T19:00:00-05:00"
        after["stats_reset"] = "2025-12-31T19:01:00-05:00"
        self.assertTrue(D["compare"](before, after)["valid"])

    def test_schema_tracking_and_endpoint(self):
        before, _ = samples()
        for changes in [
            {"schema_version":1}, {"schema_version":True}, {"track_counts":"off"},
            {"stats_fetch_consistency":"cache"}, {"server_version_num":190000},
            {"server_addr":"not-an-ip"}, {"server_addr":None}, {"server_port":65536},
            {"server_port":True}, {"database_oid":0}, {"database_oid":2**32},
            {"in_recovery":0}, {"source_id":" injected "}, {"extra_field":1},
            {"gauges":{"numbackends":-1}}, {"gauges":{"numbackends":True}},
        ]:
            with self.subTest(changes=changes):
                with self.assertRaises(ValueError):
                    D["validate"](dict(before, **changes))
        D["validate"](dict(before, server_addr=None, server_port=None))
        for val in (-1, True, 2**63, "1", 1.5):
            bad = copy.deepcopy(before)
            bad["counters"]["blks_read"] = val
            with self.subTest(val=val):
                with self.assertRaises(ValueError):
                    D["validate"](bad)
        bad = copy.deepcopy(before)
        del bad["counters"]["deadlocks"]
        with self.assertRaises(ValueError):
            D["validate"](bad)

    def test_parser_and_timestamp(self):
        for text in ('{"a":1,"a":2}', '{"a":NaN}', '{"a":Infinity}', '{"a":1', '{"x":{"a":1,"a":2}}'):
            with self.subTest(text=text):
                with self.assertRaises(ValueError):
                    D["parse_sample"](text)
        for value in ("2026-01-01", "2026-01-01T00:00:00", "2026-01-01T00:00:00+00:99",
                      "2026-01-01T00:00:00.0000001Z", None):
            with self.subTest(value=value):
                with self.assertRaises(ValueError):
                    D["timestamp"](value)
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp)/"oversize.json"
            path.write_bytes(b"x" * (D["MAX_BYTES"]+1))
            with self.assertRaises(ValueError):
                D["read_sample"](path)

    def test_cli_exit_status(self):
        before, after = samples()
        with tempfile.TemporaryDirectory() as temp:
            a, b = Path(temp)/"a.json", Path(temp)/"b.json"
            a.write_text(json.dumps(before), encoding="utf-8")
            b.write_text(json.dumps(after), encoding="utf-8")
            cmd = ["python3", str(SCRIPTS/"022-statistics-window-delta.py"), str(a), str(b)]
            passed = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(passed.returncode, 0)
            self.assertTrue(json.loads(passed.stdout)["valid"])
            after["stats_reset"] = "2026-01-01T00:02:05Z"
            b.write_text(json.dumps(after), encoding="utf-8")
            failed = subprocess.run(cmd, capture_output=True, text=True)
            self.assertEqual(failed.returncode, 2)
            self.assertIn("stats_reset", json.loads(failed.stdout)["reason"])


class GuardTests(unittest.TestCase):
    def test_same_session_and_policies(self):
        for purpose, role, db in [
            ("create","lab_admin","ops_lab"), ("capture","lab_observer","c022_stats"),
            ("observer","lab_observer","c022_stats"), ("workload","lab_app","c022_stats"),
            ("xact","lab_app","c022_stats"), ("reset","lab_admin","c022_stats"),
            ("cleanup","lab_admin","ops_lab")
        ]:
            with self.subTest(purpose=purpose):
                args, env = L["session"](ROOT, START, RUN, role, purpose, db)
                gate = args[args.index("-c")+1]
                self.assertIn(f"current_database()='{db}'", gate)
                self.assertIn("pg_postmaster_start_time()", gate)
                self.assertIn("127.0.0.1", gate)
                self.assertIn("55432", gate)
                self.assertEqual(args[args.index("-d")+1], db)
                self.assertEqual(env["PGREQUIREAUTH"], "scram-sha-256")
                self.assertNotIn("PGPASSWORD", env)
                if purpose != "create":
                    self.assertIn("shobj_description", gate)
                    self.assertIn(str(RUN["oid"]), gate)
                    self.assertIn(TOKEN, gate)
                if purpose in ("capture", "observer"):
                    self.assertIn("default_transaction_read_only=on", env["PGOPTIONS"])
                if db == "c022_stats":
                    self.assertIn("obj_description(c.oid", gate)

    def test_refused_inputs(self):
        for run in [dict(RUN, token="bad"), dict(RUN, oid=0), dict(RUN, oid=True)]:
            with self.subTest(run=run):
                with self.assertRaises(ValueError):
                    L["database_predicate"](run)
        for name in ["../a.json", "run.json", "provisioned.json", "a.txt", "", None]:
            with self.subTest(name=name):
                with self.assertRaises(ValueError):
                    L["sample_name"](name)

    def test_capture_and_exact_sample_identity(self):
        before, _ = samples()
        with tempfile.TemporaryDirectory() as temp:
            path=Path(temp)
            with patch.dict(G, {"run_commands":Mock(return_value=[json.dumps(before)])}):
                L["capture"](ROOT, START, RUN, path, "before.json")
                self.assertEqual((path/"before.json").stat().st_mode & 0o777, 0o600)
                with self.assertRaises(ValueError):
                    L["capture"](ROOT, START, RUN, path, "before.json")
            for field, value in [("database_oid",12346), ("source_id","wrong"), ("in_recovery",True),
                                 ("postmaster_start","2026-01-01T00:00:01Z"), ("server_addr","127.0.0.2")]:
                with self.subTest(field=field):
                    with patch.dict(G, {"run_commands":Mock(return_value=[json.dumps(dict(before, **{field:value}))])}):
                        with self.assertRaises(ValueError):
                            L["capture"](ROOT, START, RUN, path, "bad.json")
                        self.assertFalse((path/"bad.json").exists())

    def test_run_receipt(self):
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            G["H"]["private_write"](p/"run.json", json.dumps({"token":TOKEN,"start":START}).encode())
            G["H"]["private_write"](p/"provisioned.json", json.dumps(RUN).encode())
            self.assertEqual(L["read_run"](p, START), RUN)
            with self.assertRaises(ValueError):
                L["read_run"](p, "123")
            G["H"]["private_write"](p/"cleaned", b"closed")
            with self.assertRaises(ValueError):
                L["read_run"](p, START)

    def test_reset_acknowledgement_and_no_replay(self):
        before,_=samples()
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            G["H"]["private_write"](p/"pre.json", json.dumps(before).encode())
            def respond(*args, **kw):
                self.assertTrue((p/"reset-attempted").exists())
                return ["|reset-issued"] if args[4]=="reset" else []
            with patch.dict(G, {"run_commands":Mock(side_effect=respond)}):
                L["reset"](ROOT, START, RUN, p, "pre.json")
                calls = G["run_commands"].call_args_list
                self.assertEqual(len(calls),2)
                sql = calls[0].args[5][0]
                for term in ("pg_stat_reset()", "stats_reset IS NOT DISTINCT FROM",
                             "current_database()='c022_stats'", "interval '300 seconds'",
                             "shobj_description", "obj_description", "NOT EXISTS"):
                    self.assertIn(term, sql)
                self.assertTrue((p/"reset-acknowledged").exists())
                with self.assertRaises(OSError):
                    L["reset"](ROOT, START, RUN, p, "pre.json")
                self.assertEqual(G["run_commands"].call_count,2)

    def test_reset_unknown_outcome_and_cleanup(self):
        before,_=samples()
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp)
            G["H"]["private_write"](p/"pre.json", json.dumps(before).encode())
            with patch.dict(G, {"run_commands":Mock(return_value=[])}):
                with self.assertRaises(ValueError):
                    L["reset"](ROOT, START, RUN, p, "pre.json")
                self.assertTrue((p/"reset-attempted").exists())
                self.assertFalse((p/"reset-acknowledged").exists())
            with patch.dict(G, {"run_commands":Mock(return_value=["t"])}):
                L["cleanup"](ROOT, START, RUN, p)
                call=G["run_commands"].call_args
                self.assertEqual(call.kwargs["db"], "ops_lab")
                self.assertIn("NOT EXISTS", call.kwargs["extra"])
                self.assertEqual(call.args[5][0], "DROP DATABASE c022_stats;")
                self.assertNotIn("FORCE", " ".join(call.args[5]))
                self.assertTrue((p/"cleaned").exists())

    def test_provision_receipts_and_scoped_commands(self):
        with tempfile.TemporaryDirectory() as temp:
            e=Path(temp)/"evidence"
            with patch.dict(G, {"run_commands":Mock(side_effect=[["12345"],[]])}):
                L["provision"](ROOT, START, e)
                r=L["read_run"](e, START)
                self.assertEqual(r["oid"], 12345)
                first, second = G["run_commands"].call_args_list
                self.assertEqual(first.kwargs["db"],"ops_lab")
                self.assertIn("CREATE DATABASE c022_stats OWNER lab_admin TEMPLATE template0;",first.args[5])
                self.assertIn("COMMENT ON DATABASE", " ".join(first.args[5]))
                self.assertIn("REVOKE CONNECT", " ".join(first.args[5]))
                self.assertIn("COMMENT ON TABLE", " ".join(second.args[5]))
                self.assertIn("ANALYZE c022_metrics.probe;", second.args[5])

    def test_command_error_validation(self):
        with patch.object(G["subprocess"], "run") as mock:
            for code, out, err in [(3,"","guard failed"), (0,"not-guard\n",""), (0,"1\n","warning")]:
                mock.return_value=subprocess.CompletedProcess([],code,out,err)
                with self.subTest(code=code,out=out,err=err):
                    with self.assertRaises(ValueError):
                        L["run_commands"](ROOT,START,RUN,"lab_admin","reset",["SELECT 1;"])
            mock.return_value=subprocess.CompletedProcess([],0,"1\npayload\n","")
            self.assertEqual(L["run_commands"](ROOT,START,RUN,"lab_admin","reset",["SELECT 1;"]),["payload"])


if __name__ == "__main__":
    unittest.main()
