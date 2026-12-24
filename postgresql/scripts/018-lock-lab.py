#!/usr/bin/env python3
"""Guarded PostgreSQL 18 lock lab, using the Chapter 004 primary only."""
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
LOG = runpy.run_path(str(HERE / "015-security-lab.py"))
LABELS = {"a": "lab_app", "b": "lab_app", "c": "lab_app", "observe": "lab_observer",
          "data": "lab_observer", "provision": "lab_admin", "reset": "lab_admin", "cleanup": "lab_admin",
          "mark-log": "lab_admin", "deadlock-log": "lab_admin"}


def read_state(evidence, start):
    H["owned"](evidence, directory=True, mode=0o700)
    state = json.loads(H["read_owned"](evidence / "run.json"))
    if (not isinstance(state, dict) or state.get("start") != start
            or not isinstance(state.get("token"), str)
            or not re.fullmatch(r"c018-[0-9a-f]{24}", state["token"])):
        raise ValueError("Invalid run marker or restarted primary; inspect before recovery")
    if H["read_owned"](evidence / "provisioned") != (state["token"]+"\n").encode():
        raise ValueError("Provisioned marker mismatch")
    if os.path.lexists(evidence / "cleaned"):
        raise ValueError("Experiment already cleaned; retain evidence and use a new lab")
    return state["token"]


def fixture_predicate(token):
    if not re.fullmatch(r"c018-[0-9a-f]{24}", token):
        raise ValueError("Invalid run token")
    return (f"EXISTS (SELECT 1 FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid "
            f"WHERE n.nspname='c018_locks' AND c.relname='probe' AND c.relkind='r' "
            f"AND pg_get_userbyid(n.nspowner)='lab_admin' AND pg_get_userbyid(c.relowner)='lab_admin' "
            f"AND obj_description(n.oid,'pg_namespace')='{token}' "
            f"AND obj_description(c.oid,'pg_class')='{token}')")


def actor_labels(token):
    return f"'{token}-a','{token}-b','{token}-c'"


def session_args(root, start, action, token):
    login = LABELS[action]
    pred = H["predicate"](root, login, start=start)
    pred += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
    if action == "provision":
        pred += " AND NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='c018_locks')"
    else:
        pred += " AND " + fixture_predicate(token)
    if action in ("a", "b", "c"):
        pred += (" AND EXISTS (SELECT 1 FROM pg_settings WHERE name='deadlock_timeout' "
                 "AND setting='1000' AND unit='ms')"
                 " AND current_setting('transaction_timeout')='0'"
                 " AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
                 f"AND application_name='{token}-{action}' AND pid<>pg_backend_pid())")
    if action == "data":
        pred += (" AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
                 f"AND application_name IN ({actor_labels(token)}) "
                 "AND (xact_start IS NOT NULL OR state IS DISTINCT FROM 'idle'))")
    gate = "SELECT 1 / CASE WHEN " + pred + " THEN 1 ELSE 0 END AS verified_lab;"
    args = H["args_for"](root, login)
    args.remove("-qAt")
    args += ["-v", "ON_ERROR_ROLLBACK=off", "-v", "AUTOCOMMIT=on",
             "-v", f"lab_token={token}", "-c", gate]
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = f"{token}-{action}"
    if action in ("a", "b", "c"):
        env["PGOPTIONS"] = ("-c search_path=pg_catalog -c statement_timeout=120s "
                            "-c lock_timeout=90s -c idle_in_transaction_session_timeout=10min")
    if action in ("observe", "data"):
        env["PGOPTIONS"] += " -c default_transaction_read_only=on"
    return args, env


def cleanup_sql(token):
    # Keep all drops in one bounded transaction. Unknown tags or sessions fail
    # before DROP; no CASCADE, no termination, no global settings changes.
    return ("BEGIN;\nSET LOCAL lock_timeout='1s';\nSET LOCAL statement_timeout='5s';\n"
            "LOCK TABLE c018_locks.probe IN ACCESS EXCLUSIVE MODE;\n"
            "SELECT 1 / CASE WHEN " + fixture_predicate(token)
            + " AND NOT EXISTS (SELECT 1 FROM pg_stat_activity "
            + "WHERE datname=current_database() AND pid<>pg_backend_pid() "
            + f"AND application_name IN ('{token}-a','{token}-b','{token}-c','{token}-observe','{token}-data')) "
            + "THEN 1 ELSE 0 END AS fixture_and_sessions_verified;\n"
            "DROP TABLE c018_locks.probe;\n"
            "DROP SCHEMA c018_locks;\nCOMMIT;\n"
            "SELECT 1 / CASE WHEN NOT EXISTS (SELECT 1 FROM pg_namespace "
            "WHERE nspname='c018_locks') THEN 1 ELSE 0 END AS fixture_removed;\n")


