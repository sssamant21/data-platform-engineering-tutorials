#!/usr/bin/env python3
"""Guarded, bounded Chapter 021 synthetic SLI lab; not a production health check."""
import argparse
import csv
from decimal import DecimalException
from datetime import datetime, timezone
import hashlib
import io
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import time
import uuid

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
E = runpy.run_path(str(HERE / "021-slo-evaluate.py"))
FIELDS = E["FIELDS"]
TOKEN = re.compile(r"c021-[0-9a-f]{24}\Z")
BASENAME = re.compile(r"[A-Za-z0-9_-]+\.csv\Z")
LOCK_REASON = re.compile(r"(?m)^ERROR:\s+55P03:\s+canceling statement due to lock timeout\s*$")


def fixture(token):
    if not TOKEN.fullmatch(token):
        raise ValueError("invalid fixture token")
    return ("EXISTS (SELECT 1 FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid "
            "WHERE n.nspname='c021_slo' AND c.relname='probe' AND c.relkind='r' "
            "AND pg_get_userbyid(n.nspowner)='lab_admin' AND pg_get_userbyid(c.relowner)='lab_admin' "
            f"AND obj_description(n.oid,'pg_namespace')='{token}' "
            f"AND obj_description(c.oid,'pg_class')='{token}')")


def tagged(token):
    if not TOKEN.fullmatch(token):
        raise ValueError("invalid fixture token")
    return f"left(application_name,{len(token)+1})='{token}-'"


def no_actors(token):
    return ("NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
            f"AND {tagged(token)} AND pid<>pg_backend_pid())")


def holder_predicate(token, expected):
    # Other same-role sessions' activity is visible to lab_app. A granted
    # fixture relation lock and idle transaction are necessary, not row-level proof.
    base = ("SELECT 1 FROM pg_stat_activity a WHERE a.datname=current_database() "
            "AND a.usename='lab_app' AND a.backend_type='client backend' "
            f"AND a.application_name='{token}-holder' AND a.pid<>pg_backend_pid()")
    if expected == "success":
        return "NOT EXISTS (" + base + ")"
    return ("(SELECT count(*) FROM (" + base + ") AS holders)=1 AND EXISTS (" + base
            + " AND a.state='idle in transaction' AND a.xact_start IS NOT NULL "
            "AND EXISTS (SELECT 1 FROM pg_locks l WHERE l.pid=a.pid AND l.granted "
            "AND l.locktype='relation' AND l.mode='RowExclusiveLock' "
            "AND l.database=(SELECT oid FROM pg_database WHERE datname=current_database()) "
            "AND l.relation=to_regclass('c021_slo.probe')))")


def session(root, start, token, role, purpose, extra="TRUE"):
    pred = H["predicate"](root, role, start=start)
    pred += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
    pred += " AND " + ("NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='c021_slo')"
                       if purpose == "provision" else fixture(token))
    pred += " AND (" + extra + ")"
    gate = "SELECT 1 / CASE WHEN " + pred + " THEN 1 ELSE 0 END AS verified_lab;"
    args = H["args_for"](root, role) + ["-v", "ON_ERROR_ROLLBACK=off", "-v", "AUTOCOMMIT=on", "-c", gate]
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = f"{token}-{purpose}"
    if purpose == "probe":
        env["PGOPTIONS"] = ("-c search_path=pg_catalog -c statement_timeout=1s -c lock_timeout=500ms "
                            "-c transaction_timeout=2s -c idle_in_transaction_session_timeout=2s "
                            "-c idle_session_timeout=0 -c timezone=UTC")
    elif purpose == "holder":
        env["PGOPTIONS"] = ("-c search_path=pg_catalog -c statement_timeout=30s -c lock_timeout=2s "
                            "-c transaction_timeout=120s -c idle_in_transaction_session_timeout=120s "
                            "-c idle_session_timeout=0 -c timezone=UTC")
    elif purpose == "inspect":
        env["PGOPTIONS"] += " -c default_transaction_read_only=on"
    return args, env


