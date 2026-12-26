#!/usr/bin/env python3
"""Offline Chapter 025 tests; no PostgreSQL or monitoring service integration."""
import copy
import http.client
from http.server import HTTPServer
import json
import os
from pathlib import Path
import runpy
import subprocess
import tempfile
import threading
import unittest
from unittest.mock import patch

try:
    import yaml
except ImportError:
    yaml = None

S = Path(__file__).resolve().parents[1] / "scripts"
M = runpy.run_path(str(S / "025-monitoring-lab.py"))
R = runpy.run_path(str(S / "025-lab-alert-receiver.py"))
MG = M["service_args"].__globals__
RG = R["summarize"].__globals__
ROOT = Path("/tmp/postgresql-dbre-lab.Test123")
EPOCH = "1767225600.123456"
START = "2026-01-01T00:00:01.123456789Z"
END = "2026-01-01T00:01:01Z"


def payload(name="PgExporterScrapeFailed", status="firing", fingerprint="0000000000000001"):
    return dict(version="4", receiver=R["RECEIVER"], truncatedAlerts=0, status=status,
                alerts=[dict(status=status, labels=dict(R["SCOPE"], alertname=name,
                                                       unexpected="private-marker"),
                             fingerprint=fingerprint, startsAt=START, endsAt=END,
                             annotations={"description": "private-marker"})],
                commonAnnotations={"secret": "private-marker"})


def record(name, status, fp, second):
    r = R["summarize"](payload(name, status, fp))
    r["received_at"] = f"2026-01-01T00:02:{second:02d}+00:00"
    return r


def capture(rows):
    return "".join(json.dumps(r)+"\n" for r in rows).encode()


class ReceiverTests(unittest.TestCase):
    def test_exact_scope_and_redaction(self):
        row = R["summarize"](payload())
        self.assertEqual(row["status"], "firing")
        a = row["alerts"][0]
        self.assertEqual(a["labels"], dict(R["SCOPE"], alertname="PgExporterScrapeFailed"))
        self.assertEqual(a["starts_at"], "2026-01-01T00:00:01.123456+00:00")
        self.assertNotIn("private-marker", json.dumps(row))
        self.assertEqual(R["summarize"](payload(status="resolved"))["status"], "resolved")

    def test_invalid_envelope(self):
        for value in (None, [], dict(payload(), version=4), dict(payload(), receiver="other"),
                      dict(payload(), truncatedAlerts=True), dict(payload(), truncatedAlerts=1),
                      dict(payload(), alerts=[]), dict(payload(), alerts=[payload()["alerts"][0]]*21),
                      dict(payload(), status="resolved")):
            with self.subTest(value=value), self.assertRaises(ValueError):
                R["summarize"](value)

    def test_invalid_alert_fields(self):
        for key, value in (("status","bad"), ("fingerprint","secret-marker"),
                           ("startsAt","2026-01-01T00:00:01"), ("endsAt","invalid")):
            p = payload()
            p["alerts"][0][key] = value
            with self.subTest(key=key), self.assertRaises(ValueError):
                R["summarize"](p)
        for key in R["SCOPE"]:
            p = payload()
            p["alerts"][0]["labels"][key] = "wrong"
            with self.subTest(label=key), self.assertRaises(ValueError):
                R["summarize"](p)
        p = payload()
        p["alerts"][0]["labels"]["alertname"] = "unknown"
        with self.assertRaises(ValueError):
            R["summarize"](p)

    def test_duplicate_json_and_alert_identity(self):
        with self.assertRaises(ValueError):
            R["load_json"]('{"version":"4","version":"5"}')
        with self.assertRaises(ValueError):
            R["load_json"]('{"x":NaN}')
        p = payload()
        p["alerts"].append(copy.deepcopy(p["alerts"][0]))
        with self.assertRaises(ValueError):
            R["summarize"](p)

    def test_pairing(self):
        rows = [record("PgExporterScrapeFailed","firing","0000000000000001",1),
                record("PgExporterScrapeFailed","resolved","0000000000000001",2),
                record("PgDatabaseProbeFailed","firing","0000000000000002",3),
                record("PgDatabaseProbeFailed","resolved","0000000000000002",4)]
        pairs = R["delivery_pairs"](capture(rows))
        self.assertEqual({p["alertname"] for p in pairs},
                         {"PgExporterScrapeFailed", "PgDatabaseProbeFailed"})
        altered = copy.deepcopy(rows)
        altered[-1]["alerts"][0]["fingerprint"] = "0000000000000003"
        with self.assertRaises(ValueError):
            R["delivery_pairs"](capture(altered))
        altered = copy.deepcopy(rows)
        altered[-1]["alerts"][0]["starts_at"] = "2026-01-01T00:00:02+00:00"
        with self.assertRaises(ValueError):
            R["delivery_pairs"](capture(altered))
        for raw in (capture(rows[:-1]), capture(rows)[0:-1], capture(rows[::-1]), b""):
            with self.assertRaises(ValueError):
                R["delivery_pairs"](raw)

    def test_loopback_http_capture(self):
        # Actual HTTP transport against a temporary loopback port, no Alertmanager.
        with tempfile.TemporaryFile() as f, patch.dict(RG, {"MAX_RECORDS":1}):
            server = HTTPServer(("127.0.0.1", 0), R["handler"](f))
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            try:
                def request(path, body, content_type="application/json"):
                    conn = http.client.HTTPConnection("127.0.0.1", server.server_port, timeout=3)
                    try:
                        conn.request("POST", path, body=body, headers={"Content-Type":content_type})
                        response = conn.getresponse()
                        response.read()
                        return response.status
                    finally:
                        conn.close()
                self.assertEqual(request("/other", b"{}"), 404)
                self.assertEqual(request("/events", b"{}"), 400)
                self.assertEqual(request("/events", b"{}", "text/plain"), 415)
                self.assertEqual(request("/events", b'{"a":1,"a":2}'), 400)
                self.assertEqual(request("/events", b"x"*(R["MAX_REQUEST"]+1)), 413)
                body = json.dumps(payload()).encode()
                self.assertEqual(request("/events", body), 200)
                self.assertEqual(request("/events", body), 507)
            finally:
                server.shutdown()
                thread.join(timeout=3)
                server.server_close()
            f.seek(0)
            raw = f.read()
            self.assertEqual(len(raw.splitlines()), 1)
            self.assertNotIn(b"private-marker", raw)


