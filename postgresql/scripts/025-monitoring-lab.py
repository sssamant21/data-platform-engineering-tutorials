#!/usr/bin/env python3
"""Guarded Chapter 025 foreground services and private monitoring evidence."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import socket
import subprocess
import sys
import urllib.parse
import urllib.request

H = runpy.run_path(str(Path(__file__).with_name("012-hba-lab.py")))
ASSETS = Path(__file__).resolve().parents[1] / "monitoring" / "025"
FILES = ("prometheus.yml", "alertmanager.yml", "rules.yml", "rules.test.yml", "grafana-dashboard.json")
PORTS = {"exporter": 9187, "prometheus": 9090, "alertmanager": 9093, "receiver": 19093}
URI = ("127.0.0.1:55432/ops_lab?sslmode=disable&connect_timeout=3"
       "&application_name=c025_exporter&statement_timeout=3000"
       "&default_transaction_read_only=on")
# One required modern collector; explicitly disable every other collector
# registered in the v0.20.1 source (README defaults are not authoritative).
DISABLED = (
            "buffercache_summary", "database", "database_wraparound", "locks",
            "long_running_transactions", "postmaster", "process_idle", "replication",
            "replication_slots", "roles", "settings", "stat_activity",
            "stat_activity_autovacuum", "stat_archiver", "stat_bgwriter", "stat_checkpointer",
            "stat_progress_vacuum", "stat_replication", "stat_statements", "stat_user_tables",
            "stat_wal_receiver", "statio_user_indexes", "statio_user_tables", "wal",
            "xlog_location",
)
MAX_CAPTURE = 2 * 1024 * 1024
QUERIES = {
    "http": 'up{job="postgres-lab",instance="127.0.0.1:9187"}',
    "database": 'pg_up{job="postgres-lab",instance="127.0.0.1:9187"}',
    "legacy": 'pg_exporter_last_scrape_error{job="postgres-lab",instance="127.0.0.1:9187"}',
    "collector": 'pg_scrape_collector_success{job="postgres-lab",instance="127.0.0.1:9187",collector="stat_database"}',
    "backends": 'pg_stat_database_numbackends{job="postgres-lab",instance="127.0.0.1:9187",datname="ops_lab"}',
    "commits": 'pg_stat_database_xact_commit{job="postgres-lab",instance="127.0.0.1:9187",datname="ops_lab"}',
    "rollbacks": 'pg_stat_database_xact_rollback{job="postgres-lab",instance="127.0.0.1:9187",datname="ops_lab"}',
}


def clean_env():
    return {"PATH": os.environ["PATH"], "HOME": os.environ["HOME"], "LC_ALL": "C"}


def write_json(path, obj):
    H["private_write"](path, (json.dumps(obj, indent=2, allow_nan=False) + "\n").encode())


def one_query(root, epoch, role, query):
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = "c025_control"
    env["PGOPTIONS"] += " -c default_transaction_read_only=on -c transaction_timeout=5s"
    pred = H["predicate"](root, role, start=epoch)
    pred += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{epoch}'"
    args = H["args_for"](root, role) + [
        "-c", "SELECT 1 / CASE WHEN (" + pred + ") THEN 1 ELSE 0 END;",
        "-c", query]
    result = subprocess.run(args, env=env, text=True, capture_output=True, timeout=8)
    lines = result.stdout.splitlines()
    if result.returncode or result.stderr.strip() or len(lines) != 2 or lines[0] != "1":
        raise ValueError("Authenticated, same-session identity/query check failed")
    return lines[1]


def verify_observer(root, epoch):
    query = ("SELECT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='lab_observer' "
             "AND rolcanlogin AND NOT rolsuper AND NOT rolcreaterole AND NOT rolcreatedb "
             "AND pg_has_role(oid,'pg_monitor','member')) "
             "AND NOT EXISTS (SELECT 1 FROM pg_roles WHERE rolname='c025_missing_role');")
    if one_query(root, epoch, "lab_admin", query) != "t":
        raise ValueError("Observer role or nonexistent fault-role contract failed")
    if one_query(root, epoch, "lab_observer", "SELECT 1;") != "1":
        raise ValueError("Healthy observer probe failed")


def observer_password(root):
    matches = []
    for row in H["read_owned"](root / "credentials.pgpass").splitlines():
        parts = row.split(b":")
        if parts[:4] == [b"127.0.0.1", b"55432", b"*", b"lab_observer"]:
            if len(parts) != 5 or not re.fullmatch(rb"[0-9a-fA-F]{48}", parts[4]):
                raise ValueError("Unexpected observer passfile format")
            matches.append(parts[4])
    if len(matches) != 1:
        raise ValueError("Expected exactly one disposable observer password")
    return matches[0]


def port_free(port):
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as sock:
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", port))


def versions():
    output = {}
    found = {}
    for tool in ("postgres_exporter", "prometheus", "promtool", "alertmanager", "amtool"):
        result = subprocess.run([tool, "--version"], env=clean_env(), capture_output=True, text=True, timeout=8)
        match = re.search(r"\bversion\s+([0-9]+\.[0-9]+\.[0-9]+(?:[-+][^\s,]+)?)", result.stdout + result.stderr)
        if result.returncode or not match:
            raise ValueError("Required tool version could not be established")
        output[tool] = result.stdout + result.stderr
        found[tool] = match[1]
    if found["postgres_exporter"] != "0.20.1":
        raise ValueError("Require exact exporter release v0.20.1")
    if found["prometheus"] != found["promtool"] or found["alertmanager"] != found["amtool"]:
        raise ValueError("Require matching server and configuration/unit-test tools")
    return output


def prepare(root, epoch, evidence):
    verify_observer(root, epoch)
    for port in PORTS.values():
        port_free(port)
    installed = versions()
    secret = observer_password(root)
    evidence.mkdir(mode=0o700)  # Never reuse a prior monitoring run.
    cfg = evidence / "config"
    cfg.mkdir(mode=0o700)
    for name in FILES:
        H["private_write"](cfg / name, (ASSETS / name).read_bytes())
    H["private_write"](cfg / "exporter.yml", b"{}\n")
    for name in ("alertmanager-data", "prometheus-data"):
        (evidence / name).mkdir(mode=0o700)
    H["private_write"](evidence / "observer.password", secret)
    write_json(evidence / "versions.json", installed)
    H["private_write"](evidence / "primary-epoch", (epoch + "\n").encode())
    print("New private run prepared; check configs before starting any foreground service.")


def verified_config(evidence):
    cfg = evidence / "config"
    H["owned"](cfg, directory=True, mode=0o700)
    for name in FILES:
        if H["read_owned"](cfg / name, limit=MAX_CAPTURE) != (ASSETS / name).read_bytes():
            raise ValueError("Lab config changed; use a fresh reviewed run")
    if H["read_owned"](cfg / "exporter.yml") != b"{}\n":
        raise ValueError("Unexpected exporter config")
    return cfg


def check_configs(evidence, cfg):
    if versions() != json.loads(H["read_owned"](evidence / "versions.json", limit=MAX_CAPTURE)):
        raise ValueError("Tool version receipt changed")
    commands = (["promtool", "check", "config", "prometheus.yml"],
                ["promtool", "check", "rules", "rules.yml"],
                ["promtool", "test", "rules", "rules.test.yml"],
                ["amtool", "check-config", "alertmanager.yml"])
    output = []
    for args in commands:
        result = subprocess.run(args, cwd=cfg, env=clean_env(), capture_output=True, text=True, timeout=60)
        output.append({"command": args, "exit_code": result.returncode, "output": result.stdout + result.stderr})
        if result.returncode:
            write_json(evidence / "config-failure.json", output)
            raise ValueError("Monitoring tool check failed; private evidence retained")
    write_json(evidence / "config-passed.json", output)
    print("All four native configuration/rule checks passed.")


def service_args(service, mode, evidence, cfg):
    env = clean_env()
    if service == "exporter":
        if mode not in ("healthy", "invalid"):
            raise ValueError("Unknown exporter mode")
        env.update(DATA_SOURCE_URI=URI, DATA_SOURCE_USER="lab_observer" if mode == "healthy" else "c025_missing_role",
                   DATA_SOURCE_PASS_FILE=str(evidence / "observer.password"))
        args = ["postgres_exporter", "--config.file=" + str(cfg / "exporter.yml"),
                "--web.listen-address=127.0.0.1:9187", "--web.telemetry-path=/metrics",
                "--collection-timeout=5s", "--disable-default-metrics", "--no-auto-discover-databases",
                "--metric-prefix=pg", "--collector.stat_database"] + ["--no-collector." + name for name in DISABLED]
    elif service == "prometheus":
        args = ["prometheus", "--config.file=" + str(cfg / "prometheus.yml"),
                "--web.listen-address=127.0.0.1:9090", "--storage.tsdb.path=" + str(evidence / "prometheus-data"),
                "--storage.tsdb.retention.time=2h", "--storage.tsdb.retention.size=100MB"]
    elif service == "alertmanager":
        args = ["alertmanager", "--config.file=" + str(cfg / "alertmanager.yml"),
                "--web.listen-address=127.0.0.1:9093", "--cluster.listen-address=",
                "--storage.path=" + str(evidence / "alertmanager-data")]
    elif service == "receiver":
        env["PG_LAB_ROOT"] = str(evidence.parent)
        args = [sys.executable, str(Path(__file__).with_name("025-lab-alert-receiver.py").resolve())]
    else:
        raise ValueError("Unknown service")
    return args, env


def launch(root, epoch, evidence, cfg, service, mode):
    if not H["read_owned"](evidence / "config-passed.json", limit=MAX_CAPTURE):
        raise ValueError("Native config checks required")
    if versions() != json.loads(H["read_owned"](evidence / "versions.json", limit=MAX_CAPTURE)):
        raise ValueError("Tool version receipt changed")
    port_free(PORTS[service])
    if service == "exporter":
        verify_observer(root, epoch)
        if H["read_owned"](evidence / "observer.password") != observer_password(root):
            raise ValueError("Derived observer credential differs from guarded passfile")
    for name in ("prometheus-data", "alertmanager-data"):
        H["owned"](evidence / name, directory=True, mode=0o700)
    args, env = service_args(service, mode, evidence, cfg)
    # Replace this process, retaining foreground terminal control. No broad kill.
    os.execvpe(args[0], args, env)


def fetch(port, path):
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}),
                                         NoRedirect())
    with opener.open(f"http://127.0.0.1:{port}{path}", timeout=8) as response:
        data = response.read(MAX_CAPTURE + 1)
    if len(data) > MAX_CAPTURE:
        raise ValueError("Monitoring response exceeds evidence cap")
    return data


class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise ValueError("Unexpected redirect from loopback service")


def require_fault_phase(label, result):
    """Reserve the four fault filenames for observations of the named phase."""
    fault, _, state = label.partition("-")
    names = {"exporter": "PgExporterScrapeFailed", "authentication": "PgDatabaseProbeFailed"}
    if fault not in names or state not in ("pending", "firing"):
        return
    groups = [g for g in result["rules"]["groups"] if g["name"] == "postgres-lab-acceptance"]
    if len(groups) != 1:
        raise ValueError("Expected one lab rule group")
    rules = groups[0]["rules"]
    active = [(r["name"], r["state"]) for r in rules if r["state"] != "inactive"]
    if active != [(names[fault], state)] or any(r["health"] != "ok" for r in rules):
        raise ValueError("Check alert state and rule health before capturing this phase")
    expected = {"http": "0"} if fault == "exporter" else {"http": "1", "database": "0"}
    for key, value in expected.items():
        series = result["queries"][key]
        if len(series) != 1 or series[0]["value"][1] != value:
            raise ValueError("Fault vector not observed")


def snapshot(evidence, label):
    if not re.fullmatch(r"[A-Za-z0-9_-]{1,48}", label):
        raise ValueError("Simple unique evidence label required")
    result = {"queries": {}}
    for key, query in QUERIES.items():
        q = urllib.parse.urlencode({"query": query})
        response = json.loads(fetch(9090, "/api/v1/query?" + q))
        if response.get("status") != "success" or response.get("data", {}).get("resultType") != "vector":
            raise ValueError("Invalid instant vector response")
        result["queries"][key] = response["data"]["result"]
    for key in ("targets", "rules"):
        response = json.loads(fetch(9090, "/api/v1/" + key))
        if response.get("status") != "success":
            raise ValueError("Monitoring API returned unsuccessful status")
        result[key] = response["data"]
    require_fault_phase(label, result)
    write_json(evidence / (label + ".json"), result)
    print("Private target, rule and exact instant-vector evidence captured: " + label)


def cleanup(root, epoch, evidence):
    for port in PORTS.values():
        port_free(port)
    if one_query(root, epoch, "lab_admin",
                 "SELECT count(*) FROM pg_stat_activity WHERE application_name='c025_exporter';") != "0":
        raise ValueError("Exporter backend remains; stop its owned foreground process")
    secret = evidence / "observer.password"
    H["owned"](secret, mode=0o600)
    secret.unlink()
    print("Derived observer password removed; original passfile untouched.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("prepare", "check", "prometheus", "alertmanager",
                                           "receiver", "exporter", "probe", "snapshot", "metrics", "cleanup"))
    parser.add_argument("value", nargs="?")
    args = parser.parse_args()
    os.umask(0o077)
    try:
        root = Path(os.environ.get("PG_LAB_ROOT", ""))
        H["guard"](root)
        H["check_client"](root)
        epoch = H["admin_start"](root)
        evidence = root / "c025-evidence"
        if args.action == "prepare" and args.value is None:
            prepare(root, epoch, evidence)
            return
        H["owned"](evidence, directory=True, mode=0o700)
        if H["read_owned"](evidence / "primary-epoch").decode().strip() != epoch:
            raise ValueError("Primary changed since run preparation; stop owned services and investigate")
        cfg = verified_config(evidence)
        if args.action == "check" and args.value is None:
            check_configs(evidence, cfg)
        elif args.action == "exporter" and args.value in ("healthy", "invalid"):
            launch(root, epoch, evidence, cfg, "exporter", args.value)
        elif args.action in ("receiver", "alertmanager", "prometheus") and args.value is None:
            launch(root, epoch, evidence, cfg, args.action, None)
        elif args.action == "probe" and args.value is None:
            verify_observer(root, epoch)
            print("Authenticated PG18 observer read succeeded; not an application SLI.")
        elif args.action == "snapshot" and args.value is not None:
            snapshot(evidence, args.value)
        elif args.action == "metrics" and args.value is None:
            H["private_write"](evidence / "baseline-metrics.txt", fetch(9187, "/metrics"))
            print("Private exporter metrics captured.")
        elif args.action == "cleanup" and args.value is None:
            cleanup(root, epoch, evidence)
        else:
            raise ValueError("Invalid action arguments")
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired):
        parser.exit(2, "Monitoring lab action refused/failed; preserve private evidence and inspect only owned processes.\n")


if __name__ == "__main__":
    main()
