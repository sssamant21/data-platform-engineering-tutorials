#!/usr/bin/env python3
"""Guarded PG18 timeout experiments; disposable Chapter 004 primary only."""
import argparse
import json
import os
from pathlib import Path
import re
import runpy
import secrets
import subprocess
import sys
import time

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
LOG = runpy.run_path(str(HERE / "015-security-lab.py"))
LABELS = {"a": "lab_app", "b": "lab_app", "observe": "lab_observer",
          "data": "lab_observer", "provision": "lab_admin", "cleanup": "lab_admin"}
# Expected terminal cause, not a client exit-code-to-SQLSTATE mapping.
FATAL = {"idle-tx": ("25P03", "idle-in-transaction timeout"),
         "idle-plain": ("57P05", "idle-session timeout"),
         "total": ("25P04", "transaction timeout"),
         "cumulative": ("25P04", "transaction timeout")}
CONTROLS = {"idle-control", "cumulative-control"}
TRIALS = set(FATAL) | CONTROLS
IDENTITY = ("SELECT 'identity:' || pg_backend_pid() || ':' || "
            "extract(epoch FROM backend_start)::text FROM pg_stat_activity "
            "WHERE pid=pg_backend_pid();\n")
SETTINGS = ("SELECT 'settings:' || string_agg(name||'='||setting,',' ORDER BY name) "
            "FROM pg_settings WHERE name IN ('statement_timeout','lock_timeout','transaction_timeout',"
            "'idle_in_transaction_session_timeout','idle_session_timeout');\n")
BASE_OPTIONS = ("-c search_path=pg_catalog -c statement_timeout=30s -c lock_timeout=2s "
                "-c transaction_timeout=120s -c idle_in_transaction_session_timeout=60s "
                "-c idle_session_timeout=0")


def read_state(evidence, start):
    H["owned"](evidence, directory=True, mode=0o700)
    state = json.loads(H["read_owned"](evidence / "run.json"))
    if (not isinstance(state, dict) or state.get("start") != start
            or not isinstance(state.get("token"), str)
            or not re.fullmatch(r"c019-[0-9a-f]{24}", state["token"])):
        raise ValueError("Invalid run marker or restarted primary")
    if H["read_owned"](evidence / "provisioned") != (state["token"]+"\n").encode():
        raise ValueError("Provisioning not confirmed")
    if os.path.lexists(evidence / "cleaned"):
        raise ValueError("Experiment already cleaned; retain evidence and use a fresh lab")
    return state["token"]


def fixture_predicate(token):
    if not re.fullmatch(r"c019-[0-9a-f]{24}", token):
        raise ValueError("Invalid run token")
    return (f"EXISTS (SELECT 1 FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid "
            f"WHERE n.nspname='c019_timeouts' AND c.relname='probe' AND c.relkind='r' "
            f"AND pg_get_userbyid(n.nspowner)='lab_admin' AND pg_get_userbyid(c.relowner)='lab_admin' "
            f"AND obj_description(n.oid,'pg_namespace')='{token}' "
            f"AND obj_description(c.oid,'pg_class')='{token}')")


def tagged(token):
    return f"left(application_name,{len(token)+1})='{token}-'"


def session_args(root, start, action, token, label=None):
    login = "lab_app" if action in TRIALS else LABELS[action]
    pred = H["predicate"](root, login, start=start)
    pred += f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
    if action == "provision":
        pred += " AND NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='c019_timeouts')"
    else:
        pred += " AND " + fixture_predicate(token)
    if action in ("a", "b"):
        pred += (" AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
                 f"AND application_name='{token}-{action}' AND pid<>pg_backend_pid())")
    if action == "data" or action in TRIALS:
        pred += (" AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
                 f"AND {tagged(token)} AND pid<>pg_backend_pid() "
                 "AND (xact_start IS NOT NULL OR state IS DISTINCT FROM 'idle'))")
    gate = "SELECT 1 / CASE WHEN " + pred + " THEN 1 ELSE 0 END AS verified_lab;"
    args = H["args_for"](root, login)
    if action not in TRIALS:
        args.remove("-qAt")
    args += ["-v", "ON_ERROR_ROLLBACK=off", "-v", "AUTOCOMMIT=on", "-v",
             f"lab_token={token}", "-c", gate]
    env = H["env_for"](root / "credentials.pgpass")
    env["PGAPPNAME"] = label or f"{token}-{action}"
    if action in ("a", "b") or action in TRIALS:
        env["PGOPTIONS"] = BASE_OPTIONS
    if action in ("observe", "data"):
        env["PGOPTIONS"] += " -c default_transaction_read_only=on"
    return args, env