def actor_info(root, start, token):
    # Catalog-only inspection. This query never reads the locked table.
    expression = ("CASE WHEN " + fixture_predicate(token)
                  + " AND current_setting('log_line_prefix')='%m [%p] %a %u@%d '"
                  + " AND current_setting('log_destination')='stderr'"
                  + " AND NOT current_setting('logging_collector')::boolean THEN "
                  + "(SELECT json_agg(json_build_object('label',application_name,'pid',pid,"
                  + "'backend_start',backend_start::text) ORDER BY application_name) "
                  + "FROM pg_stat_activity WHERE datname=current_database() AND usename='lab_app'"
                  + f" AND application_name IN ({actor_labels(token)}) "
                  + "AND state='idle' AND xact_start IS NULL) END")
    result = json.loads(H["admin_value"](root, expression, start))
    expected = [f"{token}-{a}" for a in "abc"]
    if (not isinstance(result, list) or [r["label"] for r in result] != expected
            or any(not isinstance(r["pid"], int) or r["pid"] <= 0 for r in result)):
        raise ValueError("Require the three tagged idle actors and original stderr configuration")
    return result


def mark_log(root, evidence, start, token):
    actors = actor_info(root, start, token)
    H["owned"](root / "logs", directory=True, mode=0o700)
    log = root / "logs" / "primary.log"
    mark = LOG["log_mark"](log)
    window = secrets.token_hex(8)
    H["private_write"](evidence / f"deadlock-{window}.json",
                       json.dumps({"start": start, "token": token, "actors": actors,
                                   "mark": mark}).encode())
    print(f"Deadlock window ID: {window}")


def deadlock_events(lines, actors):
    patterns = [re.compile(r"^.+ \[" + str(a["pid"]) + r"\] "
                           + re.escape(a["label"])
                           + r" lab_app@ops_lab ERROR:\s+(?:40P01:\s+)?deadlock detected\s*$")
                for a in actors if a["label"].endswith(("-a", "-b"))]
    return [line for line in lines if any(p.fullmatch(line) for p in patterns)]


def collect_log(root, evidence, start, token, window):
    if not window or not re.fullmatch(r"[0-9a-f]{16}", window):
        raise ValueError("Give the 16-character window ID from mark-log")
    data = json.loads(H["read_owned"](evidence / f"deadlock-{window}.json"))
    actors = actor_info(root, start, token)
    if data.get("start") != start or data.get("token") != token or data.get("actors") != actors:
        raise ValueError("Actor/primary identity changed across the log window")
    mark = data["mark"]
    if (not isinstance(mark, list) or len(mark) != 3
            or any(type(x) is not int or x < 0 for x in mark)):
        raise ValueError("Invalid log cursor")
    H["owned"](root / "logs", directory=True, mode=0o700)
    events = deadlock_events(LOG["log_delta"](root / "logs" / "primary.log", tuple(mark)), actors)
    if len(events) != 1:
        raise ValueError("Require exactly one fresh tagged deadlock error; no raw log export")
    H["private_write"](evidence / f"deadlock-{window}-event.txt", (events[0]+"\n").encode())
    print("One correlated fresh server deadlock record retained privately; require client 40P01 as well.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action", choices=list(LABELS))
    parser.add_argument("window", nargs="?")
    ns = parser.parse_args()
    action = ns.action
    if ns.window and action != "deadlock-log":
        parser.error("window ID is only for deadlock-log")
    try:
        root = Path(os.environ.get("PG_LAB_ROOT", ""))
        hba, _ = H["guard"](root)
        if H["current_state"](H["read_owned"](hba)) != "original":
            raise ValueError("Restore original Chapter 004 HBA first")
        H["check_client"](root)
        start = H["admin_start"](root)
        evidence = root / "evidence-018"
        if action == "provision":
            evidence.mkdir(mode=0o700)
            token = "c018-" + secrets.token_hex(12)
            H["private_write"](evidence / "run.json",
                               json.dumps({"start": start, "token": token}).encode())
        else:
            token = read_state(evidence, start)
        if action == "mark-log":
            mark_log(root, evidence, start, token)
            return 0
        if action == "deadlock-log":
            collect_log(root, evidence, start, token, ns.window)
            return 0
        args, env = session_args(root, start, action, token)
        if action in ("a", "b", "c"):
            if not sys.stdin.isatty():
                raise ValueError("Open actors in separate interactive terminals")
            # -c guard and -f - retain one connection. Only deliberately scoped
            # ON_ERROR_STOP toggles in the lab should allow expected errors.
            return subprocess.run(args + ["-f", "-"], env=env).returncode
        if action == "cleanup":
            proc = subprocess.run(args + ["-f", "-"], env=env, input=cleanup_sql(token),
                                  text=True, timeout=20)
        elif action == "data":
            proc = subprocess.run(args + ["-c", "SELECT id,quantity FROM c018_locks.probe ORDER BY id;"],
                                  env=env, timeout=15)
        else:
            filename = {"provision": "018-provision-lock-lab.sql",
                        "reset": "018-reset-lock-lab.sql",
                        "observe": "018-lock-chain-inspection.sql"}[action]
            proc = subprocess.run(args + ["-f", str(HERE / filename)], env=env, timeout=30)
        if proc.returncode:
            raise ValueError(f"Guarded {action} did not complete; inspect before retry")
        if action == "provision":
            H["private_write"](evidence / "provisioned", (token+"\n").encode())
        elif action == "cleanup":
            H["private_write"](evidence / "cleaned", (token+"\n").encode())
        return 0
    except (OSError, ValueError, KeyError, TypeError, AttributeError, subprocess.TimeoutExpired) as exc:
        print(f"REFUSED: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main())