def rows_of(proc):
    return [line.strip() for line in proc.stdout.splitlines() if line.strip()]


def admin_commands(root, start, token, purpose, commands, extra="TRUE"):
    args, env = session(root, start, token, "lab_admin", purpose, extra)
    for sql in commands:
        args += ["-c", sql]
    proc = subprocess.run(args, env=env, capture_output=True, text=True, timeout=20)
    if proc.returncode or proc.stderr.strip() or rows_of(proc)[:1] != ["1"]:
        raise ValueError(f"guarded {purpose} failed; inspect the disposable lab")
    return rows_of(proc)[1:]


def provision(root, start, evidence):
    evidence.mkdir(mode=0o700)
    token = "c021-" + secrets.token_hex(12)
    H["private_write"](evidence / "run.json", json.dumps({"token": token, "start": start}).encode())
    sql = ("BEGIN; SET LOCAL lock_timeout='1s'; SET LOCAL statement_timeout='5s'; "
           "CREATE SCHEMA c021_slo AUTHORIZATION lab_admin; "
           "CREATE TABLE c021_slo.probe(id integer PRIMARY KEY,value integer NOT NULL); "
           f"COMMENT ON SCHEMA c021_slo IS '{token}'; COMMENT ON TABLE c021_slo.probe IS '{token}'; "
           "INSERT INTO c021_slo.probe VALUES(1,100); "
           "GRANT USAGE ON SCHEMA c021_slo TO lab_app; "
           "GRANT SELECT,UPDATE ON c021_slo.probe TO lab_app; COMMIT;")
    admin_commands(root, start, token, "provision", [sql])
    H["private_write"](evidence / "provisioned", (token + "\n").encode())
    print("Tagged fixture provisioned; private evidence directory:", evidence)


def read_run(evidence, start):
    H["owned"](evidence, directory=True, mode=0o700)
    record = json.loads(H["read_owned"](evidence / "run.json"))
    if (not isinstance(record, dict) or record.get("start") != start
            or not isinstance(record.get("token"), str) or not TOKEN.fullmatch(record["token"])):
        raise ValueError("invalid run marker or restarted primary")
    token = record["token"]
    if H["read_owned"](evidence / "provisioned") != (token + "\n").encode():
        raise ValueError("provisioning not confirmed")
    if os.path.lexists(evidence / "cleaned"):
        raise ValueError("lab already cleaned")
    return token


def one_sample(root, start, token, mode, expected):
    args, env = session(root, start, token, "lab_app", "probe", holder_predicate(token, expected))
    args += ["-c", "BEGIN;"]
    if mode == "slow":
        args += ["-c", "SELECT pg_sleep(0.4);"]
    args += ["-c", "SELECT value FROM c021_slo.probe WHERE id=1 FOR UPDATE;", "-c", "ROLLBACK;"]
    before = time.monotonic_ns()
    proc = subprocess.run(args, env=env, capture_output=True, text=True, timeout=8)
    elapsed_ns = time.monotonic_ns() - before
    finished = datetime.now(timezone.utc).isoformat()
    lines = rows_of(proc)
    if proc.returncode == 0 and not proc.stderr.strip() and lines == ["1", "100"]:
        outcome = "success"
    # psql -c SQL errors use EXIT_FAILURE (1); -f script errors use EXIT_USER (3).
    elif (proc.returncode == 1 and lines == ["1"] and LOCK_REASON.search(proc.stderr)
          and len(re.findall(r"(?m)^ERROR:", proc.stderr)) == 1):
        outcome = "lock-timeout"
    else:
        raise ValueError("guard or unexpected probe outcome; no complete batch recorded")
    if outcome != expected:
        raise ValueError(f"phase expected {expected}, observed {outcome}; rebuild the phase")
    duration = f"{elapsed_ns // 1_000_000}.{elapsed_ns % 1_000_000:06d}"
    return [str(uuid.uuid4()), finished, 1, int(outcome == "success"), duration]