def cleanup_sql(token):
    return ("BEGIN;\nSET LOCAL lock_timeout='1s';\nSET LOCAL statement_timeout='5s';\n"
            "LOCK TABLE c019_timeouts.probe IN ACCESS EXCLUSIVE MODE;\n"
            "SELECT 1 / CASE WHEN " + fixture_predicate(token)
            + " AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
            + f"AND {tagged(token)} AND pid<>pg_backend_pid()) "
            + "THEN 1 ELSE 0 END AS marked_fixture_and_sessions_verified;\n"
            "DROP TABLE c019_timeouts.probe;\nDROP SCHEMA c019_timeouts;\nCOMMIT;\n"
            "SELECT 1 / CASE WHEN NOT EXISTS (SELECT 1 FROM pg_namespace "
            "WHERE nspname='c019_timeouts') THEN 1 ELSE 0 END AS fixture_removed;\n")


def trial_script(action):
    # All writes are to the tagged fixture and there is deliberately no COMMIT.
    # A surprise successful timeout probe rolls back, then fails acceptance.
    initial = ("SET statement_timeout='30s';\nSET lock_timeout='1s';\n"
               "SET transaction_timeout='120s';\n"
               "SET idle_in_transaction_session_timeout='0';\nSET idle_session_timeout='0';\n"
               + IDENTITY)
    if action == "idle-tx":
        return (initial + "SET idle_in_transaction_session_timeout='5s';\n" + SETTINGS + "BEGIN;\n"
                "UPDATE c019_timeouts.probe SET value=104 WHERE id=1 RETURNING 'updated:'||value;\n"
                "SELECT 'armed';\n\\! sleep 8\nSELECT 'unexpected-success';\nROLLBACK;\n")
    if action in ("idle-plain", "idle-control"):
        setting = "5s" if action == "idle-plain" else "0"
        return (initial + f"SET idle_session_timeout='{setting}';\n" + SETTINGS + "SELECT 'armed';\n"
                "\\! sleep 8\n" + ("SELECT 'unexpected-success';\n" if action == "idle-plain"
                                   else IDENTITY + "SELECT 'survived';\n"))
    if action == "total":
        return (initial + "SET statement_timeout='30s';\nSET transaction_timeout='5s';\n" + SETTINGS + "BEGIN;\n"
                "UPDATE c019_timeouts.probe SET value=105 WHERE id=1 RETURNING 'updated:'||value;\n"
                "SELECT 'armed';\nSELECT pg_sleep(8);\nSELECT 'unexpected-success';\nROLLBACK;\n")
    if action in ("cumulative", "cumulative-control"):
        setting = "5s" if action == "cumulative" else "0"
        return (initial + f"SET statement_timeout='3s';\nSET transaction_timeout='{setting}';\n" + SETTINGS +
                "BEGIN;\nSELECT 'armed';\nSELECT 'step1' FROM pg_sleep(2);\n"
                "SELECT 'step2' FROM pg_sleep(2);\nSELECT 'step3' FROM pg_sleep(2);\nROLLBACK;\n"
                + ("SELECT 'unexpected-success';\n" if action == "cumulative"
                   else IDENTITY + "SELECT 'survived';\n"))
    raise ValueError("Unknown trial")


