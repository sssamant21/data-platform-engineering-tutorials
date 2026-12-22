#!/usr/bin/env python3
"""Chapter 022 guarded disposable database, capture, reset and cleanup."""
import argparse
from decimal import Decimal
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
D = runpy.run_path(str(HERE / "022-statistics-window-delta.py"))
NAME = "c022_stats"
TOKEN = re.compile(r"c022-[0-9a-f]{24}\Z")
SAMPLE = re.compile(r"[A-Za-z0-9_-]+\.json\Z")


def database_predicate(run):
    token, oid = run["token"], run["oid"]
    if not isinstance(token, str) or not TOKEN.fullmatch(token):
        raise ValueError("invalid database run token")
    D["integer"](oid, "database OID", 1, 2**32-1)
    return ("EXISTS (SELECT 1 FROM pg_database d WHERE d.datname='c022_stats' "
            f"AND d.oid={oid}::oid AND pg_get_userbyid(d.datdba)='lab_admin' "
            f"AND shobj_description(d.oid,'pg_database')='{token}' "
            "AND d.datallowconn AND NOT d.datistemplate)")


def fixture_predicate(run):
    token = run["token"]
    if not TOKEN.fullmatch(token):
        raise ValueError("invalid fixture token")
    return ("EXISTS (SELECT 1 FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid "
            "WHERE n.nspname='c022_metrics' AND c.relname='probe' AND c.relkind='r' "
            "AND pg_get_userbyid(n.nspowner)='lab_admin' AND pg_get_userbyid(c.relowner)='lab_admin' "
            f"AND obj_description(n.oid,'pg_namespace')='{token}' "
            f"AND obj_description(c.oid,'pg_class')='{token}')")


def no_sessions(run, exclude_self=False):
    D["integer"](run["oid"], "database OID", 1, 2**32-1)
    return (f"NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datid={run['oid']}::oid"
            + (" AND pid<>pg_backend_pid()" if exclude_self else "") + ")")


def session(root, start, run, role, purpose, db=NAME, extra="TRUE", require_fixture=True):
    if db not in ("ops_lab", NAME) or role not in ("lab_admin", "lab_app", "lab_observer"):
        raise ValueError("unsupported lab target")
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?", start):
        raise ValueError("invalid primary epoch")
    if not isinstance(run.get("token"), str) or not TOKEN.fullmatch(run["token"]):
        raise ValueError("invalid run token")
    pred = H["predicate"](root, role, start=start).replace("current_database()='ops_lab'",
                                                            f"current_database()='{db}'", 1)
    pred += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
    pred += " AND current_setting('track_counts')='on'"
    if purpose == "create":
        pred += " AND NOT EXISTS (SELECT 1 FROM pg_database WHERE datname='c022_stats')"
    else:
        pred += " AND " + database_predicate(run)
        if db == NAME and require_fixture:
            pred += " AND " + fixture_predicate(run)
    pred += " AND (" + extra + ")"
    gate = "SELECT 1 / CASE WHEN " + pred + " THEN 1 ELSE 0 END AS verified_lab;"
    args = H["args_for"](root, role)
    args[args.index("-d") + 1] = db
    args += ["-v", "ON_ERROR_ROLLBACK=off", "-v", "AUTOCOMMIT=on", "-c", gate]
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = f"{run['token']}-{purpose}"
    env["PGOPTIONS"] += " -c timezone=UTC"
    if purpose in ("capture", "observer", "inspect"):
        env["PGOPTIONS"] += " -c default_transaction_read_only=on"
    if purpose == "observer":
        env["PGOPTIONS"] += (" -c transaction_timeout=120s -c idle_in_transaction_session_timeout=120s"
                             " -c idle_session_timeout=0")
    elif purpose in ("workload", "xact"):
        env["PGOPTIONS"] += " -c transaction_timeout=15s -c idle_in_transaction_session_timeout=15s"
    return args, env


def run_commands(root, start, run, role, purpose, commands, db=NAME,
                 extra="TRUE", require_fixture=True, timeout=30, script=None):
    args, env = session(root, start, run, role, purpose, db, extra, require_fixture)
    for sql in commands:
        args += ["-c", sql]
    if script is not None:
        args += ["-v", f"source_id={run['token']}", "-f", str(script)]
    proc = subprocess.run(args, env=env, capture_output=True, text=True, timeout=timeout)
    lines = [line.strip() for line in proc.stdout.splitlines() if line.strip()]
    if proc.returncode or proc.stderr.strip() or lines[:1] != ["1"]:
        raise ValueError(f"guarded {purpose} incomplete; inspect locally, do not retry blindly")
    return lines[1:]