def validate_name(name):
    if not name or not BASENAME.fullmatch(name):
        raise ValueError("output/input must be a simple .csv basename")
    return name


def receipt_path(evidence, name):
    return evidence / (validate_name(name) + ".receipt.json")


def absent_output(evidence, name):
    validate_name(name)
    if any(os.path.lexists(p) for p in (evidence / name, receipt_path(evidence, name))):
        raise ValueError("output or receipt already exists; use a new name")


def encode_rows(rows):
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(FIELDS)
    writer.writerows(rows)
    return out.getvalue().encode("utf-8")


def save_batch(evidence, name, token, start, rows, phase):
    absent_output(evidence, name)
    data = encode_rows(rows)
    receipt = dict(token=token, primary_start=start, phase=phase, count=len(rows),
                   sha256=hashlib.sha256(data).hexdigest())
    # Both files must exist and match for subsequent combination. A crash between
    # writes leaves incomplete evidence, never a silently accepted complete batch.
    H["private_write"](evidence / name, data)
    H["private_write"](receipt_path(evidence, name), json.dumps(receipt, indent=2).encode())
    print(evidence / name)
    print(f"Complete synthetic batch: {len(rows)} events; production coverage not inferred.")


def sample(root, start, token, evidence, name, mode, expected, count):
    absent_output(evidence, name)
    rows = [one_sample(root, start, token, mode, expected) for _ in range(count)]
    save_batch(evidence, name, token, start, rows, {"mode": mode, "expected": expected})


def load_batch(evidence, name, token, start):
    validate_name(name)
    data = H["read_owned"](evidence / name)
    receipt = json.loads(H["read_owned"](receipt_path(evidence, name)))
    if (not isinstance(receipt, dict) or receipt.get("token") != token
            or receipt.get("primary_start") != start or receipt.get("sha256") != hashlib.sha256(data).hexdigest()):
        raise ValueError("batch receipt does not match run and CSV")
    # Use the evaluator's timestamp and numeric rules on the exact receipt-verified bytes.
    rows = list(csv.reader(io.StringIO(data.decode("utf-8"), newline=""), strict=True))
    if (not rows or rows[0] != FIELDS or type(receipt.get("count")) is not int
            or not 1 <= receipt["count"] <= 20 or len(rows) - 1 != receipt["count"]):
        raise ValueError("batch header/count mismatch")
    for row in rows[1:]:
        if len(row) != len(FIELDS) or not row[0] or row[0] != row[0].strip() or row[2] != "1" or row[3] not in ("0", "1"):
            raise ValueError("invalid synthetic row")
        E["timestamp"](row[1])
        if E["number"](row[4]) < 0:
            raise ValueError("invalid synthetic duration")
    if not isinstance(receipt.get("phase"), dict) or receipt["phase"].get("expected") not in ("success", "lock-timeout"):
        raise ValueError("only original phase batches may be combined")
    if any(row[3] != ("1" if receipt["phase"]["expected"] == "success" else "0") for row in rows[1:]):
        raise ValueError("phase outcome mismatch")
    return rows[1:]


def combine(evidence, name, token, start, inputs):
    absent_output(evidence, name)
    rows, ids = [], set()
    for source in inputs:
        for row in load_batch(evidence, source, token, start):
            if row[0] in ids:
                raise ValueError("duplicate event ID across batches")
            ids.add(row[0])
            rows.append(row)
    save_batch(evidence, name, token, start, rows, {"combined": inputs})


