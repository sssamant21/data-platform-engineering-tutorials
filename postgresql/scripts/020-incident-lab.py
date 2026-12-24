#!/usr/bin/env python3
"""Disposable PG18 incident lab: explicit, expiring, one-use reviewed signals."""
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

HERE=Path(__file__).resolve().parent
H=runpy.run_path(str(HERE/"012-hba-lab.py"))
LOG=runpy.run_path(str(HERE/"015-security-lab.py"))
LABELS={"a":"lab_app","b":"lab_app","c":"lab_app","observe":"lab_observer",
        "data":"lab_observer","provision":"lab_admin","cleanup":"lab_admin","review":"lab_admin"}
ACTIONS={"cancel":"b","terminate":"a","idle-cancel-demo":"a"}
MAX_AGE=30.0
FIELDS={"pid":"target_pid","app":"target_app","state":"target_state","start":"target_start",
        "query":"target_query_start","xact":"target_xact_start","change":"target_state_change",
        "wait_type":"target_wait_type","wait_event":"target_wait_event"}


def fixture_predicate(token):
    if not re.fullmatch(r"c020-[0-9a-f]{24}",token):
        raise ValueError("Invalid lab token")
    return (f"EXISTS (SELECT 1 FROM pg_namespace n JOIN pg_class c ON c.relnamespace=n.oid "
            f"WHERE n.nspname='c020_incident' AND c.relname='balance' AND c.relkind='r' "
            f"AND pg_get_userbyid(n.nspowner)='lab_admin' AND pg_get_userbyid(c.relowner)='lab_admin' "
            f"AND obj_description(n.oid,'pg_namespace')='{token}' "
            f"AND obj_description(c.oid,'pg_class')='{token}')")


def tagged(token):
    return f"left(application_name,{len(token)+1})='{token}-'"


def read_state(evidence,start):
    H["owned"](evidence,directory=True,mode=0o700)
    s=json.loads(H["read_owned"](evidence/"run.json"))
    if (not isinstance(s,dict) or s.get("start")!=start
            or not isinstance(s.get("token"),str) or not re.fullmatch(r"c020-[0-9a-f]{24}",s["token"])):
        raise ValueError("Invalid run marker or restarted primary")
    if H["read_owned"](evidence/"provisioned")!=(s["token"]+"\n").encode():
        raise ValueError("Provisioning not confirmed")
    if os.path.lexists(evidence/"cleaned"):
        raise ValueError("Experiment already cleaned")
    return s["token"]


def session_args(root,start,action,token):
    login=LABELS[action]
    pred=H["predicate"](root,login,start=start)
    pred+=f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
    if action=="provision":
        pred+=" AND NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='c020_incident')"
    else:
        pred+=" AND "+fixture_predicate(token)
    if action in ("a","b","c"):
        pred+=(" AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
               f"AND application_name='{token}-{action}' AND pid<>pg_backend_pid())")
    if action=="data":
        pred+=(" AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
               f"AND {tagged(token)} AND pid<>pg_backend_pid() "
               "AND (xact_start IS NOT NULL OR state IS DISTINCT FROM 'idle'))")
    gate="SELECT 1 / CASE WHEN "+pred+" THEN 1 ELSE 0 END AS verified_lab;"
    args=H["args_for"](root,login)
    if action!="review":
        args.remove("-qAt")
    args+=["-v","ON_ERROR_ROLLBACK=off","-v","AUTOCOMMIT=on","-v",f"lab_token={token}","-c",gate]
    env=H["env_for"](root/"credentials.pgpass")
    env["PGAPPNAME"]=f"{token}-{action}"
    if action in ("a","b","c"):
        env["PGOPTIONS"]=("-c search_path=pg_catalog -c statement_timeout=120s -c lock_timeout=90s "
                          "-c transaction_timeout=180s -c idle_in_transaction_session_timeout=180s "
                          "-c idle_session_timeout=0 -c timezone=UTC")
    if action in ("observe","data"):
        env["PGOPTIONS"]+=" -c default_transaction_read_only=on"
    return args,env


def cleanup_sql(token):
    return ("BEGIN;\nSET LOCAL lock_timeout='1s';\nSET LOCAL statement_timeout='5s';\n"
            "LOCK TABLE c020_incident.balance IN ACCESS EXCLUSIVE MODE;\n"
            "SELECT 1 / CASE WHEN "+fixture_predicate(token)
            +" AND NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE datname=current_database() "
            +f"AND {tagged(token)} AND pid<>pg_backend_pid()) THEN 1 ELSE 0 END AS verified;\n"
            "DROP TABLE c020_incident.balance;\nDROP SCHEMA c020_incident;\nCOMMIT;\n"
            "SELECT 1 / CASE WHEN NOT EXISTS (SELECT 1 FROM pg_namespace WHERE nspname='c020_incident') "
            "THEN 1 ELSE 0 END AS fixture_removed;\n")


