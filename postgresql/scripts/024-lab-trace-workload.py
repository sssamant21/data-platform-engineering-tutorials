#!/usr/bin/env python3
"""Fixed, read-only Chapter 024 workload and private logging evidence."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import runpy
import subprocess
import time
import uuid

H = runpy.run_path(str(Path(__file__).with_name("012-hba-lab.py")))
SOURCE = "chapter004-primary-55432"
POLICY = dict(logging_collector="on", log_destination="jsonlog",
              log_directory="c024-logs", log_filename="c024.log",
              log_rotation_age="0", log_rotation_size="0", log_file_mode="0600",
              log_min_duration_statement="100", log_min_duration_sample="-1",
              log_transaction_sample_rate="0", log_statement="none",
              log_duration="off", log_parameter_max_length="0",
              log_parameter_max_length_on_error="0", log_min_error_statement="error",
              log_min_messages="warning", compute_query_id="on", log_timezone="UTC",
              lc_messages="C", shared_preload_libraries="")
BASELINE = dict(logging_collector="off", log_destination="stderr",
                compute_query_id="auto", shared_preload_libraries="")
LOG = "c024-logs/c024.json"
MAX_RAW = 16 * 1024 * 1024
OPERATIONS = dict(fast=["SELECT 1;"], slow=["SELECT pg_sleep(0.25);"],
                  timeout=["SET statement_timeout='100ms';", "SELECT pg_sleep(2);"])


def invoke(root, epoch, role, commands, app="c024_control", require_json=False):
    pred = H["predicate"](root, role, start=epoch)
    pred += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{epoch}'"
    if require_json:
        # The low-privilege session cannot inspect every protected setting.
        # Verify the full policy in a fresh admin session before each workload.
        pred += " AND current_setting('compute_query_id')='on'"
    args = H["args_for"](root, role)
    args += ["-c", "SELECT 1 / CASE WHEN (" + pred + ") THEN 1 ELSE 0 END;"]
    for sql in commands:
        args += ["-c", sql]
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = app
    env["PGOPTIONS"] += (
        " -c default_transaction_read_only=on -c transaction_timeout=4s"
        " -c idle_in_transaction_session_timeout=4s -c statement_timeout=2s")
    return subprocess.run(args, env=env, capture_output=True, text=True, timeout=8)


def admin(root, epoch, query):
    result = invoke(root, epoch, "lab_admin", [query])
    lines = result.stdout.splitlines()
    if result.returncode or result.stderr.strip() or len(lines) != 2 or lines[0] != "1":
        raise ValueError("Authenticated settings capture failed")
    return json.loads(lines[1])


def snapshot(root, epoch):
    names = ",".join("'" + name + "'" for name in POLICY)
    sql = ("SELECT json_build_object('settings',jsonb_object_agg(name, "
           "jsonb_build_object('setting',setting,'unit',unit,'source',source)),"
           "'current_log',pg_current_logfile('jsonlog')) FROM pg_settings "
           f"WHERE name IN ({names});")
    result = admin(root, epoch, sql)
    if set(result["settings"]) != set(POLICY):
        raise ValueError("Incomplete settings inventory")
    return result


def check_policy(snap, expected, logfile):
    if (snap["current_log"] != logfile or
            any(snap["settings"][k]["setting"] != v for k, v in expected.items())):
        raise ValueError("Unexpected logging configuration or current destination")


def write_json(path, value):
    H["private_write"](path, (json.dumps(value, indent=2, allow_nan=False) + "\n").encode())


def read_json(path):
    return json.loads(H["read_owned"](path))


def make_record(root, epoch, name):
    trace_id = uuid.uuid4().hex
    span_id = uuid.uuid4().hex[:16]
    app = "c024_" + trace_id
    header = ("SELECT pg_backend_pid(), "
              "to_hex(trunc(extract(epoch FROM backend_start))::bigint)||'.'||to_hex(pid) "
              "FROM pg_stat_activity WHERE pid=pg_backend_pid();")
    start = datetime.now(timezone.utc)
    tick = time.monotonic()
    pid = session = state = returncode = None
    outcome = "client_timeout"
    timeout_confirmed = False
    try:
        result = invoke(root, epoch, "lab_app", [header] + OPERATIONS[name], app, True)
        returncode = result.returncode
        lines = result.stdout.splitlines()
        if len(lines) >= 2 and lines[0] == "1":
            match = re.fullmatch(r"([1-9][0-9]*)\|([0-9a-f]+\.[0-9a-f]+)", lines[1])
            if match and int(match[2].split(".")[1], 16) == int(match[1]):
                pid, session = int(match[1]), match[2]
        error = re.search(r"(?m)^(?:ERROR|FATAL|PANIC):\s+([0-9A-Z]{5}):", result.stderr)
        if error:
            state = error[1]
        timeout_confirmed = (name == "timeout" and pid is not None and returncode == 1
                             and state == "57014" and bool(re.search(
                                 r"(?m)^ERROR:\s+57014: canceling statement due to statement timeout$",
                                 result.stderr)))
        outcome = "success" if returncode == 0 and pid is not None and not result.stderr.strip() else "error"
        if returncode == 0 and outcome != "success":
            raise ValueError("Successful client exit without valid session identity")
    except subprocess.TimeoutExpired:
        # psql was killed by the client deadline; server outcome is not proved.
        pass
    end = datetime.now(timezone.utc)
    return dict(source_id=SOURCE, trace_id=trace_id, span_id=span_id, operation=name,
                application_name=app, database="ops_lab", pid=pid, session_id=session,
                postmaster_start_epoch=epoch, start=start.isoformat(), end=end.isoformat(),
                duration_ms=round((time.monotonic() - tick) * 1000, 3),
                outcome=outcome, state_code=state, client_exit_code=returncode,
                statement_timeout_confirmed=timeout_confirmed)


def run(root, action):
    H["guard"](root)
    H["check_client"](root)
    epoch = H["admin_start"](root)
    evidence = root / "c024-evidence"
    if action == "baseline":
        snap = snapshot(root, epoch)
        check_policy(snap, BASELINE, None)
        evidence.mkdir(mode=0o700)  # No reuse of a previous run.
        write_json(evidence / "baseline.json", dict(epoch=epoch, snapshot=snap))
        print("Private baseline recorded.")
        return
    H["owned"](evidence, directory=True, mode=0o700)
    baseline = read_json(evidence / "baseline.json")
    check_policy(baseline["snapshot"], BASELINE, None)
    if epoch == baseline["epoch"]:
        raise ValueError("Expected a new authenticated primary epoch")
    if action == "run":
        snap = snapshot(root, epoch)
        check_policy(snap, POLICY, LOG)
        H["owned"](root / "primary" / "c024-logs", directory=True, mode=0o700)
        H["owned"](root / "primary" / LOG, mode=0o600)
        write_json(evidence / "temporary.json", dict(epoch=epoch, snapshot=snap))
        # Reserve the output before dispatch, so a rerun cannot append or replace it.
        H["private_write"](evidence / "workload-attempted", b"one bounded workload\n")
        records = []
        for name in OPERATIONS:
            check_policy(snapshot(root, epoch), POLICY, LOG)
            records.append(make_record(root, epoch, name))
        H["private_write"](evidence / "traces.jsonl",
                           "".join(json.dumps(r, allow_nan=False) + "\n" for r in records).encode())
        print("Three educational client records captured; inspect outcomes after restoration.")
    elif action == "collect":
        restored = snapshot(root, epoch)
        check_policy(restored, BASELINE, None)
        if restored != baseline["snapshot"]:
            raise ValueError("Logging settings or setting sources differ from baseline")
        temporary = read_json(evidence / "temporary.json")
        if epoch == temporary["epoch"]:
            raise ValueError("Temporary primary epoch has not changed")
        check_policy(temporary["snapshot"], POLICY, LOG)
        directory = root / "primary" / "c024-logs"
        H["owned"](directory, directory=True, mode=0o700)
        if {p.name for p in directory.iterdir()} - {"c024.json", "c024.log"}:
            raise ValueError("Unexpected collector files; preserve sources and investigate")
        raw = H["read_owned"](root / "primary" / LOG, limit=MAX_RAW)
        if not raw or not raw.endswith(b"\n"):
            raise ValueError("Empty or partial collector file")
        H["private_write"](evidence / "raw.jsonl", raw)
        write_json(evidence / "restored.json", dict(epoch=epoch, snapshot=restored))
        print("Private raw evidence copied after verified normal restart.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=("baseline", "run", "collect"))
    args = parser.parse_args()
    os.umask(0o077)
    try:
        run(Path(os.environ.get("PG_LAB_ROOT", "")), args.action)
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired):
        parser.exit(2, "Lab action refused/failed; preserve evidence and inspect guarded Chapter 004 status.\n")


if __name__ == "__main__":
    main()
