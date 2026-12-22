#!/usr/bin/env python3
"""Guarded PostgreSQL 18 isolation lab, using the Chapter 004 primary only."""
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
LABELS = {"a": "lab_app", "b": "lab_app", "observe": "lab_observer",
          "provision": "lab_admin", "reset": "lab_admin", "cleanup": "lab_admin"}


def read_state(evidence, start):
    H["owned"](evidence, directory=True, mode=0o700)
    state = json.loads(H["read_owned"](evidence / "run.json"))
    if (not isinstance(state, dict) or state.get("start") != start
            or not isinstance(state.get("token"), str)
            or not re.fullmatch(r"c017-[0-9a-f]{24}", state["token"])):
        raise ValueError("Invalid run marker or restarted primary; inspect before recovery")
    if H["read_owned"](evidence / "provisioned") != (state["token"]+"\n").encode():
        raise ValueError("Provisioned marker mismatch")
    if os.path.lexists(evidence / "cleaned"):
        raise ValueError("Experiment already cleaned; retain evidence and use a new lab")
    return state["token"]


def fixture_predicate(token):
    if not re.fullmatch(r"c017-[0-9a-f]{24}", token):
        raise ValueError("Invalid run token")
    return (f"EXISTS (SELECT 1 FROM pg_namespace n WHERE n.nspname='c017_iso' "
            f"AND pg_get_userbyid(n.nspowner)='lab_admin' "
            f"AND obj_description(n.oid,'pg_namespace')='{token}' "
            f"AND (SELECT count(*) FROM pg_class c WHERE c.relnamespace=n.oid "
            f"AND c.relname IN ('counter','roster') AND c.relkind='r' "
            f"AND pg_get_userbyid(c.relowner)='lab_admin' "
            f"AND obj_description(c.oid,'pg_class')='{token}')=2)")


def session_args(root, start, action, token):
    login = LABELS[action]
    pred = H["predicate"](root, login, start=start)
    pred += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
    if action == "provision":
        pred += " AND NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='c017_iso')"
    else:
        pred += " AND " + fixture_predicate(token)
    gate = "SELECT 1 / CASE WHEN " + pred + " THEN 1 ELSE 0 END AS verified_lab;"
    args = H["args_for"](root, login)
    args.remove("-qAt")
    args += ["-v", "ON_ERROR_ROLLBACK=off", "-v", "AUTOCOMMIT=on",
             "-v", f"lab_token={token}", "-c", gate]
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = f"{token}-{action}"
    env["PGOPTIONS"] += " -c idle_in_transaction_session_timeout=10min"
    if action == "observe":
        env["PGOPTIONS"] += " -c default_transaction_read_only=on"
    return args, env


def cleanup_sql(token):
    # Keep all drops in one bounded transaction. Unknown tags or sessions fail
    # before DROP; no CASCADE, no termination, no global settings changes.
    return ("BEGIN;\nSET LOCAL lock_timeout='1s';\nSET LOCAL statement_timeout='5s';\n"
            "LOCK TABLE c017_iso.counter, c017_iso.roster IN ACCESS EXCLUSIVE MODE;\n"
            "SELECT 1 / CASE WHEN " + fixture_predicate(token)
            + " AND NOT EXISTS (SELECT 1 FROM pg_stat_activity "
            + "WHERE datname=current_database() AND pid<>pg_backend_pid() "
            + f"AND application_name IN ('{token}-a','{token}-b','{token}-observe')) "
            + "THEN 1 ELSE 0 END AS fixture_and_sessions_verified;\n"
            "DROP TABLE c017_iso.counter;\nDROP TABLE c017_iso.roster;\n"
            "DROP SCHEMA c017_iso;\nCOMMIT;\n"
            "SELECT 1 / CASE WHEN NOT EXISTS (SELECT 1 FROM pg_namespace "
            "WHERE nspname='c017_iso') THEN 1 ELSE 0 END AS fixture_removed;\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=list(LABELS))
    action = parser.parse_args().action
    try:
        root = Path(os.environ.get("PG_LAB_ROOT", ""))
        hba, _ = H["guard"](root)
        if H["current_state"](H["read_owned"](hba)) != "original":
            raise ValueError("Restore original Chapter 004 HBA first")
        H["check_client"](root)
        start = H["admin_start"](root)
        evidence = root / "evidence-017"
        if action == "provision":
            evidence.mkdir(mode=0o700)
            token = "c017-" + secrets.token_hex(12)
            H["private_write"](evidence / "run.json",
                               json.dumps({"start": start, "token": token}).encode())
        else:
            token = read_state(evidence, start)
        args, env = session_args(root, start, action, token)
        if action in ("a", "b"):
            if not sys.stdin.isatty():
                raise ValueError("Open actors in separate interactive terminals")
            # -c guard and -f - retain one connection. Only deliberately scoped
            # ON_ERROR_STOP toggles in the lab should allow expected errors.
            return subprocess.run(args + ["-f", "-"], env=env).returncode
        if action == "cleanup":
            proc = subprocess.run(args + ["-f", "-"], env=env, input=cleanup_sql(token),
                                  text=True, timeout=20)
        else:
            filename = {"provision": "017-provision-isolation-lab.sql",
                        "reset": "017-reset-isolation-lab.sql",
                        "observe": "017-isolation-inspection.sql"}[action]
            proc = subprocess.run(args + ["-f", str(HERE / filename)], env=env, timeout=30)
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