def provision(root, start, directory):
    directory.mkdir(mode=0o700)
    token = "c022-" + secrets.token_hex(12)
    run = {"token": token, "start": start}
    H["private_write"](directory / "run.json", json.dumps(run).encode())
    # CREATE DATABASE is a standalone command; never force-drop an existing name.
    # An interrupted create leaves an incomplete receipt, requiring investigation.
    lines = run_commands(root, start, run, "lab_admin", "create", [
        "CREATE DATABASE c022_stats OWNER lab_admin TEMPLATE template0;",
        f"COMMENT ON DATABASE c022_stats IS '{token}';",
        "REVOKE CONNECT ON DATABASE c022_stats FROM PUBLIC;",
        "GRANT CONNECT ON DATABASE c022_stats TO lab_app,lab_observer;",
        "SELECT oid::bigint FROM pg_database WHERE datname='c022_stats' "
        "AND pg_get_userbyid(datdba)='lab_admin' "
        f"AND shobj_description(oid,'pg_database')='{token}';"
    ], db="ops_lab", require_fixture=False, timeout=45)
    if len(lines) != 1 or not re.fullmatch(r"[0-9]+", lines[0]):
        raise ValueError("database OID receipt missing")
    run["oid"] = int(lines[0])
    database_predicate(run)
    sql = ("BEGIN; CREATE SCHEMA c022_metrics AUTHORIZATION lab_admin; "
           "CREATE TABLE c022_metrics.probe(id integer PRIMARY KEY,value integer NOT NULL); "
           f"COMMENT ON SCHEMA c022_metrics IS '{token}'; "
           f"COMMENT ON TABLE c022_metrics.probe IS '{token}'; "
           "INSERT INTO c022_metrics.probe SELECT i,0 FROM generate_series(1,100) AS g(i); "
           "GRANT USAGE ON SCHEMA c022_metrics TO lab_app,lab_observer; "
           "GRANT SELECT,UPDATE ON c022_metrics.probe TO lab_app; "
           "GRANT SELECT ON c022_metrics.probe TO lab_observer; COMMIT;")
    run_commands(root, start, run, "lab_admin", "provision", [
        sql, "ANALYZE c022_metrics.probe;"
    ], require_fixture=False)
    H["private_write"](directory / "provisioned.json", json.dumps(run, indent=2).encode())
    print(f"Isolated tagged database {NAME}, OID {run['oid']}; evidence: {directory}")


def read_run(directory, start):
    H["owned"](directory, directory=True, mode=0o700)
    run = json.loads(H["read_owned"](directory / "provisioned.json"))
    origin = json.loads(H["read_owned"](directory / "run.json"))
    if (not isinstance(run, dict) or set(run) != {"token", "start", "oid"}
            or origin != {"token": run["token"], "start": run["start"]} or run["start"] != start):
        raise ValueError("invalid receipt or restarted primary")
    database_predicate(run)
    if os.path.lexists(directory / "cleaned"):
        raise ValueError("database already cleaned")
    return run


def sample_name(name):
    if not isinstance(name, str) or not SAMPLE.fullmatch(name) or name in ("run.json", "provisioned.json"):
        raise ValueError("sample requires a simple new .json basename")
    return name


def verify_sample(sample, run):
    D["validate"](sample)
    if (sample["source_id"] != run["token"] or sample["database_name"] != NAME
            or sample["database_oid"] != run["oid"] or sample["server_addr"] != "127.0.0.1"
            or sample["server_port"] != 55432 or sample["in_recovery"]
            or D["seconds_between"]("1970-01-01T00:00:00Z", sample["postmaster_start"]) != Decimal(run["start"])):
        raise ValueError("sample does not match guarded database/primary receipt")


def capture(root, start, run, directory, name):
    path = directory / sample_name(name)
    if os.path.lexists(path):
        raise ValueError("sample already exists; use a new basename")
    rows = run_commands(root, start, run, "lab_observer", "capture", [],
                        script=HERE / "022-database-statistics-snapshot.sql")
    if len(rows) != 1:
        raise ValueError("expected exactly one JSON sample")
    sample = D["parse_sample"](rows[0])
    verify_sample(sample, run)
    H["private_write"](path, (rows[0] + "\n").encode())
    print(path)


def workload(root, start, run):
    rows = run_commands(root, start, run, "lab_app", "workload", [
        "BEGIN;", "WITH u AS (UPDATE c022_metrics.probe SET value=value+1 RETURNING 1) SELECT count(*) FROM u;",
        "COMMIT;"
    ])
    if rows != ["100"]:
        raise ValueError("expected 100 committed fixture updates")
    print("Committed 100 fixture updates; observe publication separately.")


def xact(root, start, run):
    rows = run_commands(root, start, run, "lab_app", "xact", [
        "BEGIN;", "WITH u AS (UPDATE c022_metrics.probe SET value=value+1 WHERE id<=5 RETURNING 1) SELECT count(*) FROM u;",
        "SELECT n_tup_upd FROM pg_stat_xact_user_tables WHERE schemaname='c022_metrics' AND relname='probe';",
        "ROLLBACK;"
    ])
    if rows != ["5", "5"]:
        raise ValueError("expected five updates and five transaction-local updates")
    print("Observed five own updates before rollback; committed values unchanged.")


def inspect(root, start, run):
    rows = run_commands(root, start, run, "lab_admin", "inspect", [
        "SELECT pid,backend_start,application_name,state FROM pg_stat_activity "
        f"WHERE datid={run['oid']}::oid AND pid<>pg_backend_pid() ORDER BY pid;"
    ], db="ops_lab", require_fixture=False)
    print("pid|backend_start|application_name|state")
    for row in rows:
        print(row)
    print("Target sessions:", len(rows))