class LauncherTests(unittest.TestCase):
    def test_clean_fixed_exporter_command(self):
        evidence = ROOT / "c025-evidence"
        with patch.dict(os.environ, {"DATA_SOURCE_NAME":"external", "PGHOST":"external",
                                     "HTTPS_PROXY":"external", "PG_EXPORTER_CONSTANT_LABELS":"secret"}):
            good, env = M["service_args"]("exporter","healthy",evidence,evidence/"config")
            bad, fault_env = M["service_args"]("exporter","invalid",evidence,evidence/"config")
        self.assertEqual(good, bad)
        self.assertEqual(set(env), {"PATH","HOME","LC_ALL","DATA_SOURCE_URI","DATA_SOURCE_USER","DATA_SOURCE_PASS_FILE"})
        self.assertEqual(env["DATA_SOURCE_USER"], "lab_observer")
        self.assertEqual(fault_env["DATA_SOURCE_USER"], "c025_missing_role")
        self.assertEqual({k:v for k,v in env.items() if k!="DATA_SOURCE_USER"},
                         {k:v for k,v in fault_env.items() if k!="DATA_SOURCE_USER"})
        self.assertTrue(env["DATA_SOURCE_URI"].startswith("127.0.0.1:55432/ops_lab?"))
        self.assertIn("&statement_timeout=3000&default_transaction_read_only=on",env["DATA_SOURCE_URI"])
        self.assertNotIn("options=",env["DATA_SOURCE_URI"])
        self.assertIn("--disable-default-metrics",good)
        self.assertIn("--collector.stat_database",good)
        self.assertIn("--no-collector.roles",good)
        self.assertIn("--no-collector.statio_user_tables",good)
        self.assertEqual(len(M["DISABLED"]),25)
        self.assertIn("--no-collector.stat_statements",good)
        with self.assertRaises(ValueError):
            M["service_args"]("exporter","external",evidence,evidence/"config")

    def test_other_services_loopback(self):
        evidence = ROOT / "c025-evidence"
        for service, port in [("prometheus",9090),("alertmanager",9093)]:
            args, env = M["service_args"](service,None,evidence,evidence/"config")
            self.assertIn(f"--web.listen-address=127.0.0.1:{port}",args)
            self.assertEqual(set(env), {"PATH","HOME","LC_ALL"})
        args,_ = M["service_args"]("alertmanager",None,evidence,evidence/"config")
        self.assertIn("--cluster.listen-address=",args)

    def test_guarded_query_and_failed_identity(self):
        result = subprocess.CompletedProcess([],0,"1\n1\n","")
        with patch.object(MG["subprocess"],"run",return_value=result) as mock:
            self.assertEqual(M["one_query"](ROOT,EPOCH,"lab_observer","SELECT 1;"),"1")
            args=mock.call_args.args[0]
            gate=args[args.index("-c")+1]
            for part in ("current_database()='ops_lab'","current_user='lab_observer'",
                         "pg_postmaster_start_time()",EPOCH,"inet_server_port()=55432"):
                self.assertIn(part,gate)
            self.assertEqual(args[-1],"SELECT 1;")
            env=mock.call_args.kwargs["env"]
            self.assertEqual(env["PGREQUIREAUTH"],"scram-sha-256")
            self.assertIn("default_transaction_read_only=on",env["PGOPTIONS"])
        for result in (subprocess.CompletedProcess([],1,"","denied"),
                       subprocess.CompletedProcess([],0,"0\n1\n",""),
                       subprocess.CompletedProcess([],0,"1\n1\n","warning")):
            with patch.object(MG["subprocess"],"run",return_value=result), self.assertRaises(ValueError):
                M["one_query"](ROOT,EPOCH,"lab_observer","SELECT 1;")

    def test_passfile_exact_entry(self):
        line=b"127.0.0.1:55432:*:lab_observer:"+b"a"*48+b"\n"
        with patch.dict(MG["H"],{"read_owned":lambda path:line}):
            self.assertEqual(M["observer_password"](ROOT),b"a"*48)
        for raw in (b"", line+line, line.replace(b"a"*48,b"short"), line.replace(b"55432",b"55433")):
            with patch.dict(MG["H"],{"read_owned":lambda path:raw}), self.assertRaises(ValueError):
                M["observer_password"](ROOT)

    def test_version_pairs(self):
        def fake(args,**kwargs):
            v="0.20.1" if args[0]=="postgres_exporter" else "3.5.0"
            return subprocess.CompletedProcess(args,0,f"{args[0]}, version {v} (revision: xyz)\n","")
        with patch.object(MG["subprocess"],"run",side_effect=fake):
            self.assertEqual(len(M["versions"]()),5)
        def wrong(args,**kw):
            result=fake(args,**kw)
            if args[0]=="promtool":
                result.stdout=result.stdout.replace("3.5.0","3.4.0")
            return result
        with patch.object(MG["subprocess"],"run",side_effect=wrong), self.assertRaises(ValueError):
            M["versions"]()

    def test_private_snapshot_no_zero_fill(self):
        def fetch(port,path):
            self.assertEqual(port,9090)
            if path.startswith("/api/v1/query?"):
                return b'{"status":"success","data":{"resultType":"vector","result":[]}}'
            return b'{"status":"success","data":{}}'
        with tempfile.TemporaryDirectory() as temp, patch.dict(MG,{"fetch":fetch}):
            d=Path(temp)
            M["snapshot"](d,"baseline")
            p=d/"baseline.json"
            self.assertEqual(p.stat().st_mode&0o777,0o600)
            self.assertTrue(all(v==[] for v in json.loads(p.read_text())["queries"].values()))
            with self.assertRaises(OSError):
                M["snapshot"](d,"baseline")

    def test_fault_snapshots_match_signal_and_rule_phase(self):
        for fault, name in (("exporter", "PgExporterScrapeFailed"),
                            ("authentication", "PgDatabaseProbeFailed")):
            for phase in ("pending", "firing"):
                rule = {"name": name, "state": phase, "health": "ok"}
                data = {"rules": {"groups": [{"name": "postgres-lab-acceptance", "rules": [rule]}]},
                        "queries": {"http": [{"value": [1, "0" if fault == "exporter" else "1"]}],
                                    "database": [{"value": [1, "0"]}]}}
                label = fault + "-" + phase
                M["require_fault_phase"](label, data)
                with self.assertRaises(ValueError):
                    M["require_fault_phase"](label, dict(data, rules={"groups": []}))
                for key, wrong in (("state", "inactive"), ("health", "err"), ("name", "PgTargetMissing")):
                    with patch.dict(rule, {key: wrong}), self.assertRaises(ValueError):
                        M["require_fault_phase"](label, data)
                with patch.dict(data["queries"], {"http": []}), self.assertRaises(ValueError):
                    M["require_fault_phase"](label, data)
                if fault == "authentication":
                    with patch.dict(data["queries"], {"database": [{"value": [1, "1"]}]}), self.assertRaises(ValueError):
                        M["require_fault_phase"](label, data)

    def test_early_capture_leaves_evidence_name_free(self):
        def fetch(port, path):
            if path.startswith("/api/v1/query?"):
                return b'{"status":"success","data":{"resultType":"vector","result":[]}}'
            return b'{"status":"success","data":{"groups":[]}}'
        with tempfile.TemporaryDirectory() as tmp, patch.dict(MG, {"fetch": fetch}):
            with self.assertRaises(ValueError):
                M["snapshot"](Path(tmp), "exporter-pending")
            self.assertFalse(list(Path(tmp).iterdir()))

    def test_cleanup_only_derived_password(self):
        with tempfile.TemporaryDirectory() as tmp:
            d=Path(tmp)
            derived=d/"observer.password"
            original=d/"credentials.pgpass"
            derived.write_bytes(b"secret")
            derived.chmod(0o600)
            original.write_bytes(b"original")
            for active in ("1","0"):
                with patch.dict(MG,{"port_free":lambda p:None,"one_query":lambda *a:active}):
                    if active=="1":
                        with self.assertRaises(ValueError):
                            M["cleanup"](ROOT,EPOCH,d)
                        self.assertTrue(derived.exists())
                    else:
                        M["cleanup"](ROOT,EPOCH,d)
            self.assertFalse(derived.exists())
            self.assertEqual(original.read_bytes(),b"original")


