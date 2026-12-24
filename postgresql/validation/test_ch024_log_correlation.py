#!/usr/bin/env python3
"""Offline Chapter 024 regression tests; no database or lifecycle execution."""
import copy
import json
from pathlib import Path
import re
import runpy
import subprocess
import tempfile
import unittest
from unittest.mock import patch

S = Path(__file__).resolve().parents[1] / "scripts"
C = runpy.run_path(str(S / "024-correlate-json-logs.py"))
W = runpy.run_path(str(S / "024-lab-trace-workload.py"))
G = W["invoke"].__globals__
ROOT = Path("/tmp/postgresql-dbre-lab.Test123")
EPOCH = "1767225600.123456"
SOURCE = C["SOURCE"]


def fixtures():
    traces = []
    for i, op in enumerate(("fast", "slow", "timeout"), 1):
        tid = f"{i:032x}"
        traces.append(dict(trace_id=tid, span_id=f"{i:016x}", application_name="c024_"+tid,
                           operation=op, source_id=SOURCE, database="ops_lab",
                           pid=i, session_id=f"6955b900.{i:x}", postmaster_start_epoch=EPOCH,
                           start="2026-01-01T00:00:01+00:00", end="2026-01-01T00:00:02+00:00",
                           duration_ms=300, outcome="error" if i == 3 else "success",
                           client_exit_code=1 if i == 3 else 0,
                           state_code="57014" if i == 3 else None,
                           statement_timeout_confirmed=i == 3))
    logs = []
    for i in (1, 2):
        t = traces[i]
        logs.append(dict(dbname="ops_lab", pid=t["pid"], session_id=t["session_id"],
                         application_name=t["application_name"], line_num=4,
                         timestamp="2026-01-01 00:00:01.500 UTC",
                         error_severity="LOG" if i == 1 else "ERROR",
                         message="duration: 250.123 ms  statement: sensitive-marker" if i == 1 else "secret details",
                         state_code="00000" if i == 1 else "57014",
                         query_id=-(2**63) if i == 1 else 2**63-1,
                         statement="sensitive-marker", detail="sensitive-marker", context="sensitive-marker"))
    return logs, traces