def validate_target(t,token,action,actor):
    if ACTIONS.get(action)!=actor or not isinstance(t,dict):
        raise ValueError("Invalid lab-only action/actor")
    if type(t.get("pid")) is not int or not 0<t["pid"]<=2147483647 or t.get("app")!=f"{token}-{actor}":
        raise ValueError("Target identity invalid")
    for key in ("start","query","xact","change"):
        if not isinstance(t.get(key),str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?",t[key]):
            raise ValueError("Missing exact target epoch")
    state,wait=("active","Lock") if action=="cancel" else ("idle in transaction","Client")
    if t.get("state")!=state or t.get("wait_type")!=wait:
        raise ValueError("Target state or wait type changed")
    if not isinstance(t.get("wait_event"),str) or not re.fullmatch(r"[A-Za-z0-9_]+",t["wait_event"]):
        raise ValueError("Missing exact wait event")
    if not isinstance(t.get("observed_epoch"),str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)?",t["observed_epoch"]):
        raise ValueError("Missing server review timestamp")
    graph=t.get("actor_graph")
    if (not isinstance(graph,list) or len(graph)!=3
            or any(not isinstance(g,dict) or type(g.get("pid")) is not int
                   or g["pid"]<=0 for g in graph)
            or len({g["pid"] for g in graph})!=3
            or sorted(str(g.get("application_name")) for g in graph)
               != [f"{token}-{a}" for a in "abc"]
            or not any(g.get("pid")==t["pid"] and g.get("application_name")==t["app"] for g in graph)):
        raise ValueError("Missing exact three-actor graph receipt")


def review_query(root,start,token,mode,action,actor,target=None):
    if ACTIONS.get(action)!=actor or mode not in ("preview","recheck","signal"):
        raise ValueError("Invalid reviewed action")
    if mode!="preview":
        validate_target(target,token,action,actor)
    args,env=session_args(root,start,"review",token)
    if mode!="signal":
        env["PGOPTIONS"]+=" -c default_transaction_read_only=on"
    values={"mode":mode,"action":action,"target_actor":actor,
            "lab_root":str(root),"primary_start":start,
            "confirm":"yes" if mode=="signal" else "no"}
    values.update({v:str(target[k]) if target else "0" for k,v in FIELDS.items()})
    values["reviewed_graph"]=json.dumps(target["actor_graph"],separators=(",",":")) if target else "[]"
    values["reviewed_epoch"]=target["observed_epoch"] if target else "0"
    for key,value in values.items():
        args+=["-v",f"{key}={value}"]
    proc=subprocess.run(args+["-f",str(HERE/"020-reviewed-session-signal.sql")],env=env,
                        capture_output=True,text=True,timeout=15)
    if proc.returncode:
        raise ValueError("Review SQL did not complete; for a signal, outcome is uncertain: observe, do not retry")
    lines=[line for line in proc.stdout.splitlines() if line.strip()]
    if lines==["1"]:
        return None
    if len(lines)!=2 or lines[0]!="1":
        raise ValueError("Unexpected reviewed query response; inspect before proceeding")
    result=json.loads(lines[1])
    validate_target(result,token,action,actor)
    if result.get("action")!=action or result.get("mode")!=mode:
        raise ValueError("Unexpected query mode/action")
    if mode!="preview" and (any(result[k]!=target[k] for k in FIELDS)
                            or result["actor_graph"]!=target["actor_graph"]):
        raise ValueError("Reviewed fields did not match; inspect before proceeding")
    if mode!="signal" and (result.get("signal_result") is not None or proc.stderr.strip()):
        raise ValueError("Unexpected result from non-signaling query")
    if mode=="signal" and type(result.get("signal_result")) is not bool:
        raise ValueError("Signal outcome uncertain; observe, do not retry")
    result["administrative_warning"]=bool(proc.stderr.strip())
    return result


def preview(root,evidence,start,token,action,actor):
    target=review_query(root,start,token,"preview",action,actor)
    if target is None:
        raise ValueError("No qualifying lab target/graph; no signal")
    ident=secrets.token_hex(8)
    record={"token":token,"start":start,"action":action,"actor":actor,
            "created_monotonic":time.monotonic(),"target":target}
    H["private_write"](evidence/f"review-{ident}.json",json.dumps(record,indent=2).encode())
    print(json.dumps(target,indent=2))
    print(f"Review ID: {ident}; valid for {int(MAX_AGE)} seconds. Confirm only after reviewing.")


def read_review(evidence,start,token,ident):
    if not re.fullmatch(r"[0-9a-f]{16}",ident or ""):
        raise ValueError("Invalid review ID")
    record=json.loads(H["read_owned"](evidence/f"review-{ident}.json"))
    if not isinstance(record,dict) or record.get("token")!=token or record.get("start")!=start:
        raise ValueError("Review belongs to another run/primary")
    validate_target(record.get("target"),token,record.get("action"),record.get("actor"))
    return record


def claim_review(evidence,ident,record):
    age=time.monotonic()-record["created_monotonic"]
    if not 0<=age<=MAX_AGE:
        raise ValueError("Review expired; obtain a fresh preview")
    # Exclusive create before entering the SQL path; consumes even if the
    # request eventually fails or its outcome cannot be determined.
    H["private_write"](evidence/f"used-{ident}",b"review consumed; never replay\n")


def log_cursor(root,start,token):
    expr=("("+fixture_predicate(token)+" AND current_setting('log_destination')='stderr' "
          "AND NOT current_setting('logging_collector')::boolean "
          "AND current_setting('log_line_prefix')='%m [%p] %a %u@%d ')")
    if H["admin_value"](root,"("+fixture_predicate(token)+" AND "+expr+")",start)!="t":
        raise ValueError("Original stderr logging and fixture required")
    H["owned"](root/"logs",directory=True,mode=0o700)
    return LOG["log_mark"](root/"logs"/"primary.log")


def signal(root,evidence,start,token,ident,confirm):
    if confirm!="yes":
        raise ValueError("Supply explicit --confirm yes after reviewing")
    r=read_review(evidence,start,token,ident)
    claim_review(evidence,ident,r)
    action=r["action"]
    mark=log_cursor(root,start,token) if action in ("cancel","terminate") else None
    H["private_write"](evidence/f"dispatch-{ident}.json",json.dumps({"mark":mark}).encode())
    # Time can pass during prechecks. Refuse dispatch if the review expired.
    if not 0<=time.monotonic()-r["created_monotonic"]<=MAX_AGE:
        raise ValueError("Review expired after prechecks; no signal dispatched")
    result=review_query(root,start,token,"signal",action,r["actor"],r["target"])
    if result is None:
        raise ValueError("No matching row: current identity/graph rejected; no signal")
    H["private_write"](evidence/f"receipt-{ident}.json",json.dumps(result,indent=2).encode())
    print(json.dumps(result,indent=2))
    if not result["signal_result"] or result["administrative_warning"]:
        raise ValueError("False or warning: possible signal delivery; observe before any new decision")
    print("Signal result acknowledged; not recovery evidence. Verify the reviewed target and service.")


def matching_event(lines,target,action):
    severity,code,message={"cancel":("ERROR","57014","canceling statement due to user request"),
        "terminate":("FATAL","57P01","terminating connection due to administrator command")}[action]
    pattern=(r"^.+ \["+str(target["pid"])+r"\] "+re.escape(target["app"])
             +r" lab_app@ops_lab "+severity+r":\s+(?:"+code+r":\s+)?"+re.escape(message)+r"\s*$")
    return [line for line in lines if re.fullmatch(pattern,line)]


def verify(root,evidence,start,token,ident):
    r=read_review(evidence,start,token,ident)
    t=r["target"]; action=r["action"]
    receipt=json.loads(H["read_owned"](evidence/f"receipt-{ident}.json"))
    if (receipt.get("signal_result") is not True or receipt.get("administrative_warning")
            or receipt.get("mode")!="signal" or receipt.get("action")!=action
            or any(receipt.get(k)!=t[k] for k in FIELDS)
            or receipt.get("actor_graph")!=t["actor_graph"]):
        raise ValueError("No unambiguous acknowledgement; inspect separately")
    original=f"pid={t['pid']} AND extract(epoch FROM backend_start)::text='{t['start']}'"
    same=original+f" AND application_name='{t['app']}' AND usename='lab_app' AND datname='ops_lab'"
    if action=="terminate":
        expr=f"NOT EXISTS (SELECT 1 FROM pg_stat_activity WHERE {original})"
    elif action=="cancel":
        expr=f"EXISTS (SELECT 1 FROM pg_stat_activity WHERE {same} AND state='idle' AND xact_start IS NULL)"
    else:
        expr=(f"EXISTS (SELECT 1 FROM pg_stat_activity WHERE {same} AND state='idle in transaction' "
              f"AND extract(epoch FROM xact_start)::text='{t['xact']}')")
    if H["admin_value"](root,expr,start)!="t":
        raise ValueError("Expected original backend/transaction state not established")
    result={"action":action,"pid":t["pid"],"original_backend_start":t["start"],
            "expected_backend_state_verified":True}
    if action in ("cancel","terminate"):
        cursor=json.loads(H["read_owned"](evidence/f"dispatch-{ident}.json"))["mark"]
        if not isinstance(cursor,list) or len(cursor)!=3 or any(type(x) is not int or x<0 for x in cursor):
            raise ValueError("Invalid log cursor")
        H["owned"](root/"logs",directory=True,mode=0o700)
        matches=matching_event(LOG["log_delta"](root/"logs"/"primary.log",tuple(cursor)),t,action)
        if len(matches)!=1:
            raise ValueError("Expected one fresh correlated server event; no raw log export")
        result["server_event"]=matches[0]
        result["server_sqlstate_from_pg18_diagnostic"]="57014" if action=="cancel" else "57P01"
    H["private_write"](evidence/f"verified-{ident}.json",json.dumps(result,indent=2).encode())
    print(json.dumps(result,indent=2))
    print("Target evidence retained; verify remaining graph and fixture values separately.")


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command",choices=sorted((set(LABELS)-{"review"})|{"preview","signal","recheck","verify"}))
    parser.add_argument("params",nargs="*")
    parser.add_argument("--confirm",choices=["yes"])
    ns=parser.parse_args()
    cmd=ns.command
    try:
        if cmd in LABELS and (ns.params or ns.confirm):
            raise ValueError("Invalid command arguments")
        if cmd=="preview" and (len(ns.params)!=2 or ns.confirm or ACTIONS.get(ns.params[0])!=ns.params[1]):
            raise ValueError("Invalid lab-only action/actor")
        if cmd in ("signal","verify","recheck") and (len(ns.params)!=1 or (cmd=="signal")!=(ns.confirm=="yes")):
            raise ValueError("Invalid review ID or confirmation arguments")
        root=Path(os.environ.get("PG_LAB_ROOT",""))
        hba,_=H["guard"](root)
        if H["current_state"](H["read_owned"](hba))!="original":
            raise ValueError("Restore original Chapter 004 HBA")
        H["check_client"](root)
        start=H["admin_start"](root)
        evidence=root/"evidence-020"
        if cmd=="provision":
            evidence.mkdir(mode=0o700)
            token="c020-"+secrets.token_hex(12)
            H["private_write"](evidence/"run.json",json.dumps({"token":token,"start":start}).encode())
        else:
            token=read_state(evidence,start)
        if cmd=="preview" and len(ns.params)==2 and not ns.confirm:
            preview(root,evidence,start,token,*ns.params)
            return 0
        if cmd in ("signal","verify","recheck") and len(ns.params)==1:
            ident=ns.params[0]
            if cmd=="signal":
                signal(root,evidence,start,token,ident,ns.confirm)
            elif ns.confirm:
                raise ValueError("Confirmation is only for signal")
            elif cmd=="verify":
                verify(root,evidence,start,token,ident)
            else:
                r=read_review(evidence,start,token,ident)
                result=review_query(root,start,token,"recheck",r["action"],r["actor"],r["target"])
                print("Stale/no match; no signal (read-only recheck)" if result is None
                      else "Still matches; no signal (read-only recheck)")
            return 0
        if cmd not in LABELS or ns.params or ns.confirm:
            raise ValueError("Invalid command arguments")
        args,env=session_args(root,start,cmd,token)
        if cmd in ("a","b","c"):
            if not sys.stdin.isatty():
                raise ValueError("Open actors in separate interactive terminals")
            return subprocess.run(args+["-f","-"],env=env).returncode
        if cmd=="cleanup":
            proc=subprocess.run(args+["-f","-"],env=env,input=cleanup_sql(token),text=True,timeout=20)
        elif cmd=="data":
            proc=subprocess.run(args+["-c","SELECT id,value FROM c020_incident.balance ORDER BY id;"],env=env,timeout=15)
        else:
            filename={"provision":"020-provision-incident-lab.sql","observe":"020-concurrency-incident-snapshot.sql"}[cmd]
            proc=subprocess.run(args+["-f",str(HERE/filename)],env=env,timeout=30)
        if proc.returncode:
            raise ValueError(f"Guarded {cmd} failed")
        if cmd=="provision":
            H["private_write"](evidence/"provisioned",(token+"\n").encode())
        elif cmd=="cleanup":
            H["private_write"](evidence/"cleaned",(token+"\n").encode())
        return 0
    except (OSError,ValueError,TypeError,KeyError,subprocess.TimeoutExpired) as exc:
        print(f"REFUSED/INCOMPLETE: {exc}; inspect fresh evidence before any action",file=sys.stderr)
        return 2


if __name__=="__main__":
    sys.exit(main())