class AssetTests(unittest.TestCase):
    @unittest.skipIf(yaml is None,"PyYAML needed for YAML structural checks")
    def test_rules_and_fixture_contract(self):
        a=M["ASSETS"]
        rules=yaml.safe_load((a/"rules.yml").read_text())["groups"][0]["rules"]
        fixtures=yaml.safe_load((a/"rules.test.yml").read_text())["tests"]
        by_name={r["alert"]:r for r in rules}
        self.assertEqual(set(by_name),R["NAMES"])
        self.assertEqual(len(fixtures),18)
        self.assertEqual(sum(len(f["alert_rule_test"]) for f in fixtures),125)
        for f in fixtures:
            for case in f["alert_rule_test"]:
                rule=by_name[case["alertname"]]
                self.assertEqual(rule["for"],"1m")
                self.assertIn("data-platform-engineering-tutorials",rule["annotations"]["runbook_url"])
                for alert in case["exp_alerts"]:
                    self.assertEqual(alert["exp_labels"],R["SCOPE"])
                    self.assertEqual(alert["exp_annotations"],rule["annotations"])
        for key in M["QUERIES"]:
            self.assertIn("postgres-lab",M["QUERIES"][key])
        prom=yaml.safe_load((a/"prometheus.yml").read_text())
        am=yaml.safe_load((a/"alertmanager.yml").read_text())
        self.assertEqual(prom["scrape_configs"][0]["static_configs"][0]["targets"],["127.0.0.1:9187"])
        self.assertEqual(am["route"]["receiver"],R["RECEIVER"])
        self.assertEqual(am["receivers"][0]["webhook_configs"][0]["url"],"http://127.0.0.1:19093/events")
        self.assertTrue(am["receivers"][0]["webhook_configs"][0]["send_resolved"])

    def test_dashboard_fixed_scope_and_no_zero_fill(self):
        d=json.loads((M["ASSETS"]/"grafana-dashboard.json").read_text())
        self.assertEqual(d["timezone"],"utc")
        self.assertEqual(len(d["panels"]),7)
        self.assertEqual(len({p["id"] for p in d["panels"]}),7)
        for panel in d["panels"]:
            for target in panel["targets"]:
                self.assertIn('instance="127.0.0.1:9187"',target["expr"])
                self.assertNotIn("or vector(0)",target["expr"])
                if "pg_stat_database_" in target["expr"]:
                    self.assertIn('datname="ops_lab"',target["expr"])
            self.assertEqual(panel["fieldConfig"]["defaults"]["noValue"],"NO DATA")


if __name__ == "__main__":
    unittest.main()
