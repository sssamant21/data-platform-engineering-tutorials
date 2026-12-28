"""Verify the Chapter 040 transaction, partition tree and observed leaf scans."""
import json
import os
from pathlib import Path
import runpy
import subprocess
import argparse
import csv
import hashlib
import io
import re
from datetime import datetime, timedelta, timezone

HERE = Path(__file__).resolve().parent
H = runpy.run_path(str(HERE / "012-hba-lab.py"))
S = runpy.run_path(str(HERE / "027-plan-summary.py"))
SQL = HERE.parent / "labs" / "sql"
JAN, FEB, MAR, APR = (f"events_2026_{n:02d}" for n in range(1,5))
COUNTS = {JAN:4465,FEB:4032,MAR:3504,APR:1}
ORDER = ["initial","february","all_months","detached","restored","january_after","cleanup"]


def check(ok, message):
    if not ok:
        raise ValueError(message)


def sample(row, detached, first):
    expected = dict(COUNTS)
    if detached:
        del expected[JAN]
    check(row["key"]=="RANGE (event_time)" and row["parent_oid"]==first["parent_oid"]
          and row["attached"]==sorted(expected) and row["routing"]==expected
          and row["parent_count"]==sum(expected.values()) and row["january"]==4465
          and row["verified_rows"]==12002, "Wrong routing, key or row contents")
    leaves = row["leaves"]
    check(set(leaves)==set(COUNTS),"Unexpected physical tables")
    ids = {row["parent_oid"]}
    for month,name in enumerate(COUNTS,1):
        leaf = leaves[name]
        check(leaf["oid"]==first["leaves"][name]["oid"] and leaf["oid"] not in ids
              and leaf["heap"]>0 and leaf["partition"] is (name in expected),"Leaf drift")
        ids.add(leaf["oid"])
        bound = leaf["bound"]
        if name in expected:
            check(bound==first["leaves"][name]["bound"] and isinstance(bound,str)
                  and f"2026-{month:02d}-01 00:00:00+00" in bound
                  and f"2026-{month+1:02d}-01 00:00:00+00" in bound, "Wrong range")
        else:
            check(bound is None,"Detached table still has a partition bound")
    indexes = row["indexes"]
    by_key = {(r["table_name"],r["primary"]):r for r in indexes}
    check(len(indexes)==len(by_key)==10 and len({r["oid"] for r in indexes})==10,"Index inventory")
    for table in ["events",*COUNTS]:
        for pk in (True,False):
            idx = by_key[(table,pk)]
            parent = by_key[("events",pk)]["oid"] if table in expected else None
            check(idx["parent"]==parent and idx["keys"]==("1 2" if pk else "3 2")
                  and idx["unique"] is pk and idx["definition"]
                  and all(idx[k] is True for k in ("valid","ready","live")), "Index attachment or flags")


def plan(raw, expected):
    summary = S["parse"](raw)
    root = json.loads(raw)[0]["Plan"]
    check(root["Actual Loops"]==1 and root["Actual Rows"]==sum(expected.values())
          and "Shared Hit Blocks" in root and summary["execution_time_ms"] is not None
          and summary["planning_time_ms"] is not None,"Incomplete plan")
    stack,scanned = [root],{}
    while stack:
        node = stack.pop()
        if "Relation Name" in node and node.get("Actual Loops",0)>0:
            # The fixed serial queries read each selected leaf once, without LIMIT.
            leaf = node["Relation Name"]
            check(leaf not in scanned and node["Actual Loops"] == 1, "Repeated leaf scan")
            scanned[leaf] = node["Actual Rows"]
        stack.extend(node.get("Plans",[]))
    check(scanned == expected, "Unexpected executed leaf set or leaf row count")
    return {"executed_leaves":sorted(scanned),"leaf_rows":scanned,"summary":summary}


def verify(raw):
    lines=iter(raw.splitlines())
    check(next(lines,"")=="1","Connection guard")
    blocks={}
    for line in lines:
        if line in ORDER:
            check(line not in blocks,"Duplicate evidence")
            blocks[line]=[]
        else:
            check(bool(blocks),"Unexpected preamble")
            blocks[next(reversed(blocks))].append(line)
    check(list(blocks)==ORDER and blocks["cleanup"]==["t"],
          "Missing evidence, rollback failure")
    result={}
    for name in ("initial","detached","restored"):
        row=json.loads("\n".join(blocks[name]),object_pairs_hook=S["unique_pairs"],
                       parse_constant=S["reject_constant"])
        result[name]=row
        sample(row,name=="detached",result["initial"])
    for name,expected in [("february",{FEB:4032}),("all_months",COUNTS),("january_after",{JAN:4465})]:
        result[name]=plan("\n".join(blocks[name]),expected)
    return result