def fixture_values(root, start, run):
    rows = run_commands(root, start, run, "lab_observer", "inspect", [
        "SELECT count(*),sum(value),min(value),max(value) FROM c022_metrics.probe;"
    ], extra=no_sessions(run, exclude_self=True))
    print("count|sum|min|max")
    for row in rows:
        print(row)


def reset(root, start, run, directory, before):
    sample = D["parse_sample"](H["read_owned"](directory / sample_name(before)).decode("utf-8"))
    verify_sample(sample, run)
    marker = ("NULL::timestamptz" if sample["stats_reset"] is None else
              "'" + D["timestamp"](sample["stats_reset"]).isoformat() + "'::timestamptz")
    snapshot = "'" + D["timestamp"](sample["snapshot_at"]).isoformat() + "'::timestamptz"
    # Consume before any reset dispatch. No retry after uncertain outcome.
    H["private_write"](directory / "reset-attempted", (before + "\n").encode())
    extra = no_sessions(run, exclude_self=True)
    sql = ("SELECT pg_stat_reset(), 'reset-issued' FROM pg_stat_database "
           f"WHERE datid={run['oid']}::oid AND datname=current_database() "
           "AND current_database()='c022_stats' AND NOT pg_is_in_recovery() "
           f"AND stats_reset IS NOT DISTINCT FROM {marker} "
           f"AND clock_timestamp() BETWEEN {snapshot} AND {snapshot}+interval '300 seconds' "
           "AND " + database_predicate(run) + " AND " + fixture_predicate(run) + " AND " + extra)
    rows = run_commands(root, start, run, "lab_admin", "reset", [sql], extra=extra)
    if rows != ["|reset-issued"]:
        raise ValueError("reset marker, sample age or target state changed; reset not established")
    H["private_write"](directory / "reset-acknowledged", (before + "\n").encode())
    # The sole user fixture is analyzed; production guidance is database-wide ANALYZE.
    run_commands(root, start, run, "lab_admin", "analyze", ["ANALYZE c022_metrics.probe;"])
    print("Reset acknowledged in isolated database; capture post-reset marker, do not replay.")


def cleanup(root, start, run, directory):
    # DROP DATABASE must execute from another database, outside a transaction.
    # No FORCE; a concurrent connection causes refusal. Only a trusted exclusive
    # lab operator may perform database DDL (no concurrent rename/drop/recreate).
    rows = run_commands(root, start, run, "lab_admin", "cleanup", [
        "DROP DATABASE c022_stats;",
        "SELECT NOT EXISTS (SELECT 1 FROM pg_database "
        f"WHERE datname='c022_stats' OR oid={run['oid']}::oid);"
    ], db="ops_lab", extra=no_sessions(run), require_fixture=False, timeout=45)
    if rows != ["t"]:
        raise ValueError("database removal not established")
    H["private_write"](directory / "cleaned", (run["token"] + "\n").encode())
    print("Exact isolated database removed; private evidence retained.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["provision", "capture", "observer", "workload",
                                            "xact", "inspect", "values", "reset", "cleanup"])
    parser.add_argument("name", nargs="?")
    parser.add_argument("--confirm", choices=["yes"])
    ns = parser.parse_args()
    try:
        if ns.command in ("capture", "reset"):
            sample_name(ns.name)
        elif ns.name is not None:
            raise ValueError("unexpected sample name")
        if (ns.command in ("reset", "cleanup")) != (ns.confirm == "yes"):
            raise ValueError("reset and cleanup require --confirm yes; other commands do not")
        root = Path(os.environ.get("PG_LAB_ROOT", ""))
        hba, _ = H["guard"](root)
        if H["current_state"](H["read_owned"](hba)) != "original":
            raise ValueError("restore original Chapter 004 HBA")
        H["check_client"](root)
        start = H["admin_start"](root)
        directory = root / "c022-evidence"
        if ns.command == "provision":
            provision(root, start, directory)
            return 0
        run = read_run(directory, start)
        if ns.command == "observer":
            if not sys.stdin.isatty():
                raise ValueError("open observer in a separate interactive terminal")
            args, env = session(root, start, run, "lab_observer", "observer")
            args.remove("-qAt")
            return subprocess.run(args + ["-f", "-"], env=env).returncode
        if ns.command == "capture":
            capture(root, start, run, directory, ns.name)
        elif ns.command == "workload":
            workload(root, start, run)
        elif ns.command == "xact":
            xact(root, start, run)
        elif ns.command == "inspect":
            inspect(root, start, run)
        elif ns.command == "values":
            fixture_values(root, start, run)
        elif ns.command == "reset":
            reset(root, start, run, directory, ns.name)
        else:
            cleanup(root, start, run, directory)
        return 0
    except (OSError, ValueError, TypeError, KeyError, OverflowError, RecursionError, subprocess.TimeoutExpired) as exc:
        print(f"REFUSED/INCOMPLETE: {exc}; inspect fresh evidence", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