class CorrelationTests(unittest.TestCase):
    def test_success_and_privacy(self):
        logs, traces = fixtures()
        result = C["correlate"](logs, traces, SOURCE)
        fast, slow, timeout = result["traces"]
        self.assertEqual(fast["match_status"], "NO_MATCH_NOT_PROOF_OF_HEALTH")
        self.assertEqual(slow["server_events"][0]["duration_ms"], 250.123)
        self.assertEqual(slow["server_events"][0]["query_id"], str(-(2**63)))
        self.assertEqual(timeout["server_events"][0]["query_id"], str(2**63-1))
        self.assertEqual(timeout["server_events"][0]["state_code"], "57014")
        self.assertTrue(timeout["statement_timeout_confirmed"])
        self.assertNotIn("sensitive-marker", json.dumps(result))
        self.assertNotIn("secret details", json.dumps(result))

    def test_identity_time_and_source(self):
        logs, traces = fixtures()
        for changed in [dict(logs[0], pid=9, session_id="6955b900.9"),
                        dict(logs[0], session_id="6955b901.2"),
                        dict(logs[0], timestamp="2026-01-01 00:00:02.501 UTC"),
                        dict(logs[0], dbname="other"), dict(logs[0], application_name="other")]:
            with self.subTest(changed=changed):
                r = C["correlate"]([changed], traces, SOURCE)
                self.assertEqual(r["traces"][1]["server_events"], [])
        self.assertEqual(len(C["correlate"]([dict(logs[0], timestamp="2026-01-01 00:00:02.500 UTC")],
                                           traces, SOURCE)["traces"][1]["server_events"]), 1)
        for source, skew in [("other", 500), (SOURCE, True), (SOURCE, 5001)]:
            with self.subTest(source=source, skew=skew):
                with self.assertRaises(ValueError):
                    C["correlate"](logs, traces, source, skew)

    def test_duplicates_and_order(self):
        logs, traces = fixtures()
        r = C["correlate"](logs + [copy.deepcopy(logs[0]), dict(logs[0], line_num=2)], traces, SOURCE)
        self.assertEqual(r["duplicate_records_skipped"], 1)
        self.assertEqual([v["session_line"] for v in r["traces"][1]["server_events"]], [2, 4])
        for changed in [dict(logs[0], message="different"), dict(logs[0], timestamp="2026-01-01 00:00:09.000 UTC")]:
            with self.assertRaises(ValueError):
                C["correlate"](logs + [changed], traces, SOURCE)

    def test_bad_trace_contract(self):
        logs, traces = fixtures()
        for key, value in [("postmaster_start_epoch", "1767225601"), ("pid", True), ("session_id", "6955b900.9"),
                           ("duration_ms", float("nan")), ("duration_ms", -1), ("start", "2026-01-01 00:00:01"),
                           ("end", "2026-01-01T00:00:00Z"), ("span_id", traces[0]["span_id"]),
                           ("database", "other"), ("source_id", "other"), ("client_exit_code", True),
                           ("state_code", "57014"), ("statement_timeout_confirmed", True), ("operation", "fast")]:
            with self.subTest(key=key, value=value):
                bad = copy.deepcopy(traces)
                bad[1][key] = value
                with self.assertRaises(ValueError):
                    C["correlate"](logs, bad, SOURCE)

    def test_bad_log_contract(self):
        logs, traces = fixtures()
        for key, value in [("pid", True), ("session_id", "x.2"), ("line_num", False), ("line_num", 0),
                           ("query_id", 2**63), ("query_id", True), ("state_code", "sensitive-marker"),
                           ("timestamp", "2026-01-01 00:00:01.500")]:
            with self.subTest(key=key, value=value):
                with self.assertRaises(ValueError):
                    C["correlate"]([dict(logs[0], **{key: value})], traces, SOURCE)

    def test_bad_json_and_cli_redaction(self):
        _, traces = fixtures()
        with tempfile.TemporaryDirectory() as temp:
            a, b = Path(temp)/"logs", Path(temp)/"traces"
            b.write_text("".join(json.dumps(t)+"\n" for t in traces))
            for raw in [b'{"sensitive-marker":', b'{"a":1,"a":2}\n', b'{"a":NaN}\n',
                        b'[]\n', b'\n', b'{"a":1}', b'\xff\n', b' '* (C["MAX_LINE"] + 1)]:
                with self.subTest(length=len(raw)):
                    a.write_bytes(raw)
                    with self.assertRaises((ValueError, UnicodeError)):
                        C["read_jsonl"](a)
            a.write_bytes(b'{"sensitive-marker":\n')
            args = ["python3", str(S/"024-correlate-json-logs.py"), str(a), str(b), "--source-id", SOURCE]
            result = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(result.returncode, 2)
            self.assertNotIn("sensitive-marker", result.stdout + result.stderr)
            self.assertFalse(json.loads(result.stdout)["valid"])
            a.write_bytes(b"")
            result = subprocess.run(args, capture_output=True, text=True)
            self.assertEqual(result.returncode, 0)
            self.assertTrue(all(not r["server_events"] for r in json.loads(result.stdout)["traces"]))


class WorkloadTests(unittest.TestCase):
    def test_session_guard(self):
        with patch.dict(G["os"].environ, {"PATH": "/bin", "HOME": "/tmp"}):
            with patch.object(G["subprocess"], "run") as proc:
                W["invoke"](ROOT, EPOCH, "lab_app", ["SELECT pg_sleep(0.25);"], "c024_test", True)
                args = proc.call_args.args[0]
                env = proc.call_args.kwargs["env"]
                gate = args[args.index("-c")+1]
                for term in ("current_database()='ops_lab'", "current_user='lab_app'",
                             "pg_postmaster_start_time()", "inet_server_port()=55432", "compute_query_id"):
                    self.assertIn(term, gate)
                self.assertEqual(args[-2:], ["-c", "SELECT pg_sleep(0.25);"])
                self.assertEqual(env["PGREQUIREAUTH"], "scram-sha-256")
                self.assertIn("default_transaction_read_only=on", env["PGOPTIONS"])
                self.assertIn("transaction_timeout=4s", env["PGOPTIONS"])

    def test_timeout_classification(self):
        err = "ERROR:  57014: canceling statement due to statement timeout\n"
        for code, out, message, confirmed in [
            (1, "1\n2|6955b900.2\n", err, True),
            (1, "1\n2|6955b900.2\n", err.replace("statement timeout", "user request"), False),
            (3, "1\n2|6955b900.2\n", err, False),
            (1, "", err, False)]:
            with self.subTest(code=code, out=out, message=message):
                with patch.dict(G, {"invoke": lambda *a, **kw: subprocess.CompletedProcess([], code, out, message)}):
                    record = W["make_record"](ROOT, EPOCH, "timeout")
                    self.assertEqual(record["statement_timeout_confirmed"], confirmed)
                    self.assertNotIn("canceling", json.dumps(record))

    def test_policy_drift(self):
        snap = dict(current_log=W["LOG"], settings={k: {"setting": v} for k,v in W["POLICY"].items()})
        W["check_policy"](snap, W["POLICY"], W["LOG"])
        for key in W["POLICY"]:
            altered = copy.deepcopy(snap)
            altered["settings"][key]["setting"] = "drift"
            with self.subTest(key=key), self.assertRaises(ValueError):
                W["check_policy"](altered, W["POLICY"], W["LOG"])

    def test_root_refusal(self):
        with patch.object(G["os"], "geteuid", return_value=0):
            with self.assertRaises(ValueError):
                W["run"](ROOT, "baseline")