def inspect(root, start, token):
    sql = ("SELECT pid,backend_start,application_name,state,xact_start,wait_event_type,wait_event "
           "FROM pg_stat_activity WHERE datname=current_database() "
           f"AND {tagged(token)} AND application_name<>'{token}-inspect' ORDER BY pid;")
    print("pid|backend_start|application_name|state|xact_start|wait_event_type|wait_event")
    for line in admin_commands(root, start, token, "inspect", [sql]):
        print(line)
    # Only inspect the value when no tagged session remains; an ordinary SELECT
    # is not evidence that no row locks exist.
    if H["admin_value"](root, "(" + fixture(token) + " AND " + no_actors(token) + ")", start) == "t":
        data = admin_commands(root, start, token, "inspect",
                              ["SELECT id,value FROM c021_slo.probe ORDER BY id;"], no_actors(token))
        print("Fixture rows (id|value):", data)


def cleanup(root, start, token, evidence):
    commands = ["BEGIN;", "SET LOCAL lock_timeout='1s';", "SET LOCAL statement_timeout='5s';",
                "LOCK TABLE c021_slo.probe IN ACCESS EXCLUSIVE MODE;",
                "SELECT 1 / CASE WHEN " + fixture(token) + " AND " + no_actors(token) + " THEN 1 ELSE 0 END;",
                "DROP TABLE c021_slo.probe;", "DROP SCHEMA c021_slo;", "COMMIT;",
                "SELECT to_regnamespace('c021_slo') IS NULL;"]
    rows = admin_commands(root, start, token, "cleanup", commands, no_actors(token))
    if rows != ["1", "t"]:
        raise ValueError("fixture removal not established")
    H["private_write"](evidence / "cleaned", (token + "\n").encode())
    print("Fixture removed; private evidence retained.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", nargs="?", default="sample",
                        choices=["provision", "sample", "holder", "inspect", "combine", "cleanup"])
    parser.add_argument("--output")
    parser.add_argument("--mode", choices=["fast", "slow"], default="fast")
    parser.add_argument("--expect", choices=["success", "lock-timeout"], default="success")
    parser.add_argument("--count", type=int, default=3)
    parser.add_argument("--inputs", nargs="+")
    ns = parser.parse_args()
    try:
        if ns.command in ("sample", "combine"):
            validate_name(ns.output)
        elif ns.output or ns.inputs:
            raise ValueError("unexpected output/input for this command")
        if ns.command == "sample" and (not 1 <= ns.count <= 20 or ns.inputs
                                       or (ns.mode == "slow" and ns.expect != "success")):
            raise ValueError("count must be 1..20; lock-timeout phase must use fast mode")
        if ns.command == "combine" and (not ns.inputs or len(ns.inputs) > 20
                                        or len(set(ns.inputs)) != len(ns.inputs)):
            raise ValueError("combine requires 1..20 distinct original phase files")
        root = Path(os.environ.get("PG_LAB_ROOT", ""))
        hba, _ = H["guard"](root)
        if H["current_state"](H["read_owned"](hba)) != "original":
            raise ValueError("restore original Chapter 004 HBA")
        H["check_client"](root)
        start = H["admin_start"](root)
        evidence = root / "c021-evidence"
        if ns.command == "provision":
            provision(root, start, evidence)
            return 0
        token = read_run(evidence, start)
        if ns.command == "sample":
            sample(root, start, token, evidence, ns.output, ns.mode, ns.expect, ns.count)
        elif ns.command == "combine":
            combine(evidence, ns.output, token, start, ns.inputs)
        elif ns.command == "holder":
            if not sys.stdin.isatty():
                raise ValueError("open holder in a separate interactive terminal")
            args, env = session(root, start, token, "lab_app", "holder", no_actors(token))
            args.remove("-qAt")
            return subprocess.run(args + ["-f", "-"], env=env).returncode
        elif ns.command == "inspect":
            inspect(root, start, token)
        else:
            cleanup(root, start, token, evidence)
        return 0
    except (OSError, ValueError, TypeError, KeyError, OverflowError, csv.Error, DecimalException, subprocess.TimeoutExpired) as exc:
        print(f"REFUSED/INCOMPLETE: {exc}; inspect fresh evidence", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
