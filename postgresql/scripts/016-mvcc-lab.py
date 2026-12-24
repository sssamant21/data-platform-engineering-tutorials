#!/usr/bin/env python3
"""Guarded PG18 MVCC multi-session lab; only the tagged fixture may be changed."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys

H = runpy.run_path(str(Path(__file__).with_name("012-hba-lab.py")))
HERE = Path(__file__).resolve().parent
LABELS = {"reader": "lab_app", "writer": "lab_app", "observe": "lab_observer",
          "conflict": "lab_app", "provision": "lab_admin", "vacuum": "lab_admin",
          "cleanup": "lab_admin"}


def read_state(evidence, start):
    H["owned"](evidence, directory=True, mode=0o700)
    state = json.loads(H["read_owned"](evidence / "run.json"))
    if (not isinstance(state, dict) or state.get("start") != start
            or not isinstance(state.get("token"), str)
            or not re.fullmatch(r"c016-[0-9a-f]{24}", state["token"])):
        raise ValueError("Run marker is invalid or primary restarted; inspect before recovery")
    if not os.path.lexists(evidence / "provisioned"):
        raise ValueError("Provisioning was not confirmed; inspect the incomplete run")
    if H["read_owned"](evidence / "provisioned") != (state["token"] + "\n").encode():
        raise ValueError("Provisioned marker does not match this run")
    if os.path.lexists(evidence / "cleaned"):
        raise ValueError("Experiment already cleaned; keep evidence and use a fresh lab")
    return state["token"]


def fixture_predicate(token):
    if not re.fullmatch(r"c016-[0-9a-f]{24}", token):
        raise ValueError("Invalid fixture token")
    return (f"EXISTS (SELECT 1 FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid "
            f"WHERE n.nspname='c016_mvcc' AND c.relname='probe' AND c.relkind='r' "
            f"AND pg_get_userbyid(n.nspowner)='lab_admin' AND pg_get_userbyid(c.relowner)='lab_admin' "
            f"AND obj_description(n.oid,'pg_namespace')='{token}' "
            f"AND obj_description(c.oid,'pg_class')='{token}')")


def session_args(root, start, action, token):
    login = LABELS[action]
    p = H["predicate"](root, login, start=start)
    p += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
    if action != "provision":
        p += " AND " + fixture_predicate(token)
    if action == "provision":
        p += " AND NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='c016_mvcc')"
    if action == "conflict":
        p += (" AND (SELECT count(*) FROM pg_stat_activity WHERE datname=current_database() "
              + f"AND application_name='{token}-writer' AND usename='lab_app' "
              + "AND state='idle in transaction' AND backend_xid IS NOT NULL)=1")
    # Abort before later -f or -c arguments; all run in the same connection.
    gate = "SELECT 1 / CASE WHEN " + p + " THEN 1 ELSE 0 END AS verified_lab;"
    args = H["args_for"](root, login)
    args.remove("-qAt")  # readable tables for learner; psql still stops on error
    args += ["-v", f"lab_token={token}", "-c", gate]
    env = H["env_for"](root / "credentials.pgpass")
    suffix = {"observe": "observer"}.get(action, action)
    env["PGAPPNAME"] = token + "-" + suffix
    env["PGOPTIONS"] += " -c idle_in_transaction_session_timeout=10min"
    if action in ("reader", "observe"):
        env["PGOPTIONS"] += " -c default_transaction_read_only=on"
    return args, env


def conflict_result(proc):
    # Exact classified psql script error; arbitrary errors are not acceptance.
    errors = [line for line in proc.stderr.splitlines() if "ERROR:" in line]
    return (proc.returncode == 3 and len(errors) == 1
            and re.search(r"ERROR:\s+55P03:\s+canceling statement due to lock timeout\s*$",
                          errors[0]) is not None
            and re.search(r'(?m)^CONTEXT:\s+while (?:updating|locking) tuple \([0-9]+,[0-9]+\) in relation "probe"\s*$',
                          proc.stderr) is not None)


def run_conflict(args, env):
    # Even if there is no conflict, the probe cannot commit a change.
    # SET value=value still obtains a row lock and may create an aborted version.
    sql = "BEGIN;\nUPDATE c016_mvcc.probe SET value=value WHERE id=1;\nROLLBACK;\n"
    proc = subprocess.run(args + ["-f", "-"], input=sql, env=env, capture_output=True,
                          text=True, timeout=15)
    if not conflict_result(proc):
        raise ValueError("Expected row-lock timeout 55P03 not established; probe never commits")
    print("Observed SQLSTATE 55P03: fixture tuple-lock timeout; no probe commit.")


def cleanup_sql(token):
    marked = fixture_predicate(token)
    return ("BEGIN;\n"
            "SET LOCAL lock_timeout='1s';\n"
            "SET LOCAL statement_timeout='5s';\n"
            "LOCK TABLE c016_mvcc.probe IN ACCESS EXCLUSIVE MODE;\n"
            "SELECT 1 / CASE WHEN " + marked
            + " AND NOT EXISTS (SELECT 1 FROM pg_stat_activity "
            + "WHERE datname=current_database() AND pid<>pg_backend_pid() "
            + f"AND application_name IN ('{token}-reader','{token}-writer','{token}-observer','{token}-conflict')) "
            + "THEN 1 ELSE 0 END AS fixture_and_sessions_verified;\n"
            "DROP TABLE c016_mvcc.probe;\nDROP SCHEMA c016_mvcc;\nCOMMIT;\n"
            "SELECT 1 / CASE WHEN NOT EXISTS (SELECT 1 FROM pg_namespace "
            "WHERE nspname='c016_mvcc') THEN 1 ELSE 0 END AS fixture_removed;\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=list(LABELS))
    action = parser.parse_args().action
    try:
        root = Path(os.environ.get("PG_LAB_ROOT", ""))
        hba, _ = H["guard"](root)
        if H["current_state"](H["read_owned"](hba)) != "original":
            raise ValueError("Restore original Chapter 004 HBA before the MVCC exercise")
        H["check_client"](root)
        start = H["admin_start"](root)
        evidence = root / "evidence-016"
        if action == "provision":
            evidence.mkdir(mode=0o700)
            token = "c016-" + secrets.token_hex(12)
            H["private_write"](evidence / "run.json",
                               json.dumps({"start": start, "token": token}).encode())
        else:
            token = read_state(evidence, start)
        args, env = session_args(root, start, action, token)
        if action in ("reader", "writer"):
            if not sys.stdin.isatty():
                raise ValueError("Start reader/writer in separate interactive terminals")
            # psql reads commands from the terminal until \q, EOF or first error.
            return subprocess.run(args + ["-f", "-"], env=env).returncode
        if action == "conflict":
            run_conflict(args, env)
            H["private_write"](evidence / "conflict-55P03.txt",
                               b"Observed exact 55P03 lock timeout; probe cannot commit.\n")
            return 0
        if action == "provision":
            proc = subprocess.run(args + ["-f", str(HERE / "016-provision-mvcc-lab.sql")],
                                  env=env, timeout=30)
        elif action == "observe":
            proc = subprocess.run(args + ["-f", str(HERE / "016-mvcc-inspection.sql")],
                                  env=env, timeout=30)
        elif action == "vacuum":
            # Separate -c dispatch: VACUUM is outside an explicit transaction.
            proc = subprocess.run(args + ["-c", "VACUUM (VERBOSE, ANALYZE) c016_mvcc.probe;"],
                                  env=env, timeout=15)
        else:
            proc = subprocess.run(args + ["-f", "-"], env=env, input=cleanup_sql(token),
                                  text=True, timeout=20)
        if proc.returncode:
            raise ValueError(f"Guarded {action} did not complete; inspect before retry")
        if action == "provision":
            H["private_write"](evidence / "provisioned", (token+"\n").encode())
        elif action == "cleanup":
            H["private_write"](evidence / "cleaned", (token+"\n").encode())
        return 0
    except (OSError, ValueError, KeyError, TypeError, subprocess.TimeoutExpired) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
