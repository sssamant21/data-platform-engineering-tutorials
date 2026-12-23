#!/usr/bin/env python3
"""Fixed request contract and offline classification for the Chapter 030 controller."""
from datetime import datetime
import json
import math
import re
import sys

REQUEST_SQL = """BEGIN READ ONLY;
SET LOCAL statement_timeout='2s';
SET LOCAL lock_timeout='700ms';
SET LOCAL max_parallel_workers_per_gather=0;
SET LOCAL jit=off;
SELECT jsonb_build_object('pid',pid,'backend_start',backend_start,
 'server_started_at',clock_timestamp(),'application_name',application_name)
FROM pg_stat_activity WHERE pid=pg_backend_pid();
SELECT count(*) FROM c030_incident.requests WHERE a=7 AND b=7;
ROLLBACK;
"""


def clock(value):
    if not isinstance(value,str):
        raise ValueError("Missing clock")
    t=datetime.fromisoformat(value)
    if t.tzinfo is None:
        raise ValueError("Clock has no time zone")
    return t


def identity(lines, expected_name):
    if len(lines)<2 or lines[0].strip()!="1":
        return None
    try:
        obj=json.loads(lines[1])
        if (type(obj["pid"]) is not int or obj["pid"]<=0 or obj["application_name"]!=expected_name
                or clock(obj["backend_start"])>clock(obj["server_started_at"])):
            return None
        return obj
    except (ValueError,KeyError,TypeError):
        return None


def classify(stdout,stderr,exit_code,expected_name,timeout=False):
    lines=stdout.splitlines()
    request=identity(lines,expected_name)
    result={"identity":request,"sqlstate":None,"exit_code":exit_code,"correct_result":False}
    if timeout:
        return {**result,"outcome":"client_process_timeout"}
    if request is None:
        return {**result,"outcome":"guard_or_preamble_failed"}
    if exit_code==0 and not stderr.strip() and len(lines)==3:
        correct=lines[2].strip()=="200"
        return {**result,"outcome":"success" if correct else "wrong_result","correct_result":correct}
    # Only a single verbose server ERROR after the verified request preamble and
    # script-error status is eligible for SQLSTATE attribution. Do not infer from
    # a connection failure, a process timeout, or a successful command with warnings.
    errors=re.findall(r"(?m)(?:^|:\s)(?:ERROR|FATAL|PANIC):[^\n]*",stderr)
    codes=re.findall(r"(?m)(?:^|:\s)ERROR:\s+([0-9A-Z]{5}):",stderr)
    if exit_code==3 and len(lines)==2 and len(errors)==1 and len(codes)==1:
        state=codes[0]
        return {**result,"sqlstate":state,"outcome":"lock_unavailable" if state=="55P03" else
                "query_canceled" if state=="57014" else "database_error"}
    return {**result,"outcome":"unclassified_failure"}


def summarize(records,phase):
    if (len(records)!=8 or [r["attempt"] for r in records]!=list(range(1,9))
            or any(r["phase"]!=phase for r in records)):
        raise ValueError("Incomplete request phase")
    durations=[]
    matched=[]
    for r in records:
        d=r["duration_ms"]
        if type(d) not in (float,int) or not math.isfinite(d) or d<0:
            raise ValueError("Invalid duration")
        if clock(r["client_ended_at"])<clock(r["client_started_at"]):
            raise ValueError("Invalid client clock")
        if r["correct_result"] is not (r["outcome"]=="success"):
            raise ValueError("Inconsistent result classification")
        durations.append(d)
        if r["outcome"]=="success" and (r["exit_code"]!=0 or r["sqlstate"] is not None or not r["identity"]):
            raise ValueError("Invalid success classification")
        if r["outcome"]=="lock_unavailable":
            if r["sqlstate"]!="55P03" or r["exit_code"]!=3 or not r["identity"]:
                raise ValueError("Invalid lock classification")
            matched.append(r)
    good=sum(r["correct_result"] for r in records)
    acceptable=(good==8 if phase!="incident" else len(matched)>0 and good+len(matched)==8)
    return {"attempts":8,"correct":good,"failures":8-good,"lock_unavailable":len(matched),
            "duration_ms_range":[min(durations),max(durations)],
            "outcomes":[r["outcome"] for r in records],"acceptable_outcomes":acceptable}


def matched_edges(records,observations,holder,relation_oid):
    """Require an exact failed request identity and temporally overlapping edge."""
    matches=[]
    for r in records:
        req=r.get("identity")
        if r["outcome"]!="lock_unavailable" or not req:
            continue
        for o in observations:
            if clock(o["client_ended_at"])<clock(o["client_started_at"]):
                raise ValueError("Invalid observer clock")
            if (clock(o["client_ended_at"])<clock(r["client_started_at"]) or
                    clock(o["client_started_at"])>clock(r["client_ended_at"])):
                continue
            for e in o["edges"]:
                if (e["relation_oid"]==relation_oid and e["holder_pid"]==holder["pid"]
                        and clock(e["holder_start"])==clock(holder["backend_start"])
                        and e["waiter_pid"]==req["pid"] and clock(e["waiter_start"])==clock(req["backend_start"])
                        and e["waiter_application"]==req["application_name"]
                        and clock(e["observed_at"])>=clock(req["server_started_at"])):
                    matches.append({"attempt":r["attempt"],"sample":o["sample"],**e})
    return matches


if __name__=="__main__":
    print("Use 030-project-lab.py to execute the guarded fixed request phases.")
    sys.exit(0 if sys.argv[1:]==["--help"] else 2)