def expected_settings(action):
    state = {"statement_timeout":30000,"lock_timeout":1000,"transaction_timeout":120000,
             "idle_in_transaction_session_timeout":0,"idle_session_timeout":0}
    if action=="idle-tx":
        state["idle_in_transaction_session_timeout"]=5000
    elif action=="idle-plain":
        state["idle_session_timeout"]=5000
    elif action=="total":
        state["transaction_timeout"]=5000
    elif action in ("cumulative","cumulative-control"):
        state["statement_timeout"]=3000
        state["transaction_timeout"]=5000 if action=="cumulative" else 0
    return "settings:"+",".join(f"{k}={state[k]}" for k in sorted(state))


def check_client_result(action, proc):
    lines = [line for line in proc.stdout.splitlines() if line.strip()]
    identity = re.compile(r"identity:([1-9][0-9]*):([0-9]+(?:\.[0-9]+)?)")
    originals = [identity.fullmatch(line) for line in lines if line.startswith("identity:")]
    if not lines or lines[0] != "1" or not originals or not all(originals):
        raise ValueError("Same-session guard/identity not established")
    pid, epoch = originals[0].groups()
    if [line for line in lines if line.startswith("settings:")] != [expected_settings(action)]:
        raise ValueError("Trial effective timeout settings differ from expected values")
    if "armed" not in lines:
        raise ValueError("Trial did not reach its intended timeout boundary")
    if action in CONTROLS:
        if (proc.returncode or proc.stderr.strip() or len(originals)!=2
                or originals[1].groups()!=(pid,epoch) or "survived" not in lines
                or (action=="cumulative-control" and not {"step1","step2","step3"} <= set(lines))):
            raise ValueError("Control did not survive in the same backend")
        return int(pid), epoch, "control"
    if (proc.returncode not in (2,3) or len(originals)!=1 or
            "unexpected-success" in lines or "survived" in lines):
        raise ValueError("Expected original connection loss not established")
    require = {"idle-tx": {"updated:104"}, "total": {"updated:105"},
               "cumulative": {"step1","step2"}}.get(action, set())
    if not require <= set(lines) or (action=="cumulative" and "step3" in lines):
        raise ValueError("Expected pre-timeout SQL outcomes not established")
    # libpq can surface a broken socket without a structured SQLSTATE.
    # If verbose FATAL SQLSTATE is available, require it to agree.
    states = set(re.findall(r"\bFATAL:\s+([0-9A-Z]{5}):", proc.stderr))
    if states and states != {FATAL[action][0]}:
        raise ValueError("Unexpected client FATAL SQLSTATE")
    return int(pid), epoch, next(iter(states),"not surfaced by psql")


def match_fatal(lines, label, pid, action):
    code, reason = FATAL[action]
    prefix = re.compile(r"^.+ \[" + str(pid) + r"\] " + re.escape(label)
                        + r" lab_app@ops_lab FATAL:\s+(?:" + code + r":\s+)?"
                        + re.escape("terminating connection due to "+reason) + r"\s*$")
    return [line for line in lines if prefix.fullmatch(line)]


def confirm_baseline(root, start, token, label, pid, epoch):
    # Check the exact original identity and run label, not only a PID.
    expression = ("CASE WHEN " + fixture_predicate(token)
                  + f" AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE "
                  f"(pid={pid} AND extract(epoch FROM backend_start)::text='{epoch}') "
                  f"OR (datname=current_database() AND application_name='{label}')) "
                  + f" AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
                  + f"AND {tagged(token)} AND (xact_start IS NOT NULL OR state IS DISTINCT FROM 'idle')) "
                  + "THEN (SELECT count(*)=1 AND min(id)=1 AND min(value)=100 FROM c019_timeouts.probe) "
                  + "ELSE false END")
    if H["admin_value"](root, expression,start)!="t":
        raise ValueError("Original backend absence/fixture rollback not established")