class ControllerTests(unittest.TestCase):
    def test_fixed_start_options(self):
        controller = (S/"004-operations-lab.sh").read_text()
        fn = re.search(r"^start_node\(\) \{[\s\S]*?^\}", controller, re.M).group()
        with tempfile.TemporaryDirectory() as temp:
            d = Path(temp)/"primary"/"c024-logs"
            d.mkdir(parents=True, mode=0o700)
            shell = fn + "\n" + r'''
PG_LAB_ROOT="$1"
postgres_bin=/fake/postgres
preflight_start_node(){ return 0; }
owned_dir(){ return 0; }
no_untracked_postgres(){ return 0; }
live_pid(){ return 0; }
identity(){ return 0; }
fail(){ return 1; }
pg_ctl(){ printf '%s\n' "$*"; }
exec 9>/dev/null
unset PG_LAB_CONFIRM_JSONLOG
if start_node primary jsonlog; then exit 9; fi
PG_LAB_CONFIRM_JSONLOG=yes
if start_node standby1 jsonlog; then exit 10; fi
start_node primary jsonlog
touch "$PG_LAB_ROOT/primary/c024-logs/existing"
if start_node primary jsonlog; then exit 11; fi
start_node primary
'''
            result = subprocess.run(["bash", "-e", "-c", shell, "test", temp], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            lines = result.stdout.splitlines()
            self.assertEqual(len(lines), 2)
            for setting in ("logging_collector=on", "log_destination=jsonlog", "log_filename=c024.log",
                            "log_min_duration_statement=100ms", "log_parameter_max_length=0", "lc_messages=C"):
                self.assertIn(setting, lines[0])
            self.assertNotIn("logging_collector=on", lines[1])


    def test_restart_confirmation_baseline_and_restore(self):
        controller = (S/"004-operations-lab.sh").read_text()
        fn = re.search(r"^restart_primary\(\) \{[\s\S]*?^\}", controller, re.M).group()
        with tempfile.TemporaryDirectory() as temp:
            (Path(temp)/"primary").mkdir()
            shell = fn + "\n" + r'''
PG_LAB_ROOT="$1"
postgres_bin=fake_postgres
unset PG_LAB_CONFIRM_JSONLOG
disk_collector=off
no_clients=t
fake_postgres(){
  case "$*" in
    *logging_collector*) echo "$disk_collector" ;;
    *log_destination*) echo stderr ;;
    *compute_query_id*) echo auto ;;
    *shared_preload_libraries*) echo "" ;;
    *shared_buffers*) echo 64MB ;;
  esac
}
node_dir(){ return 0; }
live_pid(){ return 0; }
identity(){ return 0; }
owned_dir(){ return 0; }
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
if restart_primary jsonlog; then exit 9; fi
PG_LAB_CONFIRM_JSONLOG=yes
disk_collector=on
if restart_primary jsonlog; then exit 10; fi
disk_collector=off
no_clients=f
if restart_primary jsonlog; then exit 11; fi
no_clients=t
mkdir "$PG_LAB_ROOT/primary/c024-logs"
if restart_primary jsonlog; then exit 12; fi
rmdir "$PG_LAB_ROOT/primary/c024-logs"
restart_primary jsonlog
rm "$PG_LAB_ROOT/started"
restart_primary restore-jsonlog
'''
            result = subprocess.run(["bash", "-e", "-c", shell, "test", temp], capture_output=True, text=True)
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(result.stdout.count("stop called"), 2)
            self.assertIn("start primary jsonlog", result.stdout)
            self.assertIn("start primary\n", result.stdout)


if __name__ == "__main__":
    unittest.main()
