#!/usr/bin/env python3
"""Rank compatible PG18 schema-v2 statement entries; query text is never needed."""
import argparse
from datetime import datetime, timezone
from decimal import Decimal, DecimalException, localcontext
import ipaddress
import json
from pathlib import Path
import re

IDENTITY = ("source_id", "server_addr", "server_port", "server_version_num",
            "postmaster_start", "in_recovery", "database_oid", "database_name",
            "role_oid", "role_name", "extension_oid", "extension_version", "policy",
            "global_reset", "dealloc")
COUNTERS = ("calls", "total_exec_time", "rows", "shared_blks_hit",
            "shared_blks_read", "temp_blks_written")
FIELDS = {*IDENTITY, "schema_version", "capture_start", "sampled_at", "info_before", "entries", "truncated"}
ENTRY_FIELDS = {"userid", "dbid", "queryid", "toplevel", "stats_since", *COUNTERS}
RANK_FIELDS = {"execution":"total_exec_time", "calls":"calls",
               "shared_reads":"shared_blks_read", "temp_written":"temp_blks_written"}
MAX_BYTES = 262144


def time(value):
    if not isinstance(value, str) or not re.fullmatch(
            r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}(?:\.\d{1,6})?(?:Z|[+-](?:[01]\d|2[0-3]):[0-5]\d)", value):
        raise ValueError("timestamp requires explicit offset and microsecond precision or coarser")
    return datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(timezone.utc)


def seconds_between(a, b):
    d = time(b) - time(a)
    return Decimal(d.days*86400+d.seconds) + Decimal(d.microseconds)/1000000


def integer(value, label, low=0, high=2**63-1):
    if type(value) is not int or not low <= value <= high:
        raise ValueError(f"invalid integer {label}")


def numeric(value):
    if type(value) not in (int, Decimal):
        raise ValueError("numeric execution duration required")
    d = Decimal(value)
    if not d.is_finite() or not 0 <= d <= Decimal("1.7976931348623157e308"):
        raise ValueError("execution duration must be finite, nonnegative and within double precision range")
    # Bounded significant digits/exponent prevent pathological artificial JSON.
    if len(d.as_tuple().digits) > 40 or not -400 <= d.as_tuple().exponent <= 308 or (d and d.adjusted() < -324):
        raise ValueError("unsupported execution duration precision")
    return d


def marker(value):
    return None if value is None else time(value)


def index(sample):
    if not isinstance(sample, dict) or type(sample.get("schema_version")) is not int or sample["schema_version"] != 2:
        raise ValueError("unsupported schema: collect a fresh schema-v2 pair")
    if set(sample) != FIELDS:
        raise ValueError("sample field set mismatch")
    if not isinstance(sample["source_id"], str) or not re.fullmatch(r"[A-Za-z0-9_.:-]{1,128}",sample["source_id"]):
        raise ValueError("verified source identity label required")
    integer(sample["server_version_num"], "server_version_num", 180000,189999)
    for key in ("database_oid","role_oid","extension_oid"):
        integer(sample[key],key,1,2**32-1)
    if (sample["server_addr"] is None) != (sample["server_port"] is None):
        raise ValueError("incomplete server endpoint")
    if sample["server_addr"] is not None:
        if not isinstance(sample["server_addr"],str) or "%" in sample["server_addr"]:
            raise ValueError("invalid server address")
        ipaddress.ip_address(sample["server_addr"])
        integer(sample["server_port"],"server_port",1,65535)
    if not isinstance(sample["database_name"],str) or not sample["database_name"].strip() or "\x00" in sample["database_name"]:
        raise ValueError("database name required")
    if sample["role_name"] != "lab_app" or type(sample["in_recovery"]) is not bool:
        raise ValueError("invalid cohort role/recovery flag")
    integer(sample["dealloc"],"dealloc")
    if sample["truncated"] is not False:
        raise ValueError("truncated/unknown cohort")
    p = sample["policy"]
    if not isinstance(p,dict) or set(p) != {"compute_query_id","track","track_utility","track_planning","save","max"}:
        raise ValueError("invalid collection policy")
    if p["compute_query_id"] not in ("auto","on") or p["track"] not in ("top","all"):
        raise ValueError("inactive/unsupported query collection")
    for key in ("track_utility","track_planning","save"):
        if p[key] not in ("on","off"):
            raise ValueError("invalid policy flag")
    integer(p["max"],"max",100,2**31-1)
    if not isinstance(sample["extension_version"],str) or not re.fullmatch(r"[0-9]+(?:\.[0-9]+)+",sample["extension_version"]):
        raise ValueError("extension version required")
    observed = time(sample["sampled_at"])
    started = time(sample["capture_start"])
    if started < time(sample["postmaster_start"]) or not 0 <= seconds_between(sample["capture_start"],sample["sampled_at"]) <= 10:
        raise ValueError("inconsistent/stale capture window")
    reset = marker(sample["global_reset"])
    if reset is not None and reset > started:
        raise ValueError("reset after capture start")
    info = sample["info_before"]
    if not isinstance(info,dict) or set(info) != {"global_reset","dealloc"}:
        raise ValueError("missing beginning info")
    integer(info["dealloc"],"starting dealloc")
    if info["dealloc"] != sample["dealloc"] or marker(info["global_reset"]) != reset:
        raise ValueError("reset/retention changed during capture")
    if not isinstance(sample["entries"],list) or len(sample["entries"]) > 200:
        raise ValueError("invalid/bounded entry set required")
    entries = {}
    for entry in sample["entries"]:
        if not isinstance(entry,dict) or set(entry) != ENTRY_FIELDS:
            raise ValueError("entry field set mismatch")
        for field, expected in (("userid",sample["role_oid"]),("dbid",sample["database_oid"])):
            integer(entry[field],field,1,2**32-1)
            if entry[field] != expected:
                raise ValueError("entry outside cohort")
        queryid = entry["queryid"]
        if (not isinstance(queryid,str) or not re.fullmatch(r"-?[1-9][0-9]{0,18}",queryid)
                or not -(2**63) <= int(queryid) < 2**63):
            raise ValueError("queryid must be canonical nonzero signed bigint text")
        if type(entry["toplevel"]) is not bool:
            raise ValueError("invalid toplevel")
        key = (entry["userid"],entry["dbid"],queryid,entry["toplevel"])
        if key in entries or time(entry["stats_since"]) > observed:
            raise ValueError("duplicate/future entry")
        for field in COUNTERS:
            if field == "total_exec_time":
                numeric(entry[field])
            else:
                integer(entry[field],field)
        entries[key] = entry
    return entries