def run_trial(root, evidence, start, token, action):
    label = f"{token}-{action}-{secrets.token_hex(4)}"
    # Require the Chapter 004 logging baseline for exact fresh FATAL correlation.
    expression = ("(" + fixture_predicate(token)
                  + " AND current_setting('log_destination')='stderr'"
                  + " AND NOT current_setting('logging_collector')::boolean"
                  + " AND current_setting('log_line_prefix')='%m [%p] %a %u@%d ')")
    if H["admin_value"](root,expression,start)!="t":
        raise ValueError("Expected owned fixture and original stderr logging configuration")
    H["owned"](root / "logs", directory=True, mode=0o700)
    log = root / "logs" / "primary.log"
    mark = LOG["log_mark"](log)
    args, env = session_args(root,start,action,token,label)
    proc = subprocess.run(args+["-f","-"],env=env,input=trial_script(action),
                          text=True,capture_output=True,timeout=25)
    pid,epoch,client_state = check_client_result(action,proc)
    record = {"trial":action,"label":label,"pid":pid,"backend_start_epoch":epoch,
              "primary_start":start,"client_exit":proc.returncode,"client_sqlstate":client_state,
              "effective_settings_ms":expected_settings(action)}
    if action in FATAL:
        deadline = time.monotonic()+5
        matched = []
        while time.monotonic()<deadline:
            matched = match_fatal(LOG["log_delta"](log,mark),label,pid,action)
            if matched:
                break
            time.sleep(0.2)
        if len(matched)!=1:
            raise ValueError("Require exactly one fresh matching FATAL log record")
        record["server_event"] = matched[0]
        record["server_sqlstate_from_verified_pg18_diagnostic"] = FATAL[action][0]
    confirm_baseline(root,start,token,label,pid,epoch)
    record["fixture_restored"] = True
    H["private_write"](evidence / (label+".json"),json.dumps(record,indent=2).encode())
    print(f"{action}: {'same-backend control passed' if action in CONTROLS else 'correlated expected FATAL '+FATAL[action][0]}; fixture=100")
    print(f"Sanitized evidence: {evidence / (label+'.json')}")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("action",choices=sorted(set(LABELS)|TRIALS))
    action=parser.parse_args().action
    try:
        root=Path(os.environ.get("PG_LAB_ROOT",""))
        hba,_=H["guard"](root)
        if H["current_state"](H["read_owned"](hba))!="original":
            raise ValueError("Restore original Chapter 004 HBA first")
        H["check_client"](root)
        start=H["admin_start"](root)
        evidence=root/"evidence-019"
        if action=="provision":
            evidence.mkdir(mode=0o700)
            token="c019-"+secrets.token_hex(12)
            H["private_write"](evidence/"run.json",json.dumps({"start":start,"token":token}).encode())
        else:
            token=read_state(evidence,start)
        if action in TRIALS:
            run_trial(root,evidence,start,token,action)
            return 0
        args,env=session_args(root,start,action,token)
        if action in ("a","b"):
            if not sys.stdin.isatty():
                raise ValueError("Open actors in separate interactive terminals")
            return subprocess.run(args+["-f","-"],env=env).returncode
        if action=="cleanup":
            proc=subprocess.run(args+["-f","-"],env=env,input=cleanup_sql(token),text=True,timeout=20)
        elif action=="data":
            proc=subprocess.run(args+["-c","SELECT id,value FROM c019_timeouts.probe ORDER BY id;"],env=env,timeout=15)
        else:
            script={"provision":"019-provision-timeout-lab.sql","observe":"019-transaction-age-inspection.sql"}[action]
            proc=subprocess.run(args+["-f",str(HERE/script)],env=env,timeout=30)
        if proc.returncode:
            raise ValueError(f"Guarded {action} failed; inspect before retry")
        if action=="provision":
            H["private_write"](evidence/"provisioned",(token+"\n").encode())
        elif action=="cleanup":
            H["private_write"](evidence/"cleaned",(token+"\n").encode())
        return 0
    except (OSError, ValueError, TypeError, KeyError, subprocess.TimeoutExpired) as exc:
        print(f"REFUSED: {exc}",file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