def archive_manifest(raw):
    rows=csv.reader(io.StringIO(raw.decode("utf8"),newline=""),strict=True)
    check(next(rows,None)==["event_id","event_time","tenant_id","payload"],"Archive header")
    start=datetime(2026,1,1,tzinfo=timezone.utc)
    for n in range(1,4465):
        row=next(rows,None)
        # MD5 reproduces the synthetic fixture payload only.
        check(row==[str(n),(start+timedelta(minutes=10*(n-1))).strftime("%Y-%m-%d %H:%M:%S+00"),
                    str(n%100),hashlib.md5(str(n).encode(),usedforsecurity=False).hexdigest()],
              "Wrong event in January export")
    check(next(rows,None)==["12002","2026-01-15 00:00:00+00","1","late-arrival"]
          and next(rows,None) is None,"Wrong late event or extra record")
    return {"rows":4465,"bytes":len(raw),"sha256":hashlib.sha256(raw).hexdigest()}


def restore_evidence(output, archive, exported):
    lines=output.splitlines()
    check(len(lines)==3 and lines[0]=="1" and lines[2]=="t"
          and json.loads(lines[1])==["postgres",4465,0],"Restore identity, rows, differences or rollback")
    check(archive==exported,"Round-trip bytes differ")
    return {"target":"postgres","differences":0,"rollback":True,**archive_manifest(exported)}


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument("phase",choices=["run","restore"])
    parser.add_argument("--tag")
    args=parser.parse_args()
    restore=args.phase=="restore"
    check((restore and re.fullmatch(r"ch040-[0-9a-f]{24}",args.tag or ""))
          or (not restore and args.tag is None),"Wrong tag")
    root=Path(os.environ["PG_LAB_ROOT"])
    H["guard"](root)
    H["check_client"](root)
    start=H["admin_start"](root)
    tag=args.tag if restore else "ch040-"+os.urandom(12).hex()
    directory=root/("evidence-"+tag)
    if not restore:
        directory.mkdir(mode=0o700)
    H["owned"](directory,directory=True,mode=0o700)
    print("Evidence",directory,"Run tag",tag,flush=True)
    def read(name):
        return H["read_owned"](directory/name,limit=2_000_000)
    def save(name,data):
        H["private_write"](directory/(args.phase+"."+name),data)
    if restore:
        receipt=json.loads(read("run.verified.json"))
        archive=read("january.csv")
        check(receipt["tag"]==tag and receipt["start"]==start
              and receipt["archive"]==archive_manifest(archive),"Changed archive or source")
    target="postgres" if restore else "ops_lab"
    predicate=H["predicate"](root,"lab_admin").replace("current_database()='ops_lab'",
                                                       f"current_database()='{target}'")
    gate=("SELECT 1 / CASE WHEN "+predicate
          +f" AND extract(epoch FROM pg_postmaster_start_time())::text='{start}'"
          +" AND to_regnamespace('ch040') IS NULL THEN 1 ELSE 0 END;")
    cmd=H["args_for"](root,"lab_admin")
    cmd[cmd.index("-d")+1]=target
    cmd+=["-c",gate]
    for phase in (["restore"] if restore else ["setup","investigate","cleanup"]):
        cmd+=["-f",str(SQL/("040-"+phase+".sql"))]
    env=H["env_for"](root/"credentials.pgpass")
    env["PGAPPNAME"]=tag
    env["PGOPTIONS"]+=" -c statement_timeout=45s -c lock_timeout=2s -c transaction_timeout=120s"
    save("attempt",start.encode())
    check(not os.path.lexists(directory/("roundtrip.csv" if restore else "january.csv")),"Output exists")
    try:
        p=subprocess.run(cmd,cwd=directory,env=env,capture_output=True,timeout=150,umask=0o077)
    except subprocess.TimeoutExpired as exc:
        save("stdout",exc.stdout or b"")
        save("stderr",exc.stderr or b"")
        raise
    save("stdout",p.stdout)
    save("stderr",p.stderr)
    check(p.returncode==0 and not p.stderr.strip(),"Unverified psql execution")
    if restore:
        result=restore_evidence(p.stdout.decode(),archive,read("roundtrip.csv"))
    else:
        result={"lifecycle":verify(p.stdout.decode()),"archive":archive_manifest(read("january.csv"))}
    save("verified.json",json.dumps(dict(tag=tag,start=start,**result),indent=2,allow_nan=False).encode())
    print("CSV restore checked." if restore else "Lifecycle checked. Separate CSV restore pending.")


if __name__=="__main__":
    try:
        main()
    except (OSError,ValueError,KeyError,TypeError,IndexError,csv.Error,subprocess.SubprocessError):
        raise SystemExit("Unverified operation. Preserve evidence and inspect both lab sessions before proceeding.")