def compare(before,after,max_gap=300,rank_by="execution",min_calls=1):
    integer(max_gap,"maximum gap",1)
    integer(min_calls,"minimum calls",1)
    if rank_by not in (*RANK_FIELDS,"mean"):
        raise ValueError("invalid ranking")
    a,b = index(before),index(after)
    for field in IDENTITY:
        left,right=before[field],after[field]
        if field in ("postmaster_start","global_reset"):
            left,right=marker(left),marker(right)
        elif field=="server_addr" and left is not None and right is not None:
            left,right=ipaddress.ip_address(left),ipaddress.ip_address(right)
        if left != right:
            raise ValueError("incompatible window: "+field+" changed")
    seconds=seconds_between(before["sampled_at"],after["sampled_at"])
    if seconds<=0 or seconds>max_gap:
        raise ValueError("nonpositive interval/excessive gap")
    if time(after["capture_start"]) < time(before["sampled_at"]):
        raise ValueError("overlapping capture windows")
    ranked,excluded,below=[],[],[]
    with localcontext() as ctx:
        ctx.prec=80  # no additional float conversion; finite reported decimal precision
        for key in sorted(b):
            latest=b[key];prior=a.get(key);ident={"queryid":key[2],"toplevel":key[3]}
            if prior is None:
                excluded.append(dict(ident,reason="new entry: baseline required"));continue
            if time(prior["stats_since"]) != time(latest["stats_since"]):
                excluded.append(dict(ident,reason="entry epoch changed"));continue
            delta={field:Decimal(latest[field])-Decimal(prior[field]) for field in COUNTERS}
            if any(v<0 for v in delta.values()):
                excluded.append(dict(ident,reason="counter decreased"));continue
            calls=delta["calls"]
            if not calls and any(delta.values()):
                excluded.append(dict(ident,reason="execution counters changed without a call"));continue
            row=dict(ident,delta={k:str(v) for k,v in delta.items()},
                     calls_per_second=str(calls/seconds),
                     interval_mean_exec_ms=str(delta["total_exec_time"]/calls) if calls else None,
                     interval_rows_per_call=str(delta["rows"]/calls) if calls else None)
            if rank_by=="mean" and calls<min_calls:
                below.append(row)
            else:
                ranked.append(row)
        def score(row):
            return Decimal(row["interval_mean_exec_ms"] if rank_by=="mean" else row["delta"][RANK_FIELDS[rank_by]])
        ranked.sort(key=score,reverse=True)  # deterministic identity tie order from sorted keys
    disappeared=[{"queryid":k[2],"toplevel":k[3]} for k in sorted(a.keys()-b.keys())]
    return {"valid":True,"schema_version":2,"source_id":after["source_id"],
            "database_oid":after["database_oid"],"role_oid":after["role_oid"],
            "elapsed_seconds":str(seconds),"rank_by":rank_by,
            "min_calls_for_mean":min_calls if rank_by=="mean" else None,
            "ranked":ranked,"below_min_calls":below,"excluded":excluded,"disappeared":disappeared,
            "partial":bool(excluded or disappeared),
            "scope":"Compatible retained entries only; valid envelope does not establish complete cohort or request coverage."}


def reject_constant(value):
    raise ValueError("nonfinite JSON constant: "+value)


def unique_object(pairs):
    obj={}
    for key,val in pairs:
        if key in obj:
            raise ValueError("duplicate JSON key: "+key)
        obj[key]=val
    return obj


def parse_sample(text):
    if len(text.encode("utf-8"))>MAX_BYTES:
        raise ValueError("sample exceeds size limit")
    return json.loads(text,parse_float=Decimal,parse_constant=reject_constant,object_pairs_hook=unique_object)


def read_sample(path):
    with Path(path).open("rb") as f:
        data=f.read(MAX_BYTES+1)
    if len(data)>MAX_BYTES:
        raise ValueError("sample exceeds size limit")
    return parse_sample(data.decode("utf-8"))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("before")
    parser.add_argument("after")
    parser.add_argument("--max-gap-seconds",type=int,default=300)
    parser.add_argument("--rank-by",choices=[*RANK_FIELDS,"mean"],default="execution")
    parser.add_argument("--min-calls",type=int,default=1,help="mean ranking only")
    args=parser.parse_args()
    try:
        output=compare(read_sample(args.before),read_sample(args.after),args.max_gap_seconds,args.rank_by,args.min_calls)
    except (ValueError,OSError,OverflowError,TypeError,RecursionError,DecimalException) as exc:
        print(json.dumps({"valid":False,"reason":str(exc)}))
        raise SystemExit(2)
    print(json.dumps(output,indent=2))


if __name__=="__main__":
    main()
